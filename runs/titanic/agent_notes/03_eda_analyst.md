# 03 EDA analyst: titanic (train only)

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (decision time "at boarding", metric `roc_auc`, slices `sex`/`pclass`, group `ticket`)
- `runs/titanic/agent_notes/02_leakage_adversary.md` (drop list `boat, body, name, ticket, cabin, home.dest`; only
  `title_from_name` may be derived from `name`; `cabin_known` / `deck_from_cabin` forbidden; no per-ticket/family target aggregates)
- `runs/titanic/eda/eda_summary.json` (written by `dsguard eda`, `computed_on = "train only"`, `n_rows = 1047`)
- Figures, all opened and inspected: `runs/titanic/eda/categorical_target_rate.png`, `runs/titanic/eda/numeric_by_class.png`,
  `runs/titanic/eda/missingness.png`
- `runs/titanic/leakage_report.json` (for `missingness_auc` and `single_feature_auc` comparisons)
- `dsguard/features.py` (feature registry: `title_from_name`, `family_size`, `is_alone`, `deck_from_cabin`, `cabin_known`, `log_fare`, plus adult-only `capital_*`)
- `.claude/skills/ds-train-only-eda/SKILL.md`, `.claude/skills/README.md`
- `runs/titanic/sealed/` was **not** opened. The raw file `data/raw/titanic.csv` was not read.

## 2. Checks run
- `.venv/Scripts/python -m dsguard eda --dataset titanic` printed `{"n_rows": 1047}` and wrote `eda_summary.json` plus the three PNGs.
  `eda_summary.json: excluded_from_plots = ["boat","body","name","ticket"]`, `numeric_columns = [pclass, age, sibsp, parch, fare]`,
  `categorical_columns = [sex, embarked]`.
- I tried to get extra train-only numbers (survival by `pclass`, by `title` and by `family_size`, plus cabin-known rate by `pclass`)
  with a script that reads only `runs/titanic/train.csv` through the registry functions
  (`<home>\AppData\Local\Temp\claude\7d6b4b2ff13d3260\5096222b-0df7-407f-a44c-10f81d83e8cd\scratchpad\eda_extra.py`).
  The command required permission approval that was not given, so **it was not run**, and no number in this note comes from it.
- Figure-read values below are marked "approx., read from `<figure>`". They are visual readings of dsguard figures, not computed metrics.

## 3. Findings

### Base rate and class balance
- `eda_summary.json: positive_rate = 0.382` on `n_rows = 1047`. A majority-class ("everyone dies") rule would score accuracy
  0.618 (= 1 - 0.382), so accuracy is a poor yardstick. This supports the steward's fixed primary metric `roc_auc`. Positives are not rare,
  so no resampling is indicated.

### Missingness (`missingness.png`, `eda_summary.json: missing_rate`)
- `age 0.2082`: `leakage_report.json: age missingness_auc = 0.5451`, close to chance. Impute inside the pipeline and add no indicator
  (per the adversary). One-fifth of rows lack age, so a row-local age proxy (title) is valuable. See H1.
- `fare 0.001`, `embarked 0.0019`: trivial. Impute inside the pipeline.
- `cabin 0.7689` (`missingness_auc = 0.6427`), `home.dest 0.426` (`0.6019`), `boat 0.6304`, `body 0.9045`: all are on the drop list. No feature proposed.
- `eda_summary.json: category_positive_rates.embarked["(missing)"] = {mean: 1.0, size: 2}`. With n = 2 this means nothing. Do **not** make it a
  feature or read anything into it.

### Strongest univariate patterns
1. **Sex.** `category_positive_rates.sex`: female `mean = 0.7302, size = 378`, male `mean = 0.1854, size = 669`. That is a 3.9x ratio and the strongest
   single signal (`leakage_report.json: sex single_feature_auc = 0.7662`). `categorical_target_rate.png` shows the same thing: female bar at 73 %, male at 19 %,
   overall at 38 %.
2. **Class and fare.** `leakage_report.json: pclass single_feature_auc = 0.6776`, `fare single_feature_auc = 0.678`. In `numeric_by_class.png` the
   positive-class density at `pclass = 1` is about 6.0 against about 2.2 for negatives, and at `pclass = 3` it is about 5.0 against about 9.4 (approx., read from figure).
   So first class is over-represented among survivors and third class among the dead. Survivors also carry most of the fare mass above about 50
   (fare panel, approx.). `numeric_correlation.pclass.fare = -0.561`: the two overlap but are not redundant (`leakage_report.json: redundant_pairs = []`).
