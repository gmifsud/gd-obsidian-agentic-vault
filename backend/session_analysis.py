"""Build app evidence from configured session identities and run analysis jobs."""

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic, time
from uuid import uuid4

import session_openai as openai
from session_discovery import _extract, _model_config, installed_local_models, protocol_digest, signals_for
from session_providers import default_provider_paths, find_codex_replay_source
from session_replay import CLAUDE_CODE, Event, _parse, _windows, build_packet, json_text, read_source, MAX_SOURCE_BYTES
from vault_io import CACHE_ROOT, WriteConflict, cache_directory, digest, vault_lock


OPERATIONS = frozenset({'models', 'preview', 'quote', 'start', 'history', 'status', 'review', 'delete', 'work'})
ACTIVE = ('queued', 'running')
REVIEW_STATES = frozenset({'supported', 'partial', 'misleading', 'duplicate'})
MODEL_PROVIDER = 'ollama'
DEFAULT_RANGE = 30
MAX_PENDING = 8
QUOTE_TTL_SECONDS = 15 * 60
PREVIEW_FIELDS = ('source_revision', 'packet_sha256', 'protocol_sha256', 'window')
# Only this evidence record is sent, without the source identity, paths, or diagnostic metadata.
OUTGOING_EVENT_FIELDS = ('locator', 'role', 'kind', 'text', 'truncated')
ID = re.compile(r'[0-9a-f]{32}')
HASH = re.compile(r'[0-9a-f]{64}')


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def identity(args):
    provider, native_id, source_key = (args.get(field) for field in ('provider', 'session_id', 'source_key'))
    if (provider not in ('claude', 'codex') or not isinstance(native_id, str) or not 1 <= len(native_id) <= 200
            or not isinstance(source_key, str) or not HASH.fullmatch(source_key)):
        raise ValueError('Choose a Claude Code or Codex session with a recognised source identity.')
    return provider, native_id, source_key


def claude_evidence(layout, native_id, source_key):
    configured = default_provider_paths(layout.root)['claude']
    if not os.environ.get('CLAUDE_SESSIONS_PATH') and os.environ.get('CLAUDE_CONFIG_DIR'):
        configured = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects'
    root = configured.resolve()
    matches = []
    for file in configured.rglob('*.jsonl'):
        if file.stem != native_id:
            continue
        path_for_key = os.path.abspath(file)
        if os.name == 'nt':
            path_for_key = path_for_key.lower()
        if digest(json_text(['claude', path_for_key, native_id])) == source_key:
            resolved = file.resolve(strict=True)
            if resolved.is_relative_to(root) and resolved.is_file():
                matches.append(resolved)
    if len(matches) != 1:
        raise ValueError('Claude Code source is missing or ambiguous. Refresh the session list.')
    raw = read_source(matches[0])
    events, diagnostics, records = _parse(raw, CLAUDE_CODE)
    return digest(raw), events, diagnostics, records


def codex_evidence(layout, native_id, source_key):
    root = default_provider_paths(layout.root)['codex']
    transcript = find_codex_replay_source(root, native_id, source_key, MAX_SOURCE_BYTES)
    return codex_transcript_evidence(transcript, native_id)


def codex_transcript_evidence(transcript, native_id):
    record = transcript.record
    if (not record.source_revision or record.size_bytes > MAX_SOURCE_BYTES
            or 'Source changed during read' in record.diagnostics):
        raise ValueError('Codex source is unavailable, too large, or changing. Select a stable session.')
    if record.session_id != native_id:
        raise ValueError('Codex source does not match the configured session identity.')
    events = []
    calls = {}
    for message in transcript.messages:
        if message.role not in ('user', 'assistant', 'tool'):
            continue
        position = int(message.evidence_id[1:])
        kind = 'tool_use' if message.kind == 'tool_call' else message.kind
        event = Event(position, message.evidence_id, message.role, kind, message.content, message.timestamp,
                      call_id=message.call_id or None)
        events.append(event)
        if event.call_id:
            calls.setdefault(event.call_id, []).append(event)
    events = [replace(event, related_locators=tuple(
        related.locator for related in calls.get(event.call_id, ())
        if related.kind != event.kind
    )) for event in events]
    return record.source_revision, events, record.diagnostics, events[-1].position if events else 0


