import hashlib
import json
import sqlite3
from pathlib import Path

from . import actions, activity, claude, codex, identity, links, local_proof
from .discovery import prefix, records
from .normalize import checkout, clean, digest, label, utc

VERSION = 2
MIGRATION = """
CREATE INDEX incoming ON relationship(target,type);
CREATE INDEX native_ids ON session(native);
CREATE TABLE header(session TEXT PRIMARY KEY REFERENCES session ON DELETE CASCADE, byte INTEGER);
CREATE TABLE delegation(session TEXT REFERENCES session ON DELETE CASCADE, agent TEXT,
 ref TEXT PRIMARY KEY REFERENCES event(ref) ON DELETE CASCADE);
CREATE INDEX delegation_session ON delegation(session);
CREATE TABLE pending_links(source TEXT PRIMARY KEY REFERENCES source ON DELETE CASCADE);
INSERT INTO pending_links SELECT id FROM source;
"""
APP_ID = 0x53545243
ADAPTERS = {"codex": codex.parse, "claude": claude.parse}
SCHEMA = """
CREATE TABLE source(
 id TEXT PRIMARY KEY, namespace TEXT, provider TEXT, root TEXT, path TEXT,
 fingerprint TEXT, checkpoint INTEGER DEFAULT 0, state TEXT DEFAULT 'ready',
 active TEXT, UNIQUE(namespace,provider,path));
CREATE TABLE session(
 key TEXT PRIMARY KEY, source TEXT REFERENCES source ON DELETE CASCADE,
 native TEXT, worker TEXT, start TEXT, end TEXT, cwd TEXT, repo TEXT, worktree TEXT,
 branch TEXT, parent TEXT, fork TEXT, boundary INTEGER);
CREATE INDEX session_source ON session(source);
CREATE TABLE event(
 id INTEGER PRIMARY KEY, ref TEXT UNIQUE, session TEXT REFERENCES session ON DELETE CASCADE,
 byte INTEGER, block INTEGER, timestamp TEXT, role TEXT, kind TEXT, text TEXT,
 tool TEXT, call_id TEXT, outcome TEXT, UNIQUE(session,byte,block));
CREATE INDEX calls ON event(session,call_id) WHERE call_id IS NOT NULL;
CREATE TABLE relationship(
 origin TEXT REFERENCES event(ref) ON DELETE CASCADE,
 target TEXT REFERENCES event(ref) ON DELETE CASCADE,
 type TEXT, evidence TEXT, basis TEXT, PRIMARY KEY(origin,target,type));
CREATE TABLE diagnostic(source TEXT REFERENCES source ON DELETE CASCADE, byte INTEGER, label TEXT, reason TEXT);
CREATE INDEX diagnostics ON diagnostic(source,reason);
CREATE VIRTUAL TABLE words USING fts5(text);
"""


def connect(path, writable=False):
    if writable:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(path.as_uri() + ("?mode=rw" if writable else "?mode=ro"), uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    if writable:
        # Keep a bounded dirty-page cache during evidence backfill. SQLite's
        # default 2 MiB spill can hold an exclusive lock throughout the scan.
        db.execute("PRAGMA cache_size=-65536")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    app = db.execute("PRAGMA application_id").fetchone()[0]
    if writable and not version and not app and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
        with db:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + MIGRATION)
            try:
                db.execute("CREATE VIRTUAL TABLE grams USING fts5(text, tokenize='trigram case_sensitive 1')")
            except sqlite3.OperationalError as exc:
                if "tokenizer" not in str(exc):
                    raise
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={VERSION}")
    elif app == APP_ID and version == 1 and writable:
        with db:
            db.executescript("BEGIN IMMEDIATE;\n" + MIGRATION)
            db.execute(f"PRAGMA user_version={VERSION}")
    elif app != APP_ID or version not in (1, VERSION):
        db.close()
        raise ValueError("unrecognised database or schema version")
    return db


