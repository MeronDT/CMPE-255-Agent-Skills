# 02 Leakage adversary: titanic

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (decision time, column hypotheses, grouped split on `ticket`)
- `configs/titanic.yaml` (`decision_time: "At boarding, before the voyage: predict whether a passenger survives."`)
- `runs/titanic/train.csv` (read by `dsguard probe` only, training rows only)
- `runs/titanic/leakage_report.json` (written by the probe)
- `runs/titanic/holdout_manifest.json`, `runs/titanic/ledger.jsonl`
- `dsguard/features.py` (feature registry, read to judge which derived features are safe)
- `.claude/skills/ds-leakage-adversary/SKILL.md`, `.claude/skills/README.md`
- `runs/titanic/sealed/` was **not** opened.

## 2. Checks run
- `.venv/Scripts/python -m dsguard probe --dataset titanic` printed
  `decision = "fix-first"`, `must_drop = ["boat", "body"]`, `needs_judgment = ["name", "ticket"]`.
- `leakage_report.json`: `rows_probed = 1047`, `probed_on = "train only"`, thresholds
  `stop_auc = 0.9`, `review_auc = 0.8` (unchanged), `redundant_pairs = []`.
- `ledger.jsonl` now holds the `lock` event and one `probe` event (`must_drop: ["boat","body"]`).
- `runs/titanic/decisions.yaml` does not exist yet, so the `stop` columns are not yet excluded anywhere.
- I went through every column in the report against the decision time, including the columns marked `ok`
  that the steward flagged as `unclear` (`cabin`, `home.dest`, `age`).

## 3. Findings

### Stop columns (probe)
- **boat**: `leakage_report.json: boat single_feature_auc = 0.9714`, `missingness_auc = 0.9676`,
  `severity = "stop"`. There are nine pure categories at 100.0 % positive (e.g. `boat='15'` 34 rows,
  `boat='13'` 31 rows). The lifeboat number is assigned during the sinking, so it is not known at
  boarding. Having a boat number almost means having survived. This is an after-the-fact record. **Drop.**
- **body**: `leakage_report.json: body outcome_only_field = true`. The field is "filled in for 100 rows and 0.0 % of
  them are the positive class", with `missing_rate = 0.9045` and `severity = "stop"`. A body identification number
  exists only for recovered victims, so it is written after the outcome. Its low `single_feature_auc = 0.5773`
  reflects that it is sparse. It does not make the column safe, because whether it is filled in is itself the label. **Drop.**

