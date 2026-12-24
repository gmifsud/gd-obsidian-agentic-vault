"""Local, extractive briefs. Reported outcomes never write review decisions."""
from contextlib import closing
import re
import sqlite3

from . import followups
from .normalize import clean
from .query import phrase

PINS = """CREATE TABLE IF NOT EXISTS brief_source(
    track TEXT NOT NULL, ref TEXT NOT NULL, PRIMARY KEY(track,ref))"""
PENDING = re.compile(r"^(?:(?:pending|outstanding|todo|next steps?|still pending|follow[- ]?up|remaining)\s*[:–-]\s*|(?:we |i )?still need to |we need to )(.+)", re.I)
CHECK = re.compile(r"\b(?:build|tests?|suite|checks?|pytest)\b.*\b(?:passed|failed|skipped|green|succeeded)\b|\b\d+ (?:passed|failed|skipped)\b", re.I)
DONE = re.compile(r"\b(?:resolved|completed|fixed|merged|deployed|published|pushed|passed|closed|implemented|shipped|succeeded)\b", re.I)
OPEN = re.compile(r"\b(?:pending|outstanding|unresolved|failed|blocked|reopened|regressed|broken|incomplete|still failing|not (?:yet )?(?:resolved|fixed|done|completed|merged|pushed))\b", re.I)
UNCERTAIN = re.compile(r"\b(?:if|would|could|should|might|maybe|never|not|no|cannot|can|will|must|whether|please|verify|check|without|unless|before|unverified|previously|wasn't|isn't|hasn't|didn't)\b|[?]", re.I)
NOISE = re.compile(r"^(?:<|[{[]|# AGENTS|You are |(?:system|developer):|https?://)", re.I)
STOP = set("the and that this with from into need next please still should have will then after before these those check verify pending tests test build fix update".split())
MAX_MESSAGES = 120
MAX_ACTIONS = 6


def parts(text):
    for line in re.split(r"(?<=[.!?])\s+|\s+(?=[•]|[-*] |\d+[.)] )", text[:6000]):
        line = re.sub(r"^(?:\d+[.)]|[-*•#]+)\s*", "", line.strip()).strip("* ")
        if len(line) >= 5 and not NOISE.match(line):
            yield line


def keywords(text):
    words = re.findall(r"[\w]+(?:[.-][\w]+)*", text.lower())
    return list(dict.fromkeys(w for w in words if len(w) >= 3 and w not in STOP and not w.isdigit()))


def messages(db, refs):
    sessions = set()
    rows = []
    for ref in refs:
        start = followups.anchor(db, ref)
        if not start or start["session"] in sessions:
            continue
        sessions.add(start["session"])
        # Keep the first goal, selected anchor and most recent discussion even on long threads.
        rows.extend(db.execute("""SELECT ref,role,timestamp,substr(text,1,6000) AS text FROM event
            WHERE session=? AND kind='message' AND role IN ('user','assistant') AND timestamp IS NOT NULL
            ORDER BY CASE WHEN ref=? THEN 0 WHEN id=(SELECT min(id) FROM event
            WHERE session=? AND role='user' AND kind='message') THEN 1 ELSE 2 END,
            byte DESC,block DESC LIMIT ?""", (start["session"], ref, start["session"], MAX_MESSAGES)))
    return sorted(rows, key=lambda row: (row["timestamp"], row["ref"]))


def generate(index, path, data):
    track = clean(followups.field(data, "track", 80))
    refs = list(dict.fromkeys(data.get("refs", "").split(",")))
    if not track or not 1 <= len(refs) <= 3 or any(not followups.anchor(index, r) for r in refs):
        raise ValueError
    target = path.with_name(path.name + ".reviews.sqlite3")
    if target.is_symlink() or target.resolve() == path.resolve():
        raise ValueError
    rows = messages(index, refs)
    with closing(sqlite3.connect(target)) as db:
        db.executescript(followups.SCHEMA + PINS + ";")
        with db:
            db.execute("BEGIN IMMEDIATE")
            prior = {r[0] for r in db.execute("SELECT ref FROM brief_source WHERE track=?", (track,))}
            if prior == set(refs):
                return {"track": track}
            if prior or db.execute("SELECT 1 FROM finding WHERE track=?", (track,)).fetchone():
                raise followups.Conflict
            db.executemany("INSERT INTO brief_source VALUES (?,?)", [(track, r) for r in refs])
            seen = set()
            for row in reversed(rows):
                for sentence in parts(row["text"]):
                    match = PENDING.match(sentence)
                    if not match or len(seen) >= MAX_ACTIONS:
                        continue
                    title = match[1][:140].strip()
                    words = keywords(title)
                    if not words or title.casefold() in seen or title.lower() in ("none", "nothing", "no issues"):
                        continue
                    seen.add(title.casefold())
                    followups.record(index, db, dict(track=track, title=title, origin=row["ref"],
                        terms=", ".join(w[:26] for w in words[:5]),
                        note="Extracted from an explicit follow-up. Check the source and later reports."))
    return {"track": track}


