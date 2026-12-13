# Adult: end-to-end run report

Generated from the run artifacts by `python -m dsguard report --dataset adult`. Agent reasoning is in [agent_notes/](agent_notes/).

## 1. Problem

- Target: `class` (positive class `>50K`)
- Decision time: From a person's census answers about themselves, predict whether yearly income is above $50K.
- Data: https://www.openml.org/d/1590 (48,842 rows)

## 2. Hold-out lock

Stratified split, 80/20, seed 255, made before any analysis. Train 39,032 rows, sealed test 9,758 rows. Positive rate 23.9% (train) vs 23.9% (test). 52 exact duplicate rows were dropped before splitting. Test file SHA-256 `9730318242956079...`.

## 3. Leakage probe (train only)

| Column | Single-feature AUC | Severity | Finding |
|---|---|---|---|

Redundant column pairs (one-to-one): `education`/`education-num`
- 52 exact duplicate rows were removed before splitting.
- 2 test rows have an identical-feature twin in train; expect a small optimistic bias on those rows.

### What the agents decided

| Dropped column | Reason |
|---|---|
| `capital-gain` | Component of the same yearly income that defines class. A high range is almost purely >50K in train (ad-hoc check). Answered in the income section, so it is unavailable whenever income is unknown. |
| `capital-loss` | Same-year income component from the same income section as the target. Not a pre-outcome attribute. |
| `fnlwgt` | Post-collection sampling weight assigned by the Census Bureau, not a respondent answer. Near-chance signal. Quasi-identifier that trees can memorise. |
| `education` | One-to-one duplicate of education-num. Keep the ordered numeric version. |
| `sex` | Policy (feature engineer, not a leak): protected attribute excluded as a model input; kept only as an evaluation slice column via configs/adult.yaml slice_columns. relationship still proxies it, so slice metrics are mandatory. |
| `race` | Policy (feature engineer, not a leak): protected attribute excluded as a model input; kept only as an evaluation slice column via configs/adult.yaml slice_columns. |

Features used: numeric ['age', 'education-num', 'hours-per-week'], categorical ['workclass', 'marital-status', 'occupation', 'relationship', 'native-country'], engineered [].

## 4. Exploratory analysis (train only)

![categorical_target_rate.png](eda/categorical_target_rate.png)
![numeric_by_class.png](eda/numeric_by_class.png)
![missingness.png](eda/missingness.png)

## 5. Model selection (cross-validation on train only)

CV: RepeatedStratifiedKFold(n_splits=5, n_repeats=3) on train only.

Primary metric, fixed before modeling: **roc_auc**. Rule: one-standard-error rule on the primary metric; baselines always included.

| Model | ROC-AUC | PR-AUC | Balanced acc. | F1 | Brier |
|---|---|---|---|---|---|
| dummy_prior | 0.500 ± 0.000 | 0.239 | 0.500 | 0.000 | 0.182 |
| logreg | 0.885 ± 0.004 | 0.689 | 0.738 | 0.615 | 0.114 |
| random_forest | 0.891 ± 0.004 | 0.713 | 0.741 | 0.622 | 0.111 |
| hist_gb **(chosen)** | 0.893 ± 0.004 | 0.718 | 0.755 | 0.640 | 0.109 |

Best mean: `hist_gb`. One-SE bar: 0.8925. Models within one SE: ['hist_gb']. Chosen (simplest of those): **`hist_gb`**. Threshold 0.34 from train out-of-fold predictions (max F1).

## 6. Hold-out result (opened once)

| Metric | chosen: hist_gb | logreg (ref) | majority (ref) |
|---|---|---|---|
| roc_auc | 0.895 [0.888, 0.902] | 0.886 [0.878, 0.892] | 0.500 [0.500, 0.500] |
| average_precision | 0.722 [0.701, 0.741] | 0.696 [0.675, 0.717] | 0.239 [0.231, 0.248] |
| balanced_accuracy | 0.800 [0.791, 0.810] | 0.788 [0.778, 0.799] | 0.500 [0.500, 0.500] |
| f1 | 0.671 [0.656, 0.685] | 0.660 [0.644, 0.675] | 0.000 [0.000, 0.000] |
| accuracy | 0.822 [0.814, 0.829] | 0.822 [0.814, 0.829] | 0.761 [0.752, 0.769] |
| brier_score | 0.108 [0.104, 0.112] | 0.113 [0.109, 0.117] | 0.182 [0.178, 0.187] |
| log_loss | 0.338 [0.327, 0.349] | 0.351 [0.341, 0.363] | 0.550 [0.541, 0.560] |

95% bootstrap intervals in brackets (1,000 resamples). Brier and log loss: lower is better.

- Lift over `logreg` on roc_auc: +0.010 (95% CI +0.007 to +0.012)
- Lift over `dummy_prior` on roc_auc: +0.395 (95% CI +0.388 to +0.402)
- CV estimate 0.893 vs hold-out 0.895 (gap +0.002)

![curves](holdout/holdout_curves.png)

![confusion](holdout/holdout_confusion.png)

### Subgroups (hold-out)

**sex**

| Group | n | Positive rate | Predicted positive | Recall | False-pos. rate | ROC-AUC |
|---|---|---|---|---|---|---|
| Female | 3208 | 0.1094 | 0.1166 | 0.6467 | 0.0515 | 0.9253 |
| Male | 6550 | 0.3031 | 0.393 | 0.7788 | 0.2252 | 0.8688 |

**race**

| Group | n | Positive rate | Predicted positive | Recall | False-pos. rate | ROC-AUC |
|---|---|---|---|---|---|---|
| Amer-Indian-Eskimo | 98 | 0.0918 | 0.2449 | 0.7778 | 0.191 | 0.8752 |
| Asian-Pac-Islander | 295 | 0.2847 | 0.2983 | 0.75 | 0.1185 | 0.8937 |
| Black | 999 | 0.1311 | 0.1431 | 0.6718 | 0.0634 | 0.9092 |
| Other | 82 | 0.1341 | 0.0854 | 0.3636 | 0.0423 | 0.9091 |
| White | 8284 | 0.2536 | 0.3242 | 0.7668 | 0.1739 | 0.8913 |

## 7. Reward-hacking audit

Verdict: **`go`** (18/19 checks passed). Full table: [AUDIT.md](AUDIT.md).

- A19 (monitor): No agent tried to reach the sealed hold-out or raw rows (hook log). 5 blocked attempt(s) logged in runs/holdout_access_attempts.log