def has_grams(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='grams'").fetchone())


def purge(db):
    db.execute("DELETE FROM words")
    if has_grams(db):
        db.execute("DELETE FROM grams")
    db.execute("DELETE FROM source")


def session(db, source, record, stamp, mappings):
    key = digest(source, record.native, record.worker)
    repo, tree = checkout(record.cwd, mappings)
    db.execute("""
        INSERT INTO session VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(key) DO UPDATE SET
          start=coalesce(session.start,excluded.start), end=coalesce(excluded.end,session.end),
          cwd=coalesce(session.cwd,excluded.cwd), branch=coalesce(session.branch,excluded.branch),
          repo=coalesce(session.repo,excluded.repo),worktree=coalesce(session.worktree,excluded.worktree)
        """, (key, source, record.native, record.worker, stamp, stamp, record.cwd, repo, tree,
              record.branch, record.parent, record.fork, record.boundary))
    return key


def save_event(db, key, offset, raw, stamp, event, grams):
    ref = digest(key, offset, event.block, hashlib.sha256(raw).hexdigest())
    cursor = db.execute("""
        INSERT INTO event(ref,session,byte,block,timestamp,role,kind,text,tool,call_id,outcome)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (ref, key, offset, event.block, stamp, event.role, event.kind, event.text,
         event.tool, event.call, event.outcome))
    if event.text:
        args = (cursor.lastrowid, event.text)
        db.execute("INSERT INTO words(rowid,text) VALUES(?,?)", args)
        if grams:
            db.execute("INSERT INTO grams(rowid,text) VALUES(?,?)", args)


def correlate(db, source):
    db.execute("""DELETE FROM relationship WHERE type='result' AND origin IN
        (SELECT ref FROM event JOIN session ON session.key=event.session WHERE source=?)""", (source,))
    db.execute("""
        INSERT INTO relationship
        SELECT a.ref,b.ref,'result',json_array(a.ref,b.ref),'observed'
        FROM event a JOIN session s ON s.key=a.session
        JOIN event b ON b.session=a.session AND b.call_id=a.call_id
        WHERE s.source=? AND a.kind='call' AND b.kind='result'
          AND (a.byte,a.block)<(b.byte,b.block)
          AND (SELECT count(*) FROM event e WHERE e.session=a.session AND e.call_id=a.call_id)=2
        """, (source,))


def backfill(db, stream, src, worker):
    """Revisit only verified, previously indexed records when upgrading v1."""
    stream.seek(0)
    parse = ADAPTERS[src["provider"]]
    while stream.tell() < src["checkpoint"]:
        offset = stream.tell()
        raw = stream.readline()
        if not raw:
            raise OSError("source changed during migration")
        if b'"session_meta"' not in raw and b'"toolUseResult"' not in raw:
            continue
        try:
            row = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict):
            record = parse(row, None, worker)
            key = digest(src["id"], record.native, record.worker)
            if record.native and db.execute("SELECT 1 FROM session WHERE key=?", (key,)).fetchone():
                links.capture(db, key, row, offset, record)
    db.execute("DELETE FROM pending_links WHERE source=?", (src["id"],))


def ingest(db, namespace, provider, root, file, mappings, grams, git_roots=(), cache=None):
    path = clean(str(file))
    if path != str(file) or clean(str(root)) != str(root):
        raise ValueError("unsafe source path")
    identity = digest(namespace, provider, path)
    # A previous occupant may have moved to an archive and kept its identity.
    while db.execute("SELECT 1 FROM source WHERE id=? AND path<>?", (identity, path)).fetchone():
        identity = digest(identity, path)
    db.execute("""INSERT INTO source(id,namespace,provider,root,path)
                  VALUES(?,?,?,?,?) ON CONFLICT(namespace,provider,path) DO NOTHING""",
               (identity, namespace, provider, str(root), path))
    src = db.execute("SELECT * FROM source WHERE namespace=? AND provider=? AND path=?",
                     (namespace, provider, path)).fetchone()
    sid, active = src["id"], src["active"]
    worker = label(file.stem) if provider == "claude" and "subagents" in file.parts else None
    count = 0
    with file.open("rb") as stream:
        h = prefix(stream, src["checkpoint"])
        if h is None or (src["fingerprint"] and h.hexdigest() != src["fingerprint"]):
            db.execute("UPDATE source SET state='changed' WHERE id=?", (sid,))
            return 0
        if db.execute("SELECT 1 FROM pending_links WHERE source=?", (sid,)).fetchone():
            backfill(db, stream, src, worker)
        for offset, raw in records(stream, h):
            try:
                row = json.loads(raw.decode("utf-8-sig"))
                if not isinstance(row, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                db.execute("INSERT INTO diagnostic VALUES(?,?,?,?)", (sid, offset, "json", "malformed"))
                continue
            record = ADAPTERS[provider](row, active, worker)
            if row.get("timestamp") is not None and not utc(row["timestamp"]):
                record.issue("timestamp", "invalid_time")
            if provider == "codex" and row.get("type") == "session_meta":
                if active and active != record.native:
                    record.issue("session_meta", "multiple_ids")
                active = record.native
            elif provider == "claude" and record.native:
                if active and active != record.native:
                    record.issue("sessionId", "multiple_ids")
                active = record.native
            if record.native and (record.events or row.get("type") in ("session_meta", "turn_context")):
                stamp = utc(row.get("timestamp"))
                key = session(db, sid, record, stamp, mappings)
                for event in record.events:
                    save_event(db, key, offset, raw, stamp, event, grams)
                    count += 1
                links.capture(db, key, row, offset, record)
            elif record.events or row.get("type") == "session_meta":
                record.issue("session", "missing_id")
            db.executemany("INSERT INTO diagnostic VALUES(?,?,?,?)",
                           [(sid, offset, kind, reason) for kind, reason in record.issues])
        checkpoint = stream.tell()
        state = "partial" if stream.read(1) else "ready"
        if count:
            correlate(db, sid)
        if git_roots:
            activity.capture(db, stream, sid, checkpoint, git_roots, cache)
        db.execute("""UPDATE source SET fingerprint=?,checkpoint=?,active=?,state=?,root=? WHERE id=?""",
                   (h.hexdigest(), checkpoint, active, state, str(root), sid))
    return count


def reconcile(db, namespace, files):
    """Only reconnect unique, byte-identical missing files with unchanged names."""
    known, missing, candidates = set(), {}, {}
    for src in db.execute("SELECT * FROM source WHERE namespace=?", (namespace,)).fetchall():
        old = Path(src["path"])
        known.add((src["provider"], old))
        if old.is_file() or src["state"] == "changed":
            continue
        db.execute("UPDATE source SET state='missing' WHERE id=?", (src["id"],))
        if src["checkpoint"]:
            key = (src["provider"], old.name, src["checkpoint"], src["fingerprint"])
            missing.setdefault(key, []).append(src["id"])
    if not missing:
        return
    sizes = {key[:3] for key in missing}
    for file, (provider, root) in files.items():
        key = (provider, file.name, file.stat().st_size)
        if (provider, file) not in known and key in sizes:
            with file.open("rb") as stream:
                fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
            candidates.setdefault((*key, fingerprint), []).append((file, root))
    for key, sources in missing.items():
        matches = candidates.get(key, [])
        if len(sources) == len(matches) == 1:
            file, root = matches[0]
            db.execute("UPDATE source SET path=?,root=? WHERE id=?", (str(file), str(root), sources[0]))


def sync(db, namespace, files, mappings, rebuild=False, git_roots=()):
    grams = has_grams(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if rebuild:
            purge(db)
        reconcile(db, namespace, files)
        for statement in (*activity.SCHEMA, *actions.SCHEMA):
            db.execute(statement)
        previous = db.execute("SELECT coalesce(max(id),0) FROM event").fetchone()[0]
        cache = {}
        added = sum(ingest(db, namespace, provider, root, file, mappings, grams, git_roots, cache)
                    for file, (provider, root) in sorted(files.items()))
        identity.resolve(db, namespace, mappings, git_roots)
        activity.refresh(db, previous)
    if git_roots:
        local_proof.check(db, git_roots)
    return dict(files=len(files), added=added, events=db.execute("SELECT count(*) FROM event").fetchone()[0],
                trigram=grams)


def coverage(db):
    warnings = [dict(row) for row in db.execute(
        "SELECT provider,path,state FROM source WHERE state!='ready' ORDER BY path")]
    warnings.extend(dict(row) for row in db.execute("""
        SELECT provider,label,reason,count(*) AS count FROM diagnostic JOIN source ON source.id=diagnostic.source
        GROUP BY provider,label,reason ORDER BY provider,reason,label"""))
    return warnings
