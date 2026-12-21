"""A deterministic replay. Only due starts are committed, after same-time releases."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .forecast import Predictor

from .contracts import Request, Scenario
from .planning import Assignment, Plan, View, ceil_slot, greedy
from .validation import validate


@dataclass(frozen=True)
class Decision:
    view: View
    plan: Plan
    events: tuple[str, ...]
    committed_excess: tuple[tuple[int, int, int], ...]


@dataclass(frozen=True)
class Replay:
    decisions: tuple[Decision, ...]
    completed: tuple[Assignment, ...]


def replay(scenario: Scenario, policy: str = "A", predictor: "Predictor | None" = None) -> Replay:
    if policy not in ("A", "B", "C", "D", "E"):
        raise ValueError("unknown scheduling policy")
    if policy in ("D", "E") and predictor is None:
        raise ValueError("D and E require a frozen forecast artifact")
    jobs = scenario.jobs
    estimates = {}

    def forecast(j: Request) -> Request:
        if predictor is None:
            return j
        if j.id not in estimates:
            submitted = scenario.epoch_utc.timestamp() + 60 * j.submission_min
            if submitted < predictor.model["periods"][-1]["end_s"]:
                raise ValueError(f"{j.id}: model unavailable at submission")
            runtime = predictor.estimate(j.gpus, "duration_min", policy in ("D", "E"))
            power = predictor.estimate(j.gpus, "active_w", policy in ("D", "E"))
            estimates[j.id] = j.model_copy(
                update={
                    "estimate_min": runtime.median if policy == "E" else runtime.upper,
                    "estimate_w": power.median if policy == "E" else power.upper,
                    "forecast_reason": runtime.fallback or power.fallback,
                }
            )
        return estimates[j.id]

    outcomes = {o.job_id: o for o in scenario.outcomes}
    running = {
        j.id: Assignment(forecast(j), j.started_min, j.started_min + forecast(j).estimate_min)
        for j in jobs
        if j.started_min is not None
    }
    started = set(running)
    completed = []
    decisions = []
    now = 0
    horizon = scenario.horizon_min
    previous = {}
    boundaries = {value for b in scenario.windows for value in (b.start_min, b.end_min)}
    while True:
        events = []
        for key, a in list(running.items()):
            if a.start + outcomes[key].duration_min == now:
                completed.append(Assignment(a.job, a.start, now))
                del running[key]
                events.append(f"completed:{key}")
        for obs in scenario.observations:
            if obs.at_min == now:
                if obs.job_id not in running:
                    raise ValueError(f"minute {now}: observation requires running job {obs.job_id}")
                a = running[obs.job_id]
                running[obs.job_id] = Assignment(a.job, a.start, obs.expected_end_min)
                events.append(f"observation:{obs.job_id}")
        for key, a in list(running.items()):
            if a.end <= now:
                remaining, reason = a.job.estimate_min, "remaining-time-fallback"
                if predictor:
                    remaining, reason = predictor.remaining(a.job.gpus, now - a.start, remaining)
                running[key] = Assignment(
                    a.job, a.start, now + ceil_slot(remaining, scenario.slot_min)
                )
                events.append(f"{reason}:{key}")
        events.extend(f"arrival:{j.id}" for j in jobs if j.submission_min == now)
        if now in boundaries:
            events.append("budget boundary")
        view = View(
            now,
            horizon,
            scenario.slot_min,
            scenario.pool_gpus,
            scenario.base_w,
            scenario.windows,
            tuple(forecast(j) for j in jobs if j.id not in started and j.submission_min <= now),
            tuple(running.values()),
        )
        if policy in ("C", "D", "E"):
            from .optimizer import optimize

            plan = optimize(view, previous=previous).plan
        else:
            plan = greedy(view, policy)
        excess = validate(view, plan)
        decisions.append(Decision(view, plan, tuple(events or ["clock"]), tuple(excess)))
        previous = {a.job.id: a.start for a in plan.scheduled}
        for a in plan.scheduled:
            if a.start == now:
                started.add(a.job.id)
                running[a.job.id] = a
        upcoming = {
            horizon,
            *boundaries,
            *(j.submission_min for j in jobs),
            *(o.at_min for o in scenario.observations),
            *(a.start for a in plan.scheduled),
        }
        for key, a in running.items():
            upcoming.update((a.end, a.start + outcomes[key].duration_min))
        future = [t for t in upcoming if now < t <= horizon]
        if not future:
            break
        now = min(future)
    return Replay(tuple(decisions), tuple(completed))
