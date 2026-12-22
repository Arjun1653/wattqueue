"""Verify the complete fresh-seed panel and export auditable paired decisions."""

import argparse
import json
from collections import Counter
from itertools import permutations
from pathlib import Path

from summarize_reservations import percentile95, write_rows

ARMS = ("arrival_first", "protected", "unprotected", "reference")
SEEDS = range(34001, 34025)


def burst_tradeoffs(jobs, moved):
    def cohort(job):
        if job["critical"]:
            return "critical_arrival" if job["cohort"] == "arrival" else "other_critical"
        return "ordinary"

    changes = {}
    for arm in ARMS[1:]:
        changes[arm] = {}
        for name in ("critical_arrival", "other_critical", "ordinary"):
            group = [j for j in jobs if cohort(j) == name]
            changes[arm][name] = {
                "gained": sum(j["arrival_first_on"] and not j[f"{arm}_on"] for j in group),
                "lost": sum(j[f"{arm}_on"] and not j["arrival_first_on"] for j in group),
            }

    delays = [j["arrival_first_wait"] - j["protected_wait"] for j in moved]
    worst = max(delays, default=None)
    return {
        "deadline_changes": changes,
        "displaced": len(moved),
        "displaced_missed": sum(not j["arrival_first_on"] for j in moved),
        "displaced_deferred": sum(j["arrival_first_start"] is None for j in moved),
        "worst_delay_min": worst,
        "worst_jobs": [j for j, delay in zip(moved, delays, strict=True) if delay == worst],
    }


def analyze(raw: Path, out: Path, *, multi_critical: bool = False):
    seeds = range(35001, 35025) if multi_critical else SEEDS
    prefix = "multi-critical" if multi_critical else "critical-arrival"
    affinity, *records = map(json.loads, raw.read_text(encoding="utf-8-sig").splitlines())
    parents = {r["seed"]: r for r in records if "jobs" in r}
    calls = [r for r in records if "arm" in r]
    paired = {(r["seed"], r["arm"], r["repeat"]): r for r in calls}
    expected = {(s, a, n) for s in seeds for a in ARMS for n in (1, 2)}
    if (
        set(parents) != set(seeds)
        or set(paired) != expected
        or len(calls) != len(expected)
        or len(records) != len(seeds) + len(expected)
    ):
        raise ValueError("incomplete or duplicate panel")
    jobs = []
    orders = []
    for seed, parent in parents.items():
        order, reverse = (
            tuple(r["arm"] for r in calls if r["seed"] == seed and r["repeat"] == n) for n in (1, 2)
        )
        if order[::-1] != reverse:
            raise ValueError(f"unexpected repeat order for {seed}")
        orders.append(order)
        if len({j["id"] for j in parent["jobs"]}) != len(parent["jobs"]):
            raise ValueError(f"duplicate job for {seed}")
        if multi_critical:
            burst = [j for j in parent["jobs"] if j["cohort"] == "arrival"]
            critical_ids = {j["id"] for j in burst if j["critical"]}
            if (
                len(burst) != 8
                or any(j["submission"] != 5 for j in burst)
                or critical_ids != {"queued-40", "queued-41", "queued-42"}
            ):
                raise ValueError(f"unexpected critical burst for {seed}")
        for arm in ARMS:
            first, second = (paired[seed, arm, n] for n in (1, 2))
            for key in ("starts", "quality", "committed_breaches"):
                if first[key] != second[key]:
                    raise ValueError(f"inconsistent repeats for {seed} {arm} {key}")
        group = []
        for j in parent["jobs"]:
            row = {"seed": seed, **j}
            for arm in ARMS:
                start = paired[seed, arm, 1]["starts"].get(j["id"])
                row[f"{arm}_start"] = start
                row[f"{arm}_on"] = start is not None and start + j["duration"] <= j["deadline"]
                row[f"{arm}_wait"] = (parent["horizon"] if start is None else start) - j[
                    "submission"
                ]
            if j["cohort"] == "protected" and row["protected_start"] != row["parent_start"]:
                raise ValueError(f"baseline lost reservation on {seed}")
            group.append(row)
        for arm in ARMS:
            quality = paired[seed, arm, 1]["quality"]
            if (
                sum(j[f"{arm}_on"] for j in group) != quality["on_time"]
                or sum(j[f"{arm}_wait"] for j in group) != quality["wait_min"]
            ):
                raise ValueError(f"job totals disagree for {seed} {arm}")
        jobs.extend(group)
    if set(orders) != set(permutations(ARMS)):
        raise ValueError("unbalanced arm ordering")

    promises = [j for j in jobs if j["cohort"] == "protected"]
    arrivals = [j for j in jobs if j["cohort"] == "arrival" and j["critical"]]
    moved = [j for j in promises if j["arrival_first_start"] != j["parent_start"]]
    worst = max(Counter(j["seed"] for j in moved).values(), default=0)
    scores = {}
    for arm in ARMS:
        times = [r["elapsed_s"] for r in calls if r["arm"] == arm]
        scores[arm] = {
            "p95_s": percentile95(times),
            "over_2s": sum(t > 2 for t in times),
            "arrivals_critical_on": sum(j[f"{arm}_on"] for j in arrivals),
            "exact": sum(j[f"{arm}_start"] == j["parent_start"] for j in promises),
            "on": sum(j[f"{arm}_on"] for j in jobs),
            "critical_on": sum(j[f"{arm}_on"] for j in jobs if j["critical"]),
            "deferred": sum(j[f"{arm}_start"] is None for j in jobs),
            "total_wait_min": sum(j[f"{arm}_wait"] for j in jobs),
            "p95_wait_min": percentile95([j[f"{arm}_wait"] for j in jobs]),
        }
    comparisons = {}
    for arm in ARMS[1:]:
        comparisons[arm] = {
            "gains": sum(j["arrival_first_on"] and not j[f"{arm}_on"] for j in jobs),
            "losses": sum(j[f"{arm}_on"] and not j["arrival_first_on"] for j in jobs),
            "missed_critical_arrival_ids": [
                (j["seed"], j["id"])
                for j in arrivals
                if j[f"{arm}_on"] and not j["arrival_first_on"]
            ],
        }
    new = scores["arrival_first"]
    gates = {
        "arrival_deadlines": new["arrivals_critical_on"]
        > scores["protected"]["arrivals_critical_on"]
        and not any(
            comparisons[a]["missed_critical_arrival_ids"] for a in ("unprotected", "reference")
        ),
        "parent_starts": new["exact"] >= 0.95 * len(promises)
        and worst <= 2
        and not any(j["critical"] for j in moved),
        "latency": new["p95_s"] <= 2,
    }
    write_rows(out / f"{prefix}-jobs.csv", jobs)
    write_rows(
        out / f"{prefix}-samples.csv",
        [
            {k: v for k, v in r.items() if k not in ("starts", "quality")} | r["quality"]
            for r in calls
        ],
    )
    return {
        **affinity,
        "jobs": len(jobs),
        "critical": sum(j["critical"] for j in jobs),
        "critical_arrivals": len(arrivals),
        "promises": len(promises),
        "critical_promises": sum(j["critical"] for j in promises),
        "worst_exact_losses": worst,
        "scores": scores,
        "comparisons": comparisons,
        "gates": gates,
        **(burst_tradeoffs(jobs, moved) if multi_critical else {}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--multi-critical", action="store_true", help="score frozen seeds 35001–35024"
    )
    args = parser.parse_args()
    print(json.dumps(analyze(args.raw, args.out, multi_critical=args.multi_critical), indent=2))
