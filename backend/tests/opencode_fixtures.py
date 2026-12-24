"""Synthetic opencode ``opencode.db`` builders. Contains no real conversation content."""

import json
import sqlite3


MODEL = {'providerID': 'anthropic', 'id': 'synthetic-model', 'variant': 'high'}


def create(path, wal: bool = False):
    with sqlite3.connect(path) as db:
        if wal:
            db.execute('PRAGMA journal_mode=WAL')
        db.executescript('''
            CREATE TABLE session_v2(id TEXT PRIMARY KEY, slug TEXT, directory TEXT, title TEXT, model TEXT,
                                    time_created INTEGER, time_updated INTEGER, cost REAL, tokens_input INTEGER,
                                    tokens_output INTEGER, tokens_cache_read INTEGER, tokens_cache_write INTEGER);
            CREATE TABLE session_message(id TEXT PRIMARY KEY, session_id TEXT, type TEXT, seq INTEGER,
                                         time_created INTEGER, time_updated INTEGER, data TEXT);
            CREATE UNIQUE INDEX session_message_session_seq_idx ON session_message(session_id, seq);''')
    return path


def session(path, session_id, rows=(), model=MODEL, title='Synthetic session', usage=(None,) * 5, **fields):
    """Insert one session. ``rows`` are ``(type, data)`` pairs; ``usage`` is cost then four token counts."""
    with sqlite3.connect(path) as db:
        db.execute('INSERT INTO session_v2 VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (session_id, fields.get('slug', 'synthetic-slug'), fields.get('directory', 'D:/synthetic'), title,
                    json.dumps(model) if isinstance(model, dict) else model, 1000, 9000, *usage))
    append(path, session_id, rows)


def append(path, session_id, rows, reverse: bool = False):
    with sqlite3.connect(path) as db:
        start = db.execute('SELECT coalesce(max(seq), 0) FROM session_message WHERE session_id=?',
                           (session_id,)).fetchone()[0]
        numbered = list(enumerate(rows, start + 1))
        for seq, (kind, data) in reversed(numbered) if reverse else numbered:
            db.execute('INSERT INTO session_message VALUES(?,?,?,?,?,?,?)',
                       (f'{session_id}-{seq}', session_id, kind, seq, seq * 1000, seq * 1000,
                        data if isinstance(data, str) else json.dumps(data)))


def tool(call_id, name, tool_input, content=None, error=None):
    state = {'status': 'error', 'input': tool_input, 'error': error} if error is not None else {
        'status': 'completed', 'input': tool_input, 'content': [{'type': 'text', 'text': content}], 'metadata': {}}
    return {'type': 'tool', 'id': call_id, 'name': name, 'state': state, 'time': {'created': 1}}


# Seven stored rows, five record positions: the two switch markers are state, not transcript.
EXCHANGE = [
    ('model-switched', {'model': MODEL, 'time': {'created': 500}}),
    ('user', {'time': {'created': 1000}, 'text': 'Run the check'}),
    ('assistant', {'time': {'created': 2000}, 'model': MODEL, 'finish': 'tool-calls', 'content': [
        {'type': 'reasoning', 'text': 'Plan the check'},
        {'type': 'text', 'text': 'Running it'},
        tool('call-1', 'bash', {'command': 'check'}, content='passed')]}),
    ('idle', {'outcome': 'succeeded', 'time': {'created': 3000}}),
    ('agent-switched', {'agent': 'build', 'previous': 'plan', 'time': {'created': 3500}}),
    ('assistant', {'time': {'created': 4000}, 'model': MODEL, 'finish': 'error', 'content': [
        tool('call-2', 'edit', {'path': 'a.txt'}, error='File not found')]}),
    ('idle', {'outcome': 'failed', 'time': {'created': 5000},
              'error': {'type': 'provider', 'message': 'Provider overloaded'}}),
]
