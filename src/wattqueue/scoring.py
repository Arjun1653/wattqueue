"""Outcome-only scoring after replay, with flat per-job active GPU loads."""

from itertools import pairwise

from .contracts import Scenario
from .planning import budget
from .replay import Replay


def score(scenario: Scenario, run: Replay) -> dict:
    stop = scenario.horizon_min
    last = run.decisions[-1].view
    outcomes = {o.job_id: o for o in scenario.outcomes}
    finished = {a.job.id: a.end for a in run.completed}
    due = [j for j in scenario.jobs if 0 <= j.deadline_min <= stop]
    boundaries = {0, stop}
    spans = []
    for a in (*run.completed, *last.running):
        end = finished.get(a.job.id, stop)
        spans.append((max(0, a.start), end, a.job.id))
        boundaries.update((max(0, a.start), end))
    for b in scenario.windows:
        boundaries.update((b.start_min, b.end_min))
    series = []
    for lo, hi in pairwise(sorted(boundaries)):
        active = [key for start, end, key in spans if start <= lo < end]
        load = sum(outcomes[key].active_w for key in active)
        limit = budget(last, lo)
        series.append(
            {
                "start_min": lo,
                "end_min": hi,
                "active_jobs": active,
                "active_w": load,
                "budget_w": limit,
                "excess_w": max(0, load - limit),
            }
        )
    return {
        "due": len(due),
        "on_time": sum(finished.get(j.id, stop + 1) <= j.deadline_min for j in due),
        "critical_due": sum(j.critical for j in due),
        "critical_on_time": sum(
            j.critical and finished.get(j.id, stop + 1) <= j.deadline_min for j in due
        ),
        "backlog": [
            j.id for j in scenario.jobs if j.submission_min <= stop and j.id not in finished
        ],
        "peak_excess_w": max((r["excess_w"] for r in series), default=0),
        "minutes_over_budget": sum(r["end_min"] - r["start_min"] for r in series if r["excess_w"]),
        "excess_wh": sum((r["end_min"] - r["start_min"]) * r["excess_w"] / 60 for r in series),
        "realized_intervals": series,
    }
