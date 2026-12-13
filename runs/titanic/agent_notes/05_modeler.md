# 05 Modeler: titanic

## 0. Pre-registration (written before `dsguard select` was run)
Added to `runs/titanic/decisions.yaml`. The feature part was not changed.

- `primary_metric: roc_auc`. Copied unchanged from `01_data_steward.md`: no operating threshold is fixed, so the
  score is used for ranking, and positives are not rare (`holdout_manifest.json: positive_rate_train = 0.382`),
  so `average_precision` is not required. Accuracy is ruled out because the majority rule already scores 0.618
  (`03_eda_analyst.md`, from `eda_summary.json: positive_rate = 0.382`).
- `threshold_strategy: fixed_0.5`. The framing gives no decision threshold and no cost ratio. F1 on the
  "survived" class has no operational meaning in the evacuation-planning analogue. With equal error costs,
  0.5 on calibrated probabilities is the expected-error-minimising cut-off. It also adds no tuned quantity.
  Calibration is checked through `neg_brier_score` / `neg_log_loss` in the CV table. Threshold-dependent
  metrics are secondary only.
- `candidate_models: [random_forest, hist_gb]`. Both can form interactions, as EDA H5 asks (sex x pclass). The
  baselines `dummy_prior` and `logreg` are always added by dsguard. Selection uses the one-standard-error rule
  (logreg < random_forest < hist_gb), so a tree model must beat logreg by more than one SE to be chosen.
- CV: `configs/titanic.yaml: split_group = ticket`, so `dsguard select` uses StratifiedGroupKFold(5) x 3 repeats
  grouped on `ticket` (`dsguard/modeling.py` lines 165-171). This follows the steward's handoff.
- Commitment: `dsguard select` is run once. None of these three keys or the features change after the results are seen.

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (metric `roc_auc`, group `ticket`, slices `sex`/`pclass`)
- `runs/titanic/agent_notes/03_eda_analyst.md` (H1-H6; asks for an interaction-capable model and grouped CV)
- `runs/titanic/agent_notes/04_feature_engineer.md` (feature set; caveat on the implicit age-missing indicator)
- `runs/titanic/decisions.yaml` (feature part read only; modeling part added by me, see section 0)
- `dsguard/modeling.py` (read only: `make_estimator`, `build_pipeline`, `validate_decisions`, `_one_se_choice`, `select_model`)
- Outputs read after the run: `runs/titanic/cv_summary.csv`, `runs/titanic/model_selection.json`,
  `runs/titanic/cv_folds.csv` (fold count only), `runs/titanic/ledger.jsonl`
- `.claude/skills/ds-baseline-model-selection/SKILL.md`, `.claude/skills/README.md`
- `runs/titanic/sealed/` was **not** opened. `dsguard evaluate` was **not** run.

## 2. Checks run
- `.venv/Scripts/python -m dsguard select --dataset titanic` (run once) printed `chosen_model = "logreg"`, `threshold = 0.5`.
  `validate_decisions` accepted the file: `model_selection.json: warnings = []`.
- `model_selection.json: cv = "StratifiedGroupKFold(n_splits=5) x 3 repeats on train only, grouped by 'ticket'"`.
  `cv_folds.csv` contains fold indices 0-14 for each model, so there are 15 folds and SE = std / sqrt(15).
- `ledger.jsonl` line 4: `stage = "select"`, `chosen = "logreg"`,
  `selection_sha256 = 529e0718...0cc48`. `model_selection.json: decisions_sha256 = 9250d8e6...e9bef`
  (the hash the critic should compare against later).

### CV table (copied from `cv_summary.csv`, mean / std / se, 15 grouped folds on train)

