---
title: Offline Session Discovery Pilot
type: implementation-evidence
date: 2026-11-22
status: evaluated-on-seed-cases
baseline: ef59659e3f48d7f40dc20d5172bfab97d29cc74c
source_count: 3
reference_points: 4
focused_tests_passed: 19
tags: [vaum, decision-support, session-discovery]
---

# Offline Session Discovery Pilot

Gregory approved stages 1 and 2 of the [automated session knowledge discovery PRD](../../../docs/prd-automated-session-discovery.md). The CLI replayed the source fingerprints documented in [[2026-11-20 - Agent Skill Selection and Session Drift Evidence]] and used one local Ollama model, `qwen3:4b`. The CLI submitted bounded excerpts over loopback.

| Seed case | Annotated points | Extractor alone | Extractor with checks |
| --- | ---: | ---: | ---: |
| GitCthulhu interaction performance | 2 | 1 | 1 |
| SFAPlus Kilo modal fix | 1 | 1 | 1 |
| SFAPlus Cowork diagnosis revision | 1 | 0 | 1 |
| Total | 4 | 2 | 3 |

The score matches the expected category and a cited locator. The two GitCthulhu runs recovered different points. Checks helped the model recover the Cowork diagnosis revision. All findings in the second experiment resolved to source excerpts supplied by the Engine. Semantic review still matters. The baseline model attributed the Kilo modal failure to an editor reload issue despite citing a runtime report and an already-committed change. The source evidence supports investigating the discarded modal result.

The first experiment let the model quote evidence in its own response. Zero findings passed exact-evidence validation. The second experiment used model-selected locators and Engine-copied excerpts. It produced four mechanically traceable findings in the baseline and six with checks. These counts describe references, and model-proposed interpretations remain candidates. Seeding the experiment with known episodes limits generalisation.

The independent challenge was unavailable. The three seed cases leave real-session false alerts and adjudicator time unmeasured. Reviewed cross-project publication and downstream retrieval require the stage 3 decision.

Local replay manifest and reports are in `backend/runtime-cache/session-discovery/`. `local-model-locator-comparison.json` is the locator-based run. The report records source and packet fingerprints, observations, interpretations, evidence status, and model timing/token counts. All 19 focused discovery, browsing and provider tests passed.
