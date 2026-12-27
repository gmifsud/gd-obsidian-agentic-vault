"""Billing accounts and monthly spend from per-reply cost lines.

A reply's ``provider`` is who answered, not who billed it: Kilo routes ``anthropic/*`` models through
Gregory's Anthropic key and ``openai/*`` models through his OpenAI key. The account therefore follows
the provider plus the model prefix. Anything not covered by a confirmed rule is ``unknown``.
Costs are the harness's own figures; months are UTC.
"""

from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

ANTHROPIC_KEY = 'anthropic-key'
OPENAI_KEY = 'openai-key'
KILO_CREDITS = 'kilo-credits'
UNKNOWN = 'unknown'
COST_DECIMALS = 6

DIRECT_PROVIDERS = {'anthropic': ANTHROPIC_KEY, 'openai': OPENAI_KEY}
KILO_GATEWAY = 'kilo'
KILO_ROUTED_PREFIXES = {'anthropic/': ANTHROPIC_KEY, 'openai/': OPENAI_KEY, 'kilo-auto/': UNKNOWN}
SPEND_STORE_KINDS = ('opencode', 'pi', 'kilo')


@dataclass(frozen=True)
class CostLine:
    """Cost of every reply one provider and model served in one UTC month."""
    month: str
    provider: str
    model: str
    cost: float


def account(provider: str, model: str) -> str:
    if provider in DIRECT_PROVIDERS:
        return DIRECT_PROVIDERS[provider]
    if provider == KILO_GATEWAY:
        return next((name for prefix, name in KILO_ROUTED_PREFIXES.items() if model.startswith(prefix)), KILO_CREDITS)
    return UNKNOWN


def month_of_ms(milliseconds) -> str:
    return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).strftime('%Y-%m')


def month_of_iso(stamp: str) -> str:
    return datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(timezone.utc).strftime('%Y-%m')


def group(lines) -> tuple[CostLine, ...]:
    """Merge lines sharing month, provider and model; sorted, with costs rounded once."""
    totals = defaultdict(float)
    for line in lines:
        totals[line.month, line.provider, line.model] += line.cost
    return tuple(CostLine(*key, round(cost, COST_DECIMALS)) for key, cost in sorted(totals.items()))


def _summed(pairs) -> tuple[tuple[str, float], ...]:
    totals = defaultdict(float)
    for name, cost in pairs:
        totals[name] += cost
    return tuple((name, round(cost, COST_DECIMALS)) for name, cost in sorted(totals.items()))


def by_provider(lines) -> tuple[tuple[str, float], ...]:
    return _summed((line.provider, line.cost) for line in lines)


def by_account(lines) -> tuple[tuple[str, float], ...]:
    return _summed((account(line.provider, line.model), line.cost) for line in lines)


def kilo_lines(db) -> tuple[CostLine, ...]:
    """Every priced assistant message in a Kilo CLI ``kilo.db``."""
    rows = db.execute(
        "SELECT time_created, json_extract(data, '$.providerID'), json_extract(data, '$.modelID'), "
        "json_extract(data, '$.cost') FROM message WHERE json_valid(data) "
        "AND json_extract(data, '$.role')='assistant' AND json_type(data, '$.cost') IN ('integer', 'real')")
    return group(CostLine(month_of_ms(created), str(provider or ''), str(model or ''), cost)
                 for created, provider, model, cost in rows if isinstance(created, (int, float)))


def _store_lines(kind: str, path) -> tuple[CostLine, ...]:
    import opencode_store
    import pi_store
    from session_browsing import connect
    from session_replay import read_source
    if kind == 'pi':
        return group(line for file in sorted(path.rglob('*.jsonl'))
                     for line in pi_store.parse(read_source(file), pi_store.filename_id(file)).cost_lines)
    with closing(connect(path)) as db:
        if kind == 'kilo':
            return kilo_lines(db)
        return group(line for header in opencode_store.list_sessions(db) for line in header.cost_lines)


def spend(stores, month: str | None = None) -> dict:
    """Sum cost by UTC month and billing account over the stores that record per-reply cost.

    ``stores`` are ``(provider, label, kind, path)`` rows as from ``session_browsing.stores()``.
    """
    totals, unavailable = defaultdict(lambda: defaultdict(float)), []
    for _, label, kind, path in stores:
        if kind not in SPEND_STORE_KINDS:
            continue
        if not (path.is_dir() if kind == 'pi' else path.is_file()):
            unavailable.append(label)
            continue
        for line in _store_lines(kind, path):
            if month is None or line.month == month:
                totals[line.month, account(line.provider, line.model)][label] += line.cost
    rows = [{'month': key[0], 'account': key[1], 'cost_usd': round(sum(sources.values()), COST_DECIMALS),
             'sources': {label: round(cost, COST_DECIMALS) for label, cost in sorted(sources.items())}}
            for key, sources in sorted(totals.items())]
    return {'rows': rows, 'unavailable': unavailable}
