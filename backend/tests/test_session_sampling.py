import json

import session_sampling as sampling


def rows(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(json.dumps(row) for row in entries), encoding='utf-8')


def test_frozen_stratified_draw_and_unlabelled_review(tmp_path):
    roots = {p: tmp_path / p for p in sampling.PROVIDERS}
    for i in range(24):
        rows(roots['claude'] / 'project' / f's{i}.jsonl', [
            {'type': 'user', 'message': {'content': str(n)}} for n in range(80)])
        rows(roots['codex'] / '2026' / f'rollout-2026-01-01T12-00-00-s{i}.jsonl', [
            {'type': 'session_meta', 'payload': {'id': f's{i}', 'cwd': str(tmp_path)}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
             'content': [{'type': 'input_text', 'text': 'Test'}]}}])
    run = sampling.gather(roots, tmp_path / 'cache', 18)
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    cases = manifest['cases']
    assert len(cases) == 40 and all(case['status'] == 'collected' for case in cases)
    for provider in roots:
        drawn = [case for case in cases if case['provider'] == provider]
        assert len({c['identity'] for c in drawn}) == 20
        assert sum(c['independent_review'] for c in drawn) == 5
    assert all(c['window'][1] - c['window'][0] == 29 for c in cases if c['provider'] == 'claude')
    assert all(c['window'] == [1, 2] for c in cases if c['provider'] == 'codex')
    other = sampling.gather(roots, tmp_path / 'other', 18)
    assert json.loads((other / 'manifest.json').read_text(encoding='utf-8'))['cases'] == cases
    review = run / 'independent-review.json'
    assert len(json.loads(review.read_text(encoding='utf-8'))) == 10
    review.write_text('reviewer work', encoding='utf-8')
    rows(roots['claude'] / 'project/new.jsonl', [])
    assert sampling.gather(roots, tmp_path / 'cache', 18) == run
    assert review.read_text(encoding='utf-8') == 'reviewer work'
    assert json.loads((run / 'manifest.json').read_text(encoding='utf-8')) == manifest


def test_failures_retained_and_short_strata_exposed(tmp_path, monkeypatch):
    roots = {p: tmp_path / p for p in sampling.PROVIDERS}
    rows(roots['claude'] / 'project/empty.jsonl', [])
    rows(roots['claude'] / 'project/oversized.jsonl', ['too large'])
    monkeypatch.setattr(sampling, 'MAX_SOURCE_BYTES', 2)
    for subdir in ['a', 'b']:
        rows(roots['codex'] / subdir / 'rollout-duplicate.jsonl', [])
    run = sampling.gather(roots, tmp_path / 'cache', 1)
    data = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    assert len(data['cases']) == 3
    assert all(c['status'] == 'unavailable' for c in data['cases'])
    assert {c['reason'] for c in data['cases']} == {
        'Ambiguous native session identity', 'No replayable record positions', 'Source exceeds the replay byte limit'}
