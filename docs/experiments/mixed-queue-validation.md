# Fresh-seed validation of the interval search budget

**The 0.2 budget failed the two-second p95 target on the fresh mixed queues.** It reduced median latency to 1.608 s, but p95 reached 2.200 s. It preserved the identity of every on-time critical job and lost other deadlines across 15 of 24 seeds. Keep 0.2 experimental.

| Metric | 0.2 budget | 1.0 budget |
| --- | ---: | ---: |
| Median end-to-end latency | 1.608 s | 5.161 s |
| p95 end-to-end latency | 2.200 s | 6.582 s |
| Calls over 2 s, out of 48 | 4 | 48 |
| Queued jobs planned on time, out of 1,152 | 1,007 | 1,035 |
| Critical queued jobs planned on time, out of 120 | 119 | 119 |
| Deferrals through the horizon | 29 | 25 |
| Total planned wait | 406,180 job-min | 402,025 job-min |
| Mean wait per queued job | 352.6 min | 349.0 min |
| Pooled p95 job wait | 720 min | 680 min |

**Deadline preservation.** Across seeds, 39 jobs on time under 1.0 slipped under 0.2, while 11 moved into the on-time set. The net loss was 28. Nine seeds had fewer on-time jobs under 0.2. Six more had equal counts but different on-time jobs. Seed 31004 accounted for the largest net loss, six jobs, with no deferrals in either plan. Both budgets missed the same critical job, `queued-10` on seed 31016, due at minute 90. Its projected finish slipped from minute 260 to 320 with the shorter budget.

**Wait preservation.** Total wait rose 1.03% and pooled p95 job wait rose 5.88%. Four seeds exceeded the 5% total-wait screen and three exceeded the 5% p95-wait screen, with six distinct seeds failing at least one. Nine of 24 seeds passed both wait screens and preserved every reference on-time job. On seed 31017, 0.2 deferred `queued-08` and `queued-26` in addition to the one shared deferral. Three of 48 jobs then carried waiting charges through the horizon, moving p95 from 635 to 1,455 minutes. These deferral charges represent a scoring cutoff. Their eventual start times are unknown.

Mean paired effects were -1.17 on-time jobs per seed and +3.61 wait minutes per queued job. Exploratory 95% percentile intervals were [-1.96, -0.50] jobs and [-3.98, +11.82] minutes, respectively. The resampling unit was an entire paired synthetic seed, with 10,000 bootstrap draws and RNG seed 820. These intervals describe the workload generator used here. The 48 latency calls per budget include two observations per seed.

All 96 plans passed the validator and returned feasible incumbents, with no backfill fallbacks. Each seed/budget combination reproduced its schedule on the second pass. Waiting-time and deadline optima were unproved. No-cut control schedules would have exceeded the reduced allowance in all 24 seeds, with peak excesses ranging from 245 to 480 W. The four over-target calls at 0.2 came from seeds 31016, 31018 (both passes) and 31023.

The host was a Core i5-13420H running Windows 11 build 26300, Python 3.12.16 and OR-Tools 9.15.6755. Effective affinity was 0x55 (logical CPUs 0, 2, 4 and 6). No application policy or default was changed in this comparison. [All timed calls](mixed-queue-samples.csv) · [Paired seed differences and affected IDs](mixed-queue-pairs.csv)

## Protocol

Freeze the interval model at deterministic allowances 0.2 and 1.0 from the previous sweep. Keep all 24 consecutive seeds (31001 through 31024), irrespective of feasibility, performance or the strength of the power cut. Seed 31000 warms the process once per budget and is excluded. Both budgets receive the identical view and backfill hint on each seed. Use the existing solver and independent GPU/power validator.

Each seed describes one synthetic planning instant with eight GPUs and 50 visible jobs. Two running jobs keep their original starts and projected finishes. Each holds one to three GPUs with 20–90 minutes remaining. The other 48 jobs have already waited 0–60 minutes, request one, two or four GPUs, and reserve 15–90 minutes. Five queued jobs are critical. Jobs draw 250–300 W per GPU. The active-power cap drops from 2,400 to 1,920 W during minutes 30–150, early enough to overlap running commitments. The horizon is 24 hours with five-minute slots.

Queued deadlines are submission time plus a random allowance of 90–720 minutes. The earlier sweep used 120–1,345 minutes and simultaneous arrivals. Deadline generation uses no runtime or solver outcome. A no-cut backfill plan is evaluated against the lower cap, including the running jobs, to report a feasible-set witness for each seed.

Run `uv run --locked python scripts/validate_interval_budget.py` on 64-bit Windows with four available physical cores. The interval planner from commit `61502bc` runs with one CP-SAT worker. The harness restricts the process to one logical CPU on each of four distinct physical cores. Two serial passes shuffle seed order; the candidate runs first for half the seeds and the within-seed order reverses on the second pass. End-to-end latency includes building, solving, extracting and validating the plan. Across 48 calls per budget, nearest-rank p95 is the 46th sorted latency. Two observations per seed cannot establish a per-seed p95.

For quality, count each seed once and score only the 48 queued decisions. The two immutable running assignments consume resources in both solves. Count lost and gained on-time jobs by ID, including critical jobs. A seed preserves deadlines if every job on time at 1.0 remains on time at 0.2. Compare total and p95 job wait, flagging increases over 5% relative to 1.0 on either metric. Job wait is measured from original submission (through the horizon for any deferral). The 46th of 48 ordered job waits defines p95 job wait. All outcomes here are planned.