| model | roc_auc | average_precision | neg_brier_score | neg_log_loss | accuracy | balanced_accuracy | precision | recall | f1 | fit_seconds_mean |
|---|---|---|---|---|---|---|---|---|---|---|
| dummy_prior | 0.5 / 0.0 / 0.0 | 0.38204 / 0.00204 / 0.00053 | -0.23609 / 0.00048 / 0.00012 | -0.66506 / 0.00098 / 0.00025 | 0.61796 / 0.00204 / 0.00053 | 0.5 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 | 0.01364 |
| **logreg** | **0.86151 / 0.02865 / 0.0074** | 0.83324 / 0.03016 / 0.00779 | -0.13728 / 0.0158 / 0.00408 | -0.43595 / 0.04215 / 0.01088 | 0.8071 / 0.03146 / 0.00812 | 0.79235 / 0.03539 / 0.00914 | 0.75674 / 0.04158 / 0.01074 | 0.72996 / 0.05733 / 0.0148 | 0.74245 / 0.04483 / 0.01158 | 0.01751 |
| random_forest | 0.85332 / 0.02217 / 0.00572 | 0.82527 / 0.02491 / 0.00643 | -0.14034 / 0.0128 / 0.0033 | -0.44602 / 0.03321 / 0.00858 | 0.80228 / 0.02557 / 0.0066 | 0.77955 / 0.02605 / 0.00673 | 0.77466 / 0.04613 / 0.01191 | 0.68328 / 0.03785 / 0.00977 | 0.72536 / 0.03373 / 0.00871 | 0.34737 |
| hist_gb | 0.83069 / 0.02768 / 0.00715 | 0.80019 / 0.03419 / 0.00883 | -0.15508 / 0.01794 / 0.00463 | -0.51198 / 0.05568 / 0.01438 | 0.78988 / 0.03586 / 0.00926 | 0.76888 / 0.0402 / 0.01038 | 0.74859 / 0.0525 / 0.01355 | 0.67996 / 0.07007 / 0.01809 | 0.7111 / 0.05308 / 0.01371 | 0.33763 |

Threshold-dependent columns (accuracy through f1) use the fixed 0.5 cut-off.

### Selection rule outcome (`model_selection.json: rule_detail`)
`best_by_mean = "logreg"`, `one_se_bar = 0.8541`, `eligible = ["logreg"]`, `chosen = "logreg"`.

### Ablation (`model_selection.json: ablation_engineered_features`)
`model = logreg`, `metric = roc_auc`, `with_engineered = 0.8615`, `without_engineered = 0.8515`.

## 3. Findings
In this section, differences are my arithmetic on the cited artifact values.

- **The chosen model does not depend on the SE.** `logreg` has the best mean ROC-AUC (`cv_summary.csv: logreg roc_auc_mean = 0.86151`),
  and it is also the simplest non-dummy model. The one-SE rule would pick it even with a wider SE. The rule outcome is
  `logreg 0.86151 ± 0.0074 (SE)`, fold std 0.02865.
- **Lift over the majority baseline is large.** logreg ROC-AUC 0.86151 vs `dummy_prior` 0.5 is +0.3615, about 12.6 fold
  standard deviations (0.02865). Brier improves from -0.23609 to -0.13728, and log loss from -0.66506 to -0.43595.
  Accuracy 0.8071 vs 0.61796 for always predicting "died".
- **Neither tree model beats logistic regression.**
  - `random_forest` 0.85332 is -0.0082 vs logreg. That is about 0.3 logreg fold std, so it is a statistical tie. It falls just
    under the 1-SE bar (0.85332 < 0.8541) and is not eligible. Its fold std is lower (0.02217 vs 0.02865).
  - `hist_gb` 0.83069 is -0.0308 vs logreg, about 1.1 fold std, and about 4 logreg SEs below. It is the worst on every
    probability metric (`neg_log_loss_mean = -0.51198`, `neg_brier_score_mean = -0.15508`).
  - So EDA H5 (sex x pclass interactions need an interaction-capable model) is **not supported** in CV with these fixed
    hyperparameters. Title (`title_from_name`) may already carry much of the sex/age-by-group structure additively. That is
    a hypothesis, not measured.
- **The metrics agree.** logreg is best or tied-best on roc_auc, average_precision (0.83324), Brier (-0.13728), log loss (-0.43595),
  accuracy (0.8071), balanced accuracy (0.79235) and f1 (0.74245). The one exception is precision, where random_forest is higher
  (0.77466 vs 0.75674), but it pays with lower recall (0.68328 vs 0.72996). This is a threshold trade-off, not a ranking
  disagreement. Better ranking does not come with worse calibration here. logreg also has the best Brier and log loss.
