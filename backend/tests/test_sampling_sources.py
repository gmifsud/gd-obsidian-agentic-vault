"""Sampling adapter contract and Cursor stratum. Criterion IDs refer to the Cursor adapter design doc."""

import json
import sqlite3

import pytest

import cursor_fixtures as fx
import opencode_fixtures as ofx
import pi_fixtures as pfx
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


def opencode_root(tmp_path):
    path = ofx.create(tmp_path / 'opencode.db')
    ofx.session(path, 's1', ofx.EXCHANGE)
    return path


def pi_root(tmp_path):
    pfx.write(tmp_path / 'pi')
    return tmp_path / 'pi'


BUILDERS = {'claude': claude_root, 'codex': codex_root, 'cursor': cursor_root, 'opencode': opencode_root, 'pi': pi_root}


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


def test_opencode_stratum_drawn_with_exclusions_and_linked_identity(tmp_path):
    """Ledger PRD slice 1: opencode joins the draw, empty sessions are counted, keys match the Sessions page."""
    db = ofx.create(tmp_path / 'opencode.db')
    for index in range(25):
        ofx.session(db, f's{index:02d}', ofx.EXCHANGE)
    ofx.session(db, 'empty')
    roots = {'claude': claude_root(tmp_path), 'codex': codex_root(tmp_path), 'opencode': db}
    manifest = json.loads((sampling.gather(roots, tmp_path / 'cache', 3) / 'manifest.json').read_text(encoding='utf-8'))
    cases = [case for case in manifest['cases'] if case['provider'] == 'opencode']
    assert len(manifest['frames']['opencode']) == 25 and len(cases) == 20
    assert manifest['frame_exclusions'] == {'opencode': {'empty': 1}}
    assert all(case['status'] == 'collected' and case['window'] == [1, 5] and case['packet'] for case in cases)
    assert all(case['source_key'] == source_key('opencode', db, case['identity']) for case in cases)


def test_opencode_collect_is_stable_while_opencode_writes(tmp_path):
    """Ledger PRD slice 1: an open writer on the live WAL store does not invalidate collection."""
    db = ofx.create(tmp_path / 'opencode.db', wal=True)
    ofx.session(db, 's1', ofx.EXCHANGE)
    writer = sqlite3.connect(db)
    try:
        writer.execute('BEGIN IMMEDIATE')
        writer.execute("INSERT INTO session_message VALUES('other','s1','user',99,1,1,'{}')")
        case = sampling.collect_case(db, 'opencode', 's1', ['opencode.db'], 3)
    finally:
        writer.rollback()
        writer.close()
    assert case['status'] == 'collected' and case['record_extent'] == 5


def test_pi_stratum_links_to_the_sessions_page_and_detects_a_changed_file(tmp_path, monkeypatch):
    """Ledger PRD slice 2: Pi joins the draw, keys match the Sessions page, a file changed mid-read is refused."""
    root = (tmp_path / 'pi').resolve()
    path = pfx.write(root)
    roots = {'claude': claude_root(tmp_path), 'codex': codex_root(tmp_path), 'pi': root}
    manifest = json.loads((sampling.gather(roots, tmp_path / 'cache', 3) / 'manifest.json').read_text(encoding='utf-8'))
    case, = [case for case in manifest['cases'] if case['provider'] == 'pi']
    assert case['status'] == 'collected' and case['window'] == [1, 8] and case['session_id'] == 'pi-session-1'
    assert case['source_key'] == source_key('pi', path, 'pi-session-1')
    adapter = ADAPTERS['pi']
    original = adapter.read

    def read_then_append(*args):
        evidence = original(*args)
        path.write_text(path.read_text(encoding='utf-8') + '\n{}', encoding='utf-8')
        return evidence
    monkeypatch.setattr(adapter, 'read', read_then_append)
    changed = sampling.collect_case(root, 'pi', case['identity'], case['paths'], 3)
    assert changed['status'] == 'unavailable' and 'changed during collection' in changed['reason']
