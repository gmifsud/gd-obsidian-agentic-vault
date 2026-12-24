"""Read-only reader for Cursor's global ``state.vscdb`` conversations.

Two body formats exist side by side:

* ``bubble``: ``composerData.fullConversationHeadersOnly`` orders ``bubbleId:*`` rows (the UI history).
* ``agent-blob``: ``composerData.conversationState`` is ``~`` + base64 protobuf whose repeated field 1
  lists SHA-256 hashes of JSON messages stored as ``agentKv:blob:<hash>`` (the agent context log).

The bubble history is preferred when present: the agent log can omit turns that Cursor compacted.
Callers supply an open connection so they control the read transaction (snapshot) boundary.
"""

import argparse
import base64
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from session_replay import Event, json_text
from vault_io import digest


FORMAT_BUBBLE = 'bubble'
FORMAT_AGENT_BLOB = 'agent-blob'
FORMAT_UNREADABLE = 'unreadable-state'
EXCLUDED_EMPTY = 'empty'
EXCLUDED_UNRECOGNISED = 'unrecognised'
# Conversations a reviewer can sample; unreadable state stays in the population and reports why.
SAMPLED_FORMATS = frozenset({FORMAT_BUBBLE, FORMAT_AGENT_BLOB, FORMAT_UNREADABLE})
EXCLUDED_FORMATS = (EXCLUDED_EMPTY, EXCLUDED_UNRECOGNISED)

COMPOSER_PREFIX = 'composerData:'
BLOB_PREFIX = 'agentKv:blob:'
BUBBLE_PREFIX = 'bubbleId:'
STATE_PREFIX = '~'
MESSAGE_REF_FIELD = 1
HASH_BYTES = 32
LOCATOR_HASH_CHARS = 12
WIRE_VARINT, WIRE_FIXED64, WIRE_LENGTH, WIRE_FIXED32 = 0, 1, 2, 5

BYTE_LIMIT_REASON = 'Source exceeds the replay byte limit'
MISSING_BODY = 'Conversation body unavailable; metadata only.'
EMPTY_BODY = 'No stored conversation bubbles; draft or unsupported body.'
UNRECOGNISED_BODY = 'Unrecognised Cursor conversation format; body not read.'
UNREADABLE_STATE = 'Unreadable Cursor conversation state'
AGENT_COVERAGE = 'Cursor agent context log: turns that Cursor compacted are not recoverable from this source.'
BUBBLE_NO_CALL_IDS = 'Cursor bubble history does not provide stable tool call IDs.'
UNPAIRED_CALL_ID = 'tool events without a call ID'
UNMATCHED_TOOL = 'unmatched tool events'

BUBBLE_ROLES = {1: 'user', 2: 'assistant'}
BUBBLE_TOOL_FIELDS = (('toolFormerData', 'tool_use'), ('toolResults', 'tool_result'))
TOOL_KINDS = frozenset({'tool_use', 'tool_result'})
PLACEHOLDERS = {
    'redacted-reasoning': ('reasoning', '[redacted reasoning: encrypted by the model provider]',
                           'encrypted by the model provider; placeholder shown'),
    'image': ('image', '[image attachment]', 'attachment not shown'),
}


class CursorStoreError(ValueError):
    """A Cursor conversation cannot be read as evidence. Subclasses ValueError for sampling."""


@dataclass(frozen=True)
class CursorHeader:
    composer_id: str
    format: str
    ref_count: int
    name: str
    created_at: object
    updated_at: object
    size: int


@dataclass(frozen=True)
class CursorConversation:
    composer_id: str
    format: str
    revision: str
    events: tuple[Event, ...]
    diagnostics: tuple[str, ...]
    record_extent: int


