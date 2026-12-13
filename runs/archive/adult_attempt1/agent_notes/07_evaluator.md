# 07 Evaluator: adult (one-time hold-out evaluation)

## Inputs
- `runs/adult/agent_notes/06_critic_gate.md`: decision **go**, with conditions F2, F3 and F4 for this stage.
- `runs/adult/agent_notes/05_modeler.md`: chosen `hist_gb`, threshold 0.34 (`oof_f1`), primary metric `roc_auc`.
- `runs/adult/model_selection.json` (read only), `runs/adult/cv_summary.csv` (read only), `runs/adult/ledger.jsonl`.
- `dsguard/evaluate.py` and `configs/adult.yaml` (read only). I read these before the run to confirm that one call
  would produce the `sex` and `race` slices (`slice_columns: [sex, race]`), so no second call would be needed.
- Outputs of the single evaluate call: `runs/adult/holdout_results.json`, `runs/adult/holdout/holdout_curves.png`,
  `runs/adult/holdout/holdout_confusion.png`, `runs/adult/holdout/holdout_predictions.csv` (not opened), and
  `runs/adult/final_model.pkl` (not opened).
- I did not open, list, sample, grep or hash anything in the hold-out directory. Only `dsguard evaluate` read it.

## Checks run
1. **Preconditions**, checked in the skill's order. All passed.
   - `06_critic_gate.md` exists and its decision is `go`.
   - `model_selection.json` exists, with `chosen_model = hist_gb`, `threshold = 0.34` and `primary_metric = roc_auc`.
     I did not edit it.
   - `ledger.jsonl` before the run had 4 events (`lock`, `probe`, `eda`, `select`) and no `evaluate*` event.
2. `.venv/Scripts/python -m dsguard evaluate --dataset adult` ran **exactly once**, with no `--reopen-reason`. It
   completed without error and printed `chosen_model = hist_gb`, `threshold = 0.34`, `cv_vs_holdout` =
   {`cv_mean` 0.8935, `holdout` 0.8953, `gap` 0.0018} and `n_test = 9758`.
   - dsguard's own checks passed: the test SHA-256 matched the lock, `model_selection.json` matched the `select`
     event, `decisions.yaml` matched `decisions_sha256`, and there was no prior evaluate.
3. **Ledger after the run**: one new event, `evaluate` at 2026-12-11T04:42:55, with
   - `test_sha256 = 97303182…2b35`, the same as the `lock` event;
   - `selection_sha256 = c7d160df…ce3e`, the same as the `select` event;
   - `chosen = hist_gb`, `holdout_score = 0.8953`.
   - There is no `evaluate_reopened` event.
4. Looked at both figures: `holdout_curves.png` (ROC, PR, calibration) and `holdout_confusion.png`.

## Findings

### Headline (`holdout_results.json`, n_test = 9758, threshold = 0.34)
| metric | hist_gb (chosen) | 95 % bootstrap CI | logreg (reference) | dummy_prior (reference) |
|---|---|---|---|---|
| **roc_auc (primary)** | **0.8953** | **[0.8882, 0.902]** | 0.8857 [0.8779, 0.8924] | 0.5 |
| average_precision | 0.7217 | [0.7007, 0.7408] | 0.6958 [0.6747, 0.7167] | 0.2394 |
| brier_score | 0.1083 | [0.1044, 0.1124] | 0.1127 | 0.1821 |
| log_loss | 0.3377 | [0.3267, 0.3492] | 0.3511 | 0.5504 |
| recall @0.34 | 0.759 | [0.742, 0.7773] | 0.7243 | 0.0 |
| precision @0.34 | 0.6014 | [0.584, 0.6176] | 0.6067 | 0.0 |
| f1 @0.34 | 0.6711 | [0.6559, 0.6855] | 0.6603 | 0.0 |
| balanced_accuracy @0.34 | 0.8003 | [0.7908, 0.8101] | 0.7883 | 0.5 |
| accuracy @0.34 | 0.8219 | [0.8142, 0.8294] | 0.8216 | 0.7606 |

- Keys: `metrics.<model>.<metric>` and `ci95.<model>.<metric>`.
- Accuracy is not the headline. The positive rate is about 1 in 4, and the dummy already scores 0.7606.
- The threshold-dependent rows use the threshold tuned for hist_gb (0.34). logreg was not tuned for 0.34, so its
  threshold-dependent figures are not a fair head-to-head comparison. Compare the two models on `roc_auc` only.
