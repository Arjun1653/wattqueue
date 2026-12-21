# MIT SuperCloud HPCA 2022 source audit

Baolin Li et al., *AI-Enabling Workloads on Large-Scale GPU-Accelerated System*, HPCA 2022, DOI 10.1109/HPCA53966.2022.00093. The authors provide a scheduler table, job/GPU summaries and a separate sampled time series. The bucket README restricts uses to the paper's analysis. WattQueue keeps MIT as its target pending separate permission for prediction and counterfactual scheduling. Only aggregate source-quality counts appear here. [Authors' guide](https://github.com/lbaolin/HPCA22_SuperCloud) · [Bucket terms](https://mit-supercloud-dataset.s3.amazonaws.com/2022-hpca/README.md) · [License](https://mit-supercloud-dataset.s3.amazonaws.com/2022-hpca/LICENSE)

## Reproduce the inventory

Review the source terms before downloading. In a checkout with the locked environment installed, place the two original CSVs in the ignored raw directory.

```sh
aws s3 cp s3://mit-supercloud-dataset/2022-hpca/scheduler_data.csv data/raw/scheduler_data.csv --no-sign-request
aws s3 cp s3://mit-supercloud-dataset/2022-hpca/dcgm.csv data/raw/dcgm.csv --no-sign-request
uv run wattqueue audit data/raw
```

Read 287,173 scheduler rows and 96,893 device rows. DCGM covers 74,849 distinct job IDs. Joining on job ID before deduplication gives 74,891 scheduler rows with telemetry. Filtering in the following order gives mutually exclusive counts.

| Quality check | Excluded at step | Remaining scheduler rows |
| --- | ---: | ---: |
| Unambiguous non-null job ID | 194 | 286,979 |
| Completed state (3 in the authors' analysis) | 178,099 | 108,880 |
| Submission ≤ start < end | 829 | 108,051 |
| Parsed positive requested GPU count matches allocation | 0 | 108,051 |
| DCGM job ID present | 62,983 | 45,068 |
| Exactly one summary per allocated device keyed by node and GPU ID | 1 | 45,067 |
| Finite positive mean watts and non-null device IDs | 70 | 44,997 |

Scheduler SHA-256 `80c0b5bbe1c99b3920aa088bbc583fab01379d948c3ad7bcfa9ce524b0e9c092`. DCGM SHA-256 `1b0a31722ef297745d9741ec0e68eeda8e40e2e3838fefaf61f1cac792c509c4`.

## Interpretation

Submission, start and end fields occur directly in the scheduler file. The audit compares their ordering in source coordinates. Absolute UTC mapping and reconciliation of elapsed seconds with DCGM execution time still need verification before normalization. Use the explicit GPU request and retain allocation as a cross-check. Ambiguous attempts are excluded in full. Completion state and eventual allocation are outcome checks and must stay out of submission-time features. [Authors' analysis code](https://github.com/lbaolin/HPCA22_SuperCloud/blob/main/util.py)

The DCGM average is watts per device. A future authorized adapter could sum the means for the job's modeled flat load. Device cardinality establishes presence, while sampling gaps within a job remain unknown. The 44 GB high-frequency file was outside this inventory. Restricting to completed, fully joined jobs drops failures, cancellations and much of the scheduler population. These rows cannot establish whole-cluster utilization, brief spikes or model accuracy.

