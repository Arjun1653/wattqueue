"""Boundary checks for the experimental reservation replan."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from wattqueue.contracts import Request
from wattqueue.planning import Assignment, Plan, View
from wattqueue.validation import validate


def test_replan_keeps_feasible_critical_reservation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from reservation_experiment import replan, reservations

    def job(key, critical=False):
        return Request(
            id=key,
            submission_min=0,
            gpus=1,
            estimate_w=5,
            estimate_min=5,
            deadline_min=15,
            critical=critical,
        )

    high, low = job("release", True), job("ordinary")
    old_training = Assignment(job("training"), 0, 5)
    before = View(0, 20, 5, 2, 10, (), (low, high), (old_training,))
    parent = Plan(tuple(Assignment(j, 5, 10) for j in before.queue), (), "feasible")
    validate(before, parent)
    after = replace(before, now=5, running=(replace(old_training, end=10),))
    assert [a.job.id for a in reservations(after, parent)] == ["release"]
    plan = replan(after, formulation="interval", limit=0.1, arm="protected", parent=parent).plan
    assert {a.job.id: a.start for a in plan.scheduled} == {"release": 5, "ordinary": 10}
    assert not validate(after, plan)
    assert [a.start for a in parent.scheduled] == [5, 5]


def test_arrivals_and_committed_starts_at_event(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from reservation_experiment import event

    before, parent, after = event(33000)
    old_ids = {j.id for j in before.queue}
    new = [j for j in after.queue if j.id not in old_ids]
    assert len(new) == 8 and all(j.submission_min == after.now for j in new)
    starts = {a.job.id: a.start for a in after.running}
    assert all(starts[a.job.id] == a.start for a in parent.scheduled if a.start < after.now)
    assert {j.id for j in after.queue}.isdisjoint(starts)
    assert {a.job.id: a.end for a in after.running}["running-0"] == before.running[0].end + 30


def test_measure_records_only_unavoidable_committed_breach(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from profile_planning import measure

    job = Request(
        id="running", submission_min=0, gpus=1, estimate_w=11, estimate_min=10, deadline_min=20
    )
    view = View(0, 20, 5, 2, 10, (), (), (Assignment(job, 0, 10),))
    planner = lambda *args, **kwargs: SimpleNamespace(plan=Plan((), (), "feasible"))
    with pytest.raises(ValueError, match="unexpected power breach"):
        measure(view, "interval", planner=planner)
    sample = measure(view, "interval", planner=planner, allow_committed_breaches=True)
    assert sample["committed_breaches"] == [(0, 10, 1)]
