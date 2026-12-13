# 04 Feature engineer: adult (stage 4)

## Inputs
- `runs/adult/agent_notes/02_leakage_adversary.md`: the drop table, copied into `decisions.yaml`.
- `runs/adult/agent_notes/03_eda_analyst.md`: feature hypotheses, registry fit, and the missingness correction.
- `runs/adult/agent_notes/01_data_steward.md`: framing, decision time, slice columns. The orphan
  `01_data-steward.md` was ignored as instructed.
- `runs/adult/leakage_report.json` and `runs/adult/eda/eda_summary.json`: I re-read every value cited below
  from these files rather than copying it from the notes.
- `configs/adult.yaml` (`target: class`, `slice_columns: [sex, race]`, `group_columns: []`).
- `dsguard/features.py` (`REGISTRY`), `dsguard/modeling.py` (`feature_columns`, `build_pipeline`,
  `validate_decisions`) and `dsguard/evaluate.py` (`_slices`). All were read only.
- `runs/adult/train.csv`: **header row only**, for the dry-check.
- Nothing under the hold-out directory was opened, listed by content or hashed.

## Checks run
1. Re-read `leakage_report.json` and `eda_summary.json` with a short python print. All values cited in notes 02
   and 03 that I use below match. Examples: `must_drop = []`, `needs_judgment = []`, every column `severity = ok`,
   `redundant_pairs = [["education", "education-num"]]`, `eda_summary.json: positive_rate = 0.2394`,
   `computed_on = "train only"`.
2. Listed `dsguard/features.py: REGISTRY`, which has 9 entries. 6 are Titanic-only (`title_from_name`,
   `family_size`, `is_alone`, `deck_from_cabin`, `cabin_known`, `log_fare`) and 3 take capital inputs (`capital_net`,
   `has_capital_gain`, `has_capital_loss`).
3. Read `evaluate.py: _slices`. Slice metrics group on the **raw `X_test` columns** listed in `cfg.slice_columns`.
   They do not use the feature list. So `sex`/`race` remain available for slice reporting even when they are not
   model inputs.
4. Dry-check (`.venv/Scripts/python -c ...` from the repo root, reading the `train.csv` header, `decisions.yaml`,
   `configs/adult.yaml` and `leakage_report.json`). It printed:
   - `missing from train: []`, `dropped col in a feature list: []`, `dropped col as engineered input: []`
   - `num/cat overlap: []`, `unaccounted training columns: []`, `target used: False`
   - `validate_decisions` (called in memory with a placeholder `primary_metric: roc_auc`, since the modeler owns that
     key; the file was not modified) returned no problems and `warnings = []`.

## Findings

### Drop table (copied verbatim from note 02, plus two policy drops)
- I copied `capital-gain`, `capital-loss`, `fnlwgt` and `education` with note 02's reasons. They are leakage or
  redundancy drops, cited there as `capital-gain single_feature_auc = 0.6027`, `capital-loss = 0.5501`,
  `fnlwgt = 0.5182` with `n_unique = 24636` of `rows_probed = 39032`, and `redundant_pairs` for `education`.
- `leakage_overrides: []`. Note 02 wrote none, and no column has `severity = stop`.
- I added `sex` and `race` as **policy drops**, labelled as such in their `reason`, so that `report.py` lists them
  next to the leakage drops. They are not leaks (`leakage_report.json: sex severity = ok`, `race severity = ok`).

### Policy decision: `sex` and `race` are excluded as model inputs and kept as slice columns
- **Decision:** exclude both from `numeric_features`/`categorical_features`. They stay in the data and in
  `configs/adult.yaml: slice_columns`, so `dsguard evaluate` still reports per-group metrics (check 3).
- **Why exclude:**
  - The steward's framing (note 01) names the realistic uses: survey imputation, or outreach and eligibility
    screening where "errors fall on individuals". In an eligibility-type use, conditioning the score directly
    on sex or race is disparate treatment. I do not think a model owner could defend that, and nothing in the
    contract asks for it.
  - The direct signal given up is small:
    - `race` is near chance alone (`leakage_report.json: race single_feature_auc = 0.5362`).
    - `sex` is moderate (`sex single_feature_auc = 0.6187`). Much of that signal is already carried by `relationship`
      (`0.7803`) and `marital-status` (`0.7709`), so removing `sex` should cost little discrimination. This is an
      expectation, not a measured result. The modeler/evaluator will see the actual score.
