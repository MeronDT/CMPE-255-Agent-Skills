# 04 Feature engineer (adult)

## 1. Inputs
- `runs/adult/agent_notes/02_leakage_adversary.md`: drop table (`capital-gain`, `capital-loss`, `fnlwgt`, `education`), `leakage_overrides: []`
- `runs/adult/agent_notes/03_eda_analyst.md`: hypotheses H1 to H11, handoff
- `runs/adult/agent_notes/01_data_steward.md`: intended use and slice framing (read via search for sex/race/use lines)
- `runs/adult/leakage_report.json`: per-column `single_feature_auc`, `severity`, `flags`, `n_unique`; `must_drop`, `needs_judgment`, `redundant_pairs`
- `runs/adult/train.csv`: header and 5 rows only, for the column dry-check
- `configs/adult.yaml`: `target: class`, `slice_columns: [sex, race]`, `group_columns: []`
- `dsguard/features.py` (registry), `dsguard/modeling.py` (`feature_columns`, `build_pipeline`, `validate_decisions`), `dsguard/audit.py` (A6 check): read only
- `CLAUDE.md`, `.claude/skills/README.md`, `.claude/skills/ds-pipeline-features/SKILL.md`
- I did not open, read or name the sealed hold-out in any command.

## 2. Checks run
- **K1** Inline `.venv/Scripts/python -c` printing `leakage_report.json`: `must_drop = []`, `needs_judgment = []`, `redundant_pairs = [["education", "education-num"]]`. Every column has `severity = ok`, `flags = []`. AUCs: relationship 0.7803, marital-status 0.7709, occupation 0.729, education 0.7148, education-num 0.7094, age 0.7003, hours-per-week 0.6718, sex 0.6187, capital-gain 0.6027, workclass 0.5834, capital-loss 0.5501, race 0.5362, native-country 0.526, fnlwgt 0.5182.
- **K2** Read `dsguard/features.py: REGISTRY`. It has 9 entries: six Titanic features (`title_from_name`, `family_size`, `is_alone`, `deck_from_cabin`, `cabin_known`, `log_fare`, whose inputs `name`/`sibsp`/`parch`/`cabin`/`fare` are not adult columns) and three capital features (`capital_net`, `has_capital_gain`, `has_capital_loss`, whose inputs are `capital-gain`/`capital-loss`).
- **K3** Dry-check, inline `.venv/Scripts/python -c` on the written `runs/adult/decisions.yaml` and the `train.csv` header. Printed: `missing_from_train []`, `drop_in_features []`, `drop_in_eng_inputs []`, `policy_in_features []`, `dup_across_lists []`, `unaccounted []` (every training column is a feature, a drop, a policy exclusion or the target), `target_used False`, `eng_not_in_registry []`, `feature_columns = (['age','education-num','hours-per-week'], ['workclass','marital-status','occupation','relationship','native-country'])`.
- **K4** Same command called `dsguard.modeling.validate_decisions` with an in-memory copy that adds a placeholder `primary_metric` (only so the metric check does not mask the others; nothing was written). It returned `[]` (no problems, no warnings). The real metric is the modeler's choice and is not in the file.

## 3. Findings

**F1. The drop list is copied from 02 unchanged.** `capital-gain`, `capital-loss`, `fnlwgt`, `education`, with reasons from 02 F3/F4/F5. The probe flagged nothing (`leakage_report.json: must_drop = []`), so these drops rest on the decision-time definition and redundancy (02 F2), and the train-only evidence in 03 E2 supports the capital drops (03 numbers there are from inline pandas, marked [C3] in that note, not a dsguard artifact). `leakage_overrides: []`.

**F2. `engineered_features: []`. No registry feature is usable (K2).** The Titanic features read columns that do not exist in adult. `capital_net`, `has_capital_gain` and `has_capital_loss` read dropped columns, so listing them would bring the outcome component back in (03 H11). `dsguard/audit.py` A6 and `validate_decisions` would not catch this, because neither capital column is in `must_drop` (`leakage_report.json: must_drop = []`); the exclusion depends on this file alone.

**F3. Policy decision: `sex` and `race` are NOT model inputs. They stay slice columns.**
- Why exclude: both are protected attributes (`configs/adult.yaml: slice_columns`; 01 note). The hypothetical use is imputing income brackets or targeting eligibility outreach (01 note). Using race or sex directly as a scoring input in that setting is disparate treatment, which I do not think this pipeline should take on by default. Their own signal is modest (`leakage_report.json: sex single_feature_auc = 0.6187`, `race = 0.5362`), so the expected cost in ranking quality is small. I did not measure this cost (see Limits).
- What this does **not** do: it does not make the model sex-blind. `relationship` determines sex for Husband/Wife rows, 0.4516 of train (03 E3, [C4] inline numbers). Exclusion removes direct use, not proxy use. Any fairness claim must come from the slice metrics, not from this exclusion.
- Slicing is unaffected: `dsguard/evaluate.py` builds slices from the test frame's raw columns via `cfg["slice_columns"]`, not from the feature lists, and `ColumnTransformer(remainder="drop")` only removes them from the model input.
- Recorded in `decisions.yaml` under `excluded_by_policy` (an extra key; `validate_decisions` ignores unknown keys, K4). This is reversible by the orchestrator/user: moving `sex`, `race` into `categorical_features` passes validation (both `severity = ok`).

