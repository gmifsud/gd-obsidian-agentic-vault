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
- [[opencode - Phase 1 response review]] | topic: Phase 1 response review

- [[opencode - Optimizing Opus 5.6 Prompt for Trading Platform Architecture]] | topic: Optimizing Opus 5.6 Prompt for Trading Platform Architecture

- [[opencode - Allow chore update local app config defaults as a valid script input]] | topic: Allow `chore: update local app config defaults` as a valid script input

- [[opencode - Daily note template for text tracking]] | topic: Daily note template for text tracking

- [[opencode - Custom frame for HTML in Obsidian]] | topic: Custom frame for HTML in Obsidian

- [[opencode - New session - 2026-08-31T162731.898Z]] | topic: New session - 2026-08-31T16:27:31.898Z

- [[opencode - New session - 2026-09-14T100652.539Z]] | topic: New session - 2026-09-14T10:06:52.539Z

- [[opencode - RLS definition in platform alignment plan]] | topic: RLS definition in platform alignment plan

- [[opencode - Compare LIVE_Licensing Schema Review notes]] | topic: Compare LIVE_Licensing Schema Review notes

- [[opencode - Architecture diagram and code descriptions]] | topic: Architecture diagram and code descriptions

- [[opencode - Mermaid diagram orthogonal lines and layout styling]] | topic: Mermaid diagram orthogonal lines and layout styling

- [[opencode - Finding files that operate as middleware]] | topic: Finding files that operate as middleware

- [[opencode - Wolt integration API and tenant-isolated instances for eyesel.com]] | topic: Wolt integration API and tenant-isolated instances for eyesel.com

- [[opencode - Searching vault for stored system prompts]] | topic: Searching vault for stored system prompts

- [[opencode - Organizing Perplexity conversations into project folders]] | topic: Organizing Perplexity conversations into project folders

- [[opencode - Best Obsidian search plugins for code and docs]] | topic: Best Obsidian search plugins for code and docs

- [[opencode - Polishing Upstash notes formatting]] | topic: Polishing Upstash notes formatting

- [[opencode - Checkmarx testing matrix rewrite with success criteria]] | topic: Checkmarx testing matrix rewrite with success criteria

- [[opencode - Checkmarx matrix phases and timelines]] | topic: Checkmarx matrix phases and timelines

- [[opencode - Reset DLLs to original state and remove from change list]] | topic: Reset DLLs to original state and remove from change list

- [[opencode - PI Harness overview and engineering workflow benefits]] | topic: PI Harness overview and engineering workflow benefits

- [[opencode - Finding mcp knowledge-tasks plugin]] | topic: Finding mcp knowledge-tasks plugin

- [[opencode - Purpose of git status --porcelain flag]] | topic: Purpose of git status --porcelain flag

- [[opencode - Removing README from initial commit history]] | topic: Removing README from initial commit history


- [[Pi - can we write a script that takes a session's transcript from claude or codex's w]] | topic: can we write a script that takes a session's transcript from claude or codex's w

- [[opencode - Vault organization help]] | topic: Vault organization help

- [[opencode - Suggesting a name for a project documentation architect teammate]] | topic: Suggesting a name for a project documentation architect teammate

- [[opencode - IMA-3 Next Step vs. T24 Contract Decision]] | topic: IMA-3 Next Step vs. T24 Contract Decision

- [[opencode - Viewing HTML artifacts in Obsidian like Claude Code]] | topic: Viewing HTML artifacts in Obsidian like Claude Code

- [[opencode - Install Grafana on Windows without using C drive]] | topic: Install Grafana on Windows without using C: drive

- [[opencode - Find Obsidian more-options CSS class]] | topic: Find Obsidian more-options CSS class

- [[opencode - Obsidian ellipsis menu visibility by pane width]] | topic: Obsidian ellipsis menu visibility by pane width

- [[opencode - Review document using ISL.Ai project history]] | topic: Review document using ISL.Ai project history

- [[opencode - Extracting knowledge and making decisions with Zettelflow]] | topic: Extracting knowledge and making decisions with Zettelflow

- [[opencode - Finding Kubernetes CLI installation notes]] | topic: Finding Kubernetes CLI installation notes

- [[opencode - Wolt project status and watch-outs]] | topic: Wolt project status and watch-outs

- [[opencode - Microservices research & documentation index]] | topic: Microservices research & documentation index

- [[opencode - OpenAI news from past few days]] | topic: OpenAI news from past few days

- [[opencode - Opus5.6 transcript proofreading and guide prep]] | topic: Opus5.6 transcript proofreading and guide prep

- [[opencode - Daily note setup for random entries]] | topic: Daily note setup for random entries

- [[Copilot - Render Obsidian URL in Obsidian]] | harness: copilot | topic: Render Obsidian URL in Obsidian
- [[Copilot - Mermaid diagram orthogonal lines and layout styling]] | harness: copilot | topic: Mermaid diagram orthogonal lines and layout styling

## Session discovery design

- [[PRD - Session Discovery Model Comparison]] | status: local_slice_implemented | topic: Run and compare models from Session Explorer
- [[2026-11-23 - Session Analysis Implementation]] | status: local-slice-verified | topic: Local run and comparison verification
- [[2026-11-24 - Hosted Session Analysis Preflight]] | status: offline-verified | topic: OpenAI cost forecast and hosted approval
- [[2026-12-01 - Random Session Discovery Sample]] | status: awaiting-independent-review | topic: Frozen Claude Code and Codex discovery sample
