"""opencode and Pi sessions reach the catalogue with usage and the Sessions page identity (ledger PRD slice 4)."""

import opencode_fixtures as ofx
import pi_fixtures as pfx
from session_browsing import source_key
from session_providers import scan_sessions
from test_session_catalogue import _vault


def test_scan_reports_usage_and_links_to_the_sessions_page(tmp_path):
    db = ofx.create(tmp_path / 'opencode.db')
    ofx.session(db, 's1', ofx.EXCHANGE, usage=(1.25, 100, 20, 300, 0))
    ofx.session(db, 's0', model=None)
    root = tmp_path / 'pi'
    file = pfx.write(root)
    records, outcomes = scan_sessions(['opencode', 'pi'], {'opencode': db, 'pi': root})
    assert [(o['provider'], o['status'], o['count']) for o in outcomes] == [('opencode', 'complete', 2), ('pi', 'complete', 1)]
    empty, full, pi = sorted(records, key=lambda r: (r.provider, r.session_id))
    assert (full.model_provider, full.model, full.cost_usd, full.tokens_input, full.message_count) == (
        'anthropic', 'synthetic-model', 1.25, 100, 5)
    assert full.started_at.startswith('1970-01-01T00:00:01') and full.project == 'D:/synthetic'
    assert full.source_key == source_key('opencode', db, 's1')
    assert (empty.cost_usd, empty.model_provider, empty.parse_status) == (None, '', 'metadata-only')
    assert (pi.model_provider, pi.model, pi.cost_usd, pi.tokens_output) == ('anthropic, openai', 'other-model, synthetic-model', 0.0135, 22)
    assert pi.source_key == source_key('pi', file, 'pi-session-1') and pi.size_bytes == file.stat().st_size


def test_model_comes_from_the_assistant_records_that_name_the_provider(tmp_path):
    # The session's last selection (openai) served nothing; every assistant record is anthropic.
    db = ofx.create(tmp_path / 'opencode.db')
    ofx.session(db, 's1', ofx.EXCHANGE, model={'providerID': 'openai', 'id': 'selected-only', 'variant': 'high'})
    root = tmp_path / 'pi'
    pfx.write(root, [*pfx.EXCHANGE, {'type': 'model_change', 'provider': 'openai', 'modelId': 'selected-only'}])
    records, _ = scan_sessions(['opencode', 'pi'], {'opencode': db, 'pi': root})
    opencode, pi = sorted(records, key=lambda r: r.provider)
    assert (opencode.model_provider, opencode.model) == ('anthropic', 'synthetic-model')
    assert (pi.model_provider, pi.model) == ('anthropic, openai', 'other-model, synthetic-model')


def test_scan_carries_cost_by_provider(tmp_path):
    db = ofx.create(tmp_path / 'opencode.db')
    ofx.session(db, 's1', [('user', {'text': 'Go'}), ('assistant', {'model': ofx.MODEL, 'cost': 0.5, 'content': []})])
    root = tmp_path / 'pi'
    pfx.write(root)
    records, _ = scan_sessions(['opencode', 'pi'], {'opencode': db, 'pi': root})
    opencode, pi = sorted(records, key=lambda r: r.provider)
    assert opencode.cost_by_provider == (('anthropic', 0.5),)
    assert pi.cost_by_provider == (('anthropic', 0.0125), ('openai', 0.001))


def test_missing_native_stores_are_reported(tmp_path):
    _, outcomes = scan_sessions(['opencode', 'pi'], {'opencode': tmp_path / 'absent.db', 'pi': tmp_path / 'absent'})
    assert [o['status'] for o in outcomes] == ['error', 'error']


def test_catalogue_operation_writes_usage_notes_and_reports_empty_sessions(tmp_path, monkeypatch):
    from lifecycle_service import execute
    db = ofx.create(tmp_path / 'opencode.db')
    ofx.session(db, 's1', ofx.EXCHANGE, usage=(1.25, 100, 20, 300, 0), title='Ledger run')
    ofx.session(db, 's0', model=None)
    monkeypatch.setenv('OPENCODE_DB', str(db))
    monkeypatch.setenv('PI_SESSIONS_PATH', str(tmp_path / 'absent'))
    layout = _vault(tmp_path)
    result = execute('catalogue', {'providers': ['opencode']}, layout)
    assert result['status'] == 'complete' and result['empty_count'] == 1
    assert result['written'] == ['35_Sessions/opencode - Ledger run.md']
    assert 'cost_usd: 1.25' in (layout.root / result['written'][0]).read_text(encoding='utf-8')
