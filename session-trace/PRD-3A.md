---
type: prd
project: session-trace
phase: "3A"
status: locally-verified
date: 2026-12-12
---
# Phase 3A · Investigate real history

The owner approved execution of the five Phase 3A tasks after accepting the [prototype](prototype/PRD.md). A developer must be able to locate an indexed conversation, verify what a tool recorded and follow a worker or fork without losing the source event.

## Map

Explicit sync → checked source prefixes and typed metadata → versioned SQLite index → read-only loopback process → local browser. Vau-M Session Explorer links to the local UI. The Vau-M server does not proxy transcript data. Keep the synthetic prototype separate.

## Dependencies and decisions

1. Migrate on writable open. Index incoming relationships. Preserve old event references and add narrowly scoped delegation evidence. Use explicit checkout mappings or verified Git metadata within operator-supplied local roots. Keep worktrees distinct. No commands derived from logs.
2. Resolve Codex parent and fork IDs within provider and namespace. Join Claude tool result agent IDs to worker IDs under the same native session. Preserve candidate provenance. Multiple possible sources remain ambiguous even when folder structure favours one. A missing target must remain visible.
3. Serve bounded search and event windows from SQLite. Keep the approved timeline, source inspector, graph and comparison controls. Present observed tool status and original event references. Do not infer claims, successful deployment or topical links. Semantic relatedness remains Phase 3B.
4. Restrict HTTP to the local machine and same-origin application, disable caching and external resources, exclude repository-local working files from Vite. Treat excerpts as plain text. No write APIs, remote calls or browser storage.
5. Verify migrations, query plan, filters, evidence isolation, graph traversal, keyboard navigation, comparison, hostile content and responsive layout with synthetic fixtures. Use a separate working index for local aggregate qualification. Preserve the Phase 2.5 snapshot.

## Acceptance

Search returns a stable link to the correct scoped session. Tool pairs navigate in both directions. The graph exposes evidence and ambiguity without conflating copies. Comparison links return to source events. An absent branch, path, outcome or link is labelled. No transcript bodies in test reports or logs. Record local verification and limitations in the runbook.

## Windows verification · 12 December 2026

17 Python tests and frontend TypeScript checks passed. Chrome checked the synthetic HTTP UI at desktop and mobile widths, including markup escaping, worker graph, comparison, back navigation and tool pairing. The live browser smoke test recorded only counts. Vite's resolved file-serving policy rejected both working and demo SQLite files and the working WAL. The Vau-M link was typechecked, not exercised in a running Vau-M instance.

The private working index is separate from the Phase 2.5 snapshot. Its aggregate measurements are in the ignored .local/phase-3a.md. Topic inference, other operating systems and automated refresh remain outside this phase.
