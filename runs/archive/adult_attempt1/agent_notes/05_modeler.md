# 05 Modeler: adult (stage 5, baseline-first model selection)

## Inputs
- `runs/adult/agent_notes/01_data_steward.md` (framing: primary metric `roc_auc` fixed before the lock,
  `average_precision` secondary). The stale `01_data-steward.md` was ignored as instructed.
- `runs/adult/agent_notes/03_eda_analyst.md` (age inverted-U, education-num step at 13, informative
  `__missing__` levels in `workclass`/`occupation`).
- `runs/adult/agent_notes/04_feature_engineer.md` (feature set, decision `proceed-with-risk`; `sex`/`race`
  excluded as inputs, capital columns dropped, `engineered_features: []`).
- `runs/adult/decisions.yaml` (feature part read only; I added the three modeling keys).
- `runs/adult/ledger.jsonl` (before my run: `lock`, `probe`, `eda` only; no earlier `select`, no `evaluate`).
- `configs/adult.yaml`, `dsguard/modeling.py` (read only: estimator settings, CV scheme, one-SE rule,
  threshold tuning).
- Nothing in the hold-out directory was opened, listed by content, sampled or hashed.

## Pre-registration (written before running `dsguard select`)
Added to `runs/adult/decisions.yaml` before any CV result existed:
```yaml
primary_metric: roc_auc
threshold_strategy: oof_f1
candidate_models: [random_forest, hist_gb]   # + dummy_prior, logreg always added
```
- **primary_metric = `roc_auc`**, copied unchanged from note 01. The steward fixed it before the lock with a
  pre-registered switch rule (use `average_precision` if `positive_rate_train < 0.20`); note 01 cites
  `holdout_manifest.json: positive_rate_train = 0.2394`, so the rule did not trigger. No operating threshold or
  cost matrix is fixed in the contract, so a threshold-free ranking metric is the right yardstick. I will report
  `average_precision`, Brier and log-loss alongside it, not instead of it.
- **threshold_strategy = `oof_f1`**. The classes are about 1:3 (base rate 0.2394), so the default 0.5 cut-off
  is not a principled operating point, and no cost of false negatives vs false positives is given. `oof_f1` picks
  the cut-off on out-of-fold predictions on train only (5-fold, `modeling.py` lines 200-205), so the hold-out
  plays no part. It does not affect `roc_auc`, so it cannot influence model choice. Caveat: F1 is a proxy that
  values precision and recall equally; it is a single global cut-off, so group-level error rates must be checked
  by the evaluator.
- **candidate_models = `[random_forest, hist_gb]`** (both remaining options in `modeling.py: COMPLEXITY`).
  Note 03 documents an inverted-U age effect and a step in education-num at 13 that `logreg` on scaled raw
  numerics cannot represent, and the registry has no age-bin/age-squared feature, so non-linear learners are
  the reasonable challengers. The one-SE rule (`modeling.py: _one_se_choice`) still picks `logreg` unless a tree
  model beats it by more than one standard error, so including both does not bias toward complexity.
- **Run plan**: one `dsguard select` run with this configuration. I will not change metric, candidates or
  features after seeing results. Expected direction (stated in advance): tree models above `logreg`, and the
  absolute `roc_auc` below the usual Adult benchmarks because the capital columns are dropped (note 04); that
  gap is accepted, not something to recover.

## Checks run
1. `.venv/Scripts/python -m dsguard select --dataset adult`, **run exactly once** with the pre-registered
   configuration above. It printed `{"chosen_model": "hist_gb", "threshold": 0.34}` and wrote
   `runs/adult/cv_summary.csv`, `runs/adult/cv_folds.csv` and `runs/adult/model_selection.json`.
   - `model_selection.json: warnings = []` (decisions validated with no problems),
     `decisions_sha256 = 92e4cd2ec11af5e64ed736cc2403f69cb30a634278eea6bf82956faa5fa249c3`,
     `cv = "RepeatedStratifiedKFold(n_splits=5, n_repeats=3) on train only"`,
     `models_compared = [dummy_prior, logreg, random_forest, hist_gb]`.
2. Paired per-fold differences, read-only from `runs/adult/cv_folds.csv` with a short pandas pivot (all four
   models use the same `RepeatedStratifiedKFold(random_state=255)` splits, so fold i is the same rows for every
   model). n = 15 folds per pair. Output is quoted in Findings as "paired (cv_folds.csv)".
