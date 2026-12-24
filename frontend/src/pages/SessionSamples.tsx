import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ANALYSIS_PATH } from '../../analysisAccess.js';

type CaseRow = { id: string; provider: string; assigned: boolean; reviewed: boolean; collected: boolean; subagent: boolean };
type Summary = { seed: string; cases: CaseRow[]; population: Record<string, number> };
type Review = { reviewer_outcome: string | null; evidence_locators: string[]; reusable_lesson: string | null; review_minutes: number | null };
type Excerpt = { locator: string; role: string; kind: string; text: string; truncated: boolean };
type Detail = { id: string; packet: Excerpt[]; window: number[] | null; extent: number | null; omitted: number;
  diagnostics: number; review: Review | null; revision: string | null; packet_hash: string | null };
const outcomes = ['reusable lesson', 'no lesson', 'insufficient evidence'];
const field = 'rounded border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2';
const button = field + ' hover:border-cyan-500 disabled:opacity-50';
const primary = 'rounded bg-cyan-800 text-white px-4 py-2 font-semibold hover:bg-cyan-700 disabled:opacity-50';
const providerName = (id: string) => id === 'claude' ? 'Claude Code' : 'Codex';
const message = (error: unknown) => error instanceof Error ? error.message : 'Sample request failed.';

async function request<T>(action: string, args: object, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${ANALYSIS_PATH}/samples/${action}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(args), signal,
  });
  if (!res.headers.get('content-type')?.includes('application/json')) throw new Error('The local sample API is unavailable.');
  const value = await res.json();
  if (!res.ok) throw new Error(value.error || 'Sample request failed.');
  return value;
}

