import json

import pytest

import session_discovery as discovery
from session_replay import build_packet, replay
from vault_io import digest


def make_case(tmp_path, rows, source_format='claude-code', name='case'):
    filename = f'{name}.json' if source_format == 'kilo-ui' else f'{name}.jsonl'
    path = tmp_path / filename
    if source_format == 'kilo-ui':
        raw = json.dumps(rows).encode()
    else:
        raw = '\n'.join(row if isinstance(row, str) else json.dumps(row) for row in rows).encode()
    path.write_bytes(raw)
    return dict(id=name, format=source_format, path=filename, native_id=name, sha256=digest(raw),
                windows=[[1, len(rows)]], expected=[])


def test_claude_replay_preserves_native_positions_and_bidirectional_tool_linkage(tmp_path):
    rows = [
        {'type': 'assistant', 'timestamp': 'previously-recorded', 'message': {'content': [
            {'type': 'text', 'text': 'Check branch state'},
            {'type': 'tool_use', 'id': 'call-1', 'name': 'git', 'input': {'command': 'status'}},
        ]}},
        'invalid json',
        {'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'call-1', 'content': 'clean'},
            {'type': 'image', 'source': {'data': 'not part of replay'}},
        ]}},
        {'type': 'image'},
    ]
    for source_format in ('claude-code', 'claude-cowork'):
        case = make_case(tmp_path, rows, source_format)
        meta, events = replay(case, tmp_path)
        assert replay(case, tmp_path) == (meta, events)
        assert meta['coverage'] == 'partial'
        assert set(meta['diagnostics']) == {'L2: malformed JSON', 'L3.2: omitted image block'}
        assert [event.locator for event in events] == ['L1.1', 'L1.2', 'L3.1']
        assert events[1].related_locators == ('L3.1',)
        assert events[2].related_locators == ('L1.2',)
        assert events[0].timestamp == 'previously-recorded'
        assert events[2].timestamp is None


def test_kilo_keeps_one_based_indices_and_reports_linkage_limit(tmp_path):
    case = make_case(tmp_path, [
        {'type': 'ask', 'ask': 'command', 'text': 'git status', 'ts': 40},
        {'type': 'say', 'say': 'reasoning', 'text': 'Filtered out'},
        {'type': 'say', 'say': 'command_output', 'text': '', 'ts': 42},
        {'type': 'say', 'say': 'user_feedback', 'text': 'no modifications are visible'},
    ], 'kilo-ui')
    meta, events = replay(case, tmp_path)
    assert [event.locator for event in events] == ['E1', 'E3', 'E4']
    assert events[1].timestamp == 42 and events[1].kind == 'tool_result'
    assert events[1].related_locators == ()
    assert 'stable tool call IDs' in meta['diagnostics'][0]


def test_manifest_refuses_revision_drift_and_overlapping_ranges(tmp_path):
    case = make_case(tmp_path, [{'type': 'user', 'message': {'content': 'Task'}}])
    with pytest.raises(ValueError, match='overlap'):
        replay({**case, 'windows': [[1, 1], [1, 2]]}, tmp_path)
    (tmp_path / case['path']).write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='fingerprint'):
        replay(case, tmp_path)


def test_signals_ignore_clean_confirmation_and_ground_later_conflicts():
    packet = [
        {'role': 'assistant', 'kind': 'completion', 'locator': 'L1', 'text': 'Fixed. Tests passed.'},
        {'role': 'user', 'kind': 'text', 'locator': 'L2', 'text': 'No changes needed.'},
        {'role': 'user', 'kind': 'text', 'locator': 'L3', 'text': 'Scrolling is still slow.'},
    ]
    assert discovery.signals_for(packet[:2]) == []
    assert discovery.signals_for(packet) == [{'category': 'completion_conflict', 'locators': ['L1', 'L3']}]