**F4. Kept features.**

| Feature | Source column(s) | Why (cited EDA/leakage evidence) |
|---|---|---|
| age (numeric) | age | Self-reported (02 table). `single_feature_auc = 0.7003`. Inverted-U shape (03 H4); no registry transform exists, nonlinearity left to the model. |
| education-num (numeric) | education-num | Kept twin of the redundant pair (`redundant_pairs`; 02 F5). AUC 0.7094. Stepped shape (03 H3). |
| hours-per-week (numeric) | hours-per-week | Self-reported. AUC 0.6718. Monotone rise (03 H5). Skew 0.231, no transform (03 E6). |
| workclass (categorical) | workclass | AUC 0.5834, `missingness_auc` 0.5228 (02 F8). Self-emp-inc / Federal-gov higher (03 H8). Missing becomes the `"__missing__"` level (03 H7). |
| marital-status (categorical) | marital-status | AUC 0.7709. Overlaps relationship but is not a 1:1 pair (`redundant_pairs` lists only education). Kept; H2 is a redundancy question, not a leak. |
| occupation (categorical) | occupation | AUC 0.729, `missingness_auc` 0.5229. Managerial/professional vs service split (03 H6). |
| relationship (categorical) | relationship | Highest AUC 0.7803, below the 0.80 review line. Legitimate household role (02 F6, 03 H1). Sex proxy caveat (F3). |
| native-country (categorical) | native-country | AUC 0.526, weak (03 H9) but self-reported and leak-free. Kept; dropping it for simplicity would need a measured test (Limits). |

**F5. No preprocessing outside the Pipeline.** Imputation (median + indicator for numeric, `"__missing__"` for categorical), scaling and one-hot encoding are fitted per fold inside `build_pipeline` (`dsguard/modeling.py`). No group target statistics (no groups: `configs/adult.yaml: group_columns: []`). I ran no score experiments, so no feature was kept or dropped based on a score.

## 4. Decision
**go**. The feature lists validate against `train.csv` and the guard (K3, K4), contain no dropped, target or flagged column, and use no engineered feature that reads a dropped column.

## 5. Handoff
- **Modeler:** fill in `primary_metric`, `threshold_strategy`, `candidate_models` in `runs/adult/decisions.yaml`. Do not edit the feature lists, `drop_columns`, `excluded_by_policy` or `engineered_features`. In particular do not add `capital_net` / `has_capital_gain` / `has_capital_loss` to `engineered_features`: the guard will not stop you (F2), so it is on you. `ablation_engineered_features` will be skipped because the list is empty (`modeling.py` only ablates when it is non-empty). Expect scores below published Adult numbers (03 handoff); that is from the capital drops, not a bug. Nonlinear age and stepped education favour including a tree model (03 H3/H4).
- **Evaluator / critic:** `sex` and `race` are excluded inputs but remain `slice_columns`. Report slice metrics for both. State that the model is not sex-blind because `relationship` proxies sex (F3).
- **Orchestrator / user:** the sex/race exclusion is a policy call made in this stage. If you want them as inputs, move them into `categorical_features` and delete the `excluded_by_policy` entries; no other change is needed.

## 6. Limits
- The cost of excluding `sex`/`race` was not measured. `dsguard select` only ablates engineered features, so there is no artifact comparing with and without them. The same holds for the 03 H2 (`marital-status`) and H9 (`native-country`) redundancy tests: no dsguard command runs a raw-column ablation, and I ran none myself (skill red line against quick experiments). Both columns stay in.
- Registry gaps (not added, per the skill): no age-squared or age-band feature (03 H4), no US/non-US flag for `native-country` (03 H9), no option to treat `education-num` as categorical other than listing it under `categorical_features` (I kept it numeric, the ordered twin chosen in 02 F5; a categorical encoding would recover the step shape for `logreg`).
- The guard cannot enforce the capital exclusion: `must_drop` is empty, so `validate_decisions` and audit A6 would accept `capital_net` etc. Only this file and the notes record the exclusion.
- Excluding protected attributes is not a fairness guarantee. Proxy strength beyond `relationship` (e.g. `occupation`, `native-country` for race) was not measured by any artifact.
- `excluded_by_policy` is not a key the dsguard tools read; it documents the decision but is not machine-enforced. Enforcement comes from `sex`/`race` being absent from both feature lists and `remainder="drop"`.
- I did not access the sealed hold-out.