def compose(index, track, refs, findings):
    rows = messages(index, refs)
    objective = quality = delivery = ""
    timeline = []
    for row in rows:
        for sentence in parts(row["text"]):
            title = ""
            if PENDING.match(sentence):
                title = "Follow-up mentioned"
            elif CHECK.search(sentence):
                title = "Reported check"
            elif DONE.search(sentence) and not UNCERTAIN.search(sentence) and not OPEN.search(sentence):
                title = "Reported progress"
            elif row["role"] == "user" and len(sentence)>=12:
                title = "Original request"
            if title:
                timeline.append(dict(date=row["timestamp"][:10], title=title,
                                     text=sentence[:320], ref=row["ref"], stamp=row["timestamp"]))
    scope = set(keywords(track))
    for item in findings:
        scope.update(keywords(item["terms"]))
        if item["update"]:
            report = item["update"]
            timeline.append(dict(date=report["date"], title=report["status"], text=report["text"],
                                 ref=report["ref"], stamp=report["stamp"]))
        if item["evidence"] and item["available"]:
            evidence = followups.anchor(index,item["evidence"])
            timeline.append(dict(date=evidence["timestamp"][:10], title="Review · "+item["status"],
                                 text=item["note"], ref=item["evidence"], stamp=evidence["timestamp"]))
    timeline.sort(key=lambda t:t["stamp"])
    def score(step):
        return len(scope.intersection(keywords(step["text"])))
    def best(kind):
        entries = [t for t in timeline if t["title"] == kind]
        if kind != "Original request":
            entries.reverse()
        return max(entries,key=score,default=None)
    goal, progress, check = map(best, ("Original request","Reported progress","Reported check"))
    objective = goal["text"] if goal else ""
    delivery = progress["text"] if progress else ""
    quality = check["text"] if check else ""
    pinned = [s for s in (goal,progress,check) if s]
    chosen = {s["ref"]:s for s in pinned}
    for step in reversed(timeline):
        if len(chosen)>=10:
            break
        if step["title"]!="Original request":
            chosen.setdefault(step["ref"],step)
    timeline = sorted(chosen.values(),key=lambda t:t["stamp"])
    if not objective and findings:
        objective = findings[0]["title"]
    dates = sorted({row["timestamp"][:10] for row in rows}|{t["date"] for t in timeline})
    return dict(track=track, generated=True, date=" – ".join(dict.fromkeys(dates[:1]+dates[-1:])),
                objective=objective or "No dated request found in the selected sessions.",
                headline="Reported progress" if delivery else "No clear completion statement found",
                delivery=delivery or "Inspect the source sessions before drawing a conclusion.",
                quality=quality or "No explicit test or build result found in the sampled messages.",
                timeline=timeline, sources=[r for r in refs if followups.anchor(index,r)])


PUBLICATION = re.compile(r"\b(?:publish|push)\b",re.I)
PUBLISHED = re.compile(r"\b(?:published|pushed)\b",re.I)
LOCAL_ONLY = re.compile(r"\b(?:local|unpublished|uncommitted|unpushed|draft|recap|summary)\b",re.I)
CLAUSE = re.compile(r"\s+(?:and|but|while|whereas|from|although|yet)\s+|[,;]",re.I)


def publication_match(line, terms):
    """Keep the named transfer and the publishing verb in the same clause."""
    if LOCAL_ONLY.search(line):
        return False
    for clause in CLAUSE.split(line):
        if PUBLISHED.search(clause) and any(
                re.search(r"\b"+re.escape(t)+r"\b", clause, re.I) for t in terms):
            return True
    return False


def update(index, item, start):
    """Match the subject and outcome in the same sentence, never just adjacent events."""
    if not start or item["status"] not in ("pending", "confirmed"):
        return None
    terms = [t.strip() for t in item["terms"].split(",")]
    subject = set(keywords(item["title"]))
    match = " OR ".join(phrase(t) for t in terms)
    after = start["timestamp"]
    if item.get("revision",1)>1 and item.get("stamp"):
        after = max(after,item["stamp"])
    hits = index.execute("""SELECT e.ref,e.timestamp,e.role,substr(e.text,1,6000) AS text
        FROM words JOIN event e ON e.id=words.rowid JOIN session s ON s.key=e.session
        JOIN source f ON f.id=s.source WHERE words MATCH ? AND e.timestamp>?
        AND e.session<>? AND f.state='ready' AND e.kind='message' AND e.role IN ('user','assistant')
        ORDER BY e.timestamp DESC,e.byte DESC,e.block DESC,e.ref LIMIT 80""", (match,after,start["session"]))
    for hit in hits:
        for line in reversed(list(parts(hit["text"]))):
            tokens = set(keywords(line))
            common = subject & tokens
            if not any(set(keywords(t)) and set(keywords(t)) <= tokens for t in terms):
                continue
            named = any(len(t)>=7 and re.search(r"[a-z][A-Z]",t) and t.lower() in common
                        for t in terms)
            if not named and len(common)<2 and not any(re.search(r"\d|[.-]", t) and len(t)>=5 for t in common):
                continue
            if "?" in line or len(line)>320:
                continue
            outcome = re.sub(r"\b(?:0|zero|no) (?:failed|failures|errors)\b", "", line, flags=re.I)
            if OPEN.search(outcome):
                status = "Reported open"
            elif DONE.search(outcome) and not UNCERTAIN.search(outcome):
                if PUBLICATION.search(item["title"]) and not publication_match(outcome,terms):
                    continue
                status = "Reported resolved"
            else:
                continue
            return dict(ref=hit["ref"], date=hit["timestamp"][:10], role=hit["role"],
                        status=status, text=line, stamp=hit["timestamp"])
    return None
