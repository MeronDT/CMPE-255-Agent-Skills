# 01 Data steward: adult (stages 0 problem framing + 1 hold-out lock)

## Inputs
- `configs/adult.yaml` (dataset contract: target `class`, positive label `>50K`, task `binary_classification`,
  decision_time text, `test_size: 0.2`, `seed: 255`, `group_columns: []`, `slice_columns: [sex, race]`,
  source OpenML id 1590).
- The raw CSV named by the config's `raw_path`: header row only (15 columns), read with a 1-line limit.
  No values were read or profiled before the lock.
- `runs/adult/holdout_manifest.json` and `runs/adult/ledger.jsonl` (produced by the lock).
- `.claude/skills/README.md` (note contract), skills `ds-problem-framing`, `ds-holdout-lock`.

## Checks run
- Stage 0: read the config and the header row only. No statistics computed on any rows.
- Stage 1: `.venv/Scripts/python -m dsguard lock --dataset adult`, run once. It printed
  `n_train = 39032`, `n_test = 9758`, `test_sha256 = 9730318242956079fccbf598241698e32900edc548f45d25b0f6ed5686ac2b35`.
- Read `holdout_manifest.json` (keys cited below) and `ledger.jsonl` (one `lock` event,
  `forced_new_split: false`).

## Findings

### Problem framing (written before the lock)
- **Unit**: one row = one adult census respondent (1994 US Current Population Survey extract, OpenML 1590).
- **Target**: `class`, binary. **Positive class**: `>50K` (yearly income above $50K). The contract gives
  no base rate; the manifest gives it (see Hold-out lock).
- **Decision time** (config `decision_time`): the moment we hold a person's census answers about
  themselves, before their yearly income is known. A column is legal only if a respondent could
  report it without knowing (or reporting) their total income.
- **Who acts on it and how**: a realistic use is a survey agency imputing an income bracket for
  non-respondents, or a program prioritising outreach/eligibility screening. Errors fall on
  individuals, so subgroup behaviour matters.
- **Primary metric (fixed before the lock, modeler copies unchanged)**: `roc_auc`, because no operating
  threshold is fixed. Pre-registered rule: if the manifest's `positive_rate_train` were below 0.20 the
  primary metric would be `average_precision`. Resolved: `holdout_manifest.json: positive_rate_train = 0.2394`
  is above 0.20, so **primary metric = `roc_auc`**. Secondary (report only): `average_precision`.
- **Slices** (config `slice_columns`): `sex`, `race`. Both are protected attributes; an income model
  used for eligibility could disadvantage these groups, so the evaluator must report per-slice metrics.
  Small race categories will have wide uncertainty.
- **Stop conditions**: (a) the target turns out not to be defined at decision time; (b) the only strong
  predictors are components of the income itself (`capital-gain`, `capital-loss`) or values assigned
  after the survey (`fnlwgt`), and the model collapses without them; (c) the hold-out cannot be locked cleanly.

### Column table (hypotheses for the leakage adversary, not verdicts)

| Column | Class (known / after-outcome / identifier / unclear) | Why |
|---|---|---|
| age | known | Self-reported demographic, fixed before income is measured. |
| workclass | known | Self-reported employer type. |
| fnlwgt | unclear | Not a respondent answer: a sampling weight the Census Bureau assigns after collection (post-stratification). Not about the person's income, but not "known from their answers" either. Probe it; likely drop or use as a weight, not a feature. |
| education | known | Self-reported highest education. |
| education-num | known | Numeric encoding of `education`; redundant duplicate, not a leak. |
| marital-status | known | Self-reported. |
| occupation | known | Self-reported. |
| relationship | known | Self-reported household role; overlaps with `sex` and `marital-status` (proxy for a protected attribute). |
| race | known | Self-reported; protected slice column. |
| sex | known | Self-reported; protected slice column. |
| capital-gain | unclear | A census answer, so formally legal under the contract, but it is a component of the same-year income the target summarises. Large values may nearly define `>50K`. Adversary must test it as a possible target component. |
| capital-loss | unclear | Same reasoning as `capital-gain`: a same-year income component reported together with the outcome. |
| hours-per-week | known | Self-reported usual hours; legal, though jointly determined with income. |
| native-country | known | Self-reported. |
| class | target | Outcome (`>50K` / `<=50K`). |

