---
title: Session Browsing Fix Evidence
type: implementation-evidence
date: 2026-11-16
prd_id: VAUM-SBX-001
status: implemented
baseline_commit: 4ddb141
python_tests_passed: 127
node_tests_passed: 23
local_port: 7001
tags: [sessions, browsing, regression, evidence]
---

# Session browsing fixes

Implemented [VAUM-SBX-001](../../../docs/prd-session-browsing-corrections.md) and restarted the existing local Control Panel on port 7001 after Gregory explicitly approved the restart. Changes remain uncommitted. Unrelated `.pyatlas/symbols.sqlite` changes were preserved.

## Corrected diagnosis

The browser showed 144 filtered results for `kilocode` while retaining Claude rows. The live API had **zero** Claude project/ID matches for that query, so the original OR-search explanation was insufficient. There were **42 duplicate Claude ID groups**, each spanning different transcript files. Using provider/native ID as the React key made reconciliation ambiguous. Six Codex native-ID groups also repeated across physical source files (20 excess keys).

Legacy browsing now hashes provider, canonical source path and native ID. React row/detail keys additionally include the physical source path for native Codex copies. Claude details resolve the supplied source identity against discovered files; Codex detail selectors must match a file in the configured store. No arbitrary client path is opened. Known provider names/aliases now select that provider exactly; ordinary text still searches project/title/id/source.

## Changes

- All six browsing filter buttons restored; each row displays provider/source and available conversation title.
- Cursor uses Python's built-in SQLite with read-only/query-only connections and transaction snapshots. The broken Node SQLite import and reader were removed from the runtime path.
- Cursor global composer/header/bubble records are listed separately; older workspace histories remain explicitly labelled aggregates. Missing referenced messages produce partial-history diagnostics.
- Kilo main/RC CLI databases are separate sources with store-scoped identity, ordered message/part reading and paged details; existing VS Code extension tasks remain visible.
- Claude Desktop metadata enriches matching CLI entries without duplicating them. Unmatched metadata remains explicitly metadata-only. Cowork audit files are read independently; credentials and application configuration are not treated as transcripts.
- Source-specific missing/error/partial outcomes are visible and do not suppress working providers. New browsing pages carry a content revision so changing history cannot be silently concatenated across pages.
- The additional readers remain unqualified for full export or trusted knowledge creation.

## Validation

| Check | Result |
| --- | --- |
| Python suite | 127 passed in 10.15 s |
| Node tests | 23 passed |
| TypeScript | `tsc --noEmit` passed |
| Production build | Passed; 2,059 modules, 3.26 s; existing approximately 510 KB main-chunk warning |
| HTTP duplicate-source regression | Same Claude filename in two roots opens its correct distinct transcript |
| Live port 7001 row identities | 910 entries; zero duplicate computed React keys |
| Live `kilocode` filter | 202 matches; provider set exactly `kilocode` |
| Live source outcomes | No source discovery errors in the normal local server runtime |
| Served bundle | `/sessions` references rebuilt `index-CeHoj_ZP.js` |
| Native browser observation | All six provider controls and the updated 910-entry list visible on the temporary verification instance |

Live provider counts at verification:

| Provider | Entries |
| --- | ---: |
| Claude | 323 |
| Codex | 127 |
| Cursor | 247 |
| Gemini | 9 |
| Kilo Code | 202 |
| Copilot | 2 |

Kilo comprises 144 VS Code extension tasks, 55 CLI sessions and 3 RC sessions. Cursor comprises 241 global composer/header entries and 6 older workspace aggregates. Claude comprises 120 Code entries, 131 Desktop/Code joins, 62 Cowork entries and 10 metadata-only Desktop entries. Counts represent browsing entries, not proof of complete, independent transcripts.

Read-only HTTP detail checks returned available Cursor messages with missing-bubble diagnostics, 2,993 Kilo CLI parts with two missing-part warnings, 382 RC parts, and 294 Cowork message/tool blocks. New readers page 30 blocks at a time. A metadata-only Desktop item returned an explicit unavailable-body explanation. Private transcript content was not copied into test fixtures or this evidence note.

## Limits and operator notes

- Some modern Cursor records use an encoded `conversationState` without legacy bubble references; their bodies are not decoded by this increment. Such entries remain visible and explicitly report unavailable/unsupported body details. Missing local bubbles cannot be reconstructed by changing the UI.
- Cloud-only Desktop transcript bodies remain unavailable; matching locally stored CLI bodies are joined where present.
- Legacy workspace aggregates and extension counts retain their existing browsing limitations; they are not complete-export qualification.
- Native browser access was available through Windows accessibility, while the browser DOM host remained unavailable. User activity changed the foreground window during further interaction, so the final Kilo filter was verified against the served API and the exact UI filtering/key functions rather than claiming a completed final visual click-through.
- A package-lock-only attempt to remove the now-unused `better-sqlite3` dependency failed first on sandbox cache permissions and then on an uncached unrelated optional package in offline mode. Package manifests were left unchanged; the dependency is no longer imported or used by the Sessions runtime. No dependencies were installed.
- The bundle is for the user's local vault and stays ignored; it was not published or shared. The existing port 7001 process was replaced only after explicit user approval. Startup logs are under ignored `backend/runtime-cache/session-server-7001*.log`.
- The temporary port 7002 verification server was stopped after final checks. Browser navigation back to port 7001 was blocked by concurrent user input; the active application is available at `http://localhost:7001/sessions` and its rebuilt bundle/API were verified directly.

Related: [[2026-11-16 - Session Explorer Discovery Review]] · [[MEMORY]]
