---
title: Session Explorer Discovery Review
type: review
date: 2026-11-16
status: investigated
baseline_commit: 4ddb141
scope: session-browsing-and-provider-discovery
tags: [review, sessions, discovery, regression]
---

# Session Explorer discovery review

**Verdict:** the reported symptoms combine a filter regression, a native SQLite runtime failure and unsupported storage locations. Claude and Kilo extension entries are already present; zero Cursor entries is a real failure. This investigation changed documentation only and did not alter transcripts, dependencies, configuration or running services.

## Live evidence

Read-only `GET http://localhost:7001/api/sessions` returned 532 entries:

| Provider | Entries |
| --- | ---: |
| Claude | 251 |
| Codex | 126 |
| Kilo Code | 144 |
| Gemini | 9 |
| Copilot | 2 |
| Cursor | 0 |

These are catalogue entries, not verified independent conversations: Claude includes global history, subagents and memory entries. The UI sorts all providers by modification time and identifies list rows primarily with coloured icons. Searching `claude` or `kilocode` currently isolates those existing entries because search matches `s.provider`.

## Findings

### F1 — Medium: browsing filter accidentally limited to Codex

- **Location:** `frontend/src/pages/SessionsPage.tsx:499`, provider filter rendering.
- **Issue:** the filter bar maps `['codex']` although initial `activeProviders` contains all six providers and the API returns all six source scans.
- **Impact:** only the Codex badge/count appears; users cannot filter the other providers with buttons and can mistake the mixed recent list for a Codex-only capture.
- **Remediation:** restore `ALL_PROVIDERS` for browsing. Keep qualified export/distillation restrictions separate. This is a regression in the previous pilot implementation.
- **Verification:** screenshot, current source and live counts agree: the Codex badge says 126 while the list total is 532.

### F2 — High: Cursor native database binding fails while reported available

- **Location:** `frontend/sessions.js:350` optional import, `:358` discovery guard, `:371` database construction, `:413` swallowed database error, `:727` availability response.
- **Issue:** importing `better-sqlite3` succeeds, so `!!Database` is true. Constructing the native database fails: the installed binary was compiled for `NODE_MODULE_VERSION 127`, but the running Node requires `137`.
- **Impact:** every Cursor database is skipped; `/api/sessions?provider=cursor` returns total 0, `cursor_available: true`, and no outcomes/errors.
- **Remediation:** align the binding with the actual runtime, or route browsing through the existing Python SQLite boundary; verify actual database opening before reporting capability. Report provider errors instead of silently returning an empty successful result.
- **Verification:** read-only process inspection confirmed port 7001 runs the same `v24.18.0/node.exe` used to reproduce the binding failure. Python's built-in SQLite independently read matching keys in two accessible workspace databases. No package rebuild/install was performed.

### F3 — High: Cursor discovery covers only an older workspace representation

- **Location:** `frontend/sessions.js:37`, `:356–421`, `:424` detail reader.
- **Issue:** only `Cursor/User/workspaceStorage/*/state.vscdb` and selected `ItemTable` key patterns are read. One workspace is treated as one session. No reader consumes the global conversation store.
- **Impact:** fixing the ABI alone will not establish complete Cursor conversation coverage or distinct conversation identity.
- **Evidence:** read-only inspection of `%APPDATA%/Cursor/User/globalStorage/state.vscdb` found `cursorDiskKV`, `composerHeaders` and `remoteAgentHeaders`; `cursorDiskKV` contains 219 `composerData` records and 18,593 `bubbleId` records. These record counts are not asserted as 219 complete conversations. Seven workspace databases were inaccessible during the restricted read, so no complete workspace inventory is claimed.
- **Remediation/verification:** inspect native header/body references and deletion/branch semantics, then add sanitised discovery/detail fixtures for distinct conversations. Keep browsing qualification separate from full evidence export.

### F4 — Medium: Kilo extension history is found; Kilo CLI databases are omitted

- **Location:** `frontend/sessions.js:39`, `:568–634`.
- **Issue:** the reader recognises the VS Code extension's `tasks/<id>/api_conversation_history.json` or `ui_messages.json` only.
- **Evidence:** 144 eligible extension task directories match the 144 live Kilo API entries. Separately, read-only SQLite counts in `%USERPROFILE%/.local/share/kilo/kilo.db` found 55 session rows; `kilo-rc.db` has 3. Neither database is scanned by the application. Cross-store uniqueness and completeness were not inferred.
- **Impact:** older extension entries are mixed into the list, while CLI work is genuinely absent.
- **Remediation/verification:** add the CLI store as an explicitly identified source after tracing its session/message/part relations; scope identities by store and add fixtures before claiming coverage.

### F5 — Medium: Claude coverage is CLI-centric, not all Claude applications

- **Location:** `frontend/sessions.js:35`, `:180–279`.
- **Issue:** discovery reads `.claude/projects` plus its sibling history file. Its “Cowork memory” fallback reads Markdown inside those project folders, not the actual Desktop/Cowork session stores. `CLAUDE_CONFIG_DIR` is not consulted by the path resolver, although it currently equals the default `.claude` here.
- **Evidence:** the default project tree contains 248 JSONL files and the API returns 251 Claude entries including auxiliary entries. Separate `%APPDATA%/Claude/claude-code-sessions` contains 142 JSON files; `local-agent-mode-sessions` contains 127 JSONL and 534 JSON files. File counts are not independent conversation counts.
- **Impact:** Claude is not limited to a couple of captured entries, but recent Desktop/Cowork work can be missing. Other config roots and WSL stores were not inspected.
- **Remediation/verification:** restore browsing filters first, then qualify explicit Desktop/Cowork source discovery using actual metadata and sanitised fixtures. Do not label directory memories as complete transcripts.

## Proposed sequence

1. Repair the browsing filter regression and visible per-provider failure reporting.
2. Correct or remove the Cursor Node-native binding dependency, proving a real read with the server's runtime.
3. Extend browsing coverage for Cursor global conversations, Kilo CLI and Claude Desktop/Cowork with stable source identities and format-specific fixtures.
4. Preserve the existing Codex-only full-export/knowledge qualification gate until each additional provider has evidence-preserving acceptance tests.

Steps 1–2 address defects; step 3 expands previously unqualified source support and needs a bounded specification before execution. No code was changed as part of this requested investigation. Existing `.pyatlas/symbols.sqlite` working-tree changes were left untouched.
