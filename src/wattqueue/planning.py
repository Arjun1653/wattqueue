"""Pure planning boundary. The replay clock never passes outcomes to policies."""

from dataclasses import dataclass

from .contracts import Request, Window


@dataclass(frozen=True)
class Assignment:
    job: Request
    start: int
    end: int


@dataclass(frozen=True)
class View:
    now: int
    horizon: int
    slot: int
    gpus: int
    base_w: int
    windows: tuple[Window, ...]
    queue: tuple[Request, ...]
    running: tuple[Assignment, ...]


@dataclass(frozen=True)
class Plan:
    scheduled: tuple[Assignment, ...]
    deferred: tuple[str, ...]
    status: str
    reason: str = ""


def ceil_slot(value: int, slot: int) -> int:
    return -(-value // slot) * slot


def budget(view: View, minute: int) -> int:
    return next((w.watts for w in view.windows if w.start_min <= minute < w.end_min), view.base_w)


def candidates(view: View, job: Request, earliest: int):
    duration = ceil_slot(job.estimate_min, view.slot)
    first = ceil_slot(max(view.now, job.submission_min, earliest), view.slot)
    for start in range(first, view.horizon - duration + 1, view.slot):
        yield Assignment(job, start, start + duration)


def fits(view: View, item: Assignment, reserved: list[Assignment]) -> bool:
    occupied = [a for a in reserved if a.start < item.end and a.end > item.start]
    boundaries = {item.start, *(a.start for a in occupied), *(a.end for a in occupied)}
    for w in view.windows:
        boundaries.update((w.start_min, w.end_min))
    for t in boundaries:
        if item.start <= t < item.end:
            active = [a.job for a in occupied if a.start <= t < a.end]
            if sum(j.gpus for j in active) + item.job.gpus > view.gpus:
                return False
            if sum(j.estimate_w for j in active) + item.job.estimate_w > budget(view, t):
                return False
    return True


def greedy(view: View, policy: str) -> Plan:
    if policy not in ("A", "B"):
        raise ValueError("expected A (strict EDF) or B (reservation backfill)")
    scheduled = []
    deferred = []
    earliest = view.now
    for job in sorted(view.queue, key=lambda j: (j.deadline_min, j.id)):
        reserved = [*view.running, *scheduled]
        pick = next((a for a in candidates(view, job, earliest) if fits(view, a, reserved)), None)
        if pick:
            scheduled.append(pick)
        else:
            deferred.append(job.id)
        if policy == "A":
            earliest = pick.start if pick else view.horizon
    return Plan(tuple(scheduled), tuple(deferred), "heuristic")
