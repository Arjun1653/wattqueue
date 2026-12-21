"""Version-one scenario format. Times are integer minutes relative to a UTC epoch."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Window(Record):
    start_min: int = Field(ge=0)
    end_min: int = Field(gt=0)
    watts: int = Field(ge=0)

    @model_validator(mode="after")
    def ordered(self):
        if self.end_min <= self.start_min:
            raise ValueError("end_min must follow start_min")
        return self


class Request(Record):
    id: str = Field(min_length=1)
    submission_min: int
    gpus: int = Field(gt=0)
    deadline_min: int
    critical: bool = False
    estimate_min: int = Field(gt=0)
    estimate_w: int = Field(gt=0)
    started_min: int | None = None
    forecast_reason: str = ""


class Outcome(Record):
    job_id: str
    duration_min: int = Field(gt=0)
    active_w: int = Field(gt=0)


class Observation(Record):
    at_min: int = Field(ge=0)
    job_id: str
    expected_end_min: int


class Scenario(Record):
    version: Literal["1"]
    source: str
    epoch_utc: datetime
    pool_gpus: int = Field(gt=0)
    base_w: int = Field(ge=0)
    horizon_min: int = Field(gt=0)
    slot_min: int = Field(gt=0)
    windows: tuple[Window, ...]
    jobs: tuple[Request, ...]
    outcomes: tuple[Outcome, ...]
    observations: tuple[Observation, ...] = ()

    @model_validator(mode="after")
    def consistent(self):
        if self.epoch_utc.utcoffset() != timedelta(0):
            raise ValueError("epoch_utc requires UTC")
        if self.horizon_min % self.slot_min:
            raise ValueError("horizon_min must be slot aligned")
        ids = set()
        for i, j in enumerate(self.jobs):
            if j.id in ids or j.gpus > self.pool_gpus or j.deadline_min < j.submission_min:
                raise ValueError(f"jobs[{i}] {j.id}: duplicate ID, impossible GPUs or deadline")
            if j.started_min is not None and not j.submission_min <= j.started_min <= 0:
                raise ValueError(f"jobs[{i}] {j.id}: invalid committed start")
            ids.add(j.id)
        for i, b in enumerate(self.windows):
            if b.end_min > self.horizon_min or any(
                b.start_min < a.end_min and a.start_min < b.end_min for a in self.windows[:i]
            ):
                raise ValueError(f"windows[{i}]: overlap or exceeds horizon")
        if {o.job_id for o in self.outcomes} != ids or len(self.outcomes) != len(ids):
            raise ValueError("outcomes: require exactly one labeled outcome per job")
        seen = set()
        for i, obs in enumerate(self.observations):
            key = (obs.job_id, obs.at_min)
            if obs.job_id not in ids or obs.expected_end_min <= obs.at_min or key in seen:
                raise ValueError(f"observations[{i}]: invalid update")
            seen.add(key)
        for j in self.jobs:
            if j.started_min is not None:
                actual = next(o for o in self.outcomes if o.job_id == j.id)
                if j.started_min + actual.duration_min <= 0:
                    raise ValueError(f"{j.id}: committed job already completed at epoch")
        if sum(j.gpus for j in self.jobs if j.started_min is not None) > self.pool_gpus:
            raise ValueError("initial assignments exceed GPU pool")
        return self
