# Deadline losses in bounded interval search

**The candidate met the two-second p95 target and eliminated deferrals on 24 new seeds.** It preserved all on-time critical job IDs. Against the original 1.0 planner it lost 40 other reference on-time jobs and gained 33, leaving seven fewer on time overall. Keep it experimental where individual deadline preservation matters.

## Independent panel results

| Planner and deterministic allowance | Median latency (s) | p95 latency (s) | Calls over 2 s / 48 | On time / 1,152 | Critical on time / 120 | Deferred | Total wait (job-min) | Pooled p95 job wait (min) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original 0.1 | 1.005 | 1.496 | 0 | 1,006 | 119 | 43 | 428,905 | 745 |
| Original 0.2 | 1.581 | 2.322 | 11 | 1,018 | 119 | 40 | 425,810 | 720 |
| Original 1.0 | 5.397 | 7.350 | 48 | 1,028 | 119 | 32 | 417,655 | 700 |
| Candidate 0.1 | 0.998 | **1.390** | **0** | 1,021 | 119 | **0** | 390,285 | 705 |

At the same 0.1 allowance the candidate gained 15 on-time jobs overall and reduced total wait by 38,620 job-minutes. Both 0.1 planners met the latency target. Against the 1.0 planner, the candidate reduced total wait by 6.55% and increased pooled tail wait by five minutes. The 1.0 planner met at least one deadline the candidate lost on 19 seeds. Four seeds preserved all reference on-time jobs and met both 5% per-seed wait screens.

Seed 32002 illustrates the trade-off. The candidate scheduled all 48 jobs and met 41 deadlines. Original 1.0 scheduled 46 and met 43, including jobs 08 and 09 which the candidate missed. Total wait fell from 18,265 to 17,730 job-minutes, while p95 job wait rose from 705 to 770 minutes. Deferrals are charged through the horizon in these wait measures.

In 18 workloads the candidate returned the hinted CP-SAT incumbent directly. In six it improved that incumbent by placing deferred jobs into remaining capacity. All returned schedules passed the independent validator. All candidate statuses were feasible; the search did not establish full lexicographic optimality. Schedule digests and quality values repeated in pass two. The host was the Windows 11 Core i5-13420H with verified affinity 0x55, one CP-SAT worker, and the locked OR-Tools 9.15.6755 environment. Timing includes hint construction, CP search, completion and final validation.

The seed-paired mean change from 1.0 was -0.29 on-time jobs per workload and -23.76 wait minutes per queued job. Exploratory 95% bootstrap intervals were [-0.63, -0.04] jobs and [-34.87, -13.50] minutes, respectively, using the published seed-level resampling procedure. These are planned outcomes on this workload generator. [Measured calls](hint-validation-samples.csv) · [Paired changes and job IDs](hint-validation-pairs.csv)

## Where the schedules diverge

Each solve first minimizes critical misses, fixes the proven count, and then minimizes all misses. The second stage can change any **queued** job's start or defer it. Previously running assignments stay fixed. On these seeds both budgets start stage two with the same critical optimum of zero and the same first-stage schedule.

| Seed | Stage one, on time / deferred | Stage two at 0.2, on time / deferred | Stage two at 1.0, on time / deferred | Stage-two lower bound on misses |
| --- | --- | --- | --- | --- |
| 31004 | 18 / 1 | 34 / 0 | 40 / 0 | 1 at both budgets |
| 31017 | 38 / 0 | 45 / 3 | 47 / 1 | 0 at both budgets |

All four stage-two exits returned feasible incumbents. The solver had no proof of minimum total misses and stopped before the lateness, waiting, stability and tie-breaking stages. Critical optimization took about 0.0013 deterministic units on either seed. The 0.2 solver reported 0.243 units inside stage two on 31004 and 0.199 on 31017. The nominal allowance is an approximate deterministic search limit. The 1.0 runs each spent about 0.999 units on stage two. All four terminal schedule hashes reproduced the published fresh-seed results.

| Seed / queued job | Deadline, min | Finish after stage one, min | Finish at 0.2, min | Finish at 1.0, min |
| --- | ---: | ---: | ---: | ---: |
| 31004 / 02 | 310 | 375 | 375 | 150 |
| 31004 / 22 | 145 | 180 | 180 | 120 |
| 31004 / 27 | 300 | 345 | 345 | 210 |
| 31004 / 28 | 290 | 330 | 330 | 180 |
| 31004 / 29 | 160 | 210 | 740 | 120 |
| 31004 / 43 | 185 | 270 | 270 | 90 |
| 31017 / 08 | 150 | 120 | deferred | 90 |
| 31017 / 26 | 40 | 30 | deferred | 30 |

On 31004 all six affected jobs were already late after stage one. Additional stage-two search at 1.0 found a schedule meeting all six deadlines. On 31017 the two affected jobs were on time after stage one. The short search improved the overall count to 45 while dropping both from its schedule. The longer search found a different feasible schedule with 47 on time. Both deferred job 27. A late admission and a deferral each cost one miss at this stage, and lower-priority objectives never got a turn. The traces identify the returning objective and the affected jobs. They do not establish that an individual job was physically impossible to admit. [Stage exits and bounds](solver-stage-exits.csv) · [All stage assignments](solver-stage-jobs.csv)

## Candidate and validation protocol

The experimental planner builds six feasible schedules from the visible queue. It orders jobs by deadline plus a weight (0, 1 or 3) times GPU-minutes, with and without critical jobs first. It reserves on-time placements, then tries to place the remainder in duration order. The best schedule under the existing objective order becomes an initial hint for CP-SAT. After bounded search, it also tries filling any deferrals around the returned reservations. It compares all three plans using critical misses, misses, charged lateness, waiting and stable-ID starts. The experiment has no previous-start preferences or recovery request. The final plan receives the independent validator.

The frozen candidate uses 0.1 deterministic units. During development it met 43 of 48 deadlines on 31004 and 46 on 31017, with no deferrals. Doubling its allowance to 0.2 produced the same starts on both development seeds. The shorter allowance was frozen before opening the evaluation panel. On 31004 it met all six deadlines in the diagnostic table. On 31017 jobs 08 and 26 finished at minutes 120 and 30, and job 27 finished at minute 205 against its minute-245 deadline. Two other jobs missed their deadlines.

Use all seeds 32001–32024 from the published mixed-queue generator. Each has two running and 48 queued jobs (five critical), tighter deadlines, eight GPUs, a 24-hour horizon and a 2,400 to 1,920 W cut. Four comparisons use the candidate at 0.1 and the original at 0.1, 0.2 and 1.0. The equal-budget comparison isolates the change in planning strategy. One warm-up per arm uses seed 32000. Across 24 seeds, each of the 24 possible arm orders appears once. The second pass reverses each seed's order. Each arm makes 48 timed calls; nearest-rank p95 is latency 46 of 48. Quality counts each seed once. Check the two-second target, critical and ordinary on-time job identities, deferrals, and the existing 5% total and tail wait screens against 1.0.

On 64-bit Windows, run from the project root with the locked environment:

```powershell
uv run --locked python scripts/trace_interval.py
uv run --locked python scripts/validate_interval_hint.py > interval-hint.jsonl
uv run --locked python scripts/validate_interval_hint.py --summarize interval-hint.jsonl
```
