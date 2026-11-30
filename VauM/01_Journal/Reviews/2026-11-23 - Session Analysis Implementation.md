---
title: Session Analysis Implementation
type: implementation-evidence
date: 2026-11-23
status: local-slice-verified
baseline: ef59659e3f48d7f40dc20d5172bfab97d29cc74c
execution_scope: local-analysis-and-comparison
python_focused_passed: 28
node_focused_passed: 15
live_model: qwen3:4b
tags: [vaum, session-discovery, model-evaluation]
---

# Session Analysis Implementation

The local slice of [[PRD - Session Discovery Model Comparison]] adds **Analyse** in Session Explorer for Claude Code and native Codex sources. Choose a bounded record range, preview the included events and coverage, then pick one installed Ollama model or two distinct model tags. Each model gets the same packet and checks. Saved runs show findings, abstentions or errors, token counts where available, and citations from the frozen packet. A reviewer can save an assessment and reason. Results stay in the private Engine cache, scoped to the vault and selected session.

The app resolves session identities from configured stores and rechecks the preview hashes at start. A separate background worker keeps browser requests short. Identical start requests return the same run. Each model result is saved independently, and interrupted attempts stay visible. The discovery API requires a loopback caller, an allowed local host, and a matching origin when provided. The development proxy applies the same access check.

| Verification | Result |
| --- | --- |
| Real Claude Code preview | Seven evidence events matched the frozen AgentForge documentation recovery packet by SHA-256. |
| Real Codex preview | Nine events were returned through the native parser from an existing dashboard session. |
| Live local HTTP and Ollama smoke | A synthetic Claude Code episode traversed Session Explorer's source list, preview, background run and saved history. `qwen3:4b` returned one finding with two cited source events. A foreign origin was denied, and duplicate starts kept one run. |
| Comparison and persistence regressions | Both model requests received identical evidence, and a simulated provider failure preserved the other result. Stale preview, interrupted attempt and saved assessment behaviour passed. The installed catalogue had one local model, so the two-model run used test adapters. |
| Focused checks | 28 Python tests, 15 Node tests, TypeScript and a production build passed. Broader test selections include existing cases hard-coded to the moved `vault/` Blueprint path and fail on missing fixtures. |
| Dashboard on port 7001 | Restarted against `VauM` and verified the served bundle includes Analyse. The live models endpoint lists `qwen3:4b`. The interactive browser check timed out while opening a browser window. |

Hosted model qualification and review-to-vault promotion are follow-on increments. The existing holdout in [[2026-11-23 - Session Discovery Held-out Evaluation]] remains the model quality reference. The HTTP smoke verifies that one run completes and can be reopened.
