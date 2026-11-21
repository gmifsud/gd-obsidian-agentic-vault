---
title: Cross-project Decision Knowledge
type: design
date: 2026-11-20
status: draft
direction: agreed
execution_approved: false
tags: [vaum, knowledge-lifecycle, decision-support]
---

# Cross-project Decision Knowledge

## Agreed direction

Vau-M should curate evidence across projects so agents and humans make better decisions in future work. The aim is to improve our approximation of the truth as evidence accumulates. Different constraints and viewpoints can make different approaches the best fit for the same apparent problem. A useful answer states what the evidence supports, where uncertainty remains, and which assumptions would change the recommendation.

## Proposed design

```mermaid
flowchart LR
  A[Distilled session evidence] --> B[Cross-project notes on recurring decisions]
  B --> C[Brief for the current problem and constraints]
  C --> D[Decision and observed outcome]
  D -->|New evidence| B
```

Keep the existing distiller as the way to preserve what a session actually supports. A separate, reviewed Obsidian note would address a recurring decision question and link to evidence from several projects. It would record the competing approaches, what each optimises, where each has worked or failed, and how strong the evidence is. An accepted choice in one project and a measured outcome are different kinds of evidence. A second project can challenge the interpretation without altering the original record. Each source keeps its repository, revision and limitations.

The future task supplies the decision criteria and constraints. The agent uses them to produce a short brief with applicable options, counterexamples, a conditional recommendation and the next check that would most change the decision. Review covers the proposed implications of a specific note revision. A later outcome can strengthen, narrow or overturn those implications.

For example, a durable workflow may fit when operations must resume after a restart and operators need an audit trail. A synchronous flow may fit when work is short and callers can safely retry. The brief should ask about recovery objectives and failure costs when those facts are missing. This example illustrates the output and supplies no project evidence.

## First validation

Gregory observed that skill choice and the specificity of its instructions affect how long a feature or fix takes. He also observed that persisting with the same information after work becomes messy can accumulate technical debt and break repository standards. These are candidate findings to investigate across projects.

| Decision | Evidence to capture |
| --- | --- |
| Which skill fits this task, and what must the brief specify? | Task type, starting repository state, skill and version or exact instructions if available, scope, constraints, acceptance checks and observed result. |
| When should the agent continue, recheck the evidence or hand off to a fresh session? | The first visible sign of drift, the hypothesis in use, repeated attempts, new evidence, scope changes, violated standards and what happened after intervention. |

Start with a real session where the work drifted and a comparable session that stayed on track if one is available. Use the existing distiller to preserve evidence and mark missing skill or timing details as unknown. In the cross-project note, compare time to **verified completion**, including rework or handoff, alongside acceptance results and review findings. Record delays separately where the source makes them observable. Differences in task difficulty, starting state, model or harness limit causal conclusions from historical comparisons.

For a later task, compare the agent's choice with and without the resulting brief under the same problem statement and constraints. A useful brief should identify a skill and the constraints it needs, or recognise a point where a fresh check could settle a failed assumption. If replaying implementation, vary skill selection and session recovery separately. Review the resulting diff against repository rules as well as the functional acceptance checks.

A proposed recovery rule to test is to pause edits when attempts repeat the same assumption without new evidence or the diff starts crossing an agreed boundary. Recheck the current diff, applicable rules and smallest discriminating test. If the session still cannot establish the relevant facts, carry the goal, verified facts and their sources, failed attempts, protected constraints and next check into a fresh session.

Use the pilot to test the note shape and cross-project retrieval before introducing a new schema or automation. This draft extends the direction of [[PRD - Knowledge Lifecycle Correctness]] and leaves implementation subject to explicit approval.

## Proposed wiring for the skill and recovery pilot

The investigation is in [[2026-11-20 - Agent Skill Selection and Session Drift Evidence]]. Its Journal location is outside the current index snapshot. A plain Markdown copy in the Knowledge Base would be classified as legacy and excluded by default review filtering. Current distillation records also have a single source identity. These boundaries explain why saving the evidence does not yet put it in future sessions.

