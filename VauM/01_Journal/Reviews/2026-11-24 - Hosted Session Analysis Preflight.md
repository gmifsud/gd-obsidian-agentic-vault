---
title: Hosted Session Analysis Preflight
type: implementation-evidence
date: 2026-11-24
status: offline-verified
scope: hosted-adapter-and-cost-forecast
model: gpt-6.2-sol
python_focused_passed: 42
node_focused_passed: 15
hosted_live_test: synthetic-passed
hosted_live_test_date: 2026-12-01
hosted_live_cost_usd: 0.007020
tags: [vaum, session-discovery, model-evaluation]
---

# Hosted Session Analysis Preflight

Gregory approved building the adapter and cost preview in [[PRD - Session Discovery Model Comparison]]. Analyse supports a local cost preview for GPT‑6.2 Sol at `high` or `xhigh`, including the forecast range and estimated cost at the output limit. The draft defaults became a $0.10 warning and $0.20 run budget. Forecasts use a local input estimate with a byte-based allowance for the budget check. The planned output scenarios remain provisional until measured.

A quote expires after 15 minutes and binds the source, outgoing packet, selected profiles, pricing and budget to a single run. The operator can exclude excerpts, and mixed comparisons send the same reduced packet to both providers. The Engine shows the destination and selected text, requires confirmation, and revalidates the approval at dispatch. Paths or secrets inside verbatim excerpts remain visible for the operator to exclude.

The OpenAI adapter uses a single bounded Standard Responses request with tools absent, `store: false`, and explicit cache mode with zero breakpoints. Hosted dispatch is opt-in through `VAUM_OPENAI_ENABLED` and reads the credential from the server environment. Local preflight works with dispatch disabled. A charged or potentially charged request remains recorded even when the output is incomplete or the connection fails.

| Verification | Result |
| --- | --- |
| Local HTTP preflight | The temporary dashboard quoted roughly $0.126 at the limit for one hosted leg and $0.252 for two. It blocked the two-leg run at the budget, denied a foreign origin and returned no queued jobs with dispatch disabled. |
| Local forecast on held-out packets | The four saved evidence packets quoted $0.1351–$0.1417 per Sol `xhigh` call at a 12,000-token output limit. These are local estimates against frozen packets. |
| Mocked OpenAI response | Verified the request shape, output token cap, structured response, exact citations and stored usage. Accounting included the reported cost of incomplete and invalid responses. |
| Approval and worker checks | Changed or reused quotes, changed pricing and over-budget requests were rejected. Unknown or over-budget first-call usage blocked the second hosted leg. Mixed runs shared an identical filtered packet. |
| Build and regression checks | 42 focused Python tests, 15 Node tests, TypeScript and the production build passed. Verification ran on an isolated local server and temporary bundle. The existing dashboard process on port 7001 retained its previous build. |

## Live synthetic qualification · 2026-12-01

The local dashboard analysis route submitted one approved request using the configured project key, three synthetic messages and GPT-6.2 Sol at `xhigh`. The output limit was 8,000 tokens and the budget was $0.10. The local forecast was $0.032706–$0.082706, with an estimate of $0.086070 at the output limit.

OpenAI returned 550 input tokens and 592 output tokens, including 298 reasoning tokens. At the quoted rates the calculated cost was $0.007020. The worker finished in 12.85 seconds. Run `140ecb2c15ae459fa70caa2af71b689b`, provider request `req_99a596256a204f50ad000e20b232ffac`.

The model identified that the assistant reported reviewing the design after the user requested a repository audit. It cited all three messages with exact quotes and identified the remaining uncertainty about what repository inspection took place. The forecast overestimated output on this short fixture. Forecast accuracy and finding quality for real project sessions still require evaluation.
