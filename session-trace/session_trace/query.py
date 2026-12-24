from .store import has_grams
from . import actions, activity

FIELDS = """e.ref,e.session,s.native,s.worker,f.provider,f.namespace,f.path,f.state,
            s.repo,s.worktree,s.cwd,s.branch,e.timestamp,e.role,e.kind,e.byte,e.block,
            e.tool,e.call_id,e.outcome"""
TABLES = """event e JOIN session s ON e.session=s.key JOIN source f ON f.id=s.source"""
EMPTY = "no matching evidence in indexed sources"


def phrase(text):
    return '"' + text.replace('"', '""') + '"'


def excerpt(text, term):
    pos = text.index(term)
    end = pos + len(term)
    return (("..." if pos > 48 else "") + text[max(pos - 48, 0):pos] + "[[" + term + "]]"
            + text[end:end + 48] + ("..." if len(text) > end + 48 else ""))


def search(db, term, *, literal=False, fts=False, group=None, repo=None, branch=None,
           role=None, kind=None, since=None, until=None, provider=None, limit=None, offset=0,
           involvement="primary", action=""):
    if (not term and limit is None) or "\x00" in term:
        raise ValueError("provide a nonempty query")
    filters, args = ["f.state!='changed'"], []
    join = ""
    if not term:
        snippet = "substr(e.text,1,160)"
    elif literal:
        snippet = "e.text"
        if len(term) >= 3 and has_grams(db):
            join = " JOIN grams ON grams.rowid=e.id"
            filters.append("grams MATCH ?")
            args.append(phrase(term))
        filters.append("instr(e.text,?)>0")
        args.append(term)
    else:
        snippet = "snippet(words,0,'[[',']]','...',24)"
        join = " JOIN words ON words.rowid=e.id"
        filters.append("words MATCH ?")
        args.append(term if fts else phrase(term))
    activity.restrict(db, filters, args, repo, involvement)
    actions.restrict(db, filters, args, repo, action)
    for op, value in (("s.branch=", branch), ("f.provider=", provider)):
        if value is not None:
            filters.append(op + "?")
            args.append(value)
    events = []
    for op, value in (("e.role=", role), ("e.kind=", kind), ("e.timestamp>=", since),
                      ("e.timestamp<", until)):
        if value is not None:
            events.append(op + "?")
            args.append(value)
    order = "ORDER BY s.start DESC,s.key,e.byte,e.block"
    if not term:
        # Seek the first qualifying event per session, without materialising all bodies.
        criteria = " AND ".join(["e.session=s.key", *events])
        sql = f"""SELECT {FIELDS},{snippet} AS snippet FROM session s JOIN source f ON f.id=s.source
                  JOIN event e WHERE {' AND '.join(filters)}
                  AND e.id=(SELECT e.id FROM event e WHERE {criteria} ORDER BY e.byte,e.block LIMIT 1)
                  {order}"""
    else:
        filters.extend(events)
        sql = f"""SELECT {FIELDS},{snippet} AS snippet FROM {TABLES}{join}
                  WHERE {' AND '.join(filters)} {order}"""
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        args.extend([limit, offset])
    results, groups = [], {}
    for row in db.execute(sql, args):
        hit = dict(row)
        if literal and term:
            hit["snippet"] = excerpt(hit["snippet"], term)
        if group:
            groups.setdefault(hit["session"], dict(session=hit["session"], provider=hit["provider"],
                                                   native=hit["native"], events=[]))["events"].append(hit)
        else:
            results.append(hit)
    return list(groups.values()) if group else results


def trace(db, ref, before=5, after=10):
    anchor = db.execute("SELECT session,byte,block FROM event WHERE ref=?", (ref,)).fetchone()
    if not anchor:
        return []
    if min(before, after) < 0:
        raise ValueError("window sizes must be nonnegative")
    query = f"""SELECT {FIELDS}, e.text,
                coalesce(outgoing.target,incoming.origin) AS paired_ref
                FROM {TABLES}
                LEFT JOIN relationship outgoing ON outgoing.origin=e.ref AND outgoing.type='result'
                LEFT JOIN relationship incoming ON incoming.target=e.ref AND incoming.type='result'
                WHERE e.session=? AND f.state!='changed' AND (e.byte,e.block) """
    prior = db.execute(query + "< (?,?) ORDER BY e.byte DESC,e.block DESC LIMIT ?", (*anchor, before))
    following = db.execute(query + ">= (?,?) ORDER BY e.byte,e.block LIMIT ?", (*anchor, after + 1))
    return [dict(row) for row in [*reversed(prior.fetchall()), *following]]