def _varint(data: bytes, index: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if index >= len(data):
            raise CursorStoreError(f'{UNREADABLE_STATE}: truncated varint')
        byte = data[index]
        index += 1
        result |= (byte & 0x7F) << shift
        if byte < 0x80:
            return result, index
        shift += 7
        if shift > 63:
            raise CursorStoreError(f'{UNREADABLE_STATE}: varint too long')


def message_refs(state) -> tuple[list[str], bool]:
    """Return the ordered field-1 message hashes and whether a non-empty state was stored."""
    if not isinstance(state, str) or not state.removeprefix(STATE_PREFIX):
        return [], False
    raw = state.removeprefix(STATE_PREFIX)
    try:
        data = base64.b64decode(raw + '=' * (-len(raw) % 4), validate=True)
    except ValueError as error:
        raise CursorStoreError(f'{UNREADABLE_STATE}: not base64') from error
    refs, index = [], 0
    while index < len(data):
        tag, index = _varint(data, index)
        field, wire = tag >> 3, tag & 7
        if field == 0:
            raise CursorStoreError(f'{UNREADABLE_STATE}: field number 0')
        if wire == WIRE_VARINT:
            _, index = _varint(data, index)
        elif wire in (WIRE_FIXED64, WIRE_FIXED32):
            index += 8 if wire == WIRE_FIXED64 else 4
        elif wire == WIRE_LENGTH:
            length, index = _varint(data, index)
            if field == MESSAGE_REF_FIELD and length == HASH_BYTES and index + length <= len(data):
                refs.append(data[index:index + length].hex())
            index += length
        else:
            raise CursorStoreError(f'{UNREADABLE_STATE}: unsupported wire type {wire}')
        if index > len(data):
            raise CursorStoreError(f'{UNREADABLE_STATE}: truncated field')
    return refs, True


def _bubble_items(data: dict) -> list:
    items = data.get('fullConversationHeadersOnly') or data.get('conversation') or []
    return items if isinstance(items, list) else []


def classify(data: dict) -> tuple[str, list[str]]:
    """Choose the body format. Bubble history wins: the agent log may be compacted."""
    if _bubble_items(data):
        return FORMAT_BUBBLE, []
    try:
        refs, present = message_refs(data.get('conversationState'))
    except CursorStoreError:
        return FORMAT_UNREADABLE, []
    if refs:
        return FORMAT_AGENT_BLOB, refs
    return (EXCLUDED_UNRECOGNISED if present else EXCLUDED_EMPTY), []


def _value(db, key: str):
    row = db.execute('SELECT value FROM cursorDiskKV WHERE key=?', (key,)).fetchone()
    return row[0] if row else None


def _as_bytes(value) -> bytes:
    return value if isinstance(value, bytes) else str(value).encode('utf-8')


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    return json_text(value) if value is not None else ''


def list_conversations(db) -> list[CursorHeader]:
    """Metadata-only listing of every ``composerData`` row; message blobs are not read."""
    headers = []
    for key, value in db.execute(
            "SELECT key, value FROM cursorDiskKV WHERE key LIKE 'composerData:%' ORDER BY key"):
        data = json.loads(value)
        if not isinstance(data, dict):
            raise CursorStoreError(f'{key}: composer record is not an object')
        fmt, refs = classify(data)
        count = len(_bubble_items(data)) if fmt == FORMAT_BUBBLE else len(refs)
        headers.append(CursorHeader(
            composer_id=key.removeprefix(COMPOSER_PREFIX), format=fmt, ref_count=count,
            name=str(data.get('name') or data.get('title') or ''), created_at=data.get('createdAt'),
            updated_at=data.get('lastUpdatedAt') or data.get('createdAt'), size=len(_as_bytes(value))))
    return headers


def read_conversation(db, composer_id: str, max_bytes: int | None = None) -> CursorConversation:
    """Read one conversation inside the caller's transaction. Raises CursorStoreError when unreadable."""
    value = _value(db, COMPOSER_PREFIX + composer_id)
    if value is None:
        raise CursorStoreError(MISSING_BODY)
    data = json.loads(value)
    if not isinstance(data, dict):
        raise CursorStoreError(f'{COMPOSER_PREFIX}{composer_id}: composer record is not an object')
    fmt, refs = classify(data)
    if fmt == FORMAT_BUBBLE:
        return _read_bubbles(db, composer_id, data, max_bytes)
    if fmt == FORMAT_AGENT_BLOB:
        return _read_agent_log(db, composer_id, refs, max_bytes)
    if fmt == FORMAT_UNREADABLE:
        message_refs(data.get('conversationState'))  # re-raise the precise decoding error
    raise CursorStoreError(EMPTY_BODY if fmt == EXCLUDED_EMPTY else UNRECOGNISED_BODY)


def _charge(total: int, size: int, max_bytes: int | None) -> int:
    total += size
    if max_bytes is not None and total > max_bytes:
        raise CursorStoreError(BYTE_LIMIT_REASON)
    return total


def _read_bubbles(db, composer_id: str, data: dict, max_bytes: int | None) -> CursorConversation:
    items = _bubble_items(data)
    conversation_map = data.get('conversationMap') if isinstance(data.get('conversationMap'), dict) else {}
    events, values, diagnostics = [], [], []
    missing = total = 0
    for position, item in enumerate(items, 1):
        if not isinstance(item, dict):
            missing += 1
            values.append(None)
            continue
        bubble_id = str(item.get('bubbleId'))
        bubble = item if item.get('text') else None
        if bubble is None:
            raw = _value(db, f'{BUBBLE_PREFIX}{composer_id}:{bubble_id}')
            if raw is not None:
                total = _charge(total, len(_as_bytes(raw)), max_bytes)
                try:
                    bubble = json.loads(raw)
                except ValueError:
                    diagnostics.append(f'B{position}@{bubble_id}: malformed bubble JSON')
                    bubble = None
            else:
                bubble = conversation_map.get(item.get('bubbleId'))
        values.append([bubble_id, bubble])
        if not isinstance(bubble, dict) or not bubble:
            missing += 1
            continue
        role, time = BUBBLE_ROLES.get(bubble.get('type'), 'unknown'), bubble.get('createdAt')
        parts = []
        if bubble.get('text'):
            parts.append((role, 'text', bubble['text'], None))
        for field, kind in BUBBLE_TOOL_FIELDS:
            if bubble.get(field):
                tool = bubble[field].get('name') if isinstance(bubble[field], dict) else None
                parts.append(('tool', kind, bubble[field], tool))
        for index, (part_role, kind, text, tool) in enumerate(parts, 1):
            events.append(Event(position, f'B{position}.{index}@{bubble_id}', part_role, kind,
                                _as_text(text), time, tool=tool))
    if missing:
        diagnostics.insert(0, f'{missing} referenced bubbles are absent from the local database; '
                              'showing available history only.')
    if any(event.kind in TOOL_KINDS for event in events):
        diagnostics.append(BUBBLE_NO_CALL_IDS)
    return CursorConversation(composer_id, FORMAT_BUBBLE, digest(json_text([FORMAT_BUBBLE, values])),
                              tuple(events), tuple(diagnostics), len(items))


def _agent_events(position: int, ref: str, message: dict, counts: Counter) -> list[Event]:
    role = str(message.get('role') or 'unknown')
    content = message.get('content')
    parts = [{'type': 'text', 'text': content}] if isinstance(content, str) else content
    events = []
    for index, part in enumerate(parts, 1):
        locator = f'M{position}.{index}@{ref[:LOCATOR_HASH_CHARS]}'
        kind = part.get('type') if isinstance(part, dict) else None
        if kind in ('text', 'reasoning'):
            events.append(Event(position, locator, role, kind, _as_text(part.get('text')), None))
        elif kind == 'tool-call':
            events.append(Event(position, locator, role, 'tool_use', _as_text(part.get('args')), None,
                                part.get('toolName'), part.get('toolCallId')))
        elif kind == 'tool-result':
            events.append(Event(position, locator, role, 'tool_result', _as_text(part.get('result')), None,
                                part.get('toolName'), part.get('toolCallId')))
        elif kind in PLACEHOLDERS:
            counts[kind] += 1
            event_kind, text, _ = PLACEHOLDERS[kind]
            events.append(Event(position, locator, role, event_kind, text, None))
        else:
            counts[f'unknown part type {kind!r}'] += 1
            events.append(Event(position, locator, role, 'unknown', _as_text(part), None))
    return events


def _link_tool_calls(events: list[Event], counts: Counter) -> list[Event]:
    pairs = defaultdict(list)
    for event in events:
        if event.kind in TOOL_KINDS:
            if isinstance(event.call_id, str) and event.call_id:
                pairs[event.call_id].append(event)
            else:
                counts[UNPAIRED_CALL_ID] += 1
    linked = []
    for event in events:
        if event.kind not in TOOL_KINDS or not isinstance(event.call_id, str) or not event.call_id:
            linked.append(event)
            continue
        related = tuple(other.locator for other in pairs[event.call_id]
                        if (other.kind == 'tool_use') != (event.kind == 'tool_use'))
        if not related:
            counts[UNMATCHED_TOOL] += 1
        linked.append(Event(event.position, event.locator, event.role, event.kind, event.text,
                            event.timestamp, event.tool, event.call_id, related))
    return linked


def _read_agent_log(db, composer_id: str, refs: list[str], max_bytes: int | None) -> CursorConversation:
    events, diagnostics, counts = [], [], Counter()
    total = 0
    for position, ref in enumerate(refs, 1):
        locator = f'M{position}@{ref[:LOCATOR_HASH_CHARS]}'
        raw = _value(db, BLOB_PREFIX + ref)
        if raw is None:
            diagnostics.append(f'{locator}: blob missing')
            continue
        blob = _as_bytes(raw)
        total = _charge(total, len(blob), max_bytes)
        if hashlib.sha256(blob).hexdigest() != ref:
            diagnostics.append(f'{locator}: integrity mismatch; content withheld')
            continue
        try:
            message = json.loads(blob)
        except ValueError:
            diagnostics.append(f'{locator}: opaque blob, {len(blob)} bytes, not decoded')
            continue
        if not isinstance(message, dict) or not isinstance(message.get('content'), (str, list)):
            diagnostics.append(f'{locator}: unsupported message shape')
            continue
        events.extend(_agent_events(position, ref, message, counts))
    events = _link_tool_calls(events, counts)
    for label in sorted(counts):
        if label in PLACEHOLDERS:
            diagnostics.append(f'{counts[label]} {label} parts: {PLACEHOLDERS[label][2]}')
        elif label in (UNPAIRED_CALL_ID, UNMATCHED_TOOL):
            diagnostics.append(f'{counts[label]} {label}: tool pairing incomplete')
        else:
            diagnostics.append(f'{counts[label]} {label}: shown as unknown events')
    diagnostics.append(AGENT_COVERAGE)
    return CursorConversation(composer_id, FORMAT_AGENT_BLOB, digest(json_text([FORMAT_AGENT_BLOB, refs])),
                              tuple(events), tuple(diagnostics), len(refs))


def summarise(db) -> dict:
    """Counts-only health report over every conversation; never returns message content."""
    headers = list_conversations(db)
    report = dict(formats=dict(sorted(Counter(h.format for h in headers).items())), read=0, failed={},
                  events=Counter(), diagnostics=Counter(), tool_use=0, tool_result=0, linked=0)
    failed = Counter()
    for header in headers:
        if header.format not in SAMPLED_FORMATS:
            continue
        try:
            conversation = read_conversation(db, header.composer_id)
        except CursorStoreError as error:
            failed[re.sub(r'^\S+@\S+: ', '', str(error))] += 1
            continue
        report['read'] += 1
        for event in conversation.events:
            report['events'][event.kind] += 1
            report['linked'] += bool(event.related_locators)
        for line in conversation.diagnostics:
            report['diagnostics'][re.sub(r'^[MB]\d+(\.\d+)?@\S+: |^\d+ ', '', line)] += 1
    report['tool_use'], report['tool_result'] = report['events']['tool_use'], report['events']['tool_result']
    report['failed'] = dict(failed)
    report['events'] = dict(sorted(report['events'].items()))
    report['diagnostics'] = dict(report['diagnostics'].most_common())
    return report


def main():
    parser = argparse.ArgumentParser(description='Counts-only summary of a Cursor state.vscdb.')
    parser.add_argument('--summary', action='store_true', required=True)
    parser.add_argument('database', nargs='?', help='Defaults to the configured Cursor global store.')
    args = parser.parse_args()
    from session_browsing import connect, stores
    path = Path(args.database) if args.database else next(p for _, _, kind, p in stores() if kind == 'cursor')
    try:
        with closing(connect(path)) as db:
            print(json.dumps(summarise(db), indent=2))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f'Cursor store unavailable: {error}\n')


if __name__ == '__main__':
    main()
