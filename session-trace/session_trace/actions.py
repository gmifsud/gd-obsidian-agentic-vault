"""Operation-level evidence. Parse a small literal grammar, never evaluate source text."""
from dataclasses import dataclass
from pathlib import Path
import re

from .normalize import clean

VERSION = 4
TYPES = ("inspect", "change", "commit", "push")
STATES = ("performed", "observed", "failed", "unresolved")
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS repo_action(
       session TEXT REFERENCES session ON DELETE CASCADE, repo TEXT, tree TEXT,
       ref TEXT REFERENCES event(ref) ON DELETE CASCADE, result TEXT, ordinal INTEGER,
       action TEXT, actor TEXT, reason TEXT, revision TEXT, branch TEXT, reported TEXT,
       checked TEXT, rule INTEGER, PRIMARY KEY(session,repo,ref,ordinal,action))""",
    "CREATE INDEX IF NOT EXISTS actions_ref ON repo_action(ref)",
    "CREATE INDEX IF NOT EXISTS actions_repo ON repo_action(repo,action,actor,session)",
)


@dataclass(frozen=True)
class Fact:
    action: str
    actor: str
    reason: str
    revision: str = ""
    branch: str = ""


def inspect(reason):
    return Fact("inspect", "performed", reason)


def unknown(reason, action="review"):
    return Fact(action, "unresolved", reason)


LOCATION = r"""(?:"[^"\r\n$]+"|'[^'\r\n$]+'|[^\s;|&'"<>\x60,()]+)"""
GIT = re.compile(r"(?:^|[;\n\x60]|&&)\s*git\s+(?:-C\s+(" + LOCATION +
                 r")\s+)?(?:--no-optional-locks\s+)?(worktree|status|rev-parse|ls-remote|ls-tree|"
                 r"show|diff|log|grep|commit|push|branch|fetch)\b([^;\n\x60&]*)")
ASSIGN = re.compile(r"""(?:^|[;\n])\s*\$?(\w+)\s*=\s*(""" + LOCATION + r")\s*(?=;|\n|$)")
CD = re.compile(r"^\s*(?:cd|Set-Location)\s+(" + LOCATION + r")\s*&&", re.I)
REF = r"[A-Za-z0-9_][\w./-]{0,180}"
SHA = r"[a-f0-9]{7,40}"
REMOTE = re.compile(r"^([a-f0-9]{40})\trefs/heads/(" + REF + r")\s*$", re.M)
UPDATE = re.compile(r"^\s*(?:\[\d\d:\d\d:\d\d\]\s*)?(?:" + SHA + r"\.\.|"
                    r"\[new branch\]\s+)(" + SHA + r")\s+(" + REF + r") -> (" + REF + r")\s*$", re.M)
BATCH = re.compile(r"const (\w+)\s*=\s*\[(.*?)\];\s*await Promise\.all(?:Settled)?\(\1\.map\("
                   r"cmd\s*=>\s*tools\.exec_command\(\{cmd(?:,max_output_tokens:\d+)?\}\)\)\)"
                   r"\.then\((\w+)=>\3\.forEach\(x=>text\(x(?:\.value\?\?x)?\)\)\);?", re.S)
DIRECT = re.compile(r'text\(\s*await tools\.exec_command\(\{\s*cmd:\s*(".*?"|\x60[^\x60]*\x60)'
                    r'(?:,\s*(?:yield_time_ms|max_output_tokens):\d+)*\s*\}\)\);?', re.S)


def commands(api, stream, event):
    """Return (command, output, child success, cwd, single invocation)."""
    row = api.record(stream, event["byte"])
    result = api.record(stream, event["pos"]) if event["result"] else {}
    if event["provider"] == "claude":
        args = api.obj(api.payload(row, event["block"]).get("input"))
        data = api.obj(result.get("toolUseResult"))
        cmd, out = args.get("command"), data.get("stdout")
        if isinstance(cmd, str) and isinstance(out, str):
            err = data.get("stderr")
            code = data.get("exitCode")
            ok = (event["status"] == "reported_ok" and data.get("interrupted") is False
                  and code in (None, 0) and (not err or cmd.startswith("git ") and " push " in cmd))
            if not data.get("interrupted"):
                yield cmd.strip(), out + ("\n"+err if isinstance(err, str) and err else ""), ok, None, True
        return
    data = api.obj(row.get("payload"))
    raw = api.obj(result.get("payload")).get("output")
    if event["tool"] == "exec_command":
        args = api.obj(api.decode(data.get("arguments")))
        out = api.obj(api.decode(raw))
        code = out.get("exit_code", api.obj(out.get("metadata")).get("exit_code"))
        if isinstance(args.get("cmd"), str) and isinstance(out.get("output"), str):
            if out.get("session_id") or type(code) is not int:
                return
            ok = code == 0
            yield args["cmd"].strip(), out["output"], ok, args.get("workdir"), True
        return
    script = data.get("input")
    if not isinstance(script, str) or not isinstance(raw, list):
        return
    script = script.strip()
    texts = [api.obj(b).get("text") for b in raw]
    texts = [s for s in texts if isinstance(s, str)]
    if any("tokens truncated" in s.lower() or "truncated output" in s.lower() for s in texts):
        return
    outputs = [api.obj(api.decode(s)) for s in texts if s.lstrip().startswith("{")]
    outputs = [x for x in outputs if isinstance(x.get("output"), str)]
    batch = BATCH.fullmatch(script)
    if batch:
        literals = re.findall(r"\x60([^\x60]*)\x60", batch[2])
        if (re.sub(r"\x60[^\x60]*\x60", "X", batch[2]).replace(" ", "").strip()
                != ",".join("X" for _ in literals) or len(outputs) != len(literals)):
            return
        if any(x.get("session_id") or type(x.get("exit_code")) is not int for x in outputs):
            return
        for cmd, child in zip(literals, outputs):
            if "\x24{" not in cmd and not child.get("session_id"):
                yield cmd.strip(), child["output"], child.get("exit_code") == 0, None, True
        return
    direct = DIRECT.fullmatch(script)
    if direct and len(outputs) == 1:
        cmd = api.decode(direct[1]) if direct[1].startswith('"') else direct[1][1:-1]
        child = outputs[0]
        if (isinstance(cmd, str) and "\x24{" not in cmd and not child.get("session_id")
                and type(child.get("exit_code")) is int):
            yield cmd.strip(), child["output"], child.get("exit_code") == 0, None, True
        return
    # Unmapped wrappers can only support self-identifying inspection observations.
    if "exec_command" in script or "eval(load(" in script:
        yield script, "\n".join(x["output"] for x in outputs) if outputs else "\n".join(texts), False, None, False


def git_facts(op, args, out, tree, direct, ok):
    action = op if op in ("push", "commit") else "inspect"
    if direct and op in ("push", "commit"):
        if re.search(r"(?im)^\s*(?:!\s+|fatal:|error:)|\[rejected\]", out):
            yield Fact(op, "failed", "Git reported a rejection or error")
            return
        if op == "commit" and re.fullmatch(r"""-m (?:'[^']+'|"[^"]+")""", args) and ok:
            m = re.match(r"^\[(" + REF + r")(?: \(root-commit\))? (" + SHA + r")\] ", out)
            if m:
                yield Fact(op, "candidate", "Commit acknowledgement", m[2], m[1])
                return
        if op == "push" and re.fullmatch(r"(?:-u )?origin (?:HEAD|"+REF+r")(?::"+REF+r")?", args) and ok:
            updates = UPDATE.findall(out)
            if len(updates) == 1:
                oid, src, dest = updates[0]
                spec = args.split()[-1].split(":")
                if spec[0] == src and dest == spec[-1]:
                    yield Fact(op, "candidate", "Remote ref updated", oid, dest)
                    return
        yield unknown("No attributable Git acknowledgement", op)
        return
    if op in ("commit", "push", "fetch"):
        yield unknown("Compound operation or inbound transfer", action if op != "fetch" else "review")
        return
    if op == "worktree" and args.startswith("list"):
        root = re.escape(Path(tree).as_posix())
        if re.search(r"^"+root+r"\s+[a-f0-9]{7,40} +(?:\[|\(detached)", out.replace("\\","/"), re.M|re.I):
            yield inspect("Worktree inventory returned this checkout")
            return
    if op == "status" and args in ("-sb", "--short --branch", "--branch --short"):
        for branch in re.findall(r"^## ([\w/-]+)(?=\.{3}|\s|$)", out, re.M):
            if branch == Path(tree).name or branch.endswith("/"+Path(tree).name):
                yield inspect("Status returned the matching worktree branch")
                return
    if op == "rev-parse" and "--show-toplevel" in args:
        if Path(tree).as_posix().lower() in out.replace("\\","/").lower().splitlines():
            yield inspect("Git returned the checkout root")
            return
    if op == "ls-remote" and re.match(r"^(?:--heads )?origin ", args):
        for oid, branch in REMOTE.findall(out):
            if "refs/heads/"+branch in args.split() and clean(branch) == branch:
                yield inspect("Remote branch was queried")
                yield Fact("commit","observation","Remote branch tip",oid,branch)
        return
    if op == "ls-tree" and re.fullmatch(SHA+r"(?:\s*\|\s*rg -i '[\w.|-]+')?", args):
        if re.search(r"^\d{6} (?:blob|tree) [a-f0-9]{40}\t", out, re.M) and ok:
            yield inspect("Git returned tree entries")
            return
    if direct and not ok and re.search(r"(?im)^(?:fatal:|error:)", out):
        yield Fact("inspect", "failed", "Git query failed")


def parse(api, cmd, out, ok, cwd, single, resolve):
    if not out or re.search(r"(?i)truncated output|output truncated|tokens truncated", out):
        return
    if re.search(r"(?im)(?:^|[;\n])\s*(?:echo|print|Write-Output|printf)\s+.*(?:git -C| -> )", cmd):
        return
    cd = CD.match(cmd)
    scope = cd[1].strip("'\"") if cd else cwd
    assignments = {}
    for assignment in ASSIGN.finditer(cmd):
        key, value = assignment.groups()
        assignments[key] = (value.strip("'\""),assignment.end()) if key not in assignments else (None,0)
    for match in GIT.finditer(cmd):
        target, op, args = match.groups()
        if target:
            target = target.strip("'\"")
            if target.startswith("$"):
                target, position = assignments.get(target[1:],(None,0))
                if position > match.start():
                    continue
        elif single and not re.search(r"(?:;|\n)\s*(?:cd|Set-Location)\b", cmd[:match.start()], re.I):
            target = scope
        repo, tree = resolve(target)
        if not repo:
            continue
        direct = single and match.start()==0 and match.end()==len(cmd) and not re.search(r"[|<>\x60$]", args)
        if op in ("ls-remote","ls-tree") and not single:
            continue
        if op=="ls-tree" and cmd.count("ls-tree")!=1:
            continue
        if op=="ls-remote" and (not ok or "|" in args or cmd.count("ls-remote")!=1):
            continue
        for fact in git_facts(op, args.strip(), out, tree, direct, ok):
            yield repo, tree, fact
    if not single:
        return
    if cd and re.search(r"(?:;|\n)\s*tail -\d+ [^;\n]+\.log(?:;|$)",cmd):
        repo, tree = resolve(scope)
        for oid, src, dest in UPDATE.findall(out):
            if repo and src==dest and clean(dest)==dest:
                yield repo, tree, Fact("push","observation","Read a prior push log",oid,dest)
    first = re.match(r"^Get-Content ("+LOCATION+r") -TotalCount \d+;",cmd,re.I)
    if first and ok and out.lstrip().startswith(("{","[")) and cmd.lower().count("get-content")==1:
        target = first[1].strip("'\"")
        repo, tree = resolve(target)
        if repo and target.lower().endswith(".json") and re.search(r'^\s*"[^"]+"\s*:', out, re.M):
            yield repo, tree, inspect("Configuration read returned JSON fields")


def capture(db, stream, event, roots, cache):
    from . import activity as api
    def resolve(target):
        return api.checkout(target, roots, cache)

    facts = []
    signals = list(db.execute("SELECT * FROM repo_signal WHERE ref=?", (event["ref"],)))
    if event["result"] and event["status"]!="error" and event["tool"] in ("Bash","PowerShell","exec","exec_command"):
        for cmd,out,ok,cwd,single in commands(api,stream,event):
            facts.extend(parse(api,cmd,out,ok,cwd,single,resolve))
    for signal in signals:
        if signal["level"]==3:
            fact = inspect(signal["reason"])
        elif signal["level"]==4 and signal["operation"] in ("Edit","Write"):
            fact = Fact("change","performed",signal["reason"])
        elif event["status"]=="error":
            op = signal["operation"]
            action = "change" if op in ("Edit","Write") else "inspect" if op in ("Read","Grep") else "review"
            fact = Fact(action,"failed","Tool reported an error")
        else:
            fact = unknown(signal["reason"] if signal["level"]==2 else "Commit needs local corroboration")
        if not any(r==signal["repo"] for r,_,_ in facts):
            facts.append((signal["repo"],signal["tree"],fact))
    for ordinal,(repo,tree,fact) in enumerate(dict.fromkeys(facts)):
        if event["fork"] or event["boundary"] is not None:
            fact = unknown("Fork history may be inherited",fact.action)
        if fact.branch and clean(fact.branch)!=fact.branch:
            fact = unknown("Unsafe branch label",fact.action)
        db.execute("""INSERT OR IGNORE INTO repo_signal VALUES(?,?,?,2,'Command','Additional command evidence',?,?)""",
                   (event["session"],repo,tree,event["ref"],event["result"]))
        db.execute("""INSERT INTO repo_action VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,?)""",
                   (event["session"],repo,tree,event["ref"],event["result"],ordinal,
                    fact.action,fact.actor,fact.reason,fact.revision,fact.branch,VERSION))


def enabled(db):
    import os
    return os.getenv("SESSION_TRACE_ACTIONS") != "0" and bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='repo_action'").fetchone())


def restrict(db, where, args, repo, action):
    if not action or not repo or not enabled(db):
        return
    if action not in (*TYPES, "review"):
        raise ValueError("Invalid repository action")
    clause = "a.actor IN ('unresolved','failed')" if action=="review" else (
        "a.action=? AND a.actor IN ('performed','observed')")
    where.append(f"""s.key IN (SELECT a.session FROM repo_action a WHERE a.repo=? AND {clause})
                     AND f.state IN ('ready','partial')""")
    args.append(repo)
    if action!="review":
        args.append(action)


def evidence(db, session, repo=None):
    if not enabled(db):
        return []
    sql = """SELECT a.repo,a.tree,a.ref,a.result,a.action,a.actor,a.reason,a.revision,a.branch,
             a.reported,a.checked,e.timestamp FROM repo_action a JOIN event e ON e.ref=a.ref
             JOIN session s ON s.key=a.session JOIN source f ON f.id=s.source
             WHERE a.session=? AND f.state IN ('ready','partial')
             AND a.actor IN ('performed','observed','unresolved','failed')"""
    args = [session]
    if repo:
        sql += " AND a.repo=?"
        args.append(repo)
    return [dict(row) for row in db.execute(sql+" ORDER BY e.byte DESC,e.block DESC,a.ordinal,a.action",args)]


def annotate(db, response, repo, action, browse):
    if not repo or not enabled(db):
        return response
    response["actions"] = True
    summaries = {}
    for row in response["rows"]:
        session = row["session"]
        if session not in summaries:
            facts = evidence(db, session, repo)
            summary = {}
            for fact in sorted(facts, key=lambda x:STATES.index(x["actor"])):
                summary.setdefault(fact["action"],fact)
                if fact["actor"] in ("failed","unresolved"):
                    summary.setdefault("review",fact)
            summaries[session] = summary
        summary = summaries[session]
        row["actions"] = summary
        if browse:
            focus = summary.get(action) or next((summary[k] for k in reversed(TYPES) if k in summary),None)
            if focus:
                row["anchor"] = focus["ref"]
    return response
