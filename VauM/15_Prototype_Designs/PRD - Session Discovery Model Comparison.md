---
title: Session Discovery Model Comparison
type: prd
owner: Gregory Mifsud
date: 2026-11-23
version: "0.3"
updated: 2026-11-24
status: local_slice_implemented
execution_approved: true
approved_date: 2026-11-23
execution_scope: local-analysis-and-comparison
hosted_execution_approved: false
hosted_build_approved_date: 2026-11-24
hosted_adapter_status: offline_verified
baseline: ef59659e3f48d7f40dc20d5172bfab97d29cc74c
scope: discovery-stage-2
tags: [prd, vaum, session-discovery, model-evaluation]
---

# Session Discovery Model Comparison

## Problem and outcome

Today, comparing models against session evidence requires a developer to choose record ranges, build a replay manifest and run Python from PowerShell. Gregory should be able to do the same work from Session Explorer, with controls for the model, reasoning effort and evidence shared. The comparison must make it easy to see which model understood an important turn, why its claim is supported or disputed, and whether it is worth reviewing for future use.

The initial use cases are identifying evidence of a skill or specification affecting a decision, and finding points where the agent should continue, recheck, or hand off. A finding can describe an observed association or a plausible explanation. Causal claims about time, quality, or skill effectiveness require stronger outcome evidence. The parent [automated discovery PRD](../../docs/prd-automated-session-discovery.md) defines the broader cross-project learning loop.

## Current path

