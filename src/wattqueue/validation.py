"""Independent half-open interval sweep for all published plans."""

import itertools

from .planning import Plan, View


def validate(view: View, plan: Plan) -> list[tuple[int, int, int]]:
    """Raise on invalid admissions. Return unavoidable committed watt breaches."""
    queue = {j.id: j for j in view.queue}
    accounted = [a.job.id for a in plan.scheduled] + list(plan.deferred)
    if sorted(accounted) != sorted(queue):
        raise ValueError("lost, unknown or duplicate queue entry")
    for a in plan.scheduled:
        j = queue[a.job.id]
        duration = ((j.estimate_min + view.slot - 1) // view.slot) * view.slot
        if (
            j != a.job
            or a.start < max(j.submission_min, view.now)
            or a.start % view.slot
            or a.end != a.start + duration
            or a.end > view.horizon
        ):
            raise ValueError(f"{j.id}: invalid reservation time or resource request")
    points = {view.now, view.horizon}
    for a in (*view.running, *plan.scheduled):
        points.update((a.start, a.end))
    for b in view.windows:
        points.update((b.start_min, b.end_min))
    times = sorted(t for t in points if view.now <= t <= view.horizon)
    breaches = []
    for lo, hi in itertools.pairwise(times):
        active = [a for a in (*view.running, *plan.scheduled) if a.start <= lo < a.end]
        if sum(a.job.gpus for a in active) > view.gpus:
            raise ValueError(f"GPU capacity exceeded at minute {lo}")
        limit = next((b.watts for b in view.windows if b.start_min <= lo < b.end_min), view.base_w)
        excess = sum(a.job.estimate_w for a in active) - limit
        if excess > 0:
            if any(a in plan.scheduled for a in active):
                raise ValueError(f"new admission exceeds budget at minute {lo}")
            breaches.append((lo, hi, excess))
    return breaches
