---
project: session-trace
phase: 3M
date: 2026-12-24
status: proposed
---
# Verified evidence in investigation briefs

## Current brief

Use the existing written account for ISL → QWK Backend. Present a dated Git and test summary in the existing brief, including local story mode. Keep session summaries separate from verified delivery and quality text. Link the published changes, retain the original dated observations, preserve the review ledger and distinguish branch publication from Development integration.

## Proposed automatic enrichment

Problem — sessions can span several repositories and older handoffs can conflict with later pushes. A loose match on the session or branch name can assign the wrong delivery or test result to an investigation.

Selected investigation → confirmed repository, destination and baseline → exact Git evidence → scoped test results → dated summary with source links.

1. Establish a trusted repository and ref scope for the selected investigation. Reject unrelated actions even when they occur in a selected session. Allow an explicitly reviewed baseline when transcript evidence alone cannot identify the destination.
2. Reuse bounded Phase 3L reads. Verify parentage, branch movement and publication separately. Mark missing or rewritten history and check ref changes even when the session index is idle.
3. Use explicitly selected local test artefacts with matching code evidence. Distinguish reported results, passing suites, skipped tests, complete builds and functional acceptance. Never infer test success from a test project commit.
4. Render deterministic delivery and test facts alongside the story. Preserve review decisions until a human confirms closure. Keep dates and evidence visible when a later session conflicts.

## Acceptance

Replay the Backend example against pinned snapshots. Confirm the AutoLine publication, the direction of the Development merge and the limited scope of the order tests. Reject ISL-Frontend events in that brief. Use the original 14 frontend sessions as a separate regression case, count the repeated fix once, preserve three pushes and keep missing sources unavailable. Check stale results, missing logs, mismatched test versions, offline operation, unchanged reviews and no network access.

The current written account is a dated snapshot. Automatic collection across investigations requires separate sign-off.
