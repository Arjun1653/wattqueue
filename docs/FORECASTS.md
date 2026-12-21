# Forecast pipeline

Use one hardware class per research artifact. The initial submission-time feature is requested GPU count. Future attributes need documented availability and training-only transformations. The synthetic fixture carries its own estimates so that its recovery arithmetic is reproducible.

## Train on an eligible normalized Parquet file

Each row needs a stable unique `id`, integer Unix-second `submitted_s` and `completed_s`, positive integer `gpus`, positive `duration_min` and positive whole-job mean `active_w`. Supply the observation bounds in Unix seconds and a source label. For example, a synthetic input covering seconds 0–60,000 uses the following command.

```sh
uv run --extra research wattqueue train synthetic.parquet artifacts/synthetic.json --start-s 0 --end-s 60000 --source synthetic
uv run --extra research wattqueue replay scenario.json --model artifacts/synthetic.json --policy D
```

The trainer uses the first 60% of elapsed observation time for fitting and the following 20% for calibration. Labels must finish strictly before the corresponding cutoff. The last 20% is held back. The artifact includes split counts, calibration counts by GPU count, LightGBM version, training and validation digests, model text and a content version. Inference checks that the version was available by the job's submission.

A–C use historical upper quantiles when a model is supplied. D uses learned calibrated upper estimates and E uses learned medians. Group tables require ten training samples. Smaller groups back off to pooled quantiles with a reason. Four CPU models estimate median and 90th percentile for the two targets. The upper estimate uses a validation residual order statistic and is clamped above the median before integer reservation. Current coverage counts describe the calibration sample. Independent held-out coverage, pinball loss and the scheduling scorecard remain open.

When a running estimate expires, the replay estimates the 90th percentile residual among same-GPU-count training durations longer than elapsed time. With fewer than ten survivors it reserves another forecast duration and logs the fallback. An explicit operator observation overrides that mechanism. Repeated extensions are possible for extreme outliers.

`tests/test_forecast.py` generates Parquet in a temporary directory, trains and reloads an artifact, checks invariance to hidden labels and exercises C, D and E. This is a pipeline regression test. The project has no historical model release or measured ML improvement.