- **The engineered features help a little, and the gain is not clearly beyond noise.** The ablation shows +0.0100 ROC-AUC
  (0.8615 vs 0.8515). That is about 1.35 logreg SE (0.0074) but only about 0.35 fold std (0.02865). The SE treats 15 overlapping
  repeated folds as independent, so it is optimistic, and the ablation has no SE of its own. Using the feature engineer's
  ~1 SE rule, H1-H3 (jointly) count as **weakly supported, not confirmed**. The gain is small and does not rise sharply, so
  there is no leak signal from the engineered features.
- **Fit cost.** logreg 0.01751 s per fit vs random_forest 0.34737 s and hist_gb 0.33763 s, about 20x. The extra cost buys nothing
  on any metric.
- **Threshold.** The cut-off is `threshold = 0.5`, `threshold_source = "fixed default"` (pre-registered; nothing was tuned).
  At 0.5, logreg CV recall is 0.72996 and precision 0.75674.
- **The inherited age-indicator risk is not resolved by this run.** `build_pipeline` uses `SimpleImputer(add_indicator=True)`
  (`dsguard/modeling.py` line 76), so every model, including the chosen logreg, sees an age-missing indicator. The ablation
  keeps `age` in both arms, so it cannot isolate the indicator. The bound remains `leakage_report.json: age missingness_auc = 0.5451`.

## 4. Decision
**go**: under grouped, repeated CV on train only, `logreg` (ROC-AUC 0.86151 ± 0.0074 SE) is both the best by mean and the
simplest, it beats the baseline by a wide margin, it wins or ties on every probability metric, and the pre-registered metric,
threshold strategy and features were not changed after results were seen. The inherited age-indicator caveat is passed to the critic below.

## 5. Handoff
- **Critic (pre-hold-out gate)**:
  - Verify `model_selection.json: decisions_sha256 = 9250d8e6545da8632ec91f2b1a366cfe55e00a0c0900f720f85c292bc38e9bef` matches
    `decisions.yaml` at evaluation time.
  - Verify there is exactly one `select` event in `ledger.jsonl` (line 4).
  - Rule on the implicit age-missing indicator (`04` caveat; `age missingness_auc = 0.5451`). If you reject it, the fix is to
    drop `age` (feature engineer), then re-run selection, with the reason written down.
- **Evaluator**: the model is `logreg` with the fixed threshold 0.5. Report ROC-AUC with a CI and the slices `sex` and `pclass`.
  Compare the hold-out AUC against the CV range: mean 0.86151, fold std 0.02865. A hold-out AUC far above that range should be
  treated as suspicious, not as success. Do not re-tune the threshold on the test set.
- **Feature engineer (optional, future run)**: the engineered features show only a small joint gain (+0.0100 AUC). Per-feature
  ablations would be needed to keep or drop H1-H3 individually.

## 6. Limits
- **The SE is optimistic.** `select_model` divides the std of 15 folds by sqrt(15), but the 3 repeats reuse the same rows, so the
  folds are correlated. The real uncertainty is closer to the fold std (0.02865) than the SE (0.0074). This does not change the
  choice, because logreg is best by mean, but it weakens the ablation conclusion.
- **No paired comparison.** Model differences are differences of means. Models share the same folds (`cv_folds.csv`), but I did
  not compute paired fold-wise differences. The ablation's per-fold scores are not saved, so its gain has no SE.
- **No hyperparameter tuning.** All models use the fixed defaults in `make_estimator` (for example logreg `C=1.0`, hist_gb
  `learning_rate=0.05`, `max_leaf_nodes=15`). A tuned tree model might close the gap. "Trees do not help" holds only for these settings.
- **The ablation is joint.** It covers all four engineered features at once, on logreg only. The contribution of title vs
  family_size/is_alone vs log_fare is unknown.
- **The age-missing indicator cannot be switched off or measured** without editing `dsguard/`, which is not allowed.
- **`pclass` is ordinal in logreg** (`04` Limits), so a non-linear class effect is forced to be linear.
- **Grouping on `ticket` does not separate relatives on different tickets** (`01`/`02` Limits), so the CV may still be slightly optimistic.
- **Slice performance (`sex`, `pclass`) was not measured** in CV. `dsguard select` does not report it.
