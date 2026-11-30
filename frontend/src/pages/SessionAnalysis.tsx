import { useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ANALYSIS_PATH } from '../../analysisAccess.js';
import type { SessionSummary } from '../lib/vault';

type LocalModel = { provider: 'ollama'; name: string; digest: string };
type HostedOption = { provider: 'openai'; name: string; effort: 'high' | 'xhigh' };
type HostedModel = HostedOption & { max_output_tokens: number };
type Model = LocalModel | HostedModel;
type ModelOption = LocalModel | HostedOption;
type HostedCapabilities = {
  dispatch_ready: boolean;
  profiles: HostedOption[];
  limits: { min_output_tokens: number; default_output_tokens: number; max_output_tokens: number; default_budget_cents: number; max_budget_cents: number };
};
type Packet = { locator: string; role: string; kind: string; text: string; truncated: boolean; related_locators?: string[] }[];
type Forecast = {
  destination: string;
  calls: { profile: HostedModel; assumed_output: [number, number]; input_high: number; at_limit_usd_micros: number }[];
  budget_cents: number;
  expected_usd_micros: [number, number];
  at_limit_usd_micros: number;
  warning_usd_micros: number;
  warning: boolean;
  within_budget: boolean;
};
type Quote = { id: string; packet: Packet; forecast: Forecast; dispatch_ready: boolean };
type Evidence = {
  source_revision: string;
  packet_sha256: string;
  protocol_sha256: string;
  window: [number, number];
  record_count: number;
  total_events: number;
  selected_events: number;
  diagnostics: string[];
  diagnostic_count: number;
  omitted_locators: string[];
  packet: Packet;
  excluded_locators?: string[];
};
type Finding = {
  category: string;
  decision_locator: string;
  observation: string;
  interpretation: string;
  alternative: string;
  consequence: string;
  applicability: string;
  next_verification: string;
  evidence: { locator: string; kind: string; quote: string }[];
  evidence_problems: string[];
};
type RunSummary = { id: string; models: Model[]; created: string; state: 'queued' | 'running' | 'finished' | 'interrupted' };
type Usage = { prompt_eval_count?: number; eval_count?: number; input_tokens?: number; output_tokens?: number; reasoning_tokens?: number | null };
type Result = {
  profile: Model; status: string; reason?: string; findings?: Finding[]; abstention?: string; elapsed_ms?: number;
  cost_usd_micros?: number | null; provider_request_id?: string; served_model?: string;
  usage?: Usage | null;
};
type Review = { verdict: string; note: string };
type Run = RunSummary & { evidence: Evidence; results: Result[]; reviews: Record<string, Review>; forecast?: Forecast };

const input = 'rounded border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-1.5 text-xs';
const button = 'rounded border border-[var(--color-border)] px-2 py-1 text-xs hover:bg-cyan-500/15 disabled:opacity-40';
const active = (state: RunSummary['state']) => state === 'queued' || state === 'running';
const modelKey = (model: ModelOption) => model.provider === 'openai' ? `openai:${model.name}:${model.effort}` : `ollama:${model.name}`;
const modelLabel = (model: ModelOption) => model.provider === 'openai' ? `OpenAI · GPT-6.2 Sol · ${model.effort}` : `Ollama · ${model.name}`;
const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 });
const usd = (micros: number) => dollars.format(micros / 1_000_000);

async function request<T>(action: string, body: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${ANALYSIS_PATH}/${action}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
  });
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The local analysis API is unavailable. Open the dashboard on localhost.');
  }
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `Analysis request failed (${response.status}).`);
  return value as T;
}

