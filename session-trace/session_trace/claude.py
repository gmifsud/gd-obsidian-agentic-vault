from .normalize import Event, Record, clean, label


def parse(row, active, worker):
    role = row.get("type")
    record = Record()
    if role not in ("user", "assistant"):
        return record.issue(role, "excluded" if role in ("attachment", "system", "api-request", "api-request-blob") else "unknown")
    record.native = label(row.get("sessionId"))
    record.worker = label(row.get("agentId")) or worker
    record.cwd = clean(row.get("cwd"))
    record.branch = clean(row.get("gitBranch"))
    if row.get("isCompactSummary") or row.get("repeatsCompactSummary"):
        record.events.append(Event(0, "system", "summary"))
        return record
    if row.get("isMeta"):
        return record.issue(role, "excluded")
    msg = row.get("message")
    if not isinstance(msg, dict) or msg.get("role", role) != role:
        return record.issue(role, "malformed")
    parts = msg.get("content")
    if isinstance(parts, str):
        record.message(0, role, parts)
    elif isinstance(parts, list) and parts:
        for i, block in enumerate(parts):
            if not isinstance(block, dict):
                record.issue("block", "malformed")
                continue
            kind = block.get("type")
            if kind == "text":
                record.message(i, role, block.get("text"))
            elif kind == "tool_use" and role == "assistant":
                record.tool(i, False, block.get("name"), block.get("id"))
            elif kind == "tool_result" and role == "user":
                record.tool(i, True, None, block.get("tool_use_id"), block.get("is_error"))
            else:
                record.issue(kind, "excluded" if kind in ("thinking", "image") else "unknown")
    else:
        record.issue(role, "malformed")
    return record
