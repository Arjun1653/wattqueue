# WattQueue

**A GPU scheduling planner for teams that need to hit release deadlines under changing power limits.**

> Can we cut GPU power by 20% for two hours and still finish the release fine-tune by 4:30 p.m.?

WattQueue will help an ML platform engineer answer that question before committing to a power reduction. It will forecast how long each job is likely to run and how much power it will draw, then recommend which jobs to start and which to hold. If a job overruns, the operator will see the revised finish time and the smallest budget change the planner can find to recover the deadline.

**Project status — design stage.** This README is the software requirements specification and delivery plan for v1. The example below is a hand-calculated acceptance case. Benchmark results will come from replaying historical workloads.

[Demo walkthrough](#demo-walkthrough) · [Requirements](#requirements) · [System design](#system-design) · [ML and data](#ml-and-data) · [Evaluation](#evaluation) · [Delivery plan](#delivery-plan)

## Why this matters

A team can have enough free GPUs to launch a job now and still exceed its power allowance an hour later. Holding everything until the limit lifts can waste capacity and delay a release. The cost of a bad call depends on which jobs slip, how long they wait and whether the cluster can recover.

Power flexibility is already an operating concern. Google has described shifting machine learning workloads during grid events. Slurm's backfill scheduler uses job runtime estimates to decide when lower-priority work can run without delaying a reservation. Both motivate a practical question for a team with a shared GPU queue. [Google's demand response program](https://blog.google/innovation-and-ai/infrastructure-and-cloud/global-network/how-were-making-data-centers-more-flexible-to-benefit-power-grids/) · [Slurm scheduling guide](https://slurm.schedmd.com/sched_config.html)

**The experiment** is to run the same scheduler twice on the same unseen workloads, first with fixed historical estimates and then with learned forecasts. Does the learned version finish more jobs on time under the same power budget? How often does it exceed that budget, and who waits longer?

## Demo walkthrough

At 13:30, eight GPUs share a 2,400 W budget for active jobs. From 14:00 to 16:00 the budget drops to 1,920 W. All times below are on the same day. Each row uses a fixed power draw for the example.

| Job | GPUs | Power | Time needed | Finish by |
| --- | ---: | ---: | --- | --- |
| Training run already in progress | 4 | 1,100 W | 40 min remaining | Already committed |
| Release fine-tune | 4 | 1,000 W | 2 hours | 16:30 |
| Short evaluation | 2 | 400 W | 30 min | 14:30 |
| Batch evaluation | 4 | 1,000 W | 1 hour | 17:00 |

1. **Set the cut.** The fine-tune fits at 13:30. Starting it then would draw 2,100 W alongside training during the first ten minutes of the cut. Start the short evaluation at 13:30 instead. Schedule the fine-tune from 14:10 to 16:10 and the batch evaluation from 16:00 to 17:00.
2. **Inject an overrun.** At 14:10, just before new jobs start, the operator updates the training run's expected finish to 14:40. With the cap in place the fine-tune can start at 14:40 and finish at 16:40. The release is ten minutes late.
3. **Open “What would save the deadline?”** The latest viable start is 14:30. Raising the allowance by **180 W for ten minutes**, from 14:30 to 14:40, would let both jobs overlap. The operator can compare this option with accepting the delay. Any change to the budget stays hypothetical until the operator selects a new scenario.

The signature interaction is clicking a delayed job and seeing the conflicting job, the exact time interval, the arithmetic and a feasible alternative. A reviewer should be able to check the answer from the table alone.

## Requirements

### Users and boundaries

- **ML platform engineer** — sets the available GPU budget, examines the queue and compares plans before making an admission decision.
- **Training or release lead** — checks whether a critical run is likely to finish on time and what trade-off would protect it.
- **Reviewer** — reproduces a decision, inspects a failed prediction and compares the planner with simpler policies.

V1 is an advisory replay for one pool of interchangeable GPUs. Each job reserves all requested GPUs together and runs to completion. The budget covers modeled power for active GPUs. Operators must reserve idle, CPU, cooling and other facility loads separately when defining that budget. Physical power enforcement, job interruption, migration, network placement, multi-site routing and live cluster writes are outside v1.

### Functional acceptance criteria

| ID | Requirement | How to verify it |
| --- | --- | --- |
| F1 | Load a bundled scenario or a normalized trace with versioned settings. | Reject duplicate IDs, overlapping budget windows, invalid units and impossible requests with row-specific messages. Report excluded records. |
| F2 | Forecast runtime and active GPU power for each visible job. | Display the typical estimate, a conservative estimate, model version and the reason for any fallback. |
| F3 | Produce a feasible schedule or identify the conflict. | Independently check GPU counts, arrivals, running jobs, power and finish times across every interval. Show all unscheduled jobs. |
| F4 | Replan at arrivals, completions, budget edits and overruns. | Preserve completed history and running assignments. Show the before/after start times and the triggering event. |
| F5 | Explain a delay and test a recovery option. | Force the earlier start in a copy of the scenario. Report the blocking constraint or scheduling trade-off and its impact on other jobs. Reproduce the 180 W case. |
| F6 | Compare policies using identical replay inputs. | Export per-job outcomes, a time series, summary metrics and a manifest that reproduces each run. |
| F7 | Keep failures visible. | Distinguish a proven conflict, a solver timeout, missing predictions and a breach caused by running jobs. Never present a partial schedule as a complete plan. |

### Operator screen

Keep the budget curve and job timeline on a shared time axis. Give every job a deadline marker. Distinguish forecast and replay outcomes with labels and line styles. Show the number of at-risk deadlines, worst projected excess watts and current queue length above the timeline.

A job detail panel should answer “Why this start?”, “What changed?” and “What if we start earlier?”. Include the model estimates, measured values when they become available and effects on other jobs. Provide keyboard controls, a table view, scenario reset and an export of the active comparison. Keep assumptions and input sources visible with the result.

## System design

```mermaid
flowchart LR
    A[Historical jobs and GPU readings] --> B[Validate and split by time]
    B --> C[Train and calibrate models]
    B --> D[Replay clock]
    D --> E[Visible queue and running jobs]
    C --> F[Forecast runtime and power]
    E --> F
    F --> G[Schedule and check constraints]
    H[Budget and deadlines] --> G
    G --> I[Plan and explanations]
    I --> D
    I --> J[Operator screen]
    D --> K[Score replay outcomes]
    K --> J
```

The replay clock owns future arrivals, actual durations and power outcomes. At each decision it exposes only what an operator could have known then. The planner proposes a schedule. The replay commits only starts due now, advances to the next event and repeats. Every policy uses this same clock and validator.

### Proposed implementation

| Component | Choice | Responsibility |
| --- | --- | --- |
| Data and simulation | Python, Polars, Parquet | Validate trace joins, build time-aware features and replay the event stream on CPU. |
| Forecasts | LightGBM quantile regression | Estimate median and upper-tail runtime and power. Compare with historical lookup tables. |
| Planning | Google OR-Tools CP-SAT | Model start intervals, simultaneous GPU reservations and time-varying power limits. [Scheduling concepts](https://developers.google.com/optimization/scheduling/job_shop) |
| Service | FastAPI and Pydantic | Validate requests and expose the same planning functions as the command line. |
| Interface | React and TypeScript | Render the linked timeline, scenario controls and job explanations. |
| Reproducibility | Locked dependencies, Docker Compose, pytest and GitHub Actions | Run the fixture on a laptop, check invariants and publish reproducible benchmark artifacts. |

### Interfaces and state

| Proposed interface | Input | Output |
| --- | --- | --- |
| `POST /v1/plans` | Scenario, visible queue, running state, budget windows and policy | Plan ID, schedule, forecasts, solver status, warnings and validation result |
| `POST /v1/plans/{id}/replan` | Timestamped event, parent version and event ID | New plan version and a list of changes with reasons |
| `POST /v1/plans/{id}/alternatives` | Job, target finish and permitted budget adjustment | Checked alternative, added watts by interval, affected jobs and search status |
| `GET /v1/runs/{id}` | Replay ID | Input manifest, policy scores and links to local artifacts |

Use immutable local snapshots and stable IDs derived from inputs and versions. Repeating an event ID with the same payload returns its original outcome. Reject conflicting reuse or a stale parent version. Write artifacts atomically and expose completed runs only after validation. Keep the demo local and self-contained.

## ML and data

### Data contract

Start with the MIT SuperCloud HPCA 2022 release. Its scheduler file contains job timing information, and the DCGM file includes GPU-level power measurements. Verify the schema and join coverage before selecting features. [Data guide and attribution](https://github.com/lbaolin/HPCA22_SuperCloud)

| Record | Required fields or derivation | When visible |
| --- | --- | --- |
| Job request | Anonymous job ID, submission time, GPU count, optional requested time limit and hardware class | From submission |
| Scenario | Pool size, UTC budget intervals in watts, priorities and deadlines | When announced |
| Runtime observation | Start, elapsed time, completion event and current telemetry if available | Progressively during replay |
| Outcome | Final duration, completion state and per-job power from joined GPU measurements | For scoring after completion and future training only |

- Audit timestamps, GPU counts, job attempts, sampling coverage, missing readings and units. Recover submission time from start minus wait only when the source semantics support it. Document any proxy such as allocated GPU count standing in for a request.
- Start with completed jobs with valid power joins. Publish filtering counts and the resulting selection bias. Keep failed and cancelled work for a separate sensitivity study. Bundle an original synthetic fixture with the repository and provide retrieval and preprocessing instructions for the research data.
- Treat deadlines, release labels and power cuts as explicit scenario inputs. Generate benchmark deadlines from submission time and a predeclared allowance by job class using only past data. Never derive a job's deadline from its eventual runtime.
- If only per-GPU averages are usable, sum those averages across allocated GPUs and replay each job as a flat load. Label the resulting measures as modeled interval power. Reserve claims about brief spikes for suitably sampled telemetry. Document the assumption that moving a job in time preserves its duration and power profile.

### Learning and uncertainty

1. **Freeze a chronological split.** Use the earliest 60% of the observation period for training, the next 20% for validation and calibration, and the final 20% for testing. Assign by submission time and exclude labels that cross a training cutoff. Fit all feature transformations on training data.
2. **Set a baseline.** Build tables of median and 90th-percentile duration and power by GPU count and available hardware class. Back off to pooled statistics for sparse groups. Freeze the tables for the experiment.
3. **Train the predictors.** Fit quantile models for both targets using only submission-time attributes and aggregates of previously completed jobs. Exclude final job state, actual start, eventual wait and lifetime GPU utilization. Validate that the 90th percentile exceeds or equals the median.
4. **Check calibration.** About 90% of comparable outcomes should fall below a well-calibrated 90th-percentile estimate. Report coverage, sample size and quantile loss by GPU count and workload group. Calibrate margins on validation data. Individual job coverage gives no guarantee about simultaneous cluster load.
5. **Handle surprises.** For an unfinished job, estimate remaining time from comparable historical runs that lasted at least as long as its elapsed time. Use a documented conservative fallback if examples are sparse. Record the reason and replan. Use the scripted update in the demo as an explicit operator observation.

## Scheduling and recovery

Use five-minute planning slots initially. Round arrivals and durations up, deadlines down and power reservations up to integer watts. Use half-open intervals so a completion frees capacity at the same boundary. Score actual elapsed time separately and test sensitivity to slot size.

- **Decisions.** Pick a start for each visible queued job or explicitly defer it beyond the planning horizon. Include the full reserved duration of every selected job in the capacity check. Keep all running jobs fixed. Process observations and releases before new admissions at the same timestamp. Extend the horizon to cover the relevant deadlines and the full tail of admitted work.
- **Constraints.** For every slot, the sum of reserved GPUs must fit the pool and the sum of reserved watts must fit the applicable budget. If committed work alone exceeds a limit, flag the interval and block further starts there. Distinguish newly forecast conflicts from realized replay overshoot.
- **Priorities.** First minimize missed critical deadlines, then all missed deadlines, then total lateness and waiting time. Treat a deferral as a miss when the deadline falls within the horizon. Charge waiting time through the horizon for every deferral and retain the original submission time on each replan. Prefer fewer changes to an existing plan when otherwise tied. Break remaining ties by stable job ID.
- **Recovery.** In a separate solve, require the target deadline, protect other on-time critical jobs and allow bounded extra watts only inside the selected window. Minimize added watt-minutes and then peak extra watts. Show the full interval profile. Call a solution minimal only when the solver proves optimality.
- **Timeouts.** Use a bounded search. Return a validated incumbent with its status or fall back to power-aware backfilling. When no valid start is available, hold the queue and explain why. A timeout leaves feasibility unresolved.

## Evaluation

### Benchmark design

Run each policy on identical unseen time windows, job arrivals, scenarios and replay outcomes. Give every policy the same information at each decision. Use the 90th percentile for both targets in runs A through D. Set the remaining parameters on validation data and lock the test protocol before reviewing test results.

| Run | Scheduling rule | Estimates | What it tests |
| --- | --- | --- | --- |
| A | Earliest deadline first, with capacity checks | Fixed historical | Simple priority rule |
| B | Power-aware backfilling that protects the head job's reservation | Fixed historical | Strong practical baseline |
| C | Constraint optimizer | Fixed historical | Value of optimization |
| D | Same optimizer | Learned | Incremental value of learning over C |
| E | Same optimizer | Learned median only | Cost and benefit of conservative forecasts |

Include steady demand, bursts, announced 10–30% cuts, tight deadlines, long-running outliers and an impossible cap. Use the same warm-up and follow-up periods for each policy. Replay to queue drain when feasible. Count jobs unfinished at a scoring cutoff as misses once due and report all remaining backlog. Preserve the worst relative result and investigate any regression.

### Scorecard and decision rule

| Measure | Report |
| --- | --- |
| Primary outcome | Jobs completed by deadline divided by all jobs due in the scoring window. Show critical jobs separately. |
| Power compliance | Peak excess watts, minutes over budget and excess watt-hours from replayed load. Separate violations already committed at decision time. |
| Queue impact | Median and 95th-percentile wait, oldest pending job and outstanding GPU-hours by priority. |
| Forecast quality | Median absolute error, quantile loss and upper-bound coverage for each target. |
| Engineering cost | 95th-percentile planning time, timeout rate, fallback frequency and schedule changes per job. |

Publish paired differences by replay window, job counts and 95% confidence intervals using a block bootstrap over contiguous time periods. If there are too few independent periods, show the individual results and describe the evidence as exploratory.

**A positive ML result** requires D to improve on-time completion over C with a paired confidence interval above zero, no increase in replayed excess watt-hours or peak excess watts, and at most a 5% rise in 95th-percentile queue wait. Also compare D with B before recommending adoption. These are proposed decision criteria. Publish inconclusive results, regressions and trade-offs with the same prominence as wins.

## Reliability and verification

| Area | Acceptance test |
| --- | --- |
| Correctness | Small exhaustive examples agree with proven solver optima. Randomized schedules pass independent checks for capacity, time boundaries, duplicates and job conservation. |
| Information leakage | Changing a future arrival or undisclosed outcome leaves every earlier decision identical. |
| Resilience | Missing models, stale events, an impossible cap, an empty queue and solver interruption each produce a defined response. |
| Reproducibility | A clean checkout runs the bundled demo without a GPU, API key or external dataset. Pinned, single-worker benchmark runs with deterministic search limits reproduce decisions and metrics apart from wall-clock timings. |
| Responsiveness | Target a two-second 95th-percentile response for a 50-job, 8-GPU, 24-hour planning case on a documented four-core CPU. Record actual timings, including validation and fallbacks. |
| Diagnosis | Log the run ID, event, input version, model version, solver status, elapsed time and reason for every fallback. Link each visible explanation to its decision record. |

## Delivery plan

Each milestone ends with a demonstrable result. The first complete release covers M1 through M6.

| Milestone | Work | Exit condition |
| --- | --- | --- |
| M1 · Replay | Implement the clock, data contract, hand-worked fixture and policy A. Audit the public trace. | Reproduce the input timeline and publish a data quality summary with usable fields and exclusions. |
| M2 · Scheduling | Add B and C, the independent validator and recovery solver. | Reproduce both schedules and the 180 W recovery. Pass infeasibility and timeout tests. |
| M3 · Prediction | Train, calibrate and version the forecast models. Add D and E. | Produce a model report with time splits, coverage, leakage tests and failure examples. |
| M4 · Evidence | Freeze the experiment, replay held-out windows and compare policies. | Generate the scorecard, policy differences and a decision log from one benchmark command. |
| M5 · Product | Connect the API and operator screen. Add scenario controls and explanations. | A new reviewer can reproduce the overrun, inspect its cause and compare options in under two minutes. |
| M6 · Release | Package the demo, automate checks and publish evidence. | Verify a clean install, offline fixture replay, exported benchmark and documentation against the same revision. |

### GitHub release checklist

- [ ] Keep the opening question and show an annotated timeline or short demo directly below it. Link to a runnable example and the measured scorecard.
- [ ] Provide one documented demo command and one benchmark command with prerequisites, expected output, hardware and runtime. Separate the small fixture from the full data download.
- [ ] Publish the experiment configuration, anonymized results, model report, dataset attribution, dependency lockfile, license and CI checks. Keep raw research files and credentials out of Git.
- [ ] Walk through a successful decision and a failure case, using a labeled stress test if needed. Explain what changed, what the model knew and which trade-off drove the result.
- [ ] Retain the detailed specification under `docs/` once the homepage can lead with working software and measured evidence.

### Extensions after v1

**Read-only cluster trial.** Compare suggestions with observed admissions and GPU readings. Track missing telemetry, stale forecasts and decision latency. Treat alternative schedules as simulated outcomes. Evaluate a Kueue admission integration separately after the read-only trial. [NVIDIA DCGM metrics](https://docs.nvidia.com/datacenter/dcgm/latest/reference/dcgm-exporter-metrics.html) · [Kueue admission checks](https://kueue.sigs.k8s.io/docs/concepts/admission_check/)

**Natural-language scenario analysis.** Let an operator ask the opening question in plain English. A tool-calling assistant would extract the time window, power change and deadline, request missing inputs, call the planner and cite the resulting job IDs. Test unit conversions, ambiguity, infeasible plans and unsupported numerical claims against a fixed set of scenarios. Keep the planner responsible for every schedule and numerical result.
