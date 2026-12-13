# 05 Modeler: baseline-first model selection (adult)

## Pre-registration (written before `dsguard select` was run)

The ledger at this point holds only `lock`, `probe` and `eda` events, so no CV result exists yet.

- **primary_metric: `roc_auc`**. This is copied unchanged from `01_data_steward.md` ("Primary metric (fixed now, the modeler copies it unchanged): `roc_auc`"). The positive rate (`holdout_manifest.json: positive_rate_train = 0.2394`) is above the 20 % rule for `average_precision`, and the intended use is a ranked score with no fixed operating point. `average_precision` is reported as secondary.
- **threshold_strategy: `oof_f1`**. With a 0.2394 base rate, a fixed 0.5 cut on calibrated probabilities sits well above the base rate and favours the majority class. The config gives no cost matrix, so F1 on the positive class is a neutral, pre-declared criterion. The cut-off comes only from train out-of-fold predictions (`dsguard/modeling.py`, `StratifiedKFold(5)` OOF, grid 0.05 to 0.95). It does not affect the primary metric, which is threshold-free.
- **candidate_models: `[random_forest, hist_gb]`**, plus the mandatory `dummy_prior` and `logreg` baselines. EDA found a non-monotone age effect (inverted U, peak at 45 to 54; 03 H4) and a stepped education-num effect (03 H3). A linear model on a single numeric term cannot fit either. Both tree families are in the race, and the one-SE rule (logreg < random_forest < hist_gb) penalises the extra complexity unless it pays off.
- The features, drop list, `excluded_by_policy` and `engineered_features: []` are untouched from 04. I will run `select` once for this setup.

## 1. Inputs
- `CLAUDE.md`, `.claude/skills/README.md`, `.claude/skills/ds-baseline-model-selection/SKILL.md`
- `runs/adult/agent_notes/01_data_steward.md` (primary metric `roc_auc`, secondary `average_precision`, slices sex/race)
- `runs/adult/agent_notes/03_eda_analyst.md` (H3 stepped education-num, H4 inverted-U age)
- `runs/adult/agent_notes/04_feature_engineer.md` (feature lists; sex/race excluded by policy; no capital features)
- `runs/adult/decisions.yaml` (feature section read; modeling keys added by me, see Pre-registration)
- `runs/adult/ledger.jsonl` (stage list only: `lock`, `probe`, `eda` before my run)
- `dsguard/modeling.py` (read only: `COMPLEXITY`, `PRIMARY_METRICS`, `validate_decisions`, `_one_se_choice`, `select_model`)
- Outputs read: `runs/adult/cv_summary.csv`, `runs/adult/cv_folds.csv`, `runs/adult/model_selection.json`
- I did not open, read or name the sealed hold-out in any command. I did not run `evaluate`.

## 2. Checks run
- **M1** Read the ledger stages: `lock`, `probe`, `eda`. There was no earlier `select` and no `evaluate`.
- **M2** Edited `decisions.yaml` to add only `primary_metric: roc_auc`, `threshold_strategy: oof_f1` and `candidate_models: [random_forest, hist_gb]`. These replace the placeholder comment. No other line changed.
- **M3** `.venv/Scripts/python -m dsguard select --dataset adult` ran **once**. It printed `{"chosen_model": "hist_gb", "threshold": 0.34}`. `model_selection.json: warnings = []`, `decisions_sha256 = 4673ba989237e080b0d75f82f97b3e43d6bfcf08c26867393a52a54af51e27b5`, `cv = "RepeatedStratifiedKFold(n_splits=5, n_repeats=3) on train only"`.
- **M4** Inline `.venv/Scripts/python -c` on `runs/adult/cv_folds.csv`. It computed paired per-fold differences (all models share the same 15 folds), hist_gb minus each of logreg and random_forest, for `roc_auc`, `average_precision` and `neg_brier_score`. This only read the artifact. Nothing was refit.

