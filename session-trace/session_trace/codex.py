from .normalize import Event, Record, clean, label

SKIP = ("event_msg", "token_usage_record", "world_state", "inter_agent_communication_metadata")
CALLS = ("function_call", "custom_tool_call", "function_call_output", "custom_tool_call_output")


def parse(row, active, worker):
    kind, p = row.get("type"), row.get("payload")
    record = Record(active)
    if kind in SKIP:
        return record.issue(kind, "excluded")
    if kind == "compacted":
        record.events.append(Event(0, "system", "summary"))
        return record
    if kind not in ("response_item", "turn_context", "session_meta"):
        return record.issue(kind)
    if not isinstance(p, dict):
        return record.issue(kind, "malformed")
    if kind == "session_meta":
        git = p.get("git")
        boundary = p.get("forked_from_ordinal_exclusive")
        return Record(label(p.get("id")), cwd=clean(p.get("cwd")),
                      branch=clean(git.get("branch")) if isinstance(git, dict) else None,
                      parent=label(p.get("parent_thread_id")), fork=label(p.get("forked_from_id")),
                      boundary=boundary if type(boundary) is int and 0 <= boundary < 2**63 else None)
    if kind == "turn_context":
        record.cwd = clean(p.get("cwd"))
        return record
    item = p.get("type")
    if item == "message":
        if p.get("role") not in ("user", "assistant"):
            return record.issue("message", "excluded")
        parts = p.get("content")
        if not isinstance(parts, list) or not parts:
            return record.issue(item, "malformed")
        for index, part in enumerate(parts):
            if isinstance(part, dict) and part.get("type") in ("input_text", "output_text"):
                record.message(index, p["role"], part.get("text"))
            else:
                record.issue(part.get("type") if isinstance(part, dict) else None)
    elif item in CALLS:
        record.tool(0, item.endswith("_output"), p.get("name"), p.get("call_id"))
    elif item == "compaction":
        record.events.append(Event(0, "system", "summary"))
    elif item in ("reasoning", "configuration_update", "additional_tools", "agent_message"):
        record.issue(item, "excluded")
    else:
        record.issue(item)
    return record