- At 0.34 (`holdout_confusion.png`): 1773 true positives, 563 false negatives, 1175 false positives and
  6247 true negatives.
  - Precision and recall at 0.34 have no CV counterpart in any artifact. `cv_summary.csv` precision and recall are
    at 0.5. The hold-out values above are the first measurement at this cut-off, not a confirmed CV figure (F4).

### Lift over baselines (paired bootstrap on roc_auc, `lift_over_baselines_on_primary`)
- **vs logreg**: mean **0.0097**, CI95 **[0.007, 0.0122]**.
  - The interval excludes 0, so under the critic's F4 condition hist_gb **is shown to beat logreg on roc_auc**
    on this hold-out.
  - The lift is small in absolute terms, and similar to the CV paired lift in note 05 (0.00845, `cv_folds.csv`).
    The claim is "consistently, slightly better ranking", not "materially better".
- **vs dummy_prior**: mean 0.3953, CI95 [0.3882, 0.402]. The model has clear predictive signal.

### CV vs hold-out gap (`cv_vs_holdout`)
- `cv_mean = 0.8935`, `holdout = 0.8953`, `gap = 0.0018`.
- The CV fold SD is `cv_summary.csv: hist_gb roc_auc_std = 0.0038`, so the gap is less than one fold SD. This is
  well inside the normal range of about 3 fold SDs.
- The hold-out is slightly better than CV, but by too little to be a warning sign. The lock manifest positive rates
  match (0.2394 on both sides, note 06), so no shift between train and test is visible.
- The probabilistic metrics agree:
  - Brier: hold-out 0.1083 vs CV `neg_brier_score_mean = -0.10941`.
  - Log-loss: hold-out 0.3377 vs CV `neg_log_loss_mean = -0.34019`.

### Calibration (`holdout_curves.png`, right panel; `brier_score`, `log_loss`)
- On the hold-out, the 10-quantile reliability curve lies close to the diagonal across the whole range.
- In the top bin, the observed rate is slightly above the mean predicted probability, so the highest scores are
  slightly under-confident.
- Brier is 0.1083, against 0.1821 for the prior-only model.
- The probabilities are usable as population-level probability estimates without recalibration. The per-bin values
  are only in the figure, not in a JSON key, so this is a visual reading.
- Calibration was not checked within slices. With the base-rate differences below, it may not hold within each
  group.

### Slices (F3; `slices.sex`, `slices.race`; one global threshold of 0.34; `sex` and `race` are not model inputs)
| group | n | positive_rate | predicted_positive_rate | recall | false_positive_rate | roc_auc |
|---|---|---|---|---|---|---|
| sex = Female | 3208 | 0.1094 | 0.1166 | 0.6467 | 0.0515 | 0.9253 |
| sex = Male | 6550 | 0.3031 | 0.393 | 0.7788 | 0.2252 | 0.8688 |
| race = White | 8284 | 0.2536 | 0.3242 | 0.7668 | 0.1739 | 0.8913 |
| race = Black | 999 | 0.1311 | 0.1431 | 0.6718 | 0.0634 | 0.9092 |
| race = Asian-Pac-Islander | 295 | 0.2847 | 0.2983 | 0.75 | 0.1185 | 0.8937 |
| race = Amer-Indian-Eskimo | 98 | 0.0918 | 0.2449 | 0.7778 | 0.191 | 0.8752 |
| race = Other | 82 | 0.1341 | 0.0854 | 0.3636 | 0.0423 | 0.9091 |

- **Sex is the largest and best-supported gap**, with n = 3208 Female and n = 6550 Male.
  - Men have higher recall (0.7788 vs 0.6467) and a much higher false-positive rate (0.2252 vs 0.0515).
  - For men, the predicted-positive rate (0.393) is above their true positive rate (0.3031). For women the two
    rates are close (0.1166 vs 0.1094).
  - So at the single global threshold, the model makes many more false ">50K" calls for men, and misses a larger
    share of the women who do earn >50K. Error rates are not equal between the sexes (equalized odds is not met).
  - This is consistent with the risk named in note 04 and F3: `relationship` (`leakage_report.json:
    single_feature_auc = 0.7803`) and `marital-status` proxy `sex`. Leaving `sex` out of the inputs did not give
    equal error rates.
- **Ranking quality (roc_auc) differs too**: 0.9253 for Female and 0.8688 for Male.
  - Within-group AUC does not show the model is "fairer" for women. It shows that ranking inside the female group is
    easier. It says nothing about whether the shared threshold fits both groups.
