"""Four-physical-core Windows experiment. Output JSON includes every measured call."""

import argparse
import ctypes as ct
import json
import os
import platform
import sys
from ctypes import wintypes
from dataclasses import replace
from math import ceil
from random import Random
from statistics import median

import ortools
from profile_planning import measure, workload

from wattqueue.optimizer import optimize
from wattqueue.planning import View
from wattqueue.validation import validate

LIMITS = (0.025, 0.05, 0.1, 0.2, 0.4, 1.0)


def pin_four_cores() -> dict:
    """Use one allowed logical processor from each of four physical cores."""
    if sys.platform != "win32" or ct.sizeof(ct.c_void_p) != 8:
        raise RuntimeError("This affinity harness requires 64-bit Windows.")

    # SYSTEM_LOGICAL_PROCESSOR_INFORMATION, using the 16-byte Reserved union.
    class ProcessorInfo(ct.Structure):
        _fields_ = [
            ("mask", ct.c_size_t),
            ("relationship", wintypes.DWORD),
            ("reserved", ct.c_ulonglong * 2),
        ]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    info = kernel.GetLogicalProcessorInformation
    info.argtypes = (ct.POINTER(ProcessorInfo), ct.POINTER(wintypes.DWORD))
    size = wintypes.DWORD()
    if info(None, ct.byref(size)) or ct.get_last_error() != 122:
        raise ct.WinError(ct.get_last_error())
    entries = (ProcessorInfo * (size.value // ct.sizeof(ProcessorInfo)))()
    if not info(entries, ct.byref(size)):
        raise ct.WinError(ct.get_last_error())
    masks = sorted(e.mask for e in entries if e.relationship == 0)
    handle = wintypes.HANDLE(-1)  # Current process pseudo-handle.
    get = kernel.GetProcessAffinityMask
    get.argtypes = (wintypes.HANDLE, ct.POINTER(ct.c_size_t), ct.POINTER(ct.c_size_t))
    allowed, system = ct.c_size_t(), ct.c_size_t()
    if not get(handle, ct.byref(allowed), ct.byref(system)):
        raise ct.WinError(ct.get_last_error())
    available = [m & allowed.value for m in masks if m & allowed.value]
    if len(available) < 4:
        raise RuntimeError("Four distinct physical cores must be available")
    chosen = sum(m & -m for m in available[:4])
    setter = kernel.SetProcessAffinityMask
    setter.argtypes = (wintypes.HANDLE, ct.c_size_t)
    if not setter(handle, chosen) or not get(handle, ct.byref(allowed), ct.byref(system)):
        raise ct.WinError(ct.get_last_error())
    if allowed.value != chosen or sum(bool(m & chosen) for m in masks) != 4:
        raise RuntimeError("Could not verify the four-core affinity")
    return {
        "physical_core_masks": masks,
        "affinity_mask": chosen,
        "logical_cpu_ids": [i for i in range(chosen.bit_length()) if chosen & (1 << i)],
    }


def cut_witness(view: View) -> dict:
    """Assess one no-cut control plan against the announced cut, minute by minute."""
    uncut = replace(view, windows=())
    plan = optimize(uncut, formulation="interval").plan
    validate(uncut, plan)
    (window,) = view.windows
    excess = []
    for t in range(window.start_min, window.end_min):
        active = [a for a in plan.scheduled if a.start <= t < a.end]
        watts = sum(a.job.estimate_w for a in active)
        excess.append(max(0, watts - window.watts))
    if max(excess) <= 0:
        raise RuntimeError("The no-cut control passed the cut; workload witness failed")
    return {
        "status": plan.status,
        "peak_excess_w": max(excess),
        "minutes_above_cut": sum(w > 0 for w in excess),
        "excess_w_min": sum(excess),
        "cut": window.model_dump(),
        "base_w": view.base_w,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=20)
    args = parser.parse_args()
    if args.rounds < 20:
        parser.error("use at least 20 rounds for nearest-rank p95")
    topology = pin_four_cores()
    original = workload()
    rng = Random(2022)
    binding = replace(
        original,
        queue=tuple(
            j.model_copy(update={"estimate_w": j.gpus * rng.choice((250, 265, 280, 300))})
            for j in original.queue
        ),
    )
    views = {"original": original, "binding": binding}
    witness = cut_witness(binding)
    print(f"Affinity {topology}; cut control {witness}", file=sys.stderr, flush=True)
    cells = [(name, limit) for name in views for limit in LIMITS]
    # Seeded order within each complete round reduces ordering/thermal confounding.
    order = Random(637)
    runs = []
    for round_id in range(args.rounds + 1):
        order.shuffle(cells)
        for name, limit in cells:
            sample = measure(views[name], "interval", limit=limit)
            if round_id:
                runs.append({"round": round_id, "workload": name, "limit": limit, **sample})
        print(f"Completed round {round_id}/{args.rounds}", file=sys.stderr, flush=True)
    summary = []
    for name in views:
        for limit in LIMITS:
            samples = [r for r in runs if r["limit"] == limit and r["workload"] == name]
            elapsed = sorted(r["elapsed_s"] for r in samples)
            qualities = {json.dumps(r["quality"], sort_keys=True) for r in samples}
            if len(qualities) != 1:
                raise ValueError("Schedule quality or solver status varied across repetitions")
            summary.append(
                {
                    "workload": name,
                    "limit": limit,
                    "median_s": median(elapsed),
                    "p95_s": elapsed[ceil(0.95 * len(elapsed)) - 1],
                    **samples[0]["quality"],
                }
            )
    print(
        json.dumps(
            {
                "processor": platform.processor(),
                "os": platform.platform(),
                "python": platform.python_version(),
                "ortools": ortools.__version__,
                "host_logical_cpus": os.cpu_count(),
                "topology": topology,
                "workers": 1,
                "warmup_rounds": 1,
                "rounds": args.rounds,
                "witness": witness,
                "summary": summary,
                "runs": runs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
