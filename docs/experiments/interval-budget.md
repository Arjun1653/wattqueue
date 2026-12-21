# Four-core interval search-budget sweep

**0.2 deterministic time units met the target.** With a binding cut, end-to-end p95 was 1.108 s. Every 0.2-budget plan reproduced the full-budget job starts and passed independent validation. All 50 jobs, including five critical jobs, met their deadlines. Planned waiting averaged 246.8 minutes per job. These are feasible incumbents. Minimum total wait remains unproven.

## Binding cut

| Search allowance | Median latency (s) | p95 latency (s) | Calls over 2 s / 20 | Total wait (job-min) | p95 job wait (min) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.025 | 0.234 | 0.327 | 0 | 13,830 | 615 |
| 0.05 | 0.373 | 0.506 | 0 | 13,290 | 600 |
| 0.1 | 0.542 | 0.742 | 0 | 13,290 | 600 |
| 0.2 | 0.822 | 1.108 | 0 | 12,340 | 580 |
| 0.4 | 1.424 | 1.924 | 0 | 12,340 | 580 |
| 1.0 | 2.805 | 3.575 | 20 | 12,340 | 580 |

The 0.025 allowance raised total wait by 12.1% and p95 job wait by 6.0% relative to 1.0. At 0.05 and 0.1, tail wait passed the 5% screen but total wait remained 7.7% higher. The 0.2 and 0.4 schedules both matched the reference job for job. Of these two, 0.2 left the larger latency margin.

## Original workload control

| Search allowance | Median latency (s) | p95 latency (s) | Calls over 2 s / 20 | Total wait (job-min) | p95 job wait (min) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.025 | 0.298 | 0.373 | 0 | 13,275 | 585 |
| 0.05 | 0.329 | 0.444 | 0 | 13,275 | 585 |
| 0.1 | 0.498 | 0.681 | 0 | 13,275 | 585 |
| 0.2 | 0.770 | 0.969 | 0 | 13,275 | 585 |
| 0.4 | 1.241 | 1.533 | 0 | 13,275 | 585 |
| 1.0 | 2.670 | 3.193 | 17 | 13,255 | 605 |

On the original workload, the 0.2 allowance added 20 job-minutes of total wait and reduced p95 job wait by 20 minutes relative to 1.0. Across both workloads and all six allowances, every plan met all deadlines with zero deferrals, fallback calls or forecast cap violations. Each workload/allowance combination returned identical start times across repetitions. [All 240 measured calls](interval-budget-samples.csv)

At allowance 0.2, the separate overrun fixture retained its proven minimum of +180 W from 14:30 to 14:40. Independent validation passed for the 16:30 fine-tune and 17:00 batch finishes. A 179 W bound was proven infeasible.

## Question and decision rule

Can an interval plan for 50 visible jobs come back within two seconds at p95 while meeting every deadline during an announced power cut? Screen each budget for a validated schedule, all 50 jobs on time (including five critical), no deferrals, and p95 planning latency at or below two seconds. Flag p95 **job wait** more than 5% above the full 1.0-budget interval plan for that workload. Among passing settings, prefer lower total wait. Report any fallback separately. This is a synthetic planning experiment using known reservations.

## Reproduce

On 64-bit Windows with at least four available physical cores, run from the project root:

```sh
uv run --locked python scripts/sweep_interval.py --rounds 20
```

The runner queries physical-core topology, selects one allowed logical processor on each of four distinct cores, applies process affinity and verifies the effective mask. This run used logical CPUs 0, 2, 4 and 6 of an Intel Core i5-13420H (mask 0x55). Affinity limits where the process can run. The host also runs its normal OS workload. CP-SAT uses one search worker, consistent with the deterministic planner configuration.

Both inputs use the original seed-2022 jobs, submission times, durations, GPU counts, deadlines and priorities. All arrive at minute zero. A pool of eight GPUs has a 2,400 W allowance over a 24-hour horizon with five-minute slots. During minutes 360–480 the allowance falls to 1,920 W. The original workload uses 240 W per GPU. A separate seed-2022 draw assigns each job in the binding workload 250, 265, 280 or 300 W per GPU. This makes different combinations of jobs feasible with the same GPU count.

The no-cut control solves the heterogeneous workload with the 1.0 allowance and validates its plan under 2,400 W. Reapplying the cut to those unchanged starts would exceed 1,920 W for all 120 minutes, peaking at 2,365 W. The excess is 28,950 W-min (482.5 Wh). Each timed cut-enabled plan must pass the independent GPU and power validator over its full horizon.

Both workloads receive six deterministic search allowances (0.025, 0.05, 0.1, 0.2, 0.4 and 1.0) shared across objective stages. One warm-up per workload and allowance precedes 20 complete rounds. Each round shuffles the 12 calls with a fixed ordering seed and runs them serially. End-to-end wall time includes backfill hints, model construction, solving, plan extraction and validation. Nearest-rank p95 is sample 19 of 20 latency observations. Job-wait p95 is job 48 of 50 when sorted by wait. Every job's wait runs from submission to its planned start, or to the horizon for a deferral.

The run used Windows 11 build 26300, Python 3.12.16 and OR-Tools 9.15.6755 with planner code from commit `92d7b5c`. These warm-process latency estimates apply to two fixed synthetic queues on one laptop. Fresh workload seeds, cold starts and forecast errors remain untested here.
