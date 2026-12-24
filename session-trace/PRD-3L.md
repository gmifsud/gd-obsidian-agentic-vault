---
project: session-trace
phase: 3L
date: 2026-12-22
status: live-tested
approved: 2026-12-22
tested: 2026-12-22
baseline: 3J
acceptance_sessions: 14
acceptance_pairs: 50
---
# What changed and where did it land?

## Problem and scope

Phase 3J already checks commit IDs and local origin tracking logs. Its session labels leave the reader to reconstruct the file changes and distinguish merges, new work and later observations. Extend the existing evidence view with local Git history. Keep repository facts independent of session attribution.

## Reader journey

Open an observed commit or push. Show a short account of the files affected, branch and evidence for publication. Separate the Git event time from the later session observation and last verification. Expand for changed paths, parent comparisons, ref updates and source links. When the evidence only proves publication, say “Git recorded a push. This session checked it later. The publisher is unknown.”

## Data flow and build order

Existing paired evidence → trusted repository and exact object → parent and file comparisons → branch and worktree reflogs → dated repository facts → session evidence drawer.

1. Reuse the repository checks in local_proof.py. Only inspect exact, unambiguous commit objects identified by scoped evidence. Bound runtime, rows and output. Disable fetching, replacement objects, external helpers and text conversion. Never run transcript commands or change a checkout.
2. Record parent IDs, path changes, modes and blob IDs for first-parent comparisons. Link an incorporated fix only with ancestry and matching changes. Preserve separate publication events. Flag binary, truncated and unavailable comparisons.
3. Distinguish commit, fast-forward, fetch, reset, checkout and local tracking updates by push. Match destination, old and new object and time when available. Collapse duplicate branch and worktree observations. Missing or expired logs leave publication unknown. No inference about current remote state.
4. Require the existing matched successful operation and actor checks for performed actions. Time overlap, Git author, branch ownership and log reads cannot identify a session. Revalidate on demand outside write transactions, preserve original observations, invalidate stale results and keep review decisions independent.
5. Test privately, then render the summary and drill-down in the existing viewer. Disabling enrichment restores the 3J view. Keep the existing scanner and local story usable offline.

## Acceptance

Use the frozen 14 keys and 50 pairs, independent of live filter growth. Compare before and after counts separately for repository facts and session attribution. Verify six commit objects, three recorded pushes and the repeated four-file change. Preserve source links and review state. Require zero false promotions and zero double-counted changes. Include positive synthetic executions and negative controls for mixed actors, ambiguous revisions, read-only log replay, failed pushes, overwritten refs and expired logs. No live push or fetch.

Private feasibility results are in `.local/Phase-3L-ISL-Frontend.md`. The read-only check supports richer repository history. It yielded no additional performed actions.

## Implementation and verification

Select a repository, filter by Committed or Pushed and open the timeline Evidence pane. Select **Show Git evidence** on an action. Expand **Changed files** or **Commit and ref history**. Collapse and reopen to recheck. The view uses local time for the new Git details. Session timestamps retain their recorded offset.

The viewer requires a configured Git root. The same-origin POST endpoint checks an exact indexed fact before and after the read. No derived evidence is persisted. Set `SESSION_TRACE_HISTORY=0` before launch to hide the extra detail. The scanner and review schema are unchanged.

Limits include two concurrent checks, five seconds and 1 MiB per Git command, 4 MiB per reflog, the latest 12 matching records and up to 200 paths ordered by line churn. Renames appear as removal and addition. The comparison covers full SHA-1 IDs and the recorded branch on origin. Shallow checkouts are excluded. Only an exact nonempty first-parent delta shared with the second parent of a two-parent merge receives the repeated-fix explanation.

55 tests passed. All 50 frozen pairs were present in the index. Eight source sessions remained available and six were missing. Five commits and three historical pushes were verified through the live endpoint. One additional commit was verified separately from local Git. No additional actions were attributed to a session.
