"""Local commands for the original scenario and the source inventory."""

import argparse
import json
from datetime import timedelta
from importlib.resources import files
from itertools import groupby
from pathlib import Path

from .contracts import Scenario
from .optimizer import Recovery, optimize
from .planning import Assignment, budget
from .replay import replay
from .scoring import score


def demo_scenario() -> Scenario:
    return Scenario.model_validate_json(files("wattqueue").joinpath("demo.json").read_bytes())


def run_scenario(s: Scenario, policy: str, predictor=None) -> dict:
    run = replay(s, policy, predictor)

    def time(minute: int) -> str:
        return (s.epoch_utc + timedelta(minutes=minute)).isoformat(timespec="minutes")

    def row(a: Assignment) -> dict:
        return {"job": a.job.id, "start": time(a.start), "finish": time(a.end)}

    return {
        "source": s.source,
        "policy": policy,
        "forecast_version": predictor.model["version"] if predictor else "scenario-supplied",
        "decisions": [
            {
                "time": time(d.view.now),
                "events": d.events,
                "forecasts": [
                    {
                        "job": j.id,
                        "reserved_min": j.estimate_min,
                        "reserved_w": j.estimate_w,
                        "fallback": j.forecast_reason,
                    }
                    for j in d.view.queue
                ],
                "scheduled": [row(a) for a in d.plan.scheduled],
                "running": [row(a) for a in d.view.running],
                "deferred": d.plan.deferred,
                "status": d.plan.status,
                "reason": d.plan.reason,
                "committed_excess_intervals_min_w": d.committed_excess,
            }
            for d in run.decisions
        ],
        "outcomes": score(s, run),
        "replay_completions": [row(a) for a in run.completed],
    }


def demo(policy: str) -> None:
    s = demo_scenario()
    run = replay(s, policy)

    def clock(minute: int) -> str:
        return (s.epoch_utc + timedelta(minutes=minute)).strftime("%H:%M")

    print(s.source)
    print(f"Policy {policy} | {s.pool_gpus} GPUs | UTC")
    for decision in (
        run.decisions[0],
        next(d for d in run.decisions if "observation:training" in d.events),
    ):
        print(f"\n{clock(decision.view.now)} forecast ({decision.plan.status})")
        for a in sorted(decision.plan.scheduled, key=lambda a: (a.start, a.job.id)):
            print(f"  {a.job.id:<12} {clock(a.start)} - {clock(a.end)}")
    view = decision.view
    target = next(j for j in view.queue if j.critical)
    cut = next(b for b in view.windows if b.start_min <= view.now < b.end_min)
    protected = frozenset(
        a.job.id
        for a in decision.plan.scheduled
        if a.job.critical and a.end <= a.job.deadline_min and a.job != target
    )
    solved = optimize(
        view,
        recovery=Recovery(
            target.id, target.deadline_min, view.now, cut.end_min, s.base_w - cut.watts, protected
        ),
    )
    print(f"\nRecovery for {target.id} by {clock(target.deadline_min)} ({solved.plan.status})")
    for watts, group in groupby(solved.extra, key=lambda x: x[2]):
        # Intervals can be separated by zero-margin slots.
        spans = []
        for lo, hi, _ in group:
            if spans and spans[-1][1] == lo:
                spans[-1] = (spans[-1][0], hi)
            else:
                spans.append((lo, hi))
        for lo, hi in spans:
            print(f"  {clock(lo)} - {clock(hi)}: +{watts} W")
            for a in (*view.running, *solved.plan.scheduled):
                if a.start <= lo < a.end:
                    print(f"    {a.job.id}: {a.job.estimate_w} W")
            print(f"    budget: {budget(view, lo)} W")
    print("  Alternative assignments:")
    for a in solved.plan.scheduled:
        print(f"    {a.job.id}: {clock(a.start)} - {clock(a.end)}")
    print("  Deferred:", ", ".join(solved.plan.deferred) or "none")


def main() -> None:
    parser = argparse.ArgumentParser(prog="wattqueue")
    commands = parser.add_subparsers(required=True, dest="command")
    sample = commands.add_parser("demo")
    sample.add_argument("--policy", choices="ABC", default="C")
    runner = commands.add_parser("replay")
    runner.add_argument("scenario", type=Path)
    runner.add_argument("--policy", choices="ABCDE", default="A")
    runner.add_argument("--model", type=Path)
    trainer = commands.add_parser("train")
    trainer.add_argument("parquet", type=Path)
    trainer.add_argument("output", type=Path)
    trainer.add_argument("--start-s", required=True, type=int)
    trainer.add_argument("--end-s", required=True, type=int)
    trainer.add_argument("--source", required=True)
    audit = commands.add_parser("audit")
    audit.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "demo":
            demo(args.policy)
        elif args.command == "train":
            import polars as pl

            from .forecast import fit, save

            model = fit(pl.read_parquet(args.parquet), args.start_s, args.end_s, args.source)
            save(model, args.output)
            print(json.dumps({"version": model["version"], "periods": model["periods"]}))
        elif args.command == "audit":
            from .audit import inventory

            print(json.dumps(inventory(args.directory), indent=2))
        else:
            s = Scenario.model_validate_json(args.scenario.read_bytes())
            predictor = None
            if args.model:
                from .forecast import Predictor

                predictor = Predictor(json.loads(args.model.read_text(encoding="utf-8")))
            print(json.dumps(run_scenario(s, args.policy, predictor), indent=2))
    except ModuleNotFoundError as exc:
        parser.exit(
            2, f"wattqueue: missing {exc.name}; install with uv sync --locked --extra research\n"
        )
    except (ValueError, OSError) as exc:
        parser.exit(2, f"wattqueue: {exc}\n")


if __name__ == "__main__":
    main()
