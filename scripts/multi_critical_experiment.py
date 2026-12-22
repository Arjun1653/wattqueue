"""Run the frozen three-critical-arrival panel using the existing replan rules."""

from dataclasses import replace

from reservation_experiment import ARMS, event, run_panel

from wattqueue.planning import Plan, View

CRITICAL_ARRIVALS = {"queued-40", "queued-41", "queued-42"}


def multi_critical_event(seed: int) -> tuple[View, Plan, View]:
    before, parent, after = event(seed)
    old_ids = {j.id for j in before.queue}
    queue = tuple(
        j if j.id in old_ids else j.model_copy(update={"critical": j.id in CRITICAL_ARRIVALS})
        for j in after.queue
    )
    return before, parent, replace(after, queue=queue)


if __name__ == "__main__":
    run_panel(35001, ("arrival_first", *ARMS), build_event=multi_critical_event)
