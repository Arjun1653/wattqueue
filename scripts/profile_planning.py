"""One synthetic 50-job latency diagnostic, excluding interpreter startup.

Run with uv run python scripts/profile_planning.py. Wall times include model construction and plan validation. This diagnostic cannot estimate a production p95.
"""

import json
import os
import platform
from random import Random
from time import perf_counter
from unittest.mock import patch

from ortools.sat.python import cp_model

from wattqueue.contracts import Request, Window
from wattqueue.optimizer import optimize
from wattqueue.planning import View
from wattqueue.validation import validate


def main() -> None:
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
    view = View(
        0, 1440, 5, 8, 2400, (Window(start_min=360, end_min=480, watts=1920),), tuple(jobs), ()
    )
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
        solution = optimize(view)
    validate(view, solution.plan)
    elapsed = perf_counter() - start
    print(
        json.dumps(
            {
                "source": "synthetic",
                "python": platform.python_version(),
                "processor": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "jobs": len(jobs),
                "scheduled": len(solution.plan.scheduled),
                "status": solution.plan.status,
                "elapsed_s": elapsed,
                "solver_call_s": solve_seconds,
                "construction_validation_other_s": elapsed - solve_seconds,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
