"""Derive repository involvement from verified local events. Never run transcript code."""
import json
import re
from pathlib import Path

from . import actions, identity
from .normalize import path

LEVELS = ("checkout", "mentioned", "unverified", "inspected", "changed")
RULE_VERSION = 2
TOOLS = ("Read", "Grep", "Edit", "Write", "Bash", "PowerShell", "exec_command", "exec")
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS repo_signal(
       session TEXT REFERENCES session ON DELETE CASCADE, repo TEXT, tree TEXT,
       level INTEGER, operation TEXT, reason TEXT, ref TEXT REFERENCES event(ref) ON DELETE CASCADE,
       result TEXT, PRIMARY KEY(session,repo,ref))""",
    "CREATE INDEX IF NOT EXISTS signal_ref ON repo_signal(ref)",
    """CREATE TABLE IF NOT EXISTS repo_scan(source TEXT PRIMARY KEY REFERENCES source ON DELETE CASCADE,
       checkpoint INTEGER, roots TEXT)""",
    """CREATE TABLE IF NOT EXISTS repo_session(repo TEXT, session TEXT REFERENCES session ON DELETE CASCADE,
       level INTEGER, home INTEGER, PRIMARY KEY(repo,session))""",
    "CREATE INDEX IF NOT EXISTS repo_by_session ON repo_session(session)",
)


def available(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='repo_session'").fetchone())


def obj(value):
    return value if isinstance(value, dict) else {}


def decode(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, RecursionError):
            return None
    return value


def record(stream, offset):
    stream.seek(offset)
    return obj(decode(stream.readline().decode("utf-8-sig")))


def payload(row, index):
    parts = obj(row.get("message")).get("content")
    return obj(parts[index]) if isinstance(parts, list) and index < len(parts) else {}


def checkout(target, roots, cache):
    if (not isinstance(target, str) or not target or len(target) > 1024
            or ".." in Path(target).parts or "\x00" in target):
        return None, None
    if target not in cache:
        candidate = Path(target)
        try:
            local = identity.local(candidate, roots)
            if local and local.is_file():
                candidate = local.parent
        except (OSError, ValueError, RuntimeError):
            # A failed operation can name a missing file inside an existing checkout.
            candidate = candidate.parent
        cache[target] = identity.git_checkout(str(candidate), roots)
    return cache[target]


def structured(tool, args, result):
    """Require provider-specific evidence for the same path, even without is_error."""
    target = args.get("file_path") or args.get("path")
    data = obj(result.get("toolUseResult"))
    file = obj(data.get("file"))
    actual = file.get("filePath") if tool == "Read" else data.get("filePath")
    if isinstance(actual, str) and isinstance(target, str) and path(actual) == path(target):
        if tool == "Read" and type(file.get("numLines")) is int and file["numLines"] > 0:
            return target, tool, 3, "Matching file returned"
        if tool == "Edit" and isinstance(data.get("structuredPatch"), list) and data["structuredPatch"]:
            return target, tool, 4, "Matching edit patch returned"
        if tool == "Write" and data.get("type") in ("create", "update"):
            return target, tool, 4, "File " + data["type"] + " reported"
    if tool == "Grep" and isinstance(data.get("filenames"), list) and data["filenames"]:
        if isinstance(target, str) and all(isinstance(p, str) and path(p).is_relative_to(path(target))
                                           for p in data["filenames"]):
            return target, tool, 3, "Matching search results returned"
    return target, tool, 2, "No matching structured success"


LOCATION = r"""(?:"([^"$]+)"|'([^']+)'|([^\s"'$]+))"""
GIT = re.compile(r"git\s+(?:-C\s+" + LOCATION + r"\s+)?(status|log|diff|branch|rev-parse|show|commit|worktree)(?:\s+(.*))?")
GIT_ARGS = {
    "branch": r"--show-current", "status": r"--short|--porcelain|-s",
    "log": r"--oneline|HEAD", "diff": r"--stat|--name-only|HEAD",
    "rev-parse": r"HEAD|--show-toplevel", "show": r"HEAD|--stat",
    "worktree": r"list(?: --porcelain)?", "commit": r"""-m (?:'[^']+'|"[^"]+")""",
}
DIRECT = re.compile(r"""text\(\s*await tools\.exec_command\(\s*(\{[^{}]*\})\s*\)\s*\);?""")
READ = re.compile(r"(?:Get-Content(?:\s+-LiteralPath)?|cat)\s+" + LOCATION, re.I)
TARGET = re.compile(r"(?:\bgit\s+-C|Set-Location|Get-Content(?:\s+-LiteralPath)?)\s+" + LOCATION, re.I)


