"""Read-only reader for Pi coding agent sessions: one JSONL file per session.

Every line is a record position. ``session``, ``model_change`` and ``thinking_level_change`` records
carry session state and produce no events; ``message`` records carry the transcript.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import json
from pathlib import Path

import billing
from billing import CostLine
from session_replay import Event, json_text


STATE_RECORDS = frozenset({'session', 'model_change', 'thinking_level_change'})
CHAT_ROLES = frozenset({'user', 'assistant', 'system'})
TITLE_CHARS = 80
RESULT_KINDS = frozenset({'tool_result', 'tool_error'})
UNPAIRED_CALL_ID = 'tool events without a call ID'
UNMATCHED_TOOL = 'unmatched tool events'
COST_DECIMALS = 6
USAGE_FIELDS = (('tokens_input', 'input'), ('tokens_output', 'output'),
                ('tokens_cache_read', 'cacheRead'), ('tokens_cache_write', 'cacheWrite'))


@dataclass(frozen=True)
class PiSession:
    session_id: str
    cwd: str
    title: str
    started_at: str
    updated_at: str
    model_provider: str | None
    model_id: str | None
    message_count: int
    events: tuple[Event, ...]
    diagnostics: tuple[str, ...]
    record_extent: int
    # Every provider and model that served an assistant message, and usage summed over those messages.
    # A total is ``None`` when no message recorded it.
    model_providers: tuple[str, ...] = ()
    model_ids: tuple[str, ...] = ()
    cost_usd: float | None = None
    tokens_input: int | None = None
    tokens_output: int | None = None
    tokens_cache_read: int | None = None
    tokens_cache_write: int | None = None
    # Cost of the assistant messages that recorded one, by UTC month ('' when undated), provider and model;
    # and by provider.
    cost_lines: tuple[CostLine, ...] = ()
    cost_by_provider: tuple[tuple[str, float], ...] = ()


def filename_id(path: Path) -> str:
    """Pi names a session file ``<timestamp>_<session id>.jsonl``."""
    return path.stem.rpartition('_')[2]


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    return json_text(value) if value is not None else ''


def _joined_text(content) -> str:
    if not isinstance(content, list):
        return _as_text(content)
    return '\n'.join(part['text'] if isinstance(part, dict) and isinstance(part.get('text'), str) else _as_text(part)
                     for part in content)


def _message_events(position: int, message: dict, time, counts: Counter) -> list[Event] | None:
    role, content = message.get('role'), message.get('content')
    if role == 'toolResult':
        kind = 'tool_error' if message.get('isError') is True else 'tool_result'
        return [Event(position, f'L{position}.1', 'tool', kind, _joined_text(content), time,
                      message.get('toolName'), message.get('toolCallId'))]
    parts = [{'type': 'text', 'text': content}] if isinstance(content, str) else content
    if role not in CHAT_ROLES or not isinstance(parts, list):
        return None
    events = []
    for index, part in enumerate(parts, 1):
        locator = f'L{position}.{index}'
        kind = part.get('type') if isinstance(part, dict) else None
        if kind == 'text':
            events.append(Event(position, locator, role, 'text', _as_text(part.get('text')), time))
        elif kind == 'thinking':
            events.append(Event(position, locator, role, 'reasoning', _as_text(part.get('thinking')), time))
        elif kind == 'toolCall':
            events.append(Event(position, locator, role, 'tool_use', _as_text(part.get('arguments')), time,
                                part.get('name'), part.get('id')))
        else:
            counts[f'unknown content type {kind!r}'] += 1
            events.append(Event(position, locator, role, 'unknown', _as_text(part), time))
    return events


def _link_tool_calls(events: list[Event], counts: Counter) -> list[Event]:
    """Pair each tool call with its result or error by call ID; report what cannot be paired."""
    def is_tool(event):
        return event.kind == 'tool_use' or event.kind in RESULT_KINDS
    pairs = defaultdict(list)
    for event in filter(is_tool, events):
        if isinstance(event.call_id, str) and event.call_id:
            pairs[event.call_id].append(event)
        else:
            counts[UNPAIRED_CALL_ID] += 1
    linked = []
    for event in events:
        if not is_tool(event) or event.call_id not in pairs:
            linked.append(replace(event, call_id=None) if is_tool(event) else event)
            continue
        related = tuple(other.locator for other in pairs[event.call_id]
                        if (other.kind == 'tool_use') != (event.kind == 'tool_use'))
        if not related:
            counts[UNMATCHED_TOOL] += 1
        linked.append(replace(event, related_locators=related))
    return linked


def _message_cost(message: dict) -> float | None:
    usage = message.get('usage') if isinstance(message.get('usage'), dict) else {}
    cost = usage['cost'].get('total') if isinstance(usage.get('cost'), dict) else None
    return cost if isinstance(cost, (int, float)) else None


def _month(stamp) -> str:
    try:
        return billing.month_of_iso(stamp) if isinstance(stamp, str) else ''
    except ValueError:
        return ''


def _add_usage(totals: dict, message: dict) -> None:
    usage = message.get('usage')
    if not isinstance(usage, dict):
        return
    for name, key in USAGE_FIELDS:
        if isinstance(usage.get(key), (int, float)):
            totals[name] = totals.get(name, 0) + usage[key]
    cost = _message_cost(message)
    if cost is not None:
        totals['cost_usd'] = totals.get('cost_usd', 0) + cost


def parse(raw: bytes, fallback_id: str) -> PiSession:
    """Parse one session file. Unreadable lines keep their position and are reported."""
    lines = raw.decode('utf-8-sig').splitlines()
    header, model = {}, (None, None)
    events, diagnostics, counts = [], [], Counter()
    messages, last_time = 0, ''
    totals, providers, model_ids, costs = {}, set(), set(), []
    for position, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except ValueError:
            diagnostics.append(f'L{position}: malformed JSON')
            continue
        if not isinstance(row, dict):
            diagnostics.append(f'L{position}: expected an object')
            continue
        kind, time = row.get('type'), row.get('timestamp')
        last_time = time if isinstance(time, str) else last_time
        if kind == 'session':
            header = header or row
        elif kind == 'model_change':
            model = (row.get('provider') or None, row.get('modelId') or None)
        elif kind == 'message' and isinstance(row.get('message'), dict):
            messages += 1
            if row['message'].get('role') == 'assistant':
                _add_usage(totals, row['message'])
                if isinstance(row['message'].get('provider'), str) and row['message']['provider']:
                    providers.add(row['message']['provider'])
                    model = (model[0] or row['message']['provider'], model[1] or row['message'].get('model') or None)
                    if _message_cost(row['message']) is not None:
                        costs.append(CostLine(_month(time), row['message']['provider'],
                                              str(row['message'].get('model') or ''), _message_cost(row['message'])))
                if isinstance(row['message'].get('model'), str) and row['message']['model']:
                    model_ids.add(row['message']['model'])
            found = _message_events(position, row['message'], time, counts)
            if found is None:
                diagnostics.append(f'L{position}: unsupported message content')
            else:
                events.extend(found)
        elif kind not in STATE_RECORDS:
            counts[f'unknown record type {kind!r}'] += 1
    events = _link_tool_calls(events, counts)
    for label in sorted(counts):
        if label in (UNPAIRED_CALL_ID, UNMATCHED_TOOL):
            diagnostics.append(f'{counts[label]} {label}: tool pairing incomplete')
        else:
            diagnostics.append(f'{counts[label]} {label}: '
                               + ('not shown' if label.startswith('unknown record') else 'shown as unknown events'))
    title = next((event.text for event in events if event.role == 'user' and event.kind == 'text'), '')
    return PiSession(str(header.get('id') or fallback_id), str(header.get('cwd') or ''),
                     ' '.join(title.split())[:TITLE_CHARS], str(header.get('timestamp') or ''), last_time,
                     *model, messages, tuple(events), tuple(diagnostics), len(lines), tuple(sorted(providers)), tuple(sorted(model_ids)),
                     cost_lines=billing.group(costs), cost_by_provider=billing.by_provider(costs),
                     **{name: round(value, COST_DECIMALS) if name == 'cost_usd' else value for name, value in totals.items()})
