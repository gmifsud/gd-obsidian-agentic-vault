import json
import os
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import pytest

import session_analysis as analysis
import session_openai as openai
import vault_io
from session_providers import discover_codex_sessions
from session_replay import build_packet, json_text, replay


@pytest.fixture
def paths(tmp_path, monkeypatch):
    root = tmp_path / 'vault'
    root.mkdir()
    cache = tmp_path / 'cache'
    monkeypatch.setattr(analysis, 'CACHE_ROOT', cache)
    monkeypatch.setattr(vault_io, 'CACHE_ROOT', cache)
    claude = tmp_path / 'claude'
    claude.mkdir()
    monkeypatch.setenv('CLAUDE_SESSIONS_PATH', str(claude))
    return SimpleNamespace(root=root), claude


def write_rows(path, rows):
    path.write_text('\n'.join(json.dumps(row) for row in rows) + '\n', encoding='utf-8')
    return path


def claude_source(root):
    path = write_rows(root / 'test.jsonl', [
        {'type': 'user', 'message': {'content': 'Audit the repository using the design as evidence.'}},
        {'type': 'assistant', 'message': {'content': 'I audited the design.'}},
        {'type': 'user', 'message': {'content': 'The target is the repository.'}},
    ])
    key_path = str(path).lower() if os.name == 'nt' else str(path)
    key = vault_io.digest(json_text(['claude', key_path, path.stem]))
    return path, dict(provider='claude', session_id=path.stem, source_key=key)


def local_model(name):
    return dict(provider='ollama', name=name, digest=f'{name}-digest')


def start_args(layout, root, models):
    path, source = claude_source(root)
    preview = analysis.execute('preview', {**source, 'window': [1, 2]}, layout)
    args = source | {key: preview[key] for key in ('window', 'source_revision', 'packet_sha256', 'protocol_sha256')}
    return path, args | dict(models=models, run_id=uuid4().hex), preview


def test_claude_preview_matches_offline_packet_and_changed_source_refuses_start(paths, monkeypatch):
    layout, root = paths
    path, args, preview = start_args(layout, root, [local_model('first')])
    case = dict(format='claude-code', path=path.name, sha256=preview['source_revision'],
                native_id=path.stem, windows=[preview['window']])
    _, events = replay(case, root)
    assert json_text(preview['packet']) == json_text(build_packet(events)[0])
    with path.open('a', encoding='utf-8') as handle:
        handle.write('{}\n')
    monkeypatch.setattr(analysis, 'installed_local_models', lambda: pytest.fail('Stale preview should fail before model lookup'))
    with pytest.raises(vault_io.WriteConflict, match='preview changed'):
        analysis.execute('start', args, layout)
    assert analysis.execute('history', args, layout)['runs'] == []


def test_two_model_job_keeps_partial_results_is_idempotent_and_can_be_reopened(paths, monkeypatch):
    layout, root = paths
    catalogue = [local_model('first'), local_model('second')]
    _, args, preview = start_args(layout, root, catalogue)
    monkeypatch.setattr(analysis, 'installed_local_models', lambda: catalogue)
    monkeypatch.setattr(analysis, '_model_config', local_model)
    requests = []

    def extract(model, packet, signals, expected):
        requests.append((model['name'], packet, signals, expected))
        if model['name'] == 'second':
            return {'status': 'error', 'reason': 'Model timeout'}
        return {'status': 'complete', 'findings': [{'decision_locator': 'L1.1'}]}

    monkeypatch.setattr(analysis, '_extract', extract)
    queued = analysis.execute('start', args, layout)
    assert queued['state'] == 'queued'
    assert analysis.execute('start', args, layout) == queued
    assert analysis.execute('work', {}, layout)['processed']
    assert [request[0] for request in requests] == ['first', 'second']
    assert requests[0][1:] == requests[1][1:]
    assert requests[0][1] == preview['packet']
    assert requests[0][-1] is None
    run = analysis.execute('status', args, layout)
    assert run['state'] == 'finished'
    assert [result['status'] for result in run['results']] == ['complete', 'error']
    assert not analysis.execute('work', {}, layout)['processed']
    reviewed = analysis.execute('review', args | dict(model_index=0, finding_index=0, verdict='supported',
                                                       note='Evidence backs this interpretation.'), layout)
    assert reviewed['reviews']['0:0']['verdict'] == 'supported'
    with pytest.raises(ValueError, match='selected session'):
        analysis.execute('status', args | {'source_key': 'f' * 64}, layout)
    with pytest.raises(vault_io.WriteConflict, match='different selection'):
        analysis.execute('start', {**args, 'models': catalogue[::-1]}, layout)


