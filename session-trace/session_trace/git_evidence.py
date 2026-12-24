"""Read-only, local Git observations for a pinned investigation."""
from pathlib import Path
import re
import subprocess


def _git(repo: Path, *args: str, data=None) -> bytes:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(repo), *args],
        input=data, capture_output=True, check=True,
    ).stdout


def commit(repo: Path, revision: str) -> str:
    return _git(repo, "rev-parse", "--verify", "--end-of-options",
                revision + "^{commit}").decode().strip()


def blobs(repo: Path, revision: str) -> dict[str, str]:
    tree = _git(repo, "ls-tree", "-rz", commit(repo, revision))
    result = {}
    for entry in tree.split(b"\0"):
        if entry:
            header, path = entry.split(b"\t", 1)
            _, kind, oid = header.split()
            if kind == b"blob":
                result[path.decode("utf8", "surrogateescape")] = oid.decode()
    return result


def compare_paths(paths, source, destination):
    for path in paths:
        left, right = source.get(path), destination.get(path)
        if left is None:
            state = "destination only" if right else "absent on both"
        elif not right:
            state = "source only"
        else:
            state = "identical" if left == right else "different"
        yield path, state


def patches(repo: Path, base: str, tip: str) -> dict[str, str]:
    """Stable diff identity, independent of commit metadata. Exclude merges."""
    start, end = commit(repo, base), commit(repo, tip)
    _git(repo, "merge-base", "--is-ancestor", start, end)
    diff = _git(repo, "log", "--no-merges", "--no-ext-diff", "--no-textconv",
                "--no-renames", "--no-color", "--pretty=format:commit %H",
                "-p", start + ".." + end)
    lines = _git(repo, "patch-id", "--stable", data=diff).decode().splitlines()
    return {oid: patch for patch, oid in (line.split() for line in lines)}


def pushes(repo: Path, tracking_ref: str):
    """Local observations only. A reflog can expire or be incomplete."""
    if not re.fullmatch(r"refs/remotes/[\w./-]+", tracking_ref):
        raise ValueError("Expected a remote tracking ref")
    log = _git(repo, "reflog", "show", "--date=iso-strict",
               "--format=%H%x09%gD%x09%gs", tracking_ref)
    for line in reversed(log.decode(errors="replace").splitlines()):
        oid, selector, message = line.split("\t", 2)
        if message == "update by push":
            yield oid, selector.rsplit("@{", 1)[1].rstrip("}")
