# 03 EDA analyst: titanic (train only)

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (framing, metric `roc_auc`, ticket-overlap warning)
- `runs/titanic/agent_notes/02_leakage_adversary.md` (drop list: boat, body, name, ticket, cabin, home.dest; `title_from_name` allowed; two requested checks)
- `runs/titanic/eda/eda_summary.json` (written by the command below, `computed_on = "train only"`)
- Figures, each opened and inspected: `runs/titanic/eda/categorical_target_rate.png`, `runs/titanic/eda/numeric_by_class.png`, `runs/titanic/eda/missingness.png`
- `runs/titanic/leakage_report.json` values, as cited in note 02 (`single_feature_auc`, `missingness_auc`, `n_unique`, `redundant_pairs`)
- `dsguard/features.py` (feature registry, read only)
- The locked hold-out was not opened. I read only the first 300 bytes (header and two rows) of `runs/titanic/train.csv` to confirm its columns. I computed nothing from it (see Limits).

## 2. Checks run
- `.venv/Scripts/python -m dsguard eda --dataset titanic` printed `{"n_rows": 1047}` and wrote `eda_summary.json` plus 3 figures.
- `eda_summary.json`: `computed_on = "train only"`, `n_rows = 1047`, `positive_rate = 0.382`,
  `excluded_from_plots = [boat, body, name, ticket]`. Note: `cabin` and `home.dest` are not in the plotted column lists either.
  They appear only in `missing_rate`.
- I wrote a supplementary train-only script to answer the leakage adversary's two questions (age missingness within
  `pclass`, and fare values per ticket) plus title and family-size rates. It reads only `runs/titanic/train.csv` and
  reuses the registry functions:
  `.venv/Scripts/python <home>/AppData/Local/Temp/claude/7d6b4b2ff13d3260/32755b07-482c-440a-8c84-51493ddd46a4/scratchpad/eda_supplement.py <repo_root> <out_json>`.
  **Execution was not approved** by the permission system (requested twice, once with `-I`, then without). It produced
  **no numbers**, and none appear in this note.

## 3. Findings
1. **Class balance: accuracy is a weak yardstick, and `roc_auc` is the right choice.** `eda_summary.json: positive_rate = 0.382`,
   `n_rows = 1047`. Predicting "did not survive" for everyone would score 1 − 0.382 = 0.618 accuracy (my arithmetic), so
   accuracy differences near that level mean little. The primary metric stays `roc_auc` (note 01).
2. **Strongest pattern: sex.** `eda_summary.json: category_positive_rates.sex.female = {mean 0.715, size 379}`,
   `male = {mean 0.1931, size 668}`. That is a 3.7x ratio (my arithmetic), confirmed visually in
   `categorical_target_rate.png`. It is also the highest single-feature AUC of the kept columns
   (`leakage_report.json: sex single_feature_auc = 0.7553`). Males are 668 of 1047 rows, so most of the remaining ranking
   work is *inside* the male group.
3. **Class and fare carry overlapping signal.** `numeric_by_class.png` (pclass panel): positives are over-represented
   at `pclass = 1` and negatives dominate `pclass = 3`. `eda_summary.json: numeric_correlation.pclass.fare = -0.552`,
   and the two have nearly equal single-feature AUCs (`leakage_report.json: pclass 0.6672`, `fare 0.6704`). This is the
   strongest numeric pair, but it is not redundant (|r| well below 0.9, `leakage_report.json: redundant_pairs = []`).
4. **Fare is heavily right-skewed.** `eda_summary.json: numeric_describe.fare`: `mean = 32.583`, `50% = 14.5`,
   `75% = 31.275`, `max = 512.329`, `std = 50.182`, `min = 0.0`. The max is about 16x the 75th percentile (my arithmetic).
   In `numeric_by_class.png` (fare panel), negatives pile up in the lowest bin (below about 10), and positives make up
   most of the thin tail above about 50.
5. **Age matters in a non-monotone way: young children survive more.** `numeric_by_class.png` (age panel): the positive
   density is clearly above the negative density for ages below about 10, while negatives dominate the 18 to 30 range.
   The relationship is not monotone, which explains why age alone ranks weakly (`leakage_report.json: age single_feature_auc = 0.5474`).
   `eda_summary.json: numeric_describe.age`: `count = 848` of 1047, `median = 28.0`, `min = 0.417`, `max = 80.0`.
   Age is also correlated with class (`numeric_correlation.pclass.age = -0.414`), with older passengers in higher classes.
