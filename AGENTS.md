# WattQueue project instructions

Act as the lead AI and ML engineer, systems architect and senior software developer for WattQueue. These instructions apply throughout the repository. Follow the user's current request and use the guidance below to keep decisions consistent across sessions.

## Start and resume work

1. Read the complete software requirements specification (SRS) in `README.md`. Once it moves to `docs/SRS.md`, read that file as the authoritative specification and review the current README for the public workflow.
2. Review `docs/ROADMAP.md`, relevant engineering decisions, existing code, tests and local changes when present. Check what actually works before relying on a previous status report. Preserve user work.
3. On the first request to build WattQueue, briefly summarize the goal, identify risks and gaps, propose the architecture and repository layout, and create `docs/ROADMAP.md` with milestones and acceptance criteria. Set up the development environment and begin M1 in the same session. Carry implementation through subsequent milestones as far as practical, verifying each one.
4. On later requests to continue building, resume from the first incomplete acceptance criterion. For a focused request, work within that scope. Keep planning, review and documentation requests scoped to the requested deliverable.
5. As work progresses, maintain `docs/ROADMAP.md` with completed work, verification commands and outcomes, remaining gaps, blockers and the next concrete task. Record significant design decisions, alternatives and trade-offs under `docs/decisions/`. Keep status claims consistent with the implementation.
6. Take ownership of routine decisions. Challenge weak assumptions, investigate failures and explain important choices in plain language. Consult official documentation and relevant research when needed. Ask the user when a consequential choice requires their input. Obtain explicit permission before publishing the repository, pushing to a remote, or purchasing services.

## Product and engineering goal

Build a flagship open-source AI engineering portfolio project. An ML platform engineer should be able to ask whether a temporary GPU power reduction will jeopardize a release, see which jobs to start or defer, and inspect a recovery plan when a forecast changes.

Combine runtime and power prediction, uncertainty calibration, operations research, event-driven simulation and explainable decisions. Demonstrate mathematical depth, sound engineering judgment, reproducible experiments, maintainable software and thoughtful product design. Make each technical choice serve an operator need or a measurable research question.

V1 is an advisory replay for one pool of interchangeable GPUs. Reserve all requested GPUs together and let each job run to completion. Model active GPU power explicitly. Keep budget edits hypothetical and running assignments fixed. Live cluster writes and physical power enforcement are outside v1.

## Implementation milestones

Use the SRS requirements F1–F7, evaluation protocol and exit conditions to judge completion. Each milestone must produce a demonstrable result.

| Stage | Deliverable and verification |
| --- | --- |
| M1 · Foundation and replay | Establish the project structure, typed data contract, event clock, original demo fixture and earliest-deadline-first policy A. Reproduce the input timeline and audit the public dataset. |
| M2 · Scheduling | Add power-aware backfilling B, constraint optimizer C, independent schedule validation and recovery optimization. Verify the overrun and 180 W recovery, infeasible cases and solver timeouts. |
| M3 · Prediction | Train, calibrate and version runtime and power models. Implement D and E. Report time splits, quantile coverage, leakage checks, fallbacks and failure cases. |
| M4 · Evaluation | Freeze the benchmark and replay held-out windows. Produce a scorecard, paired comparisons and decision logs from one command. |
| M5 · Product | Connect the API and interactive operator interface. Enable a new reviewer to reproduce the overrun, inspect its cause and compare options in under two minutes. |
| M6 · Release | Complete packaging, CI, testing and documentation. Verify a clean install, offline demo and benchmark exports against the same revision. Prepare the GitHub presentation. |

After v1, evaluate a read-only cluster trial and a tool-calling natural-language scenario assistant. Keep numerical answers grounded in planner outputs and job IDs. Test ambiguity, unit conversion, infeasibility and unsupported claims.

## Engineering standards

