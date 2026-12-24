---
project: session-trace
phase: 3K
date: 2026-12-18
status: feasibility-tested
approved: 2026-12-18
decision: retain-3J
baseline: 3J
---
# Does T3 Code help establish who changed, committed or pushed?

## Decision to test

Compare Phase 3J with the same extractor plus local T3 evidence on the same work. Keep the existing scanner, index and review decisions unchanged during the pilot. T3 is optional. No migration, model, new service at login or remote access.

## What the user sees

Open a repository and select **Changed**, **Committed** or **Pushed**. In the evidence drawer, show the baseline verdict, what T3 adds and why the verdict changed or stayed the same. Link to the exact local records. Count a corroborated action once. For example, “T3 recorded a file change during this run. We could match the session but could not link the command to the original tool call. Who changed it remains unresolved.”

## Evidence flow

Local supported read → minimal T3 facts → provider session and operation match → existing Phase 3J rules → paired comparison → evidence drawer if accepted.

1. Verify the installed CLI or documented local export on an existing thread with known commands. Check completeness, pagination, IDs, result status and checkpoint coverage. Stop at a feasibility report if the interface only supplies messages or lacks usable operation identity. Private tables are diagnostic only.
2. In an isolated, ignored workspace, retain source version, stable references, repository and worktree identity, run, actor, operation, status, exit code and relevant file, revision or destination facts. Exclude raw commands, outputs, credentials and message bodies. Never execute recorded commands. Recheck source validity on read.
3. Join by provider and native session plus a shared operation ID or explicit provider mapping. Check worker, worktree and target. Never match by title, time, order or command similarity alone. Keep conflicting evidence unresolved. Replays, retries, forks and parallel operations require separate tests. Repeat imports must be idempotent.
4. Apply the [Phase 3J rules](PRD-3J.md). A change needs a successful targeted write or attributable delta with competing writers excluded. A commit needs successful creation and a unique verified local object. A push needs a successful update for that destination and ref. A checkpoint, final shell exit, commit listing or up-to-date response alone cannot establish those actions.
5. Produce a private side-by-side report before viewer work. Test missing, stale and disabled T3 against unchanged baseline results and review links. No live viewer restart during evaluation.

## Acceptance

Keep the original 14 ISL-Frontend sessions as a historical control. Freeze ten additional authorised T3-managed tasks before scoring, prioritising ISL-Frontend. Independently label expected actions and actors from source receipts before comparing variants. Include cross-repo reads, parallel calls, external changes, failures and log replay. Use sanitised fixtures for missing controls, scored separately. Never manufacture a live commit or push for evaluation.

Report correct, missed, unsupported, duplicate and unresolved actions per class, plus matched sessions, matched operations and tasks improved. Report absent positives as untested. Require a supported local read path, at least two of ten tasks with additional correct attribution, no lost correct results, zero false promotions, zero duplicates and exact evidence links. Limit any adoption to demonstrated classes. Otherwise retain Phase 3J.

## Initial feasibility

The historical cohort had no matching T3 sessions. Three other threads matched indexed Codex sessions, but their command IDs did not match directly. The server was offline. The supported read path and incremental benefit remain unproven. See the ignored local report at `.local/Phase-3K-pilot.md`.

## Pilot decision

On 2026-12-18 the isolated T3 0.1.16 server returned thread metadata and 19 messages across six threads. The CLI reported 60 items in aggregate but exposed no operation identities, command results or checkpoint records through thread show. Increasing the message limit from 1 to 100 did not reveal those fields. The [T3 migration guide](https://t3.codes/docs/thread-migration) also records the absence of whole-thread export.

Stop at step 1. Keep the 3J viewer unchanged. The ten-task comparison remains unscored. Reopen when a supported local interface exposes a verifiable provider operation mapping and structured results. A message describing a push cannot substitute for a remote update receipt.
