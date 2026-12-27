---
title: Unified session ledger
type: prd
date: 2026-12-24
status: slices-1-to-4-implemented
execution_approved: true
approved_date: 2026-12-24
approved_scope: slices 1 to 4
baseline: b6185b935c2578d037432ce8fc39b6faa4df5150
tags: [vaum, sessions, usage, opentelemetry]
---

# Unified session ledger

## Problem and outcome

Gregory dispatches agent work through several harnesses and has to remember which harness holds which session. Spend is split the same way: some calls draw on the monthly 200 USD Anthropic API credit, some go through a harness gateway, and some run on subscriptions.

The outcome is one place in Vau-M that lists every session from every harness with its provider, model, tokens and cost, plus a monthly reconciliation of the Anthropic credit. Sessions stay in their harness stores, as decided in review 8.10. The Vault holds catalogue notes and a ledger.

## Findings on 2026-12-24

A read-only inspection of the local stores recorded key names and counts only. No credential file was opened.

| Harness | Local store | Anthropic request ID stored | Read by the Engine today |
| --- | --- | --- | --- |
| Claude Code | JSONL per session under the Claude projects folder | Yes, as `requestId` | Yes |
| Claudian | Claude Code format, under the Knowledge vault project | Yes, in 5 of 8 sessions | Yes, as Claude Code |
| Kilo | `kilo.db` (SQLite) | No. One appears inside a failed call's error headers | Browsing only |
| opencode | `opencode.db` (SQLite), tables `session_v2` and `session_message` | No | No |
| Obsidian Copilot | Lands in `opencode.db` as provider `copilot-plus`. The vault folder holds two markdown conversations | No | Markdown files only |
| Pi | One JSONL session | No. It holds an OpenAI `responseId` | No |
| Amp | No thread files on disk | Not applicable | No |

- **Provider mix.** In `opencode.db`, records naming a provider count roughly `kilo` 14,900, `copilot-plus` 5,200, `opencode` 4,500, `ollama` 450, `anthropic` 250 and `openai` 170. In `kilo.db` they count `kilo` 4,400 and `anthropic` 39. These are matches on provider fields and indicate proportion, not call counts.
- **What Anthropic can see.** Only calls sent directly to Anthropic spend the credit and can appear in Claude Platform telemetry. Gateway calls never do, even when the model is Claude.
- **Join keys.** Claude Platform spans carry `anthropic.request.id` and `anthropic.workspace.id`. They carry no API key ID and no harness session ID. Kilo and opencode record provider, model, start and end time, cost and four token counts on each assistant message.
- **Amp.** Gregory reports that Amp drives his Claude Code and Codex subscriptions. Its sessions are expected in those two stores, and its traffic is outside the credit. Whether such a session can be recognised as dispatched by Amp is unverified.

## Tourist map

```mermaid
flowchart LR
    A[Harness stores] --> B[Source adapters]
    B --> C[Sessions page and catalogue notes]
    C --> D[Local usage fields]
    E[Anthropic usage and spans] --> F[Local landing file]
    F --> G[Credit reconciliation]
    D --> G
```

The Engine owns source reading, the landing file and the reconciliation. Gregory owns Console administration, the data boundary and sign-off.

## Sequence and scope

| Slice | Deliverable | Depends on | Acceptance evidence |
| --- | --- | --- | --- |
| 1. opencode source | Add opencode to session browsing. Then add a sampling adapter that follows the Cursor adapter: one read transaction and a revision derived from the content read. | Nothing | Every `session_v2` session is listed with provider and model. The same bytes give the same event order and locators. An unreadable store raises and stays in the denominator. |
| 2. Pi source | Add a JSONL adapter on the existing archive pattern. | Nothing | The Pi session lists and replays. Stability is proven by an unchanged file stat. |
| 3. Amp origin check | Investigate whether a Claude Code or Codex session shows that Amp dispatched it. Write code only if a reliable marker exists. | Nothing | A recorded answer with the evidence examined. If there is no marker, the catalogue says the origin is unknown. |
| 4. Local usage fields | Record provider, model, tokens and cost on each catalogue note in `35_Sessions/`. | 1 and 2 | A note shows what a session cost and through which provider. A store that does not record cost reports it as unknown. |
| 5. Anthropic reconciliation | Pull the monthly total from the Usage and Cost API. Then receive metadata-only spans, land them locally and join them to sessions. | 4 and the Console setup | Direct Anthropic spend per harness is compared with the Console figure. Unmatched calls and sessions with missing spans are listed. |

