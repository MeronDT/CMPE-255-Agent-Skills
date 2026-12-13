# 03 EDA analyst: adult (stage 3)

## Inputs
- `runs/adult/agent_notes/01_data_steward.md` (framing, lock). The orphan `01_data-steward.md` was ignored as instructed.
- `runs/adult/agent_notes/02_leakage_adversary.md` (drop table: `capital-gain`, `capital-loss`, `fnlwgt`, `education`).
- `runs/adult/leakage_report.json` (read for `missingness_auc` and `single_feature_auc` values).
- `runs/adult/eda/eda_summary.json` (produced by this stage).
- Figures produced by this stage, each opened and inspected: `runs/adult/eda/categorical_target_rate.png`,
  `runs/adult/eda/numeric_by_class.png` and `runs/adult/eda/missingness.png`.
- `dsguard/features.py` (feature registry), plus `dsguard/modeling.py` lines 64-86 (how features are imputed and
  encoded) and `dsguard/eda.py` (what the summary and figures contain). All were read only.
- Nothing under the hold-out directory was opened, listed by content or hashed. I ran no ad-hoc pandas code, on
  `train.csv` or anywhere else.

## Checks run
1. `.venv/Scripts/python -m dsguard eda --dataset adult` printed `{"n_rows": 39032}`.
   - `eda_summary.json: computed_on = "train only"`, `n_rows = 39032`. This matches the steward's `n_train = 39032`.
   - `eda_summary.json: positive_rate = 0.2394`. This matches `holdout_manifest.json: positive_rate_train = 0.2394`
     as cited in note 01.
   - `excluded_from_plots = []`. The probe marked no column `stop` or identifier-like, so the dropped columns
     (`capital-gain`, `capital-loss`, `fnlwgt`, `education`) still appear in the summary and figures. They are
     discussed below only to check the leakage verdicts, never as feature candidates.
2. Opened all three PNGs.
3. Reconciled the EDA missing-level target rates with `leakage_report.json: missingness_auc`. This was arithmetic on
   cited artifact values, shown in Findings.
4. Read `dsguard/modeling.py` to see how missing categoricals and rare levels are handled.
   - `SimpleImputer(strategy="constant", fill_value="__missing__")` keeps a missing level as its own category.
   - `OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10)` groups levels with fewer than
     10 rows per training fold.

## Findings

### Base rate and class balance
- `eda_summary.json: positive_rate = 0.2394` (n = 39032). The classes are imbalanced about 1:3.
- A constant "<=50K" prediction would score accuracy 1 - 0.2394 = 0.7606, so accuracy is a weak metric here. The
  pre-registered primary metric `roc_auc` (note 01) is appropriate. `average_precision` stays secondary.

### Missingness: informative, not a leak (this contradicts note 02)
- `eda_summary.json: missing_rate`: `workclass = 0.0576`, `occupation = 0.0578`, `native-country = 0.0173`.
  `missingness.png` shows the same three bars (5.8 %, 5.8 %, 1.7 %). No other column has missing values.
- **Positive rate for the missing level:**
  - `workclass` `(missing)`: `mean = 0.0956` (`size = 2249`).
  - `occupation` `(missing)`: `mean = 0.0952` (`size = 2258`).
  - Both are about 40 % of the base rate 0.2394. This is a large, well-populated difference.
  - `native-country` `(missing)`: `mean = 0.25` (`size = 676`). This is close to base, so it is uninformative.
- **Why the probe AUC looks near chance anyway:**
  - The low AUC is a rarity effect: a binary flag that is set for only 5.8 % of rows cannot move AUC far from 0.5.
  - Arithmetic from the cited values for `workclass`:
    - positives ≈ 0.2394 × 39032 = 9344; missing positives ≈ 0.0956 × 2249 = 215.
    - P(missing | pos) = 215 / 9344 = 0.0230; P(missing | neg) = 2034 / 29688 = 0.0685.
    - AUC = 0.5 + (0.0685 - 0.0230) / 2 = 0.5228.
  - This exactly reproduces `leakage_report.json: workclass missingness_auc = 0.5228`. The same calculation for
    `occupation` gives 0.5229, which matches `occupation missingness_auc = 0.5229`.
- **What this means for note 02:**
  - Note 02's statement "Missingness carries no outcome information" is not supported. Missingness in
    `workclass`/`occupation` more than halves the odds of being positive.
  - Note 02's verdict still stands. Nothing suggests the `?` pattern is recorded after the outcome, so it is
    legitimate signal, not a leak. The keep verdicts for both columns are unchanged.
