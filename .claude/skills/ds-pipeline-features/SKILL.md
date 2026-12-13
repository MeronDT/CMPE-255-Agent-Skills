---
name: ds-pipeline-features
description: Choose features and write them as a declarative decisions.yaml that dsguard turns into one sklearn Pipeline (row-wise engineered features, then ColumnTransformer imputation/scaling/one-hot fitted per fold, then the estimator). Use after leakage review and EDA, before model selection.
---

# Pipeline features

## Mission
Turn the leakage verdicts and EDA hypotheses into a feature set that is **leak-proof by
construction**: every statistic (median, mean, category list) is learned inside the
Pipeline from the training fold only, and every engineered feature depends only on its
own row.

## How the pipeline is built (you do not write this code)
```
Pipeline([
  ("engineer", FunctionTransformer(add_engineered, names=<engineered_features>)),   # row-wise only
  ("prep", ColumnTransformer([
      ("num", SimpleImputer(median, add_indicator=True) -> StandardScaler, <numeric>),
      ("cat", SimpleImputer("__missing__") -> OneHotEncoder(min_frequency=10, handle_unknown), <categorical>)],
      remainder="drop")),                                                              # unlisted columns never enter
  ("model", <estimator>)])
```

## Procedure
1. Start from all training columns. Remove every column the leakage adversary marked `drop`
   and every identifier column.
2. Keep one of each redundant pair.
3. For each EDA hypothesis, pick the registry feature in `dsguard/features.py` that implements it.
   List the registry with a read of that file. If a needed feature is missing, describe it
   in your note under Limits. Do **not** add code in this run.
4. Write `runs/<dataset>/decisions.yaml`:

```yaml
dataset: <dataset>
drop_columns:            # copied from the leakage adversary's table
  - {column: <name>, reason: "<why>"}
numeric_features: [...]
categorical_features: [...]
engineered_features: [...]   # registry names only
leakage_overrides: []        # empty unless the leakage adversary wrote one, with a reason
# the modeler fills in: primary_metric, threshold_strategy, candidate_models
```
5. Dry-check the file: every listed column exists in `train.csv`, and no dropped column
   appears in a feature list or as an input of an engineered feature.

## Red lines
- No feature may use the target, a group's target statistics, or the test rows.
- No preprocessing outside the Pipeline: no `fit_transform` on the whole table, no
  scaling or imputing before the split, no SMOTE or resampling outside CV folds.
- Do not keep a feature because it scored well in some quick experiment you ran on the
  full raw file.
- `dsguard select` validates the file and refuses flagged, identifier or target
  columns. Never work around a refusal by renaming a column.

## Output
`runs/<dataset>/decisions.yaml` (feature part) and
`runs/<dataset>/agent_notes/04_feature_engineer.md` (six-section contract) with a table
`Feature | Source column(s) | Why (cited EDA/leakage evidence)`.
