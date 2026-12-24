"""Sampling adapter contract and Cursor stratum. Criterion IDs refer to the Cursor adapter design doc."""

import json
import sqlite3

import pytest

import cursor_fixtures as fx
import session_sampling as sampling
from sampling_sources import ADAPTERS
from session_browsing import source_key


def rows(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(json.dumps(row) for row in entries), encoding='utf-8')


def claude_root(tmp_path):
    root = tmp_path / 'claude'
    rows(root / 'project' / 's1.jsonl', [{'type': 'user', 'message': {'content': str(n)}} for n in range(3)])
    return root


def codex_root(tmp_path):
    root = tmp_path / 'codex'
    rows(root / '2026' / 'rollout-2026-01-01T12-00-00-s1.jsonl', [
        {'type': 'session_meta', 'payload': {'id': 's1', 'cwd': str(tmp_path)}},
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
         'content': [{'type': 'input_text', 'text': 'Test'}]}}])
    return root


def cursor_root(tmp_path):
    path = fx.create(tmp_path / 'state.vscdb')
    fx.agent_conversation(path, 'c1', fx.TOOL_EXCHANGE)
    return path


BUILDERS = {'claude': claude_root, 'codex': codex_root, 'cursor': cursor_root}


@pytest.mark.parametrize('provider', sorted(ADAPTERS))
def test_adapter_contract(tmp_path, provider):
    """CUR-AC7: every adapter freezes a frame, orders positions from 1 and repeats its revision."""
    adapter, root = ADAPTERS[provider], BUILDERS[provider](tmp_path).resolve()
    with pytest.raises(OSError):
        adapter.frame(tmp_path / 'absent')
    frame = adapter.frame(root)
    assert len(frame.identities) == 1
    identity, paths = next(iter(frame.identities.items()))
    first = adapter.collect(root, identity, paths, sampling.MAX_SOURCE_BYTES)
    again = adapter.collect(root, identity, paths, sampling.MAX_SOURCE_BYTES)
    assert first.revision == again.revision and first.events == again.events
    positions = [event.position for event in first.events]
    assert positions == sorted(positions) and 1 <= positions[0] and positions[-1] <= first.record_extent
    assert len({event.locator for event in first.events}) == len(first.events)


def test_cursor_stratum_drawn_with_exclusions_and_linked_identity(tmp_path):
    """CUR-AC7/CUR-AC9: Cursor joins the draw, exclusions are recorded, keys match the Sessions page."""
    db = fx.create(tmp_path / 'state.vscdb')
    for index in range(25):
        fx.agent_conversation(db, f'c{index:02d}', fx.TOOL_EXCHANGE + [{'role': 'user', 'content': f'turn {index}'}])
    fx.composer(db, 'draft')
    fx.composer(db, 'broken', conversationState='~not base64!')
    roots = {'claude': claude_root(tmp_path), 'codex': codex_root(tmp_path), 'cursor': db}
    run = sampling.gather(roots, tmp_path / 'cache', 3)
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    cursor = [case for case in manifest['cases'] if case['provider'] == 'cursor']
    assert len(manifest['frames']['cursor']) == 26 and len(cursor) == 20
    assert manifest['frame_exclusions'] == {'cursor': {'empty': 1, 'unrecognised': 0}}
    assert 'unavailable_strata' not in manifest
    collected = [case for case in cursor if case['status'] == 'collected']
    assert all(case['window'] == [1, 6] and case['packet'] for case in collected)
    assert all(case['source_key'] == source_key('cursor', db, case['identity']) for case in collected)
    broken = [case for case in cursor if case['identity'] == 'broken']
    assert all(case['status'] == 'unavailable' and 'Unreadable' in case['reason'] for case in broken)
    assert len(collected) + len(broken) == 20


def test_missing_optional_store_is_recorded_not_hidden(tmp_path):
    """CUR-AC7: an absent Cursor install leaves required strata intact and names the missing stratum."""
    roots = {'claude': claude_root(tmp_path), 'codex': codex_root(tmp_path), 'cursor': tmp_path / 'absent.vscdb'}
    manifest = json.loads((sampling.gather(roots, tmp_path / 'cache', 3) / 'manifest.json').read_text(encoding='utf-8'))
    assert set(manifest['frames']) == {'claude', 'codex'}
    assert manifest['unavailable_strata'] == {'cursor': 'Source does not exist'}


def test_cursor_collect_is_stable_while_cursor_writes(tmp_path):
    """CUR-AC7: an open writer on the live WAL store does not invalidate collection (no stat check)."""
    db = fx.create(tmp_path / 'state.vscdb', wal=True)
    fx.agent_conversation(db, 'c1', fx.TOOL_EXCHANGE)
    writer = sqlite3.connect(db)
    try:
        writer.execute('BEGIN IMMEDIATE')
        writer.execute("INSERT INTO cursorDiskKV VALUES('agentKv:other', x'00')")
        case = sampling.collect_case(db, 'cursor', 'c1', ['state.vscdb'], 3)
    finally:
        writer.rollback()
        writer.close()
    assert case['status'] == 'collected' and case['record_extent'] == 5
