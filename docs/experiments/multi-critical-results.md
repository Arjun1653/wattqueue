# Bounded release with simultaneous critical arrivals

Bounded release met **59 of 72 planned critical-arrival deadlines**, up from 35 under full protection. Both unprotected planners met all 72. The 13 misses spanned nine bursts, so the rule failed the frozen critical-arrival criterion. It passed the other two criteria: **797/820 exact parent starts (97.2%)**, including all 86 selected critical parents, and **1.821 s p95** on four cores.

| Planner | Critical arrivals on time / 72 | All critical on time / 163 | All on time / 1,105 | Exact starts / 820 | Deferred | Total wait (job-min) | Wait p95 (min) | Call p95 (s) | Calls >2 s / 48 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bounded release 0.1 | 59 | 145 | 926 | 797 | 0 | 387,240 | 670 | 1.821 | 1 |
| Full protection 0.1 | 35 | 121 | 924 | 820 | 0 | 389,675 | 670 | 1.571 | 1 |
| Unprotected 0.1 | 72 | 158 | 975 | 95 | 0 | 385,165 | 685 | 2.728 | 13 |
| Original interval 1.0 | 72 | 158 | 989 | 108 | 52 | 427,865 | 725 | 11.395 | 48 |

## Worst displaced job

Ordinary job `queued-26` on seed **35005** had the largest additional wait, **685 minutes (11 h 25 min)**. Its 30-minute reservation moved from minutes **30–60** to **715–745**. The job had arrived at minute −60, so wait rose from 90 to 775 minutes. Its deadline was minute 160. A plan that finished 100 minutes early became **585 minutes late**. Unprotected 0.1 and original 1.0 both kept this job on time.

On that seed, bounded release planned critical arrivals `queued-40` and `queued-42` to finish at minutes 145 and 60, meeting deadlines 175 and 305. Full protection missed both. A third critical arrival, `queued-41`, missed its minute-145 deadline under both protection rules. Unprotected 0.1 finished it at 120 and original 1.0 at 145.

Across the panel, eight bursts kept every selected start, nine moved one, and seven moved two. Of **23 displaced ordinary jobs, 21 missed their deadlines**. All received revised start times, so the maximum is measured directly.

## Paired deadline changes

Each cell counts deadlines gained / lost by bounded release against the named comparator, matching jobs within the same seed. The pooled net improvement of two over full protection conceals 31 newly late ordinary jobs. Of those 31, 21 had held selected reservations and ten belonged to the remaining queue.

| Comparator | Critical arrivals | Other critical jobs | Ordinary jobs | All jobs | Net on time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full protection 0.1 | 24 / 0 | 0 / 0 | 9 / 31 | 33 / 31 | +2 |
| Unprotected 0.1 | 0 / 13 | 1 / 1 | 44 / 80 | 45 / 94 | −49 |
| Original interval 1.0 | 0 / 13 | 1 / 1 | 38 / 88 | 39 / 102 | −63 |

The full-protection comparison isolates the effect of admitting critical arrivals with the shared two-release allowance. The unprotected 0.1 comparison shows the broader cost of exact-start protection at the same search allowance. The 1.0 reference also changes the hint and solver budget. All outcomes use forecast durations on synthetic workloads with a single event per seed.

## Reproduce the comparison

The [frozen protocol](multi-critical-protocol.md) specifies seeds 35001–35024, three critical arrivals per burst, the shared two-release limit, four comparator arms, and the scoring rules. Reproduce from the repository root on 64-bit Windows. Choose a fresh JSONL path when repeating the run.

```powershell
.\.env312\Scripts\python scripts/multi_critical_experiment.py > artifacts/multi-critical.jsonl
.\.env312\Scripts\python scripts/summarize_critical_arrivals.py artifacts/multi-critical.jsonl docs/experiments --multi-critical
```

The [job export](multi-critical-jobs.csv) pairs the four plans with each job's parent start, submission, duration, deadline, and cohort. The [timed samples](multi-critical-samples.csv) record each call's elapsed time, status, reason, committed breaches, and schedule digest. The protocol SHA-256 recorded before launch was `e9d41e13fb086204c38d3e711f227f3e603c2a14f911ac001681409477338cc1`.

The complete local JSONL SHA-256 is `7059dbe6daa5052a88b6764fed7791d904b2c21000ef6681b04859677f241a41`. Windows used logical CPUs 0, 2, 4 and 6 on four physical cores of the Intel Core i5-13420H, Python 3.12.16 and OR-Tools 9.15.6755. All 192 timed plans passed independent validation. All 24 arm orders were present and reversed on repeat, with identical repeated decisions. Job-level wait and deadline totals matched the plan summaries. The latency p95 is the 46th sorted call per arm.
