---
type: moc
moc_name: "Sessions"
agent_summary: "Index of catalogued harness conversations. The transcript stays with the harness."
---

# Sessions MOC

Short notes for harness conversations worth keeping. Each note records the harness, the topic, and where the transcript lives. The transcript itself stays in the harness's own store. For Obsidian Copilot that store is `copilot/copilot-conversations/`, which the plugin creates and owns.

```dataview
TABLE harness, topic, model
FROM "35_Sessions"
WHERE type = "harness-session"
SORT file.name ASC
```

## Static Agent Index
- [[Copilot - Render Obsidian URL in Obsidian]] | harness: copilot | topic: Render Obsidian URL in Obsidian
- [[Copilot - Mermaid diagram orthogonal lines and layout styling]] | harness: copilot | topic: Mermaid diagram orthogonal lines and layout styling

## Session discovery design

- [[PRD - Session Discovery Model Comparison]] | status: local_slice_implemented | topic: Run and compare models from Session Explorer
- [[2026-11-23 - Session Analysis Implementation]] | status: local-slice-verified | topic: Local run and comparison verification
- [[2026-11-24 - Hosted Session Analysis Preflight]] | status: offline-verified | topic: OpenAI cost forecast and hosted approval
- [[2026-12-01 - Random Session Discovery Sample]] | status: awaiting-independent-review | topic: Frozen Claude Code and Codex discovery sample
