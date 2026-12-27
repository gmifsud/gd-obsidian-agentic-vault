"""opencode store reader: listing, event order, revision and coverage reporting (ledger PRD slice 1)."""

from contextlib import closing
import sqlite3

import pytest

import opencode_fixtures as fx
import opencode_store
from session_browsing import connect


def read(path, session_id='s1', max_bytes=None):
    with closing(connect(path)) as db:
        return opencode_store.read_session(db, session_id, max_bytes=max_bytes)


def test_lists_every_session_with_model_and_record_count(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    fx.session(path, 's1', fx.EXCHANGE)
    fx.session(path, 's0', model=None, title=None, slug='quiet-river')
    with closing(connect(path)) as db:
        headers = opencode_store.list_sessions(db)
    assert [h.session_id for h in headers] == ['s0', 's1']
    empty, full = headers
    assert (empty.record_count, empty.title, empty.model_provider, empty.model_id) == (0, 'quiet-river', None, None)
    assert (full.record_count, full.title, full.model_provider, full.model_id) == (
        5, 'Synthetic session', 'anthropic', 'synthetic-model')
    assert (full.directory, full.created_at, full.updated_at) == ('D:/synthetic', 1000, 9000)


def test_events_follow_seq_skip_state_markers_and_pair_tools(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    fx.session(path, 's1')
    fx.append(path, 's1', fx.EXCHANGE, reverse=True)  # physical insertion order must not matter
    session = read(path)
    assert session.record_extent == 5
    assert [(e.position, e.locator, e.role, e.kind) for e in session.events] == [
        (1, 'S2', 'user', 'text'),
        (2, 'S3.1', 'assistant', 'reasoning'), (2, 'S3.2', 'assistant', 'text'),
        (2, 'S3.3', 'assistant', 'tool_use'), (2, 'S3.3r', 'tool', 'tool_result'),
        (4, 'S6.1', 'assistant', 'tool_use'), (4, 'S6.1r', 'tool', 'tool_error'),
        (5, 'S7', 'system', 'error')]
    use, result, _, failed = session.events[3:7]
    assert (use.tool, use.call_id, use.text, use.related_locators) == ('bash', 'call-1', '{"command":"check"}', ('S3.3r',))
    assert (result.text, result.call_id, result.related_locators) == ('passed', 'call-1', ('S3.3',))
    assert failed.text == 'File not found' and session.events[-1].text == 'Provider overloaded'
    assert session.events[0].timestamp == 1000 and session.diagnostics == ()


def test_revision_repeats_and_tracks_transcript_rows_only(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    fx.session(path, 's1', fx.EXCHANGE)
    first = read(path)
    assert read(path) == first
    fx.append(path, 's1', [('model-switched', {'model': fx.MODEL})])
    assert read(path).revision == first.revision
    fx.append(path, 's1', [('user', {'text': 'Again'})])
    changed = read(path)
    assert changed.revision != first.revision and changed.record_extent == 6


def test_unreadable_rows_are_reported_and_keep_their_position(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    fx.session(path, 's1', [('user', '{not json'), ('future-kind', {'text': 'New shape'}),
                            ('assistant', {'content': [{'type': 'hologram'}]}),
                            ('user', {'text': 'Look', 'files': [{'name': 'a.png', 'data': 'AAAA'}]})])
    session = read(path)
    assert session.record_extent == 4
    assert [(e.position, e.locator, e.kind) for e in session.events] == [
        (2, 'S2', 'unknown'), (3, 'S3.1', 'unknown'), (4, 'S4', 'text'), (4, 'S4.f1', 'file')]
    assert session.events[-1].text == '[file attachment: a.png]'
    assert session.diagnostics == (
        'S1: malformed JSON',
        '1 file attachments: content not shown',
        "1 unknown content type 'hologram': shown as unknown events",
        "1 unknown record type 'future-kind': shown as unknown events")


def test_empty_missing_and_oversized_sessions(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    fx.session(path, 's0')
    fx.session(path, 's1', fx.EXCHANGE)
    empty = read(path, 's0')
    assert empty.record_extent == 0 and empty.events == () and empty.diagnostics == (opencode_store.EMPTY_BODY,)
    with pytest.raises(opencode_store.OpencodeStoreError, match='not found'):
        read(path, 'absent')
    with pytest.raises(opencode_store.OpencodeStoreError, match='byte limit'):
        read(path, 's1', max_bytes=50)
    with closing(connect(path)) as db, pytest.raises(sqlite3.OperationalError):
        db.execute('DELETE FROM session_message')


def test_usage_totals_come_from_the_store_and_list_every_model_provider(tmp_path):
    path = fx.create(tmp_path / 'opencode.db')
    other = {'providerID': 'kilo', 'id': 'gateway-model'}
    fx.session(path, 's1', fx.EXCHANGE + [('assistant', {'model': other, 'content': []}), ('assistant', '{not json')],
               usage=(1.25, 100, 20, 300, 0))
    fx.session(path, 's0')
    with closing(connect(path)) as db:
        unknown, known = opencode_store.list_sessions(db)
    assert (known.cost_usd, known.tokens_input, known.tokens_output, known.tokens_cache_read, known.tokens_cache_write) == (
        1.25, 100, 20, 300, 0)
    assert known.model_providers == ('anthropic', 'kilo')
    assert (unknown.cost_usd, unknown.tokens_input, unknown.model_providers) == (None, None, ())


def test_cost_is_split_by_the_provider_of_each_assistant_record(tmp_path):
    # A session mixing a direct provider and a gateway; a record without a cost adds nothing.
    path = fx.create(tmp_path / 'opencode.db')
    anthropic, kilo = fx.MODEL, {'providerID': 'kilo', 'id': 'gateway-model'}
    fx.session(path, 's1', [('assistant', {'model': anthropic, 'cost': 1.5, 'content': []}),
                            ('assistant', {'model': kilo, 'cost': 0.25, 'content': []}),
                            ('assistant', {'model': anthropic, 'cost': 0.1, 'content': []}),
                            ('assistant', {'model': kilo, 'content': []})])
    fx.session(path, 's0', fx.EXCHANGE)
    with closing(connect(path)) as db:
        unpriced, mixed = opencode_store.list_sessions(db)
    assert mixed.cost_by_provider == (('anthropic', 1.6), ('kilo', 0.25))
    assert unpriced.cost_by_provider == ()
