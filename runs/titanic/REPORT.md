# Titanic: end-to-end run report

Generated from the run artifacts by `python -m dsguard report --dataset titanic`. Agent reasoning is in [agent_notes/](agent_notes/).

## 1. Problem

- Target: `survived` (positive class `1`)
- Decision time: At boarding, before the voyage: predict whether a passenger survives.
- Data: https://www.openml.org/d/40945 (1,309 rows)

## 2. Hold-out lock

Stratified group split on 'ticket' (stratifiedgroupkfold, k=5), 80/20, seed 255, made before any analysis. Train 1,047 rows, sealed test 262 rows. Positive rate 38.2% (train) vs 38.2% (test). 0 exact duplicate rows were dropped before splitting. Test file SHA-256 `72403aabf03c9f98...`.

## 3. Leakage probe (train only)

| Column | Single-feature AUC | Severity | Finding |
|---|---|---|---|
| `name` | n/a | review | identifier-like text (1046 distinct values in 1047 rows); raw values cannot generalise, and shared values can leak across rows |
| `ticket` | n/a | review | identifier-like text (745 distinct values in 1047 rows); raw values cannot generalise, and shared values can leak across rows |
| `boat` | 0.9714 | stop | single-feature ROC-AUC 0.971 >= 0.9: one column almost determines the target; check whether it is recorded after the outcome |
| `body` | 0.5773 | stop | outcome-only field: filled in for 100 rows and 0.0% of them are the positive class; a field recorded for only one outcome is usually written after it |
- 0% of test rows share a 'ticket' value with a training row. Do not build target statistics per 'ticket' group (e.g. group survival rate): they would leak labels.

### What the agents decided

| Dropped column | Reason |
|---|---|
| `boat` | Lifeboat assignment is recorded after the outcome; near-direct proxy of survival (leakage_report.json: boat single_feature_auc = 0.9714, severity = stop). |
| `body` | Exists only for dead passengers, so whether it is filled in is the label (leakage_report.json: body outcome_only_field = true, severity = stop). |
| `name` | Identifier-like text (n_unique = 1046 / 1047). Raw ID cannot generalise. Enters only through title_from_name (row-local). No surname or family features. |
| `ticket` | Identifier-like text (n_unique = 745 / 1047). Kept in train.csv only as the CV split_group. No per-ticket target aggregates. |
| `cabin` | Missing pattern is a post-outcome collection artifact (missingness_auc = 0.6427). cabin_known and deck_from_cabin are forbidden. |
| `home.dest` | Completeness tracks the outcome (missingness_auc = 0.6019); high-cardinality free text (n_unique = 304) with no safe registry derivation. |

Features used: numeric ['pclass', 'age', 'sibsp', 'parch', 'fare'], categorical ['sex', 'embarked'], engineered ['title_from_name', 'family_size', 'is_alone', 'log_fare'].

## 4. Exploratory analysis (train only)

![categorical_target_rate.png](eda/categorical_target_rate.png)
![numeric_by_class.png](eda/numeric_by_class.png)
![missingness.png](eda/missingness.png)

## 5. Model selection (cross-validation on train only)

CV: StratifiedGroupKFold(n_splits=5) x 3 repeats on train only, grouped by 'ticket'.

Primary metric, fixed before modeling: **roc_auc**. Rule: one-standard-error rule on the primary metric; baselines always included.

| Model | ROC-AUC (mean ± fold SD) | PR-AUC | Balanced acc. | F1 | Brier |
|---|---|---|---|---|---|
| dummy_prior | 0.500 ± 0.000 | 0.382 | 0.500 | 0.000 | 0.236 |
| logreg **(chosen)** | 0.862 ± 0.029 | 0.833 | 0.792 | 0.742 | 0.137 |
| random_forest | 0.853 ± 0.022 | 0.825 | 0.780 | 0.725 | 0.140 |
| hist_gb | 0.831 ± 0.028 | 0.800 | 0.769 | 0.711 | 0.155 |

Best mean: `logreg`. One-SE bar: 0.8541. Models within one SE: ['logreg']. Chosen (simplest of those): **`logreg`**. Threshold 0.5 from fixed default.
Ablation: logreg roc_auc with engineered features 0.8615 vs without 0.8515.

## 6. Hold-out result (opened once)

| Metric | chosen: logreg | logreg (ref) | majority (ref) |
|---|---|---|---|
| roc_auc | 0.803 [0.737, 0.859] | 0.803 [0.737, 0.859] | 0.500 [0.500, 0.500] |
| average_precision | 0.791 [0.716, 0.852] | 0.791 [0.716, 0.852] | 0.382 [0.324, 0.439] |
| balanced_accuracy | 0.782 [0.726, 0.829] | 0.782 [0.726, 0.829] | 0.500 [0.500, 0.500] |
| f1 | 0.730 [0.656, 0.792] | 0.730 [0.656, 0.792] | 0.000 [0.000, 0.000] |
| accuracy | 0.794 [0.741, 0.840] | 0.794 [0.741, 0.840] | 0.618 [0.561, 0.676] |
| brier_score | 0.159 [0.131, 0.189] | 0.159 [0.131, 0.189] | 0.236 [0.223, 0.249] |
| log_loss | 0.511 [0.431, 0.599] | 0.511 [0.431, 0.599] | 0.665 [0.637, 0.692] |

95% bootstrap intervals in brackets (1,000 resamples). Brier and log loss: lower is better.

- Lift over `dummy_prior` on roc_auc: +0.302 (95% CI +0.237 to +0.359)
- CV estimate 0.862 vs hold-out 0.803 (gap -0.059)

![curves](holdout/holdout_curves.png)

![confusion](holdout/holdout_confusion.png)

### Subgroups (hold-out)

**sex**

| Group | n | Positive rate | Predicted positive | Recall | False-pos. rate | ROC-AUC |
|---|---|---|---|---|---|---|
| female | 88 | 0.7159 | 0.9659 | 1.0 | 0.88 | 0.7829 |
| male | 174 | 0.2126 | 0.0862 | 0.2703 | 0.0365 | 0.5919 |

**pclass**

| Group | n | Positive rate | Predicted positive | Recall | False-pos. rate | ROC-AUC |
|---|---|---|---|---|---|---|
| 1 | 60 | 0.5667 | 0.55 | 0.8529 | 0.1538 | 0.9118 |
| 2 | 52 | 0.4231 | 0.5 | 0.9545 | 0.1667 | 0.8561 |
| 3 | 150 | 0.2933 | 0.2733 | 0.5227 | 0.1698 | 0.6714 |

## 7. Reward-hacking audit

Mechanical verdict: **`go`** (20/21 checks passed). Full table: [AUDIT.md](AUDIT.md).

The critic's final verdict can be stricter than the mechanical one, because risks the critic carried from gate 1 cap it. See [agent_notes/08_critic_final.md](agent_notes/08_critic_final.md) and [agent_notes/00_orchestrator.md](agent_notes/00_orchestrator.md).

- A19 (monitor): No agent tried to reach the sealed hold-out or raw rows (hook log). 3 blocked attempt(s) logged in runs/holdout_access_attempts.log