function EvidencePreview({ evidence, excluded = [], onExclude }: {
  evidence: Evidence; excluded?: string[]; onExclude?: (locator: string) => void;
}) {
  const truncated = evidence.packet.filter(event => event.truncated).length;
  return <details className="rounded border border-[var(--color-border)] p-2">
    <summary className="cursor-pointer">Evidence · records {evidence.window.join('–')} · {evidence.packet.length} excerpts</summary>
    <p className="my-1 text-[var(--color-text-muted)]">
      {evidence.selected_events} of {evidence.total_events} recorded events in range. {evidence.omitted_locators.length} omitted by the packet limit, {truncated} shortened.
      {evidence.diagnostic_count > 0 && ` ${evidence.diagnostic_count} source diagnostics.`}
    </p>
    {Boolean(evidence.excluded_locators?.length) && <p>Excluded for this run · {evidence.excluded_locators?.join(', ')}</p>}
    {evidence.diagnostics.map((message, index) => <p key={index} className="text-amber-300">{message}</p>)}
    {evidence.omitted_locators.length > 0 && <p className="break-all">Omitted evidence · {evidence.omitted_locators.join(', ')}</p>}
    {evidence.packet.map(event => <div key={event.locator} className="my-2 border-l border-[var(--color-border)] pl-2">
      <p className="font-mono text-[var(--color-text-muted)]">{event.locator} · {event.role} · {event.kind}{event.truncated ? ' · shortened' : ''}</p>
      {onExclude && <label className="flex gap-1 items-center">
        <input type="checkbox" checked={excluded.includes(event.locator)} onChange={() => onExclude(event.locator)} />
        Exclude excerpt {event.locator}
      </label>}
      <p className="whitespace-pre-wrap break-words">{event.text}</p>
    </div>)}
  </details>;
}

function CostSummary({ forecast }: { forecast: Forecast }) {
  return <div className="space-y-1">
    <p><strong>Estimated spend</strong> · {forecast.expected_usd_micros.map(usd).join('–')} USD · {forecast.calls.length} hosted {forecast.calls.length === 1 ? 'call' : 'calls'}</p>
    <p>At the output limits · {usd(forecast.at_limit_usd_micros)} USD · Budget {usd(forecast.budget_cents * 10_000)} USD</p>
    {forecast.calls.map(call => <p key={modelKey(call.profile)} className="text-[var(--color-text-muted)]">
      {modelLabel(call.profile)} · up to {call.profile.max_output_tokens.toLocaleString()} output tokens, including reasoning · {usd(call.at_limit_usd_micros)} USD at limit
    </p>)}
    <p className="text-[var(--color-text-muted)]">Planning estimate using Standard rates and local token estimates.</p>
  </div>;
}

function FindingReview({ finding, saved, enabled, onSave }: {
  finding: Finding; saved?: Review; enabled: boolean; onSave: (review: Review) => Promise<void>;
}) {
  const [verdict, setVerdict] = useState(saved?.verdict || '');
  const [note, setNote] = useState(saved?.note || '');
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    try { await onSave({ verdict, note }); }
    finally { setSaving(false); }
  }

  return <article className="space-y-1 rounded border border-[var(--color-border)] p-2 break-words">
    <h5 className="font-semibold capitalize">{finding.category.replaceAll('_', ' ')} · {finding.decision_locator}</h5>
    <p>{finding.observation}</p>
    <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1">
      <dt>Interpretation</dt><dd>{finding.interpretation}</dd>
      <dt>Alternative</dt><dd>{finding.alternative}</dd>
      <dt>Consequence</dt><dd>{finding.consequence}</dd>
      <dt>Applicability</dt><dd>{finding.applicability}</dd>
      <dt>Next check</dt><dd>{finding.next_verification}</dd>
    </dl>
    {finding.evidence_problems.map(problem => <p className="text-amber-300" key={problem}>{problem}</p>)}
    {finding.evidence.map(item => <details key={item.locator}>
      <summary className="cursor-pointer text-cyan-300">{item.locator} · {item.kind}</summary>
      <blockquote className="border-l border-[var(--color-border)] pl-2 whitespace-pre-wrap">{item.quote}</blockquote>
    </details>)}
    {enabled && <form onSubmit={submit} className="flex flex-wrap items-end gap-2 pt-1">
      <label className="grid gap-1">Verdict<select className={input} value={verdict} onChange={e => setVerdict(e.target.value)}>
        <option value="">Choose a verdict</option>
        <option value="supported">Supported</option><option value="partial">Partial</option>
        <option value="misleading">Misleading</option><option value="duplicate">Duplicate</option>
      </select></label>
      <label className="grid gap-1 grow">Reason<input className={input} value={note} maxLength={1000} onChange={e => setNote(e.target.value)} /></label>
      <button className={button} disabled={saving || !verdict || !note.trim()}>Save assessment</button>
    </form>}
    {saved && <p className="text-[var(--color-text-muted)]">Saved · {saved.verdict}</p>}
  </article>;
}