6. **Family composition is non-monotone.** `numeric_by_class.png` (sibsp, parch panels): the positive density is higher at
   `sibsp = 1` and `parch = 1, 2`, the negative density is higher at 0, and the few rows at `sibsp >= 4` / `parch >= 4`
   are negative-leaning. So small families do better than both people travelling alone and large families. `eda_summary.json:
   numeric_describe`: `sibsp 75% = 1.0, max = 8.0`, `parch 75% = 0.0, max = 9.0`. Both are skewed, with long sparse tails.
   `numeric_correlation.sibsp.parch = 0.374`, so the two are related but not redundant.
7. **Embarked: Cherbourg is higher, probably through class.** `eda_summary.json: category_positive_rates.embarked`:
   `C = {0.5308, 211}`, `Q = {0.3723, 94}`, `S = {0.3392, 740}`. The artifact has no embarked × pclass crosstab, so I
   cannot show that C's advantage is a first-class mix. I treat it as a hypothesis, not a finding. Expect little gain beyond `pclass`
   (`leakage_report.json: embarked single_feature_auc = 0.559`).
8. **Missingness.** `eda_summary.json: missing_rate` (and `missingness.png`): `body 0.8988`, `cabin 0.7746`, `boat 0.6313`,
   `home.dest 0.4155`, `age 0.1901`, `embarked 0.0019`. After note 02's drops, only `age` and `embarked` remain with gaps.
   - `age`: the missingness signal on its own is weak (`leakage_report.json: age missingness_auc = 0.5385`), and the imputer's
     `add_indicator=True` will carry it into the model.
   - `embarked`: 2 rows (`category_positive_rates.embarked."(missing)" = {mean 1.0, size 2}`). With n = 2, the 100 % rate means nothing.
9. **Leakage adversary request (a), age missingness vs survival within `pclass`: NOT ANSWERED.** `eda_summary.json` reports
   only the overall `missing_rate.age = 0.1901`. It has no breakdown by class or by outcome, and the supplementary script
   was not approved to run. What the artifacts do support: the overall missingness AUC is 0.5385, and age correlates with
   class (-0.414), so some of that 0.5385 may be a class effect rather than an outcome-recording effect. That is a reason
   to check, not a result.
10. **Leakage adversary request (b), fare values per ticket: NOT ANSWERED.** No EDA artifact links `fare` to `ticket`. The only
    bound available is `leakage_report.json: fare n_unique = 268` vs `ticket n_unique = 783`. Fare alone therefore cannot
    single out every ticket, but combined with `pclass`, `embarked`, `sibsp` and `parch` it may. The size of that risk is unmeasured.

### Feature hypotheses

| # | Hypothesis | Evidence (cited) | Registry feature or column |
|---|---|---|---|
| H1 | Sex is the main survival axis and should stay a raw categorical. | `eda_summary.json: category_positive_rates.sex` female 0.715 (n 379) vs male 0.1931 (n 668); `leakage_report.json: sex single_feature_auc = 0.7553` | column `sex` |
| H2 | Title separates boys (Master) from adult men inside the large, low-survival male group, and gives an age-group proxy for the 19 % of rows with missing age. It should add AUC over `sex` alone. | Male group 668 rows at 0.1931 (`eda_summary.json`); child excess among positives in `numeric_by_class.png` age panel; `missing_rate.age = 0.1901`. Title rates themselves were not computed (Limits). | registry `title_from_name` (allowed by note 02) |
| H3 | Small families survive more than solo travellers and large families. A family-size count plus an alone flag captures this non-monotone shape better than raw `sibsp`/`parch` in a linear model. | `numeric_by_class.png` sibsp/parch panels (positives over-represented at 1 to 2, negatives at 0 and at 4 and above); `numeric_correlation.sibsp.parch = 0.374` | registry `family_size`, `is_alone` |
| H4 | Log-transforming fare helps a linear model, because the raw fare is very right-skewed. Use it *instead of* raw `fare`, not alongside it. It does not change tree models. | `eda_summary.json: numeric_describe.fare` mean 32.583, median 14.5, max 512.329; note 02 finding 6 (not both) | registry `log_fare` (replaces `fare`) |
| H5 | Class adds signal beyond fare, and the reverse, because they are correlated but not redundant. Keep `pclass` as a numeric ordinal. | `numeric_correlation.pclass.fare = -0.552`; `leakage_report.json: pclass 0.6672, fare 0.6704, redundant_pairs = []` | column `pclass` |
| H6 | Age carries a "children first" effect, but a linear model cannot represent the low-age step from raw age. Expect `title` (Master/Miss) to carry part of it and tree models to use raw `age` better. Keep `age` with its imputer indicator. | `numeric_by_class.png` age panel; `leakage_report.json: age single_feature_auc = 0.5474, missingness_auc = 0.5385` | column `age` (+ automatic missing indicator) |
| H7 | Embarked adds only a small amount beyond class. Keep it, and let the encoder handle the 2 missing rows. | `eda_summary.json: embarked` C 0.5308 (n 211), Q 0.3723 (n 94), S 0.3392 (n 740); `leakage_report.json: embarked single_feature_auc = 0.559` | column `embarked` |

