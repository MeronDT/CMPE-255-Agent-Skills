# 02 Leakage adversary: adult (stage 2)

## Inputs
- `configs/adult.yaml`: target `class`, positive label `>50K`, `decision_time` = "From a person's census
  answers about themselves, predict whether yearly income is above $50K.", `group_columns: []`.
- `runs/adult/agent_notes/01_data_steward.md` (authoritative framing note and column table). The orphan
  `01_data-steward.md` was ignored as instructed.
- `runs/adult/holdout_manifest.json` (through the steward note and the probe's `split_findings`).
- `runs/adult/leakage_report.json` (produced by this stage).
- `dsguard/leakage.py` (read only, to learn what the probe can and cannot detect).
- `runs/adult/train.csv` (training rows only, for one ad-hoc check, see below). Nothing in the hold-out
  directory was opened, listed by content, or hashed.

## Checks run
1. `.venv/Scripts/python -m dsguard probe --dataset adult`: printed `decision = go`, `must_drop = []`,
   `needs_judgment = []`.
   - `leakage_report.json: rows_probed = 39032`, `probed_on = "train only"`, `thresholds.stop_auc = 0.9`,
     `thresholds.review_auc = 0.8`.
   - The highest single-feature AUCs are `relationship = 0.7803`, `marital-status = 0.7709`, `occupation = 0.729`,
     `education = 0.7148`, `education-num = 0.7094` and `age = 0.7003`. None reaches the 0.80 review threshold.
   - `redundant_pairs = [["education", "education-num"]]`.
   - `split_findings` reports 52 exact duplicates removed before the split and 2 test rows with a feature twin in train.
2. I read the probe source to find what it does not cover:
   - The pure-category check runs only for non-numeric columns (`leakage.py`, `if not numeric and not identifier`).
   - The identifier-like check is also non-numeric only (`identifier = (not numeric) and ...`).
   - Numeric columns are scored by a depth-3 tree AUC alone. A column that is zero for most rows but
     decisive when non-zero can therefore score low and pass.
3. Ad-hoc train-only check, written by this agent and not a dsguard artifact:
   `pandas` on `runs/adult/train.csv`, giving the positive rate of `class` within high thresholds of
   `capital-gain` and `capital-loss`, plus a `relationship` x `sex` crosstab. The resulting numbers are not
   quoted here because no dsguard artifact produced them. The qualitative result is in Findings, and the
   EDA stage should confirm it with `dsguard eda`.

## Findings
- **The probe flags nothing (`leakage_report.json: must_drop = []`, `needs_judgment = []`, every column has
  `severity = "ok"`).** That is not enough to clear the data, because of the blind spots in check 2. I judged
  every column against the decision time anyway, starting with the three the steward marked `unclear`.
- **`capital-gain`: target component, drop.** `leakage_report.json: capital-gain single_feature_auc = 0.6027`
  and `n_unique = 123`. The low AUC hides the problem:
  - The ad-hoc train-only check (check 3) found a high value range, including the top-coded maximum, whose
    rows are almost all `>50K`. If the column were categorical, the probe's pure-category rule would flag that range.
  - Causal story: capital gains are part of the same yearly income whose total defines `class`. A large gain
    pushes total income over $50K by construction. This is not a pre-outcome signal.
  - Decision-time test from the steward note: "legal only if a respondent could report it without knowing
    (or reporting) their total income". It fails. It is an answer to the same income questions that produce
    the target. In the realistic use (imputing income for non-respondents) it would be missing exactly when
    the model is needed.
- **`capital-loss`: drop, same reasoning.** `leakage_report.json: capital-loss single_feature_auc = 0.5501`,
  `n_unique = 95`. It is a same-year income component from the same income section, so it is not known at
  decision time. Its non-zero values also mark investment holders, which is post-hoc income information.
- **`fnlwgt`: drop, not a respondent answer and no signal.** `leakage_report.json: fnlwgt single_feature_auc = 0.5182`
  (near chance), `n_unique = 24636` of `rows_probed = 39032`.
  - The Census Bureau assigns it after collection as a sampling weight, so a new person at decision time has none.
  - More than half its values are distinct. Tree models can use it as a quasi-identifier to memorise rows.
    The probe's identifier rule skips numeric columns, so it was not flagged.
  - It may be used as a sample weight only if the modeler justifies it. It must never be a feature.
- **`education` / `education-num`: redundant pair, keep `education-num`.** `leakage_report.json: redundant_pairs`
  contains `["education", "education-num"]` (one-to-one). The single-feature AUCs are 0.7148 and 0.7094.
  Following the rule, keep the ordered numeric column and drop the categorical duplicate. Neither is a leak.
- **`relationship`: keep, but it proxies `sex`.** `leakage_report.json: relationship single_feature_auc = 0.7803`
  is the highest of all columns but below review. The ad-hoc crosstab shows `Husband` is almost all male and
  `Wife` almost all female, so this column partly encodes the protected attribute `sex`. It is known at decision
  time (self-reported household role) and is legitimate signal, so the verdict is keep. This is a fairness
  issue, not a leak (see Handoff).
- **Missingness carries no outcome information.** `workclass missingness_auc = 0.5228`,
  `occupation missingness_auc = 0.5229` and `native-country missingness_auc = 0.5005`, all near 0.5. No
  `outcome_only_field` flag was set, so the `?`/NaN pattern is not a post-outcome recording artifact.
- **No group bleed is measurable.** `group_columns: []` and the steward reports `group_overlap_fraction = {}`.
  The probe's `split_findings` list only duplicates (52) and 2 feature twins. No name-keyword flags were set.

### Drop table (feature engineer: copy verbatim into `decisions.yaml`)

| Column | Probe evidence (cited) | Known at decision time? | Verdict (drop/derive/keep) | Reason |
|---|---|---|---|---|
| capital-gain | `leakage_report.json: single_feature_auc = 0.6027`, `severity = ok` (numeric, so the pure-range check was skipped) | No | drop | Component of the same yearly income that defines `class`. A high range is almost purely `>50K` in train (ad-hoc check). Answered in the income section, so it is unavailable whenever income is unknown. |
| capital-loss | `leakage_report.json: single_feature_auc = 0.5501`, `severity = ok` | No | drop | Same-year income component from the same income section as the target. Not a pre-outcome attribute. |
| fnlwgt | `leakage_report.json: single_feature_auc = 0.5182`, `n_unique = 24636` / `rows_probed = 39032` | No | drop | Post-collection sampling weight assigned by the Census Bureau, not a respondent answer. Near-chance signal. Quasi-identifier that trees can memorise. |
| education | `leakage_report.json: single_feature_auc = 0.7148`; `redundant_pairs` with `education-num` | Yes | drop | One-to-one duplicate of `education-num`. Keep the ordered numeric version. |
| education-num | `leakage_report.json: single_feature_auc = 0.7094` | Yes | keep | Self-reported education level, ordered numeric. |
| age | `leakage_report.json: single_feature_auc = 0.7003` | Yes | keep | Demographic fixed before income. |
| workclass | `leakage_report.json: single_feature_auc = 0.5834`, `missingness_auc = 0.5228` | Yes | keep | Self-reported employer type. Missingness is uninformative. |
| marital-status | `leakage_report.json: single_feature_auc = 0.7709` | Yes | keep | Self-reported. Plausible pre-outcome signal. |
| occupation | `leakage_report.json: single_feature_auc = 0.729`, `missingness_auc = 0.5229` | Yes | keep | Self-reported job. Legitimate signal. |
| relationship | `leakage_report.json: single_feature_auc = 0.7803` | Yes | keep | Self-reported household role. Legitimate, but a strong `sex` proxy (Husband/Wife). Fairness caveat, not a leak. |
| race | `leakage_report.json: single_feature_auc = 0.5362` | Yes | keep | Self-reported. Protected slice column. |
| sex | `leakage_report.json: single_feature_auc = 0.6187` | Yes | keep | Self-reported. Protected slice column. |
| hours-per-week | `leakage_report.json: single_feature_auc = 0.6718` | Yes | keep | Self-reported usual hours. Jointly determined with income but not computed from it. |
| native-country | `leakage_report.json: single_feature_auc = 0.526`, `missingness_auc = 0.5005` | Yes | keep | Self-reported. |

No column needs a `leakage_overrides` entry, because no probe `stop` column exists and none is being kept.

## Decision
**go**: the probe found no `stop` column (`leakage_report.json: must_drop = []`), and the drop list above is
complete. It excludes the two same-year income components, the post-collection weight and the redundant `education`.

## Handoff
- **Feature engineer**: copy the drop table verbatim into `decisions.yaml`. Drop `capital-gain`, `capital-loss`,
  `fnlwgt` and `education`.
  - Do not re-add any of them, or a derived version of the capital columns (for example a `has_capital_gain` flag
    or log gain), because they come from the income answers themselves.
  - Do not build features that summarise the target per group of any kind. There is no household key, so none is legitimate.
- **Modeler / critic**: the cross-validated score should be clearly lower than the folklore Adult benchmarks,
  which keep the capital columns. That drop is expected and is the point. If a later score jumps without
  explanation, check first whether a capital column or `fnlwgt` came back.
- **EDA analyst**: confirm with `dsguard eda` that `capital-gain` has a near-pure `>50K` high range on train,
  so the evidence for this drop is backed by an artifact rather than only by the ad-hoc check.
- **Evaluator**: `relationship` (and partly `marital-status`) proxies `sex`. Per-slice metrics for `sex` and `race`
  are required. Removing `sex` alone would not remove the sex signal.
- **Pipeline owners**: if the project owner reads the contract's "census answers about themselves" as
  allowing the capital fields, that is a framing change for the data steward, not a leakage override. It must
  be recorded in their note before anyone re-adds the columns.

## Limits
- The probe skips the pure-range and identifier checks for numeric columns (`leakage.py`). For numeric
  columns, my verdicts rest on decision-time reasoning plus an ad-hoc train-only check whose numbers are not
  a dsguard artifact.
- I cannot tell whether `hours-per-week` or `occupation` were answered with the income supplement or
  separately. Both are treated as known. `hours-per-week` is jointly determined with income (a legal feature
  that partly proxies the outcome process).
- `fnlwgt` semantics, and the claim that the capital fields come from the same income reference year as
  `class`, rely on general knowledge of the CPS extract (OpenML 1590), not on documentation in this repo.
- No household or family identifier exists, so related respondents may straddle the split and group bleed
  cannot be measured (`group_columns: []`).
- Interaction leaks (combinations of legal columns that reconstruct income) are not tested by one-column probes.
