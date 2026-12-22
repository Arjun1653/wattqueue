"""Experimental hints for plans without recovery or previous-start preferences."""

from dataclasses import replace

from wattqueue.contracts import Request
from wattqueue.optimizer import Solution, optimize
from wattqueue.planning import Assignment, Plan, View, ceil_slot, fits
from wattqueue.validation import validate


def place(
    view: View, job: Request, reserved: list[Assignment], latest_finish: int
) -> Assignment | None:
    first = ceil_slot(max(view.now, job.submission_min), view.slot)
    duration = ceil_slot(job.estimate_min, view.slot)
    # Spare capacity can increase only at a release or a budget change.
    starts = {first}
    starts.update(ceil_slot(a.end, view.slot) for a in reserved if a.end > first)
    for window in view.windows:
        starts.update(
            ceil_slot(t, view.slot) for t in (window.start_min, window.end_min) if t > first
        )
    for start in sorted(starts):
        if start + duration > latest_finish:
            break
        assignment = Assignment(job, start, start + duration)
        if fits(view, assignment, reserved):
            return assignment
    return None


def complete(view: View, scheduled: list[Assignment], remaining: list[Request]) -> Plan:
    deferred = []
    reserved = [*view.running, *scheduled]
    for job in sorted(remaining, key=lambda j: (j.estimate_min, j.deadline_min, j.id)):
        pick = place(view, job, reserved, view.horizon)
        if pick is None:
            deferred.append(job.id)
        else:
            scheduled.append(pick)
            reserved.append(pick)
    return Plan(tuple(scheduled), tuple(deferred), "heuristic")


def score(view: View, plan: Plan, previous: dict[str, int] | None = None) -> tuple:
    items = {a.job.id: a for a in plan.scheduled}
    misses = critical_misses = lateness = wait = 0
    starts = []
    for job in sorted(view.queue, key=lambda j: j.id):
        a = items.get(job.id)
        start = a.start if a else view.horizon
        end = a.end if a else view.horizon + job.estimate_min
        miss = end > job.deadline_min if a else job.deadline_min <= view.horizon
        misses += miss
        critical_misses += job.critical and miss
        lateness += max(0, end - job.deadline_min)
        wait += start - job.submission_min
        starts.append(start)
    changes = sum(
        job_id not in items or items[job_id].start != start
        for job_id, start in (previous or {}).items()
    )
    return critical_misses, misses, lateness, wait, changes, *starts


def hint(view: View, previous: dict[str, int] | None = None) -> Plan:
    plans = []
    for critical_first in (False, True):
        for weight in (0, 1, 3):
            order = sorted(
                view.queue,
                key=lambda j: (
                    critical_first and not j.critical,
                    j.deadline_min + weight * j.gpus * j.estimate_min,
                    j.deadline_min,
                    j.id,
                ),
            )
            scheduled, remaining = [], []
            reserved = list(view.running)
            for job in order:
                pick = place(view, job, reserved, min(job.deadline_min, view.horizon))
                if pick:
                    scheduled.append(pick)
                    reserved.append(pick)
                else:
                    remaining.append(job)
            plans.append(complete(view, scheduled, remaining))
    return min(plans, key=lambda plan: score(view, plan, previous))


def candidate(
    view: View,
    *,
    limit: float,
    formulation: str = "interval",
    previous: dict[str, int] | None = None,
) -> Solution:
    seed = hint(view, previous)
    solved = optimize(
        view, limit=limit, formulation=formulation, initial_plan=seed, previous=previous
    )
    if solved.plan.status == "optimal":
        return solved
    deferred = set(solved.plan.deferred)
    repaired = complete(
        view, list(solved.plan.scheduled), [j for j in view.queue if j.id in deferred]
    )
    best = min((solved.plan, seed, repaired), key=lambda plan: score(view, plan, previous))
    if best is solved.plan:
        return solved
    validate(view, best)
    reason = "retained constructive hint" if best is seed else "filled deferred jobs"
    return replace(solved, plan=replace(best, status="feasible", reason=reason))
