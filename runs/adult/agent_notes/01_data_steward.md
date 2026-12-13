# 01 Data steward: problem framing and hold-out lock (adult)

## 1. Inputs
- `configs/adult.yaml` (target `class`, positive label `>50K`, decision time, `test_size: 0.2`, `seed: 255`, `group_columns: []`, `slice_columns: [sex, race]`)
- `data/raw/adult.csv`: **header row only** (15 column names). No values were read or profiled before the lock.
- `runs/adult/holdout_manifest.json` and `runs/adult/ledger.jsonl` (produced by `dsguard lock`)
- `.claude/skills/README.md`, `.claude/skills/ds-problem-framing/SKILL.md`, `.claude/skills/ds-holdout-lock/SKILL.md`, `CLAUDE.md`

## 2. Checks run
- Read `configs/adult.yaml` and the CSV header line.
- `.venv/Scripts/python -m dsguard lock --dataset adult`. It printed `n_train = 39032`, `n_test = 9758`,
  `test_sha256 = 9730318242956079fccbf598241698e32900edc548f45d25b0f6ed5686ac2b35`.
- Read `runs/adult/holdout_manifest.json`. Key values are under Hold-out lock below.
- Read `runs/adult/ledger.jsonl`. There is one `lock` event with `forced_new_split: false`.

## 3. Findings

### Problem framing (stage 0)
- **Unit of prediction:** one row is one census respondent (an adult person in the 1994 US Current Population Survey extract, OpenML id 1590).
- **Target and positive class:** `class`. The positive class is `>50K`, meaning yearly income above $50K. Base rate: the config does not give one. After the lock the train rate is `holdout_manifest.json: positive_rate_train = 0.2394`.
- **Decision time:** this comes from `configs/adult.yaml: decision_time`. The prediction is made from the person's own census answers about themselves (demographics, education, work, household role), and nothing else. Any column that is not a self-reported answer, or that is part of the income being predicted, is suspect.
- **Who acts and how (hypothetical real use):** a survey or policy analyst could impute an income bracket for respondents who did not answer the income question, or could target eligibility outreach. The model's output is a ranked score, not a decision about any individual.
- **Primary metric (fixed now, the modeler copies it unchanged):** `roc_auc`. Reason: no operating threshold is fixed, and positives are not rare. The rate is 0.2394 (manifest), which is above the 20 % rule for `average_precision`. Report `average_precision` as a secondary metric only.
- **Slices:** `sex` and `race` (`configs/adult.yaml: slice_columns`). Both are protected attributes. Income models are known to show performance and calibration gaps across them, so each needs its own metric.
- **Stop conditions:** (a) the target turns out to be derived from a feature. For example, if `capital-gain` alone nearly determines `>50K` because it is part of the same-year income. (b) The only strong signal comes from non-answer columns such as `fnlwgt`. (c) The hold-out is opened or re-split before evaluation.

### Column table (hypotheses for the leakage adversary)

| Column | Class (known / after-outcome / identifier / unclear) | Why |
|---|---|---|
| age | known | Self-reported demographic. |
| workclass | known | Self-reported employer type. |
| fnlwgt | unclear | This is a Census Bureau sampling weight that is computed after collection. It is not the respondent's own answer, so it falls outside the decision-time definition. It may encode demographic strata. Recommend excluding it unless the adversary shows it is harmless. |
| education | known | Self-reported highest education. |
| education-num | known | Ordinal encoding of `education`. It is a redundant duplicate, not a leak. |
| marital-status | known | Self-reported. |
| occupation | known | Self-reported. |
| relationship | known | Self-reported household role. It overlaps with `sex` and `marital-status` (Husband/Wife), so it can act as a proxy for `sex`. |
| race | known | Self-reported. Protected attribute and slice column. |
| sex | known | Self-reported. Protected attribute and slice column. |
| capital-gain | unclear | This is a self-reported answer, but it covers the same reference year as the income target and is likely a component of total income. That makes it partly part of the outcome. The adversary should probe it. |
| capital-loss | unclear | Same reasoning as `capital-gain`. |
| hours-per-week | known | Self-reported usual hours. |
| native-country | known | Self-reported. |
| class | target | Income bracket `<=50K` / `>50K`. |

There is no identifier column in the header.

### Hold-out lock (stage 1)
- Split: `holdout_manifest.json: split_strategy = "stratified random split"`, `stratified_on = "class"`, `seed = 255`, `test_size = 0.2`, `split_group = null`.
- Rows: `n_raw_rows = 48842`. `n_exact_duplicates_dropped = 52`, leaving `n_train = 39032` and `n_test = 9758` (39032 + 9758 = 48790 = 48842 − 52).
- Class balance: `positive_rate_train = 0.2394`, `positive_rate_test = 0.2394`. The difference is 0.0 points, under the 1-point limit, so stratification worked.
- Feature twins: `test_rows_with_feature_twin_in_train = 2`, which is 2 / 9758 ≈ 0.02 % of test rows. That is far below the 1 % threshold, so twin rows will not noticeably inflate the hold-out score.
- Group overlap: `group_overlap_fraction = {}`, because `group_columns: []` in the config. Adult has no family, household or user key, so a random split fits the framing (predicting for new, independent respondents).
- Integrity: `test_sha256 = 9730318242956079fccbf598241698e32900edc548f45d25b0f6ed5686ac2b35`, `relocked = false`, `forced_new_split = false`. The ledger has a single `lock` event.

## 4. Decision
**go**. The target, positive class and decision time are all defined. The stratified hold-out is locked with matched class rates (0.2394 / 0.2394), and twin and group contamination are negligible.

## 5. Handoff
- **Leakage adversary:** probe `capital-gain` and `capital-loss`, which may be part of the same-year income target, and `fnlwgt`, which is not a respondent answer. Also check that `education-num` is a 1:1 duplicate of `education`, and that `relationship` acts as a proxy for `sex`.
- **All later stages:** work only from `runs/adult/train.csv`. The primary metric is `roc_auc`, with `average_precision` secondary. Slice by `sex` and `race`.
- **Feature engineer:** no group aggregates are needed because no groups are defined. 52 exact duplicates were already dropped before the split.
- Do not touch `runs/adult/sealed/`. Do not re-lock.

## 6. Limits
- Column classes come from names and general knowledge of the UCI/OpenML Adult documentation only. No values were inspected, so the `unclear` labels are untested hypotheses.
- I could not confirm from the config whether `>50K` income includes capital gains. The leakage probe must settle this.
- The labels date from 1994. Any modern use would face concept drift, and this stage cannot measure it.
- I have not checked missing-value markers (for example `?` in workclass, occupation and native-country). That belongs to train-only EDA.