def test_interrupted_attempt_remains_visible_and_is_not_replayed(paths, monkeypatch):
    layout, root = paths
    model = local_model('first')
    _, args, _ = start_args(layout, root, [model])
    monkeypatch.setattr(analysis, 'installed_local_models', lambda: [model])
    analysis.execute('start', args, layout)
    with closing(analysis.connect(layout)) as db, db:
        db.execute("UPDATE analysis_run SET state = 'running' WHERE id = ?", (args['run_id'],))
    monkeypatch.setattr(analysis, 'run_local_model', lambda *_: pytest.fail('Interrupted run must not replay'))
    assert not analysis.execute('work', {}, layout)['processed']
    assert analysis.execute('status', args, layout)['state'] == 'interrupted'
    assert analysis.execute('delete', args, layout)['deleted']


def test_codex_preview_keeps_native_tool_links_and_skips_system_context(paths, monkeypatch):
    layout, _ = paths
    root = layout.root.parent / 'codex'
    root.mkdir()
    monkeypatch.setenv('CODEX_SESSIONS_PATH', str(root))
    native_id = '41807a59-0a05-4895-aeb2-3851a217646b'
    write_rows(root / f'rollout-2026-11-23T11-39-01-{native_id}.jsonl', [
        {'type': 'session_meta', 'payload': {'id': native_id, 'cwd': str(layout.root)}},
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'system',
                                             'content': [{'type': 'input_text', 'text': 'Hidden configuration.'}]}},
        {'type': 'response_item', 'payload': {'type': 'function_call', 'call_id': 'call-1'}},
        {'type': 'response_item', 'payload': {'type': 'function_call_output', 'call_id': 'call-1', 'output': 'Success.'}},
    ])
    record = discover_codex_sessions(root)[0]
    packet = analysis.execute('preview', dict(provider='codex', session_id=native_id, source_key=record.source_key), layout)
    assert [event['locator'] for event in packet['packet']] == ['L3', 'L4']
    assert packet['packet'][0]['related_locators'] == ('L4',)
    assert packet['source_revision'] == record.source_revision


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setenv('VAUM_OPENAI_ENABLED', '1')
    monkeypatch.setenv('OPENAI_API_KEY', 'fixture-key')
    monkeypatch.setattr(openai, 'HTTPSConnection', lambda *a, **kw: pytest.fail('Unexpected OpenAI connection'))


def sol(effort='xhigh', limit=12_000):
    return dict(provider='openai', name=openai.MODEL, effort=effort, max_output_tokens=limit)


def approve(layout, args):
    quote = analysis.execute('quote', args, layout)
    args = {**args, 'quote_id': quote['id'], 'approved': True}
    return quote, args


def test_offline_quote_with_dispatch_disabled_and_two_hosted_legs(paths, hosted, monkeypatch):
    monkeypatch.delenv('VAUM_OPENAI_ENABLED')
    monkeypatch.setattr(analysis, 'installed_local_models', lambda: pytest.fail('The quote must be computed locally'))
    layout, root = paths
    _, args, preview = start_args(layout, root, [sol('high'), sol()])
    quote, approved = approve(layout, {**args, 'budget_cents': 20, 'excluded_locators': ['L1']})
    forecast = quote['forecast']
    assert not quote['dispatch_ready']
    assert forecast['warning'] and not forecast['within_budget']
    assert len(forecast['calls']) == 2
    assert forecast['at_limit_usd_micros'] == sum(leg['at_limit_usd_micros'] for leg in forecast['calls'])
    assert quote['packet'][0]['locator'] == 'L2'
    assert 'timestamp' not in quote['packet'][0]
    assert preview['packet'][0]['locator'] == 'L1'
    with pytest.raises(vault_io.WriteConflict, match='exceeds the approved budget'):
        analysis.execute('start', approved, layout)
    _, within = approve(layout, {**args, 'models': [sol()], 'budget_cents': 20})
    with pytest.raises(PermissionError, match='disabled'):
        analysis.execute('start', within, layout)


