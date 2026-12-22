# Implementation roadmap

The SRS in docs/SRS.md governs acceptance. Verify the synthetic decision and the historical experiment independently.

| Stage | Acceptance and evidence required |
| --- | --- |
| M1 | Reject malformed scenarios. Replay announcements and completions before admissions. Demonstrate EDF and test hidden-outcome isolation. Reproduce the four-job fixture. Count usable and excluded MIT jobs, check keys, timing, units and GPU coverage. |
| M2 | Compare head-reservation backfilling and a CP-SAT optimizer. Validate full-tail capacity independently. Preserve running work, identify infeasibility and handle interruption. Reproduce 16:40 and the proven minimum 1,800 W-min recovery. Check tiny instances by enumeration. |
| M3 | Freeze chronological training, calibration and evaluation periods. Compare pooled and grouped historical quantiles with LightGBM. Verify feature availability, censoring, coverage, remaining-time fallbacks and model versions. |
| M4 | Freeze scenarios and deadlines before opening held-out results. Replay A–E on identical inputs. Export paired window metrics, bootstrap intervals, manifests, decision logs and the worst regression. Apply the SRS decision rule. |
| M5 | Share the CLI core with FastAPI. Persist immutable, retry-safe plans. Connect a React/TypeScript operator screen with a linked budget and timeline, playback, keyboard controls, table and scenario comparison. Time the two-minute walkthrough. |
| M6 | Verify Docker Compose, CI, clean installation, offline fixture and benchmark exports at the same revision. Preserve this SRS before replacing the homepage. Publish only with permission. |

## Architecture

Keep typed contracts, the outcome-owning event clock, planning, independent validation and the research-data adapter under `src/wattqueue/`. Package the small fixture with the CLI. Keep regression tests in `tests/` and design rationale in `docs/decisions/`. Add forecasting, evaluation, API and `web/` as their milestones acquire executable entry points.


## Verified implementation checkpoint

| Stage | Status and evidence |
| --- | --- |
| M1 | Replay, typed scenario, synthetic fixture, strict EDF and aggregate source inventory verified. See [DATA.md](DATA.md) for the 44,997 rows surviving the quality gates, assumptions and missing coverage. Research normalization and use permission are distinct from this inventory. |
| M2 | Fixture schedules, independent interval checks, protected critical deadlines, infeasible bounded recovery, interrupted solver fallback and tiny exhaustive cases exercised. The release recovery is optimal on the fixture. The four-core affinity study met the two-second target on two synthetic queues. Stability across independent bursts and arbitrary forced-start explanations still need work. |
| M3 | Partial. CPU LightGBM, group baselines, split/censor logic, upper calibration, conditional residuals and C/D/E wiring exercised on synthetic Parquet. MIT remains the target by operator decision. Historical training, grouped held-out errors and failure analysis await permission and normalization. |
| M4 | Post-run deadline, backlog and realized excess-power integration implemented. Frozen experiments, complete metrics, block bootstrap and comparison exports remain open. |
| M5 | CLI exposes the local replay and recovery. API, retry-safe persistent plan history and operator UI remain open. |
| M6 | Local Git initialized, dependencies locked, CI workflow authored and offline Docker demo exercised. The hosted backend checks passed for sweep commit 61502bc. Full benchmark exports, clean-checkout verification and release presentation remain open. |

### Verification commands

- `uv run --extra research pytest -q` covers malformed inputs, the signature replay, leakage, reservation backfill, solver interruption, exact recovery, critical protection, exhaustive optima and the synthetic training path.
- `uv run --extra research ruff check src tests` checks source and tests.
- `wattqueue demo` on Windows and `docker compose run --rm --build demo` on Linux reproduce 16:10, 16:40 and 16:30. The last result appears only in the hypothetical alternative.
- `wattqueue replay src/wattqueue/demo.json --policy C` records three of four fixture jobs on time, zero of one critical release on time, and zero realized excess watt-hours on the unmodified cap.
- `wattqueue audit data/raw` reproduces the source inventory and file digests. Raw data and generated models stay outside Git.

### Resume here

Keep historical MIT training and scheduling experiments pending explicit source permission. Once permitted, reconcile scheduler elapsed time with DCGM execution seconds, audit per-device sampling duration and freeze the normalization and temporal split manifest before fitting historical models. The frozen-budget validation on fresh mixed queues missed the latency and quality targets. Keep 0.2 experimental. Bounded release met the single-critical-arrival criteria but missed 13 critical arrivals on the three-critical-arrival panel. Next, use the recorded failures to diagnose whether the shared release limit, placement order, or residual scheduling drives each miss. Evaluate the price of limiting individual displacement before testing any revised rule on another fresh panel.

### Performance diagnostic

