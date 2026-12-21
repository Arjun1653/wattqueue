"""CPU-only research pipeline for a single hardware class.

Input contract uses Unix seconds, positive integer GPU counts, runtime minutes
and whole-job average active watts. Observation bounds must be declared up front.
"""

import json
from dataclasses import dataclass
from hashlib import sha256
from math import ceil
from pathlib import Path
from tempfile import NamedTemporaryFile

import lightgbm as lgb
import numpy as np
import polars as pl

TARGETS = ("duration_min", "active_w")
FEATURES = ["gpus"]


def split(frame: pl.DataFrame, start: int, end: int):
    if end <= start:
        raise ValueError("observation end must follow start")
    span = end - start
    train_end, valid_end = start + span * 3 // 5, start + span * 4 // 5
    submitted = pl.col("submitted_s")
    completed = pl.col("completed_s")
    partitions = []
    counts = []
    for lo, hi in [(start, train_end), (train_end, valid_end), (valid_end, end)]:
        period = frame.filter(submitted.is_between(lo, hi, closed="left"))
        available = period.filter(completed < hi)
        partitions.append(available)
        counts.append(
            {
                "start_s": lo,
                "end_s": hi,
                "submitted": period.height,
                "labels_available": available.height,
            }
        )
    return partitions, counts


def fingerprint(payload: dict) -> str:
    return sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def fit(frame: pl.DataFrame, start: int, end: int, source: str) -> dict:
    required = {"id", "submitted_s", "completed_s", *FEATURES, *TARGETS}
    if missing := required.difference(frame.columns):
        raise ValueError(f"missing training columns: {sorted(missing)}")
    # Split and censor before any feature fitting or target validation. Test labels
    # are never inspected during model development.
    submitted = pl.col("submitted_s")
    parts, counts = split(frame.filter(submitted < start + (end - start) * 4 // 5), start, end)
    train, validation = [part.sort("submitted_s", "id") for part in parts[:2]]
    for name, part in [("training", train), ("validation", validation)]:
        if part.height < 10:
            raise ValueError(f"{name} requires at least 10 completed labels")
        if part["id"].n_unique() != part.height or any(
            part.select(sorted(required)).null_count().row(0)
        ):
            raise ValueError(f"missing values or duplicate IDs in {name}")
        if (
            not part.schema["gpus"].is_integer()
            or part.filter(
                (pl.col("gpus") <= 0)
                | (pl.col("completed_s") <= pl.col("submitted_s"))
                | pl.any_horizontal([~pl.col(k).is_finite() | (pl.col(k) <= 0) for k in TARGETS])
            ).height
        ):
            raise ValueError(f"invalid timing, GPU count or label in {name}")
    if set(train["id"]).intersection(validation["id"]):
        raise ValueError("job ID reused across splits")
    params = {
        "objective": "quantile",
        "verbosity": -1,
        "num_threads": 1,
        "num_leaves": 7,
        "min_data_in_leaf": 5,
        "deterministic": True,
        "force_col_wise": True,
    }
    artifacts = {}
    groups = {"pooled": train}
    for key, group in train.group_by("gpus"):
        if group.height >= 10:
            groups[str(key[0])] = group
    for label in TARGETS:
        tables = {
            k: np.quantile(v[label], [0.5, 0.9], method="higher").tolist()
            for k, v in groups.items()
        }
        models = []
        predictions = []
        for alpha in [0.5, 0.9]:
            dataset = lgb.Dataset(train.select(FEATURES).to_numpy(), label=train[label].to_numpy())
            booster = lgb.train(dict(params, alpha=alpha), dataset, num_boost_round=40)
            models.append(booster.model_to_string())
            predictions.append(
                booster.predict(validation.select(FEATURES).to_numpy(), num_threads=1)
            )
        actual = validation[label].to_numpy()
        # Finite-sample upper order statistic; clamp crossing quantiles afterwards.
        rank = min(len(actual), ceil(0.9 * (len(actual) + 1)))
        margin = float(np.sort(actual - predictions[1])[rank - 1])
        upper = np.maximum(predictions[0], predictions[1] + margin)
        coverage = {}
        for gpus in sorted(validation["gpus"].unique()):
            mask = validation["gpus"].to_numpy() == gpus
            served = upper[mask] if str(gpus) in tables else tables["pooled"][1]
            coverage[str(gpus)] = {
                "n": int(mask.sum()),
                "covered": int((actual[mask] <= np.maximum(1, np.ceil(served))).sum()),
            }
        artifacts[label] = {
            "models": models,
            "tables": tables,
            "margin": margin,
            "calibration_counts_by_gpus": coverage,
        }
    payload = {
        "format": 1,
        "source": source,
        "features": FEATURES,
        "duration_counts": {
            str(gpus): sorted(
                (float(t), count)
                for t, count in group.select("duration_min")
                .group_by("duration_min")
                .len()
                .iter_rows()
            )
            for (gpus,), group in train.group_by("gpus")
        },
        "lightgbm": lgb.__version__,
        "periods": counts[:2],
        "targets": artifacts,
        "training_digest": sha256(train.select(sorted(required)).write_csv().encode()).hexdigest(),
        "validation_digest": sha256(
            validation.select(sorted(required)).write_csv().encode()
        ).hexdigest(),
    }
    return {"version": fingerprint(payload), **payload}


def save(model: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps(model, allow_nan=False), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@dataclass(frozen=True)
class Estimate:
    median: int
    upper: int
    fallback: str = ""


class Predictor:
    def __init__(self, model: dict):
        if model.get("format") != 1 or fingerprint(
            {k: v for k, v in model.items() if k != "version"}
        ) != model.get("version"):
            raise ValueError("invalid forecast artifact version or content digest")
        self.model = model
        self.boosters = {
            target: [lgb.Booster(model_str=m) for m in source["models"]]
            for target, source in model["targets"].items()
        }

    def estimate(self, gpus: int, target: str, learned: bool) -> Estimate:
        data = self.model["targets"][target]
        group = str(gpus)
        reason = ""
        if group not in data["tables"]:
            median, upper = data["tables"]["pooled"]
            reason = "pooled training quantiles: sparse or unseen GPU count"
        elif learned:
            median, upper = (
                m.predict(np.array([[gpus]]), num_threads=1)[0] for m in self.boosters[target]
            )
            upper += data["margin"]
        else:
            median, upper = data["tables"][group]
        return Estimate(max(1, ceil(median)), max(1, ceil(max(median, upper))), reason)

    def remaining(self, gpus: int, elapsed: int, fallback_min: int) -> tuple[int, str]:
        survivors = [
            (duration - elapsed, count)
            for duration, count in self.model["duration_counts"].get(str(gpus), [])
            if duration > elapsed
        ]
        total = sum(count for _, count in survivors)
        if total < 10:
            return fallback_min, "remaining-time-fallback"
        rank = ceil(0.9 * total)
        for residual, count in survivors:
            rank -= count
            if rank <= 0:
                return max(1, ceil(residual)), "remaining-time-conditional"
        raise RuntimeError("invalid duration frequencies")