- **What exclusion does NOT do (the risk I am carrying forward):**
  - This is "fairness through unawareness" only. `relationship` proxies `sex`: by definition `Husband`
    (n = 15755) and `Wife` (n = 1871) encode sex for about 45 % of rows (17626 / 39032; sizes from
    `eda_summary.json: category_positive_rates.relationship`). Note 02 confirmed the Husband ≈ male / Wife ≈ female
    pattern only with an ad-hoc crosstab, not an artifact.
  - Base rates differ sharply by group: `sex` Male 0.3041 vs Female 0.1093, `race` White 0.2543 vs Black 0.1181
    (`eda_summary.json: category_positive_rates`). So the model can still score the groups very differently.
- **Why keep `relationship` anyway:**
  - It is self-reported and known at decision time (note 02 verdict: keep), and it is the strongest legitimate
    column (`0.7803`).
  - Its levels carry information beyond sex: `Own-child` 0.0142 (n = 6077) and `Other-relative` 0.0316 (n = 1201)
    against `Not-in-family` 0.1019 (n = 10034).
  - Dropping it to "remove sex" would also leave `marital-status` as a partial proxy. It would also trade measured
    signal for an unmeasured fairness gain.
  - The correct control is to **measure** group outcomes downstream, not to guess at them here.
- If the project owner instead wants sex/race-aware modelling (for example, for group-specific calibration), that
  is a framing change. It belongs in the steward's note and a re-run of this stage. It is not a silent edit.

### Feature table (every training column)

| Feature | Source column(s) | Role / treatment in Pipeline | Why (cited EDA/leakage evidence) |
|---|---|---|---|
| age | age | numeric: median impute (+indicator), scale | `leakage_report.json: age single_feature_auc = 0.7003`, severity ok. Inverted-U in `numeric_by_class.png` (note 03). No registry age-bin/age² entry, so trees must capture the shape. |
| education-num | education-num | numeric: median impute, scale | `single_feature_auc = 0.7094`. Ordered recode of `education`. Step at 13 (Bachelors) per note 03's `numeric_by_class.png`. |
| hours-per-week | hours-per-week | numeric: median impute, scale | `single_feature_auc = 0.6718`. Heaped at 40 (`eda_summary.json: numeric_describe`, note 03). No transform. |
| workclass | workclass | categorical: `__missing__` level, one-hot, min_frequency 10 | `single_feature_auc = 0.5834`. `missing_rate = 0.0576`. Missing level rate 0.0956 (n = 2249) vs base 0.2394. The `__missing__` level keeps this signal. `Never-worked` (n = 9) and `Without-pay` (n = 18) get pooled as infrequent. |
| marital-status | marital-status | categorical: one-hot | `single_feature_auc = 0.7709`. Married-civ-spouse 0.4469 vs Never-married 0.0455 (note 03). Partial `sex` proxy. |
| occupation | occupation | categorical: `__missing__` level, one-hot | `single_feature_auc = 0.729`. `missing_rate = 0.0578`. Missing-level rate 0.0952 (note 03). |
| relationship | relationship | categorical: one-hot | `single_feature_auc = 0.7803` (highest). Kept despite being a `sex` proxy (see policy section). |
| native-country | native-country | categorical: one-hot, rare levels pooled | `single_feature_auc = 0.526`. `missing_rate = 0.0173`. Long tail (`n_unique = 41`). Weak but legal. |
| sex | sex | **dropped (policy)**: slice column only | `single_feature_auc = 0.6187`, severity ok. Protected attribute (see policy section). |
| race | race | **dropped (policy)**: slice column only | `single_feature_auc = 0.5362`, severity ok. Protected attribute. |
| capital-gain | capital-gain | **dropped (leak)** | Note 02: same-year income component, not known at decision time. `single_feature_auc = 0.6027`. |
| capital-loss | capital-loss | **dropped (leak)** | Note 02: same-year income component. `single_feature_auc = 0.5501`. |
| fnlwgt | fnlwgt | **dropped (not a respondent answer)** | Note 02: post-collection weight, quasi-identifier (`n_unique = 24636`). `single_feature_auc = 0.5182`. |
| education | education | **dropped (redundant)** | `leakage_report.json: redundant_pairs` with `education-num`. |
| class | class | target | Never a feature. The dry-check printed `target used: False`. |