- **Probable cause:** the two counts differ by 2258 - 2249 = 9, which equals `workclass` `Never-worked`
  `size = 9`. That suggests the missing rows are largely the same people, plausibly not in the labour force.
  This is a hypothesis only: no artifact gives the `workclass` × `occupation` crosstab.
- The pipeline already keeps `__missing__` as its own one-hot level (`modeling.py` line 77), so the signal is
  preserved without a new feature.

### Strongest univariate patterns (all `eda_summary.json: category_positive_rates`, train only)
1. **Household role / marital status** (highest probe AUCs: `relationship = 0.7803`, `marital-status = 0.7709`).
   - `relationship`: `Wife` 0.4671 (n = 1871), `Husband` 0.4493 (n = 15755), `Not-in-family` 0.1019
     (n = 10034), `Unmarried` 0.0603 (n = 4094), `Other-relative` 0.0316 (n = 1201) and `Own-child` 0.0142 (n = 6077).
   - `marital-status`: `Married-civ-spouse` 0.4469 (n = 17875) against `Never-married` 0.0455 (n = 12868),
     `Divorced` 0.1018 (n = 5302).
   - Married women (`Wife` 0.4671) have a positive rate four times the female average (`sex` `Female` 0.1093).
     Marriage dominates the sex gap in the univariate view.
2. **Education**: the rate rises with level. `Prof-school` 0.7419 (n = 682), `Masters` 0.5443 (n = 2124),
   `Bachelors` 0.4121 (n = 6428), `Some-college` 0.1878 (n = 8780), `HS-grad` 0.1606 (n = 12532) and `11th`
   0.0517 (n = 1450).
   - `numeric_by_class.png` (education-num panel) shows negatives concentrated at 9-10 and positives at 13-16,
     with a visible step at 13 (Bachelors). That step is not a smooth linear trend.
3. **Occupation**: `Exec-managerial` 0.4749 (n = 4837) and `Prof-specialty` 0.4487 (n = 4957) against
   `Other-service` 0.0409 (n = 3909) and `Handlers-cleaners` 0.0652 (n = 1656).
4. **Age, non-monotonic** (`leakage_report.json: age single_feature_auc = 0.7003`).
   - `numeric_by_class.png` shows positives almost absent below about 25. Positive density sits above negative
     from about 35 to 60 and falls back toward the negative curve after 60, an inverted-U shape.
   - `numeric_describe.age`: median 37, mean 38.673, max 90.
5. **Workclass**: `Self-emp-inc` 0.548 (n = 1374) and `Federal-gov` 0.3849 (n = 1164) against `Private`
   0.2183 (n = 27037) and `(missing)` 0.0956 (n = 2249).
- Secondary pattern, `hours-per-week` (`single_feature_auc = 0.6718`): in `numeric_by_class.png` positives are
  over-represented at 45, 50 and 60 hours, and negatives below 40. The values heap at 40
  (`numeric_describe`: 25 % = 50 % = 40.0, 75 % = 45.0).
- Protected attributes:
  - `sex`: `Male` 0.3041 (n = 26064), `Female` 0.1093 (n = 12968).
  - `race`: `White` 0.2543 (n = 33430), `Asian-Pac-Islander` 0.266 (n = 1222), `Black` 0.1181 (n = 3684),
    `Amer-Indian-Eskimo` 0.1237 (n = 372) and `Other` 0.1204 (n = 324).

### Skew, rare categories, redundancy
- **Skew in the kept numerics:**
  - `age` is mildly right-skewed (mean 38.673 vs median 37).
  - `hours-per-week` is not meaningfully skewed (mean 40.418, median 40) but is heaped at 40.
  - `education-num` is ordinal with values 1-16.
  - No log transform is warranted for the kept numerics.
- **Skew in the dropped columns:**
  - `capital-gain`: mean 1086.389, std 7478.279, 75 % = 0.0, max 99999.0.
  - `capital-loss`: 75 % = 0.0, max 4356.0.
  - `fnlwgt`: max 1490400.0 against a median of 178100.0.
  - All three are dropped, so their skew does not matter.
- **Rare categories (n < 30)** that the encoder's `min_frequency = 10` will partly group:
  - `workclass` `Never-worked` (n = 9) and `Without-pay` (n = 18).
  - `marital-status` `Married-AF-spouse` (n = 28).
  - `native-country` is long-tailed: `United-States` has n = 35042 of 39032. Only the top 12 levels appear in the
    summary, and the smallest of those is `England` (n = 102).
