"""Corroborate bounded Git claims outside the import transaction. No network."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess

from . import identity


def git_environment():
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0",
               GIT_ALLOW_PROTOCOL="", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0")
    return env


def _lookup(repo, prefix):
    if not re.fullmatch("[a-f0-9]{7,40}", prefix):
        return None
    env = git_environment()
    try:
        result = subprocess.run(["git","--no-pager","--git-dir="+str(repo/".git"),
            "-c","core.fsmonitor=false","-c","log.showSignature=false","log","-1",
            "--no-show-signature","--no-notes","--format=%H%x09%ct",prefix+"^{commit}","--"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=True, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        oid, stamp = result.stdout.decode("ascii").strip().split("\t")
        if re.fullmatch("[0-9a-f]{40}",oid) and oid.startswith(prefix):
            return oid,datetime.fromtimestamp(int(stamp),timezone.utc).isoformat()
    except (ValueError,OverflowError,subprocess.CalledProcessError):
        pass


def commit(repo, prefix):
    # A busy Git process must not permanently downgrade an indexed operation.
    for attempt in range(2):
        try:
            result = _lookup(repo, prefix)
            if result:
                return result
        except (OSError,subprocess.TimeoutExpired):
            if attempt:
                raise OSError("Temporary local Git failure") from None


def pushed(repo, branch, oid, event_time):
    if not re.fullmatch(r"[\w./-]{1,181}",branch) or ".." in branch or branch.startswith("/"):
        return None
    git = repo/".git"
    log = git/"logs/refs/remotes/origin"/branch
    try:
        if log.resolve(strict=True)!=log or log.stat().st_size>4*1024*1024:
            return None
        upper = datetime.fromisoformat(event_time).timestamp()+60
        times = []
        with log.open("rb") as stream:
            for line in stream:
                head, _, message = line.partition(b"\t")
                if message.strip()!=b"update by push" or head[41:81]!=oid.encode():
                    continue
                ts = int(head.rsplit(b" ",2)[1])
                if ts<=upper:
                    times.append(ts)
        if times:
            return datetime.fromtimestamp(max(times),timezone.utc).isoformat()
    except (OSError,ValueError,IndexError,TypeError,OverflowError):
        pass


def check(db, roots):
    pending = db.execute("""SELECT a.*,e.timestamp,s.fork,s.parent,s.boundary
        FROM repo_action a JOIN event e ON e.ref=a.ref JOIN session s ON s.key=a.session
        JOIN source f ON f.id=s.source WHERE a.actor IN ('candidate','observation')
        AND f.state IN ('ready','partial')""").fetchall()
    cache, changes = {}, []
    for row in pending:
        repo = Path(row["repo"])
        key = (repo,row["revision"])
        if key not in cache:
            trusted = identity.git_checkout(str(repo),roots)[0]==str(repo)
            cache[key] = commit(*key) if trusted else None
        evidence = cache[key]
        oid, when = evidence or (row["revision"],None)
        publication = pushed(repo,row["branch"],oid,row["timestamp"]) if evidence else None
        direct = row["actor"]=="candidate" and not row["fork"] and row["boundary"] is None
        checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
        def add(kind,actor,reason,stamp):
            changes.append((row["session"],row["repo"],row["tree"],row["ref"],row["result"],
                row["ordinal"],kind,actor,reason,oid,row["branch"],stamp,checked,row["rule"]))
        if not evidence:
            add(row["action"],"unresolved","Local commit unavailable or ambiguous",None)
            continue
        if row["action"]=="commit":
            add("commit","performed" if direct else "observed",
                "Local commit matches the acknowledgement" if direct else "Branch tip matches a local commit",when)
        else:
            add("commit","observed","Local commit matches the recorded revision",when)
        if row["action"]=="push" or publication:
            if direct and row["action"]=="push":
                add("push","performed","Git acknowledged the destination update",row["timestamp"])
            elif publication:
                add("push","observed","Local origin tracking log records a prior push",publication)
            else:
                add("push","unresolved","No matching local push record",None)
    if changes:
        with db:
            db.executemany("""INSERT OR REPLACE INTO repo_action
                SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?,? WHERE EXISTS (
                  SELECT 1 FROM repo_action WHERE ref=? AND repo=? AND ordinal=? AND rule=?
                  AND result=? AND actor IN ('candidate','observation','observed','performed'))""",
                [(*r,r[3],r[1],r[5],r[13],r[4]) for r in changes])
