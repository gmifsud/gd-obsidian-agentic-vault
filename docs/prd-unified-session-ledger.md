---
title: Unified session ledger
type: prd
date: 2026-12-24
status: proposed
execution_approved: false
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

## References and approval

- Sampling and evidence conventions are in the [automated session discovery PRD](prd-automated-session-discovery.md) and the [Cursor adapter design](design-cursor-session-adapter-2026-12-10.md).
- Claude Platform telemetry: [overview](https://platform.claude.com/docs/en/manage-claude/opentelemetry), [API setup](https://platform.claude.com/docs/en/manage-claude/opentelemetry/api) and [span reference](https://platform.claude.com/docs/en/api/opentelemetry/spans).
- Claude Code telemetry: [monitoring usage](https://code.claude.com/docs/en/monitoring-usage). It is not required by any slice here.

Gregory's explicit sign-off on slice 1 is the gate for execution code.
