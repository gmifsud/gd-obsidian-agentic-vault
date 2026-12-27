"""Billing accounts and monthly spend from per-reply cost lines (ledger PRD, billing slice)."""

from contextlib import closing
import json
import sqlite3

import pytest
import yaml

import billing
from billing import ANTHROPIC_KEY, KILO_CREDITS, OPENAI_KEY, UNKNOWN, CostLine
import opencode_fixtures as ofx
import opencode_store
import pi_fixtures as pfx
from session_browsing import connect
from session_providers import scan_sessions

DEC_1 = 1796083200000  # 2026-12-01T00:00:00Z in milliseconds
NOV_30 = DEC_1 - 1


@pytest.mark.parametrize('provider, model, expected', [
    ('anthropic', 'claude-fable-5-2', ANTHROPIC_KEY),
    ('kilo', 'anthropic/claude-fable-5.1', ANTHROPIC_KEY),
    ('openai', 'gpt-6.2-sol', OPENAI_KEY),
    ('kilo', 'openai/gpt-6.2-astra', OPENAI_KEY),
    ('kilo', 'z-ai/glm-5.4', KILO_CREDITS),
    ('kilo', 'kilo-auto/frontier', UNKNOWN),
    ('openai-codex', 'gpt-6.2-sol', UNKNOWN),
    ('copilot-plus', 'glm-5.2', UNKNOWN),
])
def test_account_follows_the_provider_and_the_model_prefix(provider, model, expected):
    assert billing.account(provider, model) == expected


def kilo_db(path, messages):
    """``messages`` are ``(time_created ms, data)``; only assistant messages carry cost."""
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE message(id TEXT, session_id TEXT, time_created INTEGER, data TEXT)')
        for index, (created, data) in enumerate(messages):
            db.execute('INSERT INTO message VALUES(?,?,?,?)', (str(index), 's1', created, json.dumps(data)))
    return path


def test_kilo_lines_group_assistant_cost_by_utc_month_provider_and_model(tmp_path):
    path = kilo_db(tmp_path / 'kilo.db', [
        (NOV_30, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'anthropic/claude-fable-5.1', 'cost': 1.0}),
        (DEC_1, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'anthropic/claude-fable-5.1', 'cost': 0.5}),
        (DEC_1 + 5, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'anthropic/claude-fable-5.1', 'cost': 0.25}),
        (DEC_1, {'role': 'user', 'cost': 9.0}),
        (DEC_1, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'z-ai/glm-5.4'}),
    ])
    with closing(connect(path)) as db:
        assert billing.kilo_lines(db) == (CostLine('2026-11', 'kilo', 'anthropic/claude-fable-5.1', 1.0),
                                          CostLine('2026-12', 'kilo', 'anthropic/claude-fable-5.1', 0.75))


def test_opencode_and_pi_readers_produce_cost_lines(tmp_path):
    path = ofx.create(tmp_path / 'opencode.db')
    ofx.session(path, 's1', [('assistant', {'model': ofx.MODEL, 'cost': 1.5, 'content': []}),
                             ('assistant', {'model': {'providerID': 'kilo', 'id': 'openai/x'}, 'cost': 0.25, 'content': []})])
    with closing(connect(path)) as db:
        header, = opencode_store.list_sessions(db)
    assert header.cost_lines == (CostLine('1970-01', 'anthropic', 'synthetic-model', 1.5),
                                 CostLine('1970-01', 'kilo', 'openai/x', 0.25))
    pi = pfx.write(tmp_path / 'pi')
    import pi_store
    from session_replay import read_source
    assert pi_store.parse(read_source(pi), 'x').cost_lines == (CostLine('2026-01', 'anthropic', 'synthetic-model', 0.0125),
                                                                CostLine('2026-01', 'openai', 'other-model', 0.001))


def test_record_and_note_carry_cost_by_account(tmp_path):
    from session_catalogue import catalogue_records
    from test_session_catalogue import _vault
    path = ofx.create(tmp_path / 'opencode.db')
    ofx.session(path, 's1', [('user', {'text': 'Go'}),
                             ('assistant', {'model': {'providerID': 'kilo', 'id': 'anthropic/c'}, 'cost': 1.0, 'content': []}),
                             ('assistant', {'model': {'providerID': 'kilo', 'id': 'z-ai/glm'}, 'cost': 0.5, 'content': []})])
    record, = scan_sessions(['opencode'], {'opencode': path})[0]
    assert record.cost_by_account == ((ANTHROPIC_KEY, 1.0), (KILO_CREDITS, 0.5))
    note, = catalogue_records(_vault(tmp_path), [record]).written
    text = note.read_text(encoding='utf-8')
    assert yaml.safe_load(text.split('---\n', 2)[1])['cost_by_account'] == 'anthropic-key 1.0, kilo-credits 0.5'
    assert '- **Cost by billing account (USD):** anthropic-key 1.0, kilo-credits 0.5' in text


def test_monthly_spend_sums_every_store_by_account_and_names_its_sources(tmp_path):
    opencode = ofx.create(tmp_path / 'opencode.db')
    ofx.session(opencode, 's1', [('assistant', {'model': ofx.MODEL, 'cost': 2.0, 'content': []})])
    kilo = kilo_db(tmp_path / 'kilo.db', [
        (DEC_1, {'role': 'assistant', 'providerID': 'anthropic', 'modelID': 'claude', 'cost': 0.5}),
        (DEC_1, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'kilo-auto/frontier', 'cost': 3.0})])
    stores = [('opencode', 'opencode', 'opencode', opencode), ('kilocode', 'Kilo CLI', 'kilo', kilo),
              ('pi', 'Pi', 'pi', tmp_path / 'absent')]
    report = billing.spend(stores)
    assert report['unavailable'] == ['Pi']
    assert report['rows'] == [
        {'month': '1970-01', 'account': ANTHROPIC_KEY, 'cost_usd': 2.0, 'sources': {'opencode': 2.0}},
        {'month': '2026-12', 'account': ANTHROPIC_KEY, 'cost_usd': 0.5, 'sources': {'Kilo CLI': 0.5}},
        {'month': '2026-12', 'account': UNKNOWN, 'cost_usd': 3.0, 'sources': {'Kilo CLI': 3.0}},
    ]
    assert [row['month'] for row in billing.spend(stores, month='2026-12')['rows']] == ['2026-12', '2026-12']


def test_spend_command_prints_a_table_or_json(tmp_path, monkeypatch):
    from typer.testing import CliRunner
    import session_browsing
    import vault_manager
    kilo = kilo_db(tmp_path / 'kilo.db', [
        (DEC_1, {'role': 'assistant', 'providerID': 'kilo', 'modelID': 'anthropic/claude', 'cost': 1.25})])
    monkeypatch.setattr(session_browsing, 'stores', lambda: [('kilocode', 'Kilo CLI', 'kilo', kilo)])
    as_json = CliRunner().invoke(vault_manager.app, ['spend', '--month', '2026-12', '--json'])
    assert as_json.exit_code == 0
    assert json.loads(as_json.stdout)['rows'] == [
        {'month': '2026-12', 'account': ANTHROPIC_KEY, 'cost_usd': 1.25, 'sources': {'Kilo CLI': 1.25}}]
    table = CliRunner().invoke(vault_manager.app, ['spend'])
    assert table.exit_code == 0 and 'anthropic-key' in table.stdout and '1.25' in table.stdout
