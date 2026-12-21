"""Aggregate-only source quality inventory for the two HPCA 2022 tables."""

from hashlib import file_digest
from pathlib import Path

import polars as pl


def inventory(directory: Path) -> dict:
    scheduler = directory / "scheduler_data.csv"
    dcgm = directory / "dcgm.csv"
    fields = ["id_job", "time_submit", "time_start", "time_end", "state", "gres_alloc", "gres_req"]
    jobs = pl.read_csv(scheduler, columns=fields, infer_schema=False).with_columns(
        pl.col("time_submit", "time_start", "time_end", "state").cast(pl.Int64),
        pl.col("gres_alloc").str.extract(r"^gpu:(\d+)$").cast(pl.UInt32).alias("gpus"),
        pl.col("gres_req")
        .str.extract(r"^gpu:(?:[^:,]+:)?(\d+)$")
        .cast(pl.UInt32)
        .alias("requested"),
    )
    readings = pl.read_csv(
        dcgm,
        columns=["id_job", "Node", "gpu_id", "powerusage_watts_avg"],
        schema_overrides={"id_job": pl.String},
    )
    power = pl.col("powerusage_watts_avg")
    telemetry = readings.group_by("id_job").agg(
        pl.len().alias("readings"),
        pl.struct("Node", "gpu_id").n_unique().alias("devices"),
        (
            power.is_finite()
            & (power > 0)
            & pl.col("Node").is_not_null()
            & pl.col("gpu_id").is_not_null()
        )
        .fill_null(False)
        .all()
        .alias("valid"),
    )
    rows = jobs.join(telemetry, on="id_job", how="left")
    gates = [
        ("unique_attempt", pl.col("id_job").is_unique() & pl.col("id_job").is_not_null()),
        ("completed", pl.col("state") == 3),
        (
            "ordered_positive_runtime",
            (pl.col("time_submit") <= pl.col("time_start"))
            & (pl.col("time_start") < pl.col("time_end")),
        ),
        (
            "matched_positive_gpu_request",
            (pl.col("gpus") > 0) & (pl.col("gpus") == pl.col("requested")),
        ),
        ("joined_dcgm", pl.col("readings").is_not_null()),
        (
            "one_row_per_allocated_gpu",
            (pl.col("devices") == pl.col("readings")) & (pl.col("devices") == pl.col("gpus")),
        ),
        ("positive_finite_power", pl.col("valid")),
    ]
    report = {
        "scheduler_rows": jobs.height,
        "dcgm_rows": readings.height,
        "dcgm_distinct_jobs": telemetry.height,
        "scheduler_rows_with_dcgm": rows["readings"].count(),
        "filters": {},
    }
    for name, condition in gates:
        before = rows.height
        rows = rows.filter(condition)
        report["filters"][name] = {"excluded": before - rows.height, "remaining": rows.height}
    report["sha256"] = {}
    for path in [scheduler, dcgm]:
        with path.open("rb") as stream:
            report["sha256"][path.name] = file_digest(stream, "sha256").hexdigest()
    return report