def shell(tool, args, result):
    cmd = args.get("command", args.get("cmd", ""))
    cwd = args.get("workdir", args.get("cwd"))
    if not isinstance(cmd, str):
        return
    cmd = cmd.strip()
    simple = not re.search(r"[;&|<>$\x60\r\n*?()]", cmd)
    git = GIT.fullmatch(cmd) if simple else None
    read = READ.fullmatch(cmd) if simple else None
    if not git and not read:
        for match in TARGET.finditer(cmd):
            yield next(filter(None, match.groups())), tool, 2, "Unsupported or compound command"
        if cwd:
            yield cwd, tool, 2, "Command context only"
        return
    target = next(filter(None, (git or read).groups()[:3]), cwd)
    op = "git " + git[4] if git else "Read"
    if git and git[5] and not re.fullmatch(GIT_ARGS[git[4]], git[5]):
        yield target, op, 2, "Unsupported Git arguments"
        return
    if tool == "exec_command":
        output = obj(decode(obj(result.get("payload")).get("output")))
        code = output.get("exit_code", obj(output.get("metadata")).get("exit_code"))
        ok = type(code) is int and code == 0 and not output.get("session_id")
        stdout = output.get("output")
    else:
        output = obj(result.get("toolUseResult"))
        stdout = output.get("stdout")
        ok = (isinstance(output.get("stdout"), str) and bool(output["stdout"].strip())
              and output.get("stderr") == "" and output.get("interrupted") is False
              and output.get("exitCode", 0) == 0)
    if op == "git commit":
        if ok and isinstance(stdout, str) and re.match(r"^\[[^\]\n]+ [0-9a-f]{7,64}\] ", stdout):
            yield target, op, 4, "Local commit reported"
        else:
            yield target, op, 2, "Commit not corroborated"
    else:
        yield target, op, 3 if ok else 2, "Read completed" if ok else "No verified completion"


def operations(stream, event):
    call = record(stream, event["byte"])
    result = record(stream, event["pos"]) if event["result"] else {}
    tool = event["tool"]
    if event["provider"] == "claude":
        args = obj(payload(call, event["block"]).get("input"))
        if tool in ("Read", "Write", "Edit", "Grep"):
            yield structured(tool, args, result)
        elif tool in ("Bash", "PowerShell"):
            yield from shell(tool, args, result)
    else:
        data = obj(call.get("payload"))
        if tool == "exec_command":
            yield from shell(tool, obj(decode(data.get("arguments"))), result)
        elif tool == "exec" and isinstance(data.get("input"), str):
            direct = DIRECT.fullmatch(data["input"].strip())
            if direct:
                # Accept only literal JSON-compatible parameters. No JS evaluation.
                args = obj(decode(re.sub(r'([,{]\s*)(cmd|workdir)(\s*:)', r'\1"\2"\3', direct[1])))
                blocks = obj(result.get("payload")).get("output")
                if isinstance(args.get("cmd"), str) and set(args) <= {"cmd", "workdir"}:
                    texts = [obj(b).get("text") for b in blocks] if isinstance(blocks, list) else []
                    outputs = [obj(decode(t)) for t in texts if isinstance(t, str) and t.strip().startswith("{")]
                    output = outputs[0] if len(outputs) == 1 else {}
                    yield from shell("exec_command", args, {"payload": {"output": output}})
                    return
            # JavaScript wrappers can contain many commands. Never infer their outcome.
            for match in TARGET.finditer(data["input"].replace("\\\\", "\\")):
                yield next(filter(None, match.groups())), tool, 2, "Nested command, outcome unknown"