| Surface | What happens today |
| --- | --- |
| Session Explorer | The selected session is loaded through the session API. Codex has an evidence-qualified path, while some other formats only return browsing data without stable evidence references. The source provider filter says where the conversation came from. [Session route](../../frontend/sessions.js#L620) |
| Distill to Vault | The form assembles a candidate from operator-entered claims and references. The API submits it to the Engine for source and evidence validation, saves a draft and exposes exact-revision human review. The form currently requires qualified complete Codex evidence. [Draft form](../../frontend/src/pages/KnowledgeDraft.tsx#L9) · [Distill endpoint](../../frontend/server.js#L451) · [Engine dispatch](../../backend/lifecycle_service.py#L70) |
| Offline discovery | A manifest pins native session ID, source fingerprint and selected record ranges. The Engine replays those ranges into a bounded, ordered packet and asks a model to propose findings and select locators. The Engine copies the cited excerpts and validates the response. Manifests and results live in the ignored discovery cache. [Replay](../../backend/session_replay.py#L178) · [Comparison](../../backend/session_discovery.py#L233) |
| Model selection today | `--model` picks an installed Ollama model for the two extractor runs. `--challenge-model` can add a different installed local model family. Both use loopback Ollama. The held-out run used `qwen3:4b` in both arms. [Ollama transport](../../backend/session_discovery.py#L167) · [CLI options](../../backend/session_discovery.py#L300) |

```powershell
$manifest = 'backend/runtime-cache/session-discovery/held-out-2026-11-23-manifest.json'
.\backend\venv\Scripts\python.exe -B -X utf8 backend/session_discovery.py $manifest --model qwen3:4b --report example-qwen-comparison.json
```

The CLI rejects source fingerprints that have changed. That happened during the held-out run, so the design approval control was replayed separately using a copy that matched its frozen fingerprint. Both Qwen arms scored 0/2 qualifying findings on the four held-out episodes. The check-assisted run also mistook a design approval for a later reversal. [[2026-11-23 - Session Discovery Held-out Evaluation]]

## Session Explorer workflow

1. Open a supported session and choose **Analyse** beside **Distill to Vault**. The panel shows an initial bounded range, offers range selection from the ordered conversation, and reports what it includes and omits. The Engine generates the replay input from the session selection.
2. Choose **Run one model** or **Compare two models**. Each selector shows provider, model, local or hosted execution, availability and reasoning effort where supported. A Claude Code or Codex session can be analysed by either Ollama or OpenAI. For example, select **Ollama · qwen3:4b** and **OpenAI · GPT‑6.2 Sol · xhigh** for the same packet. Each selection runs once with the same versioned evidence and checks policy. Comparing Sol at both `high` and `xhigh` measures the effect of the effort setting within one model.
3. Preview the exact excerpts, source order and any omissions. The hosted confirmation shows the number of hosted calls, the cost forecast, the estimate at the output limit and the run budget alongside the destination, model and evidence. Both models receive the same approved packet in a mixed comparison. A change to evidence, destination, model, effort, output limit, rates or budget requires a fresh confirmation. Local runs can start without hosted approval.
4. Run in the background and reopen the results from the session. Each model shows findings, evidence links, abstention or failure, elapsed time, token usage and a usage-based cost where available. The reviewer can mark a claim supported, partial, misleading or duplicate and record why. Claims under review are private analysis results. Vault drafts and publication use the existing exact-revision review process when promoted in a later stage.

## Tourist map

```mermaid
flowchart LR
    A["Session Explorer: choose episode and model"] --> B["Engine: resolve and freeze evidence"]
    B --> C["Preview evidence and estimated spend"]
    C --> D["Engine background worker"]
    D --> E["Ollama: local model"]
    D --> F["OpenAI: GPT-6.2 Sol"]
    E --> G["Validate citations and save run results"]
    F --> G
    G --> H["Compare findings and review evidence"]
    H -.-> I["Future reviewed note and decision brief"]
```

## Components and contracts

| Component | Proposed implementation |
| --- | --- |
| Session source resolver | The Engine looks up an opaque source key through configured session stores. It verifies the source revision and uses stable ordered locators and native call/result links where available. The browser sends an identity and range selection. The CLI manifest accepts local paths today, so it cannot be used as an app request body. Require explicit capability qualification per source format, since browsing support and discovery support differ. |
| Evidence packet | Reuse replay ordering and bounds. Store an immutable record of included locators, truncation, omitted ranges, source revision and packet hash. Compute the final hash after any excerpt exclusions or redactions. Keep the prompt version, output schema, deterministic signals policy and evaluation labels separate. Labels and peer-model results are absent from model requests. Offer the same packet and semantic prompt to both models in a comparison. |
| Provider adapters | A small Python interface accepts a bounded evidence packet and selected profile, returning a structured response or a typed outcome with usage. Reuse loopback Ollama and its installed-model checks. Add one OpenAI Responses adapter for `gpt-6.2-sol` with explicit reasoning effort and structured output. Keep each adapter's settings, model fingerprint or returned ID, and request hash in the receipt. Hosted model pins are recorded where supported, so reproducibility refers to evidence and settings, with output judged across runs. [GPT‑6.2 Sol and supported effort levels](https://developers.openai.com/api/docs/models) · [Responses structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) |
| Hosted run cost | A server-side price entry specifies model, processing tier, currency, rates and verification date. The Engine estimates the final request locally, applies the hosted call and output limits, and records forecast and reported usage on the existing run receipt. The UI reads those amounts from the Engine. |
| Local job store and worker | Use a private SQLite database in the ignored Engine runtime cache, scoped to the configured vault, with run, model result and review records. The app's local background worker runs one provider request at a time initially. The API creates jobs and reads status quickly, so it avoids the existing 60-second Engine request timeout. The interface can poll progress. Store the frozen packet and validated evidence locally with a clear retention and deletion control. |
| UI and review | Add an Analyse panel to the existing session detail screen. Group by episode and display candidate findings and source links side by side. Preserve dissent, usable partial results and separate outcomes for abstained, unavailable, failed, and interrupted. A later promotion may prefill the Distill form only after evidence IDs and the source revision can be validated using its existing contract. |

### Execution and data boundaries

- Serve model profiles from trusted server configuration. The browser chooses an allowed profile ID and effort. Endpoints, credentials, provider tools, and command arguments never come from the browser. The model reads recorded data with no attached tools, repository access or continued chat state. Keep provider credentials in the server-side environment and omit raw prompts and credential values from ordinary logs.
- The current server binds to `0.0.0.0`. Protect the discovery routes before exposing run controls or cached evidence. Use loopback binding with request-origin checks for the single-user deployment, or an authenticated operator boundary for shared access. Verify a foreign origin or caller cannot trigger or read a run. Enforce hosted approval again at dispatch. [Server binding](../../frontend/server.js#L522)
- Hosted dispatch uses the approved packet, destination and settings, recorded against the run. Show exact outgoing evidence, exclude local source paths and source identifiers that the model does not need, and let the operator remove excerpts. Avoid automatic cloud routing, provider failover and unbounded output. Use foreground Responses calls with `store: false`. Provider retention still depends on the API project's data controls. [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- Duplicate start requests resolve to the same run. Save each model outcome independently. A restart after a request may have been sent leaves that attempt visibly interrupted or uncertain, with no automatic hosted replay. An explicit retry records a new attempt and applies the same approval checks. A failed model never erases the other model's result.
- Use the Responses API for the hosted pilot because it gives the app a direct structured-inference contract and explicit usage reports. Codex CLI availability was verified locally and its catalogue advertises Sol at `xhigh`. The CLI is a possible later adapter if using the existing Codex account is a product requirement. It would need separate qualification for isolation and reproducible context. API project access and billing are separate from the local Codex sign-in. No account access or live inference has been verified for this feature.

## Hosted run cost preflight

The cost unit is one hosted model call on one evidence packet. A Qwen-versus-Sol comparison incurs one hosted call. Comparing Sol at `high` and `xhigh` incurs two. For a later batch, multiply by the number of episode packets actually sent and sum the per-call forecasts. Ollama has zero OpenAI API cost. Local compute, taxes and currency conversion fall outside this forecast.

For the global short-context Standard rate, GPT‑6.2 Sol is **US$2 per million uncached input tokens** and **US$10 per million output tokens** as verified on 2026-11-24. Output includes reasoning tokens as well as the visible answer. Use the rates for the configured endpoint and tier. Plan the pilot with explicit cache mode and zero breakpoints. Verify support on the synthetic request so the estimate can use ordinary input rates without assuming cache hits or paying for cache writes. [Sol pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [API pricing tiers](https://developers.openai.com/api/docs/pricing) · [Reasoning token accounting](https://developers.openai.com/api/docs/guides/reasoning#controlling-costs) · [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

| Planning scenario | Estimated input | Assumed billed output | One hosted call | 100 comparable calls |
| --- | ---: | ---: | ---: | ---: |
| Short episode | 2,000 | 2,000–4,000 | $0.024–$0.044 | $2.40–$4.40 |
| Standard analysis packet | 4,000 | 3,000–8,000 | $0.038–$0.088 | $3.80–$8.80 |
| Larger or reasoning-heavy episode | 8,000 | 8,000–16,000 | $0.096–$0.176 | $9.60–$17.60 |

These are planning scenarios. The four local holdout runs reported 1,647–3,155 prompt tokens with Qwen and checks, which gives an initial sense of packet size. Sol's tokenizer and reasoning usage need their own measurement. The 100-call column shows scale for later batches.

1. **Forecast locally.** Estimate tokens on the final outgoing excerpts, instructions, signals and schema, with a margin for endpoint overhead. Use a model-compatible local tokenizer when available. For the higher input estimate, use the UTF-8 size of the assembled text with an overhead allowance when token counts are unavailable. Show a range using provisional billed-output assumptions by model and effort, bounded by the configured output limit. Calculate a separate estimate at `max_output_tokens` using the high input estimate. For example, 4,000 estimated input tokens and a 12,000-token output limit put one Sol call at about **$0.128** if it uses the full output allowance. The output limit is enforced by the API. The dollar amount remains an estimate because local token counts and provider billing may differ.
2. **Warn and enforce the planned budget.** Proposed defaults are a prominent warning when the estimate at the output limit reaches **$0.10**, and a **$0.20 total run budget**. The operator can adjust the budget before approval. Sum all hosted calls and block dispatch when their combined estimate at the limits exceeds the approved budget. Two calls at the example limits total **$0.256**. Offer a shorter range, fewer hosted calls or a lower output limit. Recheck the approved packet, per-call profiles, limits, pricing version and budget before sending. When usage is available, use it for the completed calls and budget the remaining calls at their limits. The cost preview makes no network calls or outbound token-count requests.
3. **Reconcile after the run.** Save the forecast, pricing version, provider request ID and reported input, total output and reasoning counts. Calculate the usage-based cost and show it beside the forecast. Record billable usage for incomplete or invalid responses when reported. If a request may have been charged and usage is unavailable, show cost as unknown and pause further hosted calls that depend on the remaining budget. An explicit retry is a new chargeable attempt with its own preview and approval.
4. **Calibrate before scaling.** After a separately approved synthetic call, compare the estimated input and output with reported usage on approved real episodes. Record how often runs reach the output limit, the forecast error and cost per accepted finding. Compare `high` and `xhigh` before adopting an effort as the default for day-to-day sessions.

## Build and verification plan

| Increment | Deliverable and exit evidence |
| --- | --- |
| 1. Freeze and replay from the app | Resolve Claude Code from a real Session Explorer selection and reproduce the offline packet for the same windows. Qualify Codex before the first app rollout so the current primary workflow is covered. Test stale and ambiguous identity, changed source revision, omitted evidence, and unsupported source formats. Local-only proof with fixtures and the existing held-out cases. |
| 2. Run and compare | The local app slice uses the existing receipts, status and model comparison contract. Add the hosted adapter and cost preview behind a disabled-by-default setting. Prove local preflight makes zero hosted calls. Test missing rates, invalidated approvals, the sum of two hosted calls, budget rejection, output-limit exhaustion with usage, and uncertain dispatch. Confirm Sol `xhigh`, pricing assumptions, response shape, no-tools execution and reported usage with one separately authorised synthetic run before any project evidence is eligible. |
| 3. Evaluate usefulness | After scope approval, replay agreed evidence from the same packets blind to model and labels. Use the existing cases for regression and a fresh positive/control set from separate task lineages. Include scope correction, source-backed diagnostic revision, explicit skill/specification changes and ordinary approvals. Check correct chronology, whether evidence supports the interpretation, meaningful recall, false alerts on controls, appropriate abstention, reviewer minutes per accepted finding, latency and usage or cost. Review quality and cost before promoting hosted use beyond the pilot. |
| 4. Expand after evidence | Add a capped multi-session batch from an explicit selection, reusing the same per-episode receipts and approvals. Qualify additional native formats individually. Later, test whether a reviewed finding changes a concrete decision in a fresh task. Keep broader scheduling, automatic model routing, learned ranking and multi-source publication under the parent PRD's separate gates. |

Accept the first app slice when Gregory can pick a supported session in Session Explorer, run one local model, reopen its result, and verify each citation in the selected episode. Accept the two-model slice when the app displays independent outcomes for an identical packet, retains partial results across a failure, and proves hosted dispatch happens only for the approved payload. Recommend a default model or effort when it yields more human-accepted findings on fresh cases at comparable false-alert rates, with review time and cost recorded.

**Local slice approved on 2026-11-23.** [[2026-11-23 - Session Analysis Implementation]] records the verification. Gregory approved the hosted adapter and cost preflight build on 2026-11-24. [[2026-11-24 - Hosted Session Analysis Preflight]] records the offline verification. The next gate is approval for one synthetic API call and its budget. Any proprietary excerpt submission requires separate approval. Review-to-vault promotion and downstream retrieval remain in the parent PRD's Stage 3.
