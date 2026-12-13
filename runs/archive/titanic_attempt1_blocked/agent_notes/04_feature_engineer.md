# 04 Feature engineer: titanic

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (column table, `group_overlap_fraction.ticket = 0.4237`, per-person fare suggestion)
- `runs/titanic/agent_notes/02_leakage_adversary.md` (drop table, YAML fragment, allowed and forbidden engineered features)
- `runs/titanic/agent_notes/03_eda_analyst.md` (hypotheses H1 to H7 and the family-size redundancy remark)
- `dsguard/features.py` (registry: names, inputs, output kinds)
- `dsguard/modeling.py` (`feature_columns`, `build_pipeline`, `validate_decisions`) and `dsguard/audit.py` check A6 (read only, to see how
  `decisions.yaml` is consumed and enforced)
- `configs/titanic.yaml` (`target = survived`, `group_columns = [ticket]`)
- `runs/titanic/train.csv`: **header line only** (`pclass,survived,name,sex,age,sibsp,parch,ticket,fare,cabin,embarked,boat,body,home.dest`).
  No values were read, and nothing was computed on the data.
- I did not open the locked hold-out.

## 2. Checks run
- I wrote a dry-check script (scratchpad `dry_check.py`, which reads only the `train.csv` header, the registry and `leakage_report.json`).
  **Execution was not approved** by the permission system (two attempts). It produced no output, and no numbers from it appear here.
- I did the dry-check by hand instead, against the header above and `dsguard/features.py: REGISTRY`:

| Check | Result |
|---|---|
| Every raw feature (`pclass, age, sibsp, parch, sex, embarked`) is a `train.csv` column | pass |
| Every engineered name (`title_from_name, is_alone, log_fare`) is a registry key | pass |
| Engineered inputs (`name`; `sibsp, parch`; `fare`) are `train.csv` columns | pass |
| No dropped column (`boat, body, name, ticket, cabin, home.dest`) appears in `numeric_features` / `categorical_features` | pass |
| No dropped column is an engineered input | one sanctioned exception: `name` feeds `title_from_name`. Note 02 gives `name` the verdict "derive (`title_from_name`)", so its raw value never reaches the ColumnTransformer (`remainder="drop"` in `build_pipeline`). |
| Probe `must_drop = [boat, body]` (note 02, Checks run) unused as raw or as engineered input (what audit A6 tests) | pass |
| Target `survived` unused | pass |
| `deck_from_cabin`, `cabin_known` absent | pass |
| Only one of `fare` / `log_fare` | pass (`log_fare` only) |
| `leakage_overrides` | `[]` |
| Identifier-like columns used raw (`name`, `ticket`: `severity = review`, note 02 table) | none |

- I did not run `dsguard select`. It needs `primary_metric`, which the modeler adds (`validate_decisions` rejects a file without it), so
  the formal validation happens at stage 5.

## 3. Findings
1. **The drop table is applied verbatim.** `decisions.yaml: drop_columns` holds the six entries and reasons from note 02's YAML fragment
   (`boat`, `body`, `name`, `ticket`, `cabin`, `home.dest`). This clears the leakage adversary's `fix-first`, which was raised only because
   the stop columns `boat` (`leakage_report.json: boat single_feature_auc = 0.9718`) and `body` (`outcome_only_field = true`) were not yet
   excluded in a written file.
2. **Final features.** Model inputs per `feature_columns`: numeric `pclass, age, sibsp, parch, is_alone, log_fare` (plus the imputer's
   automatic `age` missing indicator) and categorical `sex, embarked, title`.

| Feature | Source column(s) | Why (cited EDA/leakage evidence) |
|---|---|---|
| `sex` (categorical) | sex | H1: `eda_summary.json: category_positive_rates.sex` female 0.715 (n 379) vs male 0.1931 (n 668); `leakage_report.json: sex single_feature_auc = 0.7553, severity = ok` |
| `title` via `title_from_name` (categorical) | name (row-wise parse only) | H2: separates boys (Master) inside the 668-row male group and proxies age where `missing_rate.age = 0.1901`. Note 02 finding 3 verdict "derive `title_from_name` only". Raw name `n_unique = 1047` of 1047, so it is not used raw. |
| `pclass` (numeric ordinal) | pclass | H5: `leakage_report.json: pclass single_feature_auc = 0.6672`; `numeric_correlation.pclass.fare = -0.552` (correlated, not redundant, `redundant_pairs = []`) |
| `log_fare` (numeric) | fare | H4: `eda_summary.json: numeric_describe.fare` median 14.5, max 512.329. Note 02 finding 6: `fare` or `log_fare`, not both. Raw `fare` therefore stays out of `numeric_features`. |
| `age` (numeric, + missing indicator) | age | H6: children-first pattern in `numeric_by_class.png`; `leakage_report.json: age single_feature_auc = 0.5474, missingness_auc = 0.5385` (weak, kept by note 02 finding 9) |
| `sibsp`, `parch` (numeric) | sibsp, parch | H3: non-monotone family effect; `numeric_correlation.sibsp.parch = 0.374`. Kept raw because they keep the spouse/sibling vs parent/child distinction. |
| `is_alone` via `is_alone` (numeric) | sibsp, parch | H3: solo travellers do worse than small families (`numeric_by_class.png` sibsp/parch panels). It is a non-linear step, not a linear combination of `sibsp` + `parch`. |
| `embarked` (categorical) | embarked | H7: `category_positive_rates.embarked` C 0.5308 (n 211), Q 0.3723 (n 94), S 0.3392 (n 740); `single_feature_auc = 0.559`. The 2 missing rows go to `__missing__` (the encoder learns this in-fold). |

