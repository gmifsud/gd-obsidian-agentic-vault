"""Read-only lexical investigations. Scores rank leads, never completion."""
from collections import defaultdict
from itertools import groupby
import re

from . import actions, activity, links, query

LIMIT = 20
MAX_TERMS = 12
STAGES = {
    "Compare": r"compar\w*|diffs?|parity|divergen\w*|branches",
    "Shared scope": r"shar(?:e|ed|ing)|common|applicab\w*|both (?:orgs?|repos?)",
    "Slice": r"slic(?:e|es|ed|ing)",
    "Port or fork": r"fork\w*|port(?:s|ed|ing)?|backport\w*|cherry[ -]?pick\w*",
    "Review": r"review\w*|quality|audit\w*",
    "Test": r"tests?|tested|testing|builds?|validat\w*|verif\w*",
    "Push": r"push(?:ed|es|ing)?",
}
STAGE_WORDS = {name: re.compile(r"\b(?:" + pattern + r")\b", re.I) for name, pattern in STAGES.items()}
STOP = set("""the this that then those and for all alll from into are was were
with you your before after doing done want find show sessions session between
about where when what which if how does did shared change changes seeing
see therefore requires required needs need proceeding proceed checking check
across please have has had onto both branch branches our history whether work
same over left pending should would could out there their through just can""".split())
WORD = re.compile(r"[^\W_]+")
FIELDS = query.FIELDS + ",e.text"
INTENT_BONUS = 15
CO_OCCURRENCE = 10
SUPPORT_CAP = 5
MAX_EVIDENCE = 16
TRANSFER_STAGES = {"Slice", "Port or fork"}
TRANSFER_BONUS = 4
RETROSPECTIVE = re.compile(
    r"\b(?:find|search|locate|retrieve|show|list)\b.{0,70}?\b(?:sessions?|conversations?|chats?|transcripts?)\b",
    re.I,
)


def tokens(text):
    return [w for w in WORD.findall(text.casefold()) if len(w) >= 3 and w not in STOP]


def stages(text):
    return [name for name, pattern in STAGE_WORDS.items() if pattern.search(text)]


def compact(row, start=0):
    item = dict(row)
    text = item.pop("text")
    start = max(start - 55, 0)
    item["snippet"] = ("…" if start else "") + text[start:start + 190] + ("…" if start + 190 < len(text) else "")
    return item


def workflow(db, term, *, limit=LIMIT, offset=0, **filters):
    """Use the least frequent indexed subject as a pivot, then rank stage co-occurrence."""
    if not term.strip() or len(term) > 512:
        raise ValueError("Provide a workflow description up to 512 characters")
    concepts = stages(term)
    words = list(dict.fromkeys(w for w in tokens(term) if not stages(w)))[:MAX_TERMS]
    if not words:
        raise ValueError("Include a project, component or ticket in the workflow")
    frequencies = {}
    for word in words:
        count = db.execute("SELECT count(*) FROM words WHERE words MATCH ?", (query.phrase(word),)).fetchone()[0]
        if count:
            frequencies[word] = count
    if not frequencies:
        return []
    pivot = min(frequencies, key=frequencies.get)
    where = ["f.state!='changed'", "e.kind='message'"]
    args = []
    activity.restrict(db, where, args, filters.get("repo"), filters.get("involvement", "primary"))
    actions.restrict(db, where, args, filters.get("repo"), filters.get("action"))
    for field, op, name in (("f.provider", "=", "provider"),
                            ("s.branch", "=", "branch"), ("e.role", "=", "role"),
                            ("e.kind", "=", "kind"), ("e.timestamp", ">=", "since"),
                            ("e.timestamp", "<", "until")):
        if filters.get(name):
            where.append(field + op + "?")
            args.append(filters[name])
    # Include adjacent discussion across the same scoped session even when the
    # specific project is named in only one of its messages.
    sql = f"""WITH candidates AS (
        SELECT DISTINCT e.session FROM words JOIN event e ON e.id=words.rowid
        WHERE words MATCH ? AND e.kind='message')
        SELECT {FIELDS} FROM {query.TABLES} JOIN candidates c ON c.session=e.session
        WHERE {' AND '.join(where)} ORDER BY e.session,e.byte,e.block"""
    results = []
    for _, rows in groupby(db.execute(sql, [query.phrase(pivot), *args]), key=lambda r: r["session"]):
        evidence, subjects = {}, set()
        main, best, support = None, (-1, -1), set()
        lookups = 0
        milestones = []
        for row in rows:
            text = row["text"]
            # A request to find earlier sessions isn't a second attempt at the work.
            if row["role"] == "user" and RETROSPECTIVE.search(text[:300]):
                lookups += 1
                continue
            present = set(WORD.findall(text.casefold())).intersection(words)
            if not present:
                continue
            subjects.update(present)
            matched = [name for name in concepts if STAGE_WORDS[name].search(text)]
            # Direct requests distinguish the user's intent from assistant recaps.
            bonus = INTENT_BONUS if concepts and row["role"] == "user" and len(matched) >= 2 else 0
            # Transfer vocabulary is more specific than general branch/review language.
            transfer = TRANSFER_BONUS * len(TRANSFER_STAGES.intersection(matched))
            strength = (int(pivot in present), CO_OCCURRENCE * (len(present) + len(matched)) + bonus + transfer)
            if strength > best:
                best = strength
                main = compact(row, text.casefold().find(pivot))
                main_stages = matched
            if len(matched) >= 2:
                if pivot in present:
                    support.add(text)
                pos = STAGE_WORDS[matched[0]].search(text).start()
                milestones.append((strength, dict(compact(row, pos), stages=matched)))
            for name in matched:
                if name not in evidence or strength > evidence[name][0]:
                    pos = STAGE_WORDS[name].search(text).start()
                    evidence[name] = (strength, compact(row, pos))
        if not main or pivot not in subjects or (concepts and not evidence):
            continue
        if len(words) > 1 and len(subjects) < 2:
            continue
        by_ref = {main["ref"]: dict(main, stages=list(main_stages))}
        for name, (_, item) in evidence.items():
            entry = by_ref.setdefault(item["ref"], dict(item, stages=[]))
            if name not in entry["stages"]:
                entry["stages"].append(name)
        # One message can be a pasted handoff. Cap recurrence to avoid rewarding length.
        for _, item in sorted(milestones, key=lambda pair: pair[0], reverse=True):
            if len(by_ref) >= MAX_EVIDENCE:
                break
            by_ref[item["ref"]] = item
        score = best[1] + len(evidence) * 2 + len(subjects) + min(len(support), SUPPORT_CAP)
        main.update(score=score, pivot=pivot, subjects=sorted(subjects), basis="inferred", lookups=lookups,
                    stages=list(evidence), gaps=[n for n in concepts if n not in evidence],
                    evidence=sorted(by_ref.values(), key=lambda e: (e["byte"], e["block"])))
        results.append(main)
    results.sort(key=lambda hit: (-hit["score"], hit["session"]))
    return results[offset:offset + limit]


