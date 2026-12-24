"""Synthetic Cursor ``state.vscdb`` builders. Contains no real conversation content."""

import base64
import hashlib
import json
import sqlite3


def varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def length_field(number: int, payload: bytes) -> bytes:
    return varint(number << 3 | 2) + varint(len(payload)) + payload


def int_field(number: int, value: int) -> bytes:
    return varint(number << 3) + varint(value)


def state(refs, extra: bytes = b'') -> str:
    """``~`` + base64 protobuf with repeated field 1 = message hashes, plus unrelated fields."""
    body = int_field(10, 1) + b''.join(length_field(1, bytes.fromhex(ref)) for ref in refs) + extra
    return '~' + base64.b64encode(body).decode()


def create(path, wal: bool = False):
    with sqlite3.connect(path) as db:
        if wal:
            db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE cursorDiskKV(key TEXT PRIMARY KEY, value BLOB)')
        db.execute('CREATE TABLE composerHeaders(composerId TEXT, value TEXT)')
    return path


def put(path, key, value):
    with sqlite3.connect(path) as db:
        db.execute('INSERT OR REPLACE INTO cursorDiskKV VALUES(?,?)', (key, value))


def blob(path, payload) -> str:
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    ref = hashlib.sha256(data).hexdigest()
    put(path, 'agentKv:blob:' + ref, data)
    return ref


def composer(path, composer_id, **fields):
    put(path, 'composerData:' + composer_id, json.dumps({'composerId': composer_id, **fields}))


def agent_conversation(path, composer_id, messages, **fields) -> list[str]:
    refs = [blob(path, message) for message in messages]
    composer(path, composer_id, conversationState=state(refs), fullConversationHeadersOnly=[], **fields)
    return refs


def bubble_conversation(path, composer_id, bubbles, **fields):
    headers = []
    for index, bubble in enumerate(bubbles):
        bubble_id = f'b{index}'
        headers.append({'bubbleId': bubble_id, 'type': bubble.get('type')})
        put(path, f'bubbleId:{composer_id}:{bubble_id}', json.dumps(bubble))
    composer(path, composer_id, fullConversationHeadersOnly=headers, **fields)


TOOL_EXCHANGE = [
    {'role': 'system', 'content': 'Synthetic system prompt'},
    {'role': 'user', 'content': [{'type': 'text', 'text': 'Run the check'}]},
    {'role': 'assistant', 'content': [
        {'type': 'reasoning', 'text': 'Plan the check'},
        {'type': 'text', 'text': 'Running it'},
        {'type': 'tool-call', 'toolCallId': 'call-1', 'toolName': 'run', 'args': {'cmd': 'check'}}]},
    {'role': 'tool', 'content': [
        {'type': 'tool-result', 'toolCallId': 'call-1', 'toolName': 'run', 'result': 'passed'}]},
    {'role': 'assistant', 'content': [
        {'type': 'redacted-reasoning', 'data': 'opaque'},
        {'type': 'image', 'image': 'AAAA', 'mimeType': 'image/png'},
        {'type': 'text', 'text': 'Done'}]},
]