### Review columns (probe)
- **name**: `leakage_report.json: name n_unique = 1046` of 1047 rows, flagged identifier-like text, `severity = "review"`.
  The raw string cannot generalise. The honorific inside it (Mr/Mrs/Miss/Master) is written at booking and
  encodes sex, age group and marital status, which plausibly drive survival before the sinking ("women and
  children first"). **Derive**: only registry feature `title_from_name` (it reads only that row). The raw
  `name` is dropped. Surname or family features are forbidden (see group bleed below).
- **ticket**: `leakage_report.json: ticket n_unique = 745` of 1047 rows, flagged identifier-like text, `severity = "review"`.
  The ticket is known at purchase, but the raw ID cannot generalise across ticket groups. Because of the grouped
  split, a test ticket never appears in train (`holdout_manifest.json: group_overlap_fraction.ticket = 0.0`).
  **Drop as a feature.** It stays in `train.csv` only as the CV grouping key (`split_group = "ticket"`).

### Probe-ok columns I still judge as leaky (post-hoc collection)
- **cabin**: `leakage_report.json: cabin missing_rate = 0.7689`, `missingness_auc = 0.6427`, `single_feature_auc = 0.647`,
  `severity = "ok"`. A cabin was assigned to every berth at boarding, so at decision time the value would never be missing.
  The missing pattern in this file comes from how the public record was rebuilt after the disaster (partly from
  survivor accounts). On its own, whether the field is filled in predicts the target (`missingness_auc = 0.6427`), which
  points to that rebuild process. Whether the signal survives once `pclass` is accounted for cannot be read from any
  dsguard artifact. Treat it as a post-outcome proxy. **Drop.** Both registry features built from `cabin` are
  forbidden: `cabin_known` is exactly the missingness indicator, and `deck_from_cabin` maps missing to `'U'`, which encodes the same thing.
- **home.dest**: `leakage_report.json: home.dest missing_rate = 0.426`, `missingness_auc = 0.6019`, `single_feature_auc = 0.6406`,
  `n_unique = 304`, `severity = "ok"`. A home or destination would be known for every passenger at boarding, but this
  field was compiled after the disaster, and how complete it is tracks the outcome (`missingness_auc = 0.6019`). It is also
  high-cardinality free text, and no registry feature uses it. **Drop.**

### Columns kept
- **age**: `single_feature_auc = 0.5578`, `missingness_auc = 0.5451`, `missing_rate = 0.2082`. The value is known at boarding, and
  missingness is close to chance. **Keep**, with imputation fitted inside the pipeline. Do not add an explicit
  age-missing indicator: any small signal it carries may also come from post-hoc recording.
- **pclass** (`0.6776`), **sex** (`0.7662`), **fare** (`0.678`, `missing_rate = 0.001`), **sibsp** (`0.5811`),
  **parch** (`0.5851`), **embarked** (`0.5932`, `missing_rate = 0.0019`) are all `severity = "ok"` in
  `leakage_report.json` and all fixed at purchase or boarding. Each one has a causal story that holds before the
  sinking (class decides deck access, sex and age drive evacuation priority, family size affects how groups evacuate).
  **Keep.** The `sex` AUC of 0.7662 is below `review_auc = 0.8` and is known historical signal, not a leak.

### Group bleed
- `leakage_report.json: split_findings` reports 0 % ticket overlap and says "Do not build target statistics per 'ticket' group".
  Even with no overlap at hold-out level, a per-ticket (or per-surname) survival rate computed across CV folds would leak
  labels between family members. **Forbidden**: any feature that aggregates `survived` per ticket, surname, family or cabin.

### Drop table (copy verbatim into `decisions.yaml`)

| Column | Probe evidence (cited) | Known at decision time? | Verdict (drop/derive/keep) | Reason |
|---|---|---|---|---|
| boat | `leakage_report.json: boat single_feature_auc = 0.9714, missingness_auc = 0.9676, severity = stop` | No (assigned during sinking) | drop | Lifeboat assignment is recorded after the outcome. It is a near-direct proxy of survival. |
| body | `leakage_report.json: body outcome_only_field = true, filled 100 rows, 0.0 % positive, severity = stop` | No (assigned to recovered victims) | drop | Exists only for dead passengers, so whether it is filled in is the label. |
| name | `leakage_report.json: name n_unique = 1046 / 1047, identifier-like, severity = review` | Yes (identifier) | derive | Raw ID cannot generalise. Use only `title_from_name` (row-local). No surname or family features. |
| ticket | `leakage_report.json: ticket n_unique = 745 / 1047, identifier-like, severity = review` | Yes (identifier / group key) | drop | Raw ID cannot generalise. Keep only as the CV `split_group`. No per-ticket target aggregates. |
| cabin | `leakage_report.json: cabin missing_rate = 0.7689, missingness_auc = 0.6427, severity = ok` | Value yes, missing pattern no (record rebuilt after the disaster) | drop | Missing pattern is a post-outcome collection artifact. Forbid `cabin_known` and `deck_from_cabin` (`'U'` = missing). |
| home.dest | `leakage_report.json: home.dest missing_rate = 0.426, missingness_auc = 0.6019, n_unique = 304, severity = ok` | Value yes, missing pattern no (compiled after the disaster) | drop | Completeness tracks the outcome. It is also high-cardinality free text with no safe registry derivation. |
| age | `leakage_report.json: age single_feature_auc = 0.5578, missingness_auc = 0.5451, severity = ok` | Yes | keep | Known at boarding and missingness is near chance. Impute inside the pipeline and add no missing indicator. |
| pclass | `leakage_report.json: pclass single_feature_auc = 0.6776, severity = ok` | Yes | keep | Fixed at purchase. Class decides deck access. |
| sex | `leakage_report.json: sex single_feature_auc = 0.7662, severity = ok` | Yes | keep | Recorded at booking ("women and children first"). |
| fare | `leakage_report.json: fare single_feature_auc = 0.678, missing_rate = 0.001, severity = ok` | Yes | keep | Paid at purchase. `log_fare` is fine. |
| sibsp | `leakage_report.json: sibsp single_feature_auc = 0.5811, severity = ok` | Yes | keep | Known at boarding. `family_size` and `is_alone` are fine. |
| parch | `leakage_report.json: parch single_feature_auc = 0.5851, severity = ok` | Yes | keep | Known at boarding. |
| embarked | `leakage_report.json: embarked single_feature_auc = 0.5932, missing_rate = 0.0019, severity = ok` | Yes | keep | All ports were visited before the voyage. |

`drop_columns: [boat, body, name, ticket, cabin, home.dest]` (`name` enters only through `title_from_name`).
`leakage_overrides: []` (none requested).

## 4. Decision
**fix-first**: two `stop` columns (`boat`, `body`) and four judged leaks or identifiers are not yet excluded,
because `runs/titanic/decisions.yaml` does not exist. This becomes `go` once the feature engineer copies the drop
table above with `leakage_overrides: []`.

## 5. Handoff
- Feature engineer: copy the drop table into `decisions.yaml`. `drop_columns: [boat, body, name, ticket, cabin, home.dest]`.
  Allowed registry features: `title_from_name`, `family_size`, `is_alone`, `log_fare`. **Forbidden**: `cabin_known` and
  `deck_from_cabin`, and any target aggregate per ticket, surname, family or cabin. Do not add an age-missing indicator.
  Fit imputation and encoding inside the pipeline only.
- Modeler: CV folds stay grouped on `ticket`. `ticket` is a grouping key, not a feature.
- Critic: confirm `decisions.yaml` excludes all six columns and that `leakage_overrides` is empty.
- If any later score rises sharply after a feature change, treat it as a leak first.

## 6. Limits
- The cabin and home.dest verdicts rest on how the public record was collected (steward note,
  `01_data_steward.md` column table) plus their marginal `missingness_auc`. No dsguard artifact measures whether that
  signal survives once `pclass` is accounted for. If cabin missingness is only a class proxy, dropping it costs little,
  because `pclass` and `fare` are kept.
- `age` values may have been filled in after the fact for some passengers (e.g. from death records). The probe only sees
  missingness (`0.5451`), not whether the recorded values are accurate.
- `title_from_name` is row-local, but titles like "Master" and "Mrs" partly encode family structure. It is legitimate
  at boarding, but it overlaps with `sex`, `age`, `sibsp` and `parch`.
- Relatives on different tickets (shared surname) can still cross the hold-out boundary. The ticket grouping does not
  catch this and no artifact measures it. Forbidding surname features limits the damage but does not measure it.
- `fare` is a per-ticket total shared by a travel party, so it carries some party-level information. This is known at
  purchase and is not a target leak.
- The probe judges columns one at a time. It cannot detect leaks that only appear in combinations of columns.