The original single-run diagnostic used a seeded 50-job, eight-GPU, 24-hour scenario. An initial diagnostic produced a feasible incumbent with only five scheduled jobs before the deterministic search budget ran out. Supplying the backfill assignments as solver hints raised this to 50 in the measured run. The updated model took **8.44 seconds** on Windows, Python 3.12.16, Intel Core i5-13420H (12 logical CPUs), with one solver worker. Solver calls took 5.57 seconds and construction, validation and other Python work took 2.87 seconds. This single measurement exceeded two seconds. The SRS four-core p95 target still needs a repeated, hardware-controlled test.

Local verification finished with **18 passing tests** and clean Ruff checks. The rebuilt offline Linux container reproduced the same fixture. The subsequent paired-comparison push passed GitHub Actions.

### Paired solver experiment

On the same 50-job workload, the interval formulation reduced measured p95 from 11.62 s to 4.53 s over 20 paired repetitions. Planned wait fell from 17,235 to 13,255 job-minutes. Both produced validated schedules with 50 on time, including five critical jobs. Both proved the 180 W, ten-minute recovery on the separate release fixture. The two-second target remains open.

Reproduce with `uv run --locked python scripts/profile_planning.py --pairs 20`. The full suite passed 26 tests, and the demo CLI reproduced the expected recovery. See the [experiment decision and protocol](decisions/0002-interval-solver-experiment.md) and [per-run samples](experiments/solver-latency.csv).

### Four-core binding-cut sweep

The process was pinned to four verified physical cores. The uncut control exceeded the reduced allowance by up to 445 W. At 0.2 deterministic time units the interval planner achieved 1.108 s p95 under the binding cut with the same job starts as the 3.575 s full-budget run. All 50 jobs met their deadlines, including all five critical jobs. On the original workload the 0.2 run achieved 0.969 s p95. The selected allowance also proved the 180 W recovery. The full suite passed 26 tests and lint and formatting checks passed.

Run `uv run --locked python scripts/sweep_interval.py --rounds 20` on 64-bit Windows. See the [sweep protocol and results](experiments/interval-budget.md) and [individual measurements](experiments/interval-budget-samples.csv).

### Fresh-seed confirmation

Compared frozen 0.2 and 1.0 interval allowances on 24 mixed running/queued workloads with tighter deadlines and a verified four-core affinity. The 0.2 plan reached 2.200 s p95 against 6.582 s at 1.0. It preserved critical on-time job IDs across all seeds but lost 39 other reference on-time jobs and gained 11. Pooled p95 wait rose from 680 to 720 minutes. This limits the favorable conclusion from the original sweep to its tested workloads.

Run `uv run --locked python scripts/validate_interval_budget.py` on 64-bit Windows. All 26 existing tests passed. Independent recalculation from the per-job output confirmed deadline, deferral and wait counts and both latency percentiles. See the [results and protocol](experiments/mixed-queue-validation.md).

### Stage traces and deadline-aware initial scheduling

Both diagnostic cases exhaust the ordinary-miss objective before reaching lateness or waiting. A constructive hint and a feasible completion pass at allowance 0.1 eliminated deferrals and restored the eight diagnostic jobs' deadlines. On independent seeds 32001–32024 the candidate reached 1.390 s p95 (0/48 over two seconds). It met 1,021 deadlines and deferred no jobs. The original 1.0 comparator met 1,028 and deferred 32. Critical on-time identities matched. Strict overall deadline preservation failed; the candidate remains experimental. All 28 tests passed, including stage reporting and validated-hint fallback. GitHub Actions passed for the published fresh-seed study at `ef0622c`.

See the [diagnosis, experiment commands and results](experiments/solver-stage-diagnosis.md).

### Reservation protection through replanning

On 24 synthetic overrun-and-arrival workloads, protected 0.1 reached 0.928 s p95 and retained all 801 selected exact starts and deadlines. Compared with unprotected 0.1, it gained 48 and lost 114 planned deadlines, including 13 critical arrivals lost. The original 1.0 reference met 78 more deadlines net but took 6.273 s p95 and deferred 61 jobs. One seed has an unavoidable committed power breach after the overrun; no new admission may overlap it. The full suite passed 31 tests and Ruff passed. The default planner was not changed. See the [protocol, cohort trade-offs and linked samples](experiments/reservation-protection.md).

### Critical arrivals with bounded reservation release

The [fresh-seed study and paired exports](experiments/critical-arrival-results.md) cover 24 events and 192 calls. Bounded release met all 24 critical-arrival deadlines versus 16 under full protection. It retained 808/816 selected exact starts, including all 82 critical promises, at 1.009 s p95. All eight displaced ordinary jobs missed their deadlines. The full suite passed 32 tests. The rule is experimental.

### Three critical arrivals per burst

The [frozen panel, results and exports](experiments/multi-critical-results.md) cover seeds 35001–35024. Bounded release met 59/72 critical-arrival deadlines versus 35 under full protection and 72 under both unprotected comparators. It kept 797/820 exact starts, including all 86 critical parent promises, at 1.821 s p95. Of 23 displaced jobs, 21 missed their deadlines. The worst moved 685 minutes later and finished 585 minutes late. The critical-arrival criterion failed. The full suite passed 34 tests, and Ruff lint and formatting passed.
