---
project: session-trace
phase: 3I
date: 2026-12-16
status: live-tested
approved: 2026-12-16
---
# Find work across repositories

## Decision

When I select ISL-Frontend, which sessions discussed it, inspected it or changed it? I need to open the evidence even when I started in another checkout.

The current Repository selector uses session.repo derived from the recorded working directory. On 16 December the Windows index had 35 sessions containing the string ISL-Frontend (111 events) and zero matching working directories. These are discovery counts, not acceptance thresholds. A real linked worktree returned two structured file reads on 13 December at 21:30 UTC.

## User journey

Select **ISL-Frontend** in Repository. Default to **Any involvement**. Narrow to **Mentioned only**, **Inspected**, **Changed**, **Unverified activity** or **Primary checkout**. Show counts of distinct sessions. Keep primary checkout as independent context. Keep the existing unfiltered search.

| Highest evidence per session and repository | Required evidence |
|---|---|
| Changed | A matched operation and positive result showing a file change or Git mutation on the target. Label the operation. A local edit does not establish a commit or push. |
| Inspected | A matched successful read, search or read-only Git operation against that repository. |
| Unverified activity | A targeted attempt with a failed, missing, ambiguous or unsupported outcome. Show why. |
| Mentioned only | A bounded name or path in an indexed message without a stronger signal. Includes plans, quoted instructions and assistant claims. |
| Primary checkout only | Recorded location alone. No operation inferred. |

Show all supporting signals in the detail view. Count each session once per repository in the highest applicable category. Primary checkout can overlap. “Only” means within available indexed evidence. Display incomplete coverage. A session can inspect ISL-Frontend while changing Frontend. Never transfer evidence between workers or repositories.

## Data flow and scope

Windows transcript → provider adapter → trusted checkout or worktree resolution → paired operation evidence → local SQLite → search and workflow → cited timeline.

1. Reuse trusted Git roots and validated worktree metadata. Include repositories found in validated targets even without a primary session. Match exact bounded aliases, ignore case on Windows and preserve ambiguous names as unresolved. Never infer Frontend from the suffix of ISL-Frontend. Do not execute recorded commands.
2. Derive minimal facts in memory. Start with Claude Read, Grep, Edit and Write plus unambiguous single Git and file operations from Claude and Codex with a provable target and final result. Match by source, session, call ID and order. Require matching structured read data or an operation-specific success signal. Missing error flags, shell wrappers, compound commands, echoed commands and a successful outer tool alone cannot prove work. Keep unsupported cases visible where a target is identifiable.
3. Store repository, worktree, operation, status, reason and stable event references only. No raw arguments, stdout, file contents or additional transcript bodies in SQLite, diagnostics or browser responses. No hosted inference. Backfill existing sources locally, preserve event references and reviews, update incrementally and invalidate stale evidence on replacement or purge.
4. Apply session membership before pagination and ranking in phrase, literal and workflow searches. Show matching evidence independently of the current text hit. Let users open the source and paired result. Keep branch labelled as primary session context.

## Acceptance before rollout

1. Use ISL-Frontend on the Windows index. Verify the two 13 December reads (480 and 121 lines) resolve to its registered worktree and show Inspected evidence. Check each result against its call. Never promote these reads to Changed.
2. Check a discussion with no supported activity. Exercise synthetic controls for an instruction to push, a failed edit, a missing result, a successful edit, a read in one repository and write in another, a duplicate ID and a similarly named checkout. Include both providers. Report any gaps in real write evidence.
3. Verify deduplication, navigation, filters, incremental sync, repeat backfill, redaction and preservation of existing ISL → QWK review links. Confirm the standard viewer on 8731 after approved restart. Record actual counts and coverage limits.

## Acceptance · 16 December 2026

The Windows viewer on 8731 returned 38 distinct sessions for ISL-Frontend. Of these, 23 had mentions only, 14 had unverified activity and one had two corroborated reads. All original text matches were covered. No local modification was corroborated for this repository. Controlled file and commit fixtures exercised Changed. Unsupported nested commands, unresolved checkouts and missing transcripts limit these counts.

The startup shortcut launched the scanner and viewer. The original review ledger checksum was unchanged and all six findings retained their evidence. The Session Trace suite passed 45 tests.