SIGNALS = {
    "ticket": re.compile(r"\b[A-Z][A-Z0-9]{1,11}-\d{1,9}\b|(?i:\bAB#\d+|\b(?:ticket|work item)\s+#?\d{3,9}\b)"),
    "commit": re.compile(r"(?<![\w-])(?=[a-f0-9]*[a-f])(?=[a-f0-9]*\d)[a-f0-9]{7,40}(?![\w-])", re.I),
    "file": re.compile(r"(?<![\w.-])(?:[\w.-]+[/\\])*[\w.-]+\.(?:cs|csproj|ts|tsx|js|py|sql|ya?ml|json|md|go|rs|java|sh|ps1)\b", re.I),
    "error": re.compile(r"\b(?:[a-zA-Z][\w.]+(?:Exception|Error)|(?:CS|TS|NU|MSB|NETSDK|SQL|ERR)[-_]?\d{3,6}|EACCES|ECONNREFUSED|ETIMEDOUT)\b"),
}
WEIGHT = {"ticket": 100, "commit": 100, "file": 30, "error": 30, "text": 8, "repository": 1}


def signals(text):
    result = {}
    for name, pattern in SIGNALS.items():
        for match in pattern.finditer(text):
            value = match[0].casefold().replace("\\", "/")
            result.setdefault((name, value), match.start())
    return result


def related(db, ref, limit=LIMIT):
    anchor = db.execute(f"""SELECT {FIELDS} FROM {query.TABLES}
        WHERE e.ref=? AND f.state!='changed'""", (ref,)).fetchone()
    if not anchor:
        return [], []
    recorded = links.connections(db, anchor["session"])
    if anchor["kind"] != "message":
        return recorded, []
    source = signals(anchor["text"])
    terms = list(dict.fromkeys(tokens(anchor["text"])))
    # Bound query work for very long pasted plans. Search typed keys first.
    seeds = [value for _, value in list(source)[:32]]
    words = sorted(terms, key=lambda w: -len(w))[:16]
    seeds.extend(words)
    if not seeds:
        return recorded, []
    expression = " OR ".join(query.phrase(s) for s in seeds)
    rows = db.execute(f"""SELECT {FIELDS} FROM {query.TABLES} JOIN words ON words.rowid=e.id
        WHERE words MATCH ? AND e.kind='message' AND e.session<>? AND f.state!='changed'
        ORDER BY e.session,e.byte,e.block""", (expression, anchor["session"]))
    matches = defaultdict(dict)
    for row in rows:
        other = signals(row["text"])
        shared = sorted(source.keys() & other.keys())
        overlap = set(words).intersection(tokens(row["text"]))
        if len(overlap) >= 3 and any(len(w) >= 6 for w in overlap):
            shared.append(("text", ", ".join(sorted(overlap)[:5])))
        if not shared:
            continue
        reasons = matches[row["session"]]
        for kind, value in shared:
            if kind not in reasons:
                reasons[kind] = (value, row, other.get((kind, value), 0))
        if anchor["repo"] and anchor["repo"] == row["repo"] and anchor["namespace"] == row["namespace"]:
            reasons.setdefault("repository", (row["repo"], row, 0))
    inferred = []
    for reasons in matches.values():
        ordered = sorted(reasons, key=lambda k: (-WEIGHT[k], k))
        _, primary, pos = reasons[ordered[0]]
        item = compact(primary, pos)
        item.update(basis="inferred", score=sum(WEIGHT[k] for k in ordered),
                    reasons=[dict(type=k, value=reasons[k][0], source_ref=ref,
                                  target_ref=reasons[k][1]["ref"]) for k in ordered])
        inferred.append(item)
    inferred.sort(key=lambda hit: (-hit["score"], hit["session"]))
    return recorded, inferred[:limit]
