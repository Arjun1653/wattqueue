"""Frozen four-way comparison on independent mixed-queue seeds; stdout is JSON Lines."""

import argparse
import json
import sys
from itertools import permutations
from math import ceil
from pathlib import Path
from random import Random
from statistics import median

from interval_hint import candidate
from profile_planning import measure
from sweep_interval import pin_four_cores
from validate_interval_budget import mixed_view

from wattqueue.optimizer import optimize

ARMS = {
    "original_0.1": (optimize, 0.1),
    "original_0.2": (optimize, 0.2),
    "original_1.0": (optimize, 1.0),
    "candidate_0.1": (candidate, 0.1),
}


def summarize(path: Path) -> dict:
    raw = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]
    affinity, samples = raw[0]["affinity"], raw[1:]
    lookup = {(s["seed"], s["repeat"], s["arm"]): s for s in samples}
    seeds = range(32001, 32025)
    required = {(seed, rep, arm) for seed in seeds for rep in (1, 2) for arm in ARMS}
    if set(lookup) != required or len(samples) != len(required):
        raise ValueError("incomplete or duplicate measurements")
    views = {seed: mixed_view(seed) for seed in seeds}
    summaries = {}
    for arm in ARMS:
        times = sorted(s["elapsed_s"] for s in samples if s["arm"] == arm)
        first = [lookup[seed, 1, arm]["quality"] for seed in seeds]
        if any(a != lookup[seed, 2, arm]["quality"] for seed, a in zip(seeds, first, strict=True)):
            raise ValueError(f"plan or status varied across repeats for {arm}")
        summaries[arm] = {
            "p50_s": median(times),
            "p95_s": times[ceil(0.95 * len(times)) - 1],
            "over_2s": sum(t > 2 for t in times),
            **{
                field: sum(q[field] for q in first)
                for field in ("on_time", "critical_on_time", "deferred", "lateness_min", "wait_min")
            },
        }
        pooled_waits = sorted(
            lookup[seed, 1, arm]["starts"].get(job.id, views[seed].horizon) - job.submission_min
            for seed in seeds
            for job in views[seed].queue
        )
        summaries[arm]["pooled_p95_wait_min"] = pooled_waits[ceil(0.95 * len(pooled_waits)) - 1]
    pairs = []
    for seed in seeds:
        view = views[seed]

        def on_time(sample, view=view):
            starts = sample["starts"]
            return {
                j.id
                for j in view.queue
                if j.id in starts and starts[j.id] + j.estimate_min <= j.deadline_min
            }

        candidate_run = lookup[seed, 1, "candidate_0.1"]
        for reference in ("original_0.1", "original_0.2", "original_1.0"):
            baseline = lookup[seed, 1, reference]
            lost = on_time(baseline) - on_time(candidate_run)
            gained = on_time(candidate_run) - on_time(baseline)
            critical = {j.id for j in view.queue if j.critical}
            current, prior = candidate_run["quality"], baseline["quality"]
            pairs.append(
                {
                    "seed": seed,
                    "reference": reference,
                    "lost_ids": sorted(lost),
                    "gained_ids": sorted(gained),
                    "lost_critical": sorted(lost & critical),
                    "gained_critical": sorted(gained & critical),
                    "total_wait_delta_pct": 100 * (current["wait_min"] / prior["wait_min"] - 1),
                    "p95_wait_delta_pct": 100
                    * (current["p95_wait_min"] / prior["p95_wait_min"] - 1),
                }
            )
    return {"affinity": affinity, "summary": summaries, "pairs": pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summarize", type=Path, metavar="JSONL")
    args = parser.parse_args()
    if args.summarize:
        print(json.dumps(summarize(args.summarize), indent=2))
        return
    print(json.dumps({"affinity": pin_four_cores()}), flush=True)
    for planner, limit in ARMS.values():
        measure(mixed_view(32000), "interval", limit=limit, planner=planner)
    # All 24 permutations occur once per pass. Reverse within-seed order on pass two.
    orders = list(permutations(ARMS))
    rng = Random(6418)
    rng.shuffle(orders)
    seeds = list(range(32001, 32025))
    for rep in (1, 2):
        rng.shuffle(seeds)
        for seed in seeds:
            view = mixed_view(seed)
            order = orders[seed - 32001]
            for arm in order if rep == 1 else reversed(order):
                planner, limit = ARMS[arm]
                sample = measure(
                    view, "interval", planner=planner, limit=limit, include_starts=True
                )
                print(json.dumps({"seed": seed, "repeat": rep, "arm": arm, **sample}), flush=True)
            print(f"Pass {rep}, seed {seed} complete", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