Slices 1 to 4 use no telemetry and send nothing off the machine. Slice 5 is the only one that involves the Console.

The first approval requested covers slice 1. Each later slice needs its own sign-off, and slice 5 also needs the decisions below.

## Evidence and evaluation

- **Determinism.** Every adapter meets the contract at the top of `backend/sampling_sources.py`: a metadata-only frame, record positions 1 to N, stable locators and a stability proof.
- **Shared database.** `opencode.db` is live and holds every session, so a file stat cannot prove stability. The revision must come from the rows read inside one transaction.
- **Landing file for spans.** Span delivery is best effort and at least once. The Engine removes duplicates by trace ID and span ID, orders by start time and writes JSONL to the ignored cache. Reconciliation reads that file and never the stream.
- **Join strength.** A match by request ID is exact. A match by workspace, model, time window and token counts is reported as weaker. An unmatched ledger row is a call the Vault never catalogued, and it stays visible.
- **Totals.** The credit total comes from the Usage and Cost API, because spans can be lost. Spans supply the breakdown by session.
- **Data boundaries.** Slice 5 uses the metadata-only content mode, so identifiers, model, timing and token counts leave Anthropic for the chosen endpoint, and prompts and responses do not. Full content for any workspace is a separate decision.

## Decisions for slice 5

1. **Workspaces.** Create one Console workspace and key per harness that calls Anthropic directly. The workspace ID is the only harness label a span carries.
2. **Endpoint.** Claude Platform delivers spans only to a public HTTPS hostname on port 443, so a collector on this machine cannot receive them directly. Choose a hosted collector or an observability provider.
3. **Calls with no local transcript.** Playground and ad hoc script calls will appear in the ledger without content. Decide whether to accept that or to enable full content for one workspace.

## Working rules

- One slice per branch and per session. The staged Cursor adapter and session sampling work on `main` is committed or parked before slice 1 starts.
- Each slice is built test first, then checked with `pytest` and `validate`.
- This document is extended as each slice is approved and completed.

## Slice 1 result

Implemented on branch `feat/opencode-source` on 2026-12-24.

- **Reader.** `backend/opencode_store.py` lists `session_v2` and reads `session_message` in `seq` order. The `model-switched` and `agent-switched` records are editor state and take no record position.
- **Browsing.** The store is configured by `OPENCODE_DB`. The Sessions page lists opencode sessions with model provider and model, and a search for a model provider filters on it.
- **Sampling.** `OpencodeAdapter` reads inside one transaction and derives the revision from the transcript records read. opencode is an optional stratum.
- **Run against the live store.** All 321 sessions are listed, and 239 carry a model. Only 37 hold transcript records. The other 284 hold switch markers or nothing, are listed as metadata only and are counted as frame exclusions. All 37 collect with a repeatable revision.
- **Tests.** Nine new backend tests and one new frontend test pass. The 29 backend failures and one frontend failure present at the baseline are unchanged. They report that `vault/` does not exist.

## Slice 2 result

Implemented on 2026-12-24 in the same working tree as slice 1.

- **Reader.** `backend/pi_store.py` parses one JSONL file per session. Every line is a record position. Tool calls are paired with their result or error by call ID.
- **Browsing and sampling.** The folder is configured by `PI_SESSIONS_PATH`. `PiAdapter` uses the archive pattern, so an unchanged file stat proves stability. Pi is an optional stratum.
- **Run against the live store.** The one Pi session lists with its model, replays as 92 events from 64 records with no diagnostics, and pairs all 30 tool calls. Its model provider is `openai-codex`, so it spent no Anthropic credit.
- **Tests.** Six new backend tests pass. The baseline failures are unchanged.

## Slice 3 result

Investigated on 2026-12-24. No code was written.

- **Evidence examined.** Amp's local runner file, its log message names, the launch fields in every Claude Code transcript, and the `originator` field in every Codex rollout.
- **Finding.** Amp does not leave sessions in the Claude Code or Codex stores. Its runner file names five threads in four working directories. None of those directories has a Claude Code project folder. Two have one Codex rollout each, and every Codex originator on this machine is `Codex Desktop`, `zed` or `wu`. Claude Code launch values are `claude-desktop`, `sdk-ts`, `cli` and `sdk-cli`.
- **Consequence.** Amp threads live on Amp's servers. From disk the Vault can know only a thread ID and its working directory. No origin marker exists, so Amp sessions stay outside the catalogue unless Amp offers an export.

## Slice 4 result

Implemented on branch `feat/session-usage-fields` on 2026-12-24.

