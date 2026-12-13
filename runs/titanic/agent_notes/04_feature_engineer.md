# 04 Feature engineer: titanic

## 1. Inputs
- `runs/titanic/agent_notes/02_leakage_adversary.md` (drop table, `leakage_overrides: []`, allowed and forbidden registry features)
- `runs/titanic/agent_notes/03_eda_analyst.md` (hypotheses H1-H6; H1, H2, H5 evidence is approximate figure reading only)
- `runs/titanic/leakage_report.json` (severities and `redundant_pairs`)
- `runs/titanic/train.csv`: header row only (line 1), to confirm column names
- `configs/titanic.yaml` (`target: survived`, `split_group: ticket`, `slice_columns: [sex, pclass]`)
- `dsguard/features.py` (feature registry), `dsguard/modeling.py` (`feature_columns`, `build_pipeline`, `validate_decisions`, the ablation in `select_model`). I read these to learn how the YAML is used. I did not edit them.
- `.claude/skills/ds-pipeline-features/SKILL.md`, `.claude/skills/README.md`
- I did **not** open `runs/titanic/sealed/`. I did not read `data/raw/`.

## 2. Checks run
- **Registry listing** (read `dsguard/features.py: REGISTRY`): `title_from_name(name)->title cat`, `family_size(sibsp,parch)->num`,
  `is_alone(sibsp,parch)->num`, `deck_from_cabin(cabin)->deck cat`, `cabin_known(cabin)->num`, `log_fare(fare)->num`, and
  `capital_net` / `has_capital_gain` / `has_capital_loss`, which are adult-only and need columns that titanic does not have.
  Every function reads only its own row (no `.mean()`, `.median()` or target access in any of them).
- **Leakage severities** (`leakage_report.json`): `stop` = boat, body; `review` = name, ticket; `ok` = pclass, sex, age, sibsp,
  parch, fare, cabin, embarked, home.dest. `redundant_pairs = []`.
- **Dry-check of `decisions.yaml`**: I wrote a script for this
  (`<home>\AppData\Local\Temp\claude\7d6b4b2ff13d3260\5096222b-0df7-407f-a44c-10f81d83e8cd\scratchpad\dry_check.py`), but it
  needed permission approval that was not given, so **it was not run**. I did the same check by hand against the `train.csv` header
  `pclass,survived,name,sex,age,sibsp,parch,ticket,fare,cabin,embarked,boat,body,home.dest` and against `REGISTRY`:
  - All 6 `drop_columns` are in the header.
  - All 7 raw features (`pclass, age, sibsp, parch, fare, sex, embarked`) are in the header.
  - All 4 engineered names are registry keys. Their inputs (`name`, `sibsp`, `parch`, `fare`) are in the header.
  - No dropped column is in `numeric_features` or `categorical_features`.
  - The only dropped column that feeds an engineered feature is `name`, through `title_from_name`. The adversary allowed exactly this
    (`02: name verdict = derive`).
  - No forbidden feature is used: `cabin_known` and `deck_from_cabin` are absent, and no feature reads `cabin`, `ticket` or `home.dest`.
  - `survived` is not a feature and is not an engineered input.
  - Every one of the 14 columns is accounted for: 1 target, 6 dropped, 7 raw features, and `name` only as an engineered input.
- **Check against `validate_decisions` (by reading the code, not running it)**: no `stop` column is used. `name` is identifier-like
  but appears only as an engineered input, and the identifier check applies only to raw-used columns (`modeling.py` line 123), so it
  passes. `primary_metric` is still missing, so `dsguard select` will refuse the file until the modeler adds it. That is expected.

## 3. Findings

### Feature set
`numeric_features: [pclass, age, sibsp, parch, fare]`, `categorical_features: [sex, embarked]`,
`engineered_features: [title_from_name, family_size, is_alone, log_fare]`, `leakage_overrides: []`.

