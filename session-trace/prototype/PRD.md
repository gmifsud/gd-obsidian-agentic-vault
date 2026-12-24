---
type: prd
status: complete
ux_approval: approved
approved_on: 2026-12-12
phase: "2.6"
date: 2026-12-12
project: session-trace
---
# Investigating a prior fix

Gregory approved the [interactive prototype](index.html) and its UX on 12 December 2026. Use the search, timeline, graph and comparison journey as the design baseline for Phase 3. Production placement and the rules for deriving relationships from real logs remain open.

## Map and build order

1. Inline synthetic sessions → events with stable references → typed edges with evidence → local view state.
2. Filtered results → timeline → connections → graph → comparison → return to source.
3. Exercise keyboard, compact layout, empty results and back navigation in a Windows browser.

One offline file, no dependencies or persistence. No real transcripts, filesystem access to the index, execution of commands, network, export or vault writes. Copy only an explicitly selected synthetic reference. Tool arguments, fabricated summaries of real sessions and deployment conclusions stay out of scope.

## Acceptance

- Open directly with a populated investigation. Search and filter across both providers. Clear an empty search without losing the previous investigation.
- Select an event, inspect its source, follow a paired result and return. Label unknown outcomes and summary boundaries.
- Expand workers. Inspect recorded edges separately from inferred topics and ambiguous candidates. Follow their event references.
- Compare two or three sessions and open a cell's underlying event. Preserve filters, focus and position through navigation.
- Provide keyboard navigation, visible focus, semantic controls, non-colour labels, responsive panes and a text alternative to the graph.
- Validate using synthetic data only. Keep the existing CLI and Vau-M UI unchanged.

## Walkthrough

1. Open [index.html](index.html) directly in a browser. Start with the highlighted startup failure. Expand the 09:16 tool call and follow its paired result. Use the back arrow to return.
2. Expand Workers and open Staging slot settings. This worker sits outside the current search. Back restores the original context.
3. Open Graph, inspect Same error and select Compare pair. Follow a reference in the Tool result row. The same failure does not establish a common cause.
4. Search for “role assignment” and open Graph to inspect two possible coordinators. Search for “SDK update” to explore the inherited request in a fork.
5. Press ? for shortcuts. Use the connection list on compact screens. Reload to restore the initial synthetic state.

## Verification · 12 December 2026

Opened the file with networking disabled in Chrome on Windows. Exercised text and filter searches, empty recovery, paired events, keyboard shortcuts, worker expansion, graph navigation, ambiguity, forks, comparison with two and three sessions, evidence links and back navigation. Checked document width from 320 to 1440 CSS pixels. No screen-reader or physical touch-device test. Clipboard access depends on browser permissions.

This prototype uses case-insensitive substring search, curated event labels, explicit example relationships and illustrative worktree paths. The current CLI uses different search semantics. The prototype does not derive claims or relationships from actual logs. Production placement and evidence rules remain open for review.