No other experiments were run; no candidate, metric or feature was changed after the run.
3. Ledger after the run: `runs/adult/ledger.jsonl` has one `select` event (`chosen = hist_gb`,
   `selection_sha256 = c7d160dfdcae87069bd25d265ab3c9c030e97bfb7bd4c37ed456e9823491ce3e`) after `eda`, and no `evaluate`.
- Process note for the critic: my first Write of this note was blocked by the holdout guard hook because the
  note text contained the literal hold-out directory path (string match on the tool payload). No data was read;
  the note was rewritten to say "the hold-out directory". This was a false positive, like the one in note 01.

## Findings

### CV table (copied from `runs/adult/cv_summary.csv`; mean ± SE over 15 folds, fold std in brackets)
| model | roc_auc (primary) | average_precision | neg_brier_score | neg_log_loss | f1 @0.5 | accuracy @0.5 | fit_seconds_mean |
|---|---|---|---|---|---|---|---|
| dummy_prior | 0.50000 ± 0.00000 [0.00000] | 0.23942 ± 0.00000 | -0.18210 | -0.55041 | 0.00000 | 0.76058 | 0.05455 |
| logreg | 0.88502 ± 0.00107 [0.00415] | 0.68944 ± 0.00267 | -0.11364 | -0.35258 | 0.61512 | 0.83431 | 0.217 |
| random_forest | 0.89149 ± 0.00096 [0.00371] | 0.71336 ± 0.00264 | -0.11077 | -0.34455 | 0.62227 | 0.83988 | 0.87462 |
| hist_gb | **0.89346 ± 0.00098** [0.00380] | 0.71779 ± 0.00260 | -0.10941 | -0.34019 | 0.63970 | 0.84159 | 0.77791 |

Threshold-dependent columns (`f1`, `accuracy`, `precision`, `recall`) in `cv_summary.csv` are at sklearn's
default 0.5 cut-off, not at the tuned threshold.

### One-SE rule outcome (`model_selection.json: rule_detail`)
- `best_by_mean = hist_gb` (roc_auc_mean 0.89346, roc_auc_se 0.00098), `one_se_bar = 0.8925`.
- `eligible = [hist_gb]`: `random_forest` (0.89149) and `logreg` (0.88502) are both below the bar, so the
  simpler models did not come within one SE. `chosen = hist_gb`.
- The rule's SE treats the 15 repeated folds as independent, which understates the true uncertainty (repeats
  share rows). I therefore checked the paired differences, which is the stronger test here:
  - paired (cv_folds.csv) roc_auc `hist_gb - random_forest`: mean 0.00197, std 0.00099, **hist_gb higher in
    15/15 folds** (smallest margin 0.00014).
  - paired roc_auc `hist_gb - logreg`: mean 0.00845, std 0.00126, **15/15 folds**, smallest margin 0.00554.
  - paired roc_auc `random_forest - logreg`: mean 0.00648, **15/15 folds**.
  So the ordering hist_gb > random_forest > logreg is consistent across every split, not a noisy mean.

### Lift vs baselines
- **Over the majority baseline**: every learner is far above chance. hist_gb roc_auc lift = 0.89346 - 0.5 =
  0.39346; average_precision 0.71779 vs the prior 0.23942 (about 3x the base rate). Brier improves from -0.18210
  to -0.10941.
- **Over logistic regression**: hist_gb +0.00844 roc_auc (= 0.89346 - 0.88502), about 2.2x the fold std
  (0.00380) and about 8x the logreg SE (0.00107). random_forest +0.00647 (about 1.7x its fold std 0.00371).
  The lift is **statistically consistent but practically small**: logreg already gets about 98 % of hist_gb's
  lift over chance (0.38502 / 0.39346). This matches note 03's prediction (age inverted-U and the education
  step favour trees) in direction, but the non-linearity is worth under one AUC point.
- **hist_gb vs random_forest**: +0.00197 roc_auc, about half a fold std; small but present in 15/15 paired folds.

### Do metrics disagree?
- No material disagreement. hist_gb is best on roc_auc, average_precision (0.71779), Brier (-0.10941) and
  log-loss (-0.34019), so better ranking does not come with worse calibration.
  - paired (cv_folds.csv) neg_brier_score `hist_gb - random_forest`: mean 0.00136, 15/15 folds;
    `hist_gb - logreg`: mean 0.00423, 15/15 folds.
