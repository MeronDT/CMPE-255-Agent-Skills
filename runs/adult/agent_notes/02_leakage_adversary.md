# 02 Leakage adversary (adult)

## 1. Inputs
- `configs/adult.yaml`: `decision_time = "From a person's census answers about themselves, predict whether yearly income is above $50K."`, `group_columns: []`
- `runs/adult/agent_notes/01_data_steward.md`: framing, column table, handoff questions
- `runs/adult/holdout_manifest.json`: split facts (read only)
- `runs/adult/leakage_report.json`: produced by this stage's probe (training rows only)
- `dsguard/leakage.py`: read only, to learn which checks the probe applies to which column types (needed for Limits)
- `CLAUDE.md`, `.claude/skills/README.md`, `.claude/skills/ds-leakage-adversary/SKILL.md`, `.claude/skills/ds-pipeline-features/SKILL.md`
- I did not read `runs/adult/sealed/`. An exploratory shell command that only named the sealed path in an exclusion filter was blocked by the holdout guard. It read nothing, and I did not retry it.

## 2. Checks run
- `.venv/Scripts/python -m dsguard probe --dataset adult` printed `{"decision": "go", "must_drop": [], "needs_judgment": []}`.
- `leakage_report.json`: `rows_probed = 39032`, `probed_on = "train only"`, `thresholds.stop_auc = 0.9`, `thresholds.review_auc = 0.8`.
- Highest single-feature AUCs: `relationship = 0.7803`, `marital-status = 0.7709`, `occupation = 0.729`, `education = 0.7148`, `education-num = 0.7094`, `age = 0.7003`. All are below the 0.80 review line.
- `redundant_pairs = [["education", "education-num"]]`.
- `missingness_auc`: `workclass = 0.5228`, `occupation = 0.5229`, `native-country = 0.5005`. No `outcome_only_field` flags.
- Every column has `severity = "ok"` and `flags = []`.
- `holdout_manifest.json`: `group_overlap_fraction = {}`, `test_rows_with_feature_twin_in_train = 2`.

## 3. Findings

**F1. The probe found no mechanical leak.** No column reaches the review line (`leakage_report.json: columns[*].single_feature_auc`, max `relationship = 0.7803`). No column has an outcome-only missingness pattern (`missingness_auc` ≤ 0.5229). The steward's stop condition (a), "capital-gain alone nearly determines `>50K`", is **not** triggered: `leakage_report.json: capital-gain single_feature_auc = 0.6027`, `capital-loss single_feature_auc = 0.5501`.

**F2. The probe is partly blind here, so a clean report does not prove the data is clean.** From `dsguard/leakage.py` (read only):
- The pure-value check runs only on categorical columns. Large values of `capital-gain`/`capital-loss` therefore cannot be flagged even if every row with them is `>50K`.
- The redundant-pair check skips columns with more than 100 distinct values. That excludes `capital-gain` (`n_unique = 123`) and `fnlwgt` (`n_unique = 24636`).
- The identifier check skips numeric columns. `fnlwgt` has 24636 distinct values in 39032 rows (`leakage_report.json: fnlwgt n_unique`), which is above the 50 % identifier ratio. It escaped the flag only because it is numeric.

The verdicts on `capital-*` and `fnlwgt` below therefore rest on the decision-time definition, not on probe flags.

**F3. `capital-gain` and `capital-loss` fail the decision-time test. Verdict: drop.**
- They are part of the outcome being predicted. The target is yearly income, and capital gains and losses for the same year are components of that income. A large enough capital gain puts a person above $50K by arithmetic, not by anything the model learns. The low overall AUC (0.6027 / 0.5501) only reflects that most rows are presumably zero. It says nothing about whether the non-zero rows are near-deterministic, and the probe cannot test that (F2).
- Their status as "census answers about themselves" is doubtful. To my knowledge, Census Bureau CPS income supplements fill capital gains and losses with a post-collection tax model rather than asking them directly. If so, they are values computed after collection, partly from the respondent's other income: a post-outcome process. **This is general knowledge that the repo does not document. I could not verify it.**
- In the steward's intended use (imputing income for people who skipped the income questions), these fields belong to that same income block and would usually be missing at prediction time.
- Expected consequence: the model score will probably drop. That is intended and is not a reason to keep them (skill red line).

**F4. `fnlwgt` fails the decision-time test and carries no signal. Verdict: drop.** It is a sampling weight the Census Bureau computes after collection, not the respondent's own answer (steward column table). Its signal is near chance: `leakage_report.json: fnlwgt single_feature_auc = 0.5182`. It is also identifier-like by cardinality (F2): with `n_unique = 24636`, a flexible model could memorise exact weight values, which would not carry over to new respondents.

**F5. `education` and `education-num` are one-to-one duplicates. Keep `education-num`, drop `education`.** Source: `leakage_report.json: redundant_pairs = [["education", "education-num"]]`. Their signal is essentially the same (`education = 0.7148`, `education-num = 0.7094`). Following the rule of thumb, I keep the ordered numeric one. This is a redundancy, not a leak.

**F6. `relationship` is legitimate, but it acts as a proxy for `sex`. Verdict: keep with caveat.** It is a self-reported household role, known at decision time. Its signal (`single_feature_auc = 0.7803`) has a plausible pre-outcome cause: married householders in 1994 had higher earnings. It is not a 1:1 duplicate of `sex` or `marital-status` (it is absent from `redundant_pairs`). However, the values Husband/Wife encode sex (steward note), so dropping `sex` alone would not remove sex information from the model. The probe does not quantify this overlap.

**F7. No group bleed.** `holdout_manifest.json: group_overlap_fraction = {}`, and no groups are defined (`configs/adult.yaml: group_columns: []`). No per-group target summaries are possible or allowed. Twin contamination is negligible (`test_rows_with_feature_twin_in_train = 2`).

