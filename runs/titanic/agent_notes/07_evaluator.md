# 07 Evaluator: titanic

## 1. Inputs
- Notes: `runs/titanic/agent_notes/05_modeler.md` (chosen model and CV results), `runs/titanic/agent_notes/06_critic_gate.md`
  (gate-1 decision `proceed-with-risk`, risks R1-R3, and the condition on EDA figure readings)
- Pre-evaluation artifacts: `runs/titanic/model_selection.json`, `runs/titanic/ledger.jsonl`
- Skill and contract: `.claude/skills/ds-honest-holdout-eval/SKILL.md`, `.claude/skills/README.md`,
  `.claude/skills/ds-reward-hacking-audit/SKILL.md` (gate-1 section, line 33), `.claude/commands/ds-team.md` (lines 30-37)
- Outputs of `dsguard evaluate`: `runs/titanic/holdout_results.json`, `runs/titanic/holdout/holdout_curves.png`,
  `runs/titanic/holdout/holdout_confusion.png`, `runs/titanic/ledger.jsonl` line 5. I confirmed that `runs/titanic/holdout/holdout_predictions.csv` and
  `runs/titanic/final_model.pkl` exist but did not open them.
- `runs/titanic/sealed/` was not opened, listed or hashed by me. Only `dsguard evaluate` read it.

## 2. Checks run
- **Preconditions**, checked before evaluation:
  1. Gate 1: `06_critic_gate.md` decision = `proceed-with-risk`. The evaluator skill's precondition text says `go`. However, the critic skill
     (`ds-reward-hacking-audit/SKILL.md` line 33: "`proceed-with-risk` also lets it proceed") and `ds-team.md` line 30 (gate passes on
     "`go` or `proceed-with-risk`") both let the run continue. The critic also wrote "The evaluator may open the hold-out". I treated the
     precondition as met and the final verdict as capped. See Limits for the wording mismatch.
  2. `model_selection.json` exists: `chosen_model = "logreg"`, `threshold = 0.5`, `threshold_source = "fixed default"`,
     `primary_metric = "roc_auc"`. I did not edit it.
  3. Before the run, `ledger.jsonl` had 4 events (lock, probe, eda, select) and no `evaluate` event.
- **Command, run exactly once**: `.venv/Scripts/python -m dsguard evaluate --dataset titanic`. It printed `chosen_model = "logreg"`,
  `threshold = 0.5`, `cv_vs_holdout = {cv_mean 0.8615, holdout 0.8026, gap -0.0589}`, `n_test = 262`. I did not use `--reopen-reason`.
- **Ledger after the run**: line 5 has `stage = "evaluate"`, `test_sha256 = 72403aab...d7056` (equal to the line-1 lock hash),
  `selection_sha256 = 529e0718...0cc48` (equal to the line-4 select hash), `chosen = "logreg"`, `holdout_score = 0.8026`. It is the only `evaluate` event.
- **Figures opened**: `holdout_curves.png` (ROC, PR, calibration with 10 quantile bins) and `holdout_confusion.png`.
  The confusion matrix at 0.50 shows TN 135, FP 27, FN 27, TP 73. That agrees with `holdout_results.json: precision = 0.73`, `recall = 0.73`, `accuracy = 0.7939`
  (73/100, 73/100, 208/262 are my arithmetic).

## 3. Findings
All values come from `runs/titanic/holdout_results.json` unless another file is named. Differences and ratios are my arithmetic on those values.

### Primary metric
- **Hold-out ROC-AUC = 0.8026, 95 % bootstrap CI [0.7373, 0.8586]** (`metrics.chosen.roc_auc`, `ci95.chosen.roc_auc`), n_test = 262.

### Full metric table (chosen = logreg, threshold 0.5)

| metric | hold-out | 95 % CI | dummy_prior (reference) | CV mean, logreg (`cv_summary.csv` / `model_selection.json: cv_means`) |
|---|---|---|---|---|
| roc_auc (primary) | 0.8026 | [0.7373, 0.8586] | 0.5 | 0.86151 |
| average_precision | 0.7913 | [0.7155, 0.8524] | 0.3817 | 0.83324 |
| brier_score (lower is better) | 0.1587 | [0.1305, 0.1885] | 0.236 | 0.13728 (from `neg_brier_score`) |
| log_loss (lower is better) | 0.5107 | [0.4313, 0.5994] | 0.6649 | 0.43595 (from `neg_log_loss`) |
| balanced_accuracy | 0.7817 | [0.7262, 0.829] | 0.5 | 0.79235 |
| accuracy | 0.7939 | [0.7405, 0.8397] | 0.6183 | 0.8071 |
| precision | 0.73 | [0.6379, 0.81] | 0.0 | 0.75674 |
| recall | 0.73 | [0.6372, 0.8125] | 0.0 | 0.72996 |
| f1 | 0.73 | [0.6559, 0.7917] | 0.0 | 0.74245 |

