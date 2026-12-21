import itertools
import json
import random
from dataclasses import replace

import pytest
from pydantic import ValidationError

from wattqueue.cli import demo_scenario
from wattqueue.contracts import Request, Scenario, Window
from wattqueue.optimizer import Recovery, optimize
from wattqueue.planning import Assignment, Plan, View, greedy
from wattqueue.replay import replay
from wattqueue.validation import validate


@pytest.mark.parametrize("policy", ["A", "B", "C"])
def test_release_replay(policy):
    run = replay(demo_scenario(), policy)
    scheduled = {a.job.id: (a.start, a.end) for a in run.decisions[0].plan.scheduled}
    assert scheduled == {"short-eval": (0, 30), "fine-tune": (40, 160), "batch-eval": (150, 210)}
    overrun = next(d for d in run.decisions if d.view.now == 40)
    assert overrun.events == ("observation:training",)
    assert [(a.start, a.end) for a in overrun.view.running] == [(-30, 70)]
    assert {a.job.id: a.end for a in run.completed} == {
        "short-eval": 30,
        "training": 70,
        "fine-tune": 190,
        "batch-eval": 210,
    }


def test_exact_recovery_and_conflict():
    decision = next(d for d in replay(demo_scenario()).decisions if d.view.now == 40)
    view = decision.view
    request = Recovery("fine-tune", 180, 40, 150, 480)
    solution = optimize(view, recovery=request)
    assert solution.plan.status == "optimal"
    assert sum((hi - lo) * w for lo, hi, w in solution.extra) == 1800
    assert solution.extra[0][0] == 60 and solution.extra[-1][1] == 70
    assert {w for _, _, w in solution.extra} == {180}
    assert {a.job.id: a.end for a in solution.plan.scheduled} == {
        "fine-tune": 180,
        "batch-eval": 210,
    }
    assert validate(replace(view, windows=solution.windows), solution.plan) == []
    assert optimize(view, recovery=replace(request, max_extra_w=179)).plan.status == "infeasible"
    assert optimize(view, recovery=request, limit=0).plan.status == "timeout"
    assert optimize(view, limit=0).plan.status == "timeout-backfill"


def test_earlier_decisions_are_isolated():
    s = demo_scenario()
    altered = s.model_dump(mode="json")
    altered["outcomes"][0]["duration_min"] += 20
    altered["outcomes"][0]["active_w"] *= 2
    altered["jobs"].append(dict(altered["jobs"][-1], id="future", submission_min=90))
    altered["outcomes"].append(dict(altered["outcomes"][-1], job_id="future"))
    after = replay(Scenario.model_validate_json(json.dumps(altered)))
    assert [d for d in replay(s).decisions if d.view.now < 70] == [
        d for d in after.decisions if d.view.now < 70
    ]


@pytest.mark.parametrize(
    "field,value", [("gpus", 9), ("estimate_w", "1 kW"), ("id", "training"), ("started_min", 12)]
)
def test_malformed_requests(field, value):
    data = demo_scenario().model_dump(mode="json")
    data["jobs"][1][field] = value
    with pytest.raises(ValidationError, match=r"jobs"):
        Scenario.model_validate_json(json.dumps(data))


def test_overlapping_windows():
    data = demo_scenario().model_dump(mode="json")
    data["windows"] *= 2
    with pytest.raises(ValidationError, match=r"windows\[1\]"):
        Scenario.model_validate_json(json.dumps(data))


def job(key, duration=5, watts=4, due=10, critical=False):
    return Request(
        id=key,
        submission_min=0,
        gpus=1,
        deadline_min=due,
        critical=critical,
        estimate_min=duration,
        estimate_w=watts,
    )


def test_backfill_protects_head():
    fixed = Assignment(job("fixed", watts=6), 0, 10)
    head = job("head", watts=6)
    short = job("backfill", due=20)
    view = View(0, 20, 5, 2, 10, (), (head, short), (fixed,))
    assert [a.start for a in greedy(view, "A").scheduled] == [10, 10]
    assert [a.start for a in greedy(view, "B").scheduled] == [10, 0]