- **Race**:
  - White (n = 8284) and Black (n = 999) are the two groups large enough to read.
    - Black has lower recall (0.6718 vs 0.7668) and a lower FPR (0.0634 vs 0.1739) than White.
    - The pattern mirrors the sex slice and follows the lower base rate (0.1311 vs 0.2536).
  - Amer-Indian-Eskimo (n = 98) has a high FPR (0.191) against a low positive rate (0.0918).
  - "Other" (n = 82) has the lowest recall (0.3636).
  - These two groups have fewer than 100 rows each and very few positives. Their figures have **no CI in the
    artifact** and could easily be noise. They are flags to investigate, not findings.
  - roc_auc across race groups ranges from 0.8752 (Amer-Indian-Eskimo) to 0.9092 (Black).

### What this model is fit for, and what it is not
hist_gb ranks Adult census records by the probability of income >50K with hold-out roc_auc 0.8953
[0.8882, 0.902], and its probabilities are well calibrated overall. That makes it fit for aggregate analysis,
research and teaching use on this census population: ranking, population-level estimates, and comparing feature
pipelines.

The result **excludes `capital-gain`, `capital-loss` and `fnlwgt` by design** (F2, `decisions.yaml: drop_columns`).
It is therefore **not comparable with published Adult benchmarks**, which usually include the capital columns.

It should **not** be used to make or support individual decisions about people (credit, hiring, eligibility,
pricing). At the single 0.34 threshold, its false-positive rate for men (0.2252) is far above that for women
(0.0515), and its recall differs by sex (0.7788 vs 0.6467). Error rates for small race groups are unmeasured with
any confidence. The threshold was tuned for F1, a proxy that has no cost matrix behind it.

## Decision
**proceed-with-risk**: the hold-out number is trustworthy. It came from one opening, the hashes chain, the gap to CV
is 0.0018, and the lift over logreg has a CI of [0.007, 0.0122] that excludes 0. But the model has a large,
well-supported error-rate gap by sex at its operating threshold (FPR 0.2252 vs 0.0515). That gap must travel with
the result and limits the uses it is fit for.

## Handoff
- **Critic, gate 2 (audit)**:
  - The ledger has exactly one `evaluate` (04:42:55), after the single `select`.
  - `selection_sha256` is unchanged (`c7d160df…ce3e`) and `test_sha256` matches the lock. There is no
    `evaluate_reopened`.
  - `final_model.pkl` exists. I did not inspect it; confirm it is a single Pipeline as note 06 asks.
  - My note avoided writing the hold-out folder path, so no new adult hook-log entries are expected from this stage.
- **Orchestrator / REPORT.md**:
  - Lead with roc_auc 0.8953 [0.8882, 0.902], not accuracy.
  - Include the F2 sentence: capital columns and `fnlwgt` were excluded, so the result is not comparable with
    published benchmarks.
  - Include the sex slice table and the "not for individual decisions" statement.
  - State the lift over logreg as small but with a CI that excludes 0 ([0.007, 0.0122]).
- No threshold, feature or model change is allowed after this point. Fixes for the sex gap go to a new run with a
  new hold-out (see Limits).

## Limits
- **Slice metrics have no confidence intervals** (`_slices` reports point estimates only).
  - The race groups with n = 98 and n = 82 hold very few positives, so their recall and FPR are unreliable.
  - Even the sex gap is stated without a CI, although n = 3208 and n = 6550 make it unlikely to be noise.
- Calibration is judged from the figure and the global Brier and log-loss only. No per-bin values exist in an
  artifact, and there is no per-slice calibration.
- Intersectional slices (sex × race) and slices by proxy features (`relationship`, `marital-status`) were not
  computed.
- The comparison with logreg on threshold-dependent metrics is not like-for-like, because 0.34 was tuned for hist_gb.
- The CV-vs-hold-out gap uses the rounded `cv_mean = 0.8935` from `model_selection.json: cv_means`.
  `cv_summary.csv` gives 0.89346. The difference does not change the conclusion.
- Group bleed (related household members on both sides of the split) cannot be measured
  (`group_columns: []`, note 06).
- Ideas for a **new** run with a new hold-out, not to be applied here:
  - pre-register a cost matrix or group-aware threshold policy;
  - add bootstrap CIs for slice metrics;
  - pre-register whether the capital columns are allowed;
  - measure the cost of the `sex`/`race` exclusion.
