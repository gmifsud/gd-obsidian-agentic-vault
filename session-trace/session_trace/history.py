"""Read local repository facts on demand. Never infer a session actor from Git."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess
from threading import BoundedSemaphore, Timer

from . import actions, identity, local_proof
from .normalize import clean

MAX_BYTES = 2 ** 20
MAX_FILES = 200
MAX_LOG = 4 * MAX_BYTES
OID = re.compile("[0-9a-f]{40}")
SLOTS = BoundedSemaphore(2)


def enabled(roots):
    return bool(roots) and os.getenv("SESSION_TRACE_HISTORY") != "0"


def fact(db, data, roots):
    if not enabled(roots) or not actions.enabled(db):
        return None
    if set(data) != {"ref", "revision", "action", "repo", "branch"} or not OID.fullmatch(data["revision"]):
        raise ValueError
    row = db.execute("""SELECT a.*,e.timestamp FROM repo_action a
        JOIN event e ON e.ref=a.ref AND e.session=a.session
        JOIN session s ON s.key=a.session JOIN source f ON f.id=s.source
        WHERE a.ref=:ref AND a.repo=:repo AND a.revision=:revision AND a.branch=:branch
        AND a.action=:action AND a.action IN ('commit','push')
        AND a.actor IN ('observed','performed') AND f.state IN ('ready','partial')""", data).fetchone()
    return dict(row) if row else None


def git(repo, *args):
    cmd = ["git", "--no-pager", "--git-dir="+str(repo/".git"), "-c", "core.fsmonitor=false",
           "-c", "log.showSignature=false", *args]
    with subprocess.Popen(cmd, env=local_proof.git_environment(), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
        timer = Timer(5, child.kill)
        timer.start()
        try:
            output = child.stdout.read(MAX_BYTES+1)
            if len(output) > MAX_BYTES:
                child.kill()
                raise OverflowError
            if child.wait():
                raise ValueError
            return output
        finally:
            timer.cancel()


def metadata(repo, oid):
    raw = git(repo, "log", "-1", "--no-show-signature", "--no-notes",
              "--format=%H%x00%ct%x00%P%x00%s", oid, "--")
    actual, stamp, parents, subject = raw.decode("utf8", "replace").rstrip("\n").split("\0", 3)
    if actual != oid or not all(OID.fullmatch(p) for p in parents.split()):
        raise ValueError
    return parents.split(), datetime.fromtimestamp(int(stamp), timezone.utc).isoformat(), clean(subject)[:240]


def changes(repo, oid, parents):
    revisions = [parents[0], oid] if parents else ["--root", oid]
    raw = git(repo, "diff-tree", "--no-commit-id", "--no-ext-diff", "--no-textconv",
              "--no-renames", "--no-abbrev", "--raw", "--numstat", "-r", "-z", *revisions, "--")
    # With -z Git emits all raw header/path pairs, then one numstat per path.
    # Compare the original bytes before any display redaction or decoding.
    parts = raw.split(b"\0")
    delta = {}
    if parts[-1] or (len(parts)-1) % 3:
        raise ValueError
    count = (len(parts)-1)//3
    files = []
    for i in range(count):
        header, path = parts[2*i:2*i+2]
        added, removed, name = parts[2*count+i].split(b"\t", 2)
        if name != path or not header.startswith(b":") or path in delta:
            raise ValueError
        delta[path] = header
        old_mode, mode, old, new, status = header[1:].decode("ascii").split()
        binary = added == b"-" or removed == b"-"
        files.append(dict(path=clean(name.decode("utf8", "replace")), status=status,
                          before=old, after=new, modes=[old_mode, mode],
                          added=None if binary else int(added), removed=None if binary else int(removed)))
    return delta, files


def records(repo, row, roots):
    branch = row["branch"]
    if not re.fullmatch(r"[\w./-]{1,181}", branch) or ".." in branch or branch.startswith("/"):
        return []
    admin = repo/".git"
    logs = [(admin/"logs/refs/heads"/branch, "branch"),
            (admin/"logs/refs/remotes/origin"/branch, "origin")]
    tree = Path(row["tree"] or repo)
    if identity.git_checkout(str(tree), roots)[0] == str(repo):
        marker = tree/".git"
        directory = admin if tree == repo else identity.pointer(marker, roots, "gitdir: ")
        if directory and directory.is_relative_to(admin):
            logs.append((directory/"logs/HEAD", "worktree"))
    found = {}
    for path, scope in logs:
        try:
            if path.resolve(strict=True) != path or path.stat().st_size > MAX_LOG:
                continue
            with path.open("rb") as stream:
                content = stream.read(MAX_LOG+1)
            if len(content) > MAX_LOG:
                continue
        except OSError:
            continue
        for line in content.splitlines():
            head, _, message = line.partition(b"\t")
            fields = head.split()
            if len(fields) < 5 or fields[1] != row["revision"].encode() or fields[0] == fields[1]:
                continue
            if not re.fullmatch(b"[a-f0-9]{40}", fields[0]):
                continue
            try:
                stamp = datetime.fromtimestamp(int(fields[-2]), timezone.utc)
                if stamp > datetime.fromisoformat(row["timestamp"]):
                    continue
            except (ValueError, OverflowError, TypeError, OSError):
                continue
            if scope == "origin" and message == b"update by push":
                kind = "Push"
                if row["action"] == "push" and stamp != datetime.fromisoformat(row["reported"]):
                    continue
            elif message.startswith(b"fetch"):
                kind = "Fetch"
            elif b": Fast-forward" in message and message.startswith((b"pull ", b"merge ")):
                kind = "Fast-forward"
            elif message.startswith(b"commit"):
                kind = "Commit"
            elif message.startswith(b"checkout:"):
                kind = "Checkout"
            elif message.startswith(b"reset:"):
                kind = "Reset"
            else:
                continue
            old = fields[0].decode()
            found.setdefault((stamp, old, kind), dict(time=stamp.isoformat(), before=old,
                                                      kind=kind, scope=scope))
    return [found[key] for key in sorted(found)[-12:]]


def inspect(row, roots):
    if not row or not enabled(roots) or not SLOTS.acquire(blocking=False):
        return None
    try:
        repo, oid = Path(row["repo"]), row["revision"]
        if not OID.fullmatch(oid) or identity.git_checkout(str(repo), roots)[0] != str(repo):
            return None
        if (repo/".git/shallow").exists():
            return None
        parents, time, subject = metadata(repo, oid)
        result = dict(parents=parents, time=time, subject=subject, records=records(repo, row, roots),
                      checked=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        try:
            delta, files = changes(repo, oid, parents)
            files.sort(key=lambda f: (f["added"] or 0) + (f["removed"] or 0), reverse=True)
            result.update(files=files[:MAX_FILES], count=len(files))
            if delta and len(parents) == 2:
                second = parents[1]
                prior, _, _ = metadata(repo, second)
                if changes(repo, second, prior)[0] == delta:
                    result["incorporated"] = second
        except (OverflowError, ValueError):
            result["limited"] = True
        return result
    except (OSError, ValueError, TypeError, OverflowError):
        return None
    finally:
        SLOTS.release()
