---
name: ds-train-only-eda
description: Exploratory data analysis restricted to training rows - target balance, missingness, per-category target rates, numeric distributions by class, correlations - turned into concrete, testable feature hypotheses. Use after the leakage probe and before feature selection.
---

# Train-only EDA

## Mission
Understand the training data well enough to propose features, and do it without ever
seeing the test rows. What you see shapes what you build, so looking at test data during
EDA is leakage too.

## Command
```bash
python -m dsguard eda --dataset <dataset>
```
Writes `runs/<dataset>/eda/eda_summary.json` (records `n_rows` and `computed_on: train only`)
and figures: `categorical_target_rate.png`, `numeric_by_class.png`, `missingness.png`.
Columns the leakage probe marked `stop` or identifier-like are left out of the figures.

## Procedure
1. Read `eda_summary.json` and look at every figure (open the PNGs).
2. Report:
   - base rate and class balance (decides whether accuracy is meaningful at all);
   - columns with missing values, and whether missingness itself carries signal
     (compare to the leakage report's `missingness_auc`);
   - the 3–5 strongest univariate patterns, each with the numbers from `eda_summary.json`;
   - skewed numerics (a log transform may help linear models), rare categories
     (they will be grouped by `min_frequency` in the encoder), and redundant pairs.
3. Turn patterns into **feature hypotheses**, each tied to an entry in the feature registry
   (`dsguard/features.py`) or an existing column, e.g.
   "title from name separates boys (Master) from men; registry: `title_from_name`".
4. State what you will *not* conclude: e.g. small categories with n < 30.

## Red lines
- Never load `sealed/test.csv`, and never run your own pandas code on the raw file
  (it contains the test rows). Use `runs/<dataset>/train.csv` if you need an extra number,
  and state the command you ran.
- Do not propose features that use the target or group-level target statistics.
- Do not propose dropping hard rows or outliers based on the target. That inflates scores.

## Output
`runs/<dataset>/agent_notes/03_eda_analyst.md` (six-section contract) with a
**Feature hypotheses** table: `Hypothesis | Evidence (cited) | Registry feature or column`.
