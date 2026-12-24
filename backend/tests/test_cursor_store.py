"""Cursor reader behaviour. Criterion IDs refer to docs/design-cursor-session-adapter-2026-12-10.md."""

from contextlib import closing
import sqlite3

import pytest

import cursor_fixtures as fx
import cursor_store as cs
from session_browsing import connect, discover, read_record


def read(path, composer_id, **kwargs):
    with closing(connect(path)) as db:
        return cs.read_conversation(db, composer_id, **kwargs)


def test_agent_log_order_parts_and_tool_pairing(tmp_path):
    """CUR-AC2: field-1 order gives positions; parts become events; tool call and result link."""
    path = fx.create(tmp_path / 'state.vscdb')
    refs = fx.agent_conversation(path, 'c1', fx.TOOL_EXCHANGE, name='Synthetic')
    conversation = read(path, 'c1')
    assert conversation.format == cs.FORMAT_AGENT_BLOB and conversation.record_extent == 5
    assert [(e.position, e.role, e.kind) for e in conversation.events] == [
        (1, 'system', 'text'), (2, 'user', 'text'), (3, 'assistant', 'reasoning'), (3, 'assistant', 'text'),
        (3, 'assistant', 'tool_use'), (4, 'tool', 'tool_result'),
        (5, 'assistant', 'reasoning'), (5, 'assistant', 'image'), (5, 'assistant', 'text')]
    call, result = conversation.events[4], conversation.events[5]
    assert call.locator == f'M3.3@{refs[2][:12]}' and call.tool == 'run' and call.text == '{"cmd":"check"}'
    assert call.related_locators == (result.locator,) and result.related_locators == (call.locator,)
    assert conversation.events[6].text.startswith('[redacted reasoning')
    assert all(e.timestamp is None for e in conversation.events)
    assert '1 redacted-reasoning parts: encrypted by the model provider; placeholder shown' in conversation.diagnostics
    assert '1 image parts: attachment not shown' in conversation.diagnostics
    assert conversation.diagnostics[-1] == cs.AGENT_COVERAGE


def test_integrity_missing_and_opaque_blobs_keep_positions(tmp_path):
    """CUR-AC3: unreadable blobs become diagnostics; later positions are unchanged; tampered content is withheld."""
    path = fx.create(tmp_path / 'state.vscdb')
    good = fx.blob(path, {'role': 'user', 'content': 'kept'})
    tampered = fx.blob(path, {'role': 'assistant', 'content': 'original'})
    fx.put(path, 'agentKv:blob:' + tampered, b'{"role":"assistant","content":"altered"}')
    opaque = fx.blob(path, b'\x89PNG\r\n\x1a\n' + bytes(64))
    missing = 'ab' * 32
    last = fx.blob(path, {'role': 'assistant', 'content': [{'type': 'tool-call', 'toolCallId': 'lost', 'args': {}}]})
    fx.composer(path, 'c1', conversationState=fx.state([good, tampered, opaque, missing, last]))
    conversation = read(path, 'c1')
    assert [(e.position, e.text) for e in conversation.events] == [(1, 'kept'), (5, '{}')]
    assert 'altered' not in str(conversation) and conversation.record_extent == 5
    assert conversation.diagnostics[:3] == (
        f'M2@{tampered[:12]}: integrity mismatch; content withheld',
        f'M3@{opaque[:12]}: opaque blob, 72 bytes, not decoded',
        f'M4@{missing[:12]}: blob missing')
    assert '1 unmatched tool events: tool pairing incomplete' in conversation.diagnostics


def test_bubble_history_preferred_over_agent_log(tmp_path):
    """CUR-AC4: when both bodies exist, the UI history wins because the agent log may be compacted."""
    path = fx.create(tmp_path / 'state.vscdb')
    refs = [fx.blob(path, {'role': 'user', 'content': 'compacted summary'})]
    fx.bubble_conversation(path, 'c1', [
        {'type': 1, 'text': 'First question', 'createdAt': 1},
        {'type': 2, 'text': 'Answer', 'toolFormerData': {'name': 'run'}, 'toolResults': ['ok'], 'createdAt': 2}],
        conversationState=fx.state(refs))
    conversation = read(path, 'c1')
    assert conversation.format == cs.FORMAT_BUBBLE
    assert [(e.locator, e.role, e.kind, e.tool) for e in conversation.events] == [
        ('B1.1@b0', 'user', 'text', None), ('B2.1@b1', 'assistant', 'text', None),
        ('B2.2@b1', 'tool', 'tool_use', 'run'), ('B2.3@b1', 'tool', 'tool_result', None)]
    assert conversation.diagnostics == (cs.BUBBLE_NO_CALL_IDS,)