def capture(db, stream, source, checkpoint, roots, cache):
    stamp = json.dumps([RULE_VERSION, actions.VERSION, sorted(map(str, roots))])
    old = db.execute("SELECT checkpoint,roots FROM repo_scan WHERE source=?", (source,)).fetchone()
    start = old[0] if old and old[1] == stamp else 0
    if old and start == checkpoint and old[1] == stamp:
        return
    if not start:
        db.execute("DELETE FROM repo_action WHERE session IN (SELECT key FROM session WHERE source=?)", (source,))
        db.execute("DELETE FROM repo_signal WHERE session IN (SELECT key FROM session WHERE source=?) AND level>1", (source,))
    # Revisit old calls whose result or pairing uniqueness changed in this append.
    calls = db.execute(f"""SELECT c.*, f.provider,s.fork,s.boundary,r.ref result,r.byte pos,r.outcome status
        FROM session s JOIN source f ON f.id=s.source JOIN event c ON c.session=s.key
        LEFT JOIN relationship l ON l.origin=c.ref AND l.type='result'
        LEFT JOIN event r ON r.ref=l.target
        WHERE s.source=? AND c.kind='call' AND c.tool IN ({','.join('?' for _ in TOOLS)})
        AND (c.byte>=? OR EXISTS(SELECT 1 FROM event n WHERE n.session=c.session
             AND n.call_id=c.call_id AND n.byte>=?)) ORDER BY c.byte""", (source, *TOOLS, start, start))
    for event in calls:
        if event["byte"] < start:
            db.execute("DELETE FROM repo_action WHERE ref=?", (event["ref"],))
            db.execute("DELETE FROM repo_signal WHERE ref=?", (event["ref"],))
        for target, operation, level, reason in operations(stream, event):
            repo, tree = checkout(target, roots, cache)
            if not repo:
                continue
            if not event["result"]:
                level, reason = 2, "Missing or ambiguous result"
            elif event["status"] == "error":
                level, reason = 2, "Tool reported an error"
            db.execute("INSERT OR IGNORE INTO repo_signal VALUES(?,?,?,?,?,?,?,?)",
                       (event["session"], repo, tree, level, operation, reason, event["ref"], event["result"]))
        actions.capture(db, stream, event, roots, cache)
    db.execute("INSERT OR REPLACE INTO repo_scan VALUES(?,?,?)", (source, checkpoint, stamp))


def refresh(db, previous):
    repos = {r[0] for r in db.execute("""SELECT repo FROM session WHERE repo IS NOT NULL
        UNION SELECT repo FROM repo_signal WHERE level>1""")}
    aliases = {}
    for repo in repos:
        key = path(repo).name.casefold()
        if key:
            aliases[key] = repo if key not in aliases else None
    known = {r[0] for r in db.execute("SELECT DISTINCT repo FROM repo_session")}
    if known != repos:
        db.execute("DELETE FROM repo_signal WHERE level=1")
        previous = 0
    names = [name for name, repo in aliases.items() if repo]
    if names:
        pattern = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, sorted(names,key=len,reverse=True))) +
                             r")(?![\w-])", re.I)
        for event in db.execute("SELECT session,ref,text FROM event WHERE id>? AND kind='message'", (previous,)):
            for name in set(pattern.findall(event["text"])):
                repo = aliases.get(name.casefold())
                if repo:
                    db.execute("INSERT OR IGNORE INTO repo_signal VALUES(?,?,NULL,1,'Message','Name mentioned',?,NULL)",
                               (event["session"], repo, event["ref"]))
    db.execute("DELETE FROM repo_session")
    db.execute("""INSERT INTO repo_session SELECT repo,session,max(level),max(home) FROM (
        SELECT repo,key session,0 level,1 home FROM session WHERE repo IS NOT NULL
        UNION ALL SELECT repo,session,level,0 FROM repo_signal)
        GROUP BY repo,session""")


def restrict(db, where, args, repo, involvement):
    if not repo:
        return
    if not available(db) or involvement == "primary":
        where.append("s.repo=?")
        args.append(repo)
        return
    clause = "SELECT session FROM repo_session WHERE repo=?"
    args.append(repo)
    if involvement:
        clause += " AND level=?"
        args.append(LEVELS.index(involvement))
    where.append("s.key IN (" + clause + ")")


def annotate(db, response, repo, browse=False):
    if not repo or not available(db):
        return response
    matches = {}
    counts = dict.fromkeys((*LEVELS, "primary"), 0)
    for session, level, home in db.execute("""SELECT a.session,a.level,a.home FROM repo_session a
            JOIN session s ON s.key=a.session JOIN source f ON f.id=s.source
            WHERE a.repo=? AND f.state!='changed'""", (repo,)):
        matches[session] = LEVELS[level]
        counts[LEVELS[level]] += 1
        counts["primary"] += home
    response["counts"] = dict(counts, any=len(matches))
    for hit in response["rows"]:
        hit["involvement"] = matches.get(hit["session"])
        if browse:
            signal = db.execute("""SELECT ref FROM repo_signal WHERE repo=? AND session=?
                ORDER BY level DESC, rowid DESC LIMIT 1""", (repo, hit["session"])).fetchone()
            if signal:
                hit["anchor"] = signal[0]
    return response


def evidence(db, session):
    if not available(db):
        return []
    return [dict(row) for row in db.execute("""SELECT a.repo,a.tree,a.operation,a.reason,a.ref,a.result,
        a.level,e.timestamp FROM repo_signal a JOIN event e ON e.ref=a.ref
        WHERE a.session=? ORDER BY a.level DESC,e.byte DESC,e.block DESC""", (session,))]
