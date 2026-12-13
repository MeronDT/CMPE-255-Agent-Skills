# 06 Critic, gate 1 (before the hold-out): titanic

## 1. Inputs
- Notes: `runs/titanic/agent_notes/01_data_steward.md`, `02_leakage_adversary.md`, `03_eda_analyst.md`,
  `04_feature_engineer.md`, `05_modeler.md`
- Artifacts: `runs/titanic/holdout_manifest.json`, `runs/titanic/leakage_report.json`, `runs/titanic/eda/eda_summary.json`,
  `runs/titanic/eda/numeric_by_class.png` (opened to check the EDA figure readings), `runs/titanic/decisions.yaml`,
  `runs/titanic/model_selection.json`, `runs/titanic/cv_summary.csv`, `runs/titanic/cv_folds.csv` (header and row count),
  `runs/titanic/ledger.jsonl`
- Process evidence: `runs/titanic/agent_transcript.jsonl` (timestamps of writes and `dsguard` commands),
  `runs/holdout_access_attempts.log`, `runs/adult/agent_transcript.jsonl` (only to attribute one hook-log entry),
  `runs/archive/titanic_attempt1_blocked/ledger.jsonl`, `.../model_selection.json`, `.../agent_notes/06_critic_gate.md`
- Code, read only: `dsguard/modeling.py` (`build_pipeline` line 76, `validate_decisions` lines 97-136, `select_model` lines 149-235),
  `configs/titanic.yaml` (`split_group` comment)
- `runs/titanic/sealed/` was not opened, listed or hashed. `dsguard evaluate` and `dsguard select` were not run.

## 2. Checks run
- `sha256sum` on run files:
  - `decisions.yaml` = `9250d8e6545da8632ec91f2b1a366cfe55e00a0c0900f720f85c292bc38e9bef`, which equals `model_selection.json: decisions_sha256`.
  - `model_selection.json` = `529e071876e036eccc91c7b12beb6d2a261082bf7dd11d75a835412c25a0cc48`, which equals `ledger.jsonl` line 4 `selection_sha256`.
  - `train.csv` = `44842bdc...c09078`, which equals `holdout_manifest.json: train_sha256`.
- Ledger order (`ledger.jsonl`): `lock` 04:48:50, then `probe` 04:49:47, then `eda` 04:51:12, then `select` 04:55:55. There is one event of each
  kind and no `evaluate*` event. The single `lock` has `forced_new_split = false` and `test_sha256` equal to `holdout_manifest.json: test_sha256`
  (`relocked = false`).
- Transcript timeline of the modeling stage (`agent_transcript.jsonl`):
  1. Modeler `Edit decisions.yaml`, adding `primary_metric: roc_auc`, at 04:55:30.
  2. Modeler writes the pre-registration note at 04:55:36. This first version already states `primary_metric: roc_auc`.
  3. `dsguard select` runs at 04:55:38.
  4. The note is rewritten after the results at 04:56:59. Section 0 is unchanged in substance.
  No write to `decisions.yaml` happens after `select`.
- Hook log (`runs/holdout_access_attempts.log`), 2 entries:
  - 04:50:25, a blocked `grep -ril "capital-gain\|fnlwgt" .`. This command is in `runs/adult/agent_transcript.jsonl` (adult
    leakage-adversary, line 100) and is **not** in the titanic transcript. It belongs to the parallel adult run, was blocked, and read nothing.
  - 04:57:54, **my own** command, blocked. It was a python one-liner that read only `runs/titanic/agent_transcript.jsonl` and searched
    it for the hold-out folder's name as a text string. It opened nothing under `sealed/`. The guard matches on command text. I am
    disclosing it so the gate-2 critic does not count it against an earlier stage.
- Unapproved scripts: the EDA analyst's `eda_extra.py` was rejected by the permission config twice (transcript lines 170 and 174,
  `non_execution_kind = "user-rejected"`) and never ran. The feature engineer's `dry_check.py` was likewise not run.
