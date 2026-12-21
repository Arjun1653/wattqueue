# 0001 · Separate replay truth from admission decisions

**Accepted for the CPU prototype.** Exposing actual runtimes to an optimizer would produce plausible schedules that an operator could never reproduce. The replay clock therefore owns outcomes and passes only visible requests and committed reservations to the planner. The post-run scorer integrates realized active watts separately. Explicit overrun observations take effect before admissions at the same minute.

The input uses an explicit UTC epoch, integer minutes and integer watts. The fixture begins with a training assignment 30 minutes into its run. Endpoints are half-open. Starts round up to the slot grid and reservations cover the entire rounded duration. The fixed scenario horizon is an admission boundary. Work whose reservation extends beyond it is deferred and retained in the output.

## Planning choices

A holds lower-priority jobs behind the EDF head. B can place a later job into an earlier gap if it fits around all existing reservations. Both inspect the whole future budget curve. A current-load-only rule would admit work that breaches the announced cut.

C creates a Boolean for each feasible time-grid start and one for deferral. One choice per visible job and two resource limits per interval make each result directly checkable. For each resource, fixed usage plus selected demand must fit capacity. When fixed power already exceeds the cap, new demand must be zero. Minimize critical misses, all misses, lateness, waiting, changes to previous starts, then each start in stable ID order. Deferred jobs accrue waiting through the horizon and an optimistic lateness charge based on starting there. Each proven objective is fixed before the next solve. Time indexing favors inspectability at fixture scale. Profile it against interval variables before promising interactive latency for 50 jobs.

Recovery uses a separate model. Force the release deadline, preserve protected critical deadlines and allow integer extra watts inside the requested window. Minimize interval watts multiplied by minutes, then peak added watts, then the original scheduling objectives. Only report optimality after every objective is proved. A feasible incumbent can survive an interrupted stage. If no incumbent exists, ordinary planning uses B and recovery reports unresolved or proven infeasible. The deterministic solver allowance excludes Python model construction and validation.

## Research decision

The historical benchmark remains targeted at MIT pending separate use permission. Use synthetic data for functional checks. The eventual controlled experiment compares C with D using identical constraints and workloads and E for median-only reservations. Freeze the temporal protocol before scoring. A historical baseline may outperform a model fit to sparse submission-time features.

