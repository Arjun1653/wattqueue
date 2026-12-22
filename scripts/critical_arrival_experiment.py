"""Run the frozen bounded-release panel. Redirect stdout to a fresh JSONL."""

from reservation_experiment import ARMS, run_panel

if __name__ == "__main__":
    run_panel(34001, ("arrival_first", *ARMS))
