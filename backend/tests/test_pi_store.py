"""Pi session reader: header, event order, tool pairing and coverage reporting (ledger PRD slice 2)."""

import json

import pi_fixtures as fx
import pi_store


def parse(rows, fallback='from-filename'):
    return pi_store.parse('\n'.join(row if isinstance(row, str) else json.dumps(row) for row in rows).encode(), fallback)


def test_header_events_and_tool_pairing():
    session = parse(fx.EXCHANGE)
    assert (session.session_id, session.cwd, session.title) == ('pi-session-1', 'D:/synthetic', 'Run the check')
    assert (session.model_provider, session.model_id, session.message_count) == ('anthropic', 'synthetic-model', 5)
    assert (session.started_at, session.updated_at) == ('2026-01-01T12:00:00.000Z', '2026-01-01T12:00:09.000Z')
    assert session.record_extent == 8 and session.diagnostics == ()
    assert [(e.position, e.locator, e.role, e.kind) for e in session.events] == [
        (3, 'L3.1', 'user', 'text'),
        (4, 'L4.1', 'assistant', 'reasoning'), (4, 'L4.2', 'assistant', 'text'), (4, 'L4.3', 'assistant', 'tool_use'),
        (5, 'L5.1', 'tool', 'tool_result'), (6, 'L6.1', 'assistant', 'tool_use'), (7, 'L7.1', 'tool', 'tool_error')]
    use, result = session.events[3:5]
    assert (use.tool, use.call_id, use.text, use.related_locators) == ('bash', 'call-1', '{"command":"check"}', ('L5.1',))
    assert (result.tool, result.text, result.related_locators) == ('bash', 'passed', ('L4.3',))
    failed_use, failed = session.events[5:7]
    assert failed_use.related_locators == ('L7.1',) and failed.related_locators == ('L6.1',)
    assert session.events[0].timestamp == '2026-01-01T12:00:02.000Z'


def test_coverage_limits_are_reported_and_identity_falls_back_to_the_filename():
    session = parse(['{not json', '[]', fx.message('system', 'Plain string body'),
                     fx.message('assistant', [{'type': 'hologram'}, {'type': 'toolCall', 'name': 'bash', 'arguments': {}}]),
                     {'type': 'future_record'}, fx.message('assistant', {'unexpected': 'shape'})])
    assert session.session_id == 'from-filename' and session.record_extent == 6 and session.model_provider is None
    assert [(e.locator, e.role, e.kind) for e in session.events] == [
        ('L3.1', 'system', 'text'), ('L4.1', 'assistant', 'unknown'), ('L4.2', 'assistant', 'tool_use')]
    assert session.diagnostics == (
        'L1: malformed JSON', 'L2: expected an object', 'L6: unsupported message content',
        '1 tool events without a call ID: tool pairing incomplete',
        "1 unknown content type 'hologram': shown as unknown events",
        "1 unknown record type 'future_record': not shown")


def test_filename_identity():
    from pathlib import Path
    assert pi_store.filename_id(Path('2026-01-01T12-00-00-000Z_01a2-uuid.jsonl')) == '01a2-uuid'
    assert pi_store.filename_id(Path('plain.jsonl')) == 'plain'


def test_usage_is_summed_over_assistant_messages_and_unknown_when_absent():
    session = parse(fx.EXCHANGE)
    assert (session.tokens_input, session.tokens_output, session.tokens_cache_read, session.tokens_cache_write) == (110, 22, 300, 5)
    assert session.cost_usd == 0.0135 and session.model_providers == ('anthropic', 'openai')
    bare = parse([fx.message('assistant', [{'type': 'text', 'text': 'No usage recorded'}])])
    assert (bare.tokens_input, bare.cost_usd, bare.model_providers) == (None, None, ())


def test_cost_is_split_by_the_provider_of_each_assistant_message():
    assert parse(fx.EXCHANGE).cost_by_provider == (('anthropic', 0.0125), ('openai', 0.001))
    unpriced = parse([fx.message('assistant', [], provider='anthropic', usage={'input': 1})])
    assert unpriced.cost_by_provider == ()
