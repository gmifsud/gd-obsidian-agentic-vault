---
phase: 3D
date: 2026-12-13
status: first-case-verified
---
# Follow up across sessions

A maintainer returning to the ISL to QWK investigation needs to see unresolved work, inspect later evidence and record what changed without losing the original question.

## Map and build order
1. Keep findings and dated decisions in a separate private SQLite file beside the index. Preserve the origin reference, search phrases, rationale and cited later event. Keep transcript access read-only.
2. Search indexed events strictly after the origin in other sessions. Group by session and expose matched evidence, timestamps and source context. Claims, copied text and tool activity are leads only.
3. Show pending first, with history, source links and explicit review actions. Allow confirmed, resolved, superseded and reopened findings. Require a later citation for resolution or supersession and protect against stale edits.

## Acceptance
Seed the five Phase 3C follow-ups and a verified historical example. Check that later leads do not close work automatically. Exercise persistence, reopening, stale references, isolation, refresh and mobile navigation. Keep data local. No Git writes, hosted inference, ticket creation or automatic polling.

## Local verification · 13 December 2026

The review API writes exclusively to a separate SQLite ledger. Each review supplies the revision it observed. A conflicting save returns HTTP 409. Later leads use the latest indexed phrase match per scoped session, capped at 12 sessions. Timestamps must be strictly later than the origin. A citation records the reviewer's judgement and does not prove deployment.

The first case contains five pending findings and one resolved branch publication. The later QA account is retained as a claim pending verification against the intended tree. All 26 Python tests passed. Chrome created, resolved and reopened a synthetic finding across reloads. The private preview on 8732 opened 15 distinct timeline links and fit expanded reviews at 390 and 1440 pixels. Scripts, logs and databases are under ignored .local. The original listener on 8731 remains separate.
