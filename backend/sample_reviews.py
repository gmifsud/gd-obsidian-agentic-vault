"""Local dashboard access to frozen samples and independent human assessments."""

import json
import math
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import session_sampling as sampling
from session_replay import json_text
from vault_io import CACHE_ROOT, WriteConflict, cache_directory, digest, vault_lock


SEED = re.compile(r'(?:0|-?[1-9][0-9]{0,79})')
ASSESSMENT = ('reviewer_outcome', 'reusable_lesson', 'evidence_locators', 'review_minutes')
OUTCOMES = ('reusable lesson', 'no lesson', 'insufficient evidence')
MANIFEST = 'manifest.json'
SHEET = 'independent-review.json'


def safe_path(path):
    if path.resolve() != path or not path.is_relative_to(CACHE_ROOT):
        raise ValueError('Invalid sample storage location.')
    return path


def read_collection(directory):
    manifest = json.loads(safe_path(directory / MANIFEST).read_bytes())
    sheet = json.loads(safe_path(directory / SHEET).read_bytes())
    if manifest['version'] != 1 or str(manifest['seed']) != directory.name:
        raise ValueError('Sample manifest identity mismatch.')
    reviews = {row['case_id']: row for row in sheet}
    assigned = {c['case_id']: c.get('packet_sha256') for c in manifest['cases'] if c['independent_review']}
    if len(reviews) != len(sheet) or {key: row.get('packet_sha256') for key, row in reviews.items()} != assigned:
        raise WriteConflict('The independent review sheet does not match the frozen sample.')
    return manifest, reviews


def describe(manifest, reviews):
    cases = []
    for c in manifest['cases']:
        cid = c['case_id']
        cases.append(dict(id=cid, provider=c['provider'], collected=c['status'] == 'collected',
                          assigned=c['independent_review'], reviewed=bool(reviews.get(cid, {}).get('reviewer_outcome')),
                          subagent=c['provider'] == 'claude' and '/subagents/' in c['paths'][0]))
    return dict(seed=str(manifest['seed']), created=manifest['created'], cases=cases,
                population={p: len(frame) for p, frame in manifest['frames'].items()})


def assessment(row):
    return {key: row.get(key) for key in ASSESSMENT}


def detail(case, row):
    packet = case.get('packet', [])
    if case.get('packet_sha256') and digest(json_text(packet)) != case['packet_sha256']:
        raise WriteConflict('The stored packet differs from its frozen fingerprint.')
    return dict(id=case['case_id'], window=case.get('window'), extent=case.get('record_extent'),
                packet=packet, omitted=len(case.get('omitted_locators', [])),
                diagnostics=case.get('diagnostic_count', 0), packet_hash=case.get('packet_sha256'),
                review=assessment(row) if row is not None else None,
                revision=digest(json_text(row)) if row is not None else None)


def validate_review(args, packet):
    outcome, note, refs, minutes = (args.get(key) for key in ASSESSMENT)
    if outcome not in OUTCOMES or not isinstance(note, str) or len(note) > 16000:
        raise ValueError('Choose an outcome and enter a note of at most 16000 characters.')
    known = {event['locator'] for event in packet}
    if (not isinstance(refs, list) or not all(isinstance(ref, str) and ref in known for ref in refs)
            or len(set(refs)) != len(refs)):
        raise ValueError('Select evidence references from this case.')
    if outcome == OUTCOMES[0] and (not refs or not note.strip()):
        raise ValueError('A reusable lesson requires a note and at least one evidence reference.')
    if minutes is not None and (type(minutes) not in (int, float) or not 0 <= minutes <= 1_000_000 or not math.isfinite(minutes)):
        raise ValueError('Review minutes must be a nonnegative finite number.')
    return dict(reviewer_outcome=outcome, reusable_lesson=note.strip(), evidence_locators=refs, review_minutes=minutes)


def execute(action, args, layout):
    if action == 'list':
        base = safe_path(cache_directory(layout) / 'session-sampling')
        seeds = {d.name for d in base.iterdir() if SEED.fullmatch(d.name) and safe_path(d / MANIFEST).is_file()} if base.is_dir() else set()
        pilot = str(sampling.PILOT_SEED)
        if safe_path(sampling.collection_root(layout, sampling.PILOT_SEED) / pilot / MANIFEST).is_file():
            seeds.add(pilot)
        return {'seeds': sorted(seeds, key=int)}
    seed = args.get('seed')
    if not isinstance(seed, str) or not SEED.fullmatch(seed):
        raise ValueError('Choose a decimal sample seed.')
    base = safe_path(sampling.collection_root(layout, int(seed)))
    directory = safe_path(base / seed)
    if action == 'create':
        sampling.gather(sampling.source_roots(layout), base, int(seed))
    if not safe_path(directory / MANIFEST).is_file():
        raise ValueError('Sample unavailable in this vault.')
    with vault_lock(layout, lock_name='sample-reviews'):
        manifest, reviews = read_collection(directory)
        if action in ('summary', 'create'):
            return describe(manifest, reviews)
        case = next((c for c in manifest['cases'] if c['case_id'] == args.get('case_id')), None)
        if case is None:
            raise ValueError('Choose a case from the selected sample.')
        row = reviews.get(case['case_id'])
        result = detail(case, row)
        if action == 'case':
            return result
        if action != 'save' or row is None or case['status'] != 'collected':
            raise ValueError('Choose an available independent review case.')
        if args.get('revision') != result['revision'] or args.get('packet_hash') != result['packet_hash']:
            raise WriteConflict('This review changed. Reload the case before saving.')
        changes = validate_review(args, result['packet'])
        original = digest(json_text(list(reviews.values())))
        row.update(changes)
        sheet = safe_path(directory / SHEET)
        with TemporaryDirectory(dir=directory) as temp:
            stage = Path(temp) / SHEET
            sampling.write_json(stage, list(reviews.values()))
            if digest(json_text(json.loads(sheet.read_bytes()))) != original:
                raise WriteConflict('The review sheet changed during save. Reload the case.')
            os.replace(stage, sheet)
        return detail(case, row)
