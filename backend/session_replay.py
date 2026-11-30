"""Source-faithful event windows for the offline discovery pilot."""

from dataclasses import dataclass, replace
import json
from os.path import normcase
from pathlib import Path

from vault_io import digest


CLAUDE_CODE = 'claude-code'
CLAUDE_COWORK = 'claude-cowork'
KILO_UI = 'kilo-ui'
SOURCE_FORMATS = frozenset({CLAUDE_CODE, CLAUDE_COWORK, KILO_UI})
MAX_SOURCE_BYTES = 40 * 1024 * 1024
MAX_RECORDS_PER_EPISODE = 300
MAX_EXCERPT_CHARS = 1600
MAX_PACKET_CHARS = 18_000
CHAT_ROLES = frozenset({'user', 'assistant'})
TOOL_EVENTS = frozenset({'tool_use', 'tool_result'})
KILO_MISSING_LINKAGE = 'The Kilo UI log does not provide stable tool call IDs.'


@dataclass(frozen=True)
class Event:
    position: int
    locator: str
    role: str
    kind: str
    text: str
    timestamp: str | int | float | None
    tool: str | None = None
    call_id: str | None = None
    related_locators: tuple[str, ...] = ()


def json_text(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _text(value) -> str:
    if isinstance(value, str):
        return value
    return json_text(value) if value is not None else ''


def _claude_events(row: dict, position: int, omitted: set[str]) -> list[Event]:
    kind = row.get('type')
    if not isinstance(kind, str):
        omitted.add(f'L{position}: missing or invalid event type')
        return []
    if kind not in CHAT_ROLES:
        return []
    message = row.get('message')
    if not isinstance(message, dict):
        omitted.add(f'L{position}: {kind} message body unavailable')
        return []
    role = message.get('role') or kind
    content = message.get('content')
    timestamp = row.get('timestamp')
    if isinstance(content, str):
        return [Event(position, f'L{position}', role, 'text', content, timestamp)]
    if not isinstance(content, list):
        omitted.add(f'L{position}: unsupported {kind} content')
        return []
    events = []
    for index, block in enumerate(content, 1):
        locator = f'L{position}.{index}'
        if not isinstance(block, dict):
            omitted.add(f'{locator}: unsupported content block')
            continue
        block_type = block.get('type')
        if block_type == 'text':
            events.append(Event(position, locator, role, 'text', _text(block.get('text')), timestamp))
        elif block_type == 'tool_use':
            events.append(Event(position, locator, role, block_type, _text(block.get('input')),
                                timestamp, block.get('name'), block.get('id')))
        elif block_type == 'tool_result':
            event_kind = 'tool_error' if block.get('is_error') is True else block_type
            events.append(Event(position, locator, 'tool', event_kind, _text(block.get('content')),
                                timestamp, call_id=block.get('tool_use_id')))
        elif block_type not in ('thinking', 'redacted_thinking'):
            omitted.add(f'{locator}: omitted {block_type or "unknown"} block')
    return events


KILO_EVENTS = {
    ('say', 'user_feedback'): ('user', 'text'),
    ('say', 'text'): ('assistant', 'text'),
    ('say', 'completion_result'): ('assistant', 'completion'),
    ('ask', 'command'): ('assistant', 'tool_use'),
    ('ask', 'tool'): ('assistant', 'tool_use'),
    ('ask', 'use_mcp_server'): ('assistant', 'tool_use'),
    ('say', 'command_output'): ('tool', 'tool_result'),
    ('say', 'mcp_server_response'): ('tool', 'tool_result'),
    ('say', 'error'): ('tool', 'tool_error'),
    ('ask', 'followup'): ('assistant', 'followup'),
}


def _kilo_events(row: dict, position: int, omitted: set[str]) -> list[Event]:
    category = row.get('type')
    if category not in ('ask', 'say') or not isinstance(row.get(category), str):
        omitted.add(f'E{position}: missing or invalid event type')
        return []
    event = row[category]
    if row.get('images'):
        omitted.add(f'E{position}: omitted image attachments')
    if row.get('partial') is True:
        omitted.add(f'E{position}: incomplete UI event')
        return []
    if (category, event) not in KILO_EVENTS:
        return []
    role, kind = KILO_EVENTS[(category, event)]
    return [Event(position, f'E{position}', role, kind, _text(row.get('text')),
                  row.get('ts'), tool=event if role == 'tool' or kind == 'tool_use' else None)]


def _parse(raw: bytes, source_format: str) -> tuple[list[Event], list[str], int]:
    text = raw.decode('utf-8-sig')
    omitted = set()
    if source_format == KILO_UI:
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError('Kilo UI source must be an array of events')
        reader = _kilo_events
    else:
        rows = text.splitlines()
        reader = _claude_events
    events = []
    for position, value in enumerate(rows, 1):
        try:
            row = json.loads(value) if source_format != KILO_UI else value
        except json.JSONDecodeError:
            omitted.add(f'L{position}: malformed JSON')
            continue
        if not isinstance(row, dict):
            prefix = 'E' if source_format == KILO_UI else 'L'
            omitted.add(f'{prefix}{position}: expected an object')
            continue
        events.extend(reader(row, position, omitted))
    pairs = {}
    for event in events:
        if isinstance(event.call_id, str) and event.call_id:
            pairs.setdefault(event.call_id, []).append(event)
        elif source_format != KILO_UI and event.kind in (TOOL_EVENTS | {'tool_error'}):
            omitted.add(f'{event.locator}: tool call ID unavailable')
    linked = []
    for event in events:
        candidates = pairs.get(event.call_id, ()) if isinstance(event.call_id, str) else ()
        related = [other for other in candidates
                   if (other.kind == 'tool_use') != (event.kind == 'tool_use')]
        if isinstance(event.call_id, str) and event.call_id and not related:
            omitted.add(f'{event.locator}: unmatched tool event')
        linked.append(replace(event, call_id=event.call_id if isinstance(event.call_id, str) else None,
                              related_locators=tuple(other.locator for other in related)))
    if source_format == KILO_UI:
        omitted.add(KILO_MISSING_LINKAGE)
    return linked, sorted(omitted), len(rows)


def _windows(case: dict) -> list[tuple[int, int]]:
    windows = []
    for window in case['windows']:
        if (not isinstance(window, list) or len(window) != 2
                or any(type(endpoint) is not int for endpoint in window)
                or not 1 <= window[0] <= window[1]):
            raise ValueError('Windows require positive inclusive record positions')
        windows.append(tuple(window))
    windows.sort()
    if not windows or sum(end - start + 1 for start, end in windows) > MAX_RECORDS_PER_EPISODE:
        raise ValueError(f'An episode requires windows totalling 1–{MAX_RECORDS_PER_EPISODE} records')
    if any(end >= next_start for (_, end), (next_start, _) in zip(windows, windows[1:])):
        raise ValueError('Episode windows must not overlap')
    return windows


def read_source(path: Path) -> bytes:
    with path.open('rb') as source:
        raw = source.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError('Source exceeds the offline pilot byte limit')
    return raw


def replay(case: dict, manifest_directory: Path) -> tuple[dict, list[Event]]:
    source_format = case['format']
    if source_format not in SOURCE_FORMATS:
        raise ValueError(f'Unsupported replay format: {source_format}')
    windows = _windows(case)
    path = (manifest_directory / case['path']).resolve(strict=True)
    raw = read_source(path)
    revision = digest(raw)
    if case['sha256'].lower() != revision:
        raise ValueError('Source fingerprint differs from the frozen manifest')
    events, diagnostics, records = _parse(raw, source_format)
    if windows[-1][1] > records:
        raise ValueError('Episode window extends beyond the last source record')
    selected = [event for event in events if any(start <= event.position <= end for start, end in windows)]
    meta = dict(path=str(path), format=source_format, native_id=case['native_id'],
                source_key=digest(json_text([source_format, normcase(str(path)), case['native_id']])),
                sha256=revision, record_count=records, total_events=len(events),
                window_events=len(selected), windows=windows,
                coverage='partial' if diagnostics else 'recorded-events',
                diagnostics=diagnostics)
    return meta, selected


def build_packet(events: list[Event]) -> tuple[list[dict], list[str]]:
    """Prioritise conversation turns; retain physical order in the resulting packet."""
    ordered = sorted(events, key=lambda event: event.kind in (TOOL_EVENTS | {'tool_error'}))
    selected = {}
    used = 2
    for event in ordered:
        item = {
            'locator': event.locator, 'role': event.role, 'kind': event.kind,
            'text': event.text[:MAX_EXCERPT_CHARS], 'timestamp': event.timestamp,
            'truncated': len(event.text) > MAX_EXCERPT_CHARS,
        }
        if event.tool:
            item['tool'] = event.tool
        if event.related_locators:
            item['related_locators'] = event.related_locators
        cost = len(json_text(item)) + 1
        if used + cost <= MAX_PACKET_CHARS:
            selected[event.locator] = item
            used += cost
    return ([selected[event.locator] for event in events if event.locator in selected],
            [event.locator for event in events if event.locator not in selected])
