---
name: ds-baseline-model-selection
description: Pre-register the primary metric, always compare against a majority-class and a logistic-regression baseline, cross-validate every candidate with repeated stratified K-fold on training rows, report many metrics, and pick the simplest model within one standard error of the best. Use when choosing a model for a tabular classification task.
---

# Baseline-first model selection

## Mission
Pick a model using only training data, in a way that cannot be gamed: the yardstick is
fixed before results exist, simple baselines are always in the race, and extra
complexity must earn its place.

## Procedure
1. **Pre-register** before running anything. Add to `runs/<dataset>/decisions.yaml`:
   ```yaml
   primary_metric: roc_auc        # or average_precision when positives are rare and matter
   threshold_strategy: oof_f1     # or fixed_0.5; how the yes/no cut-off is chosen
   candidate_models: [random_forest, hist_gb]   # baselines dummy_prior + logreg are always added
   ```
   Justify each choice in your note *before* the results section. Take the primary metric
   from the framing note unless you explain a change.
2. Run:
   ```bash
   python -m dsguard select --dataset <dataset>
   ```
   This validates `decisions.yaml`, runs 5-fold × 3-repeat stratified CV on train for every
   model, and writes `cv_summary.csv` (mean / std / standard error of 9 metrics),
   `cv_folds.csv`, and `model_selection.json`. The selection uses the **one-standard-error
   rule**: among models within one SE of the best mean, take the simplest
   (logreg < random_forest < hist_gb). The threshold, if tuned, comes from out-of-fold
   predictions on train. An ablation shows the chosen model with and without engineered features.
3. Interpret, citing `cv_summary.csv`:
   - lift of each model over the majority baseline and over logistic regression, compared
     with the fold standard deviation;
   - whether metrics disagree (e.g. better ROC-AUC but worse calibration / Brier);
   - the ablation: do the engineered features help beyond noise?
   - fit cost (`fit_seconds_mean`).

## Red lines
- Never change `primary_metric`, `candidate_models` or features after seeing CV results in
  order to flip the winner. If you must change something, write why in the note, and
  re-run selection. The ledger records every run.
- Never tune anything on the test set: no thresholds, no hyperparameters, no early stopping.
- Never report only the best metric. Report the table.
- After the hold-out is opened, `dsguard select` refuses to run. Do not try to bypass it.

## Output
`decisions.yaml` (modeling part), `runs/<dataset>/agent_notes/05_modeler.md` (six-section
contract), with the CV table copied from `cv_summary.csv` and the selection rule outcome.
Decision `go` means ready for the critic's pre-hold-out gate.
