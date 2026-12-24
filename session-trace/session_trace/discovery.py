import hashlib
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
LOCAL = PROJECT / ".local"


def database_path():
    override = os.getenv("SESSION_TRACE_DB")
    if not override and not (PROJECT / "pyproject.toml").is_file():
        raise ValueError("outside a source checkout, set SESSION_TRACE_DB to a dedicated local index")
    target = Path(override or LOCAL / "index.sqlite3").resolve()
    # Permit only this checkout's ignored directory, never a nested repository.
    parents = target.parents
    if target.is_relative_to(LOCAL):
        parents = parents[:parents.index(PROJECT)]
    synced = [Path(v).resolve() for k, v in os.environ.items() if k.lower().startswith("onedrive") and v]
    if (any((p / ".git").exists() for p in parents)
            or any(target.is_relative_to(p) for p in synced)
            or any(p.lower().startswith(("onedrive", "dropbox", "google drive", "googledrive",
                                         "icloud", "mobile documents", "cloudstorage")) for p in target.parts)
            or target.suffix not in (".sqlite", ".sqlite3", ".db")):
        raise ValueError("use session-trace/.local or a private SQLite file outside repositories and synced folders")
    return target


def inventory(roots, database):
    files, skipped = {}, 0
    for provider, root in roots:
        root = root.resolve()
        if not root.is_dir() or database.is_relative_to(root):
            raise ValueError("source must be an existing directory separate from the index")
        for directory, dirs, names in root.walk(on_error=fail):
            for name in dirs.copy():
                if (directory / name).is_junction():
                    dirs.remove(name)
                    skipped += 1
            for name in names:
                file = directory / name
                if file.suffix.lower() != ".jsonl" or file.is_symlink() or not file.is_file():
                    skipped += 1
                elif file in files and files[file] != (provider, root):
                    raise ValueError("overlapping source roots")
                else:
                    files[file] = provider, root
    return files, skipped


def fail(error):
    raise error


def prefix(stream, size):
    h = hashlib.sha256()
    while size:
        chunk = stream.read(min(size, 1024 * 1024))
        if not chunk:
            return None
        h.update(chunk)
        size -= len(chunk)
    return h


def records(stream, fingerprint):
    while True:
        offset = stream.tell()
        raw = stream.readline()
        if not raw or not raw.endswith(b"\n"):
            stream.seek(offset)
            return
        fingerprint.update(raw)
        yield offset, raw
