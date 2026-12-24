---
type: prd
project: session-trace
phase: "3B"
date: 2026-12-13
status: locally-verified
---
# Find the history of a change

The owner authorised Phase 3B of [the original plan](PRD.md) using the ISL-to-QWK backend handoff as its first acceptance case. The question spans sessions and event types. A single phrase misses work and a session-wide word count can make unrelated actions look connected.

## Scope and map

Indexed redacted messages → lexical evidence → ranked scoped sessions → chronological references → existing timeline and comparison. Keep recorded lineage separate from inferred matches. Use the existing SQLite index, local CLI and read-only viewer. Never run transcript commands, persist additional excerpts or send data elsewhere.

1. Establish the baseline with synthetic fixtures and the private 13 December session finder. Keep real identifiers out of runtime ranking and committed test data.
2. Provide workflow search from a natural description using explicit lexical concepts and transparent reasons. Identify comparison, shared applicability, slice or port, review or tests and push discussion. Show gaps and timestamps. Do not mark a stage complete on a mention.
3. Implement related REF with JSON and UI access. Prioritise shared ticket and commit mentions, then files and error signatures, then distinctive text. Repository overlap alone is insufficient. Supply evidence references for both sides, retain separate copies and label ambiguity.
4. Verify deterministic ordering, negative examples, missing evidence, cross-provider and cross-worktree navigation, existing viewer behaviour and the private acceptance case.

## Acceptance

For the owner's original question, recover both previously identified 5 December Claude sessions among the leading results. Surface the longer multi-day session first. Include relevant Codex leads. Opening a reason must reach its source. Repeated wording must not become a recorded fork. Requests, assistant claims and nearby tool activity must not establish a successful push. Treat the current search conversation as a potential self-match and check historical results separately.

## Behaviour and qualification · 13 December 2026

Workflow uses at most twelve subject tokens and ranks co-occurring subjects and stages, direct requests, transfer terms, session coverage and capped recurrence. Retrospective search detection is heuristic. The strongest references and up to sixteen selected messages per session are returned in source order. A long pasted handoff can match several stages. Results can miss synonyms or sessions lacking the rarest indexed subject.

Related uses the selected message only. FTS5 retrieves candidates from up to 32 typed identifiers and 16 long terms. Each evidence class contributes once per scoped session. Ticket and commit-like identifiers carry 100 points each, files and error signatures 30 each, text 8 and repository context 1. Repository alone cannot qualify. Equal scores sort by scoped key. Copied text remains separate and can still rank. No scores represent probabilities.

All 21 Python tests passed on Windows. Chrome exercised the synthetic investigation, combined references, timeline return, related comparison and compact layout. The private check in .local/check-phase3b.py uses the indexed owner question and the shorter example. Both ranked the two expected sessions first and second. Live Chrome displayed 16 leads, combined 19 references from the two leading sessions and opened their comparison via Related with no page errors. This is a tuned acceptance case, not an independent relevance benchmark.

## Next investigation milestone

Preserve event references, session and checkout identity so a subsequent investigation can attach Git observations. Compare recorded intent with commit ancestry, changed files, equivalent patches, review evidence and the observed destination ref at a stated time. Distinguish confirmed facts, claims, contradictions and unresolved questions before producing a short, cited account of completed work and possible follow-up. A missing log or absent commit hash alone cannot establish that work is pending. No automatic task creation, Git mutation, remote fetch or AI summary in Phase 3B.
