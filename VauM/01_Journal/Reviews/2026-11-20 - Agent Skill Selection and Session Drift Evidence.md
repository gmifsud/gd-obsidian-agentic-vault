---
title: Agent Skill Selection and Session Drift Evidence
type: review
date: 2026-11-20
status: investigated
evidence_state: preliminary
source_count: 3
tags: [vaum, decision-support, skill-selection, session-drift]
---

# Agent Skill Selection and Session Drift Evidence

Pilot input for [[2026-11-20 - Cross-project Decision Knowledge]]. The three histories cover GitCthulhu and SFAPlus React Native. The original traces remain in their harness stores.

## GitCthulhu — the performance brief needed a measurement gate

- The Claude Code session bundled graph readability, terminal interaction, worktree identity and history performance. At L4642, Gregory explicitly asked for responsive repository switching and scrolling with streamed history and a sliding render window.
- At L4804 the assistant reported 515 passing tests and a rebuilt application, with on-screen speed unmeasured. At L4816 Gregory said scrolling was decent once commits were loaded, so loading and steady scrolling were already distinguishable. At L4948 he reported sluggish switching and degraded scrolling. Commit `f2a7be2` records both problems as known. At L5000 the assistant identified the missing profile and graph-only scope of its redesign.
- Historical code corroborates the boundary mismatch. In `f2a7be2` the subscription still emitted `Message::CursorMoved` (`gui_app/src/app.rs:4610`), and the Explorer gathered all local and remote branches in its view (`gui_app/src/view/explorer.rs:33`). The graph’s render window bounded that pane’s draw work while those other paths remained active.
- [ADR 0007](D:/Repos/GitCthulhu/docs/adr/0007-view-is-proportional-to-what-is-visible.md) later set whole-window rules and required measurement before changes. `3b24729` added instrumentation and renderer changes, and `eeff127` switched history loading to a continuing walk. The latter commit records a narrower 17-chunk benchmark with total Git work falling from 888 ms to 40 ms. Overall interaction latency and user acceptance remain unverified in these sources.

## SFAPlus React Native — verify the state in use and follow the result

- In the Kilo session, UI entries 426 and 472 report the modal callback change as complete or freshly applied. Entries 428 and 474 report an unchanged working tree. The session eventually inspected Git and identified existing commit `f92b6aef7` (entry 533). That commit resolves the close callback as `cancel` at `useOrderScreen.tsx:506` and discards the promise result before returning the original `userChoice` at line 517. Gregory confirmed at entry 535 that Back still navigated to the menu. The completion criterion was the resulting screen and enabled controls, so the trace needed to go through the caller after the modal resolved.
- Kilo entries 347, 622 and 632 also document path, formatting and shell friction. Confirming the worktree and using its formatter and native shell are constraints to put in the brief. The transcript contains a later patch claim, with device acceptance unverified here.
- The Cowork audit offers a contrast within the same project. The assistant's first report placed a hang in order initialisation (L898). A new device log from Gregory (L901) moved the diagnosis to the preceding validation path (L1086). A later comparison between the cart and the default product list (L1167, L1342) helped isolate displayed quantities from persisted lines. The project remediation log records the revised diagnosis and business rule at 4527-8 through 4527-11. The audit closes with further retests requested (L1511), leaving final device acceptance open.

## Candidate guidance to test

| Situation | Skill specification or recovery decision |
| --- | --- |
| Performance regression with several plausible hot paths | Use a profiling or systematic-debugging skill. Name the real interactions, representative input, and evidence required before an architecture change. Measure repository switching, first useful paint and steady scrolling independently when each matters. |
| Behaviour is still wrong after a claimed fix, or the working tree contradicts the claim | Pause edits. Identify the actual checkout and revision, then trace the observed behaviour through to its final effect and verify the diff. Restate platform and formatting constraints before resuming. |
| A new log or control case can distinguish competing causes | Re-ground in the current session with the new evidence before deciding on a handoff. Consider a fresh session when the evidence and current approach remain at odds or scope keeps growing. |

These histories support the investigation and recovery criteria. Exact active skill versions, comparable task timing and controlled comparison runs are missing. Cowork reports that skills were enabled, which does not establish which skill shaped an intervention. Test skill choice and recovery separately using time to verified completion, rework and standards compliance.

## Provenance

| Source | Locator basis | SHA-256 |
| --- | --- | --- |
| Claude Code `93a858ff-48cf-4592-8233-5e318056ef91.jsonl` | Physical JSONL line numbers | `04530467EE2ED9E9F80A14FDC5EDE5FDF1E4E5E7775BA04C8C372E4BFECAB54B` |
| Kilo Code `019d076a-20c5-7348-b8a0-9cee10a2c728/ui_messages.json` | One-based array entries | `EFF03E723B297F94D2E8FE1EF0E7F28D2653FEA2C83E40A911845EF6B2D038E4` |
| Claude Cowork `local_c0fd788d-7875-4bc3-967c-533562471f72/audit.jsonl` | Physical JSONL line numbers | `7BA430B9C0A56D2804AB9443723001A58745D946359F733BD421D20B206C5F02` |
