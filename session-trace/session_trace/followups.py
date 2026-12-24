"""Private review ledger. No writes to the search index or transcript copies."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

from .query import phrase

STATES = ("pending", "confirmed", "resolved", "superseded")
LIMIT = 12
SCHEMA = """
CREATE TABLE IF NOT EXISTS finding(
 id INTEGER PRIMARY KEY, track TEXT, title TEXT, origin TEXT, terms TEXT,
 UNIQUE(track,title,origin));
CREATE TABLE IF NOT EXISTS decision(
 finding INTEGER REFERENCES finding(id), revision INTEGER, status TEXT,
 note TEXT, evidence TEXT, stamp TEXT, PRIMARY KEY(finding,revision));
"""


class Conflict(Exception):
    pass


def anchor(db, ref):
    row = db.execute("""SELECT ref,e.session,timestamp,f.state,s.native,f.provider
        FROM event e JOIN session s ON s.key=e.session JOIN source f ON f.id=s.source
        WHERE ref=?""", (ref,)).fetchone()
    return dict(row) if row and row["timestamp"] and row["state"] != "changed" else None


def leads(db, origin, terms):
    match = " OR ".join(phrase(t.strip()) for t in terms.split(","))
    rows = db.execute("""WITH hits AS (
        SELECT e.ref,e.timestamp,e.session,e.role,e.kind,s.native,f.provider,f.state,
        row_number() OVER (PARTITION BY e.session ORDER BY e.timestamp DESC,e.ref) AS rn,
        count(*) OVER (PARTITION BY e.session) AS matches
        FROM words JOIN event e ON e.id=words.rowid JOIN session s ON s.key=e.session
        JOIN source f ON f.id=s.source
        WHERE words MATCH ? AND e.timestamp>? AND e.session<>? AND f.state!='changed')
        SELECT * FROM hits WHERE rn=1 ORDER BY timestamp DESC,ref LIMIT ?""",
        (match, origin["timestamp"], origin["session"], LIMIT + 1)).fetchall()
    hits = []
    for row in rows[:LIMIT]:
        snippet = db.execute("""SELECT snippet(words,0,'','','…',24) FROM words
            WHERE rowid=(SELECT id FROM event WHERE ref=?) AND words MATCH ?""",
                             (row["ref"], match)).fetchone()[0]
        hits.append(dict(row, excerpt=snippet[:320]))
    return hits, len(rows) > LIMIT


def field(data, name, maximum):
    value = data.get(name, "").strip()
    if not value or len(value) > maximum or "\0" in value:
        raise ValueError
    return value


def record(index, ledger, data):
    note = field(data, "note", 600)
    if "id" not in data:
        terms = field(data, "terms", 180)
        if len(terms.split(",")) > 6 or any(not re.search(r"\w", t) for t in terms.split(",")):
            raise ValueError
        origin = field(data, "origin", 64)
        if not anchor(index, origin):
            raise ValueError
        try:
            key = ledger.execute("INSERT INTO finding(track,title,origin,terms) VALUES(?,?,?,?)",
                                 (field(data, "track", 80), field(data, "title", 140),
                                  origin, terms)).lastrowid
        except sqlite3.IntegrityError as exc:
            raise Conflict from exc
        revision, status, evidence = 0, "pending", ""
    else:
        key, revision = int(data["id"]), int(data.get("revision", "0"))
        row = ledger.execute("""SELECT origin,max(revision) FROM finding JOIN decision
            ON id=finding WHERE id=? GROUP BY id""", (key,)).fetchone()
        if not row or revision != row[1]:
            raise Conflict
        status = data.get("status")
        evidence = data.get("evidence", "").strip()
        if status not in STATES:
            raise ValueError
        if evidence or status != "pending":
            start, end = anchor(index, row[0]), anchor(index, evidence)
            if (not start or not end or start["session"] == end["session"]
                    or end["timestamp"] <= start["timestamp"] or end["state"] != "ready"):
                raise ValueError
    ledger.execute("INSERT INTO decision VALUES(?,?,?,?,?,?)",
                   (key, revision + 1, status, note, evidence, datetime.now(timezone.utc).isoformat()))
    return {"id": key}


def board(index, ledger):
    items = []
    for row in ledger.execute("SELECT * FROM finding ORDER BY id"):
        item = dict(row)
        history = [dict(d) for d in ledger.execute(
            "SELECT * FROM decision WHERE finding=? ORDER BY revision DESC", (row["id"],))]
        for d in history:
            d["citation"] = anchor(index, d["evidence"]) if d["evidence"] else None
        origin = anchor(index, row["origin"])
        hits, more = leads(index, origin, row["terms"]) if origin else ([], False)
        items.append(dict(item, start=origin, history=history, hits=hits, more=more))
    return dict(items=items, latest=index.execute("SELECT max(timestamp) FROM event").fetchone()[0])


def handle(index, path: Path, data, write=False):
    target = path.with_name(path.name + ".reviews.sqlite3")
    if target.is_symlink() or target.resolve() == path.resolve():
        raise ValueError
    if not write and not target.exists():
        return dict(items=[], latest=None)
    with closing(sqlite3.connect(target)) as ledger:
        ledger.row_factory = sqlite3.Row
        if write:
            ledger.executescript(SCHEMA)
        with ledger:
            ledger.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            return record(index, ledger, data) if write else board(index, ledger)
