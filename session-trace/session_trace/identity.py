"""Resolve only native paths below explicitly trusted directories. Never invoke Git."""
from pathlib import Path

from .normalize import checkout, clean, path


def local(candidate, roots):
    if not candidate.is_absolute() or candidate.drive.startswith("\\\\"):
        return None
    if not any(candidate.is_relative_to(r) for r in roots):
        return None
    resolved = candidate.resolve(strict=True)
    if any(resolved.is_relative_to(r) for r in roots):
        return resolved


def pointer(file, roots, prefix=""):
    safe = local(file, roots)
    if not safe or not safe.is_file() or safe.stat().st_size > 4096:
        return None
    line = safe.read_text(encoding="utf-8").strip()
    if not line.startswith(prefix):
        return None
    return local(file.parent / line[len(prefix):], roots)


def git_checkout(cwd, roots):
    if not roots or not cwd or ".." in path(cwd).parts:
        return None, None
    try:
        current = local(Path(cwd), roots)
        if current and current.is_dir():
            for tree in (current, *current.parents):
                if not any(tree.is_relative_to(root) for root in roots):
                    break
                marker = tree / ".git"
                if not marker.exists():
                    continue
                metadata = local(marker, roots)
                if metadata and metadata.is_file():
                    admin = pointer(marker, roots, "gitdir: ")
                    if not admin or pointer(admin / "gitdir", roots) != metadata:
                        break
                    metadata = pointer(admin / "commondir", roots)
                if (metadata and metadata.name == ".git" and (metadata / "HEAD").is_file()
                        and (metadata / "objects").is_dir() and clean(str(tree)) == str(tree)
                        and clean(str(metadata)) == str(metadata)):
                    return str(metadata.parent), str(tree)
                break
    except (OSError, ValueError, RuntimeError):
        pass
    return None, None


def resolve(db, namespace, mappings, roots):
    if not mappings and not roots:
        return
    cache = {}
    rows = db.execute("""SELECT key,cwd,repo FROM session s JOIN source f ON f.id=s.source
                         WHERE f.namespace=? AND s.cwd IS NOT NULL""", (namespace,))
    for key, cwd, repo in rows.fetchall():
        name, tree = checkout(cwd, mappings)
        if not name and not repo:
            if cwd not in cache:
                cache[cwd] = git_checkout(cwd, roots)
            name, tree = cache[cwd]
        if name:
            db.execute("UPDATE session SET repo=?, worktree=? WHERE key=?", (name, tree, key))
