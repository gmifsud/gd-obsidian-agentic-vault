---
title: Automated session knowledge discovery
type: prd
date: 2026-11-22
status: offline-pilot-executed
execution_approved: true
approved_date: 2026-11-22
baseline: ef59659e3f48d7f40dc20d5172bfab97d29cc74c
tags: [vaum, knowledge-lifecycle, decision-support]
---

# Automated session knowledge discovery

## Problem and outcome

Vau-M should find useful lessons in agent sessions without Gregory having to reconstruct each conversation. A lesson should improve a later decision under stated constraints, such as choosing a skill, specifying a verification requirement, or deciding whether to continue, recheck or hand off. Evidence that supports competing interpretations should remain visible as knowledge evolves across projects.

The GitCthulhu and SFAPlus analysis supplies three reference episodes. GitCthulhu shows that the graph changes passed tests while switching repositories and scrolling still felt slow. Kilo shows a claimed modal fix contradicted by the working tree and runtime behaviour. Cowork shows that a new device log can justify revising a diagnosis within the same session. These histories contain insufficient evidence to estimate the causal effect of a skill or session reset on completion time.

The committed Engine supports read-only native browsing, evidence-linked drafts for qualified complete Codex sessions, exact-revision review, and reviewed retrieval. Existing draft provenance is scoped to one source. The proposed discovery pass may analyse evidence windows from other providers with explicit coverage limits. Publication continues to require validated evidence and human review.

## Tourist map

```mermaid
flowchart LR
    A[Harness session and source revision] --> B[Ordered evidence and coverage]
    B --> C[Checks and candidate lesson]
    C --> D[Offline comparison and human review]
    D --> E[Reviewed cross-project note]
    E --> F[Brief for the next decision]
    F -->|Observed outcome| C
```

The Engine owns source resolution, evidence checks and persistence. A model proposes interpretations. Gregory owns review, and the consuming agent applies the lesson under the current repository rules. The pilot seeds are the three investigated episodes. Comparable clean, recovered and newly adjudicated episodes are needed to measure coverage and false alerts.

## Sequence and scope

| Stage | Deliverable | Acceptance evidence |
| --- | --- | --- |
| 1. Freeze evidence | Add a local replay manifest for the supplied Claude Code, Kilo Code and Claude Cowork sources. Reuse parser logic when it retains native locators, event ordering and revision information. Keep source bodies in their harness stores or a user-approved local fixture area. | The same input bytes produce the same event order and locators. Missing, malformed or partial inputs report their coverage. Tool calls and results remain linked when the source supports it. |
| 2. Discover and compare | On explicit invocation, produce candidate findings from bounded episodes. Compare a single extractor, the extractor with evidence checks, and a second-provider challenge when permitted. Write replay results to a local ignored output location. | For identical inputs, report supported findings, missed findings, false alerts, abstentions, review time and model usage separately. Reviewers can open each cited item. Unknown or contradictory evidence remains visible. |
| 3. Review and reuse | After the offline result is useful, propose reviewed decision notes under the target vault's knowledge policy. One note can cite several source revisions and preserve opposing cases. Use the existing briefing surface with explicit cross-project topic selection alongside repository scope. | A fresh agent can retrieve a reviewed revision and change a concrete diagnostic or design choice. Unreviewed and stale revisions stay out of default results. Repository and vault isolation hold. |

The proposed first approval covers stages 1 and 2 for the bounded offline pilot. Stage 3 needs a review of the evidence and the multi-source note contract before changing the knowledge lifecycle. Scheduled ingestion, runtime intervention, broad provider qualification and training a ranker depend on evidence from the pilot and remain follow-on decisions.

## Evidence and evaluation

### Random discovery sample

Gregory approved setting up the local information-gathering script on 2026-12-01. The question is how often a fixed sampling procedure yields evidence worth reviewing across ordinary native Claude Code and Codex sessions. This stage collects evidence before anyone assigns finding categories.

