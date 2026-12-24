---
phase: 3F
date: 2026-12-13
status: locally-tested
---
# Automatic investigation briefs

A maintainer needs a readable account for any saved investigation and for sessions chosen in search, with a way to see when later work changes the answer.

## Map and build order
1. Read indexed, dated evidence and private findings. Save the chosen event references and investigation name separately from the index. Use local, deterministic extracts for goals, activity, checks and explicit outstanding actions. Preserve the authored ISL account.
2. On reading a brief, look for later statements in other sessions tied to the pending subject. Separate reported resolutions, contrary evidence and reviewed outcomes. Surface the source and keep the human decision history authoritative. No automatic Git, deployment or testing claims.
3. Offer generation from selection, switching between investigations, evidence review and refresh after index sync or decisions. Preserve the Phase 3E default and the search fallback.

## Acceptance
Generate a non-ISL case without a JSON file. Sync a later session, show its reported resolution and citation, then test contradictory evidence and review. Cover unrelated work, missing dates, empty findings, duplicate generation, private storage and the original ISL case. Verify the live viewer after tests. No hosted inference or background ingestion.

## Implementation and evidence

Generation stores up to three selected dated references and up to six explicitly labelled actions at creation. Manually tracked findings can supplement them. The generator samples up to 120 dated user and assistant messages per source session, up to 6,000 characters each. It picks relevant request, progress and check sentences and displays up to ten timeline events. Terms and outcome language must occur in the same sentence for a later report. The newest qualifying statement among 80 recent candidate messages wins. Similar projects, copied claims, short subjects, new terminology or long messages can yield false matches or omissions. A reported resolution is provisional. Missing evidence cannot establish completion.

Windows validation on 13 December 2026 passed 30 Python tests. Chrome generated an unrelated invoice brief, picked up a subsequent indexed session on visibility change, recorded a review and retained it across reload. The ISL preview switched between authored and generated accounts and opened the original evidence at desktop and mobile widths.