3. **Embarkation port.** `category_positive_rates.embarked`: C `0.5619 (n = 226)`, Q `0.3838 (n = 99)`, S `0.3236 (n = 720)`. The C excess is likely
   a class-mix effect (Cherbourg boarders skew first class). That is a hypothesis: no artifact cross-tabs `embarked` against `pclass`.
4. **Family structure is non-monotonic.** In `numeric_by_class.png`, `sibsp = 1` has positive density about 1.2 against about 0.7 for negatives, while `sibsp = 0`
   is about 2.2 against 2.6, and `sibsp >= 3` bars are negative-dominated. For `parch`, values 1 and 2 lean positive (about 1.2 against 0.45, and 0.65 against 0.5) and
   `parch = 0` leans negative (about 3.85 against 4.8) (approx., read from figure). So travelling alone and very large families both do worse than small families.
   Single-feature AUCs are modest: `sibsp 0.5811`, `parch 0.5851`.
5. **Young children.** In `numeric_by_class.png`, the lowest age bin (under about 3 years) has positive density about 0.022 against about 0.008 for negatives, and the bins
   up to about 15 also lean positive. Above that the two classes overlap heavily, so age is weak overall (`leakage_report.json: age single_feature_auc = 0.5578`).
   The age effect is concentrated in children, so it is not linear.

### Skew, rare categories, redundancy
- **fare is heavily right-skewed**: `numeric_describe.fare`: `mean = 34.837`, `50% = 14.454`, `75% = 31.388`, `max = 512.329`, `std = 55.561`, `min = 0.0`.
  `log_fare` (log1p, clips at 0) is warranted for linear models. There are zero fares, so plain log would fail and log1p is the right transform.
  Do **not** drop the 512 fares or other high fares as outliers.
- **sibsp/parch are count-skewed**: `sibsp mean = 0.515, 75% = 1, max = 8`; `parch mean = 0.405, 75% = 0, max = 9`. Large values are rare.
- **age** is mildly right-skewed (`mean = 30.255` against `50% = 28.0`, `max = 80.0`). No transform needed.
- **Rare categories**: `embarked (missing)` n = 2 (above). Rare titles (Noble, Officer/Prof) are expected to be small, but their counts are not in any
  artifact. The encoder's `min_frequency` should group them.
- **Correlations** (`numeric_correlation`): `pclass–fare -0.561`, `pclass–age -0.398` (first-class passengers are older), `sibsp–parch 0.387`.
  None crosses the redundancy flag (`redundant_pairs = []`). `family_size` is an exact linear combination of `sibsp + parch`, so a linear model must not need
  all three to be identifiable. Regularisation handles this.

### Adversary's open question: is cabin missingness mostly a pclass proxy?
- **Not answerable from dsguard artifacts.** `eda_summary.json` has no cabin x pclass breakdown (cabin is not in `numeric_correlation` or
  `category_positive_rates`), and the supplementary computation was not run (Checks run). The only relevant numbers are that the marginal
  `cabin missingness_auc = 0.6427` is *below* `pclass single_feature_auc = 0.6776`. That is consistent with cabin missingness carrying less signal than class,
  but it does not show that the signal disappears once you condition on `pclass`. The drop verdict stands either way. If cabin missingness is only a class proxy,
  `pclass` and `fare` keep most of it. See Limits.

### Feature hypotheses