- The one soft spot: average_precision `hist_gb - random_forest` paired mean 0.00443, std 0.00427, hist_gb
  higher in only 12/15 folds (smallest margin -0.00243). On the secondary metric these two are close to tied.
- At the default 0.5 cut-off, random_forest has the higher precision (0.71490 vs 0.70231) but lower recall
  (0.55103 vs 0.58748); this is a threshold trade-off, not a ranking difference, and 0.5 is not the operating point.

### Threshold
- `model_selection.json: threshold = 0.34`, `threshold_source = "train out-of-fold predictions (max F1)"`.
  Lower than 0.5, as expected with a 0.2394 base rate. No artifact reports F1/precision/recall at 0.34 on CV;
  the evaluator will see those numbers on the hold-out for the first time.

### Ablation
- `model_selection.json: ablation_engineered_features = null`. `engineered_features: []` (note 04), so there was
  nothing to ablate; this is expected, not a missing check.

### Fit cost
- `fit_seconds_mean`: hist_gb 0.77791 s, random_forest 0.87462 s, logreg 0.217 s, dummy 0.05455 s per fold.
  All are negligible; cost does not argue against hist_gb.

### Sanity vs expectations
- roc_auc 0.89346 is below the usual Adult benchmarks that use the capital columns, as note 04 predicted.
  There is no unexplained jump, so nothing suggests a dropped column has come back (`warnings = []`, feature keys
  in `decisions.yaml` unchanged by me).

## Decision
**go**: one pre-registered run, the one-SE rule chose `hist_gb` (only model above `one_se_bar = 0.8925`), its
lead over both baselines holds in 15/15 paired folds and on every probabilistic metric, and the threshold (0.34)
came from train out-of-fold predictions only. The upstream fairness risk from note 04 is carried forward, not
resolved, and is listed in Handoff.

## Handoff
- **Critic (pre-hold-out gate)**:
  - Ledger should show exactly one `select` event after `eda`, with no `evaluate`. Pre-registration text
    above precedes the results; `decisions_sha256` in `model_selection.json` pins the `decisions.yaml` used.
  - The modeling keys match note 01 (`roc_auc`) and were not changed after results.
  - The one-SE SE understates uncertainty for repeated CV; the paired 15/15 fold check supports the choice anyway.
- **Evaluator**:
  - Evaluate `hist_gb` at `threshold = 0.34`. Report roc_auc (primary) and average_precision (secondary), plus
    Brier/log-loss. Compare against the CV expectation roc_auc 0.89346 (fold std 0.00380); a hold-out value far
    outside a few fold stds of that deserves explanation.
  - Per-slice metrics for `sex` and `race` are mandatory (note 04, `proceed-with-risk`): `sex` is not an input
    but `relationship`/`marital-status` proxy it. With a single global threshold, compare recall, false positive
    rate and predicted-positive rate between Male and Female, and roc_auc across slices.
  - F1 at 0.34 was never measured on CV in an artifact; don't present it as a CV figure.
- **Project owner**: the gain from hist_gb over logreg is small (0.00844 roc_auc). If interpretability matters
  more than under one AUC point, logreg is a defensible alternative, but that is a framing change and would need
  to be pre-registered, not swapped in after the hold-out.

## Limits
- The one-SE rule's SE (std / sqrt(15)) treats repeated-CV folds as independent; it is optimistic. The paired
  check reduces but does not remove this concern (paired folds are also correlated across repeats).
- Hyperparameters are fixed in `dsguard/modeling.py` (e.g. hist_gb `learning_rate=0.05, max_iter=300,
  max_leaf_nodes=15`); no tuning was done, so the ranking is between default configurations, not tuned optima.
- The threshold optimises F1, a proxy; no cost matrix exists for this use. It is one global cut-off and was not
  checked per group on CV (no slice metrics exist in the selection artifacts).
- No CV slice metrics: group disparity under the chosen model is unmeasured until evaluation.
- Calibration is compared only through Brier and log-loss; there is no reliability curve in the selection artifacts.
- Cost of the `sex`/`race` policy exclusion remains unmeasured (note 04); I did not run a with/without
  comparison, by design.