| Feature | Source column(s) | Why (cited EDA/leakage evidence) |
|---|---|---|
| `pclass` (numeric) | pclass | Fixed at purchase. `leakage_report.json: pclass single_feature_auc = 0.6776, severity = ok`. EDA H4: carries signal beyond fare (`numeric_correlation.pclass.fare = -0.561`, `redundant_pairs = []`). |
| `sex` (categorical) | sex | Recorded at booking. `eda_summary.json: category_positive_rates.sex` female 0.7302 (n 378) vs male 0.1854 (n 669). `single_feature_auc = 0.7662` < `review_auc = 0.8`. |
| `age` (numeric) | age | Known at boarding. `single_feature_auc = 0.5578`, `missingness_auc = 0.5451`. EDA finding 5: the child effect is non-linear (approximate figure reading). Imputed inside the pipeline. See the indicator caveat below. |
| `sibsp` (numeric) | sibsp | Known at boarding. `single_feature_auc = 0.5811`. Kept raw so that the spouse/sibling vs parent/child split stays visible and the ablation baseline is fair (see below). |
| `parch` (numeric) | parch | Known at boarding. `single_feature_auc = 0.5851`. Same reason as `sibsp`. |
| `fare` (numeric) | fare | Paid at purchase. `single_feature_auc = 0.678`, `missing_rate = 0.001`. Kept raw for the ablation baseline. Trees are invariant to the log. |
| `embarked` (categorical) | embarked | All ports were visited before the voyage. `category_positive_rates.embarked` C 0.5619 (n 226), Q 0.3838 (n 99), S 0.3236 (n 720). EDA H6: probably a class-mix effect. Kept because it is cheap. Nothing is engineered from it. The `(missing)` n = 2 cell is not used. |
| `title` <- `title_from_name` | name | EDA H1: Master/Miss/Mrs separate boys from men and girls from married women, and the title is available for the `missing_rate.age = 0.2082` rows. This is the only use of `name` the adversary allowed (`02: name -> derive`). Row-local regex. Rare titles are grouped by the registry map plus `min_frequency=10`. |
| `family_size` <- `family_size` | sibsp, parch | EDA H2: survival is non-monotonic in party size (approximate figure reading). Allowed by the adversary. Row-local `sibsp + parch + 1`. |
| `is_alone` <- `is_alone` | sibsp, parch | EDA H2: travelling alone leans negative (approximate). Together with `family_size` it lets a linear model form the non-monotonic shape. Allowed by the adversary. |
| `log_fare` <- `log_fare` | fare | EDA H3: `numeric_describe.fare` mean 34.837, median 14.454, max 512.329, min 0.0. log1p compresses the tail and handles zero fares for the linear model. Allowed by the adversary. |

### Excluded
- `boat`, `body`, `name` (raw), `ticket`, `cabin`, `home.dest`: copied verbatim from the adversary's drop table into `drop_columns`.
- `cabin_known`, `deck_from_cabin`: forbidden (`02`: the cabin missing pattern is a post-outcome artifact, `missingness_auc = 0.6427`).
- Per-ticket, surname, family or cabin survival rates: forbidden (`leakage_report.json: split_findings`, "Do not build target statistics per 'ticket' group"). The registry has none, and none is listed.
- `capital_*`: inputs not present.
- H5 (sex x pclass interaction): no feature added. EDA says to test it through model family (trees/boosting) in CV, which is the modeler's call.

### Redundancy decision (skill step 2)
- The probe's redundancy check on raw columns found nothing (`leakage_report.json: redundant_pairs = []`), so no raw column is removed for redundancy.
- The engineered features are deterministic functions of kept raw columns: `log_fare = log1p(fare)`, `family_size = sibsp + parch + 1`, and `is_alone` follows from both.
  I keep the raw sources on purpose. `select_model` runs its ablation by setting `engineered_features: []` and keeping the raw lists
  (`modeling.py` lines 199-208). If `fare`, `sibsp` and `parch` were removed, the "without engineered" run would lose all fare and family
  information, and the ablation would overstate how much the engineered features help. With the raw columns kept, the ablation answers
  the honest question: do H1-H3 add anything over the raw boarding-time columns?
- Cost: for `logreg`, `sibsp`, `parch` and `family_size` are exactly collinear, and `fare` and `log_fare` are strongly correlated.
  `make_estimator("logreg")` uses L2 with `C=1.0`, which keeps the fit identifiable (as EDA noted). Trees are unaffected.

