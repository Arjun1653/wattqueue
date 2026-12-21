import json

import polars as pl
import pytest

pytest.importorskip("lightgbm")

from wattqueue.cli import demo_scenario, main
from wattqueue.forecast import Predictor, fit, save
from wattqueue.replay import replay


def synthetic():
    # Spaced submissions produce labels on both sides of each cutoff.
    return pl.DataFrame(
        [
            {
                "id": f"synthetic-{i}",
                "submitted_s": i * 600,
                "completed_s": i * 600 + 300,
                "gpus": 2 if i % 2 else 4,
                "duration_min": 3 + i % 3,
                "active_w": 200 + 20 * (i % 2) + i % 4,
            }
            for i in range(100)
        ]
    )


def test_train_cli_and_held_out_isolation(tmp_path, monkeypatch, capsys):
    data = synthetic().with_columns(
        pl.when(pl.col("id") == "synthetic-59")
        .then(36000)
        .otherwise(pl.col("completed_s"))
        .alias("completed_s")
    )
    source, dest = tmp_path / "s.parquet", tmp_path / "model.json"
    data.write_parquet(source)
    monkeypatch.setattr(
        "sys.argv",
        [
            "wattqueue",
            "train",
            str(source),
            str(dest),
            "--start-s",
            "0",
            "--end-s",
            "60000",
            "--source",
            "synthetic",
        ],
    )
    main()
    report = json.loads(capsys.readouterr().out)
    assert report["periods"][0]["labels_available"] == 59
    model = json.loads(dest.read_text())
    changed = data.with_columns(
        pl.when((pl.col("submitted_s") >= 48000) | (pl.col("completed_s") == 36000))
        .then(15000)
        .otherwise(pl.col("active_w"))
        .alias("active_w")
    )
    assert fit(changed, 0, 60000, "synthetic")["version"] == model["version"]
    predictor = Predictor(model)
    assert predictor.remaining(2, 3, 5) == (2, "remaining-time-conditional")
    assert predictor.remaining(2, 5, 8) == (8, "remaining-time-fallback")
    for target in ("duration_min", "active_w"):
        estimate = predictor.estimate(2, target, True)
        assert 1 <= estimate.median <= estimate.upper
        assert predictor.estimate(12, target, True).fallback
    # Remove scripted updates tied to a specific real-time state.
    scenario = demo_scenario().model_copy(update={"observations": ()})
    for policy in "CDE":
        assert replay(scenario, policy, predictor).decisions[0].plan.status == "optimal"
    save(model, dest)
    model["source"] = "tampered"
    with pytest.raises(ValueError, match="digest"):
        Predictor(model)


def test_missing_model():
    with pytest.raises(ValueError, match="frozen forecast"):
        replay(demo_scenario(), "D")
