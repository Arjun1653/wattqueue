"""Bounded, single-worker time-indexed CP-SAT scheduling and budget recovery."""

import itertools
from dataclasses import dataclass, replace

from ortools.sat.python import cp_model

from .contracts import Window
from .planning import Plan, View, budget, candidates, greedy
from .validation import validate


@dataclass(frozen=True)
class Recovery:
    job_id: str
    deadline: int
    start: int
    end: int
    max_extra_w: int
    protected_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Solution:
    plan: Plan
    # Absolute replacement budgets on a disjoint timeline for independent validation.
    windows: tuple[Window, ...]
    extra: tuple[tuple[int, int, int], ...]


def optimize(
    view: View,
    *,
    recovery: Recovery | None = None,
    previous: dict[str, int] | None = None,
    limit: float = 1.0,
) -> Solution:
    """limit is a shared deterministic search-time budget across objective stages."""
    if limit < 0:
        raise ValueError("limit must be nonnegative")
    jobs = sorted(view.queue, key=lambda j: j.id)
    if recovery and (
        recovery.job_id not in {j.id for j in jobs}
        or not view.now <= recovery.start < recovery.end <= view.horizon
        or recovery.max_extra_w < 0
    ):
        raise ValueError("invalid recovery target, adjustment window or watt limit")
    seed = None if recovery else greedy(view, "B")
    seed_starts = {a.job.id: a.start for a in seed.scheduled} if seed else {}
    model = cp_model.CpModel()
    choices = []
    deferrals = {}
    critical, missed, late, wait, changed, ties = [], [], [], [], [], []
    for job in jobs:
        defer = model.new_bool_var(f"defer:{job.id}")
        deferrals[job.id] = defer
        if seed:
            model.add_hint(defer, int(job.id not in seed_starts))
        options = []
        for a in candidates(view, job, view.now):
            x = model.new_bool_var(f"{job.id}@{a.start}")
            if seed:
                model.add_hint(x, int(seed_starts.get(job.id) == a.start))
            options.append((a, x))
        model.add_exactly_one([defer, *(x for _, x in options)])
        choices.extend(options)
        starts = [(view.horizon, defer), *((a.start, x) for a, x in options)]
        ends = [(a.end, x) for a, x in options]
        miss = sum(x for end, x in ends if end > job.deadline_min)
        if job.deadline_min <= view.horizon:
            miss += defer
        missed.append(miss)
        if job.critical:
            critical.append(miss)
        if recovery and (job.id == recovery.job_id or job.id in recovery.protected_ids):
            deadline = recovery.deadline if job.id == recovery.job_id else job.deadline_min
            model.add(defer + sum(x for end, x in ends if end > deadline) == 0)
        # A deferred job cannot finish before horizon + duration.
        late.append(
            sum(max(0, end - job.deadline_min) * x for end, x in ends)
            + max(0, view.horizon + job.estimate_min - job.deadline_min) * defer
        )
        wait.append(sum((start - job.submission_min) * x for start, x in starts))
        ties.append(sum(start * x for start, x in starts))
        if previous and job.id in previous:
            changed.append(defer + sum(x for a, x in options if a.start != previous[job.id]))

    points = {view.now, view.horizon}
    for a in [*view.running, *(a for a, _ in choices)]:
        points.update((a.start, a.end))
    for b in view.windows:
        points.update((b.start_min, b.end_min))
    if recovery:
        points.update((recovery.start, recovery.end))
    edges = sorted(t for t in points if view.now <= t <= view.horizon)
    margins = []
    for lo, hi in itertools.pairwise(edges):
        fixed = [a.job for a in view.running if a.start <= lo < a.end]
        active = [(a.job, x) for a, x in choices if a.start <= lo < a.end]
        model.add(sum(j.gpus * x for j, x in active) <= view.gpus - sum(j.gpus for j in fixed))
        spare = budget(view, lo) - sum(j.estimate_w for j in fixed)
        demand = sum(j.estimate_w * x for j, x in active)
        if recovery and recovery.start <= lo < recovery.end:
            extra = model.new_int_var(0, recovery.max_extra_w, f"watts@{lo}")
            margins.append((lo, hi, extra))
            if spare < 0:
                admitted = model.new_bool_var(f"admission@{lo}")
                model.add(demand == 0).only_enforce_if(admitted.Not())
                model.add(demand <= spare + extra).only_enforce_if(admitted)
            else:
                model.add(demand <= spare + extra)
        else:
            model.add(demand <= max(0, spare))

    objectives = []
    if margins:
        peak = model.new_int_var(0, recovery.max_extra_w, "peak")
        model.add_max_equality(peak, [extra for _, _, extra in margins])
        objectives.extend([sum((hi - lo) * extra for lo, hi, extra in margins), peak])
    objectives.extend([sum(critical), sum(missed), sum(late), sum(wait), sum(changed), *ties])
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    incumbent = None
    remaining = limit
    for objective in [obj for obj in objectives if not isinstance(obj, int)] or [0]:
        model.minimize(objective)
        solver.parameters.max_deterministic_time = max(0.0, remaining)
        status = solver.solve(model)
        remaining -= solver.response_proto.deterministic_time
        if status == cp_model.INFEASIBLE and incumbent is None:
            return Solution(
                Plan((), tuple(deferrals), "infeasible", "required constraint conflict"),
                view.windows,
                (),
            )
        if status == cp_model.MODEL_INVALID:
            raise ValueError(solver.solution_info())
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            if incumbent:
                return incumbent
            if recovery:
                return Solution(
                    Plan((), tuple(deferrals), "timeout", "recovery unresolved"), view.windows, ()
                )
            fallback = replace(seed, status="timeout-backfill", reason="no solver incumbent")
            validate(view, fallback)
            return Solution(fallback, view.windows, ())
        extra = tuple((lo, hi, solver.value(x)) for lo, hi, x in margins if solver.value(x))
        windows = tuple(
            Window(
                start_min=lo,
                end_min=hi,
                watts=budget(view, lo) + sum(w for start, end, w in extra if start <= lo < end),
            )
            for lo, hi in itertools.pairwise(edges)
        )
        plan = Plan(
            tuple(a for a, x in choices if solver.value(x)),
            tuple(k for k, x in deferrals.items() if solver.value(x)),
            "feasible",
        )
        validate(replace(view, windows=windows), plan)
        incumbent = Solution(plan, windows, extra)
        if status == cp_model.FEASIBLE:
            return incumbent
        model.add(objective == solver.value(objective))
    return replace(incumbent, plan=replace(incumbent.plan, status="optimal"))