1. **Prepare one decision note.** Summarise the two recurring choices, skill specification and session recovery, in a short note under `25_Knowledge_Base/` with source locators and contrary cases. Separate observations, interpretations and proposed guidance. Gregory reviews the exact text. For the first trial, pin the approved revision in the pilot task brief so usefulness can be tested independently of search.
2. **Use it at two decision points.** At task start, after loading repository rules but before editing, a participating agent consults the brief and records the skill it will use, the evidence required and the acceptance check. After a failed hypothesis, a contradiction between Git and a completion claim, or a proposed edit crossing an agreed boundary, it consults the recovery guidance and chooses whether to continue, recheck or hand off. The decision and next check stay in the session. Repository rules govern the work and any tool authorisation.
3. **Make discovery repeatable after the trial.** If the note proves useful, add explicit eligibility for reviewed cross-project decision notes to the existing Engine and brief surface. Keep a distinct topic scope alongside exact repository lookup. A short instruction in each pilot repository's agent entry point would request the appropriate context at the two decision points. Register the existing MCP adapter for the selected host and bind it to the active vault. Treat unavailable or empty results explicitly and keep retrieved text bounded. Invalidate eligibility on meaningful edits until the revision is reviewed again.
4. **Feed back what happened.** Record the chosen skill and its exact instructions or revision when available, the observed trigger, any recovery decision, and acceptance evidence. An outcome can corroborate, narrow or contradict the note. Propose an update for review with the new evidence linked.

For the initial test, use a real GitCthulhu performance task and ask a fresh agent to propose its first diagnostic step without editing. Compare runs with the same starting revision, task and repository rules, with and without the approved brief. A useful change in behaviour is selecting an interaction-specific measurement and naming what finding would justify the first patch. Test automatic discovery separately with a fresh agent session, then check that an unrelated query and an edited or unreviewed revision stay out of the default brief.

## Research basis for automated discovery

Automated knowledge discovery is part of the intended workflow. The manually investigated GitCthulhu and SFAPlus episodes provide reference examples for evaluating an automated pass. They are a small, selected set with missing skill and timing data. Use comparable successful or recovered episodes and a held-out project when evaluating generalisation.

| Method | Proposed application | Primary research |
| --- | --- | --- |
| Process discovery | Normalise sessions into ordered, source-linked events and group recurring sequences or divergence points. Sequence patterns suggest episodes to inspect. | [Scalable Process Discovery and Conformance Checking](https://link.springer.com/article/10.1007/s10270-016-0545-x) |
| Weak supervision | Use observable checks such as a completion claim followed by a contradictory Git result. Allow a check to abstain when evidence is missing. Keep labels and their evidence attributable to the check. | [Snorkel](https://www.vldb.org/pvldb/vol11/p269-ratner.pdf), [AgentRx](https://arxiv.org/html/2602.02475v2) |
| Learning from experience | Compare different outcomes and extract conditional, reusable guidance. Retain the trigger, evidence, applicability, competing explanations and verification limits. | [ExpeL](https://arxiv.org/html/2308.10144), [Memory Transfer Learning for Coding Agents](https://arxiv.org/html/2604.14004v1) |
| Cross-provider checking | Have a second model independently read selected evidence and identify contradictions or alternate explanations. Keep disagreement visible and measure improvement against an annotated set. | [Replacing Judges with Juries](https://arxiv.org/abs/2404.18796), [Nine Judges, Two Effective Votes](https://arxiv.org/abs/2605.29800) |
| Supervised ranking, if justified | Use reviewed examples to rank episodes or findings for human attention. Evaluate outcomes, time to verified completion and code quality alongside intermediate actions. | [SkillsBench](https://arxiv.org/html/2602.12670), [SlopCodeBench](https://arxiv.org/html/2603.24755), [SWE-Shepherd](https://arxiv.org/html/2604.10493) |

First compare a single-model extraction baseline, evidence checking, and a second-provider pass on the same frozen traces. Score supported claims, missed findings, false alerts on sound episodes, abstentions, and review time. Reference episodes retain native locators and source revisions. Keep proprietary raw traces local and make any transfer of selected excerpts an explicit provider configuration and data-boundary decision.

Proposed output is a candidate finding for the reviewed cross-project note. Rank support, recurrence across independent episodes, and applicability to the current task separately. Record provider agreement and dissent as interpretations of shared evidence. Estimating whether a skill or reset improved completion requires comparable runs from the same task and starting state. Existing distillation and human review remain the publication boundary.