- **Redundant pairs:**
  - Among the kept numerics, correlations are low. The maximum |r| is `education-num` / `hours-per-week` = 0.144
    (`numeric_correlation`), so there is no numeric redundancy.
  - `education` / `education-num` is one-to-one (`leakage_report.json: redundant_pairs`), and `education` is
    already dropped.
  - `relationship` and `marital-status` overlap heavily. `Husband` + `Wife` = 15755 + 1871 = 17626 rows, against
    `Married-civ-spouse` = 17875. This is suggestive only, because no crosstab exists in the artifact. Both have
    distinct levels (`Own-child` vs `Never-married`), so keep both.

### Check of the leakage adversary's capital-gain request
- Note 02 asked me to confirm with `dsguard eda` that a high `capital-gain` range is almost all `>50K`.
  **`dsguard eda` cannot confirm this.** `eda_summary.json` has no per-range target rate for numeric columns.
- **What the artifacts do support:**
  - `numeric_describe.capital-gain`: 75 % = 0.0, so at least 75 % of rows are zero, and `max = 99999.0`, which looks
    like a top-code.
  - `numeric_by_class.png`: in the capital-gain panel, positive density exceeds negative density in the
    non-zero bins around 5,000-15,000. Negatives dominate the zero bin.
- **What the artifacts do not show:**
  - The figure is clipped to the 0.5-99.5 percentile range, and the high bins are too small to read. Purity of
    the top range is not visible.
  - So the "near-pure `>50K` high range" claim is **directionally consistent, not confirmed**, by a dsguard artifact.
- The drop does not depend on this. Note 02 drops `capital-gain` on decision-time grounds (it is a component of
  the same yearly income), and I agree with that reasoning.
- I deliberately did not run my own pandas check. Note 02 already did one, and the team rule forbids quoting
  numbers that no artifact produced.

### Registry fit (`dsguard/features.py: REGISTRY`)
- **No registry entry is usable for `adult`:**
  - `title_from_name`, `family_size`, `is_alone`, `deck_from_cabin`, `cabin_known` and `log_fare` need `name`,
    `sibsp`, `parch`, `cabin` or `fare`, which are Titanic columns absent from `eda_summary.json: numeric_columns`
    and `categorical_columns`.
  - `capital_net`, `has_capital_gain` and `has_capital_loss` take `capital-gain` / `capital-loss` as inputs,
    which note 02 drops. Using them would re-introduce the dropped columns, and note 02 forbids exactly this.
- **The hypotheses below are therefore tied to existing columns.** `engineered_features` should be empty.
- The patterns where a new feature might help have no registry entry: the age inverted-U (an age-squared term or
  age bins) and the education step at 13. Adding one means editing `dsguard/features.py` and its tests, which is
  not allowed during a run. Tree models can capture both shapes from the raw columns.

### Feature hypotheses

| Hypothesis | Evidence (cited) | Registry feature or column |
|---|---|---|
| Household role separates high earners: spouses vs own children / other relatives | `category_positive_rates.relationship`: Wife 0.4671 (n=1871), Husband 0.4493 (n=15755), Own-child 0.0142 (n=6077); `leakage_report.json: relationship single_feature_auc = 0.7803` | column `relationship` (categorical); no registry entry |
| Being in a civilian marriage roughly doubles the base rate; never-married is near zero | `category_positive_rates.marital-status`: Married-civ-spouse 0.4469 (n=17875), Never-married 0.0455 (n=12868); `single_feature_auc = 0.7709` | column `marital-status` (categorical); no registry entry |
| Education level raises income with a step at Bachelors (13) | `category_positive_rates.education`: Prof-school 0.7419, Masters 0.5443, Bachelors 0.4121, HS-grad 0.1606, 11th 0.0517; `numeric_by_class.png` education-num panel | column `education-num` (numeric, ordinal); no registry entry (`education` dropped as duplicate) |
| Managerial and professional occupations vs service and manual work | `category_positive_rates.occupation`: Exec-managerial 0.4749 (n=4837), Prof-specialty 0.4487 (n=4957), Other-service 0.0409 (n=3909) | column `occupation` (categorical, keep `__missing__` level); no registry entry |
| Age has an inverted-U effect (low under 25, peak about 35-60, declining after) | `numeric_by_class.png` age panel; `numeric_describe.age` median 37, max 90; `single_feature_auc = 0.7003` | column `age` (numeric). Registry gap: no age-bin or age² feature, so trees should capture it; a linear model will underfit |
| Employer type matters, and a missing workclass marks low income (likely not in the labour force) | `category_positive_rates.workclass`: Self-emp-inc 0.548 (n=1374), Federal-gov 0.3849 (n=1164), (missing) 0.0956 (n=2249); missingness reconciliation above | column `workclass` (categorical; `__missing__` level kept by `modeling.py` line 77); no registry entry |
| Longer usual hours go with `>50K`; part-time goes with `<=50K` | `numeric_by_class.png` hours panel (positives at 45/50/60, negatives below 40); `single_feature_auc = 0.6718` | column `hours-per-week` (numeric, no transform); no registry entry |
| Country of origin is a weak signal, mostly via small low-rate groups | `category_positive_rates.native-country`: Mexico 0.0505 (n=752), United-States 0.2447 (n=35042); `single_feature_auc = 0.526` | column `native-country` (categorical; rare levels grouped by `min_frequency=10`); no registry entry |
| `sex` and `race` carry univariate signal but are protected; using them as features is a policy choice for the feature engineer to record, not an EDA conclusion | `category_positive_rates.sex`: Male 0.3041, Female 0.1093; `race`: White 0.2543, Black 0.1181 | columns `sex`, `race`. Dropping `sex` alone will not remove the sex signal (see `relationship` Wife/Husband) |
| Not proposed: any capital-based feature | Inputs dropped in note 02 | `capital_net`, `has_capital_gain`, `has_capital_loss` must NOT be listed in `engineered_features` |