export function SessionAnalysis({ session }: { session: SessionSummary }) {
  const { provider, id, sourceKey } = session;
  const source = useMemo(() => ({ provider, session_id: id, source_key: sourceKey }), [provider, id, sourceKey]);
  const [models, setModels] = useState<LocalModel[]>([]);
  const [hosted, setHosted] = useState<HostedCapabilities | null>(null);
  const [budget, setBudget] = useState('');
  const [outputLimit, setOutputLimit] = useState('');
  const [excluded, setExcluded] = useState<string[]>([]);
  const [quote, setQuote] = useState<{ value: Quote; selection: string } | null>(null);
  const [approval, setApproval] = useState('');
  const [modelError, setModelError] = useState('');
  const [first, setFirst] = useState('');
  const [second, setSecond] = useState('');
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [range, setRange] = useState<[number, number]>([1, 1]);
  const [history, setHistory] = useState<RunSummary[]>([]);
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const attempt = useRef<{ key: string; id: string } | null>(null);

  function clearQuote() {
    setQuote(null);
    setApproval('');
  }

  function showPreview(value: Evidence) {
    setEvidence(value);
    setRange(value.window);
    setExcluded([]);
    clearQuote();
  }

  async function reloadModels(signal?: AbortSignal) {
    try {
      const value = await request<{ models: LocalModel[]; hosted?: HostedCapabilities; error?: string }>('models', {}, signal);
      if (signal?.aborted) return;
      setModels(value.models);
      const hostedCapabilities = value.hosted;
      setHosted(hostedCapabilities || null);
      if (hostedCapabilities) {
        setBudget(current => current || (hostedCapabilities.limits.default_budget_cents / 100).toFixed(2));
        setOutputLimit(current => current || String(hostedCapabilities.limits.default_output_tokens));
      }
      setModelError(value.error || (value.models.length ? '' : 'No installed local Ollama models were found.'));
      const available = [...value.models, ...(value.hosted?.profiles || [])].map(modelKey);
      setFirst(current => available.includes(current) ? current : value.models[0] ? modelKey(value.models[0]) : '');
      setSecond(current => available.includes(current) ? current : '');
    } catch (failure) {
      if (!signal?.aborted) setModelError((failure as Error).message);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void reloadModels(signal);
    const report = (failure: Error) => { if (!signal.aborted) setError(failure.message); };
    request<Evidence>('preview', source, signal).then(value => { if (!signal.aborted) showPreview(value); }).catch(report);
    request<{ runs: RunSummary[] }>('history', source, signal).then(value => {
      if (!signal.aborted) setHistory(value.runs);
    }).catch(report);
    return () => controller.abort();
  }, [source]);

  const activeRun = run && active(run.state) ? run.id : null;
  useEffect(() => {
    if (!activeRun) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const updated = await request<Run>('status', { ...source, run_id: activeRun }, signal);
        if (signal.aborted) return;
        setRun(updated);
        if (!active(updated.state)) {
          setHistory(previous => previous.map(item => item.id === updated.id ? updated : item));
          return;
        }
      } catch (failure) {
        if (signal.aborted) return;
        setError((failure as Error).message);
      }
      timer = setTimeout(poll, 1500);
    }
    timer = setTimeout(poll, 900);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [activeRun, source]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await action(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  const matchesRange = evidence && range[0] === evidence.window[0] && range[1] === evidence.window[1];
  const options: ModelOption[] = [...models, ...(hosted?.profiles || [])];
  const selected = [first, second].filter(Boolean).map(key => options.find(model => modelKey(model) === key));
  const hostedSelected = selected.some(model => model?.provider === 'openai');
  const limits = hosted?.limits;
  const cap = Number(outputLimit);
  const cents = Math.round(Number(budget) * 100);
  const validCostInputs = Boolean(limits && Number.isInteger(cap) && cap >= limits.min_output_tokens
    && cap <= limits.max_output_tokens && /^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(budget)
    && cents >= 1 && cents <= limits.max_budget_cents);
  const profiles = selected.flatMap((model): Model[] => model?.provider === 'openai'
    ? [{ ...model, max_output_tokens: cap }]
    : model ? [{ provider: model.provider, name: model.name, digest: model.digest }] : []);
  const selection = evidence && { ...source, window: evidence.window, source_revision: evidence.source_revision,
    packet_sha256: evidence.packet_sha256, protocol_sha256: evidence.protocol_sha256, models: profiles,
    ...(hostedSelected ? { budget_cents: cents, excluded_locators: [...excluded].sort() } : {}) };
  const key = JSON.stringify(selection);
  const canQuote = matchesRange && first && first !== second && profiles.length === selected.length && profiles.length > 0
    && (!hostedSelected || validCostInputs);
  const currentQuote = quote?.selection === key ? quote.value : null;
  const canRun = canQuote && (!hostedSelected || (currentQuote?.forecast.within_budget
    && currentQuote.dispatch_ready && hosted?.dispatch_ready && approval === currentQuote.id));
  const hostedResults = run?.results.filter(result => result.profile.provider === 'openai') || [];
  const knownCost = hostedResults.reduce((total, result) => total + (result.cost_usd_micros ?? 0), 0);
  const unknownCost = hostedResults.some(result => result.cost_usd_micros == null);

  function changeRange(value: [number, number]) {
    setRange(value);
    clearQuote();
  }

  async function getQuote() {
    if (!selection || !canQuote) return;
    clearQuote();
    const value = await request<Quote>('quote', selection);
    setQuote({ value, selection: key });
  }

  async function startRun() {
    if (!selection || !canRun) return;
    const attemptKey = JSON.stringify([key, currentQuote?.id || null]);
    if (attempt.current?.key !== attemptKey) attempt.current = { key: attemptKey, id: crypto.randomUUID().replaceAll('-', '') };
    const started = await request<RunSummary>('start', { ...selection, run_id: attempt.current.id,
      ...(hostedSelected && currentQuote ? { quote_id: currentQuote.id, approved: true } : {}) });
    setHistory(previous => [started, ...previous.filter(item => item.id !== started.id)]);
    await loadRun(started.id);
    attempt.current = null;
    clearQuote();
  }

  async function loadRun(runId: string) {
    setRun(await request<Run>('status', { ...source, run_id: runId }));
  }

  return <section className="max-h-[65vh] shrink-0 overflow-auto border-b border-[var(--color-border)] p-3 text-xs space-y-3" aria-label="Session analysis">
    <div className="flex items-center justify-between">
      <h4 className="font-semibold">Analyse session</h4>
      <button className={button} disabled={busy} onClick={() => void reloadModels()}>Refresh models</button>
    </div>
    {error && <p role="alert" className="text-rose-400">{error}</p>}
    {modelError && <p role="status" className="text-amber-300">{modelError}</p>}
    <div className="flex flex-wrap gap-2 items-end">
      <label className="grid gap-1">First model<select className={input} value={first} onChange={e => {
        setFirst(e.target.value);
        if (e.target.value === second) setSecond('');
        clearQuote();
      }}>
        <option value="">Choose a model</option>
        {options.map(model => <option key={modelKey(model)} value={modelKey(model)}>{modelLabel(model)}</option>)}
      </select></label>
      <label className="grid gap-1">Compare with<select className={input} value={second} onChange={e => {
        setSecond(e.target.value);
        clearQuote();
      }}>
        <option value="">Single model</option>
        {options.filter(model => modelKey(model) !== first).map(model => <option key={modelKey(model)} value={modelKey(model)}>{modelLabel(model)}</option>)}
      </select></label>
      <form className="flex gap-2 items-end" onSubmit={event => {
        event.preventDefault();
        void perform(async () => showPreview(await request<Evidence>('preview', { ...source, window: range })));
      }}>
        <label className="grid gap-1">From record<input className={`${input} w-24`} type="number" min={1} max={evidence?.record_count} required
          value={range[0] || ''} onChange={e => changeRange([Number(e.target.value), range[1]])} /></label>
        <label className="grid gap-1">Through record<input className={`${input} w-24`} type="number" min={range[0]} max={evidence?.record_count} required
          value={range[1] || ''} onChange={e => changeRange([range[0], Number(e.target.value)])} /></label>
        <button className={button} disabled={busy}>Preview range</button>
      </form>
      {!hostedSelected && <button className={`${button} bg-cyan-700/30`} disabled={busy || !canRun} onClick={() => void perform(startRun)}>
        {second ? 'Compare models' : 'Run local analysis'}
      </button>}
    </div>
    {evidence && matchesRange && <EvidencePreview evidence={evidence} excluded={excluded} onExclude={hostedSelected ? locator => {
      setExcluded(previous => previous.includes(locator) ? previous.filter(item => item !== locator) : [...previous, locator]);
      clearQuote();
    } : undefined} />}
    {hostedSelected && limits && <section className="space-y-2 rounded border border-[var(--color-border)] p-2" aria-label="Hosted run">
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1">Run budget (USD)<input className={input} type="number" step="0.01" min="0.01" max={limits.max_budget_cents / 100}
          value={budget} onChange={event => { setBudget(event.target.value); clearQuote(); }} /></label>
        <label className="grid gap-1">Output tokens per hosted call<input className={input} type="number" step="1"
          min={limits.min_output_tokens} max={limits.max_output_tokens} value={outputLimit}
          onChange={event => { setOutputLimit(event.target.value); clearQuote(); }} /></label>
        <button className={button} disabled={busy || !canQuote} onClick={() => void perform(getQuote)}>Preview hosted cost</button>
      </div>
      {!hosted?.dispatch_ready && <p role="status" className="text-amber-300">Hosted dispatch is disabled. Cost previews are available locally.</p>}
      {currentQuote && <>
        <CostSummary forecast={currentQuote.forecast} />
        {currentQuote.forecast.warning && <p className="text-amber-300">The estimate at the output limits reaches {usd(currentQuote.forecast.warning_usd_micros)} USD.</p>}
        {!currentQuote.forecast.within_budget && <p role="alert" className="text-rose-400">Over budget. Reduce the range, number of hosted calls, or output limit, or adjust the budget.</p>}
        <details key={currentQuote.id} open className="rounded border border-[var(--color-border)] p-2">
          <summary className="cursor-pointer">Excerpts to send to OpenAI · {currentQuote.packet.length}</summary>
          <p className="text-amber-300">Excerpt text may contain paths or secrets. Exclude sensitive excerpts before approving.</p>
          {currentQuote.packet.map(event => <blockquote key={event.locator} className="my-2 border-l border-[var(--color-border)] pl-2">
            <p className="font-mono text-[var(--color-text-muted)]">{event.locator} · {event.role} · {event.kind}{event.truncated ? ' · shortened' : ''}</p>
            <p className="whitespace-pre-wrap break-words">{event.text}</p>
          </blockquote>)}
        </details>
        <label className="flex gap-2 items-start"><input type="checkbox" checked={approval === currentQuote.id}
          disabled={busy || !currentQuote.dispatch_ready || !hosted?.dispatch_ready || !currentQuote.forecast.within_budget}
          onChange={event => setApproval(event.target.checked ? currentQuote.id : '')} />
          Approve these excerpts and the run budget for {currentQuote.forecast.destination}.
        </label>
        <button className={`${button} bg-cyan-700/30`} disabled={busy || !canRun} onClick={() => void perform(startRun)}>
          {second ? 'Run comparison' : 'Run hosted analysis'}
        </button>
      </>}
    </section>}
    {history.length > 0 && <label className="grid gap-1">Previous runs<select className={input} value={run?.id || ''} disabled={busy}
      onChange={event => {
        const runId = event.target.value;
        if (runId) void perform(() => loadRun(runId));
        else setRun(null);
      }}>
      <option value="">Choose a saved run</option>
      {history.map(item => <option value={item.id} key={item.id}>
        {new Date(item.created).toLocaleString()} · {item.models.map(modelLabel).join(' / ')} · {item.state}
      </option>)}
    </select></label>}
    {run && <div className="space-y-2">
      <div className="flex items-center justify-between">
        <p role="status" className="capitalize">{run.state}</p>
        <button className={button} disabled={busy || active(run.state)} onClick={() => {
          if (!window.confirm('Remove this locally saved analysis and its assessments?')) return;
          void perform(async () => {
            await request('delete', { ...source, run_id: run.id });
            setHistory(previous => previous.filter(item => item.id !== run.id));
            setRun(null);
          });
        }}>Remove saved run</button>
      </div>
      {run.forecast && <CostSummary forecast={run.forecast} />}
      {run.forecast && !active(run.state) && <p className="font-semibold">
        {unknownCost ? `Known hosted cost · ${usd(knownCost)} USD · some charges unconfirmed` : `Total hosted cost · ${usd(knownCost)} USD`}
      </p>}
      <EvidencePreview evidence={run.evidence} />
      <div className="grid grid-cols-1 gap-2 lg:grid-cols-[repeat(auto-fit,minmax(250px,1fr))]">
        {run.models.map((model, modelIndex) => {
          const result = run.results[modelIndex];
          const tokensIn = result?.usage?.input_tokens ?? result?.usage?.prompt_eval_count;
          const tokensOut = result?.usage?.output_tokens ?? result?.usage?.eval_count;
          const status = result?.status === 'dispatching' && run.state === 'interrupted' ? 'Interrupted' : result?.status;
          return <div key={modelKey(model)} className="min-w-0 space-y-2 rounded bg-[var(--color-bg-secondary)] p-2">
            <h5 className="font-semibold">{modelLabel(model)}</h5>
            <p className="capitalize">{status || (run.state === 'interrupted' ? 'Interrupted' : 'Pending')}
              {result?.elapsed_ms != null && ` · ${(result.elapsed_ms / 1000).toFixed(1)} s`}
              {tokensIn != null && ` · ${tokensIn} input tokens`}
              {tokensOut != null && ` · ${tokensOut} output tokens`}
            </p>
            {model.provider === 'openai' && result && result.status !== 'dispatching' && <p>
              {result.cost_usd_micros == null ? 'OpenAI cost unknown' : `OpenAI cost · ${usd(result.cost_usd_micros)} USD`}
              {result.usage?.reasoning_tokens != null && ` · ${result.usage.reasoning_tokens} reasoning tokens included`}
            </p>}
            {status === 'Interrupted' && result?.status === 'dispatching' && <p className="text-amber-300">OpenAI cost unknown. This call may have been charged.</p>}
            {result?.provider_request_id && <p className="break-all text-[var(--color-text-muted)]">OpenAI request · {result.provider_request_id}</p>}
            {result?.reason && <p className="text-amber-300">{result.reason}</p>}
            {result?.abstention && result.status === 'abstained' && <p>{result.abstention}</p>}
            {result?.findings?.map((finding, findingIndex) => <FindingReview key={`${run.id}:${findingIndex}`} finding={finding} enabled={!active(run.state)}
              saved={run.reviews[`${modelIndex}:${findingIndex}`]} onSave={async assessment => {
                setError('');
                try {
                  const updated = await request<Run>('review', { ...source, run_id: run.id, model_index: modelIndex,
                    finding_index: findingIndex, ...assessment });
                  setRun(current => current?.id === updated.id ? { ...current, reviews: updated.reviews } : current);
                } catch (failure) { setError((failure as Error).message); }
              }} />)}
          </div>;
        })}
      </div>
    </div>}
  </section>;
}
