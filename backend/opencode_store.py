"""Read-only reader for opencode's ``opencode.db`` sessions.

``session_v2`` holds one row per session and ``session_message`` its records, ordered by ``seq``
(unique per session). Two record types are editor state, not transcript, and take no record position:
``model-switched`` and ``agent-switched``. One session can hold thousands of them.

A tool call and its result are stored together in one assistant content item, so both events come
from the same record and are paired by construction.
Callers supply an open connection so they control the read transaction (snapshot) boundary.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
import json

import billing
from billing import CostLine
from session_replay import Event, json_text
from vault_io import digest


FORMAT = 'opencode-v2'
STATE_MARKERS = ('model-switched', 'agent-switched')
EXCLUDED_EMPTY = 'empty'
COST_DECIMALS = 6

BYTE_LIMIT_REASON = 'Source exceeds the replay byte limit'
MISSING_SESSION = 'Session not found in the opencode store'
EMPTY_BODY = 'No stored session records; metadata only.'
FILE_ATTACHMENTS = 'file attachments'

NOT_STATE_MARKER = f'type NOT IN ({",".join("?" * len(STATE_MARKERS))})'
TEXT_RECORDS = {'user': ('user', 'text'), 'system': ('system', 'text'), 'synthetic': ('system', 'synthetic')}
CONTENT_KINDS = frozenset({'text', 'reasoning'})


class OpencodeStoreError(ValueError):
    """An opencode session cannot be read as evidence. Subclasses ValueError for sampling."""


@dataclass(frozen=True)
class OpencodeHeader:
    session_id: str
    title: str
    directory: str
    created_at: object
    updated_at: object
    record_count: int
    model_provider: str | None
    model_id: str | None
    # Every provider and model that served an assistant record; a session can switch between several.
    # ``model_provider``/``model_id`` are the last selection, which may never have served a record.
    model_providers: tuple[str, ...] = ()
    model_ids: tuple[str, ...] = ()
    # opencode's own running totals for the session; ``None`` when the store holds no value.
    cost_usd: float | None = None
    tokens_input: int | None = None
    tokens_output: int | None = None
    tokens_cache_read: int | None = None
    tokens_cache_write: int | None = None
    # Cost of the assistant records that recorded one, by UTC month, provider and model; and by provider.
    # Their sum may differ slightly from ``cost_usd``.
    cost_lines: tuple[CostLine, ...] = ()
    cost_by_provider: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class OpencodeSession:
    session_id: str
    revision: str
    events: tuple[Event, ...]
    diagnostics: tuple[str, ...]
    record_extent: int


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    return json_text(value) if value is not None else ''


def _model(raw) -> tuple[str | None, str | None]:
    try:
        model = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        model = None
    if not isinstance(model, dict):
        return None, None
    return model.get('providerID') or None, model.get('id') or None


def list_sessions(db) -> list[OpencodeHeader]:
    """Metadata-only listing of every ``session_v2`` row; record bodies are not read."""
    providers, model_ids = defaultdict(set), defaultdict(set)
    for session_id, provider, model_id in db.execute(
            "SELECT DISTINCT session_id, json_extract(data, '$.model.providerID'), json_extract(data, '$.model.id') "
            "FROM session_message WHERE type='assistant' AND json_valid(data)"):
        if isinstance(provider, str) and provider:
            providers[session_id].add(provider)
        if isinstance(model_id, str) and model_id:
            model_ids[session_id].add(model_id)
    costs = defaultdict(list)
    for session_id, created, provider, model_id, cost in db.execute(
            "SELECT session_id, time_created, json_extract(data, '$.model.providerID'), "
            "coalesce(json_extract(data, '$.model.id'), ''), json_extract(data, '$.cost') "
            "FROM session_message WHERE type='assistant' AND json_valid(data) "
            "AND json_type(data, '$.cost') IN ('integer', 'real')"):
        if isinstance(provider, str) and provider and isinstance(created, (int, float)):
            costs[session_id].append(CostLine(billing.month_of_ms(created), provider, str(model_id), cost))
    lines = {session_id: billing.group(found) for session_id, found in costs.items()}
    rows = db.execute(
        'SELECT s.id, s.title, s.slug, s.directory, s.time_created, s.time_updated, s.model, '
        f'(SELECT count(*) FROM session_message m WHERE m.session_id=s.id AND m.{NOT_STATE_MARKER}), '
        's.cost, s.tokens_input, s.tokens_output, s.tokens_cache_read, s.tokens_cache_write '
        'FROM session_v2 s ORDER BY s.id', STATE_MARKERS)
    return [OpencodeHeader(str(session_id), str(title or slug or ''), str(directory or ''), created, updated,
                           count, *_model(model), tuple(sorted(providers[session_id])),
                           tuple(sorted(model_ids[session_id])), None if cost is None else round(cost, COST_DECIMALS), *tokens,
                           cost_lines=lines.get(session_id, ()),
                           cost_by_provider=billing.by_provider(lines.get(session_id, ())))
            for session_id, title, slug, directory, created, updated, model, count, cost, *tokens in rows]


def _tool_result(state: dict) -> tuple[str, str]:
    if state.get('status') == 'error' or 'error' in state:
        return 'tool_error', _as_text(state.get('error'))
    content = state.get('content')
    if isinstance(content, list):
        return 'tool_result', '\n'.join(
            part['text'] if isinstance(part, dict) and isinstance(part.get('text'), str) else _as_text(part)
            for part in content)
    return 'tool_result', _as_text(content)


def _assistant_events(position: int, seq: int, data: dict, time, counts: Counter) -> list[Event]:
    content = data.get('content')
    events = []
    for index, part in enumerate(content if isinstance(content, list) else [], 1):
        locator = f'S{seq}.{index}'
        kind = part.get('type') if isinstance(part, dict) else None
        if kind in CONTENT_KINDS:
            events.append(Event(position, locator, 'assistant', kind, _as_text(part.get('text')), time))
        elif kind == 'tool':
            state = part.get('state') if isinstance(part.get('state'), dict) else {}
            call_id = part.get('id') if isinstance(part.get('id'), str) else None
            result_kind, result_text = _tool_result(state)
            events.append(Event(position, locator, 'assistant', 'tool_use', _as_text(state.get('input')), time,
                                part.get('name'), call_id, (locator + 'r',)))
            events.append(Event(position, locator + 'r', 'tool', result_kind, result_text, time,
                                part.get('name'), call_id, (locator,)))
        else:
            counts[f'unknown content type {kind!r}'] += 1
            events.append(Event(position, locator, 'assistant', 'unknown', _as_text(part), time))
    return events


def _record_events(position: int, seq: int, kind: str, data: dict, time, counts: Counter) -> list[Event]:
    locator = f'S{seq}'
    if kind == 'assistant':
        return _assistant_events(position, seq, data, time, counts)
    if kind in TEXT_RECORDS:
        role, event_kind = TEXT_RECORDS[kind]
        events = [Event(position, locator, role, event_kind, _as_text(data.get('text')), time)]
        files = data.get('files') if isinstance(data.get('files'), list) else []
        for index, item in enumerate(files, 1):
            counts[FILE_ATTACHMENTS] += 1
            name = item.get('name') if isinstance(item, dict) else None
            events.append(Event(position, f'{locator}.f{index}', role, 'file',
                                f'[file attachment: {name or "unnamed"}]', time))
        return events
    if kind == 'compaction':
        error = data.get('error') if isinstance(data.get('error'), dict) else {}
        return [Event(position, locator, 'system', 'compaction',
                      _as_text(data.get('summary') or error.get('message')), time)]
    if kind == 'idle':
        error = data.get('error')
        if error is None:
            return []
        message = error.get('message') if isinstance(error, dict) else None
        return [Event(position, locator, 'system', 'error', _as_text(message or error), time)]
    counts[f'unknown record type {kind!r}'] += 1
    return [Event(position, locator, 'system', 'unknown', _as_text(data), time)]


def read_session(db, session_id: str, max_bytes: int | None = None) -> OpencodeSession:
    """Read one session inside the caller's transaction. Raises OpencodeStoreError when unreadable."""
    if db.execute('SELECT 1 FROM session_v2 WHERE id=?', (session_id,)).fetchone() is None:
        raise OpencodeStoreError(MISSING_SESSION)
    events, diagnostics, values, counts = [], [], [], Counter()
    total = 0
    rows = db.execute('SELECT seq, type, time_created, data FROM session_message '
                      f'WHERE session_id=? AND {NOT_STATE_MARKER} ORDER BY seq', (session_id, *STATE_MARKERS))
    for position, (seq, kind, created, raw) in enumerate(rows, 1):
        raw = raw if isinstance(raw, str) else '' if raw is None else bytes(raw).decode('utf-8', 'replace')
        total += len(raw.encode('utf-8'))
        if max_bytes is not None and total > max_bytes:
            raise OpencodeStoreError(BYTE_LIMIT_REASON)
        values.append([seq, kind, raw])
        try:
            data = json.loads(raw)
        except ValueError:
            diagnostics.append(f'S{seq}: malformed JSON')
            continue
        if not isinstance(data, dict):
            diagnostics.append(f'S{seq}: expected an object')
            continue
        time = data['time'].get('created') if isinstance(data.get('time'), dict) else None
        events.extend(_record_events(position, seq, str(kind), data, created if time is None else time, counts))
    if not values:
        diagnostics.append(EMPTY_BODY)
    for label in sorted(counts):
        diagnostics.append(f'{counts[label]} {label}: ' + ('content not shown' if label == FILE_ATTACHMENTS
                                                            else 'shown as unknown events'))
    return OpencodeSession(session_id, digest(json_text([FORMAT, values])), tuple(events), tuple(diagnostics),
                           len(values))