@pytest.mark.parametrize('changes', [
    {'budget_cents': 21},
    {'excluded_locators': ['L1']},
    {'models': [sol('high')]},
    {'models': [sol(limit=11_000)]},
])
def test_mutating_a_hosted_approval_blocks_admission(paths, hosted, changes):
    layout, root = paths
    _, args, _ = start_args(layout, root, [sol()])
    args = {**args, 'budget_cents': 20}
    with pytest.raises(vault_io.WriteConflict, match='approve the hosted quote'):
        analysis.execute('start', args, layout)
    _, approved = approve(layout, args)
    with pytest.raises(vault_io.WriteConflict, match='quote changed'):
        analysis.execute('start', {**approved, **changes}, layout)
    assert analysis.execute('history', args, layout)['runs'] == []
    analysis.execute('start', approved, layout)


def test_quote_cannot_be_reused_for_a_new_run_or_used_after_expiry(paths, hosted, monkeypatch):
    layout, root = paths
    _, args, _ = start_args(layout, root, [sol()])
    args = {**args, 'budget_cents': 20}
    _, approved = approve(layout, args)
    accepted = analysis.execute('start', approved, layout)
    assert analysis.execute('start', approved, layout) == accepted
    with pytest.raises(vault_io.WriteConflict, match='already used'):
        analysis.execute('start', {**approved, 'run_id': uuid4().hex}, layout)
    _, expiring = approve(layout, {**args, 'run_id': uuid4().hex})
    later = analysis.time() + analysis.QUOTE_TTL_SECONDS + 1
    monkeypatch.setattr(analysis, 'time', lambda: later)
    with pytest.raises(vault_io.WriteConflict, match='expired'):
        analysis.execute('start', expiring, layout)


def test_queued_dispatch_checks_current_pricing_before_network_io(paths, hosted, monkeypatch):
    layout, root = paths
    _, args, _ = start_args(layout, root, [sol()])
    _, approved = approve(layout, {**args, 'budget_cents': 20})
    analysis.execute('start', approved, layout)
    monkeypatch.setattr(openai, 'RATES', {**openai.RATES, 'input_usd_micros': 3})
    analysis.execute('work', {}, layout)
    result = analysis.execute('status', approved, layout)['results'][0]
    assert result['status'] == 'blocked'
    assert result['cost_usd_micros'] == 0


def test_mixed_run_passes_the_approved_packet_to_both_models(paths, hosted, monkeypatch):
    layout, root = paths
    ollama = local_model('first')
    _, args, _ = start_args(layout, root, [ollama, sol()])
    monkeypatch.setattr(analysis, 'installed_local_models', lambda: [ollama])
    monkeypatch.setattr(analysis, '_model_config', local_model)
    packets = []

    def local_run(_model, packet, signals, _expected):
        packets.append((packet, signals))
        return dict(status='complete', findings=[{'decision_locator': 'L2'}])

    def hosted_run(_profile, packet, signals, _rates, _sha):
        packets.append((packet, signals))
        return dict(status='incomplete', cost_usd_micros=84_000)

    monkeypatch.setattr(analysis, '_extract', local_run)
    monkeypatch.setattr(openai, 'run', hosted_run)
    quote, approved = approve(layout, {**args, 'budget_cents': 20, 'excluded_locators': ['L1']})
    analysis.execute('start', approved, layout)
    analysis.execute('work', {}, layout)
    assert packets == [(quote['packet'], []), (quote['packet'], [])]
    saved = analysis.execute('status', approved, layout)
    assert saved['forecast'] == quote['forecast']
    assert [result['status'] for result in saved['results']] == ['complete', 'incomplete']
    assert saved['results'][1]['cost_usd_micros'] == 84_000


@pytest.mark.parametrize('reported_cost', [None, 300_000])
def test_unconfirmed_or_over_budget_usage_blocks_later_hosted_calls(paths, hosted, monkeypatch, reported_cost):
    layout, root = paths
    _, args, _ = start_args(layout, root, [sol('high'), sol()])
    _, approved = approve(layout, {**args, 'budget_cents': 30})
    analysis.execute('start', approved, layout)
    calls = []

    def send(*args):
        calls.append(args)
        return dict(status='error', cost_usd_micros=reported_cost)

    monkeypatch.setattr(openai, 'run', send)
    analysis.execute('work', {}, layout)
    assert len(calls) == 1
    saved = analysis.execute('status', approved, layout)
    assert [result['status'] for result in saved['results']] == ['error', 'blocked']
    assert saved['results'][0]['cost_usd_micros'] == reported_cost