No identifier column is present in the header. `group_columns` is empty in the contract; there is
no household or family id, so related rows (same household) cannot be detected.

### Hold-out lock
All values from `runs/adult/holdout_manifest.json`:
- `n_raw_rows = 48842`, `n_exact_duplicates_dropped = 52`, `n_train = 39032`, `n_test = 9758`
  (39032 + 9758 + 52 = 48842, consistent). `test_size = 0.2`, `seed = 255`, `stratified_on = "class"`.
- Stratification worked: `positive_rate_train = 0.2394`, `positive_rate_test = 0.2394` (difference 0, under the 1-point limit).
- `test_rows_with_feature_twin_in_train = 2`, i.e. 2 / 9758 = 0.02 % of test rows, far below the 1 % threshold;
  no material optimism from cross-split twins.
- `group_overlap_fraction = {}`: no group columns configured, so nothing to measure (see Limits).
- `relocked = false`, `forced_new_split = false`; `ledger.jsonl` has exactly one `lock` event with the same
  `test_sha256 = 9730318242956079fccbf598241698e32900edc548f45d25b0f6ed5686ac2b35`.
- `raw_sha256 = d273d956c28eba72241f69dcbb78e37e93862248503a1873fb44b9fc2a6ae00b`,
  `train_sha256 = c96216181186484c9bd976b63bc9ddddf4dd73a221555f96ceb277db62319a7a`.

### Process note for the critic
- One Write of this note was blocked by the holdout guard hook and logged to
  `runs/holdout_access_attempts.log` ("raw data files still contain the test rows"). Cause: the note's
  text contained the literal raw-data directory path, which the hook string-matches in any tool payload.
  No data was read; the note was rewritten to refer to the file by config key. This is a false positive.
- The orchestrator directed the note path `01_data-steward.md`; the agent brief and skill text say
  `01_data_steward.md`. This note is at `runs/adult/agent_notes/01_data-steward.md`.

## Decision
**go**: target, positive class and decision time are defined in the contract, and the lock is clean
(equal class rates 0.2394 / 0.2394, 52 duplicates removed, 2 feature twins = 0.02 % of test, no forced re-split).

## Handoff
- **Leakage adversary**: probe `capital-gain`, `capital-loss` (same-year income components) and `fnlwgt`
  (post-collection sampling weight) first; all three are marked `unclear`. Also confirm `education-num`
  is a 1:1 recode of `education` and `relationship` acts as a `sex` proxy.
- **EDA / feature engineer**: work only from `runs/adult/train.csv` (39032 rows). Missing values in this
  dataset may be encoded as `?` strings rather than NaN; check on train only.
- **Modeler / evaluator**: primary metric is `roc_auc` (fixed above, do not change); report
  `average_precision` as secondary and per-slice metrics for `sex` and `race`.
- Do not re-run `dsguard lock`.

## Limits
- No household/family identifier exists, so related respondents (same household) may straddle the
  split; `group_overlap_fraction` could not measure this. Deployment predicts for new people, so a
  random split is acceptable, but any feature that aggregates the target by a household-like key must not be built.
- Column classifications are from names and OpenML documentation only; no values were inspected
  (by design). Dtypes were not inspected before the lock.
- `fnlwgt` semantics and whether capital fields are reported in the same reference year as income are
  based on general knowledge of the Census extract, not on documentation shipped in this repo.
- The 1994 data limits external validity for any present-day use; base rate 0.2394 reflects that population.