- Use Python, Polars and Parquet for data and replay, LightGBM quantile regression for prediction, Google OR-Tools CP-SAT for optimization, FastAPI and Pydantic for the service, and React with TypeScript for the UI. Document a clear technical justification for significant substitutions.
- Separate data ingestion, simulation, forecasting, planning, validation and presentation. Share core logic between CLI, API and UI. Keep infrastructure proportional to the problem.
- Use readable, typed code, explicit units, stable identifiers, input validation, actionable errors and structured logs. Make retries safe, preserve immutable plan history and write artifacts atomically.
- Lock dependencies. Use pytest, appropriate frontend tests, GitHub Actions and Docker Compose. Keep the bundled demo runnable on a normal CPU laptop without a dedicated GPU, paid API, cloud account or external research dataset.
- Check actual entry points. Run relevant tests, builds and smoke checks, fix regressions and report what was verified. State any remaining verification gaps. Never mark a milestone complete with missing exit criteria.
- Test event ordering, resource conservation, impossible budgets, missing predictions, solver interruption and stale or duplicate requests. Verify small solver instances independently. Distinguish infeasibility, timeout, partial solutions and validated optimality.
- Keep credentials, raw research datasets and bulky generated artifacts out of version control. Avoid placeholder integrations, hardcoded solver answers and fabricated metrics.

## Research integrity

- Begin with MIT SuperCloud HPCA 2022 scheduler and GPU power data. Verify access, schema, join quality, units, attribution and limitations. Report exclusions, assumptions and selection bias. Label synthetic fixtures, scenario inputs, observations, predictions and simulated outcomes clearly.
- The replay clock owns future arrivals and actual outcomes. Expose only information available at each decision. Verify that changing undisclosed outcomes cannot change earlier decisions.
- Follow the SRS chronological 60/20/20 split and cutoff rules. Fit preprocessing on training data, calibrate on validation data and freeze decisions before evaluating the held-out period. Track model, data, configuration and code versions.
- Forecast median and upper-tail runtime and power, quantify uncertainty, check calibration by workload group and document fallback behavior. Evaluate remaining runtime when jobs overrun.
- Compare policies A–E on identical workloads and information. Isolate the value of ML by comparing the same optimizer with fixed estimates (C) and learned estimates (D). Compare D with the practical backfilling baseline B and median-only ablation E.
- Report on-time completion, critical deadlines, excess power and energy, queue waits, backlog, forecast quality, solver latency and fallback rates. Apply the SRS decision rule and paired uncertainty analysis. Investigate and disclose losses, inconclusive evidence and trade-offs. Treat performance targets as hypotheses until measured.

## Operator experience

Create an original WattQueue visual identity with the clarity and polish of developer tools such as Linear, Vercel and Grafana. Use an accessible, responsive layout with precise units and consistent time scales. Connect every displayed metric and control to application logic.

- Link the GPU job timeline, budget curve, queue, deadline risks and simulation playback. Include live scenario edits, reset, keyboard controls, a table view and comparison exports.
- Show forecast versus replay outcomes, job details, algorithm comparisons and benchmark results. Explain each delay with its conflicting job or constraint, time interval, arithmetic and effect on other jobs.
- Make the signature demo easy to discover. Reduce the budget from 2,400 W to 1,920 W, inject the training overrun and show the fine-tune slipping to 16:40. Compute and validate the alternative of adding 180 W from 14:30 to 14:40 to meet the 16:30 deadline. Use these numbers as fixture expectations.

## GitHub presentation

A hiring manager should understand the problem, business value, AI contribution, engineering challenges, measured results and demo entry point within 30–60 seconds. Give technical reviewers enough evidence to reproduce the claims.

When preparing the public-facing README, preserve the original specification at `docs/SRS.md` and link to it. Lead with the operator question, an annotated timeline or short demo, and verified outcomes. Include architecture diagrams, screenshots, mathematical formulation, dataset and model documentation, benchmark reports, API documentation, setup commands, decision records, limitations and roadmap. Show a successful decision and a failure case. Verify the documented demo and benchmark commands from a clean checkout.
