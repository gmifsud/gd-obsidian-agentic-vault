---
phase: 3H
date: 2026-12-13
status: preview-tested
---
# Local story and live follow-up

When returning to an investigation, the owner wants the story first and needs to see later fixes without manual sync, refresh or regeneration.

1. Run one native worker with the viewer against explicitly named local transcript roots. Check file metadata, reuse the existing verified incremental importer for new or changed files, avoid idle database writes and stop with the viewer. Keep manual sync available. No relay, hosted processing or task scheduler.
2. Include later reports and reviewed outcomes alongside the dated account, including authored cases. Surface apparent fixes as awaiting verification, keep contradictory evidence visible and preserve the decision ledger. A mention, a question or a model response cannot close a task.
3. Default to the local story where enabled, preserve manual view selection and fallback, and check for changes while visible. Avoid interrupting reviews and do not overwrite new data with a stale model response.

Acceptance covers a new on-disk session without manual sync, later reversal, saved resolution, idle behaviour, local inference, the ISL brief, source links and the standard viewer port.

## Verification

39 Python tests passed. A browser fixture wrote a new transcript after generation, waited for the scanner and browser polling, observed a sourced local draft, recorded the decision and reloaded. The fixture used a one-second scan interval. The live scan used 60 seconds. A real ISL recap mentioned Eyesel publication and local AutoLine work together. The original candidate matcher attributed the push incorrectly. Publication matching now requires the subject and publication verb in one clause and excludes local-only wording. A regression test covers that distinction. The revised ISL route opened in local story mode with five pending items, linked quality evidence and optional written and extractive views.