def preview(layout, args):
    provider, native_id, source_key = identity(args)
    read = claude_evidence if provider == 'claude' else codex_evidence
    revision, events, diagnostics, records = read(layout, native_id, source_key)
    if not events:
        raise ValueError('This session has no replayable evidence.')
    window = args.get('window')
    if window is None:
        end = events[-1].position
        window = [max(1, end - DEFAULT_RANGE + 1), end]
    start, end = _windows({'windows': [window]})[0]
    if end > records:
        raise ValueError('The range extends beyond the last available source record.')
    selected = [event for event in events if start <= event.position <= end]
    packet, omitted = build_packet(selected)
    if not packet:
        raise ValueError('The selected range contains no replayable evidence.')
    return dict(source_revision=revision, source_key=source_key, window=[start, end], record_count=records,
                total_events=len(events), selected_events=len(selected), diagnostics=list(diagnostics[:20]),
                diagnostic_count=len(diagnostics), packet=packet, omitted_locators=omitted,
                packet_sha256=digest(json_text(packet)), protocol_sha256=protocol_digest())


def models():
    hosted = openai.capabilities()
    try:
        catalogue = [{'provider': MODEL_PROVIDER, **model} for model in installed_local_models()]
        return {'models': sorted(catalogue, key=lambda model: model['name']), 'hosted': hosted}
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return {'models': [], 'hosted': hosted,
                'error': 'Local Ollama is unavailable. Start Ollama and refresh the model list.'}