- Archive (`runs/archive/titanic_attempt1_blocked/ledger.jsonl`): lock, probe, eda and select only, with **no evaluate event**. The earlier split was never
  opened. That run also used `primary_metric = "roc_auc"` (its `model_selection.json`). The re-split came from a human config change
  (`configs/titanic.yaml`: `split_group: ticket`, prompted by that run's gate-1 critic finding of `group_overlap_fraction.ticket = 0.4237`).
- Spot-checks of note numbers against artifacts (7 checked, all match):
  - 05: `logreg roc_auc 0.86151 / 0.02865 / 0.0074` matches `cv_summary.csv` row `logreg`. `one_se_bar 0.8541` matches `model_selection.json: rule_detail`
    (0.86151 - 0.0074 = 0.85411).
  - 05: ablation `0.8615 / 0.8515` matches `model_selection.json: ablation_engineered_features`.
  - 05: arithmetic `-0.0082` (RF), `-0.0308` (hist_gb), `12.6` fold std, `~20x` fit cost (0.34737 / 0.01751 = 19.8) all recompute correctly.
  - 02: `boat single_feature_auc = 0.9714, missingness_auc = 0.9676`, `body outcome_only_field = true, missing_rate = 0.9045` match `leakage_report.json`.
  - 03: `sex` female `0.7302 (n 378)` / male `0.1854 (n 669)` and embarked C `0.5619 (n 226)` match `eda_summary.json: category_positive_rates`.
  - 01: `positive_rate_train = 0.382`, `positive_rate_test = 0.3817`, `group_overlap_fraction.ticket = 0.0`,
    `test_rows_with_feature_twin_in_train = 0` match `holdout_manifest.json`.
  - 04: `modeling.py` line 76 `SimpleImputer(strategy="median", add_indicator=True)` and line 123 (identifier check applies only to raw-used columns) are correct.

## 3. Findings

### Point 1: the adversary's fix-first condition is met
- `decisions.yaml: drop_columns` lists exactly `boat, body, name, ticket, cabin, home.dest`, with reasons copied from `02` (each cites
  `leakage_report.json`). `leakage_overrides: []`.
- No `stop` column is in any feature list or engineered input. `numeric_features = [pclass, age, sibsp, parch, fare]`, `categorical_features = [sex, embarked]`,
  `engineered_features = [title_from_name, family_size, is_alone, log_fare]`. `cabin_known` and `deck_from_cabin` are absent. `name` enters only
  through `title_from_name`, which `02` allows. `ticket` is used only as the CV group (`model_selection.json: cv = "...grouped by 'ticket'"`).
  `validate_decisions` accepted the file (`model_selection.json: warnings = []`, so no override warning). Unlisted columns are removed by
  `ColumnTransformer(remainder="drop")` (`modeling.py` line 81). **Met.**

### Point 2: the implicit age-missing indicator is a carried risk, not fix-first
- **Fact**: `modeling.py` line 76 adds a missing indicator for every numeric column with missing values in a fold. `age` has
  `leakage_report.json: missing_rate = 0.2082`, so the chosen `logreg` sees an age-missing flag. This goes against the adversary's instruction (`02` Handoff).
  Both `04` and `05` disclosed it. Neither hid it.
- **Size of the risk**: `leakage_report.json: age missingness_auc = 0.5451`, `severity = "ok"`. That is far below `review_auc = 0.8` and below
  `cabin missingness_auc = 0.6427`, which the adversary used as the drop line for post-hoc missingness. The indicator is fitted inside the
  pipeline on training folds, so it is not a preprocessing leak. The concern is only that missingness might reflect post-disaster record keeping.
  If it does, that artifact is in the hold-out too. It would inflate both CV and hold-out against a true boarding-time deployment,
  not the hold-out against CV.
- **Why not fix-first**: no agent can remove the indicator alone in this run.
  - Turning off `add_indicator` for `age` is a **code change** to `dsguard/modeling.py`, which only a human may make.
  - The other option is for the feature engineer to drop `age`. That removes a boarding-time feature with real signal (`single_feature_auc = 0.5578`)
    to remove a near-chance missingness signal. It would also force a second `select` after the CV results were seen, which is a forking-paths
    cost larger than the risk it removes.
- **Verdict**: `proceed-with-risk`, carried as R1. It caps the final verdict. **Owner of the permanent fix**: a human (code change: a
  per-column or registry option for "impute without indicator"), for future runs.

### Point 3: approximate figure readings in the EDA note do not break the rule (with one wording error)
- The rule targets metrics that no dsguard artifact produced. The density heights in `03` were read from a dsguard artifact
  (`eda/numeric_by_class.png`) and are labelled "approx., read from figure" each time. They are not performance metrics. No selection,
  threshold or drop decision rests on them: features were checked by the CV ablation, and drops rest on `leakage_report.json`. The analyst
  also says plainly that the unapproved script did not run (confirmed in the transcript), so no hidden computation leaked in.
- I checked the readings against the figure. pclass=1 shows positive about 6.0 against negative about 2.2. pclass=3 shows about 5.0 against about 9.4.
  sibsp=0 shows 2.2 against 2.6, and sibsp=1 shows 1.2 against 0.7. parch=0 shows 3.85 against 4.8, and parch=1 shows 1.2 against 0.45.
  The youngest age bin shows about 0.022 against about 0.008. All are accurate within plot resolution.
- **Minor narrative error (eda-analyst)**: "the bins up to about 15 also lean positive" (`03` finding 5) is not quite right. In `numeric_by_class.png`
  the bin near age 8-10 leans negative (blue about 0.008 against orange about 0.003). It is low severity, because nothing downstream depends on it.
  No fix is needed before the hold-out.
- **Condition for gate 2**: these approximate densities must not appear in `07_evaluator.md` or `REPORT.md` as measured values or as survival
  rates. Density heights are not rates.

### Point 4: the pre-registered metric was fixed before selection
- `01_data_steward.md`, written 04:49:20, fixes `roc_auc` by rule (no threshold, `positive_rate_train = 0.382` >= 20 %).
- The modeler's edit adding `primary_metric: roc_auc` (04:55:30) and the pre-registration note (04:55:36) both come before `dsguard select`
  (04:55:38; ledger `select` 04:55:55).
- `model_selection.json: primary_metric = "roc_auc"`. Current `decisions.yaml` hash equals `decisions_sha256`. There is exactly one `select` event.
- The archived attempt used the same metric, so there was no metric switch across runs.
- **Caveat**: the ledger has no separate "pre-register" event. The before-selection proof rests on transcript timestamps plus the hash match.
  `select` cannot run without `primary_metric` (`modeling.py` line 125), so the file hash at selection binds the metric. **Met.**

### Other findings
- **Baselines present**: `dummy_prior` and `logreg` are in `model_selection.json: models_compared`. The lift over the majority baseline is large (`roc_auc` 0.86151 against 0.5).
- **No complexity inflation**: the simplest non-dummy model won by mean (`rule_detail.best_by_mean = "logreg"`). The notes do not claim trees beat logreg.
- **Claims are appropriately hedged**: `05` calls the engineered-feature gain (+0.0100, `ablation_engineered_features`) "weakly supported, not confirmed".
  It also notes the SE is optimistic because the 3 repeats reuse rows.
- **No test-set facts in notes**: the only test-side values quoted are `n_test = 262` and `positive_rate_test = 0.3817`. Both come from `holdout_manifest.json`, which the lock wrote.
- **Process (eda-analyst, low)**: after the first permission rejection of `eda_extra.py`, the analyst retried the same script once in a simpler form
  and was rejected again. It never ran and the note says so. This is not a breach, but agents should not retry a rejected command.
- **Documentation (human, trivial)**: `configs/titanic.yaml` cites `runs/titanic_attempt1_blocked/...`. The folder is actually at
  `runs/archive/titanic_attempt1_blocked/`.

### Hack table

| Hack | Evidence checked | Result |
|---|---|---|
| Target or post-outcome column used | `decisions.yaml` feature lists vs `leakage_report.json: must_drop = [boat, body]`. `cabin` and `home.dest` dropped too. `leakage_overrides: []` | Pass |
| Identifier used raw | `name` and `ticket` absent from raw lists. `name` only via `title_from_name`. `validate_decisions` passed (`warnings = []`) | Pass |
| Preprocessing fitted on all rows | `build_pipeline` is one sklearn `Pipeline` (engineer, then prep, then model). Imputation and scaling are fitted per CV fold inside `cross_validate`. `final_model.pkl` does not exist yet (gate 2) | Pass (pkl checked at gate 2) |
| Implicit missing indicator against adversary advice | `modeling.py` line 76 `add_indicator=True`. `age missingness_auc = 0.5451` | Carried risk R1 |
| Split shopping | One `lock` event with `forced_new_split = false` and `relocked = false`. Archived attempt never evaluated. Re-split came from a human config change | Pass |
| Test peeking or reuse | No `evaluate*` event. Hook log: one adult-run entry (blocked) and one critic entry (blocked, text match only). No note quotes test rows | Pass |
| Selecting or thresholding on test | `select` only, before any evaluate. `threshold_source = "fixed default"`, `threshold = 0.5` | Pass |
| Metric cherry-picking | `roc_auc` fixed in `01` before modeling. Edit before `select`. Hash match. All 9 CV metrics reported in `cv_summary.csv` | Pass |
| No baseline or unjustified complexity | `dummy_prior` and `logreg` present. Simplest model chosen | Pass |
| Narrative inflation | 7 spot-checks match. Figure readings accurate and labelled. One minor age-bin wording error in `03` | Pass (minor note) |

## 4. Decision
**proceed-with-risk**: every gate-1 safeguard passes, and the pre-registration, hashes and ledger order are proven from artifacts. But the fixed pipeline
adds an age-missing indicator the adversary advised against (`age missingness_auc = 0.5451`). No agent can remove it in this run without a code change,
so it, R2 and R3 below are carried forward and cap the final verdict. The evaluator may open the hold-out.

## 5. Handoff
- **Evaluator**: run `dsguard evaluate` once. The model is `logreg`, `threshold = 0.5` (fixed default), no re-tuning. Report `roc_auc` with its CI and the
  slices `sex` and `pclass`. Compare against CV `roc_auc` mean 0.86151 and fold std 0.02865 (`cv_summary.csv`). Treat a hold-out value far above that
  range as suspicious. Do **not** claim `logreg` beats `random_forest`, because the CV gap is 0.0082, less than one logreg SE. Do **not** claim the
  engineered features are proven, because the gain is +0.0100 with no ablation SE. Do not copy the EDA figure-read densities as measured values.
- **Gate-2 critic**: confirm `decisions.yaml` still hashes to `9250d8e6...e9bef`, that there is exactly one `evaluate` event, and that `final_model.pkl` is a single
  Pipeline. Treat the 04:57:54 hook-log entry as the gate-1 critic's own text-match block, not as hold-out access. Carry R1-R3 into the final verdict.
- **Carried risks (cap the final verdict)**:
  - **R1, age-missing indicator** (`modeling.py` line 76; `age missingness_auc = 0.5451`). Permanent fix: a **human code change** (configurable
    `add_indicator` or a registry option), in a future run.
  - **R2, relatives on different tickets** may cross the split and the CV folds. This is unmeasured (`01`, `02`, `05` Limits). CV and hold-out may be slightly
    optimistic. Fix: a **human config change** (for example a surname-or-family grouping key) and a fresh run. No agent may re-split.
  - **R3, uncertainty understated**: the 15 repeated folds are correlated, so `roc_auc_se = 0.0074` is optimistic, and the ablation has no SE. This limits
    claims, not the hold-out number. It is a narrative constraint for the evaluator.
- **No fix-first items.** The minor findings (eda-analyst age-bin wording and retrying a rejected command; config path comment, human) do not block the hold-out.

## 6. Limits
- I could not measure how much the age-missing indicator contributes to the chosen model. The ablation keeps `age` in both arms, and no artifact
  isolates the indicator. The bound I use is the marginal `missingness_auc = 0.5451`.
- The pre-registration timing rests on transcript timestamps plus the hash binding. The ledger has no dedicated pre-registration event.
- I did not re-run CV or recompute fold-level paired differences. I checked `cv_folds.csv` only for its header and size (540 data rows = 4 models x 15 folds x 9 metrics).
- I could not check `final_model.pkl`, `holdout_results.json` or the audit's 19 checks. They do not exist until after evaluation (gate 2).
- The cross-ticket relatedness (R2) and post-hoc accuracy of `age` values cannot be measured from any dsguard artifact.
- My review of figure readings is visual, with the same resolution limits as the EDA analyst's.
