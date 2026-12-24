"""Gather an unlabelled, provider-stratified session sample locally."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from random import Random
from secrets import randbits
from tempfile import TemporaryDirectory

from sampling_sources import ADAPTERS
from session_analysis import DEFAULT_RANGE
from session_browsing import stores
from session_providers import default_provider_paths
from session_replay import MAX_SOURCE_BYTES, build_packet, json_text
from vault_io import CACHE_ROOT, cache_directory, digest
from vault_layout import load_engine_vault


PER_PROVIDER = 20
REVIEW_PER_PROVIDER = 5
# Required strata: a missing or unreadable archive fails the run (PRD random discovery sample).
PROVIDERS = ('claude', 'codex')
# Optional strata: sampled when their store exists; otherwise recorded in ``unavailable_strata``.
OPTIONAL_PROVIDERS = ('cursor', 'opencode', 'pi')
SAMPLE_ROOT = CACHE_ROOT / 'session-sampling'
PILOT_SEED = 20261201
PILOT_VAULT = Path(__file__).resolve().parents[1] / 'VauM'


def collection_root(layout, seed):
    if seed == PILOT_SEED and layout.root.resolve() == PILOT_VAULT and (SAMPLE_ROOT / str(seed)).is_dir():
        return SAMPLE_ROOT
    return cache_directory(layout) / 'session-sampling'


def source_roots(layout):
    roots = default_provider_paths(layout.root)
    if not os.environ.get('CLAUDE_SESSIONS_PATH') and os.environ.get('CLAUDE_CONFIG_DIR'):
        roots['claude'] = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects'
    # The sampler reads Cursor's global store, not the legacy per-workspace aggregates.
    roots['cursor'] = next(path for _, _, kind, path in stores() if kind == 'cursor')
    roots['opencode'] = next(path for _, _, kind, path in stores() if kind == 'opencode')
    roots['pi'] = next(path for _, _, kind, path in stores() if kind == 'pi')
    return roots


def collect_case(root, provider, identity, paths, seed):
    case = dict(provider=provider, identity=identity, paths=paths, status='unavailable')
    if len(paths) != 1:
        return {**case, 'reason': 'Ambiguous native session identity'}
    try:
        # The byte limit is read here at call time so it stays a property of the sampler.
        evidence = ADAPTERS[provider].collect(root, identity, paths, MAX_SOURCE_BYTES)
        events, diagnostics, records = evidence.events, evidence.diagnostics, evidence.record_extent
        case.update(session_id=evidence.native_id, source_key=evidence.source_key, source_revision=evidence.revision,
                    record_extent=records, total_events=len(events), diagnostic_count=len(diagnostics),
                    diagnostics=list(diagnostics[:20]))
        if not records:
            return {**case, 'reason': 'No replayable record positions'}
        width = min(DEFAULT_RANGE, records)
        rng = Random(json_text([seed, provider, identity, 'window']))
        start = rng.randint(1, records - width + 1)
        end = start + width - 1
        selected = [event for event in events if start <= event.position <= end]
        packet, omitted = build_packet(selected)
        case.update(window=[start, end], selected_events=len(selected), omitted_locators=omitted,
                    truncated_excerpts=sum(item['truncated'] for item in packet),
                    packet=packet, packet_sha256=digest(json_text(packet)))
        if packet:
            case['status'] = 'collected'
        else:
            case['reason'] = 'Drawn window contains no replayable excerpts'
    except (OSError, ValueError, RecursionError) as error:
        case['reason'] = str(error)
    return case


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def gather(roots, destination, seed):
    run = destination / str(seed)
    if (run / 'manifest.json').is_file():
        return run
    given = roots
    roots = {provider: given[provider].resolve() for provider in PROVIDERS}
    unavailable = {}
    for provider in OPTIONAL_PROVIDERS:
        if provider in given:
            root = Path(given[provider]).resolve()
            if root.exists():
                roots[provider] = root
            else:
                unavailable[provider] = 'Source does not exist'
    frames, exclusions = {}, {}
    for provider, root in roots.items():
        frame = ADAPTERS[provider].frame(root)
        frames[provider] = frame.identities
        if frame.exclusions:
            exclusions[provider] = frame.exclusions
    manifest = dict(version=1, seed=seed, created=datetime.now(timezone.utc).isoformat(),
                    target_per_provider=PER_PROVIDER, window_records=DEFAULT_RANGE,
                    roots={p: str(root) for p, root in roots.items()}, frames=frames, cases=[])
    # Present only when relevant, so required-strata-only manifests keep their earlier shape.
    if exclusions:
        manifest['frame_exclusions'] = exclusions
    if unavailable:
        manifest['unavailable_strata'] = unavailable
    reviews = []
    for provider, frame in frames.items():
        rng = Random(json_text([seed, provider, 'sessions']))
        drawn = rng.sample(list(frame), min(PER_PROVIDER, len(frame)))
        # A random prefix of a random permutation is a blind subset, selected before replay.
        for index, identity in enumerate(drawn):
            case = collect_case(roots[provider], provider, identity, frame[identity], seed)
            case_id = f'{provider}-{index + 1:02d}'
            case.update(case_id=case_id, independent_review=index < REVIEW_PER_PROVIDER)
            manifest['cases'].append(case)
            if case['independent_review']:
                reviews.append(dict(case_id=case_id, status=case['status'], window=case.get('window'),
                                    packet_sha256=case.get('packet_sha256'), packet=case.get('packet', []),
                                    coverage_reason=case.get('reason'), reviewer_outcome=None,
                                    evidence_locators=[], reusable_lesson=None, review_minutes=None))
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as temp:
        staged = Path(temp) / 'collection'
        staged.mkdir()
        write_json(staged / 'manifest.json', manifest)
        write_json(staged / 'independent-review.json', reviews)
        try:
            staged.rename(run)
        except OSError:
            if not (run / 'manifest.json').is_file():
                raise
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, help='Reopen a frozen sample or draw one with this seed.')
    args = parser.parse_args()
    seed = randbits(64) if args.seed is None else args.seed
    layout = load_engine_vault()
    try:
        run = gather(source_roots(layout), collection_root(layout, seed), seed)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Collection unavailable: {error}\n')
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    print(f'Frozen collection: {run}')
    for provider in manifest['frames']:
        cases = [case for case in manifest['cases'] if case['provider'] == provider]
        counts = Counter(case['status'] for case in cases)
        excluded = manifest.get('frame_exclusions', {}).get(provider)
        print(f'{provider}: {len(manifest["frames"][provider])} identities, {len(cases)} drawn, '
              f'{counts["collected"]} packets, {counts["unavailable"]} unavailable'
              + (f', excluded {excluded}' if excluded else ''))
    for provider, reason in manifest.get('unavailable_strata', {}).items():
        print(f'{provider}: stratum unavailable ({reason})')


if __name__ == '__main__':
    main()
