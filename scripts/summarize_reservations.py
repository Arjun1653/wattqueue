"""Summarize a complete reservation experiment and export job-level paired differences."""

import argparse
import csv
import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median


def percentile95(values):
    return sorted(values)[ceil(0.95 * len(values)) - 1]


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def analyze(path: Path, directory: Path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]
    topology = rows[0]["affinity"]
    parents = {r["seed"]: r for r in rows if "jobs" in r}
    runs = [r for r in rows if "arm" in r]
    seeds = range(33001, 33025)
    arms = ("protected", "unprotected", "reference")
    lookup = {(r["seed"], r["arm"], r["repeat"]): r for r in runs}
    required = {(s, a, n) for s in seeds for a in arms for n in (1, 2)}
    if set(lookup) != required or len(runs) != len(required) or set(parents) != set(seeds):
        raise ValueError("missing or duplicated experiment cases")
    jobs = []
    for seed in seeds:
        parent = parents[seed]
        for j in parent["jobs"]:
            row = {"seed": seed, **j}
            for arm in arms:
                first, second = lookup[seed, arm, 1], lookup[seed, arm, 2]
                if first["quality"] != second["quality"] or first["starts"] != second["starts"]:
                    raise ValueError("nondeterministic plan")
                t = first["starts"].get(j["id"])
                row[f"{arm}_start"] = t
                row[f"{arm}_on_time"] = t is not None and t + j["duration"] <= j["deadline"]
                row[f"{arm}_wait"] = (t if t is not None else parent["horizon"]) - j["submission"]
            if j["cohort"] == "protected" and row["protected_start"] != j["parent_start"]:
                raise ValueError("lost a protected start")
            for arm in ("unprotected", "reference"):
                row[f"extra_wait_vs_{arm}"] = row["protected_wait"] - row[f"{arm}_wait"]
            jobs.append(row)
    samples = [
        {k: v for k, v in r.items() if k not in ("starts", "quality", "formulation")} | r["quality"]
        for r in runs
    ]
    write_rows(directory / "reservation-samples.csv", samples)
    write_rows(directory / "reservation-jobs.csv", jobs)
    summary = {}
    for arm in arms:
        times = [r["elapsed_s"] for r in runs if r["arm"] == arm]
        waits = [j[f"{arm}_wait"] for j in jobs]
        on_time = sum(j[f"{arm}_on_time"] for j in jobs)
        assert on_time == sum(lookup[s, arm, 1]["quality"]["on_time"] for s in seeds)
        assert sum(waits) == sum(lookup[s, arm, 1]["quality"]["wait_min"] for s in seeds)
        summary[arm] = {
            "median_s": median(times),
            "p95_s": percentile95(times),
            "over_2s": sum(t > 2 for t in times),
            "on_time": on_time,
            "critical_on_time": sum(j["critical"] and j[f"{arm}_on_time"] for j in jobs),
            "deferred": sum(j[f"{arm}_start"] is None for j in jobs),
            "wait_min": sum(waits),
            "p95_wait_min": percentile95(waits),
        }
    cohorts = []
    for arm in ("unprotected", "reference"):
        for cohort in sorted({j["cohort"] for j in jobs}) + ["all"]:
            group = [j for j in jobs if j["cohort"] == cohort or cohort == "all"]
            delta = [j[f"extra_wait_vs_{arm}"] for j in group]
            lost = [j for j in group if j[f"{arm}_on_time"] and not j["protected_on_time"]]
            gained = [j for j in group if j["protected_on_time"] and not j[f"{arm}_on_time"]]
            cohorts.append(
                {
                    "comparator": arm,
                    "cohort": cohort,
                    "jobs": len(group),
                    "prior_on_time_retained": sum(
                        j["protected_on_time"]
                        for j in group
                        if j["cohort"] in ("protected", "invalidated")
                    ),
                    "lost": len(lost),
                    "gained": len(gained),
                    "critical_lost": sum(j["critical"] for j in lost),
                    "critical_gained": sum(j["critical"] for j in gained),
                    "longer": sum(x > 0 for x in delta),
                    "shorter": sum(x < 0 for x in delta),
                    "net_extra_min": sum(delta),
                    "median_delta": median(delta),
                    "gross_extra_min": sum(max(x, 0) for x in delta),
                    "max_extra_min": max(delta),
                }
            )
    output = {
        "affinity": topology,
        "jobs": len(jobs),
        "critical": sum(j["critical"] for j in jobs),
        "cohort_counts": dict(Counter(j["cohort"] for j in jobs)),
        "summary": summary,
        "cohorts": cohorts,
    }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path)
    parser.add_argument("directory", type=Path, help="existing output directory for the two CSVs")
    args = parser.parse_args()
    print(json.dumps(analyze(args.jsonl, args.directory), indent=2))