def connect(layout):
    directory = cache_directory(layout)
    filename = directory / 'session-analysis.sqlite'
    if (directory.resolve() != directory or CACHE_ROOT.resolve() != CACHE_ROOT or filename.is_symlink()
            or filename.resolve() != filename):
        raise PermissionError('Discovery storage must stay in the private Engine cache.')
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(filename, timeout=5)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS analysis_run (
            id TEXT PRIMARY KEY, source_key TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL,
            selection TEXT NOT NULL, evidence TEXT NOT NULL, models TEXT NOT NULL,
            results TEXT NOT NULL DEFAULT '[]', reviews TEXT NOT NULL DEFAULT '{}'
        )""")
        db.execute('CREATE INDEX IF NOT EXISTS analysis_source ON analysis_run (source_key, created)')
        db.execute("""CREATE TABLE IF NOT EXISTS analysis_quote (
            id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, expires REAL NOT NULL, run_id TEXT
        )""")
    db.row_factory = sqlite3.Row
    return db


def receipt(row, *, detail=False):
    summary = {key: row[key] for key in ('id', 'state', 'created')}
    summary['models'] = json.loads(row['models'])
    if detail:
        summary.update(evidence=json.loads(row['evidence']), results=json.loads(row['results']),
                       reviews=json.loads(row['reviews']))
        quote = summary['evidence'].get('hosted_quote')
        if quote:
            summary['forecast'] = quote['forecast']
    return summary


def get_run(db, args):
    _, _, source_key = identity(args)
    run_id = args.get('run_id')
    if not isinstance(run_id, str) or not ID.fullmatch(run_id):
        raise ValueError('Choose an analysis run.')
    row = db.execute('SELECT * FROM analysis_run WHERE id = ? AND source_key = ?', (run_id, source_key)).fetchone()
    if row is None:
        raise ValueError('This analysis run is unavailable for the selected session.')
    return row


def selected_profiles(args):
    requested = args.get('models')
    if not isinstance(requested, list) or not 1 <= len(requested) <= 2:
        raise ValueError('Choose one or two model profiles.')
    identities = set()
    for model in requested:
        if not isinstance(model, dict):
            raise ValueError('Choose a valid model profile.')
        if model.get('provider') == MODEL_PROVIDER:
            if (set(model) != {'provider', 'name', 'digest'}
                    or not all(isinstance(model[key], str) and 1 <= len(model[key]) <= 200 for key in ('name', 'digest'))):
                raise ValueError('Choose an installed Ollama model.')
        elif not openai.valid_profile(model):
            raise ValueError('Choose an allowed OpenAI model, reasoning effort and output limit.')
        identities.add((model['provider'], model['name'], model.get('effort')))
    if len(identities) != len(requested):
        raise ValueError('Choose two distinct model profiles to compare.')
    return requested


def pinned_preview(layout, args):
    evidence = preview(layout, args)
    if any(args.get(key) != evidence[key] for key in PREVIEW_FIELDS):
        raise WriteConflict('The source or preview changed. Review the current evidence before running.')
    return evidence


def build_quote(evidence, requested, args):
    budget = args.get('budget_cents')
    excluded = args.get('excluded_locators', [])
    if type(budget) is not int or not 1 <= budget <= openai.MAX_BUDGET_CENTS:
        raise ValueError('Choose a run budget within the hosted limits.')
    known = {event['locator'] for event in evidence['packet']}
    if (not isinstance(excluded, list) or any(not isinstance(locator, str) for locator in excluded)
            or not set(excluded) <= known or len(set(excluded)) != len(excluded)):
        raise ValueError('Choose actual evidence excerpts to exclude.')
    retained = known - set(excluded)
    if not retained:
        raise ValueError('Keep at least one evidence excerpt.')
    packet = []
    for event in evidence['packet']:
        if event['locator'] not in retained:
            continue
        item = {key: event[key] for key in OUTGOING_EVENT_FIELDS}
        related = [locator for locator in event.get('related_locators', []) if locator in retained]
        if related:
            item['related_locators'] = related
        packet.append(item)
    forecast = openai.forecast(requested, packet, signals_for(packet), budget)
    fingerprint = digest(json_text({
        'source_key': evidence['source_key'], 'source_revision': evidence['source_revision'],
        'protocol_sha256': evidence['protocol_sha256'], 'window': evidence['window'],
        'original_packet_sha256': evidence['packet_sha256'], 'outgoing_packet': packet,
        'profiles': requested, 'forecast': forecast,
    }))
    return packet, forecast, fingerprint


def quote(db, layout, args):
    requested = selected_profiles(args)
    if not any(profile['provider'] == openai.PROVIDER for profile in requested):
        raise ValueError('Choose at least one hosted profile to forecast.')
    packet, forecast, fingerprint = build_quote(pinned_preview(layout, args), requested, args)
    quote_id = uuid4().hex
    now = time()
    with db:
        db.execute('DELETE FROM analysis_quote WHERE run_id IS NULL AND expires <= ?', (now,))
        db.execute('INSERT INTO analysis_quote (id, fingerprint, expires) VALUES (?, ?, ?)',
                   (quote_id, fingerprint, now + QUOTE_TTL_SECONDS))
    return dict(id=quote_id, packet=packet, forecast=forecast, dispatch_ready=bool(openai.api_key()))


def check_local_models(requested):
    local = [model for model in requested if model['provider'] == MODEL_PROVIDER]
    if not local:
        return
    try:
        available = {model['name']: model for model in installed_local_models()}
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        raise ValueError('Local Ollama is unavailable. Refresh the model list.') from None
    if any(available.get(model['name'], {}).get('digest') != model['digest'] for model in local):
        raise WriteConflict('An installed model changed or disappeared. Refresh the model list.')


def existing_receipt(db, run_id, selection):
    existing = db.execute('SELECT * FROM analysis_run WHERE id = ?', (run_id,)).fetchone()
    if existing is not None:
        if existing['selection'] != selection:
            raise WriteConflict('This run ID was used for a different selection.')
        return receipt(existing)
    return None


def start(db, layout, args):
    provider, native_id, source_key = identity(args)
    run_id = args.get('run_id')
    if not isinstance(run_id, str) or not ID.fullmatch(run_id):
        raise ValueError('Choose an analysis run.')
    requested = selected_profiles(args)
    hosted = any(model['provider'] == openai.PROVIDER for model in requested)
    quote_id = args.get('quote_id')
    if hosted and (args.get('approved') is not True or not isinstance(quote_id, str) or not ID.fullmatch(quote_id)):
        raise WriteConflict('Review and approve the hosted quote before starting this run.')
    selection = dict(provider=provider, native_id=native_id, source_key=source_key, models=requested,
                     **{key: args.get(key) for key in PREVIEW_FIELDS})
    if hosted:
        selection.update(quote_id=quote_id, budget_cents=args.get('budget_cents'),
                         excluded_locators=args.get('excluded_locators', []), approved=True)
    selection = json_text(selection)
    existing = existing_receipt(db, run_id, selection)
    if existing is not None:
        return existing
    evidence = pinned_preview(layout, args)
    if hosted:
        packet, forecast, fingerprint = build_quote(evidence, requested, args)
        if not forecast['within_budget']:
            raise WriteConflict('This run exceeds the approved budget at the selected output limits.')
        if not openai.api_key():
            raise PermissionError('Hosted dispatch is disabled or has no server credential.')
        evidence.update(packet=packet, packet_sha256=digest(json_text(packet)),
                        excluded_locators=sorted(args.get('excluded_locators', [])),
                        hosted_quote={'id': quote_id, 'fingerprint': fingerprint, 'forecast': forecast})
    check_local_models(requested)
    with db:
        db.execute('BEGIN IMMEDIATE')
        existing = existing_receipt(db, run_id, selection)
        if existing is not None:
            return existing
        count = db.execute('SELECT count(*) FROM analysis_run WHERE state IN (?, ?)', ACTIVE).fetchone()[0]
        if count >= MAX_PENDING:
            raise WriteConflict('The analysis queue is full. Wait for a run to finish.')
        if hosted:
            claimed = db.execute('UPDATE analysis_quote SET run_id = ? WHERE id = ? AND fingerprint = ? '
                                 'AND run_id IS NULL AND expires > ?', (run_id, quote_id, fingerprint, time()))
            if not claimed.rowcount:
                raise WriteConflict('The hosted quote changed, expired or was already used. Preview it again.')
        db.execute('INSERT INTO analysis_run (id, source_key, state, created, selection, evidence, models) '
                   'VALUES (?, ?, ?, ?, ?, ?, ?)',
                   (run_id, source_key, 'queued', timestamp(), selection, json_text(evidence), json_text(requested)))
    return receipt(get_run(db, args))


def run_next(db, layout):
    # A separate OS lock lets vault reads and edits continue while inference is running.
    with vault_lock(layout, lock_name='session-analysis'):
        with db:
            db.execute("UPDATE analysis_run SET state = 'interrupted' WHERE state = 'running'")
            row = db.execute("SELECT * FROM analysis_run WHERE state = 'queued' ORDER BY created, id LIMIT 1").fetchone()
            if row is None:
                return {'processed': False}
            db.execute("UPDATE analysis_run SET state = 'running' WHERE id = ?", (row['id'],))
        evidence, requested = json.loads(row['evidence']), json.loads(row['models'])
        results = []
        signals = signals_for(evidence['packet'])
        for profile in requested:
            began = monotonic()
            if profile['provider'] == openai.PROVIDER:
                result = run_hosted_model(db, row, profile, requested, evidence, signals, results)
            else:
                result = run_local_model(profile, evidence, signals)
            if result['status'] == 'complete' and not result['findings']:
                result['status'] = 'abstained'
            results.append({**result, 'profile': profile, 'elapsed_ms': round((monotonic() - began) * 1000)})
            with db:
                db.execute('UPDATE analysis_run SET results = ? WHERE id = ?', (json_text(results), row['id']))
        with db:
            db.execute("UPDATE analysis_run SET state = 'finished' WHERE id = ?", (row['id'],))
        return {'processed': True}


def run_hosted_model(db, row, profile, requested, evidence, signals, results):
    quote = evidence.get('hosted_quote', {})
    forecast = quote.get('forecast')
    approved = db.execute('SELECT fingerprint FROM analysis_quote WHERE id = ? AND run_id = ?',
                          (quote.get('id'), row['id'])).fetchone()
    blocked = dict(status='blocked', cost_usd_micros=0)
    if (not approved or approved['fingerprint'] != quote.get('fingerprint') or not forecast
            or evidence['protocol_sha256'] != protocol_digest()
            or evidence['packet_sha256'] != digest(json_text(evidence['packet']))
            or forecast != openai.forecast(requested, evidence['packet'], signals, forecast['budget_cents'])
            or not forecast['within_budget']):
        return {**blocked, 'reason': 'The hosted evidence, protocol or pricing changed. Review a fresh quote.'}
    spent = [result.get('cost_usd_micros') for result in results if result['profile']['provider'] == openai.PROVIDER]
    if any(cost is None for cost in spent):
        return {**blocked, 'reason': 'A previous hosted call may have been charged. Remaining budget is unknown.'}
    remaining = forecast['calls'][len(spent):]
    budget = forecast['budget_cents'] * openai.USD_MICROS_PER_CENT
    if sum(spent) + sum(call['at_limit_usd_micros'] for call in remaining) > budget:
        return {**blocked, 'reason': 'Reported usage left insufficient budget for the remaining hosted calls.'}
    call = remaining[0]
    # Persist the attempt before network I/O so process loss never makes it appear unstarted.
    dispatching = {'profile': profile, 'status': 'dispatching', 'cost_usd_micros': None}
    with db:
        db.execute('UPDATE analysis_run SET results = ? WHERE id = ?', (json_text([*results, dispatching]), row['id']))
    return openai.run(profile, evidence['packet'], signals, forecast['rates'], call['request_sha256'])


def run_local_model(profile, evidence, signals):
    if evidence['protocol_sha256'] != protocol_digest():
        return {'status': 'unavailable', 'reason': 'The analysis protocol changed. Preview and start a new run.'}
    model = _model_config(profile['name'])
    if model.get('digest') != profile['digest']:
        return {'status': 'unavailable', 'reason': model.get('reason', 'The selected model was replaced.')}
    return _extract(model, evidence['packet'], signals, None)


def review(db, args):
    state, note, model_index, finding_index = (args.get(key) for key in ('verdict', 'note', 'model_index', 'finding_index'))
    if (not isinstance(state, str) or state not in REVIEW_STATES or not isinstance(note, str)
            or not 1 <= len(note.strip()) <= 1000 or type(model_index) is not int or type(finding_index) is not int):
        raise ValueError('Choose a verdict and give a short reason.')
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = get_run(db, args)
        results = json.loads(row['results'])
        if not 0 <= model_index < len(results) or not 0 <= finding_index < len(results[model_index].get('findings', [])):
            raise ValueError('This finding is unavailable.')
        reviews = json.loads(row['reviews'])
        reviews[f'{model_index}:{finding_index}'] = {'verdict': state, 'note': note.strip(), 'reviewed_at': timestamp()}
        db.execute('UPDATE analysis_run SET reviews = ? WHERE id = ?', (json_text(reviews), row['id']))
    return receipt(get_run(db, args), detail=True)


def execute(operation, args, layout):
    if operation == 'models':
        return models()
    if operation == 'preview':
        return preview(layout, args)
    with closing(connect(layout)) as db:
        if operation == 'work':
            return run_next(db, layout)
        if operation == 'quote':
            return quote(db, layout, args)
        if operation == 'start':
            return start(db, layout, args)
        if operation == 'history':
            _, _, source_key = identity(args)
            rows = db.execute('SELECT * FROM analysis_run WHERE source_key = ? ORDER BY created DESC, id DESC LIMIT 25',
                              (source_key,))
            return {'runs': [receipt(row) for row in rows]}
        if operation == 'review':
            return review(db, args)
        row = get_run(db, args)
        if operation == 'status':
            return receipt(row, detail=True)
        if operation == 'delete':
            with db:
                deleted = db.execute('DELETE FROM analysis_run WHERE id = ? AND state NOT IN (?, ?)',
                                     (row['id'], *ACTIVE)).rowcount
                if deleted:
                    db.execute('DELETE FROM analysis_quote WHERE run_id = ?', (row['id'],))
            if not deleted:
                raise WriteConflict('Wait for the active run to finish before removing it.')
            return {'deleted': True}
    raise ValueError('Unknown session analysis operation.')
