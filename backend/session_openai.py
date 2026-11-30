"""Bounded OpenAI Responses adapter and local cost forecast for session analysis."""

from contextlib import closing
from copy import deepcopy
from http.client import HTTPSConnection, HTTPException
import json
import os
import re

from session_discovery import MAX_REPLY_BYTES, OUTPUT_SCHEMA, PROMPT, validate_response
from session_replay import json_text
from vault_io import digest


PROVIDER = 'openai'
MODEL = 'gpt-6.2-sol'
HOST = 'api.openai.com'
PATH = '/v1/responses'
URL = f'https://{HOST}{PATH}'
MIN_OUTPUT_TOKENS = 1_000
DEFAULT_OUTPUT_TOKENS = 12_000
MAX_OUTPUT_TOKENS = 25_000
DEFAULT_BUDGET_CENTS = 20
MAX_BUDGET_CENTS = 100_000
WARNING_USD_MICROS = 100_000
USD_MICROS_PER_CENT = 10_000
RATES = dict(version='sol-standard-global-2026-11-24', input_usd_micros=2, output_usd_micros=10,
             cached_input_usd_micros_per_million=100_000, cache_write_usd_micros_per_million=2_500_000)
# Illustrative output scenarios until we collect approved Sol usage. Reasoning is included.
OUTPUT_SCENARIOS = {'high': (2_000, 5_000), 'xhigh': (3_000, 8_000)}
INPUT_FRAMING_ALLOWANCE = 512
REJECTED_STATUS_CODES = frozenset({400, 401, 403, 404, 413, 415, 422, 429})
RESPONSE_SCHEMA = deepcopy(OUTPUT_SCHEMA)
_finding_fields = RESPONSE_SCHEMA['properties']['findings']['items']['properties']
_finding_fields['category']['type'] = 'string'
_finding_fields['evidence']['items']['properties']['kind']['type'] = 'string'


def api_key():
    if os.environ.get('VAUM_OPENAI_ENABLED') != '1':
        return ''
    return os.environ.get('OPENAI_API_KEY', '').strip()


def capabilities():
    return {
        'dispatch_ready': bool(api_key()),
        'profiles': [{'provider': PROVIDER, 'name': MODEL, 'effort': effort} for effort in OUTPUT_SCENARIOS],
        'limits': dict(min_output_tokens=MIN_OUTPUT_TOKENS, default_output_tokens=DEFAULT_OUTPUT_TOKENS,
                       max_output_tokens=MAX_OUTPUT_TOKENS, default_budget_cents=DEFAULT_BUDGET_CENTS,
                       max_budget_cents=MAX_BUDGET_CENTS),
    }


def valid_profile(profile):
    return (set(profile) == {'provider', 'name', 'effort', 'max_output_tokens'}
            and profile['provider'] == PROVIDER and profile['name'] == MODEL
            and profile['effort'] in tuple(OUTPUT_SCENARIOS)
            and type(profile['max_output_tokens']) is int
            and MIN_OUTPUT_TOKENS <= profile['max_output_tokens'] <= MAX_OUTPUT_TOKENS)


def request_body(profile, packet, signals):
    return {
        'model': profile['name'], 'reasoning': {'effort': profile['effort']},
        'max_output_tokens': profile['max_output_tokens'],
        'service_tier': 'default', 'store': False, 'background': False, 'stream': False,
        'prompt_cache_options': {'mode': 'explicit', 'ttl': '30m'},
        'instructions': PROMPT, 'input': json_text({'events': packet, 'signals': signals}),
        'text': {'format': {'type': 'json_schema', 'name': 'session_findings', 'strict': True, 'schema': RESPONSE_SCHEMA}},
    }


def estimate_call(profile, packet, signals):
    body = request_body(profile, packet, signals)
    input_bytes = sum(len(part.encode('utf-8')) for part in
                      (body['instructions'], body['input'], json_text(body['text'])))
    input_high = input_bytes + INPUT_FRAMING_ALLOWANCE
    # No model-compatible tokenizer is bundled. Use a rough scenario and a separate padded estimate.
    input_likely = (input_bytes + 2) // 3 + INPUT_FRAMING_ALLOWANCE
    output_limit = profile['max_output_tokens']
    output_low, output_high = (min(tokens, output_limit) for tokens in OUTPUT_SCENARIOS[profile['effort']])
    return {
        'profile': profile, 'request_sha256': digest(json_text(body)), 'input_assumed': input_likely,
        'input_high': input_high, 'assumed_output': [output_low, output_high],
        'expected_usd_micros': [
            input_likely * RATES['input_usd_micros'] + tokens * RATES['output_usd_micros']
            for tokens in (output_low, output_high)
        ],
        'at_limit_usd_micros': input_high * RATES['input_usd_micros'] + output_limit * RATES['output_usd_micros'],
    }


