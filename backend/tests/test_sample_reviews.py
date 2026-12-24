import json
from types import SimpleNamespace

import pytest

import sample_reviews as api
import session_sampling as sampling
import vault_io


def test_review_roundtrip_and_vault_isolation(tmp_path, monkeypatch):
    cache = tmp_path / 'cache'
    for module in (api, vault_io):
        monkeypatch.setattr(module, 'CACHE_ROOT', cache)
    roots = {p: tmp_path / p for p in sampling.PROVIDERS}
    for root in roots.values():
        root.mkdir()
    project = roots['claude'] / 'project'
    project.mkdir()
    (project / 'example.jsonl').write_text('{"type":"user","message":{"content":"Verify it."}}')
    monkeypatch.setattr(sampling, 'source_roots', lambda _: roots)
    pilot = SimpleNamespace(root=tmp_path / 'pilot')
    other = SimpleNamespace(root=tmp_path / 'other')
    legacy = cache / 'session-sampling'
    monkeypatch.setattr(sampling, 'SAMPLE_ROOT', legacy)
    monkeypatch.setattr(sampling, 'PILOT_VAULT', pilot.root)
    run = sampling.gather(roots, legacy, sampling.PILOT_SEED)
    selected = {'seed': str(sampling.PILOT_SEED), 'case_id': 'claude-01'}
    assert api.execute('list', {}, other)['seeds'] == []
    assert api.execute('list', {}, pilot)['seeds'] == [selected['seed']]
    with pytest.raises(ValueError):
        api.execute('case', selected, other)
    snapshot = (run / api.MANIFEST).read_bytes()
    original = api.execute('case', selected, pilot)
    args = {**selected, 'revision': original['revision'], 'packet_hash': original['packet_hash'],
            'reviewer_outcome': 'reusable lesson', 'evidence_locators': ['L1'],
            'reusable_lesson': 'Verify the outcome.', 'review_minutes': 1.5}
    with pytest.raises(ValueError):
        api.execute('save', {**args, 'evidence_locators': ['L9']}, pilot)
    saved = api.execute('save', args, pilot)
    assert saved == api.execute('case', selected, pilot)
    with pytest.raises(vault_io.WriteConflict):
        api.execute('save', args, pilot)
    assert json.loads((run / api.SHEET).read_bytes())[0]['review_minutes'] == 1.5
    assert (run / api.MANIFEST).read_bytes() == snapshot
    assert api.execute('create', selected, pilot)['cases'][0]['reviewed']
    big_seed = '18446744073709551615'
    new = api.execute('create', {'seed': big_seed}, other)
    assert new['seed'] == big_seed and not new['cases'][0]['reviewed']
    assert api.execute('create', {'seed': big_seed}, other) == new
    assert big_seed not in api.execute('list', {}, pilot)['seeds']
