"""Read-only native browsing. These adapters never grant lifecycle qualification."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import sqlite3


def configured(name, default):
    raw = os.environ.get(name, str(default))
    for key in ('USERPROFILE', 'APPDATA'):
        raw = raw.replace('%' + key + '%', os.environ.get(key, str(Path.home())))
    return Path(raw).expanduser().resolve()


def stores():
    home = Path.home()
    app = Path(os.environ.get('APPDATA', home / 'AppData/Roaming'))
    workspace = configured('CURSOR_SESSIONS_PATH', app / 'Cursor/User/workspaceStorage')
    return [
        ('cursor', 'Cursor global', 'cursor', configured('CURSOR_GLOBAL_DB', workspace.parent / 'globalStorage/state.vscdb')),
        ('cursor', 'Cursor workspace', 'workspace', workspace),
        ('kilocode', 'Kilo CLI', 'kilo', configured('KILO_CLI_DB', home / '.local/share/kilo/kilo.db')),
        ('kilocode', 'Kilo CLI RC', 'kilo', configured('KILO_RC_DB', home / '.local/share/kilo/kilo-rc.db')),
        ('claude', 'Claude Desktop', 'desktop', configured('CLAUDE_DESKTOP_SESSIONS_PATH', app / 'Claude/claude-code-sessions')),
        ('claude', 'Claude Cowork', 'cowork', configured('CLAUDE_COWORK_SESSIONS_PATH', app / 'Claude/local-agent-mode-sessions')),
    ]


def connect(path):
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    return db


def stamp(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat()
    return str(value or '')


def entry(provider, label, kind, store, native, title, project='', created='', updated='', count=0, size=0, **extra):
    key = hashlib.sha256(json.dumps([provider, os.path.normcase(str(store.resolve())), str(native)]).encode()).hexdigest()
    return dict(id='browse-' + key, sourceKey=key, provider=provider, sourceLabel=label,
                sourcePath=str(store), topic=str(title or native), project=str(project or 'Unknown workspace'),
                startedAt=stamp(created), lastModified=stamp(updated), messageCount=count, sizeBytes=size,
                parseStatus='unqualified', _kind=kind, _native=str(native)) | extra


def cursor_records(path, label):
    with closing(connect(path)) as db:
        headers = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='composerHeaders'").fetchone():
            for row in db.execute('SELECT composerId,value FROM composerHeaders'):
                headers[row['composerId']] = json.loads(row['value'] or '{}')
        found = set()
        for row in db.execute("SELECT key,value FROM cursorDiskKV WHERE key LIKE 'composerData:%' ORDER BY key"):
            data = json.loads(row['value']); native = row['key'].split(':', 1)[1]
            found.add(native)
            meta = {**headers.get(native, {}), **data}
            yield entry('cursor', label, 'cursor', path, native, meta.get('name') or meta.get('title'),
                        created=meta.get('createdAt'), updated=meta.get('lastUpdatedAt') or meta.get('createdAt'),
                        count=len(meta.get('fullConversationHeadersOnly') or meta.get('conversation') or []), size=len(row['value']))
        for native, meta in headers.items():
            if native not in found:
                yield entry('cursor', label, 'cursor', path, native, meta.get('name'),
                            created=meta.get('createdAt'), updated=meta.get('lastUpdatedAt'), parseStatus='metadata-only')


def kilo_records(path, label):
    with closing(connect(path)) as db:
        for row in db.execute('SELECT s.*, (SELECT count(*) FROM message m WHERE m.session_id=s.id) AS messages FROM session s ORDER BY s.id'):
            yield entry('kilocode', label, 'kilo', path, row['id'], row['title'], row['directory'],
                        row['time_created'], row['time_updated'], row['messages'])


def claude_records(root, label, kind):
    for path in sorted(root.rglob('*.json')):
        if not path.name.startswith(('local_', 'sess_')):
            continue
        data = json.loads(path.read_text(encoding='utf-8'))
        if not data.get('sessionId'):
            continue
        audit = path.with_suffix('') / 'audit.jsonl' if kind == 'cowork' else None
        yield entry('claude', label, kind, path, data['sessionId'], data.get('title'), data.get('cwd'),
                    data.get('createdAt'), data.get('lastActivityAt'), size=path.stat().st_size,
                    cliSessionId=data.get('cliSessionId'), parseStatus='unqualified' if audit and audit.is_file() else 'metadata-only')


def discover(providers, source_stores=None):
    records, outcomes = [], []
    for provider, label, kind, path in source_stores if source_stores is not None else stores():
        if provider not in providers:
            continue
        outcome = dict(provider=provider, source=label, path=str(path), status='complete', count=0)
        try:
            if not path.exists():
                outcome.update(status='unavailable', error='Source does not exist')
            elif kind == 'workspace':
                errors = []
                for database in sorted(path.glob('*/state.vscdb')):
                    try:
                        with closing(connect(database)) as db:
                            count = db.execute("SELECT count(*) FROM ItemTable WHERE key LIKE '%aiChat%' OR key LIKE '%composer%' OR key LIKE '%cursor%chat%'").fetchone()[0]
                        if count:
                            records.append(entry(provider, label + ' (legacy aggregate)', kind, database, database.parent.name,
                                                 'Legacy workspace history', count=count))
                            outcome['count'] += 1
                    except (OSError, ValueError, sqlite3.Error) as exc:
                        errors.append(f'{database.parent.name}: {exc}')
                if errors:
                    outcome.update(status='partial', error='; '.join(errors))
            else:
                reader = cursor_records(path, label) if kind == 'cursor' else kilo_records(path, label) if kind == 'kilo' else claude_records(path, label, kind)
                for rec in reader:
                    records.append(rec); outcome['count'] += 1
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
            outcome.update(status='partial' if outcome['count'] else 'error', error=str(exc))
        outcomes.append(outcome)
    return records, outcomes


def message(role, content, time='', kind='message'):
    return dict(role=role, content=content if isinstance(content, str) else json.dumps(content, ensure_ascii=False), timestamp=stamp(time), kind=kind)


def read_record(rec):
    path, native, kind = Path(rec['sourcePath']), rec['_native'], rec['_kind']
    messages, diagnostics = [], []
    if kind == 'cursor':
        missing = 0
        with closing(connect(path)) as db:
            row = db.execute('SELECT value FROM cursorDiskKV WHERE key=?', ('composerData:' + native,)).fetchone()
            if not row:
                return [], ['Conversation body unavailable; metadata only.']
            data = json.loads(row[0])
            items = data.get('fullConversationHeadersOnly') or data.get('conversation') or []
            for item in items:
                bubble = item
                if not item.get('text'):
                    row = db.execute('SELECT value FROM cursorDiskKV WHERE key=?', ('bubbleId:' + native + ':' + str(item.get('bubbleId')),)).fetchone()
                    bubble = json.loads(row[0]) if row else data.get('conversationMap', {}).get(item.get('bubbleId'))
                if not bubble:
                    missing += 1
                    continue
                role = {1: 'user', 2: 'assistant'}.get(bubble.get('type'), 'unknown')
                if bubble.get('text'):
                    messages.append(message(role, bubble['text'], bubble.get('createdAt')))
                for field in ('toolFormerData', 'toolResults'):
                    if bubble.get(field):
                        messages.append(message('tool', bubble[field], bubble.get('createdAt'), field))
            if not items:
                diagnostics.append('No stored conversation bubbles; draft or unsupported body.')
            if missing:
                diagnostics.append(f'{missing} referenced bubbles are absent from the local database; showing available history only.')
    elif kind == 'kilo':
        with closing(connect(path)) as db:
            for row in db.execute('SELECT * FROM message WHERE session_id=? ORDER BY time_created,id', (native,)):
                data = json.loads(row['data']); parts = db.execute('SELECT data FROM part WHERE session_id=? AND message_id=? ORDER BY time_created,id', (native, row['id'])).fetchall()
                for part in parts:
                    value = json.loads(part[0]); typ = value.get('type', 'unknown')
                    messages.append(message('tool' if typ == 'tool' else data.get('role', 'unknown'), value.get('text') if typ in ('text', 'reasoning') else value, row['time_created'], typ))
                if not parts:
                    diagnostics.append('Message has no stored parts: ' + row['id'])
    elif kind == 'cowork':
        audit = path.with_suffix('') / 'audit.jsonl'
        if not audit.is_file():
            return [], ['Cowork audit transcript unavailable; metadata only.']
        for number, line in enumerate(audit.read_text(encoding='utf-8').splitlines(), 1):
            try:
                data = json.loads(line); payload = data.get('message')
                if not isinstance(payload, dict):
                    continue
                role = payload.get('role') or data.get('type', 'unknown')
                content = payload.get('content', '')
                if isinstance(content, list):
                    for block in content:
                        messages.append(message('tool' if block.get('type') in ('tool_use', 'tool_result') else role,
                                                block.get('text', block), data.get('timestamp'), block.get('type', 'message')))
                elif content:
                    messages.append(message(role, content, data.get('timestamp')))
            except (ValueError, TypeError, AttributeError):
                diagnostics.append(f'Unreadable audit record L{number}')
    elif kind == 'desktop':
        diagnostics.append('Desktop metadata only; no matching CLI transcript discovered. Remote-only bodies are unavailable locally.')
    elif kind == 'workspace':
        from session_providers import _read_cursor_messages
        messages = [dict(role=m.role, content=m.content, timestamp=m.timestamp) for m in _read_cursor_messages(path)]
        diagnostics.append('Legacy workspace aggregate; not qualified as a complete independent conversation.')
    return messages, diagnostics


def execute(operation, args):
    records, outcomes = discover(args.get('providers') or [args.get('provider')])
    if operation == 'browse_sessions':
        return dict(sessions=[{k: v for k, v in rec.items() if not k.startswith('_')} for rec in records], outcomes=outcomes)
    selected = [r for r in records if r['id'] == args.get('id') and r['provider'] == args.get('provider')]
    if len(selected) != 1:
        raise ValueError('Browsing session missing or ambiguous; refresh the source list')
    rec = selected[0]; messages, diagnostics = read_record(rec)
    revision = hashlib.sha256(json.dumps([messages, diagnostics], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    offset = args.get('offset', 0)
    if not isinstance(offset, int) or offset < 0:
        raise ValueError('offset must be a non-negative integer')
    end = min(offset + 30, len(messages))
    return dict(messages=messages[offset:end], sourcePath=rec['sourcePath'], sourceLabel=rec['sourceLabel'],
                record=dict(source_key=rec['sourceKey'], source_revision=revision, topic=rec['topic']),
                qualified=False, total=len(messages), nextOffset=end if end < len(messages) else None,
                parseStatus='partial' if diagnostics else 'unqualified', diagnostics=diagnostics)