def test_mid_slot_cut_and_committed_excess():
    fixed = Assignment(job("fixed"), 0, 5)
    window = Window(start_min=2, end_min=4, watts=3)
    view = View(0, 10, 5, 2, 10, (window,), (job("queued"),), (fixed,))
    for plan in [greedy(view, "B"), optimize(view).plan]:
        assert plan.scheduled[0].start == 5
        assert validate(view, plan) == [(2, 4, 1)]
    with pytest.raises(ValueError, match="new admission"):
        validate(view, Plan((Assignment(view.queue[0], 0, 5),), (), "heuristic"))
    with pytest.raises(ValueError, match="lost"):
        validate(view, Plan((), (), "heuristic"))


def test_impossible_cap_and_empty_queue():
    view = View(0, 10, 5, 2, 0, (), (job("q"),), ())
    assert optimize(view).plan.deferred == ("q",)
    assert optimize(replace(view, queue=())).plan.scheduled == ()


def test_optimizer_against_exhaustive_minute_oracle():
    rng = random.Random(17)
    for _ in range(12):
        jobs = tuple(
            job(
                k,
                rng.choice([5, 10]),
                rng.randint(2, 6),
                rng.choice([5, 10, 15]),
                rng.choice([True, False]),
            )
            for k in ("a", "b", "c")
        )
        horizon = 15
        view = View(0, horizon, 5, 2, 7, (), jobs, ())

        def score(starts, jobs=jobs):
            finish = [t + j.estimate_min for t, j in zip(starts, jobs)]
            misses = [end > j.deadline_min for end, j in zip(finish, jobs)]
            return (
                sum(m and j.critical for m, j in zip(misses, jobs)),
                sum(misses),
                sum(max(0, end - j.deadline_min) for end, j in zip(finish, jobs)),
                sum(starts),
                *starts,
            )

        possible = []
        for starts in itertools.product(range(0, horizon + 1, 5), repeat=len(jobs)):
            if any(t != horizon and t + j.estimate_min > horizon for t, j in zip(starts, jobs)):
                continue
            for minute in range(horizon):
                active = [j for t, j in zip(starts, jobs) if t <= minute < t + j.estimate_min]
                if len(active) > 2 or sum(j.estimate_w for j in active) > 7:
                    break
            else:
                possible.append(score(starts))
        result = optimize(view).plan
        assert result.status == "optimal"
        times = {a.job.id: a.start for a in result.scheduled}
        assert score([times.get(j.id, horizon) for j in jobs]) == min(possible)


def test_forecast_breach_and_realized_power_use_separate_inputs():
    from wattqueue.scoring import score

    scenario = demo_scenario()
    changed = scenario.model_dump(mode="json")
    changed["outcomes"][0]["active_w"] = 2200
    stress = Scenario.model_validate_json(json.dumps(changed))
    result = replay(stress)
    metrics = score(stress, result)
    assert result.decisions == replay(scenario).decisions
    assert metrics["peak_excess_w"] == 280
    assert metrics["minutes_over_budget"] == 70
    assert metrics["excess_wh"] == pytest.approx((200 * 30 + 280 * 40) / 60)
    assert metrics["critical_due"] == 1 and metrics["critical_on_time"] == 0


def test_recovery_protects_other_critical_job():
    first, second = job("a", due=5, critical=True), job("b", due=5, critical=True)
    view = View(0, 10, 5, 1, 8, (), (first, second), ())
    request = Recovery("a", 5, 0, 5, 100)
    assert optimize(view, recovery=request).plan.status == "optimal"
    assert (
        optimize(view, recovery=replace(request, protected_ids=frozenset({"b"}))).plan.status
        == "infeasible"
    )