### What I will not conclude
- I draw no conclusion from levels with n < 30: `Never-worked` (0.0, n = 9), `Without-pay` (0.1111, n = 18) and
  `Married-AF-spouse` (0.3571, n = 28).
- I do not rank race groups with n of about 300-400 (`Other` n = 324, `Amer-Indian-Eskimo` n = 372) against each
  other. Their rates (0.1204, 0.1237) are too close to separate at that size.
- I make no claim about categories outside the top 12 per column. The summary truncates them (`eda.py`
  `.head(12)`), so `education` levels such as Doctorate and some occupations and countries are not visible.
- I make no claim about interactions (for example sex × relationship), because the EDA is univariate.

## Decision
**go**: the EDA ran on train only (`computed_on = "train only"`, `n_rows = 39032`), no pattern points to a new
leak, and the feature set is clear from existing columns. The one correction to note 02, that missingness is
informative, does not change any keep/drop verdict.

## Handoff
- **Feature engineer**:
  - Use `numeric_features: [age, education-num, hours-per-week]` and `categorical_features: [workclass,
    marital-status, occupation, relationship, native-country]`, plus `sex` and `race` only if you record a
    deliberate policy choice.
  - Set `engineered_features: []`. No registry entry applies to `adult`. `capital_net`, `has_capital_gain` and
    `has_capital_loss` are forbidden by the note 02 drop table.
  - Do not impute `workclass`/`occupation` by mode outside the pipeline. The `__missing__` level carries signal
    (0.0956 / 0.0952 against base 0.2394).
- **Modeler**:
  - Expect `hist_gb` / `random_forest` to beat `logreg`. Age is inverted-U and education-num has a step at 13,
    and the linear model gets neither without features that the registry lacks.
  - Accuracy of an all-negative model would be 0.7606, so keep `roc_auc` as the primary metric.
- **Evaluator**: per-slice base rates differ a lot (`sex` Male 0.3041 vs Female 0.1093), so per-slice
  `average_precision` will differ through base rate alone. Compare `roc_auc` across slices. The smaller race groups
  (n = 324-1222 in train) will have wide intervals on the test fold.
- **Critic**: note 02's "missingness carries no outcome information" is contradicted above. The low
  `missingness_auc` is a rarity effect; the verdict (keep) is unaffected. Note 02's request to confirm the
  capital-gain high range could not be met with `dsguard eda`. The artifacts are consistent with the claim but do
  not prove it, so that drop rests on decision-time reasoning.

## Limits
- `dsguard eda` gives no per-range target rates for numerics, and figures are clipped to the 0.5-99.5 percentile
  range. The tails (age 90, hours 99, the capital-gain top-code 99999) are not visible, and the capital-gain
  purity claim could not be verified.
- There are no crosstabs. `relationship` × `sex`, `relationship` × `marital-status` and `workclass`-missing ×
  `occupation`-missing are inferred from marginal counts only.
- Only the top 12 levels per categorical are in the summary and the top 8 in the figure, so rarer levels were not
  inspected.
- The analysis is univariate. Interactions and interaction leaks (combinations of legal columns that reconstruct
  income) are not assessed.
- The registry cannot express the hypotheses that would help a linear model (age bins or age², an education step),
  and it cannot be extended during the run.
