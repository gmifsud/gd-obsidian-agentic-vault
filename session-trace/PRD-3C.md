---
phase: 3C
date: 2026-12-13
status: first-case-verified
---
# Git evidence for an investigation

The ISL to QWK track finds intent across sessions. A maintainer needs to know which changes reached which branch and which checks still need attention.

## Map and build order
1. Pin repository, source, range, published heads and observation time. Read Git trees, stable patch IDs and local push history without changing either checkout.
2. Reconcile slice manifests and dated test evidence with the pinned commits. Keep reported checks distinct from fresh runs and local edits separate from published work.
3. Present a local, expandable account with links to commits, evidence and session events. Keep private inputs and outputs under ignored .local. No transcript export, automated writes to source repositories or inferred tasks.

## Acceptance
Distinguish WIP, ES03 and Development. Identify the published units, adapted or excluded files, later corrections and unresolved decisions. Name the check scope, counts and limitations. A hash mismatch alone cannot establish missing functionality. Verify the report against live heads and exercise navigation back to the indexed session.

## Verification · 13 December 2026

The first case uses a private, manually curated HTML report in the ignored local directory. Its script validates pins, manifests, test totals and the full set of reviewed files for the final correction against both published trees. The chronology uses remote tracking reflogs, which can expire. Stable patch IDs ignore whitespace and exclude merges. Neither technique proves intent. Source links use the viewer's event fragment and require the same index.

All 23 Python tests passed. Chrome checked the expanded report at 1440 and 390 pixels and resolved eight event anchors in the running viewer. The target repositories were read only. The report records historical test evidence and does not qualify the current feature build.
