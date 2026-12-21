# 0002 · Compare cumulative intervals with time-indexed starts

Keep the time-indexed planner as the default for this experiment. The optional-interval formulation is available through `optimize(view, formulation="interval")`. It returned an earlier schedule at lower latency on the original synthetic case. Testing power-constrained queues and a smaller search allowance is the next step toward the two-second target.

| Measured on the 50-job input | Indexed | Interval |
| --- | ---: | ---: |
| Median end-to-end latency (s) | 10.38 | 4.04 |
| p95 end-to-end latency (s) | 11.62 | 4.53 |
| Median time inside solver calls (s) | 6.42 | 3.98 |
| Median time outside solver calls (s) | 4.31 | 0.06 |
| Scheduled / on time / critical on time | 50 / 50 / 5 | 50 / 50 / 5 |
| Planned lateness (job-min) | 0 | 0 |
| Planned waiting (job-min) | 17,235 | 13,255 |

Each formulation returned the same start times across its 20 repetitions. Every plan passed the independent validator. Both returned feasible incumbents with zero deferrals and no fallback. All critical misses, total misses and lateness reached their lower bound of zero. Optimality of total waiting time remains unknown. Interval-model waiting fell by 23.1%, or 79.6 minutes per job on average. The median components are calculated separately.

## Measurement

Run `uv run --locked python scripts/profile_planning.py --pairs 20`. Standard output contains timings, schedule digests, quality metrics and environment details. The recorded measurements are in the [sample CSV](../experiments/solver-latency.csv).

The workload generator from baseline commit `e341758` uses seed 2022, 50 queued jobs at minute zero, five critical deadlines, eight GPUs, five-minute slots and a 24-hour horizon. Both models get the same backfill hint, one solver worker and a shared allowance of 1.0 deterministic time units across lexicographic solves. Every invocation constructs a fresh model. Both use the same recovery constraints, objective order, tie rules and incumbent/fallback handling.

One warm-up per formulation precedes 20 serial pairs in the same Python process. The first model alternates by pair. Each sample times hint generation, model construction, all solver calls, plan extraction, internal checks and a final independent validation. Import time, workload generation and quality reporting are excluded. Nearest-rank p95 uses the 19th ordered sample. Tests ran after the latency measurements.

Measurements used Windows 11 on an Intel Core i5-13420H with 12 logical CPUs, Python 3.12.16 and OR-Tools 9.15.6755. CPU affinity was unrestricted. Repetitions characterize timing variability on one host and one input. The SRS four-core reference test remains open. Each GPU in this workload draws 240 W, so an eight-GPU pool can draw at most 1,920 W even under the cut. The separate overrun fixture exercises a binding power limit.

## Implementation and verification

The indexed model creates a Boolean choice for each legal job start. The experimental formulation gives each job a presence flag and one slot-aligned start. Optional intervals participate in GPU and watt cumulative constraints. Fixed intervals consume unavailable capacity at budget and running-job boundaries. During recovery the model can release watt capacity within the permitted window, paying for each watt-minute. An existing committed excess leaves new work zero available watts until the deficit is covered.

Run `uv run --locked --extra research pytest -q` for the complete suite. Both formulations agree with the small exhaustive oracle and pass the protected-deadline, impossible-cap, solver interruption and sub-slot capacity tests. On the release fixture both return a 16:40 finish after the overrun. Both prove a minimum of 1,800 W-min, with exactly 180 W added from 14:30 to 14:40. The fine-tune then finishes at 16:30 and the batch at 17:00. Capping the adjustment at 179 W yields proven infeasibility.
