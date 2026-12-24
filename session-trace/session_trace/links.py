"""Use identity evidence only. A navigation anchor is distinct from a link's evidence."""
from pathlib import Path

from .normalize import label


def capture(db, key, row, offset, record):
    if row.get("type") == "session_meta":
        db.execute("INSERT OR IGNORE INTO header VALUES(?,?)", (key, offset))
        return
    metadata = row.get("toolUseResult")
    if row.get("type") != "user" or not isinstance(metadata, dict) or record.worker:
        return
    agent = label(metadata.get("agentId"))
    results = [e for e in record.events if e.kind == "result"]
    if agent and len(results) == 1:
        db.execute("""INSERT OR IGNORE INTO delegation
                      SELECT session,?,ref FROM event WHERE session=? AND byte=? AND block=?""",
                   (agent, key, offset, results[0].block))


def connections(db, session):
    rows = db.execute("""
        SELECT s.*,f.path,f.provider,f.state,h.byte AS header_byte,
          (SELECT ref FROM event WHERE session=s.key ORDER BY byte,block LIMIT 1) AS anchor
        FROM session s JOIN source f ON f.id=s.source LEFT JOIN header h ON h.session=s.key
        WHERE f.state!='changed' AND (f.namespace,f.provider)=(
            SELECT namespace,provider FROM source JOIN session ON source.id=session.source WHERE key=?)
        """, (session,))
    nodes = {r["key"]: r for r in rows}
    here = nodes.get(session)
    if not here:
        return []
    output = []

    def add(source, target, kind, evidence, candidates, preferred=False):
        if session not in (source, target):
            return
        peer = nodes.get(target if source == session else source)
        if peer is None or not peer["anchor"]:
            basis = "unavailable"
        elif candidates > 1:
            basis = "ambiguous"
        else:
            basis = "observed"
        output.append(dict(type=kind, direction="out" if session == source else "in",
                           basis=basis, evidence=evidence, candidates=candidates,
                           layout_agrees=preferred, peer=dict(peer) if peer else None))

    if here["provider"] == "codex":
        by_native = {}
        for node in nodes.values():
            by_native.setdefault(node["native"], []).append(node["key"])
        for key, node in nodes.items():
            for field in ("parent", "fork"):
                native = node[field]
                if not native:
                    continue
                possible = [k for k in by_native.get(native, []) if k != key]
                for peer in possible or [None]:
                    add(key, peer, field, dict(native=native, byte=node["header_byte"],
                        source=node["path"], boundary=node["boundary"] if field == "fork" else None),
                        len(possible))
    else:
        delegates = db.execute("""SELECT d.session,d.agent,d.ref FROM delegation d JOIN session s
            ON s.key=d.session WHERE s.native=?""", (here["native"],))
        agents = {}
        for source, agent, ref in delegates:
            if source in nodes:
                agents.setdefault(agent, {}).setdefault(source, []).append(ref)
        workers = {}
        for key, node in nodes.items():
            if node["native"] == here["native"] and node["worker"]:
                workers.setdefault(node["worker"], []).append(key)
        for agent in sorted(agents.keys() | workers.keys()):
            parents, children = agents.get(agent, {}), workers.get(agent, [])
            for parent in parents or [None]:
                for child in children or [None]:
                    preferred = bool(parent and child and Path(nodes[parent]["path"]).with_suffix("")
                                     == Path(nodes[child]["path"]).parent.parent)
                    add(parent, child, "worker", dict(agent=agent, refs=parents.get(parent, [])),
                        len(parents) * len(children), preferred)
    return output