### Caveat: implicit missing indicators (conflicts with an adversary instruction)
- `build_pipeline` uses `SimpleImputer(strategy="median", add_indicator=True)` for **all** numeric columns (`modeling.py` line 76).
  Because `age` has `missing_rate = 0.2082`, the pipeline will add an **age-missing indicator** to the model input. The adversary said
  "Do not add an age-missing indicator" (`02` Handoff). I did not add one explicitly, but I cannot stop this one without editing
  `dsguard/`, which is not allowed in this run.
- How large is the risk: `leakage_report.json: age missingness_auc = 0.5451`, close to chance, and the probe marked it `ok`. The concern is
  only that a small signal from post-hoc recording could enter through it. `fare` (`missing_rate = 0.001`, about 1 row) will also get an
  indicator in folds where it is missing, and `log_fare` will too. That effect is negligible.
- The alternative was to drop `age`. That removes the one direct child signal (EDA finding 5), and `title` only partly replaces it
  (Master covers boys; Miss mixes girls and unmarried women). I judged the bounded risk (missingness AUC 0.5451) to be smaller than the
  cost of losing that signal, and I flag it here instead of hiding it.

## 4. Decision
**proceed-with-risk**: the feature set is leak-free by construction (no stop, identifier, cabin-derived or group-target features; all
statistics fitted inside the pipeline), but the fixed pipeline will add an age-missing indicator that the adversary asked to avoid
(`age missingness_auc = 0.5451`), and the dry-check was done by hand rather than by script.

## 5. Handoff
- **Modeler**: add `primary_metric`, `threshold_strategy` and `candidate_models` to `runs/titanic/decisions.yaml`. Do not change the
  feature part (the critic checks that the file hash is the same from selection onward). Keep CV grouped on `ticket`. `ticket` stays
  in `train.csv` only as the grouping key and is not in any feature list. The `ablation_engineered_features` in `model_selection.json`
  tests H1-H3 **jointly** (all four engineered features vs none). If the "with" vs "without" gap is within about 1 SE, report the
  engineered features as unconfirmed. If it rises sharply, treat it as a leak first. Include an interaction-capable model for H5.
- **Critic**: confirm the six `drop_columns` are excluded, `leakage_overrides: []`, and no `cabin_known` or `deck_from_cabin`. Decide
  whether the implicit `age` missing indicator from `add_indicator=True` is acceptable given `age missingness_auc = 0.5451`. If it is not,
  the only fix within the rules is to drop `age` from `numeric_features` and re-run selection.
- **Leakage adversary (optional)**: confirm or overrule the call to accept the implicit age indicator.

## 6. Limits
- **Dry-check not run by script.** The column and registry check above was done by hand. `validate_decisions` was checked by reading
  the code. `dsguard select` will run the authoritative validation.
- **Per-feature ablation is not available.** `select_model` only compares all engineered features against none. Whether `title`
  (H1) and `family_size`/`is_alone` (H2) each add value on their own cannot be measured without extra runs. H1 and H2 rest on
  approximate figure readings (`03` Limits), so they stay hypotheses.
- **Cannot turn off `add_indicator`** for `age` without editing `dsguard/modeling.py` (forbidden). A registry-level option for
  "impute without indicator" is missing.
- **`pclass` cannot be categorical.** EDA H4 suggested one-hot `pclass` for linear models. The categorical imputer uses
  `fill_value="__missing__"`, which scikit-learn rejects on an integer column, and the registry has no row-local "pclass as string"
  feature. `pclass` stays numeric (ordinal). Trees are unaffected. For `logreg` this forces a linear 1→2→3 effect. Missing registry
  feature: `pclass_cat` (row-local cast of `pclass` to string).
- **Missing registry features** that EDA could motivate but that I did not add (no code in this run): an explicit `is_child` (age < ~15)
  flag (EDA finding 5), and a `sex x pclass` interaction column (H5, left to model family instead).
- Title category counts (Master, Noble, Officer/Prof, Other) are not in any artifact. Groups under 10 are merged by
  `min_frequency=10`, but I cannot cite their sizes.
- `fare` is a per-ticket total shared by a party (`02` Limits). It is legitimate at purchase, but it carries some party-level
  information. Relatives on different tickets may still cross the hold-out boundary (`02` Limits), and no feature here measures or
  fixes that.