- **Record.** `SessionRecord` carries `model_provider`, `cost_usd` and four token counts. A value of `None` means the harness store did not record it.
- **Sources.** opencode and Pi are catalogue providers. opencode totals are the running totals opencode stores per session. Pi totals are summed over assistant messages. Both list every model provider that served the session. Each record key equals the Sessions page identity.
- **Notes.** A catalogue note in `35_Sessions/` records the fields in frontmatter and shows them in the body. Unknown usage is `null` in frontmatter and "unknown" in the body. A refresh adds the fields to an existing note and keeps the authored text.
- **Other harnesses.** Claude Code, Codex, Cursor, Gemini, Kilo and Copilot notes report usage as unknown. Reading tokens from those stores is not part of this slice.
- **Read-only run against the live stores.** 336 records, all matching the Sessions page. opencode records 64.98 USD for seven sessions served directly by Anthropic and 34.36 USD for 106 served by the Kilo gateway. The figures are opencode's own estimates over all stored history. They are not Anthropic's billed amounts.
- **The 64.98 USD is a real charge.** All 64.98 USD came from one session (15 December 2026); the other six had a recorded cost of 0. All 39 of its assistant records were `anthropic / claude-fable-5-2`. The catalogue first showed `gpt-6.2-sol`, which was the session's last selected model and served nothing; fixed in `f01c13a`. Gregory confirmed on 2026-12-27 that the session was charged to the API credit, so opencode's `anthropic` provider uses an API key and its costs count against the credit.
- **Rerun on 2026-12-27.** Nine opencode sessions are now served by Anthropic, totalling 92.46 USD. One of them, 8.32 USD, also used the Kilo gateway. The session totals cannot divide that cost between Anthropic and Kilo; the per-record `cost` in each assistant record could.
- **Cost by provider (2026-12-27).** opencode and Pi records carry `cost_by_provider`, summed over the assistant records that recorded a cost. A catalogue note shows it as one string, for example `anthropic 7.590346, kilo 0.726508`, because owned frontmatter fields must stay scalar to be refreshable. opencode's Anthropic credit spend is 91.73 USD; the mixed session splits into 7.59 USD Anthropic and 0.73 USD Kilo. Per-record sums equal the session totals to the cent (147.38 USD over all providers).
- **Billing accounts (2026-12-27).** Gregory has three API accounts: Anthropic (200 USD monthly credit), OpenAI and Kilo. Kilo routes `anthropic/*` models through the Anthropic key and `openai/*` through the OpenAI key, so the provider alone does not name the bill. `backend/billing.py` assigns each cost line (UTC month, provider, model, cost) to `anthropic-key`, `openai-key`, `kilo-credits` or `unknown`; `kilo-auto/*` and unconfirmed providers such as `openai-codex` are `unknown`. Records and notes carry `cost_by_account`. `vault_manager.py spend [--month YYYY-MM] [--json]` sums opencode, Pi, Kilo CLI and Kilo CLI RC by month and account. December 2026 to date: `anthropic-key` 91.73 USD, all from opencode; Kilo CLI recorded no December cost. `unknown` totals 56.34 USD over August to November, mostly `kilo-auto/*` in October, and cannot be attributed locally.
- **Not covered.** The Kilo Code VS Code extension store (task folders, last used 18 November 2026) records cost per request but no model ID, only `inferenceProvider`, so it is not in `spend`. Kilo CLI sessions are not catalogue sources; the catalogue's `kilocode` provider reads the extension store. Claude Code and Claudian usage is still unread.
- **Empty sessions.** Gregory decided on 2026-12-24 that a session with no conversation gets no note. The catalogue counts such sessions as `empty_count`.
- **Catalogue runs.** The catalogue has run against the pilot Vault `VauM/`; the latest run, after the model fix, updated nine notes.
- **Tests.** Eight new backend tests pass. The baseline failures are unchanged.

## References and approval

- Sampling and evidence conventions are in the [automated session discovery PRD](prd-automated-session-discovery.md) and the [Cursor adapter design](design-cursor-session-adapter-2026-12-10.md).
- Claude Platform telemetry: [overview](https://platform.claude.com/docs/en/manage-claude/opentelemetry), [API setup](https://platform.claude.com/docs/en/manage-claude/opentelemetry/api) and [span reference](https://platform.claude.com/docs/en/api/opentelemetry/spans).
- Claude Code telemetry: [monitoring usage](https://code.claude.com/docs/en/monitoring-usage). It is not required by any slice here.

Gregory signed off slices 1 to 4 on 2026-12-24. Slice 5 needs its own sign-off and the decisions above.