Accuracy is not the headline. The always-"died" rule already scores 0.6183 (`metrics.dummy_prior.accuracy`).

### Lift over baselines (paired bootstrap, primary metric)
- **Over `dummy_prior`: +0.3019, CI [0.2373, 0.3586]** (`lift_over_baselines_on_primary.dummy_prior`). This is clearly above 0, so the model
  ranks far better than the prior.
- **Over `logreg`: 0.0, CI [0.0, 0.0]** (`lift_over_baselines_on_primary.logreg`). This is trivially zero because the chosen model *is* logreg, so it carries no information.
- `random_forest` and `hist_gb` were not scored on the hold-out (they are absent from `metrics`). In line with R3, **this run gives no evidence that
  logreg beats random_forest**: their CV gap was 0.0082 (`06_critic_gate.md`), and the hold-out does not compare them. Likewise, **the engineered
  features are not proven**: the ablation +0.0100 (`model_selection.json: ablation_engineered_features`) has no SE, and the hold-out does not test it.

### CV vs hold-out gap
- `cv_vs_holdout`: CV mean 0.8615, hold-out 0.8026, **gap = -0.0589**.
- Against the logreg CV fold std 0.02865 (`cv_summary.csv`), the gap is about **2.1 fold-SDs**. That is inside the skill's "about 3 fold-SDs is normal"
  band, so it is not by itself a sign of a broken pipeline.
- The direction is the reassuring one for leakage: the hold-out is *worse* than CV, not better. A hidden leak (for example via R1) would be
  expected to keep the hold-out near or above CV.
- It is still a real warning about the CV estimate. **The upper end of the hold-out CI (0.8586) is below the CV mean (0.8615).** So either the CV
  number was optimistic for this population, or this 262-row split is a hard draw. The hold-out cannot tell these apart. Both explanations fit the
  carried risks: R3 (repeated-fold SE 0.0074 understates uncertainty) and R2 (relatives on different tickets may have made CV folds easier). I did
  not measure either. The CV number 0.8615 should **not** be quoted as the model's expected performance. The hold-out 0.8026 [0.7373, 0.8586] is the number to quote.
- The other metrics move the same way. Average precision drops from 0.83324 (CV) to 0.7913. Brier rises from 0.13728 to 0.1587, and log loss rises from 0.43595
  to 0.5107. Recall at 0.5 is unchanged (0.72996 CV, 0.73 hold-out), and precision falls (0.75674 CV, 0.73 hold-out).

### Calibration
- Brier 0.1587 [0.1305, 0.1885] vs `dummy_prior` 0.236, and log loss 0.5107 [0.4313, 0.5994] vs 0.6649. The probabilities carry real information.
- The calibration panel of `holdout_curves.png` (10 quantile bins, about 26 rows each: 262/10) is **not monotone at the low end**. Read qualitatively
  from the figure (not measured values): the lowest-probability bins show observed survival *above* their predicted probability, the next bins
  fall *below* it, and the middle-upper bins sit somewhat below the diagonal before the top bins come back near it. With about 26 rows per bin,
  much of this is noise. Still, the probabilities are **usable for coarse ranking and rough risk bands, not as precise individual
  probabilities**, especially below about 0.3. The rise in log loss over CV (0.43595 to 0.5107) points the same way.

### Slices (`slices`), threshold 0.5
| slice | n | positive_rate | predicted_positive_rate | recall | false_positive_rate | roc_auc (within slice) |
|---|---|---|---|---|---|---|
| sex = female | 88 | 0.7159 | 0.9659 | 1.0 | 0.88 | 0.7829 |
| sex = male | 174 | 0.2126 | 0.0862 | 0.2703 | 0.0365 | 0.5919 |
| pclass = 1 | 60 | 0.5667 | 0.55 | 0.8529 | 0.1538 | 0.9118 |
| pclass = 2 | 52 | 0.4231 | 0.5 | 0.9545 | 0.1667 | 0.8561 |
| pclass = 3 | 150 | 0.2933 | 0.2733 | 0.5227 | 0.1698 | 0.6714 |

- **The biggest gap is by sex.** False-positive rate is female 0.88 vs male 0.0365 (gap 0.8435), and recall is female 1.0 vs male 0.2703 (gap 0.7297).
  At 0.5 the model predicts survival for almost every woman (`predicted_positive_rate = 0.9659`) and for few men (0.0862). The cells are small: about 25
  female non-survivors (88 x (1 - 0.7159)) and about 37 male survivors (174 x 0.2126), so a single FP rate or recall here rests on a few dozen people.
