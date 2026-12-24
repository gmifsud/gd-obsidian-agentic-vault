"""Read the latest decisions, optional authored account and automatic evidence."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from . import automatic
from .followups import anchor


def version(path):
    files = [path.with_name(path.name + suffix) for suffix in
             ("", "-wal", ".reviews.sqlite3", ".brief.json")]
    return "-".join(str(f.stat().st_mtime_ns) if f.exists() else "0" for f in files)


def read(index, path: Path, track="", generate=False):
    config = path.with_name(path.name + ".brief.json")
    ledger = path.with_name(path.name + ".reviews.sqlite3")
    if ledger.is_symlink() or not ledger.is_file():
        return None
    case = {}
    if config.is_file() and not config.is_symlink() and config.stat().st_size <= 65536:
        try:
            candidate = json.loads(config.read_text(encoding="utf-8-sig"))
            if (isinstance(candidate, dict) and isinstance(candidate.get("track"), str)
                    and isinstance(candidate.get("timeline"), list)):
                case = candidate
        except ValueError:
            pass
    with closing(sqlite3.connect(ledger.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        pins = db.execute("SELECT 1 FROM sqlite_master WHERE name='brief_source'").fetchone()
        tracks = {r[0] for r in db.execute("SELECT DISTINCT track FROM finding")}
        if pins:
            tracks.update(r[0] for r in db.execute("SELECT DISTINCT track FROM brief_source"))
        if not tracks:
            return None
        authored = case.get("track")
        if not track:
            track = authored if authored in tracks else min(tracks)
        if track not in tracks:
            raise ValueError
        refs = [r[0] for r in db.execute("SELECT ref FROM brief_source WHERE track=? ORDER BY ref",
                                         (track,))] if pins else []
        rows = db.execute("""SELECT id,title,origin,status,note,revision,evidence,terms,stamp,
            (SELECT note FROM decision WHERE finding=f.id AND revision=1) AS initial
            FROM finding f JOIN decision d ON f.id=d.finding
            WHERE track=? AND revision=(SELECT max(revision) FROM decision WHERE finding=f.id)
            ORDER BY id""", (track,)).fetchall()
    findings = []
    for row in rows:
        item = dict(row)
        start = anchor(index, row["origin"])
        item["available"] = bool(start and (not row["evidence"] or anchor(index,row["evidence"])))
        item["update"] = automatic.update(index,item,start)
        findings.append(item)
    if generate or track != authored:
        refs = list(dict.fromkeys(refs + [r["origin"] for r in rows]))
        case = automatic.compose(index,track,refs,findings)
    for step in case["timeline"]:
        if not isinstance(step, dict) or not isinstance(step.get("ref", ""), str):
            raise ValueError
        ref = step.get("ref", "")
        if not re.fullmatch("[0-9a-f]{64}", ref) or not anchor(index, ref):
            step["ref"] = None
    return dict(case=case, findings=findings, tracks=sorted(tracks), authored=authored==track)
