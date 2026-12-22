# Eight critical arrivals rescued at the cost of eight parent promises

On fresh seeds 34001–34024, allowing up to two ordinary reservations to move per event raised critical arrivals planned on time from 16/24 to **24/24**. The rule kept **808/816 (99.0%)** feasible parent reservations at their exact starts, including **82/82 critical reservations**. Eight seeds moved one ordinary reservation each. All eight displaced jobs subsequently missed their deadlines. The other 16 seeds kept every selected start.

The rule passed the [frozen acceptance criteria](critical-arrival-protocol.md). It preserved every critical-arrival deadline achieved by either unprotected comparator, exceeded the 95% start-retention threshold, and stayed within the two-second p95 target. These results cover one synthetic burst with one critical arrival per seed and measure planned finishes.

| Planner | Critical arrivals on time / 24 | Exact starts / 816 | All critical on time / 112 | On time / 1,097 | Deferred | Total wait (job-min) | Wait p95 (min) | Call p95 (s) | Calls >2 s / 48 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bounded release 0.1 | 24 | 808 | 108 | 913 | 0 | 381,355 | 680 | 1.009 | 0 |
| Full protection 0.1 | 16 | 816 | 100 | 914 | 0 | 381,455 | 680 | 0.941 | 0 |
| Unprotected 0.1 | 24 | 84 | 109 | 978 | 0 | 379,450 | 685 | 1.799 | 1 |
| Original interval 1.0 | 24 | 102 | 109 | 985 | 57 | 428,440 | 1,435 | 8.370 | 48 |

Compared with full protection, bounded release gained 11 deadlines and lost 12 by job identity. Eight gains went to critical arrivals. Eight losses fell on displaced jobs and four on other jobs. Fourteen critical arrivals waited less and ten waited equally long, saving 4,550 job-minutes in total. The eight displaced jobs absorbed 4,090 additional job-minutes. The rest of the queue absorbed a net 360, leaving a pooled saving of just 100 job-minutes.

On seed 34003, critical arrival `queued-40` ran in the new plan from minute 30 to 120 against a deadline of 190. Full protection placed it at 570–660. Ordinary job `queued-03` had held the 30–120 reservation and was due at 145. It moved to 565–655 and missed by 510 minutes. A limit on the number of moved jobs gives an individual displaced job no bound on its delay.

Compared with unprotected 0.1, bounded release gained 41 deadlines and lost 106. Compared with original interval 1.0, it gained 41 and lost 113. Both comparators also met one more critical deadline overall. The larger search allowance and different hint in 1.0 make full protection at 0.1 the direct comparison for the release rule. The panel provides no estimate of performance across repeated bursts or bursts containing several critical arrivals.

## Reproduction

Run from the repository root with the installed research environment on 64-bit Windows. Use a fresh output path for each timing run.

```powershell
.\.env312\Scripts\python scripts/critical_arrival_experiment.py > artifacts/critical-arrival.jsonl
.\.env312\Scripts\python scripts/summarize_critical_arrivals.py artifacts/critical-arrival.jsonl docs/experiments
```

The run used Windows, the Intel Core i5-13420H, four physical cores (logical CPUs 0, 2, 4, 6), Python 3.12.16, OR-Tools 9.15.6755 and one solver worker. Each of 24 parent plans and events was shared across the four arms. All 192 timed calls passed independent plan validation. The analysis verified the balanced orders, identical repeated decisions, and job totals against the plan summaries. Nearest-rank p95 is the 46th of 48 calls per arm. Wait starts at submission and runs to the horizon for deferrals.

The protocol SHA-256 recorded before launch was `2034ca8f06eb4420bbbfc96e0c72ee239312cda5346f93d7f31a94c5930fcc47`. The complete local JSONL SHA-256 was `227d54cd6c88455376b99cfcd1104d30016f4ee7c04a4fcea638fe1099d1040c`. The [job export](critical-arrival-jobs.csv) contains all four starts, waits and deadline flags per seed/job. The [timing export](critical-arrival-samples.csv) includes status, reason, committed breaches and schedule digests.