**F8. The missing values in `workclass`, `occupation` and `native-country` are not outcome-only.** Missing rates are 0.0576 / 0.0578 / 0.0173 and `missingness_auc` is 0.5228 / 0.5229 / 0.5005 (`leakage_report.json`). Missingness carries almost no class information, so it is safe to impute, including with a missing indicator.

### Drop table (feature engineer: copy into `decisions.yaml`)

| Column | Probe evidence (cited) | Known at decision time? | Verdict (drop/derive/keep) | Reason |
|---|---|---|---|---|
| capital-gain | `leakage_report.json: single_feature_auc = 0.6027`, severity ok. Numeric, so no pure-value check (F2). | No. Same-year component of the income target. Likely tax-model imputed, not self-reported (unverified). | **drop** | Part of the outcome: a large gain implies `>50K` by arithmetic. Outside "census answers about themselves". |
| capital-loss | `leakage_report.json: single_feature_auc = 0.5501`, severity ok. Numeric, so no pure-value check (F2). | No. Same reasoning as capital-gain. | **drop** | Same-year income component. Same provenance doubt as capital-gain. |
| fnlwgt | `leakage_report.json: single_feature_auc = 0.5182`, `n_unique = 24636` of 39032 rows | No. Bureau sampling weight computed after collection. | **drop** | Not a respondent answer. Near-chance signal. Identifier-like cardinality can be memorised. |
| education | `leakage_report.json: redundant_pairs = [["education","education-num"]]`, `single_feature_auc = 0.7148` | Yes | **drop** | 1:1 duplicate of `education-num`. Keep the ordered numeric twin. |
| education-num | Same pair, `single_feature_auc = 0.7094` | Yes | keep | Ordered encoding of education. It is the one kept from the redundant pair. |
| relationship | `leakage_report.json: single_feature_auc = 0.7803` (highest, below review 0.80), not in `redundant_pairs` | Yes | keep (caveat) | Legitimate pre-outcome signal, but it proxies `sex` (Husband/Wife). Slice metrics by sex must account for it. |
| marital-status | `single_feature_auc = 0.7709` | Yes | keep | Self-reported. Plausible pre-outcome cause. Overlaps with relationship. |
| sex | `single_feature_auc = 0.6187` | Yes | keep (caveat) | Protected attribute and slice column. Using it as a feature is a fairness policy call, not a leakage call. |
| race | `single_feature_auc = 0.5362` | Yes | keep (caveat) | Protected attribute and slice column. Same note as sex. |
| workclass | `single_feature_auc = 0.5834`, `missingness_auc = 0.5228` | Yes | keep | Self-reported. Missingness is not outcome-linked. |
| occupation | `single_feature_auc = 0.729`, `missingness_auc = 0.5229` | Yes | keep | Self-reported. Missingness is not outcome-linked. |
| native-country | `single_feature_auc = 0.526`, `missingness_auc = 0.5005` | Yes | keep | Self-reported. Missingness is not outcome-linked. |
| age | `single_feature_auc = 0.7003` | Yes | keep | Self-reported demographic. |
| hours-per-week | `single_feature_auc = 0.6718` | Yes | keep | Self-reported usual hours. |

`drop_columns: [capital-gain, capital-loss, fnlwgt, education]`
`leakage_overrides: []`

## 4. Decision
**go**. The probe found no `stop` or `review` column. The four drops above come from the decision-time definition and redundancy, and the drop list is complete, so the feature engineer can proceed with it.

## 5. Handoff
- **Feature engineer:** copy `drop_columns: [capital-gain, capital-loss, fnlwgt, education]` and `leakage_overrides: []` exactly. Do not bring back `capital-gain`/`capital-loss` because their removal lowers the CV score. A lower score is the expected result of removing an outcome component. Use no per-group target encodings: no groups exist (`group_overlap_fraction = {}`). Missing values in `workclass`/`occupation`/`native-country` can be imputed, and a missing indicator is fine (F8).
- **Feature engineer / orchestrator:** whether `sex` and `race` are model inputs is a fairness policy decision outside leakage. Note that `relationship` encodes sex, so excluding `sex` alone does not blind the model to it.
- **EDA analyst:** on training rows only, report the class rate of the non-zero `capital-gain` values. If those values are near-pure `>50K`, that confirms F3. Also report the cross-tab of `relationship` against `sex`, to quantify the proxy in F6.
- **Evaluator / critic:** report results by `sex` slice with the caveat that `relationship` is a sex proxy.
- If the orchestrator wants the standard-benchmark comparison that keeps `capital-*`, that is a separate variant. It needs an explicit `leakage_overrides` entry with a reason, and that run is capped at `proceed-with-risk`.

## 6. Limits
- The probe never tests numeric columns for pure values, near-pure values or identifier-like cardinality, and it skips redundancy checks above 100 distinct values (F2). Value-level purity of `capital-gain`/`capital-loss` is therefore **unmeasured** by any artifact. F3 rests on the target definition, not on probe numbers.
- My claim that CPS capital gains/losses are tax-model imputed rather than self-reported is general knowledge of the source. The repo has no data dictionary (`data/raw/` holds only CSVs), and I could not verify it.
- The probe works one column at a time. It cannot detect combinations that leak together, for example a `relationship` × `marital-status` × `sex` interaction acting as a household-income proxy. This does not look like a post-outcome leak, but it was not tested.
- Proxy leakage of a post-outcome process (for example, a field recorded more often for high earners) shows up only through missingness. For the three columns with missing values, that is near chance (F8). Columns without missing values cannot be checked this way.
- I did not access the sealed hold-out, and I made no claim that depends on it.