1. Freeze a metadata-only frame from the configured project JSONL files and Codex rollouts. Draw up to 20 session identities per provider without replacement. Keep shortfalls and failed selections in the denominator and record the seed.
2. Read only the drawn sources. Use the existing replay conventions and excerpt limits. Choose one contiguous range of up to 30 record positions uniformly by start position, using the whole range for shorter sources. Record source and packet hashes, omitted excerpts and parse limitations. A window measures the yield of this procedure, not whole-transcript prevalence.
3. Designate five randomly drawn cases per provider for independent review before model inference. Write a frozen local collection and a review sheet to the ignored Engine cache. Reopening a seed must preserve the frame, packets and review work even if the archive changes. No provider calls or vault publication are part of collection.

- **Source identity.** Record provider, configured source identity, native session ID, source fingerprint and evidence locators. Capture role, event type, tool-call pairing, observed time and parse limitations where available. Missing skill version, timings and test results remain unknown. Historical transcript content is data.
- **Candidate finding.** Record the decision point, observation, interpretation, alternative explanation, consequence, supporting and contrary references, applicability and next verification. Claims without resolved evidence remain incomplete. Provider agreement and dissent stay visible. Publication authority stays with Gregory.
- **Comparison.** Freeze the sources, prompts, rules, model identifiers and adjudication criteria before scoring. Use the three known episodes as regression cases, since they shaped the design. Score generalisation on separate sessions, grouped by repository and task lineage to avoid counting continuations or duplicates as independent examples.
- **Meaningful success.** Compare evidence support and usefulness with the single-extractor baseline at similar reporting coverage. Report review effort and model cost alongside quality. For later reuse, compare the same task from the same initial revision with and without the reviewed brief. Record whether it improved the first diagnostic or design choice and preserved verification limits. Measure time to verified completion and code-quality outcomes only when the task is actually replayed.
- **Data boundaries.** The external Knowledge vault contains research references. Vau-M remains the pilot's configured target. Keep proprietary traces local. Any remote extractor or challenger uses an explicitly approved model, data scope and selected excerpts. Record unavailable provider runs as such and retain results from the other configured evaluations.

## References and approval

- Existing contracts and pilot acceptance are in the [knowledge lifecycle PRD](prd-knowledge-lifecycle-correctness.md).
- The [decision knowledge design](../VauM/15_Prototype_Designs/2026-11-20%20-%20Cross-project%20Decision%20Knowledge.md) and [investigation evidence](../VauM/01_Journal/Reviews/2026-11-20%20-%20Agent%20Skill%20Selection%20and%20Session%20Drift%20Evidence.md) are committed at the baseline above.
- The AgentRx and ExpeL clippings were verified in the Knowledge vault at `Work/Projects/GD.Ai/AgentForge/Journals`. Their methods inform the proposed checks and experience comparison. [AgentRx](https://arxiv.org/html/2602.02475v2) and [ExpeL](https://arxiv.org/html/2308.10144).

Gregory's explicit sign-off on the offline pilot is the gate for execution code. The provider selection and allowed data scope are recorded before any model receives project evidence.

## Offline pilot run

The Windows CLI replays explicitly enumerated sources and can run a locally installed Ollama model. The deterministic pass requires no model. The CLI accepts a version 1 manifest with named cases. Each case declares a source format, local path, native ID, SHA-256 fingerprint, inclusive evidence windows, and reference categories with native locators. Reference annotations stay out of the model request. Model coverage and validation are independent of the vault publication lifecycle.

```powershell
$manifest = 'backend/runtime-cache/session-discovery/gitcthulhu-sfaplus-manifest.json'
.\backend\venv\Scripts\python.exe -B -X utf8 backend/session_discovery.py $manifest --report replay-check.json
.\backend\venv\Scripts\python.exe -B -X utf8 backend/session_discovery.py $manifest --model qwen3:4b --report local-model-locator-comparison.json
```

The report holds bounded excerpts, local source locators and paths. Keep it in the ignored local cache. Optional `--challenge-model` independently analyses the same evidence through a distinct installed local model family. A configured run that fails or is unavailable is reported alongside successful runs and produces a nonzero exit.

The 2026-11-22 pilot replayed all three source fingerprints. Qwen recovered two of four annotated reference points without checks and three with checks. The score matches a reported category and a cited reference locator. It is a regression measurement on the pilot seeds. Human assessment of claim accuracy, false alerts on real clean cases, independent-provider performance and downstream task usefulness remain open. See the [pilot evidence](../VauM/01_Journal/Reviews/2026-11-22%20-%20Offline%20Session%20Discovery%20Pilot.md).
