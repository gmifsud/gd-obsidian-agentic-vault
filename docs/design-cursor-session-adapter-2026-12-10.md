---
title: Cursor agent-blob reader and sampling source adapters
type: design
date: 2026-12-10
status: implemented-unverified
execution_approved: true
approved_date: 2026-12-10
baseline: b6185b9
tags: [vaum, sessions, cursor, sampling]
---

# Cursor agent-blob reader and sampling source adapters

Brainstormed with Gregory on 2026-12-09/10. Every section below was confirmed with him. He authorised implementation on 2026-12-10. Two rules were revised during implementation based on new evidence; see [Implementation revisions](#implementation-revisions).

## Problem

1. **More harnesses.** Only six providers are catalogued. GitHub Copilot, Junie, opencode and Antigravity have local stores on this machine that the Engine does not read. Today's `copilot` provider means *Obsidian Copilot*, not GitHub Copilot.
2. **Sessions without value.** Qualification is decided per provider (`provider == 'codex'`), not per transcript. Cursor shows *nothing* for every conversation since about October 2026. The cause is a storage format change, not encryption.

Agreed scope for this increment: a mix of tiers, starting with Cursor. New-format Cursor conversations become **browsable** and join the **random discovery sampling frame**. Full lifecycle qualification is out of scope.

## Evidence (live store, 2026-12-10, counts only)

Source: `%APPDATA%\Cursor\User\globalStorage\state.vscdb` (1.1 GB). Tables: `ItemTable`, `cursorDiskKV`, `composerHeaders`, `remoteAgentHeaders`.

| Fact | Observation |
| --- | --- |
| Conversations (`composerData:*`) | 234. 65 use the old bubble format (mostly Jun–Sep). 169 have empty bubble headers, including all 73 from Oct–Nov. |
| New-format body | `conversationState` = `~` + base64 protobuf. Repeated **field 1** lists 32-byte SHA-256 hashes of JSON message blobs, in order (9,519 refs across 108 conversations). |
| Blob addressing | `agentKv:blob:<hex>`. 3,000 of 3,000 sampled satisfy `key == sha256(value)`. |
| Message shape | Vercel AI SDK `ModelMessage`: `{role, content[], id?, providerOptions?}`. Roles: tool 6,259, assistant 2,767, user 385, system 108. |
| Content parts | `tool-call` 6,262 = `tool-result` 6,262 (paired by `toolCallId`), `reasoning` 1,806, `text` 1,330, `redacted-reasoning` 724, `image` 14. |
| Other state fields | 13/8/3/7 → protobuf nodes (checkpoints/snapshots, inferred). 18/21 → 5 refs to missing blobs. |
| Encryption | Every conversation carries a 32-byte `blobEncryptionKey`. No referenced message blob needed it. Of the blobs that look opaque, 29 are PNG/JPEG and 46 (6–418 KB) are unidentified; AES-GCM and ChaCha20-Poly1305 with common nonce layouts, zlib and lzma all failed on them. `redacted-reasoning` is encrypted by the model provider and cannot be decrypted locally. |
| Timestamps | New-format message blobs have no per-message time. |

## Decisions

| # | Decision | Rationale |
| --- | --- | --- |
| D1 | Tiered value per harness: browse now, sampling now, qualification later. | Gregory chose a mix; Cursor first. |
| D2 | Cursor reaches browse + sampling in this increment. | The sampling frame is the first place where extra sessions add analytical value. |
| D3 | Introduce a sampling source-adapter seam (Option A). | Each further harness becomes one adapter; no provider branches spread through `session_sampling.py`. Options rejected: inline branches (B) and exporting to a JSONL copy (C, which goes against "keep source bodies in harness stores"). |
| D4 | Decrypting locally with the stored key is allowed (Gregory, 2026-12-10). Implementation is **deferred** until an opaque blob appears in a field-1 message slot. | No message content needs it today, and the cipher is unidentified. `cryptography` is installed in `backend/venv` and listed in `requirements.txt` for this purpose. |

## §1 Architecture

```
session_sampling.gather()
   └─ for adapter in SAMPLING_ADAPTERS:              # replaces PROVIDERS = ('claude', 'codex')
        frame    = adapter.frame()                    # {identity: locator}, metadata only
        drawn    = Random([seed, adapter.provider, 'sessions']).sample(frame)
        evidence = adapter.collect(identity)          # -> SourceEvidence
        packet   = build_packet(window(evidence))     # unchanged
```

`SourceEvidence` (frozen): `native_id`, `source_key`, `revision`, `events: list[Event]`, `diagnostics`, `record_extent`.

Adapter contract:
1. `frame()` reads metadata only and raises on scan failure. It never returns a smaller population in place of an error.
2. `collect()` returns events with record positions 1…N in a deterministic order, with stable locators. Several events may share a position, as `session_replay._parse` already allows.
3. `collect()` owns its stability check: a file stat for Claude/Codex (today's logic, moved unchanged), and one SQLite read transaction plus a content-addressed revision for Cursor. A stat check cannot work on a live WAL database.
4. Failures raise `ValueError`. The case stays in the denominator as `unavailable` with a reason.

Location: `backend/sampling_sources.py` holds `ClaudeCodeAdapter`, `CodexAdapter` (pure moves) and `CursorAdapter`. `session_sampling.py` keeps only the sampling statistics. Per-provider seeding and frozen-manifest reopening keep existing seeds reproducible.

## §2 CursorAdapter

- **Source:** `CURSOR_GLOBAL_DB` (same setting as `session_browsing.stores()`), opened through the existing read-only `connect()`.
- **Frame:** read only the `composerData:*` rows. Format tags:
  - `agent-blob`: state decodes to ≥1 field-1 ref.
  - `bubble`: `fullConversationHeadersOnly` not empty.
  - Excluded but counted in the manifest: `excluded_empty` (neither) and `excluded_unrecognised` (state present, no field-1 refs).
- **Identity:** `composerId`.
- **Collect (`agent-blob`), in one read transaction:**
  1. Decode the state and take the field-1 hashes in order. Message *n* gets position *n*.
  2. Load each blob and check `sha256(blob) == key`. A missing or mismatched blob becomes a diagnostic; its position is kept.
  3. Map parts to `Event`s:
     - `text` and `reasoning` → `message`
     - `tool-call` → `tool_use` with `call_id = toolCallId`
     - `tool-result` → `tool_result` with the same `call_id`
     - `redacted-reasoning` and `image` → placeholder text plus a diagnostic
  4. Locator: `M{n}.{part}@{hash[:12]}`, resolved against this conversation's ordered ref list only.
  5. Revision: `sha256(json([format, ordered field-1 hashes]))`.
- **Collect (`bubble`):**
  - Position: order of `fullConversationHeadersOnly`.
  - Locator: `B{n}@{bubbleId}`.
  - Revision: hash of the ordered bubble values.
  - Missing bubbles become diagnostics. Tool events get "tool call ID unavailable".
- **Size guard:** the limit applies to the sum of referenced blob bytes per conversation, not to the database file size.

## §3 Browsing

A new `backend/cursor_store.py` is the only Cursor parser:

```python
list_conversations(db) -> list[CursorHeader]             # composerId, format, ref_count, name, created/updated
read_conversation(db, composer_id) -> CursorConversation  # format, revision, events, diagnostics, record_extent
```

Changes in `session_browsing.py`:

| Where | Today | After |
| --- | --- | --- |
| `cursor_records()` | `count = len(fullConversationHeadersOnly)`, which is 0 for new format | `count = ref_count`. Empty drafts → `metadata-only`. |
| `read_record()`, `kind == 'cursor'` | bubble loop | `read_conversation()` → existing `message()` dicts plus `locator` |
| Diagnostics, pagination, `qualified=False` | unchanged | unchanged |

- The legacy `workspace` aggregate keeps its current reader.
- No Node changes: `/api/sessions` and the detail route already reach Cursor through `engineCall('browse_sessions' | 'browse_detail')`.
- Known limitation: new-format messages have no timestamps. Only the conversation's `createdAt`/`lastUpdatedAt` are known.

## §4 Error handling and testing

| Situation | Browsing | Sampling |
| --- | --- | --- |
| DB busy or locked | source outcome `partial`/`error`; other providers unaffected | `frame()` raises |
| State does not decode | record shown, diagnostic | case `unavailable` |
| Blob missing | diagnostic; position kept | same |
| Hash mismatch | content withheld, `integrity mismatch` | same |
| Malformed JSON or unknown part | `unknown` event, one diagnostic per type | same |
| Opaque blob | placeholder `opaque blob, N bytes, not decoded` | same |
| Over the referenced-bytes limit | diagnostic | case `unavailable` |

Tests:
1. `tests/cursor_fixtures.py`: a minimal protobuf encoder that builds synthetic `state.vscdb` files with real SHA-256 keys. No real conversation content.
2. `tests/test_cursor_store.py`:
   - ordering, pairing and multi-part positions
   - missing blob, hash mismatch, redacted reasoning
   - unrecognised format, old-format parity
   - read-only enforcement
   - determinism across repeat reads and across row insertion orders
3. `tests/test_sampling_sources.py`: one contract test parametrised over all three adapters.
4. Regression proof: `test_session_sampling.py` and `test_session_browsing.py` pass unchanged.
5. Live acceptance (manual, counts only): `cursor_store.py --summary` against the real store.
   - All new-format conversations open.
   - The tool-call count equals the tool-result count.
   - The excluded counts are reported.

## Acceptance criteria

| ID | Criterion | Executable evidence |
| --- | --- | --- |
| CUR-AC1 | Every composer is listed with a format; readable chats have a non-zero message count; empty ones are metadata-only. | `test_listing_classifies_every_composer`, `test_browsing_lists_and_reads_agent_log_read_only` |
| CUR-AC2 | Agent-log positions follow field-1 order; parts become events; tool calls and results link by `toolCallId`. | `test_agent_log_order_parts_and_tool_pairing` |
| CUR-AC3 | Missing, tampered and opaque blobs become diagnostics without shifting positions; tampered content is withheld. | `test_integrity_missing_and_opaque_blobs_keep_positions` |
| CUR-AC4 | When both bodies exist, the bubble history is read. | `test_bubble_history_preferred_over_agent_log` |
| CUR-AC5 | The revision is identical across reads and row orders, and changes with content. | `test_revision_is_deterministic_and_content_sensitive` |
| CUR-AC6 | Reads cannot write to the store. | `test_browsing_lists_and_reads_agent_log_read_only` |
| CUR-AC7 | Cursor is an optional sampling stratum: drawn when present, exclusions recorded, absence recorded, Claude/Codex draws unchanged. | `test_adapter_contract[*]`, `test_cursor_stratum_drawn_with_exclusions_and_linked_identity`, `test_missing_optional_store_is_recorded_not_hidden`, `test_cursor_collect_is_stable_while_cursor_writes`, unchanged `test_session_sampling.py` / `test_sample_reviews.py` |
| CUR-AC8 | Unreadable or over-limit conversations stay in the denominator as unavailable with a reason. | `test_byte_limit_and_missing_body_raise`, `test_cursor_stratum_drawn_with_exclusions_and_linked_identity` |
| CUR-AC9 | A sampled Cursor case's `source_key` equals the Sessions page `sourceKey`. | `test_cursor_stratum_drawn_with_exclusions_and_linked_identity` |
| CUR-AC10 | The live store opens with counts only reported. | `cursor_store.py --summary` (manual) |

## Implementation revisions

1. **Format precedence (§2).** 62 conversations hold both bodies. Their bubble histories were complete in 61 of 62, while 5 agent logs had fewer user turns plus a summary-like message, so the agent log can be compacted context. Rule: a non-empty bubble header list is read as `bubble`; otherwise field-1 refs are read as `agent-blob`, with the `AGENT_COVERAGE` diagnostic. Result today: 65 bubble, 46 agent-blob, 123 empty, 0 unrecognised. A state that will not decode is listed as `unreadable-state`; it stays in the sampling population and is reported as unavailable.
2. **Required and optional strata (§1).** `PROVIDERS = ('claude', 'codex')` remain the required strata approved by the random-sample PRD; a missing archive still fails the run. `OPTIONAL_PROVIDERS = ('cursor',)` is sampled when its store exists; otherwise the manifest records `unavailable_strata`. `frame_exclusions` and `unavailable_strata` are written only when present, so required-only manifests keep their earlier shape. As a result, the existing sampling tests needed no changes.
3. **Locators.** Bubble locators are `B{n}.{part}@{bubbleId}`, because one bubble can produce several events and packet locators must be unique.
4. **Byte limit in browsing.** Browsing applies no byte limit; only the sampler passes `MAX_SOURCE_BYTES`.

## Implementation evidence (2026-12-10, baseline `b6185b9` plus the uncommitted working tree)

- **Refactor oracle.** Hashes of Claude/Codex `cases` + `frames` and of the review sheet for seeds 18, 7 and 20261201 were identical before and after the refactor.
- **Suite.** `pytest backend/tests`: 29 failed / 141 passed. Before the change it was 29 failed / 128 passed. All 29 failures predate this work: the tests expect `vault/`, but the vault now lives in `VauM/`.
- **Focused run.** From `backend/`: 21 passed.
- **Mutation check.** Four planted defects were each caught by the matching test: skipped hash check, agent log winning the format choice, unordered refs, and an unlinked sampling key.
- **Live summary.** All 111 non-empty conversations read with 0 failures. Agent-log tool events are fully paired (5,504 linked = 2 × 2,752).
- **Control Panel bridge.** `engineCall('browse_sessions'|'browse_detail')`: all 46 agent-blob chats have messages, paged 30 at a time with valid locators and `qualified: false`.
- **Real three-stratum draw** (temporary directory, deleted afterwards): Cursor 111 in the frame, 20 drawn, 20 collected.
- **Not covered.** No independent review has been done. The Sessions page UI was not exercised in a browser. The WAL test shows reads succeed while a writer holds a lock; it does not show that a stat check would have failed.

## Deferred: other harnesses (issue 1 roadmap)

Each item is one future adapter behind the §1 seam, browse first and then sampling. Ordered by expected effort:

| Harness | Local store observed | Note |
| --- | --- | --- |
| opencode | `~/.local/share/opencode/opencode.db` | Same `session`/`message`/`part` schema as the Kilo reader; likely a small change. |
| GitHub Copilot (VS Code) | `Code[ - Insiders]\User\workspaceStorage\*\chatSessions`, `globalStorage\emptyWindowChatSessions` | 8 `.jsonl` + 2 `.json`. Format not yet inspected. |
| GitHub Copilot CLI / JetBrains | `~/.copilot/session-state`, `chats/`, `jb/` | md/yaml/json. Format not yet inspected. |
| Junie | `~/.junie/sessions`, `history.jsonl` | 104 md, 45 json, 8 jsonl. Format not yet inspected. |
| Antigravity | `~/.gemini/antigravity/conversations` | 64 `.pb` + 23 `.db`. Today only the `brain/*/transcript.jsonl` files are read, under the `gemini` label. |
| Amp | none found locally | Threads are held server-side. |

Also deferred:
- Rename the `copilot` provider to `obsidian-copilot` before adding GitHub Copilot.
- Full lifecycle qualification for Cursor. The new format's exact tool pairing makes it the strongest candidate after Codex.