def forecast(profiles, packet, signals, budget_cents):
    calls = [estimate_call(profile, packet, signals) for profile in profiles if profile['provider'] == PROVIDER]
    total = sum(call['at_limit_usd_micros'] for call in calls)
    return {
        'destination': URL, 'currency': 'USD', 'rates': RATES.copy(), 'calls': calls,
        'budget_cents': budget_cents,
        'expected_usd_micros': [sum(call['expected_usd_micros'][index] for call in calls) for index in (0, 1)],
        'at_limit_usd_micros': total, 'warning_usd_micros': WARNING_USD_MICROS,
        'warning': total >= WARNING_USD_MICROS,
        'within_budget': total <= budget_cents * USD_MICROS_PER_CENT,
    }


def usage_details(reply):
    usage = reply.get('usage')
    if not isinstance(usage, dict):
        return None
    prompt, output = usage.get('input_tokens'), usage.get('output_tokens')
    if not all(type(tokens) is int and tokens >= 0 for tokens in (prompt, output)):
        return None
    input_details = usage.get('input_tokens_details') or {}
    output_details = usage.get('output_tokens_details') or {}
    if not isinstance(input_details, dict) or not isinstance(output_details, dict):
        return None
    cached = input_details.get('cached_tokens', 0)
    written = input_details.get('cache_write_tokens', 0)
    reasoning = output_details.get('reasoning_tokens')
    if (not all(type(tokens) is int and tokens >= 0 for tokens in (cached, written))
            or cached + written > prompt or (reasoning is not None and
                                             (type(reasoning) is not int or not 0 <= reasoning <= output))):
        return None
    return dict(input_tokens=prompt, output_tokens=output, reasoning_tokens=reasoning,
                cached_tokens=cached, cache_write_tokens=written)


def measured_cost(usage, service_tier, rates):
    if usage is None or service_tier != 'default':
        return None
    cached, written = usage['cached_tokens'], usage['cache_write_tokens']
    uncached = usage['input_tokens'] - cached - written
    cache_cost = (cached * rates['cached_input_usd_micros_per_million']
                  + written * rates['cache_write_usd_micros_per_million'] + 999_999) // 1_000_000
    return uncached * rates['input_usd_micros'] + usage['output_tokens'] * rates['output_usd_micros'] + cache_cost


def provider_id(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,160}', value) else None


def parse_reply(reply, packet, approved):
    if not isinstance(reply, dict):
        raise ValueError('Expected an OpenAI response object.')
    usage = usage_details(reply)
    result = {
        'status': 'error', 'usage': usage, 'response_id': provider_id(reply.get('id')),
        'served_model': provider_id(reply.get('model')),
        'cost_usd_micros': measured_cost(usage, reply.get('service_tier'), approved),
    }
    state = reply.get('status')
    if state == 'incomplete':
        details = reply.get('incomplete_details')
        at_limit = isinstance(details, dict) and details.get('reason') == 'max_output_tokens'
        return {**result, 'status': 'incomplete', 'reason': (
            'OpenAI reached the output token limit.' if at_limit else 'OpenAI returned an incomplete response.')}
    if state != 'completed':
        return {**result, 'reason': 'OpenAI did not complete the response.'}
    try:
        content = [block for item in reply['output'] if item.get('type') == 'message' for block in item['content']]
        if any(block.get('type') == 'refusal' for block in content):
            return {**result, 'status': 'refused', 'reason': 'OpenAI declined this analysis request.'}
        text = ''.join(block['text'] for block in content if block.get('type') == 'output_text')
        findings, abstention = validate_response(json.loads(text), packet)
        return {**result, 'status': 'complete', 'findings': findings, 'abstention': abstention}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {**result, 'reason': 'OpenAI returned an invalid findings response.'}


def run(profile, packet, signals, rates, request_sha256):
    secret = api_key()
    if not secret:
        return dict(status='unavailable', reason='Hosted analysis is disabled or has no server credential.', cost_usd_micros=0)
    body = json_text(request_body(profile, packet, signals))
    if digest(body) != request_sha256:
        return dict(status='blocked', reason='The OpenAI request changed after approval.', cost_usd_micros=0)
    request_id = None
    try:
        with closing(HTTPSConnection(HOST, timeout=180)) as connection:
            connection.request('POST', PATH, body=body.encode('utf-8'), headers={
                'Authorization': 'Bearer ' + secret, 'Content-Type': 'application/json',
            })
            with closing(connection.getresponse()) as reply:
                request_id = provider_id(reply.getheader('x-request-id'))
                if reply.status != 200:
                    return dict(status='error', reason=f'OpenAI returned HTTP {reply.status}.',
                                provider_request_id=request_id,
                                cost_usd_micros=0 if reply.status in REJECTED_STATUS_CODES else None)
                raw = reply.read(MAX_REPLY_BYTES + 1)
        if len(raw) > MAX_REPLY_BYTES:
            raise ValueError('OpenAI response exceeded its byte limit.')
        result = parse_reply(json.loads(raw), packet, rates)
        return {**result, 'provider_request_id': request_id, 'request_sha256': request_sha256}
    except (OSError, HTTPException, ValueError):
        # The server might have accepted the request. Keep provider data and credentials out of errors.
        return dict(status='uncertain', reason='OpenAI usage could not be confirmed. The call may have been charged.',
                    provider_request_id=request_id, cost_usd_micros=None)