- **Within each sex, ranking is weak**: within-slice ROC-AUC is female 0.7829 and **male 0.5919, close to chance**. Much of the overall 0.8026 comes from
  separating the sexes, not from ranking people within a sex. Identifying the male survivors is where the model mostly fails.
- **By class**: third class has the lowest within-slice ROC-AUC (0.6714 vs 0.9118 first class, 0.8561 second class) and the lowest recall (0.5227 vs
  0.9545 second class, gap 0.4318; n = 150). Third class is also the largest slice. False-positive rates are similar across classes (0.1538 to 0.1698).
- I did not run intersectional slices (sex x pclass). dsguard does not produce them, and I will not compute metrics outside dsguard.

### Fitness for use
This model is a reasonable **population-level, descriptive ranking** of who survived the Titanic sinking. It is about 0.30 AUC above the prior
(lift CI [0.2373, 0.3586]) and its probabilities are informative in aggregate (Brier 0.1587 vs 0.236). It suits teaching and for showing
which boarding-time factors (sex, class) went with survival. It is **not** suitable for decisions about individuals or for any use that needs
fair error rates across groups. At 0.5 it behaves almost like a sex rule (female FPR 0.88, male recall 0.2703), and it hardly ranks men
(within-male AUC 0.5919) or third-class passengers well (0.6714). Its low-range probabilities are not reliably calibrated. Its performance should
be stated as 0.8026 [0.7373, 0.8586], not the CV 0.8615. It also still sees an age-missing indicator (R1) whose effect no artifact isolates.

## 4. Decision
**proceed-with-risk**: the single, hash-verified hold-out evaluation is clean, and the result (ROC-AUC 0.8026 [0.7373, 0.8586], 2.1 fold-SDs below CV)
is plausible and not suspicious of leakage. The carried gate-1 risks R1-R3 cannot be removed in this run and cap the verdict, and the large sex slice gap
limits what the model may be used for.

## 5. Handoff
- **Gate-2 critic (`dsguard audit`)**:
  - `ledger.jsonl` has exactly one `evaluate` event (line 5, 05:01:25), with `test_sha256` equal to the lock and `selection_sha256` equal to the select. No `--reopen-reason` was used.
  - I made no edits to `decisions.yaml` or `model_selection.json`. Please confirm the hash `9250d8e6...e9bef` still matches.
  - I opened only the two PNGs and `holdout_results.json`. I did not open `holdout_predictions.csv` or `final_model.pkl`.
  - Carry R1-R3 into the final verdict. Check that no note or report claims logreg > random_forest or that the engineered features are proven.
- **Orchestrator / REPORT.md**:
  - Headline: `roc_auc` 0.8026, CI [0.7373, 0.8586], n = 262. Do not use the CV 0.8615 as the expected performance.
  - Include the sex slice gap (FPR 0.88 vs 0.0365; recall 1.0 vs 0.2703) and the weak within-male ranking (0.5919).
  - Do not use EDA figure-read densities as measured values.
- **Next run (new hold-out only, nothing in this run changes)**:
  - Consider a family or surname grouping key (R2, human config change).
  - Consider a configurable `add_indicator` (R1, human code change).
  - Consider an explicit sex x pclass interaction or a tuned tree model, to target the weak within-male and third-class ranking. That is a hypothesis
    from this hold-out, so it must be tested on a fresh split.

## 6. Limits
- **No re-tuning**: I changed no threshold, feature or model after the hold-out. The threshold 0.5 is the pre-registered default and is not optimal per slice.
- **No uncertainty from slices**: `holdout_results.json` reports no CIs for slices. With about 25 female non-survivors and about 37 male survivors, the slice rates are noisy.
- **Unknown cause of the CV gap**: I cannot tell whether the -0.0589 gap comes from CV optimism (R2, R3), the split draw, or both. No artifact separates them.
- **R1 unmeasured**: the contribution of the age-missing indicator to the hold-out score is still unknown. No artifact isolates it.
- **Calibration read from a figure**: my calibration reading is qualitative, from a 10-bin plot with about 26 rows per bin. dsguard produced no per-bin
  numbers, and I quote none.
- **No intersectional slices**: sex x pclass is not available.
- **Process wording mismatch, for a human**: `ds-honest-holdout-eval/SKILL.md` precondition 1 requires gate decision `go`, but
  `ds-reward-hacking-audit/SKILL.md` line 33 and `ds-team.md` line 30 allow `proceed-with-risk` to proceed. I followed the latter. The evaluator skill
  text should be updated to say "`go` or `proceed-with-risk`" so the rules agree.
