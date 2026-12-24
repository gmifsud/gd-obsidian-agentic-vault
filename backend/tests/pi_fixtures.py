"""Synthetic Pi session JSONL builders. Contains no real conversation content."""

import json


def message(role, content, **fields):
    return {'type': 'message', 'timestamp': '2026-01-01T12:00:02.000Z', 'message': {'role': role, 'content': content, **fields}}


EXCHANGE = [
    {'type': 'session', 'version': 3, 'id': 'pi-session-1', 'cwd': 'D:/synthetic', 'timestamp': '2026-01-01T12:00:00.000Z'},
    {'type': 'model_change', 'provider': 'anthropic', 'modelId': 'synthetic-model', 'timestamp': '2026-01-01T12:00:01.000Z'},
    message('user', [{'type': 'text', 'text': 'Run the check'}]),
    message('assistant', [{'type': 'thinking', 'thinking': 'Plan the check'}, {'type': 'text', 'text': 'Running it'},
                          {'type': 'toolCall', 'id': 'call-1', 'name': 'bash', 'arguments': {'command': 'check'}}],
            provider='anthropic', model='synthetic-model',
            usage={'input': 100, 'output': 20, 'cacheRead': 300, 'cacheWrite': 5, 'cost': {'total': 0.0125}}),
    message('toolResult', [{'type': 'text', 'text': 'passed'}], toolCallId='call-1', toolName='bash', isError=False),
    message('assistant', [{'type': 'toolCall', 'id': 'call-2', 'name': 'edit', 'arguments': {'path': 'a.txt'}}],
            provider='openai', model='other-model', usage={'input': 10, 'output': 2, 'cost': {'total': 0.001}}),
    message('toolResult', [{'type': 'text', 'text': 'File not found'}], toolCallId='call-2', toolName='edit', isError=True),
    {'type': 'thinking_level_change', 'thinkingLevel': 'high', 'timestamp': '2026-01-01T12:00:09.000Z'},
]


def write(root, rows=EXCHANGE, name='2026-01-01T12-00-00-000Z_pi-session-1.jsonl', folder='--D--synthetic--'):
    path = root / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(row if isinstance(row, str) else json.dumps(row) for row in rows), encoding='utf-8')
    return path