def test_listing_classifies_every_composer(tmp_path):
    """CUR-AC1: every composer is listed with a format; counts come from metadata only."""
    path = fx.create(tmp_path / 'state.vscdb')
    fx.agent_conversation(path, 'agent', fx.TOOL_EXCHANGE)
    fx.bubble_conversation(path, 'bubble', [{'type': 1, 'text': 'Q'}])
    fx.composer(path, 'empty', conversationState='~')
    fx.composer(path, 'unrecognised', conversationState=fx.state([], fx.length_field(13, b'x' * 32)))
    fx.composer(path, 'unreadable', conversationState='~not base64!')
    with closing(connect(path)) as db:
        listed = {h.composer_id: (h.format, h.ref_count) for h in cs.list_conversations(db)}
    assert listed == {'agent': ('agent-blob', 5), 'bubble': ('bubble', 1), 'empty': ('empty', 0),
                      'unrecognised': ('unrecognised', 0), 'unreadable': ('unreadable-state', 0)}
    with pytest.raises(cs.CursorStoreError, match='Unreadable Cursor conversation state: not base64'):
        read(path, 'unreadable')
    with pytest.raises(cs.CursorStoreError, match='Unrecognised'):
        read(path, 'unrecognised')


def test_revision_is_deterministic_and_content_sensitive(tmp_path):
    """CUR-AC5: same content gives the same revision regardless of row order; changed content changes it."""
    first, second = fx.create(tmp_path / 'a.vscdb'), fx.create(tmp_path / 'b.vscdb')
    fx.agent_conversation(first, 'c1', fx.TOOL_EXCHANGE)
    refs = [fx.blob(second, message) for message in reversed(fx.TOOL_EXCHANGE)][::-1]  # reversed physical order
    fx.composer(second, 'c1', conversationState=fx.state(refs))
    revision = read(first, 'c1').revision
    assert revision == read(first, 'c1').revision == read(second, 'c1').revision
    fx.agent_conversation(second, 'c1', fx.TOOL_EXCHANGE[:-1])
    assert read(second, 'c1').revision != revision


def test_byte_limit_and_missing_body_raise(tmp_path):
    """CUR-AC8: over-limit and absent bodies raise CursorStoreError (a ValueError) for the sampler."""
    path = fx.create(tmp_path / 'state.vscdb')
    fx.agent_conversation(path, 'c1', fx.TOOL_EXCHANGE)
    with pytest.raises(ValueError, match=cs.BYTE_LIMIT_REASON):
        read(path, 'c1', max_bytes=100)
    with pytest.raises(ValueError, match='metadata only'):
        read(path, 'absent')


def test_browsing_lists_and_reads_agent_log_read_only(tmp_path):
    """CUR-AC1/CUR-AC6: the Sessions page shows new-format chats with counts, locators and no writes."""
    path = fx.create(tmp_path / 'state.vscdb')
    fx.agent_conversation(path, 'agent', fx.TOOL_EXCHANGE, name='Agent chat', createdAt=1000)
    fx.composer(path, 'draft')
    records, outcomes = discover(['cursor'], [('cursor', 'Cursor', 'cursor', path)])
    by_id = {r['_native']: r for r in records}
    assert outcomes[0]['status'] == 'complete'
    assert by_id['agent']['messageCount'] == 5 and by_id['agent']['parseStatus'] == 'unqualified'
    assert by_id['draft']['parseStatus'] == 'metadata-only'
    messages, diagnostics = read_record(by_id['agent'])
    assert [m['kind'] for m in messages][:3] == ['text', 'text', 'reasoning']
    assert messages[4]['locator'].startswith('M3.3@') and diagnostics[-1] == cs.AGENT_COVERAGE
    assert read_record(by_id['draft']) == ([], [cs.EMPTY_BODY])
    with closing(connect(path)) as db, pytest.raises(sqlite3.OperationalError):
        db.execute('DELETE FROM cursorDiskKV')
