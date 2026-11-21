---
title: Session browsing corrections
type: prd
id: VAUM-SBX-001
date: 2026-11-16
status: implemented
execution_approved: true
---

# Session browsing corrections

Gregory authorised correction of all investigated issues on 2026-11-16: “lets fix all of these issues please”. This bounded increment implements that request; it does not qualify additional providers for knowledge creation or complete export.

## Problem and scope

The filter bar exposes only Codex. Duplicate Claude IDs across source paths cause React row-key collisions and wrong retained rows after filtering: the actual failing screen had no matching Claude API entries. Search also matches project paths, so provider-name search needs explicit semantics. Cursor's Node SQLite binary cannot open with the running runtime, errors are hidden, and native global conversations are omitted. Kilo CLI and Claude Desktop/Cowork stores are omitted.

## Tourist map

Configured native stores → read-only browsing adapters → stable source/session identities → shared JSON boundary → provider filters, source-labelled rows and paged details.

Keep the existing qualified Codex lifecycle separate. Use Python's existing SQLite support instead of the broken Node binding for Cursor. Preserve existing extension/CLI browsing and do not modify source databases or transcripts.

## Requirements and acceptance

1. All six provider filters are visible. A query consisting of a known provider name/alias selects that provider exactly; ordinary queries still search project/title/id. Every row names its provider/source.
2. Per-source unavailable, error and partial outcomes are visible. One failed source does not discard working providers. An import is not proof that a database can be opened.
3. Cursor global composer identity and ordered bubble references produce separate sessions and faithful text details; missing bodies are explicit. Legacy workspace history remains available where supported.
4. Kilo CLI main/RC databases use distinct store-scoped identity and deterministic session/message/part ordering; existing extension tasks remain available.
5. Claude Desktop metadata is joined to available CLI transcripts without duplicating the same CLI session; Cowork audit transcripts are discovered separately. Missing transcript bodies are labelled metadata-only. Never read credentials/configuration as conversations.
6. New readers use read-only connections, parameterised selectors and configured roots. Client input cannot select an arbitrary source path. Unsupported structures remain visible as diagnostics; these sources remain unqualified for full export/distillation.
7. Tests cover cross-provider keyword collisions, duplicate native IDs in distinct stores, missing/corrupt stores, message ordering, missing Cursor bubbles, Desktop metadata-only entries and Cowork messages. Run type checks, existing regression suites and live read-only count/detail checks; refresh the local served application where possible.

## Sequence

1. Reproduce search/filter failures and inspect actual storage schemas.
2. Implement bounded read-only adapters and source diagnostics with synthetic fixtures.
3. Wire listing/detail operations, filters and visible source identity.
4. Validate and record observed counts, limitations and runtime/build state.

## Constraints

No WSL access, source-store mutations, global harness changes, cloud calls or production publication. Keep current unrelated WIP intact. Do not reinterpret unqualified browsing as trusted knowledge. Unsupported remote/cloud-only data remains explicitly unavailable.

## Completion

Implemented and activated on the local server at port 7001 after Gregory's explicit restart approval. 127 Python tests, 23 Node tests, TypeScript and the production build passed. Live counts: 323 Claude, 127 Codex, 247 Cursor, 9 Gemini, 202 Kilo, 2 Copilot; zero duplicate row keys. See [evidence and limits](../vault/01_Journal/Reviews/2026-11-16%20-%20Session%20Browsing%20Fix%20Evidence.md).
