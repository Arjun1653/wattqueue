"""Paired reservation-protection replays: stdout is one JSON object per line."""

import json
import sys
from dataclasses import replace
from functools import partial
from itertools import combinations, permutations
from random import Random

from interval_hint import candidate
from profile_planning import measure
from sweep_interval import pin_four_cores
from validate_interval_budget import mixed_view

from wattqueue.optimizer import Solution, optimize
from wattqueue.planning import Assignment, Plan, View, candidates, fits
from wattqueue.validation import validate

ARMS = ("protected", "unprotected", "reference")


def event(seed: int) -> tuple[View, Plan, View]:
    source = mixed_view(seed)
    parent_view = replace(source, queue=source.queue[:-8])
    parent = candidate(parent_view, limit=0.1).plan
    validate(parent_view, parent)
    now = 5
    # Release completions and honor every start strictly before this observation.
    running = [a for a in (*source.running, *parent.scheduled) if a.start < now < a.end]
    committed_ids = {a.job.id for a in parent.scheduled if a.start < now}
    running = [replace(a, end=a.end + 30) if a.job.id == "running-0" else a for a in running]
    old = tuple(j for j in parent_view.queue if j.id not in committed_ids)
    new = tuple(
        j.model_copy(
            update={"submission_min": now, "deadline_min": now + j.deadline_min - j.submission_min}
        )
        for j in source.queue[-8:]
    )
    return parent_view, parent, replace(source, now=now, running=tuple(running), queue=old + new)


def reservations(view: View, parent: Plan) -> tuple[Assignment, ...]:
    ids = {j.id for j in view.queue}
    eligible = [
        a
        for a in parent.scheduled
        if a.job.id in ids and a.end <= a.job.deadline_min and a.start >= view.now
    ]
    chosen = []
    occupied = list(view.running)
    for a in sorted(eligible, key=lambda a: (not a.job.critical, a.start, a.job.id)):
        if fits(view, a, occupied):
            chosen.append(a)
            occupied.append(a)
    return tuple(chosen)


def previous_starts(view: View, parent: Plan) -> dict[str, int]:
    ids = {j.id for j in view.queue}
    return {a.job.id: a.start for a in parent.scheduled if a.job.id in ids}


def arrival_locks(view: View, parent: Plan, locked: tuple[Assignment, ...]):
    old = {a.job.id for a in parent.scheduled} | set(parent.deferred)
    arrivals = sorted(
        (j for j in view.queue if j.critical and j.id not in old),
        key=lambda j: (j.deadline_min, j.id),
    )
    remaining = list(locked)
    budget = 2
    for job in arrivals:
        options = []
        for pick in candidates(view, job, view.now):
            if pick.end > job.deadline_min:
                break
            overlaps = sorted(
                (
                    a
                    for a in remaining
                    if not a.job.critical and a.start < pick.end and pick.start < a.end
                ),
                key=lambda a: a.job.id,
            )
            options.append((pick, overlaps))
        for count in range(budget + 1):
            placed = False
            for pick, overlaps in options:
                for release in combinations(overlaps, count):
                    kept = [a for a in remaining if a not in release]
                    if fits(view, pick, [*view.running, *kept]):
                        remaining = [*kept, pick]
                        budget -= count
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break
    return tuple(remaining)


def replan(view: View, *, formulation: str, limit: float, arm: str, parent: Plan) -> Solution:
    previous = previous_starts(view, parent)
    if arm == "reference":
        return optimize(view, formulation=formulation, limit=limit, previous=previous)
    if arm == "unprotected":
        return candidate(view, formulation=formulation, limit=limit, previous=previous)
    if arm not in ("protected", "arrival_first"):
        raise ValueError(arm)
    locked = reservations(view, parent)
    if arm == "arrival_first":
        locked = arrival_locks(view, parent, locked)
    ids = {a.job.id for a in locked}
    residual = replace(
        view,
        running=(*view.running, *locked),
        queue=tuple(j for j in view.queue if j.id not in ids),
    )
    sol = candidate(
        residual,
        formulation=formulation,
        limit=limit,
        previous={k: t for k, t in previous.items() if k not in ids},
    )
    combined = replace(sol.plan, scheduled=(*locked, *sol.plan.scheduled))
    # Optimality, if proved, concerns only free jobs under the fixed reservations.
    if combined.status == "optimal" and locked:
        combined = replace(combined, status="optimal-given-reservations")
    validate(view, combined)
    return replace(sol, plan=combined)


def run_case(seed, record_parent=False, *, build_event=event):
    before, parent, view = build_event(seed)
    if record_parent:
        locked = {a.job.id for a in reservations(view, parent)}
        starts = previous_starts(view, parent)
        old_ids = {j.id for j in before.queue}
        jobs = []
        for j in view.queue:
            start = starts.get(j.id)
            if j.id in locked:
                cohort = "protected"
            elif start is not None and start + j.estimate_min <= j.deadline_min:
                cohort = "invalidated"
            elif j.id in old_ids:
                cohort = "previously_late_or_deferred"
            else:
                cohort = "arrival"
            jobs.append(
                {
                    "id": j.id,
                    "critical": j.critical,
                    "submission": j.submission_min,
                    "deadline": j.deadline_min,
                    "duration": j.estimate_min,
                    "parent_start": start,
                    "cohort": cohort,
                }
            )
        print(
            json.dumps(
                {
                    "seed": seed,
                    "jobs": jobs,
                    "committed": [(a.job.id, a.start, a.end) for a in view.running],
                    "horizon": view.horizon,
                }
            ),
            flush=True,
        )
    return view, parent


def run_panel(first_seed, arms, *, build_event=event):
    print(json.dumps({"affinity": pin_four_cores()}), flush=True)
    v, p = run_case(first_seed - 1, build_event=build_event)
    for arm in arms:
        measure(
            v,
            "interval",
            limit=1.0 if arm == "reference" else 0.1,
            planner=partial(replan, arm=arm, parent=p),
            allow_committed_breaches=True,
        )
    seeds = list(range(first_seed, first_seed + 24))
    cases = {s: run_case(s, True, build_event=build_event) for s in seeds}
    rng = Random(8807)
    orders = list(permutations(arms))
    orders *= len(seeds) // len(orders)
    rng.shuffle(orders)
    for rep in (1, 2):
        rng.shuffle(seeds)
        for seed in seeds:
            view, parent = cases[seed]
            order = orders[seed - first_seed]
            for arm in order if rep == 1 else reversed(order):
                sample = measure(
                    view,
                    "interval",
                    limit=1.0 if arm == "reference" else 0.1,
                    planner=partial(replan, arm=arm, parent=parent),
                    include_starts=True,
                    allow_committed_breaches=True,
                )
                print(json.dumps({"seed": seed, "repeat": rep, "arm": arm, **sample}), flush=True)
            print(f"Pass {rep}, seed {seed} complete", file=sys.stderr, flush=True)


if __name__ == "__main__":
    run_panel(33001, ARMS)