function useSample<T>(action: string, seed?: string, caseId?: string, version = 0) {
  const [value, setValue] = useState<T>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setError('');
    request<T>(action, { seed, case_id: caseId }, controller.signal)
      .then(data => { if (!controller.signal.aborted) setValue(data); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [action, seed, caseId, version]);
  return { value, error };
}

export function SessionSamples() {
  const [query, setQuery] = useSearchParams();
  const [version, setVersion] = useState(0);
  const { value: list, error } = useSample<{ seeds: string[] }>('list', undefined, undefined, version);
  const [creating, setCreating] = useState(false);
  const [failure, setFailure] = useState('');
  const newSeed = useRef<string | null>(null);
  const seed = query.get('seed') || list?.seeds.at(-1);
  const select = (s: string, id?: string) => setQuery({ view: 'samples', seed: s, ...(id ? { case: id } : {}) });

  async function create() {
    newSeed.current ??= crypto.getRandomValues(new BigUint64Array(1))[0].toString();
    setCreating(true);
    setFailure('');
    try {
      const sample = await request<Summary>('create', { seed: newSeed.current });
      newSeed.current = null;
      setVersion(v => v + 1);
      select(sample.seed);
    } catch (e) { setFailure(message(e)); }
    finally { setCreating(false); }
  }
  return <section aria-label="Session samples" className="min-h-0 overflow-y-auto text-sm space-y-4 pb-8">
    <div className="flex items-end gap-3 flex-wrap">
      <label className="grid gap-1">Sample seed
        <select className={field} disabled={!list?.seeds.length || creating} value={seed || ''} onChange={e => select(e.target.value)}>
          {Array.from(new Set([...(list?.seeds || []), ...(seed ? [seed] : [])])).map(s => <option key={s}>{s}</option>)}
        </select>
      </label>
      <button className={button} disabled={creating} onClick={create}>{creating ? 'Collecting…' : 'New random sample'}</button>
    </div>
    {(error || failure) && <p role="alert">{error || failure}</p>}
    {seed ? <Collection key={seed} seed={seed} caseId={query.get('case')} select={id => select(seed, id)} />
      : <p>{list ? 'No samples in this vault.' : 'Loading samples…'}</p>}
  </section>;
}

function Collection({ seed, caseId, select }: { seed: string; caseId: string | null; select: (id: string) => void }) {
  const [version, setVersion] = useState(0);
  const { value, error } = useSample<Summary>('summary', seed, undefined, version);
  if (error) return <p role="alert">{error}</p>;
  if (!value) return <p>Loading collection…</p>;
  const cases = value.cases;
  const assigned = cases.filter(c => c.assigned);
  const next = assigned.find(c => c.collected && !c.reviewed);
  const selected = cases.find(c => c.id === caseId) || next || cases[0];
  return <>
    <div className="flex flex-wrap gap-x-6 gap-y-1">
      <strong>{cases.filter(c => c.collected).length} packets / {cases.length} drawn</strong>
      <span>{assigned.filter(c => c.reviewed).length} / {assigned.length} independent reviews complete</span>
      {Object.entries(value.population).map(([p, count]) => <span key={p}>{providerName(p)} · {cases.filter(c => c.provider === p).length} of {count} drawn</span>)}
    </div>
    {selected && <div className="flex flex-wrap gap-3 items-center">
      <label>Case <select className={field} value={selected.id} onChange={e => select(e.target.value)}>
        {cases.map(c => <option key={c.id} value={c.id}>{c.id}{c.subagent ? ' · subagent' : ''} · {c.collected
          ? c.reviewed ? 'reviewed' : c.assigned ? 'awaiting review' : 'evidence only' : 'unavailable'}</option>)}
      </select></label>
      <button className={button} disabled={!next} onClick={() => next && select(next.id)}>Review next</button>
    </div>}
    {selected && <CaseView key={selected.id} seed={seed} row={selected} onSaved={() => {
      select(selected.id);
      setVersion(v => v + 1);
    }} />}
  </>;
}

function CaseView({ seed, row, onSaved }: { seed: string; row: CaseRow; onSaved: () => void }) {
  const [version, setVersion] = useState(0);
  const { value, error } = useSample<Detail>('case', seed, row.id, version);
  if (error) return <p role="alert">{error}</p>;
  if (!value) return <p>Loading evidence…</p>;
  if (!row.collected) return <p>No evidence packet is available for this draw. It counts towards the sample size.</p>;
  return <ReviewForm key={value.revision || value.id} data={value} seed={seed}
    reload={() => setVersion(v => v + 1)} onSaved={onSaved} />;
}

function ReviewForm({ data, seed, reload, onSaved }: { data: Detail; seed: string; reload: () => void; onSaved: () => void }) {
  const [outcome, setOutcome] = useState(data.review?.reviewer_outcome || '');
  const [note, setNote] = useState(data.review?.reusable_lesson || '');
  const [refs, setRefs] = useState<string[]>(data.review?.evidence_locators || []);
  const [minutes, setMinutes] = useState(String(data.review?.review_minutes ?? ''));
  const [revision, setRevision] = useState(data.revision);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const updated = await request<Detail>('save', { seed, case_id: data.id, revision, packet_hash: data.packet_hash,
        reviewer_outcome: outcome, reusable_lesson: note, evidence_locators: refs, review_minutes: minutes ? Number(minutes) : null });
      setRevision(updated.revision);
      setSaved(true);
      onSaved();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  return <form onSubmit={save} onChange={() => setSaved(false)} className="grid lg:grid-cols-[minmax(0,3fr)_minmax(16rem,2fr)] items-start gap-4">
    <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
      <h2 className="font-semibold">Evidence · {data.id}</h2>
      <p className="text-xs text-[var(--color-text-secondary)] my-2">Records {data.window?.join('–')} of {data.extent} · {data.packet.length} excerpts · {data.omitted} omitted · {data.diagnostics} source diagnostics</p>
      <ol className="space-y-3 max-h-[58vh] overflow-auto">
        {data.packet.map(e => <li key={e.locator} className="border-t border-[var(--color-border)] pt-2">
          <label className="inline-flex items-center gap-2 text-xs font-semibold text-cyan-300">
            {data.review && <input type="checkbox" checked={refs.includes(e.locator)} disabled={busy}
              aria-label={`Cite ${e.locator}`} onChange={evt => setRefs(old => evt.target.checked ? [...old, e.locator] : old.filter(v => v !== e.locator))} />}
            {e.locator} · {e.role} · {e.kind}{e.truncated && ' · shortened'}
          </label>
          <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere] mt-1">{e.text}</p>
        </li>)}
      </ol>
    </section>
    {data.review && <fieldset disabled={busy} className="rounded-lg border border-[var(--color-border)] p-4 grid gap-3">
      <legend className="font-semibold px-1">Independent review</legend>
      <label className="grid gap-1">Outcome<select aria-label="Outcome" className={field} required value={outcome} onChange={e => setOutcome(e.target.value)}>
        <option value="">Choose an outcome</option>
        {outcome && !outcomes.includes(outcome) && <option>{outcome}</option>}
        {outcomes.map(o => <option key={o} value={o}>{o[0].toUpperCase() + o.slice(1)}</option>)}
      </select></label>
      <label className="grid gap-1">Lesson or review notes<textarea rows={4} maxLength={16000} className={field}
        required={outcome === 'reusable lesson'} value={note} onChange={e => setNote(e.target.value)} /></label>
      <p className="text-xs">Supporting evidence · {refs.join(', ') || 'Select references beside the excerpts.'}</p>
      <label className="grid gap-1">Review minutes<input type="number" min="0" max="1000000" step="any" className={field}
        value={minutes} onChange={e => setMinutes(e.target.value)} /></label>
      <button type="submit" className={primary} disabled={busy || (outcome === 'reusable lesson' && !refs.length)}>Save review</button>
      {saved && <p role="status">Review saved.</p>}
      {error && <div role="alert">{error} <button type="button" className={button} onClick={reload}>Reload saved review</button></div>}
    </fieldset>}
  </form>;
}
