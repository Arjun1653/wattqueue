"""Paired warm-process comparison on the original seed-2022 50-job workload."""

import argparse
import json
import os
import platform
import sys
from hashlib import sha256
from math import ceil
from random import Random
from statistics import median
from time import perf_counter
from unittest.mock import patch

import ortools
from ortools.sat.python import cp_model

from wattqueue.contracts import Request, Window
from wattqueue.optimizer import optimize
from wattqueue.planning import View
from wattqueue.validation import validate


def workload() -> View:
    rng = Random(2022)
    jobs = []
    for i in range(50):
        gpus = rng.choice([1, 2, 4])
        jobs.append(
            Request(
                id=f"synthetic-{i:02d}",
                submission_min=0,
                gpus=gpus,
                estimate_min=rng.choice([15, 30, 60, 90]),
                estimate_w=gpus * 240,
                deadline_min=rng.randrange(24, 270) * 5,
                critical=i % 10 == 0,
            )
        )
    return View(
        0, 1440, 5, 8, 2400, (Window(start_min=360, end_min=480, watts=1920),), tuple(jobs), ()
    )


def measure(
    view: View,
    formulation: str,
    *,
    limit: float = 1.0,
    include_starts: bool = False,
    allow_committed_breaches: bool = False,
    planner=optimize,
) -> dict:
    solve_seconds = 0.0
    solve = cp_model.CpSolver.solve

    def timed_solve(solver, model):
        nonlocal solve_seconds
        start = perf_counter()
        try:
            return solve(solver, model)
        finally:
            solve_seconds += perf_counter() - start

    start = perf_counter()
    with patch.object(cp_model.CpSolver, "solve", timed_solve):
        solution = planner(view, formulation=formulation, limit=limit)
    breaches = validate(view, solution.plan)
    elapsed = perf_counter() - start
    if breaches and not allow_committed_breaches:
        raise ValueError("unexpected power breach on the synthetic workload")
    plan = solution.plan
    starts = {a.job.id: a.start for a in plan.scheduled}
    ends = {a.job.id: a.end for a in plan.scheduled}
    waits = sorted(starts.get(j.id, view.horizon) - j.submission_min for j in view.queue)
    quality = {
        "status": plan.status,
        "reason": plan.reason,
        "scheduled": len(starts),
        "deferred": len(plan.deferred),
        "on_time": sum(j.id in ends and ends[j.id] <= j.deadline_min for j in view.queue),
        "critical_on_time": sum(
            j.critical and j.id in ends and ends[j.id] <= j.deadline_min for j in view.queue
        ),
        "lateness_min": sum(
            max(0, ends.get(j.id, view.horizon + j.estimate_min) - j.deadline_min)
            for j in view.queue
        ),
        "wait_min": sum(waits),
        "p95_wait_min": waits[ceil(0.95 * len(waits)) - 1] if waits else 0,
        "schedule_sha256": sha256(json.dumps(starts, sort_keys=True).encode()).hexdigest(),
    }
    return {
        "formulation": formulation,
        "elapsed_s": elapsed,
        "solver_s": solve_seconds,
        "other_s": elapsed - solve_seconds,
        **({"committed_breaches": breaches} if allow_committed_breaches else {}),
        "quality": quality,
        **({"starts": starts} if include_starts else {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=20)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    view = workload()
    models = ("indexed", "interval")
    for name in models:
        measure(view, name)
    runs = []
    for i in range(args.pairs):
        for name in models if i % 2 == 0 else reversed(models):
            runs.append({"pair": i + 1, **measure(view, name)})
        print(f"Finished pair {i + 1}/{args.pairs}", file=sys.stderr, flush=True)
    summary = {}
    for name in models:
        samples = [r for r in runs if r["formulation"] == name]
        elapsed = sorted(r["elapsed_s"] for r in samples)
        summary[name] = {
            "median_s": median(elapsed),
            "p95_s": elapsed[ceil(0.95 * len(elapsed)) - 1],
            "median_solver_s": median(r["solver_s"] for r in samples),
            "median_other_s": median(r["other_s"] for r in samples),
            "distinct_schedules": len({r["quality"]["schedule_sha256"] for r in samples}),
        }
    print(
        json.dumps(
            {
                "seed": 2022,
                "python": platform.python_version(),
                "ortools": ortools.__version__,
                "os": platform.platform(),
                "processor": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "jobs": len(view.queue),
                "critical_jobs": sum(j.critical for j in view.queue),
                "workload_sha256": sha256(
                    json.dumps([j.model_dump() for j in view.queue], sort_keys=True).encode()
                ).hexdigest(),
                "deterministic_limit": 1.0,
                "workers": 1,
                "warmup_pairs": 1,
                "summary": summary,
                "runs": runs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