3. **One of each redundant pair.** (a) `fare` vs `log_fare`: I keep `log_fare`. It helps linear models (H4), and since it is monotone it
   changes nothing for tree models. (b) `family_size` vs `sibsp` + `parch`: `family_size = sibsp + parch + 1` exactly
   (`dsguard/features.py: family_size`), as note 03 Handoff points out, so I **omit `family_size`** and keep the raw pair plus `is_alone`.
   That covers H3's "alone" step and keeps the two counts separate. The large-family decline (sparse tails, `sibsp max = 8.0`,
   `parch max = 9.0`) can be learned only by tree models. Raw `sibsp`/`parch` keep their long tails. `min_frequency=10` does not apply to
   numeric columns.
4. **Leak-proof by construction.** All three engineered features are row-wise (`dsguard/features.py` module docstring). The median
   imputation, scaling, `__missing__` fill and one-hot categories are all fitted inside the Pipeline's ColumnTransformer
   (`dsguard/modeling.py: build_pipeline`), so they learn from the training fold only. Unlisted columns are dropped by `remainder="drop"`.
   No feature uses the target, group target statistics, ticket or surname, or test rows.
5. **Leaving out `deck_from_cabin` and `cabin_known` is a leakage decision, not a performance one** (note 02 finding 7:
   `cabin missingness_auc = 0.6312` of `single_feature_auc = 0.6358`). I ran no experiment, and no feature was chosen or rejected on a score.

## 4. Decision
`go`: the drop table is applied verbatim and every feature is boarding-time, row-wise or fitted in-fold. The hand dry-check found no
dropped, stop-flagged, identifier or target column reaching the model. The steward's `proceed-with-risk` on ticket overlap (0.4237) is
carried forward, not cleared (see Limits).

## 5. Handoff
- **Modeler**: add `primary_metric: roc_auc` (fixed in note 01), `threshold_strategy` and `candidate_models` to
  `runs/titanic/decisions.yaml`. Do not change the feature keys. `dsguard select` is the first formal validation of this file, because my
  dry-check script was not approved to run. Keep note 02's caution: `log_fare` + `pclass` + `embarked` + `sibsp` + `parch` can act as a
  ticket-group key for high-capacity models, and dsguard has no grouped CV. A large tree-over-linear CV gain should be treated as possible
  group bleed. Read the select step's `ablation_engineered_features` output to see what the three engineered features add.
- **Evaluator / critic**: audit A6 should find that `boat` and `body` are not used. Also confirm that `ticket`, `cabin` and `home.dest` are
  not used. `name` appears only as the input of `title_from_name`, which is the leakage adversary's sanctioned derivation.

## 6. Limits
- **No mechanical validation ran.** Both the dry-check script and (by design) `dsguard select` are still to come. The checks in section 2
  were done by hand against the `train.csv` header and the registry source.
- **Features not in the registry** (described only, no code added in this run):
  - per-person fare (fare / ticket group size) was suggested by note 01. It needs cross-row group counting, so it is not row-wise and the
    registry cannot express it.
  - a large-family flag (for example `family_size >= 5`) for linear models, to capture the decline H3 describes.
  - an age band or child flag (for example `age < 10`) for linear models (H6). It would also need a rule for missing age.
  - a `sex x pclass` interaction (note 03 Limits). Only tree models can use it now.
- **Unresolved upstream checks:** the `age` missing indicator enters automatically (`add_indicator=True`). Note 03 findings 9 and 10 (age
  missingness within `pclass`, fare as a ticket key) were not answered, so neither the indicator's post-outcome risk nor the
  group-memorisation risk through `log_fare` is measured.
- **Rare categories:** the `title` and `embarked` category counts are not in any artifact, so I cannot say which titles fold into the
  infrequent bucket at `min_frequency=10`.
- **Hold-out optimism:** `group_overlap_fraction.ticket = 0.4237` is unchanged by any feature choice. The hold-out score stays
  optimistic by an unmeasured amount.
