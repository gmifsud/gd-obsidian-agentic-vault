import json

import pytest

import session_discovery as discovery
import session_openai as openai


def profile():
    return dict(provider='openai', name=openai.MODEL, effort='xhigh', max_output_tokens=12_000)


@pytest.mark.parametrize('state, expected_status', [('completed', 'complete'), ('incomplete', 'incomplete'),
                                                     ('malformed', 'error'), ('timeout', 'uncertain')])
def test_responses_contract_without_network_and_usage_on_partial_results(monkeypatch, state, expected_status):
    monkeypatch.setenv('VAUM_OPENAI_ENABLED', '1')
    monkeypatch.setenv('OPENAI_API_KEY', 'fixture-key')
    packet = [{'locator': 'L1', 'text': 'Fixed.'}, {'locator': 'L2', 'text': 'Still broken.'}]
    choice = profile()
    approved = openai.estimate_call(choice, packet, [])
    finding = {field: 'Valid explanation' for field in discovery.FIELDS} | {
        'decision_locator': 'L2', 'category': 'completion_conflict',
        'evidence': [{'locator': 'L1', 'kind': 'supports'}, {'locator': 'L2', 'kind': 'contrary'}],
    }
    completed = {
        'id': 'resp_fixture', 'model': openai.MODEL, 'service_tier': 'default',
        'status': 'completed',
        'output': [{'type': 'reasoning'}, {'type': 'message', 'content': [{
            'type': 'output_text', 'text': json.dumps({'findings': [finding], 'abstention': ''}),
        }]}],
        'usage': {'input_tokens': 4_000, 'output_tokens': 8_000, 'output_tokens_details': {'reasoning_tokens': 7_900}},
    }
    if state == 'incomplete':
        completed.update(status='incomplete', output=[], incomplete_details={'reason': 'max_output_tokens'})
    elif state == 'malformed':
        completed.update(output=[])

    class Reply:
        status = 200

        def getheader(self, key):
            assert key == 'x-request-id'
            return 'req_fixture'

        def read(self, size):
            assert size == discovery.MAX_REPLY_BYTES + 1
            return json.dumps(completed).encode()

        def close(self):
            pass

    class Connection:
        def __init__(self, host, timeout):
            assert host == 'api.openai.com' and timeout > 0

        def request(self, method, path, *, body, headers):
            assert (method, path) == ('POST', '/v1/responses')
            assert headers['Authorization'] == 'Bearer fixture-key'
            value = json.loads(body)
            assert value['reasoning'] == {'effort': 'xhigh'}
            assert value['max_output_tokens'] == 12_000
            assert value['service_tier'] == 'default'
            assert value['store'] is False and value['background'] is False
            assert value['prompt_cache_options'] == {'mode': 'explicit', 'ttl': '30m'}
            assert 'tools' not in value and 'previous_response_id' not in value
            assert json.loads(value['input']) == {'events': packet, 'signals': []}
            format = value['text']['format']
            assert format['strict'] is True
            fields = format['schema']['properties']['findings']['items']['properties']
            assert fields['category']['type'] == 'string'
            assert fields['evidence']['items']['properties']['kind']['type'] == 'string'

        def getresponse(self):
            if state == 'timeout':
                raise TimeoutError('mock timeout')
            return Reply()

        def close(self):
            pass

    monkeypatch.setattr(openai, 'HTTPSConnection', Connection)
    result = openai.run(choice, packet, [], openai.RATES, approved['request_sha256'])
    assert result['status'] == expected_status
    assert result['cost_usd_micros'] == (None if state == 'timeout' else 88_000)
    assert 'fixture-key' not in json.dumps(result)
    if state == 'completed':
        assert result['served_model'] == openai.MODEL
        assert result['provider_request_id'] == 'req_fixture'
        assert result['usage']['reasoning_tokens'] == 7_900
        assert [ref['quote'] for ref in result['findings'][0]['evidence']] == ['Fixed.', 'Still broken.']
