"""Trace lexicographic stage exits on the two published diagnostic workloads."""

import json

from sweep_interval import pin_four_cores
from validate_interval_budget import mixed_view

from wattqueue.optimizer import optimize


def trace_case(seed, limit):
    view = mixed_view(seed)
    stages = []

    def record(stage, solver, plan):
        response = solver.response_proto
        rows = []
        if plan:
            starts = {a.job.id: a.start for a in plan.scheduled}
            for j in view.queue:
                start = starts.get(j.id)
                rows.append(
                    {
                        "id": j.id,
                        "start": start,
                        "finish": None if start is None else start + j.estimate_min,
                        "deadline": j.deadline_min,
                    }
                )
        stages.append(
            {
                "stage": stage,
                "status": solver.status_name(response.status),
                "objective": solver.objective_value if plan else None,
                "bound": solver.best_objective_bound,
                "dt": response.deterministic_time,
                "wall_s": response.wall_time,
                "jobs": rows,
            }
        )

    result = optimize(view, formulation="interval", limit=limit, trace=record)
    return {"seed": seed, "limit": limit, "status": result.plan.status, "stages": stages}


if __name__ == "__main__":
    pin_four_cores()
    print(
        json.dumps(
            [trace_case(seed, limit) for seed in (31004, 31017) for limit in (0.2, 1.0)], indent=2
        )
    )