def test_engine_copies_exact_excerpts_and_rejects_unknown_locators():
    packet = [{'locator': 'L1', 'text': 'Tests passed'}, {'locator': 'L2', 'text': 'Still slow'}]
    finding = {field: 'analysis' for field in discovery.FIELDS} | {
        'category': 'completion_conflict',
        'decision_locator': 'L1',
        'evidence': [
            {'locator': 'L1', 'kind': 'supports'},
            {'locator': 'L2', 'kind': 'supports'},
        ],
    }
    expected = [dict(id='still-slow', category='completion_conflict', anchors=['L2'])]
    valid, _ = discovery.validate_response({'findings': [finding], 'abstention': ''}, packet)
    assert discovery.score(valid, expected)['reference_hits'] == ['still-slow']
    assert [ref['quote'] for ref in valid[0]['evidence']] == ['Tests passed', 'Still slow']
    finding['evidence'][1]['locator'] = 'Invented'
    invalid, _ = discovery.validate_response({'findings': [finding], 'abstention': ''}, packet)
    assert discovery.score(invalid, expected)['reference_misses'] == ['still-slow']
    assert discovery.score(invalid, expected)['unresolved_evidence'] == 1


def test_offline_comparison_retains_good_cases_when_a_source_is_unavailable(tmp_path):
    case = make_case(tmp_path, [{'type': 'user', 'message': {'content': 'Task'}}])
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'version': 1, 'cases': [
        {**case, 'id': 'unavailable', 'path': 'missing.jsonl'},
        case,
    ]}), encoding='utf-8')
    report = discovery.compare(manifest, None, None)
    assert discovery.compare(manifest, None, None) == report
    assert [row['status'] for row in report['cases']] == ['error', 'replayed']
    assert all(run['status'] == 'unavailable' for run in report['cases'][1]['runs'].values())


def test_packet_limit_reports_truncated_excerpts_and_omitted_locators(tmp_path):
    case = make_case(tmp_path, [
        {'type': 'user', 'message': {'content': 'x' * 5000}} for _ in range(25)
    ])
    _, events = replay(case, tmp_path)
    packet, omitted = build_packet(events)
    assert omitted and all(item['truncated'] for item in packet)
    assert len(discovery.json_text(packet)) <= 18_000
    assert len(packet) + len(omitted) == len(events)


def test_comparison_hides_expected_labels_and_preserves_an_independent_challenge(tmp_path, monkeypatch):
    case = make_case(tmp_path, [
        {'type': 'assistant', 'message': {'content': 'Fixed. Tests passed.'}},
        {'type': 'user', 'message': {'content': 'Scrolling is still slow.'}},
    ])
    case['expected'] = [dict(id='private-gold-annotation', category='completion_conflict', anchors=['L2'])]
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'version': 1, 'cases': [case]}), encoding='utf-8')
    calls = []

    def local_model(name):
        return {'name': name, 'family': name, 'digest': f'{name}-digest'}

    def local_reply(endpoint, payload):
        assert endpoint == '/api/chat'
        request = payload['messages'][1]['content']
        assert 'private-gold-annotation' not in request
        calls.append((payload['model'], json.loads(request)))
        response = {'findings': [], 'abstention': 'Extra evidence needed.'}
        return {'done': True, 'done_reason': 'stop', 'message': {'content': json.dumps(response)}}

    monkeypatch.setattr(discovery, '_local_model', local_model)
    monkeypatch.setattr(discovery, '_local_json', local_reply)
    runs = discovery.compare(manifest, 'extractor-test', 'challenger-test')['cases'][0]['runs']
    assert all(run['status'] == 'complete' for run in runs.values())
    assert [model for model, _ in calls] == ['extractor-test', 'extractor-test', 'challenger-test']
    assert calls[0][1]['events'] == calls[1][1]['events'] == calls[2][1]['events']
    assert 'signals' not in calls[0][1]
    assert calls[1][1]['signals'] == calls[2][1]['signals']


def test_loopback_model_selection_rejects_an_installed_remote_alias(monkeypatch):
    monkeypatch.setattr(discovery, '_local_json', lambda endpoint: {'models': [{
        'name': 'remote-alias', 'size': 1, 'digest': 'digest', 'remote_host': 'other',
        'details': {'format': 'gguf', 'family': 'abc'},
    }]})
    assert discovery._model_config('remote-alias')['status'] == 'unavailable'