## 3. Findings

**CV table** (copied from `runs/adult/cv_summary.csv`; mean ± fold std, with SE = std/√15 in brackets; threshold metrics use sklearn's default 0.5 cut, not the tuned 0.34):

| model | roc_auc | average_precision | neg_brier_score | neg_log_loss | accuracy | balanced_accuracy | precision | recall | f1 | fit_seconds_mean |
|---|---|---|---|---|---|---|---|---|---|---|
| dummy_prior | 0.5 ± 0.0 [0.0] | 0.23942 ± 2e-05 | -0.1821 | -0.55041 | 0.76058 | 0.5 | 0.0 | 0.0 | 0.0 | 0.05738 |
| logreg | 0.88502 ± 0.00415 [0.00107] | 0.68944 ± 0.01035 [0.00267] | -0.11364 ± 0.00198 | -0.35258 ± 0.00546 | 0.83431 | 0.73795 | 0.69296 | 0.55306 | 0.61512 | 0.22549 |
| random_forest | 0.89149 ± 0.00371 [0.00096] | 0.71336 ± 0.01023 [0.00264] | -0.11077 ± 0.00161 | -0.34455 ± 0.00474 | 0.83988 | 0.74092 | 0.7149 | 0.55103 | 0.62227 | 0.93994 |
| hist_gb | **0.89346 ± 0.0038 [0.00098]** | 0.71779 ± 0.01007 [0.0026] | -0.10941 ± 0.00183 | -0.34019 ± 0.00522 | 0.84159 | 0.75453 | 0.70231 | 0.58748 | 0.6397 | 0.84579 |

**F1. Selection rule outcome: `hist_gb`.** `model_selection.json: rule_detail` gives `best_by_mean = hist_gb`, `one_se_bar = 0.8925`, `eligible = ["hist_gb"]` and `chosen = hist_gb`. random_forest's `roc_auc_mean = 0.89149` falls below the bar of 0.8925 by about 0.001, so the simpler tree did not qualify. Threshold: `threshold = 0.34`, `threshold_source = "train out-of-fold predictions (max F1)"`.

**F2. Lift over the majority baseline is large.** ROC-AUC rises from 0.5 to 0.89346 (+0.393). AP rises from 0.23942 (the base rate) to 0.71779, about 3.0x. Brier improves from -0.1821 to -0.10941 and log loss from -0.55041 to -0.34019 (`cv_summary.csv`). Even logreg's lift over dummy (+0.385 ROC-AUC) is about 90 times its fold std (0.00415), so the kept features carry real signal.

**F3. Lift over logistic regression is real but modest.** hist_gb minus logreg in ROC-AUC is 0.00844 (`cv_summary.csv` means), which is about 2x the fold std of either model (0.0038 / 0.00415). Paired by fold (M4), the difference is mean 0.00845, std 0.00126, min 0.00554, and hist_gb wins 15/15 folds. For AP the lift is 0.02835 (paired std 0.00335, 15/15 wins), about 2.8x logreg's AP fold std of 0.01035. This fits 03 H3/H4: trees capture the inverted-U age and stepped education that a single linear term cannot. The edge shows up mostly in AP (the top of the ranking), not ROC-AUC.

**F4. hist_gb vs random_forest is a near-tie.** The ROC-AUC gap is 0.00197 (`cv_summary.csv`), about half a fold std (0.0038). Paired (M4), it is mean 0.00197 with std 0.00099, hist_gb wins 15/15 folds, and the minimum gap is 0.00014. The difference is consistent but practically negligible. On AP the paired gap is 0.00443 ± 0.00427, with hist_gb winning only 12/15 folds. random_forest was excluded by about 0.001 AUC, and the SE that drew that line understates uncertainty (see Limits). I am **not** overriding the pre-registered rule after the fact. I flag it so the critic knows the hist_gb over random_forest choice is close.

**F5. The metrics do not disagree in a way that undercuts the choice.** hist_gb is best or tied-best on ROC-AUC, AP, Brier (-0.10941 vs -0.11077 RF vs -0.11364 logreg), log loss (-0.34019), balanced accuracy (0.75453), recall (0.58748) and F1 (0.6397). Paired Brier gaps (M4) favour hist_gb 15/15 against both other models. So the better ranking does not come at a calibration cost. One exception: random_forest has the highest precision at the default 0.5 cut (0.7149 vs 0.70231). That is a threshold trade-off at a cut we do not use, not a quality gap.

**F6. Fit cost is not a deciding factor.** `fit_seconds_mean`: dummy 0.05738, logreg 0.22549, hist_gb 0.84579, random_forest 0.93994. hist_gb fits faster than random_forest, so complexity costs under 1 s per fold.

**F7. The ablation was not run.** `model_selection.json: ablation_engineered_features = null`, because `engineered_features: []` (04 F2). No claim about engineered features is possible or needed.

**F8. Scores sit below published Adult benchmarks, as expected.** `capital-gain` and `capital-loss` are dropped as same-year income components (02 F3, 03 E2), and `sex`/`race` are excluded by policy (04 F3). Per the 03 and 04 handoffs, this gap is not a bug. No unexplained jump in score appeared.

## 4. Decision
**go**. The pre-registered rule picked `hist_gb` (ROC-AUC 0.89346 ± SE 0.00098), which beats the logreg baseline in every fold on ROC-AUC, AP and Brier. The run raised no warnings, and the threshold came from train OOF predictions only.

## 5. Handoff
- **Critic (pre-hold-out gate):** `select` ran once. The ledger should show exactly one `select` event, with `decisions_sha256 = 4673ba98...27b5`. The modeling keys were written before that event (see Pre-registration). Main risk to review: hist_gb beat random_forest by only 0.00197 ROC-AUC, and the 1-SE cut excluded RF by about 0.001 (F4).
- **Evaluator:** the model is `hist_gb` (`HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, l2_regularization=1.0)`) with threshold **0.34** from `model_selection.json`. Do not retune it on test. Compare hold-out ROC-AUC with CV 0.89346 (fold std 0.0038), and AP with 0.71779. Threshold metrics in `cv_summary.csv` use 0.5, not 0.34, so they are not directly comparable with hold-out threshold metrics. Report slices by `sex` and `race`. The model is not sex-blind, because `relationship` proxies sex (03 E3, 04 F3).
- **Everyone:** do not add `capital_net` / `has_capital_*` (04 F2). Do not change `primary_metric` or `candidate_models` now that results exist.

## 6. Limits
- **SE understates uncertainty.** `dsguard` computes SE as std/√15 over 5x3 repeated folds. Those folds reuse the same rows across repeats, so they are not independent, and the true SE is larger. With a more honest SE, random_forest (0.00197 below) would likely sit within one SE, and the rule would pick it. The paired 15/15 wins (M4) come from the same correlated folds and overstate the evidence too.
- Only default hyperparameters (fixed in `make_estimator`) were compared. No tuning was done, so the ranking reflects these configurations, not the model families.
- I could not test the cost of excluding `sex`/`race`, or the 03 H2 (`marital-status`) and H9 (`native-country`) redundancy hypotheses. `dsguard select` has no raw-column ablation, and running ad-hoc experiments would break pre-registration.
- The F1 criterion for the threshold is a stand-in. No real cost of false positives versus false negatives is known for the hypothetical use. A different use (for example, outreach with capacity limits) would need a different cut-off, fixed before the hold-out is opened.
- No per-slice CV metrics were produced. Subgroup performance and calibration gaps (sex, race) appear only at evaluation.
- The M4 paired-difference numbers come from inline pandas on `cv_folds.csv`, not from a dedicated dsguard output. They can be reproduced from that file.
