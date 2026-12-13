---
name: ds-holdout-lock
description: Create one stratified train/test split before any analysis, seal the test rows behind a SHA-256 hash, and log it. Use right after problem framing and before EDA, feature work or modeling, so that no later decision can be shaped by the test set.
---

# Hold-out lock

## Mission
Guarantee an honest final number. The test set is carved out **first**, sealed, and not
looked at again until the evaluator opens it exactly once.

## Command
```bash
python -m dsguard lock --dataset <dataset>
```
It does, in order:
1. drops exact duplicate rows (otherwise a row and its copy land on both sides);
2. makes a stratified split (`test_size`, `seed` from the config);
3. writes `runs/<dataset>/train.csv` and `runs/<dataset>/sealed/test.csv`;
4. records counts, class balance on both sides, cross-split feature twins, group-column
   overlap and the test file's SHA-256 in `holdout_manifest.json`;
5. appends a `lock` event to `ledger.jsonl`.

## What to check in the manifest
- `positive_rate_train` and `positive_rate_test` differ by < 1 point (stratification worked).
- `n_exact_duplicates_dropped`: report it.
- `test_rows_with_feature_twin_in_train`: if > 1 % of test rows, say the hold-out
  score is optimistic and by how much it could be.
- `group_overlap_fraction`: if related rows (families, users, sessions) cross the split,
  a random split is only acceptable if no feature aggregates the target per group.
  Tell the feature engineer. If deployment predicts for *new* groups, recommend a
  grouped split instead and set the decision to `fix-first`.
- A grouped split is turned on with `split_group: <column>` in `configs/<dataset>.yaml`.
  The lock then keeps each group entirely in train or entirely in test (StratifiedGroupKFold),
  model selection groups its CV folds the same way, and the audit fails the run (`stop`) if
  any group crosses the split. Changing the split is only allowed **before** the hold-out has
  ever been opened, in a fresh run folder, with the reason written down.

## Red lines
- Never re-run the lock with a new seed or test size to get a "nicer" split. `dsguard`
  refuses unless `--force-new-split` is passed, and the audit marks that run `stop`.
- Never read, sample or describe `sealed/test.csv`. Its row count and class rate in the
  manifest are all you need.
- Never split after feature engineering or imputation. The lock comes first.

## Output
Append a "Hold-out lock" section to `runs/<dataset>/agent_notes/01_data_steward.md` with the
manifest numbers above (cited) and the decision.
