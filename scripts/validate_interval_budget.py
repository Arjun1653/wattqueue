"""Paired validation of two frozen interval budgets on fresh mixed queues."""

import json
import platform
import sys
from dataclasses import replace
from math import ceil
from random import Random
from statistics import median

import ortools
from profile_planning import measure
from sweep_interval import pin_four_cores

from wattqueue.contracts import Request, Window
from wattqueue.planning import Assignment, View, greedy
from wattqueue.validation import validate

SEEDS = range(31001, 31025)
BUDGETS = (0.2, 1.0)


def mixed_view(seed: int) -> View:
    rng = Random(seed)
    running = []
    for i in range(2):
        elapsed = rng.randrange(1, 7) * 5
        remaining = rng.randrange(4, 19) * 5
        gpus = rng.choice((1, 2, 3))
        job = Request(
            id=f"running-{i}",
            gpus=gpus,
            submission_min=-elapsed - 10,
            deadline_min=remaining + 30,
            started_min=-elapsed,
            estimate_min=elapsed + remaining,
            estimate_w=gpus * rng.choice((250, 265, 280, 300)),
        )
        running.append(Assignment(job, -elapsed, remaining))
    queue = []
    for i in range(48):
        gpus = rng.choice((1, 2, 4))
        submitted = -5 * rng.randrange(13)
        queue.append(
            Request(
                id=f"queued-{i:02d}",
                gpus=gpus,
                submission_min=submitted,
                deadline_min=submitted + 5 * rng.randint(18, 144),
                critical=i % 10 == 0,
                estimate_min=rng.choice((15, 30, 60, 90)),
                estimate_w=gpus * rng.choice((250, 265, 280, 300)),
            )
        )
    return View(
        0,
        1440,
        5,
        8,
        2400,
        (Window(start_min=30, end_min=150, watts=1920),),
        tuple(queue),
        tuple(running),
    )


def no_cut_excess(view: View) -> int:
    # A single feasible counterexample demonstrates that adding the cut
    # changes the feasible set without using a timed solver run as the control.
    uncut = replace(view, windows=())
    plan = greedy(uncut, "B")
    validate(uncut, plan)
    (window,) = view.windows
    active = (*view.running, *plan.scheduled)
    return max(
        0,
        max(
            sum(a.job.estimate_w for a in active if a.start <= t < a.end)
            for t in range(window.start_min, window.end_min)
        )
        - window.watts,
    )


def paired_quality(runs: list[dict], jobs: list[dict]) -> list[dict]:
    """Compare outcomes for the same jobs. Count each seed's decisions once."""
    quality = {(r["seed"], r["limit"]): r for r in runs if r["repeat"] == 1}
    paired = []
    for seed in SEEDS:
        candidate = quality[seed, 0.2]
        reference = quality[seed, 1.0]
        on_time = {
            limit: {
                j["job"]
                for j in jobs
                if j["seed"] == seed
                and j["limit"] == limit
                and j["finish"] is not None
                and j["finish"] <= j["deadline"]
            }
            for limit in BUDGETS
        }
        critical = {j["job"] for j in jobs if j["seed"] == seed and j["critical"]}
        lost = on_time[1.0] - on_time[0.2]
        gained = on_time[0.2] - on_time[1.0]
        paired.append(
            {
                "seed": seed,
                "lost_ids": " ".join(sorted(lost)),
                "gained_ids": " ".join(sorted(gained)),
                "critical_lost_ids": " ".join(sorted(lost & critical)),
                "critical_gained_ids": " ".join(sorted(gained & critical)),
                "delta_on_time": len(gained) - len(lost),
                "delta_lateness_min": candidate["lateness_min"] - reference["lateness_min"],
                "delta_total_wait_min": candidate["wait_min"] - reference["wait_min"],
                "delta_p95_wait_min": candidate["p95_wait_min"] - reference["p95_wait_min"],
                "total_wait_change_pct": 100 * (candidate["wait_min"] / reference["wait_min"] - 1),
                "p95_wait_change_pct": 100
                * (candidate["p95_wait_min"] / reference["p95_wait_min"] - 1),
            }
        )
    return paired


def paired_intervals(pairs: list[dict]) -> dict:
    """Exploratory percentile intervals for mean paired effects across workload seeds."""
    rng = Random(820)
    effects = {"on_time_jobs_per_seed": [], "mean_wait_min_per_queued_job": []}
    for _ in range(10000):
        draw = rng.choices(pairs, k=len(pairs))
        effects["on_time_jobs_per_seed"].append(sum(r["delta_on_time"] for r in draw) / len(draw))
        effects["mean_wait_min_per_queued_job"].append(
            sum(r["delta_total_wait_min"] for r in draw) / (48 * len(draw))
        )
    intervals = {}
    for name, values in effects.items():
        values.sort()
        intervals[name] = [values[249], values[9749]]
    return intervals


def main() -> None:
    affinity = pin_four_cores()
    warm = mixed_view(31000)
    for limit in BUDGETS:
        measure(warm, "interval", limit=limit)
    rows, jobs = [], []
    views = {s: mixed_view(s) for s in SEEDS}
    excess = {s: no_cut_excess(v) for s, v in views.items()}
    # Reverse the order within each seed's pair on the second pass.
    order = Random(4701)
    seeds = list(SEEDS)
    for repeat in range(2):
        order.shuffle(seeds)
        for seed in seeds:
            limits = BUDGETS if (seed + repeat) % 2 == 0 else BUDGETS[::-1]
            view = views[seed]
            for limit in limits:
                sample = measure(view, "interval", limit=limit, include_starts=True)
                starts = sample.pop("starts")
                quality = sample.pop("quality")
                rows.append(
                    {"seed": seed, "repeat": repeat + 1, "limit": limit, **sample, **quality}
                )
                if repeat == 0:
                    for job in view.queue:
                        start = starts.get(job.id)
                        jobs.append(
                            {
                                "seed": seed,
                                "limit": limit,
                                "job": job.id,
                                "critical": job.critical,
                                "submitted": job.submission_min,
                                "deadline": job.deadline_min,
                                "start": start,
                                "finish": None if start is None else start + job.estimate_min,
                            }
                        )
            print(f"Pass {repeat + 1}, seed {seed} complete", file=sys.stderr, flush=True)
    for seed in SEEDS:
        for limit in BUDGETS:
            samples = [r for r in rows if r["seed"] == seed and r["limit"] == limit]
            if len({(r["schedule_sha256"], r["status"]) for r in samples}) != 1:
                raise RuntimeError(f"Non-reproducible plan for seed {seed}, limit {limit}")
    summary = {}
    for limit in BUDGETS:
        times = sorted(r["elapsed_s"] for r in rows if r["limit"] == limit)
        summary[limit] = {
            "median_s": median(times),
            "p95_s": times[ceil(0.95 * len(times)) - 1],
            "over_2s": sum(t > 2 for t in times),
        }
    pairs = paired_quality(rows, jobs)
    print(
        json.dumps(
            {
                "affinity": affinity,
                "os": platform.platform(),
                "python": platform.python_version(),
                "ortools": ortools.__version__,
                "summary": summary,
                "no_cut_excess_w": excess,
                "paired_quality": pairs,
                "paired_95pct_intervals": paired_intervals(pairs),
                "runs": rows,
                "jobs": jobs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
