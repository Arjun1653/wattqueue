"""Bounded, single-worker CP-SAT scheduling and budget recovery."""

import itertools
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from ortools.sat.python import cp_model

from .contracts import Request, Window
from .planning import Assignment, Plan, View, budget, candidates, ceil_slot, greedy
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


@dataclass
class Encoding:
    objectives: list[int | cp_model.LinearExpr]
    margins: list[tuple[int, int, cp_model.IntVar]]
    edges: list[int]
    read_plan: Callable[[cp_model.CpSolver], Plan]


def optimize(
    view: View,
    *,
    recovery: Recovery | None = None,
    previous: dict[str, int] | None = None,
    limit: float = 1.0,
    formulation: Literal["indexed", "interval"] = "indexed",
    initial_plan: Plan | None = None,
    trace: Callable[[str, cp_model.CpSolver, Plan | None], None] | None = None,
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
    if initial_plan is not None and recovery:
        raise ValueError("initial_plan is supported only for ordinary planning")
    if initial_plan is not None:
        validate(view, initial_plan)
        seed = initial_plan
    else:
        seed = None if recovery else greedy(view, "B")
    model = cp_model.CpModel()
    if formulation == "indexed":
        encoding = _indexed(model, view, jobs, recovery, previous, seed)
    elif formulation == "interval":
        encoding = _interval(model, view, jobs, recovery, previous, seed)
    else:
        raise ValueError(f"unknown formulation: {formulation}")
    margins, edges = encoding.margins, encoding.edges
    objectives = []
    if margins:
        peak = model.new_int_var(0, recovery.max_extra_w, "peak")
        model.add_max_equality(peak, [extra for _, _, extra in margins])
        objectives.extend([sum((hi - lo) * extra for lo, hi, extra in margins), peak])
    objectives.extend(encoding.objectives)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    incumbent = None
    remaining = limit
    names = (["extra_watt_minutes", "peak_extra_w"] if margins else []) + [
        "critical_misses",
        "misses",
        "lateness",
        "wait",
        "changes",
        *(f"start:{j.id}" for j in jobs),
    ]
    stages = [
        (name, obj) for name, obj in zip(names, objectives, strict=True) if not isinstance(obj, int)
    ]
    for name, objective in stages or [("feasibility", 0)]:
        model.minimize(objective)
        solver.parameters.max_deterministic_time = max(0.0, remaining)
        status = solver.solve(model)
        remaining -= solver.response_proto.deterministic_time
        if trace and status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            trace(name, solver, None)
        if status == cp_model.INFEASIBLE and incumbent is None:
            return Solution(
                Plan((), tuple(j.id for j in jobs), "infeasible", "required constraint conflict"),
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
                    Plan((), tuple(j.id for j in jobs), "timeout", "recovery unresolved"),
                    view.windows,
                    (),
                )
            status = "timeout-hint" if initial_plan is not None else "timeout-backfill"
            fallback = replace(seed, status=status, reason="no solver incumbent")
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
        plan = encoding.read_plan(solver)
        validate(replace(view, windows=windows), plan)
        if trace:
            trace(name, solver, plan)
        incumbent = Solution(plan, windows, extra)
        if status == cp_model.FEASIBLE:
            return incumbent
        model.add(objective == solver.value(objective))
    return replace(incumbent, plan=replace(incumbent.plan, status="optimal"))


def _indexed(
    model: cp_model.CpModel,
    view: View,
    jobs: list[Request],
    recovery: Recovery | None,
    previous: dict[str, int] | None,
    seed: Plan | None,
) -> Encoding:
    seed_starts = {a.job.id: a.start for a in seed.scheduled} if seed else {}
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

    def read_plan(solver: cp_model.CpSolver) -> Plan:
        return Plan(
            tuple(a for a, x in choices if solver.value(x)),
            tuple(k for k, x in deferrals.items() if solver.value(x)),
            "feasible",
        )

    return Encoding(
        [sum(critical), sum(missed), sum(late), sum(wait), sum(changed), *ties],
        margins,
        edges,
        read_plan,
    )


def _interval(
    model: cp_model.CpModel,
    view: View,
    jobs: list[Request],
    recovery: Recovery | None,
    previous: dict[str, int] | None,
    seed: Plan | None,
) -> Encoding:
    """Optional fixed-size jobs share GPU and watt cumulative constraints."""
    seed_starts = {a.job.id: a.start for a in seed.scheduled} if seed else {}
    intervals, gpu_demands, power_demands = [], [], []
    critical, missed, late, wait, changed, ties = [], [], [], [], [], []
    reservations = []
    for job in jobs:
        present = model.new_bool_var(f"schedule:{job.id}")
        duration = ceil_slot(job.estimate_min, view.slot)
        slot = model.new_int_var(0, view.horizon // view.slot, f"slot:{job.id}")
        start = slot * view.slot
        model.add(start >= max(view.now, job.submission_min)).only_enforce_if(present)
        model.add(start + duration <= view.horizon).only_enforce_if(present)
        model.add(slot == 0).only_enforce_if(~present)
        intervals.append(
            model.new_optional_fixed_size_interval_var(start, duration, present, job.id)
        )
        gpu_demands.append(job.gpus)
        power_demands.append(job.estimate_w)
        reservations.append((job, present, start, duration))

        if seed:
            model.add_hint(present, int(job.id in seed_starts))
            model.add_hint(slot, seed_starts.get(job.id, 0) // view.slot)
        if recovery and (job.id == recovery.job_id or job.id in recovery.protected_ids):
            deadline = recovery.deadline if job.id == recovery.job_id else job.deadline_min
            model.add(present == 1)
            model.add(start + duration <= deadline)

        # Reproduce the indexed model's horizon wait and unrounded deferral lateness.
        charged_start = start + view.horizon * (~present)
        charged_end = charged_start + duration + (job.estimate_min - duration) * (~present)
        if job.deadline_min <= view.horizon:
            miss = model.new_bool_var(f"miss:{job.id}")
            model.add(charged_end > job.deadline_min).only_enforce_if(miss)
            model.add(charged_end <= job.deadline_min).only_enforce_if(~miss)
            missed.append(miss)
            if job.critical:
                critical.append(miss)
        delay = model.new_int_var(
            0, max(0, view.horizon + duration - job.deadline_min), f"late:{job.id}"
        )
        model.add_max_equality(delay, [0, charged_end - job.deadline_min])
        late.append(delay)
        wait.append(charged_start - job.submission_min)
        ties.append(charged_start)
        if previous and job.id in previous:
            moved = model.new_bool_var(f"moved:{job.id}")
            model.add(start != previous[job.id]).only_enforce_if([present, moved])
            model.add(start == previous[job.id]).only_enforce_if(~moved)
            model.add_implication(~present, moved)
            changed.append(moved)

    points = {view.now, view.horizon}
    for a in view.running:
        points.update((a.start, a.end))
    for b in view.windows:
        points.update((b.start_min, b.end_min))
    if recovery:
        points.update((recovery.start, recovery.end))
        points.update(range(ceil_slot(recovery.start, view.slot), recovery.end, view.slot))
    edges = sorted(t for t in points if view.now <= t <= view.horizon)
    peak_capacity = max(view.base_w, *(w.watts for w in view.windows), 0)
    if recovery:
        peak_capacity += recovery.max_extra_w
    margins = []
    gpu_intervals = list(intervals)
    power_intervals = list(intervals)
    for lo, hi in itertools.pairwise(edges):
        fixed = [a.job for a in view.running if a.start <= lo < a.end]
        used = sum(j.gpus for j in fixed)
        spare = budget(view, lo) - sum(j.estimate_w for j in fixed)
        # Fixed blockers consume the unavailable share of each resource. A
        # committed excess leaves zero residual capacity until fully covered.
        residual = max(0, spare)
        if recovery and recovery.start <= lo < recovery.end:
            extra = model.new_int_var(0, recovery.max_extra_w, f"watts@{lo}")
            margins.append((lo, hi, extra))
            residual = model.new_int_var(0, peak_capacity, f"residual@{lo}")
            model.add_max_equality(residual, [0, spare + extra])
        fixed_interval = model.new_fixed_size_interval_var(lo, hi - lo, f"capacity@{lo}")
        if used:
            gpu_intervals.append(fixed_interval)
            gpu_demands.append(used)
        power_intervals.append(fixed_interval)
        power_demands.append(peak_capacity - residual)
    model.add_cumulative(gpu_intervals, gpu_demands, view.gpus)
    model.add_cumulative(power_intervals, power_demands, peak_capacity)

    def read_plan(solver: cp_model.CpSolver) -> Plan:
        scheduled, deferred = [], []
        for job, present, start, duration in reservations:
            if solver.value(present):
                minute = solver.value(start)
                scheduled.append(Assignment(job, minute, minute + duration))
            else:
                deferred.append(job.id)
        return Plan(tuple(scheduled), tuple(deferred), "feasible")

    return Encoding(
        [sum(critical), sum(missed), sum(late), sum(wait), sum(changed), *ties],
        margins,
        edges,
        read_plan,
    )
