# WattQueue

**Can we cut active GPU power by 20% for two hours and still finish the release fine-tune by 16:30?**

The eight-GPU demo answers **yes** at 13:30. At 14:10, training reports a 30-minute overrun. The revised plan misses the release by ten minutes. WattQueue can keep the deadline if the operator restores 180 W for ten minutes.

| Decision in the bundled synthetic replay | Fine-tune | Batch evaluation |
| --- | --- | --- |
| Cut from 2,400 W to 1,920 W, 14:00–16:00 UTC | 14:10–16:10 | 16:00–17:00 |
| Training now expects to finish at 14:40 | 14:40–16:40 | 16:00–17:00 |
| Hypothetical recovery, +180 W from 14:30–14:40 | 14:30–16:30 | 16:00–17:00 |

Training reserves 1,100 W and the release needs 1,000 W. Their overlap needs 2,100 W. CP-SAT minimizes the additional watt-minutes, proves optimality for this fixture, and an independent interval sweep checks both resource limits. The original replay keeps its overrun outcome.

## Run the demo

With uv installed, run from this directory. The first sync downloads Python 3.12 and locked dependencies. Subsequent fixture runs work offline on CPU.

```sh
uv sync --locked --python 3.12
uv run --offline wattqueue demo
```

With Docker Compose, run `docker compose run --rm --build demo`. The build downloads dependencies. The demo container runs with networking disabled.

Compare strict earliest-deadline-first (A), reservation-preserving backfill (B) and the optimizer (C) on the same fixture. The replay command emits JSON with the visible queue's estimates, events, assignments, deferrals, realized load and deadline counts.

```sh
uv run wattqueue demo --policy B
uv run wattqueue replay src/wattqueue/demo.json --policy C
uv sync --locked --extra research
uv run --extra research pytest -q
```

## Research status

The research pipeline fits median and upper-tail LightGBM models for runtime and active GPU watts, calibrates on a later period, and supplies fixed or learned reservations to the same replay. Tests exercise the pipeline on generated records. Historical forecast accuracy and the effect of ML on scheduling remain unmeasured. The MIT trace is the intended benchmark, pending separate permission for that use.

Read the [trace audit](docs/DATA.md), [forecast protocol](docs/FORECASTS.md), [engineering decision](docs/decisions/0001-replay-and-recovery.md), [implementation roadmap](docs/ROADMAP.md) and [original specification](docs/SRS.md).

The CLI is the current operator interface. The planner models one pool of interchangeable GPUs, gang admission, non-preemptive execution and flat active power per job. CPU, cooling and facility loads require a separate allowance.

