# Protecting on-time starts through an overrun and arrivals

## Experiment

The rule was fixed before evaluating seeds 33001–33024. The parent planner sees 40 queued jobs, two running jobs, and the announced 2,400 to 1,920 W cut on an eight-GPU pool. It uses the published deadline-aware interval planner with a 0.1 search allowance. At minute five the operator extends the projected finish of running job 0 by 30 minutes and eight new jobs arrive. Each arrival retains its generated submission-to-deadline allowance, now measured from minute five. The parent never sees the arrivals. Every parent start strictly before the event is committed; a start at minute five is reconsidered after the observation. All arms get the same parent plan, queue, running assignments and forecast changes.

**Protection rule.** Consider every still-queued job with an on-time parent reservation. Check critical jobs first, then earlier reserved starts, then stable IDs. Keep a job's exact half-open interval if it fits with updated running work and all reservations already retained. Release conflicting reservations for rescheduling. The protected planner schedules the remaining jobs at allowance 0.1 around these fixed intervals. The independent validator then checks the recombined plan. Running assignments keep their original starts in all arms.

**Comparators.** Unprotected 0.1 uses the same deadline-aware planner and search allowance. Its paired differences measure the effect of hard protection. Reference 1.0 uses the original interval solver with the published backfill hint. Differences against 1.0 include the hint strategy, allowance and protection rule. All arms use the same conditional preference for previous starts after misses, lateness and wait. Future protected reservations are fixed only within this hypothetical solve.

**Measurement.** Each of the six arm orders occurs on four seeds. A second pass reverses each seed's order. The 48 timed calls per arm include reservation selection when applicable, hint construction, search, plan extraction and validation. Shared parent construction and event generation occur before timing. The runner warms all arms on seed 33000, uses one CP-SAT worker and pins to one logical CPU on each of four verified physical cores. Nearest-rank latency p95 is the 46th sorted call. Quality counts each seed once. Wait starts at original submission and runs to the horizon for deferrals. A positive paired wait difference means that protecting reservations delayed the job relative to the comparator.

On 64-bit Windows, reproduce from the repository root:

```powershell
uv run --locked python scripts/reservation_experiment.py > reservation.jsonl
uv run --locked python scripts/summarize_reservations.py reservation.jsonl docs/experiments
```

## Results

One complete run produced 24 parents and 144 timed calls. The two repetitions produced identical plans for each seed and arm. The analysis independently checked the protected starts, per-job deadlines and waits against the plan summaries. These are synthetic **planned** outcomes, not observed completions. The machine was Windows on an Intel Core i5-13420H, with affinity to logical CPUs 0, 2, 4 and 6 on four physical cores. Times include validation. The nearest-rank p95 uses 48 calls per arm.

| Arm | Median / p95 time (s) | Calls > 2 s | On time | Critical on time | Deferred | Total wait (job-min) | Wait p95 (min) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Protected 0.1 | 0.569 / 0.928 | 0 | 892 | 98 | 0 | 388,835 | 695 |
| Unprotected 0.1 | 1.066 / 1.475 | 0 | 958 | 111 | 0 | 382,500 | 700 |
| Original 1.0 | 4.624 / 6.273 | 48 | 970 | 111 | 61 | 431,000 | 1,435 |

The protected arm met the two-second p95 target on this panel. It retained all 801 selected reservations at their exact parent starts and all 801 met their deadlines. Of 39 previously on-time reservations invalidated by the event and priority rule, 10 still met their deadlines. Among 57 previously late or deferred jobs, none met a deadline. Of 192 arrivals, 81 did. The 1,089 scored jobs exclude starts already committed before the event.

Relative to unprotected 0.1, protection gained 48 on-time jobs and lost 114, a net loss of 66: the gains were 47 protected reservations and one invalidated reservation; losses were 90 arrivals, 21 invalidated jobs and three previously late or deferred jobs. Thirteen lost deadlines were critical arrivals, with no critical gains. Relative to 1.0, protection gained 39 and lost 117, a net loss of 78: the gains were protected reservations; the losses were 88 arrivals, 23 invalidated jobs and six previously late or deferred jobs. Again 13 losses were critical arrivals. Keeping a parent promise therefore does not mean matching every deadline met by the full-budget reference, or protecting newly arriving critical work.

### Wait distribution

Each entry gives total wait in job-minutes / pooled nearest-rank p95 in minutes; deferrals wait to the horizon. Critical is an overlapping group, not an additional cohort.

| Cohort (jobs) | Protected 0.1 | Unprotected 0.1 | Original 1.0 | Longer / shorter vs unprotected | Longer / shorter vs 1.0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Protected (801) | 241,875 / 585 | 274,650 / 645 | 296,410 / 655 | 311 / 426 | 278 / 458 |
| Invalidated (39) | 17,730 / 705 | 9,075 / 690 | 11,350 / 1,465 | 31 / 6 | 30 / 9 |
| Previously late or deferred (57) | 38,635 / 845 | 37,040 / 850 | 49,710 / 1,500 | 32 / 24 | 26 / 31 |
| Arrivals (192) | 90,595 / 745 | 61,735 / 670 | 73,530 / 1,435 | 130 / 57 | 127 / 60 |
| Critical, overlapping (115) | 35,530 / 640 | 32,465 / 570 | 38,370 / 595 | 56 / 50 | 38 / 69 |
| All (1,089) | 388,835 / 695 | 382,500 / 700 | 431,000 / 1,435 | 504 / 513 | 461 / 558 |

For example, critical arrival `queued-40` in seed 33001 has a 90-minute duration and deadline at minute 560. Protection starts it at 530, finishing at 620, while unprotected 0.1 starts it at 435 and 1.0 at 470, finishing at 525 and 560 respectively. Its waits are 525, 430 and 465 minutes. This is a planned deadline loss, not an observed runtime.

The reference's 61 deferrals are charged through the horizon, inflating its wait totals and tail. The 1.0 comparison also changes the hint and search allowance, so the paired 0.1 comparison is the cleaner estimate of protection's cost. This panel does not justify enabling protection by default.

### Committed power breach and artifacts

In seed 33010, the overrun makes already running work exceed the cap by 280 W from minute 30 to 60. The independent validator reports that unavoidable committed breach and rejects any new admission overlapping it. An earlier clean attempt stopped because the generic timing helper treated every committed breach as unexpected; that partial run and the interrupted original are preserved separately. The helper now records committed breaches when explicitly enabled by this experiment, and retains its prior strict default elsewhere. The completed run contains all measurements; no timings were combined across runs.

See [timed samples](reservation-samples.csv) and [paired job outcomes](reservation-jobs.csv). The raw complete JSONL is `artifacts/reservation-experiment-final.jsonl` locally. Verified with `.\.env312\Scripts\python -m pytest -q` (31 passed), `.\.env312\Scripts\python -m ruff check src tests scripts`, and the analysis command above. The application default remains unchanged.
