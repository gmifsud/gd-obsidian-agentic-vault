---
project: session-trace
phase: 3J
date: 2026-12-17
status: live-tested
approved: 2026-12-17
tested: 2026-12-17
acceptance_sessions: 14
acceptance_calls: 50
---
# What happened in this repository?

## Decision

Extend the local evidence extractor first. Evaluate T3 Code as an optional input for new work. Keep the existing Windows scanner, review ledger and viewer on 8731. No migration or additional model is required to establish facts.

The user wants to return to a session and distinguish inspection, file changes, commits and successful pushes. A single strongest label hides the progression. A session can also verify work performed elsewhere.

## User journey

Select a repository, then filter independently by **Inspected**, **Changed**, **Committed**, **Pushed** or **Needs review**. Keep the Phase 3I summary. Show four columns per session with an action, time and confidence expressed as evidence states. Multiple columns can apply. Each opens the exact call, paired result and any dated Git observation. For every claim show **Performed here**, **Observed here**, **Attempt failed** or **Unresolved**. Missing evidence reads “No evidence found”. Keep **Mentioned only** for discussion. Explain why an unresolved result could not be attributed.

Example wording — “A later check confirmed the branch had moved to this commit. This session read the publication log. The original publisher is unknown.” Distinguish the event time, reported action time and time of the local Git check.

## Data flow and build sequence

Verified local source → paired operation → repository and worktree → action evidence → optional local Git corroboration → session timeline → optional plain-English summary.

1. Freeze the original cohort using the private Phase 3I snapshot, full session keys and call references. Label all 50 flagged pairs by hand before scoring. Inspect surrounding events across the 14 sessions for operations the old matcher missed. Label related follow-ups separately. Keep the original calls as the denominator.
2. Extend the existing activity extractor. Recognise literal command arrays, ordered and parallel outputs, pipeline stages, supported path assignments and worktree aliases only where a unique mapping exists. Never execute recorded code. Validate source fingerprint, worker, call ID, offset, target and final child result. A truncated, reordered or ambiguous batch stays unresolved. Detect the difference between executing a script and reading its log.
3. Use a separate, versioned set of derived facts keyed by repository, session, event, operation ordinal and action. Preserve the existing review ledger and references. Invalidate on replacement, purge or rule change. Keep read-only Git checks outside the indexing write transaction. Reuse trusted root and worktree validation. Resolve full object IDs without fetching. Allow only reviewed local Git queries with bounded output, timeout and no implicit network or external helpers.
4. Add the independent action filters before ranking and pagination, evidence drawer and deterministic wording. Test through the viewer. Keep the existing summary and links usable if the extra evidence is disabled or missing.

| Action | Minimum evidence for attribution | Common false positive |
|---|---|---|
| Inspected | A scoped successful read or query with a matched result for the target | A final successful command in a mixed batch |
| Changed | A matching write result or attributable before/after delta | Dirty checkout, generated script, staged list or existing diff |
| Committed | A successful commit operation paired to a unique hash and corroborated local commit | Reading history, preparing a message, temporary commit-tree |
| Pushed | Successful per-ref remote update tied to the executed operation and its destination | Dry run, rejected ref, no-op, copied output or reading a log |

Use local tracking-ref reflogs and full object IDs to corroborate branch movement. Without a directly attributable invocation keep it under observations. An expired reflog is a coverage gap. Record local commits separately from remote updates, merges and deployments. Avoid double counting retries, worker echoes and copied history.

## Alternatives and T3 Code

| Choice | Value | Trade-off and decision |
|---|---|---|
| Existing transcripts plus local Git | Covers the historical cohort and preserves source links | More parser work. Required baseline. |
| T3 as an additional source | Thread, worktree, command status, exit code and checkpoint context can clarify new work | Trial on new sessions only. Version-specific coverage and possible duplicate events. |
| Move the viewer and all work to T3 | Common workspace for agent runs | No demonstrated recovery of the original 14 sessions. Defer. |
| Model classifies commands or decides publication | Can interpret unfamiliar phrasing | Cannot reconstruct missing evidence reliably. Exclude. |

The [T3 guide](https://t3.codes/docs) describes provider orchestration, worktrees and turn diffs. The [CLI reference](https://t3.codes/docs/cli) is the starting point for supported reads. Check the installed version and verify what its supported interface actually exposes. Prefer read-only exports. Do not bind the scanner to private SQLite tables. Match by stable provider/session and operation identity, never title or time alone. Keep contradictory sources visible. A checkpoint delta can include concurrent changes.

Pilot proposal after baseline approval — compare the same ten future T3-managed tasks with and without T3 metadata. Include cross-repo reads, parallel calls, changes by another actor, failed operations and commit/push observations. Use already authorised work or offline fixtures. No live push for testing. Adopt only if at least two additional tasks gain correctly attributed actions with zero false promotions, no duplicated events and a supported local read path. Otherwise leave T3 optional. No claims of improvement before the pilot.

## AI feature contract

Default to deterministic sentences. Only trial the existing local model if readers struggle with the chronology. No agent, retrieval service, model tool access, hosted inference or background model calls.

- Input is a bounded list of redacted facts carrying ID, action, actor relationship, outcome, timestamps and opaque repository/ref IDs. All source text is untrusted. Exclude command bodies, logs, file contents, secrets and instructions.
- Output is structured JSON with ordered fact IDs and a template choice per group. Validate against an allowlist, require full coverage of failures and contradictions, reject duplicates or invented IDs, and check the index version. Render actions, actors, branch names and hashes from the source facts only.
- Failure, timeout, invalid output or missing model returns the deterministic view. Human review controls disputed attribution and resolution. A model cannot alter evidence or close follow-ups.
- Proposed budgets per visible brief are one local call, 2,000 input tokens, 300 output tokens and 8 seconds. No paid API. Compare against templates on the same cases. Retain the model only if comprehension improves without factual regressions.

## Evaluation and release gates

- Report precision and recall by action and actor relationship, unresolved reasons, coverage by provider and additional pairs outside the original 50. Score all 14 sessions. Keep four sessions out of parser tuning, including a mixed command and a log replay. Report small counts alongside percentages. No minimum quota of promotions.
- Require zero unsupported changed, committed or pushed claims, exact evidence links for every promoted action and no cross-repository leakage. Include known positive controls for each action and negative controls for partial push, old log, failed compound command, reused ID, fork, missing source and injected instructions.
- Proposed targets on the current Windows machine are under 500 ms p95 for a warm filtered page, no idle writes, and under 60 seconds for an incremental pass on a representative changed source. Measure cold backfill separately. Repeat scans must produce identical facts for identical evidence.
- Verify the original six review links and ledger checksum, the two existing read controls, stale-result rejection, private payload exclusion and rollback to Phase 3I. Keep review and investigation decisions independent of backfill.
- The implementation decision covers the deterministic baseline. A T3 pilot depends on finding a supported read path.

## Acceptance result

The local viewer passed 52 tests and live filter and evidence navigation checks. The 50 labelled pairs yielded eight correctly recovered inspections out of ten, including two out of four on the reserved sessions. No performed changes, commits or pushes were established for the cohort. The private evaluation note records missed cases, observation counts and timing. The optional model and T3 pilot were excluded.
