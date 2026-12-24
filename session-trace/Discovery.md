---
date: 2026-12-12
type: inventory
project: session-trace
---
# Windows discovery

Read-only recursive JSONL snapshot. Installed codex-cli 0.174.0, Claude Code 2.1.334, repo Python 3.13.14, SQLite 3.50.4. In-memory FTS5 trigram creation passed. Installed versions do not establish historic writer versions.

| Explicit path | Files | Bytes |
|---|---:|---:|
| C:\Users\grego\.codex\sessions | 46 | 625430217 |
| C:\Users\grego\.codex\archived_sessions | 0 | 0 |
| C:\Users\grego\.claude\projects | 614 | 975512965 |

355 Claude files under subagents. One Codex file had two distinct header IDs. Three Claude main files had two message session IDs. Four Claude files lacked user/assistant records. Counts can change during active writes. No WSL, macOS or alternate roots scanned. No bodies exported or live index built.

## Observed format matrix and planned handling

| Envelope | Observed types and counts | First slice |
|---|---|---|
| Codex | session_meta 47, turn_context 878 | identity and context, flag conflicting IDs |
| response_item 61416 | message 6108, function_call 2261, function_call_output 2478, custom_tool_call 15435, custom_tool_call_output 15449 | allowlisted text and tool metadata |
| Codex summaries | compacted 101, response_item.compaction 3 | boundary only |
| Codex other | event_msg 68331 including item_completed and token_count, token_usage_record 19036, inter_agent_communication_metadata 1077, world_state 884, response_item reasoning, agent_message, additional_tools, configuration_update | count exclusions, no mirror replay |
| Claude | user 30241, assistant 47326, blocks text 6652, tool_use 27167, tool_result 27157 | string or block text and tool metadata, respect isCompactSummary and isMeta |
| Claude excluded | thinking 13966, image 62, attachment 35626, api-request 17195, api-request-blob 12240, system 1664 | count only |
| Other Claude envelope labels | data-flow-records, last-prompt, atis-latch, custom-title, agent-name, queue-operation, bridge-session, mode, file-history-delta, ai-title, tools-used, file-history-snapshot, api-request-route, relocated, api-request-shape, cost-state, session-owner, frame-link, artifact-autoreact-ledger, permission-mode, artifact-comment-monitor, pr-link, derived-from, data-flow-incomplete, denial-counts, agent-setting, started, result, launched | unsupported or metadata, surface counts |

Codex parent_thread_id, forked_from_id and forked_from_ordinal_exclusive keys occurred. Claude agentId, parentUuid and sessionId keys occurred. A message parent alone does not establish a coordinator. Tool counts differ, so never pair by proximity.