| # | Hypothesis | Evidence (cited) | Registry feature or column |
|---|---|---|---|
| H1 | The honorific separates boys (Master) from adult men and unmarried women/girls (Miss) from married women (Mrs). It captures both sex and the child effect, and stays available for the 20.8 % of rows with no `age`. Expect a gain over `sex` + imputed `age`, especially for males. | `category_positive_rates.sex` (female 0.7302 / male 0.1854); `numeric_by_class.png` young-age bins lean positive (approx. 0.022 vs 0.008); `missing_rate.age = 0.2082`; `age missingness_auc = 0.5451` | `title_from_name` (only allowed use of `name`) |
| H2 | Survival is non-monotonic in party size: alone (`family_size = 1`) and large families (`>= 5`) do worse than parties of 2–4. A tree model, or a linear model with `family_size` plus `is_alone`, captures this better than raw `sibsp`/`parch`. | `numeric_by_class.png`: `sibsp = 0` and `parch = 0` lean negative, `sibsp = 1` and `parch = 1–2` lean positive, `sibsp >= 3` leans negative (approx.); `sibsp AUC 0.5811`, `parch AUC 0.5851` | `family_size`, `is_alone` |
| H3 | A log transform of fare helps linear models by compressing a right tail (mean 34.8 vs median 14.5, max 512) and handles zero fares. Trees are unaffected. | `numeric_describe.fare`: `mean = 34.837`, `50% = 14.454`, `max = 512.329`, `min = 0.0`; `fare AUC 0.678` | `log_fare` (replace raw `fare` in the linear model) |
| H4 | Class carries signal beyond fare (deck access), so keep both `pclass` and fare. They correlate at -0.561, not redundantly. Consider `pclass` as categorical for linear models, because the class 1→2→3 step need not be linear. | `pclass AUC 0.6776`; `numeric_correlation.pclass.fare = -0.561`; `redundant_pairs = []`; `numeric_by_class.png` pclass panel | `pclass` (existing column) |
| H5 | The sex effect differs by class (the female advantage is expected to be larger in 1st/2nd class than in 3rd). This favours models that can form interactions (trees/boosting) over a plain additive logistic model. Test by comparing model families in CV, not by adding a feature. | `sex` rates above; `pclass` panel; steward slices `sex`, `pclass` | no registry feature; columns `sex`, `pclass` (model-family choice) |
| H6 | `embarked = C`'s higher rate (0.5619) is mostly a class-mix effect. Expect `embarked` to add little once `pclass`/fare are in. Keep it (cheap, known at boarding) and do not engineer from it. | `category_positive_rates.embarked`: C 0.5619 (n 226), S 0.3236 (n 720), Q 0.3838 (n 99) | `embarked` (existing column) |

Explicitly **not** proposed: `cabin_known`, `deck_from_cabin` (forbidden by the adversary), any `home.dest`/`ticket`/surname feature, any
per-ticket/family survival rate, any age-missing indicator, and any outlier removal (e.g. fares at 512.329) chosen by looking at the target.

## 4. Decision
**go**: the train-only EDA shows clear, causally plausible signal in boarding-time columns (`sex`, `pclass`/`fare`, family size, child age) and nothing that blocks
feature work. The adversary's `fix-first` (writing `decisions.yaml` with the drop list) is the feature engineer's next step, not an EDA blocker.

## 5. Handoff
- Feature engineer: write `decisions.yaml` with the adversary's `drop_columns: [boat, body, name, ticket, cabin, home.dest]` and
  `leakage_overrides: []`. Candidate registry features from this EDA: `title_from_name` (H1), `family_size` and `is_alone` (H2), `log_fare` (H3).
  Keep `pclass`, `sex`, `age`, `sibsp`, `parch`, `fare`/`log_fare`, `embarked`. Impute `age`, `fare`, `embarked` and set encoder `min_frequency`
  inside the pipeline only. Do not add an age-missing indicator. Do not use `cabin_known` / `deck_from_cabin`.
- Modeler: base rate 0.382, so judge on `roc_auc` (fixed), never accuracy. Include at least one interaction-capable model (H5). Keep CV grouped on `ticket`.
  Test H1–H3 as ablations in CV (with vs without each feature) and keep a feature only if the CV gain survives grouped folds.
- Evaluator: the slice findings to watch are `sex` (0.7302 vs 0.1854) and `pclass`. Expect per-slice AUC to differ.
- Critic: no hypothesis here uses the target or group target statistics. The `embarked (missing)` n = 2 result is not used.

## 6. Limits
- **Cabin x pclass not measured.** No dsguard artifact breaks cabin missingness down by `pclass` (or survival by pclass within cabin-known status),
  and the supplementary train-only computation was not approved to run. The adversary's open question stays open. Drop `cabin` regardless.
- **Per-category rates for `pclass`, `title`, `family_size` and age bands are not in `eda_summary.json`.** Their evidence here comes from density heights read off
  `numeric_by_class.png` (approximate) and from the sex/age patterns. H1, H2 and H5 must be confirmed by CV ablations, not taken as measured.
- Title category sizes (Master, Noble, Officer/Prof, Other) are unknown. Categories with n < 30 should not be read as having a reliable rate.
- `embarked (missing)` (n = 2) and the `sibsp >= 4` / `parch >= 3` bars (visually very small) are too small to conclude anything.
- Interaction effects (sex x pclass, embarked x pclass) are hypotheses. No artifact provides cross-tabs.
- The EDA is univariate. It cannot show how much `title` adds over `sex` + `age` jointly. Only CV can.
- Figure readings are limited by plot resolution and the 0.5–99.5 percentile clipping in `numeric_by_class.png` (e.g. `fare` max 512 is not drawn).
