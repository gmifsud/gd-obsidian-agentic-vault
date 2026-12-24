---
date: 2026-12-12
status: approved
approved: 2026-12-12
type: prd
project: session-trace
decision: "[[ADR-001]]"
---
# Session-trace · First milestone

Find a user or assistant phrase across Codex and Claude on Windows and reconstruct its surrounding evidence offline. Success requires repeatable fixture imports, stable event references, correct worker isolation and zero default tool payload text in SQLite. See [[ADR-001]] for the component diagram and [[Discovery]] for coverage.

## Layout and initial schema

Standalone session-trace/ contains pyproject.toml, session_trace/{cli,discovery,codex,claude,normalize,store,query}.py, migrations in store.py, fixtures/{codex,claude}/ and tests/. CLI calls discovery → provider → normalisation → storage. Query reads SQLite only.

| Table | Initial fields and constraints |
|---|---|
| source | id PK, namespace, provider, root, path, committed prefix SHA256, next byte, state, unique namespace/path |
| session | key PK, source FK, native ID, worker, start/end UTC nullable, cwd, repo, worktree, branch, parent ID, fork ID, boundary if known |
| event | ref PK, session FK, sequence (byte, block), timestamp UTC nullable, role, kind, text, tool, call ID, outcome, unique session/byte/block. Source path via session |
| relationship | from ref, to ref, type, evidence refs, observed/inferred, unique endpoints/type |
| diagnostic | source, byte, safe type label, reason |
| words, grams | FTS5 text keyed to event rowid. Schema version via user_version |

Reference hashes scoped session key, byte and block plus record digest. Stable on append and unchanged reimport. Preserve original source identity on verified relocation. Revalidate committed prefix before append. O(file size) reads accepted pending measurement. Commit events, diagnostics, FTS and checkpoint together. Retry incomplete final lines. Consume bad complete lines with diagnostics. Quarantine changed prefixes and truncations pending rebuild. Retain missing copies with coverage warning until purge. Rebuild only from explicitly supplied roots. Purge clears the dedicated index, no guarantee of forensic erasure.

## Contract

- session-trace sync --codex DIR --claude DIR --namespace HOST [--checkout REPO=PATH]. Explicit local roots, recursive JSONL only. Return file, event, partial and skipped counts.
- session-trace search 'DefaultAzureCredential' --repo platform --group session. Optional --since inclusive, --until exclusive UTC, --role, --branch, --kind, --literal or --fts. Default plain phrase. Return provider, session, UTC or null, worktree, kind, role, highlighted excerpt, ref. Group retains individual hits.
- session-trace trace REF --before 5 --after 10. Return ordered events, byte/block, role, call IDs, outcomes and explicit pair references. Keep adjacent messages as context only. Ambiguous IDs remain unpaired.
- All support --json with schema version, results and coverage warnings. Exit 0 includes empty search, 2 invalid request, 1 operational failure. Default to the checkout's ignored session-trace/.local/index.sqlite3. Reject other repository paths and known sync locations. Custom sync tools require operator verification.
- Default index user/assistant text and tool names. Retain opaque correlation IDs and structured status. Exclude reasoning, raw arguments, stdout, stderr, attachments and metadata bodies. Keep summaries labelled and out of ordinary hits. Redact common credentials before SQLite including FTS and diagnostics. Best effort only. Treat all output as untrusted, escape controls. No execution. Future full payload opt-in requires separate rebuild and policy stamp.

## Delivery and acceptance in dependency order

1. Discovery and decision. Validate synthetic examples against observed envelopes. Approve this PRD before execution code.
2. Vertical slice. Create migration and identity model, then binary reader, adapters, redaction, transactional sync, purge/rebuild, query layer, CLI and JSON tests. Prove on Windows fixtures only.
   - Import twice with identical refs and counts. Inject rollback between write and checkpoint. Append the end of a split UTF-8 line and get one event. Report malformed, unsupported and unknown input without bodies.
   - Find both providers grouped under platform with separate checkout paths. Test punctuation, short literals, advanced syntax isolation, filters and missing times. Ties preserve source order.
   - Trace request → proposal → call → result → claim. Assert pair IDs, window bounds and absence of deployment inference. Worker and copied prefix must remain distinct. Summary quotes produce no fresh hit.
   - Inspect SQLite and JSON for synthetic secrets, hidden reasoning, tool payloads and terminal controls. Assert unchanged input hashes. Test purge and rebuild.
3. Cross-session tracing. related REF returns observed parent, worker and fork edges separately from inferred candidates. Rank by exact ticket/commit then file/error then text overlap with repo as weak context. Show matched evidence refs and deterministic tie breaks. Test same repo alone, unrelated identical text, fork boundary, missing parent and cross-provider matches.
4. Hardening. Test archive relocation by unique missing-source digest, ambiguous copies, truncation, drift, concurrent append, policy changes, deletion and recovery. Add doctor with roots, skips, unknown types, stale copies and checkpoint lag. Benchmark representative synthetic distribution matching discovery, reporting bytes, files, events, cold events/s, database bytes and repeated p50/p95 query latency with/without trigrams. Validate WSL and macOS separately.
5. Optional local timeline or selected Markdown export. No bulk default. Any future AI summary must cite event refs and label gaps.

Open decisions include ambiguous mixed-ID ownership, reliable Claude coordinator evidence, automatic Git aliasing, trigram cost threshold and whether full payload retention is worth the exposure. No automatic guesses.

## Windows acceptance run

Run from the repository root after implementation. Use a dedicated demo index. No installation required.

```powershell
Set-Location .\session-trace
$python = '..\backend\venv\Scripts\python.exe'
$env:SESSION_TRACE_DB = Join-Path $PWD '.local\demo.sqlite3'
& $python -m unittest discover -s tests -v
& $python -m session_trace sync --namespace windows-demo --codex fixtures/codex --claude fixtures/claude --checkout 'platform=C:\demo\platform' --checkout 'platform=C:\demo\platform-wt' --json
$hits = & $python -m session_trace search 'DefaultAzureCredential' --repo platform --group session --json | ConvertFrom-Json
& $python -m session_trace trace $hits.results[0].events[0].ref --before 5 --after 10 --json
& $python -m session_trace search --literal -- '--verbose'
```

Expect two groups with one hit each. The 15 complete synthetic records include a worker, two summaries, an unknown envelope, an assistant claim and a reused call ID across providers. Claude reports a tool error. Codex carries no structured outcome. Neither establishes deployment.