### Engineered features: none
- `engineered_features: []`. None of the Titanic registry entries' inputs exist in `train.csv` (dry-check header).
- `capital_net`, `has_capital_gain` and `has_capital_loss` would re-introduce dropped columns, which note 02
  forbids. `validate_decisions` would not catch this, because those columns have `severity = ok`. The exclusion
  rests on this note and note 02.
- No group or target-statistic features were built. There is no household key (`group_columns: []`), and note 02
  forbids them.

### Leak-proofness by construction
- All statistics are learned inside the Pipeline from the training fold only (`modeling.py: build_pipeline`):
  - median imputation
  - scaling
  - the `__missing__` constant
  - one-hot category lists with `min_frequency = 10`
- No preprocessing was done on the table, and no resampling was done.
- `remainder="drop"` ensures the six dropped columns never reach the model, even though they stay in `X`.

## Decision
**proceed-with-risk**: the feature set is leak-free and passes the guard's validation, but excluding `sex`/`race`
is unawareness only. `relationship` and `marital-status` still proxy `sex`, so any group disparity must be measured
by the evaluator's slice metrics rather than assumed away.

## Handoff
- **Modeler:**
  - Add `primary_metric` (note 01 fixed `roc_auc`), `threshold_strategy` and `candidate_models` to
    `runs/adult/decisions.yaml`. Do not change the feature keys.
  - `engineered_features` is empty, so the select step's "with vs without engineered features" comparison is a no-op.
  - Expect tree models to beat `logreg`. Age is inverted-U and education-num has a step, and the registry has no
    transform for either (note 03).
  - Expect CV `roc_auc` below the folklore Adult numbers, because the capital columns are gone (note 02). If a score
    jumps unexpectedly, check that no dropped column came back.
- **Evaluator:**
  - Per-slice metrics for `sex` and `race` are mandatory. Since `sex` is not an input, any gap in
    `predicted_positive_rate`, `recall` or `false_positive_rate` between Male and Female flows through proxies
    (mainly `relationship`).
  - Compare `roc_auc` across slices, not `average_precision`, because base rates differ (Male 0.3041 vs Female 0.1093).
  - Small race groups (train n = 324 to 1222) will have wide intervals.
- **Critic:**
  - Verify that `sex` and `race` are absent from the feature lists and that their absence is labelled as policy,
    not leakage.
  - Verify that no `capital_*` registry feature appears in `engineered_features`.
  - Note that `validate_decisions` cannot enforce the `capital_*` exclusion, because those columns are `severity = ok`.

## Limits
- **Proxy strength is unmeasured.** No dsguard artifact gives a `relationship` × `sex` or `marital-status` × `sex`
  crosstab. The proxy claim rests on level definitions (Husband/Wife) and note 02's ad-hoc check.
- **The cost of the policy choice is unmeasured.** I did not train with and without `sex`/`race`. Doing so would be
  a quick experiment on the training data, and the skill forbids choosing features that way. The modeler's CV score
  only shows the chosen set.
- **Registry gaps** (described here, not implemented, since code changes are not allowed in this run):
  - `age_squared` or `age_bin` (row-wise) would let `logreg` represent the inverted-U age effect.
  - `has_bachelors_or_more` (`education-num >= 13`) would capture the education step.
  - Both would depend only on their own row. Each would need a registry entry plus a row-wise test in
    `tests/test_features.py`.
- **Guard blind spot.** `validate_decisions` blocks only `stop`/identifier-flagged columns. It does not enforce
  this note's drop list, so the drops of `capital-*`, `fnlwgt`, `education`, `sex` and `race` are enforced only
  by their absence from the feature lists (and by `remainder="drop"`).
- **Fairness through unawareness is not a fairness guarantee.** This stage cannot assess disparate impact. That
  happens at evaluation, on the test fold.
