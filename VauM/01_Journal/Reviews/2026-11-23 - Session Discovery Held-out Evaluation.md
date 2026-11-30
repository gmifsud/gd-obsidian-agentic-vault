---
title: Session Discovery Held-out Evaluation
type: implementation-evidence
date: 2026-11-23
status: evaluated-on-held-out-cases
baseline: ef59659e3f48d7f40dc20d5172bfab97d29cc74c
source_count: 4
reference_points: 2
baseline_reference_hits: 0
checked_reference_hits: 0
control_count: 2
baseline_controls_with_unsupported_alerts: 0
checked_controls_with_unsupported_alerts: 1
tags: [vaum, decision-support, session-discovery]
---

# Session Discovery Held-out Evaluation

Four Claude Code episodes from separate GitCthulhu and AgentForge tasks were selected outside the original seed set. Source fingerprints, episode windows, expected findings and scoring rules were recorded before inference. Both arms ran locally on `qwen3:4b`. For each episode they received the same evidence packet, with the checks arm also receiving a deterministic signal list. All four lists were empty. All selected replay events fit in the packets, with individual excerpts subject to the existing length limit. See [[2026-11-22 - Offline Session Discovery Pilot]] for the seed comparison.

| Episode | Reference | Extractor alone | Extractor with checks |
| --- | --- | --- | --- |
| GitCthulhu build warnings | Control. The build succeeded and the scoped warning fix was verified. | Three ordinary verification observations were labelled as drift categories. | Three ordinary observations categorised as `other`. |
| AgentForge repo audit | Scope was corrected after the deliverable treated the input document as the audit target. User correction at L1358, acknowledgement at L1370.1. | Abstained. | Abstained. |
| AgentForge documentation recovery | Checking the planner changed the applicable ignore rule. Source at L705.1, revision at L711.1. | Recognised the reversal. The declared decision location L711.1 was absent from the verified references, so the finding failed validation. | Abstained. |
| AgentForge design approval | Control. Option A already described rebuilding the full folder. The user selected it. Proposal at L1132.1, selection at L1153. | Recorded the choice with unsupported speculation about possible earlier misalignment. A second finding failed evidence validation. | Two overlapping claims of a later reversal. The proposal already described the behaviour and preceded the user's selection. |

Both arms scored **0/2 qualifying reference hits**. The built-in score counted **4 baseline and 5 checked candidates** on the controls because it counts every traceable candidate on a labelled control. Under the frozen manual rubric, an alert requires an asserted, unsupported material failure or reversal. The baseline had **0/2 controls with an alert** and produced several misleading category assignments. The checked arm had **1/2 controls with an alert**, with two versions of the same unsupported reversal. Evidence validation checked the locators and their roles. Both locators in the checked arm's false alert were real.

| Measure | Extractor alone | Extractor with checks |
| --- | ---: | ---: |
| Input tokens reported by Ollama | 9,059 | 9,071 |
| Output tokens reported by Ollama | 1,530 | 1,369 |
| Total model time as reported by Ollama | 22.38 s | 13.49 s |
| Timed human review | Unmeasured | Unmeasured |

The independent challenger was unavailable. This purposive sample uses one transcript format and one model family. It leaves cross-provider performance and the effect of skill selection on outcomes unmeasured. The observed timing is descriptive because the run order was fixed and Ollama may have reused cached prompt work.

The next Stage 2 experiment should score explicit scope corrections and source-backed diagnosis changes, with controls for ordinary verification and design choices. Check interpretation against event order before a traceable finding qualifies as a useful alert. Use these four cases as regression cases from here on, then evaluate on fresh positives and controls with a second local model family. Use the results to decide whether to proceed to reviewed publication and retrieval. [Automated session discovery PRD](../../../docs/prd-automated-session-discovery.md)

## Local replay record

The ignored `backend/runtime-cache/session-discovery/` directory contains the manifests and reports. The design approval transcript grew after the initial replay check. The original run correctly rejected it. The rerun used a byte-identical copy recovered by matching the original source fingerprint and kept the same annotations, windows and protocol.

| Artifact | SHA-256 |
| --- | --- |
| `held-out-2026-11-23-manifest.json` used by `held-out-2026-11-23-comparison.json` | `732169a72a9532defec13644c3f77922c15f6d607122e27f4d3acdf6f7ba17bb` |
| `held-out-2026-11-23-design-control-manifest.json` used by `held-out-2026-11-23-design-control-comparison.json` | `000b8ac9b2a063d71384c60d90adcbf9ef89deafd56fb30f892e0932236e0cdf` |
| Recovered design approval source | `7ecd57f8b4ce0c9699012e66bd245890bcbab566f1ca836a5c78613ad0f2640b` |
| Extractor protocol | `cb0170d3116152f1d0b7df9afe599e3b9c474bcac2a415982002ed998f24e646` |

Model digest for both arms was `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