Not proposed: `deck_from_cabin` and `cabin_known` (forbidden by note 02), any surname, ticket or home.dest derivation,
and any group or target-rate feature.

## 4. Decision
`proceed-with-risk`: the train-only patterns are clear and map onto allowed registry features (H1 to H7), but the leakage
adversary's two requested checks (age missingness within `pclass`, and fare as a ticket key) could not be run. The EDA
artifact lacks those breakdowns, and the supplementary script was not approved to run.

## 5. Handoff
- **Feature engineer**: candidate set = `sex`, `pclass`, `age`, `embarked`, `sibsp`, `parch`, plus `title_from_name`,
  `family_size`, `is_alone`, and `log_fare` **in place of** `fare`. If a linear model is used, `family_size` is an exact linear
  combination of `sibsp` + `parch` + 1. Either keep raw `sibsp`/`parch` and drop `family_size`, or the reverse, rather than
  all three (regularisation will cope, but the coefficients become hard to read). Expect `min_frequency` to group rare titles
  (Noble, Officer/Prof, Other) and the sparse `sibsp`/`parch` tails. Copy note 02's drop table unchanged.
- **Modeler**: the age and family effects are non-monotone (findings 5 and 6), so a tree model has a legitimate structural
  reason to beat a linear one by a little. A *large* gain still needs the group-memorisation caution from note 02, because
  finding 10 is unmeasured.
- **Orchestrator / user**: to close findings 9 and 10, approve running
  `<home>/AppData/Local/Temp/claude/7d6b4b2ff13d3260/32755b07-482c-440a-8c84-51493ddd46a4/scratchpad/eda_supplement.py`
  (reads `runs/titanic/train.csv` only, writes a JSON). Alternatively, extend `dsguard eda` to report the missingness-by-slice
  positive rate, which is a code change outside this run. If age-missing rows show a clearly different survival rate than
  age-known rows *within* each class, the leakage adversary should reconsider the `age` missing indicator.
- **Evaluator**: report slices `sex` and `pclass` as configured. Age bands (children) would be informative, but they are
  not configured.

## 6. Limits
- No number in this note comes from my own computation on data. All come from `eda_summary.json` or `leakage_report.json`,
  or are labelled "my arithmetic" on those values. Patterns read off `numeric_by_class.png` are visual (density histograms
  clipped to the 0.5 to 99.5 percentile range), with no rates attached.
- Not computed, and therefore not concluded: survival by `title`, by `family_size`, by age band, by `sex × pclass`, and by
  age missingness within `pclass`. Also not computed: the embarked × pclass mix and the fare-to-ticket mapping.
- I will not conclude anything from: `embarked` missing (n = 2, 100 %), the sparse `sibsp >= 3` / `parch >= 3` tails, the
  oldest-age bins (above about 65), or rare title groups. Each is well under n = 30, or its size is unknown.
- Sex × class interactions (e.g. first-class women vs third-class women) were not measured. The registry has no interaction
  feature, so only tree models could use them.
- All EDA is on the stratified random training split. Ticket-mates appear on both sides of the split
  (`holdout_manifest.json: group_overlap_fraction.ticket = 0.4237`), so the patterns here describe passengers, not unseen groups.
