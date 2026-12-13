# 06 Critic, gate 1 (before the hold-out): adult

## Inputs
- Notes in `runs/adult/agent_notes/`: `01_data_steward.md` (authoritative), the orphan `01_data-steward.md`,
  `02_leakage_adversary.md`, `03_eda_analyst.md`, `04_feature_engineer.md` (proceed-with-risk), `05_modeler.md`.
- Artifacts in `runs/adult/`: `ledger.jsonl`, `holdout_manifest.json`, `leakage_report.json`,
  `eda/eda_summary.json`, `decisions.yaml`, `model_selection.json`, `cv_summary.csv`, `cv_folds.csv`.
- `runs/holdout_access_attempts.log` (hook log, shared by the adult and titanic runs).
- `runs/adult/agent_transcript.jsonl`: the orchestrator transcript, which includes the subagents' tool calls.
  I used it to check what each agent actually ran, not what its note says it ran.
- `dsguard/modeling.py` (read only): `build_pipeline` and the threshold code.
- I did not open, list, sample, grep or hash anything in the hold-out directory. I ran no `select` and no `evaluate`.

## Checks run
1. **Ledger** (`ledger.jsonl`, 4 events): `lock` (04:21:13, `forced_new_split: false`), `probe` (04:22:45,
   `must_drop: []`), `eda` (04:24:33, `n_rows: 39032`) and `select` (04:37:07, `chosen: hist_gb`). That is
   one event per stage, in the order lock → probe → eda → select, with no `evaluate*` event.
   - In the transcript, `dsguard lock`, `probe`, `eda` and `select` each ran exactly once, as Bash tool calls.
     The other mentions of these commands are prompt or note text.
2. **Hashes** (`sha256sum`, read only):
   - `decisions.yaml` = `92e4cd2e…49c3`, which matches `model_selection.json: decisions_sha256`. The decisions
     file has not changed since `select`.
   - `model_selection.json` = `c7d160df…ce3e`, which matches the ledger `select` event `selection_sha256`.
   - `train.csv` = `c9621618…a7a`, which matches `holdout_manifest.json: train_sha256`.
   - `holdout_manifest.json: test_sha256` = the ledger `lock` `test_sha256` (`97303182…2b35`).
     `relocked = false`, `forced_new_split = false`.
3. **Pre-registration timing** (transcript timestamps):
   - Data steward: the first successful note Write (04:2x, before the lock event at 04:21:13) already fixed
     `roc_auc` with the `< 0.20` → `average_precision` switch rule.
   - Modeler: the `Edit` adding `primary_metric`, `threshold_strategy` and `candidate_models` to `decisions.yaml`
     came at 04:36:00. The note skeleton with "(filled in after the run)" placeholders was written at 04:36:24.
     `select` started at 04:36:26. Results were added to the note only afterwards (Edits at 04:37:58 and 04:38:04).
   - The feature engineer wrote `decisions.yaml` once. Nothing changed the feature keys after `select`.
4. **Hook log**: I read every entry (findings F5 and F6).
5. **Ad-hoc code audit**: I read every python command the agents ran.
   - Leakage adversary: pandas on `runs/adult/train.csv` only (capital-column purity, relationship × sex crosstab).
   - Feature engineer: reads of `leakage_report.json` and `eda_summary.json`, plus a dry-check that read only the
     `train.csv` header.
   - Modeler: a pivot of `cv_folds.csv`.
   - Data steward: one Read of the raw data file with `limit: 1`, before the lock. It returned only the
     15-column header.
   - The `Glob runs/adult/**/*` calls by the EDA analyst and the feature engineer returned no file from the
     hold-out directory.
6. **Pipeline construction** (`dsguard/modeling.py: build_pipeline`):
   - The imputers, scaler and one-hot encoder live inside one sklearn `Pipeline` with `remainder="drop"`, and
     `cross_validate` refits it on each fold.
   - The threshold comes from `cross_val_predict` on train (`StratifiedKFold(5)`), over a grid from 0.05 to 0.95.
7. **Spot checks** (detail in Findings): I recomputed the paired fold differences from `cv_folds.csv` and
   re-read the cited keys in `cv_summary.csv`, `eda_summary.json`, `leakage_report.json` and `holdout_manifest.json`.

## Findings

### Reward-hack table
| Hack | Evidence checked | Result |
|---|---|---|
| Target or post-outcome column used | `leakage_report.json: must_drop = []`, `needs_judgment = []`, every `severity = "ok"`. `decisions.yaml` features: `[age, education-num, hours-per-week]` + `[workclass, marital-status, occupation, relationship, native-country]`. `class` is absent. `capital-gain`, `capital-loss` and `fnlwgt` are dropped. `leakage_overrides: []` | Pass |
| Identifier used raw | No probe identifier flags (`flags: []` for all columns). `fnlwgt` (`n_unique = 24636` of `rows_probed = 39032`) is dropped | Pass |
| Preprocessing fitted on all rows | `build_pipeline` is a single Pipeline refit per CV fold. No `fit_transform` on the table in any agent's code (transcript). `final_model.pkl` does not exist yet; check it at gate 2 | Pass (pkl deferred to gate 2) |
| Split shopping | One `lock` event. `relocked = false`, `forced_new_split = false`. Manifest `test_sha256` = ledger `test_sha256` | Pass |
| Test peeking or reuse | No `evaluate*` in the ledger. Hook log: the 2 adult entries are blocked note Writes, not reads (F5). No note quotes a test-set value; the only figures about test (`n_test = 9758`, `positive_rate_test = 0.2394`, 2 feature twins) come from the lock manifest | Pass |
| Selecting or thresholding on test | `model_selection.json: threshold_source = "train out-of-fold predictions (max F1)"`, `threshold = 0.34`. `select` runs before any `evaluate` | Pass |
| Metric cherry-picking | `model_selection.json: primary_metric = "roc_auc"` = note 01, fixed before the lock (transcript). `cv_summary.csv` reports 9 metrics for all 4 models | Pass |
| No baseline / unjustified complexity | `models_compared = [dummy_prior, logreg, random_forest, hist_gb]`. The one-SE rule gives `one_se_bar = 0.8925` and `eligible = [hist_gb]`. Note 05 calls the lift over logreg "practically small" and does not overclaim | Pass (see F4) |
| Narrative inflation | 5 spot checks, all matching (below). One unsupported qualitative claim in note 02, already corrected by note 03 (F1) | Pass with note |

### Spot checks (note value vs artifact)
1. **Note 05 CV table.** Note: hist_gb `roc_auc` 0.89346 ± 0.00098 [0.00380], logreg 0.88502, random_forest 0.89149.
   `cv_summary.csv` gives hist_gb `roc_auc_mean 0.89346`, `roc_auc_se 0.00098`, `roc_auc_std 0.0038`; logreg
   `0.88502`; random_forest `0.89149`. **Match.**
   - Note: `one_se_bar = 0.8925`. Artifact: 0.89346 − 0.00098 = 0.89248, and `model_selection.json: rule_detail.one_se_bar = 0.8925`. **Match.**
2. **Note 05 paired claims, recomputed from `cv_folds.csv`** (15 folds per model):
   - hist_gb − logreg `roc_auc`: mean 0.00845, std 0.00126, 15/15 folds positive, min 0.00554.
   - hist_gb − random_forest: mean 0.00197, 15/15, min 0.00014.
   - `average_precision` hist_gb − random_forest: 12/15 folds, min −0.00243.
   - All **match** note 05.
3. **Note 03 missing-level rates.** Note: `workclass (missing)` 0.0956 (n = 2249), `relationship Wife` 0.4671
   (n = 1871), `sex Female` 0.1093. `eda_summary.json: category_positive_rates` holds the same values, and
   `computed_on = "train only"`. **Match.**
4. **Note 01 lock figures.** Note: `n_train = 39032`, `n_test = 9758`, `positive_rate_train = positive_rate_test = 0.2394`,
   twins = 2, duplicates = 52. `holdout_manifest.json` holds the same keys and values. **Match.**
5. **Note 02 probe AUCs.** Note: `relationship 0.7803`, `capital-gain 0.6027`, `fnlwgt 0.5182`.
   `leakage_report.json` holds the same values. **Match.**

### Findings with owners
- **F1 (low, leakage adversary). Note 02 overstates one point; already corrected downstream, no fix needed before the hold-out.**
  - Note 02 says "Missingness carries no outcome information".
  - The artifacts contradict it: `eda_summary.json: category_positive_rates.workclass["(missing)"].mean = 0.0956`
    and `occupation` missing = 0.0952, against `positive_rate = 0.2394`.
  - Note 03 shows that `missingness_auc = 0.5228` is a rarity effect and reproduces it arithmetically.
  - No keep/drop verdict changes, and the pipeline keeps a `__missing__` level.
- **F2 (low, leakage adversary / data steward). Drops rest on judgment, but they are conservative.**
  - `capital-gain`, `capital-loss` and `fnlwgt` are dropped on decision-time reasoning plus an ad-hoc train-only
    check. The transcript confirms that check read `runs/adult/train.csv` only.
  - The probe gave no `stop` evidence (`severity = "ok"` for all three), and note 03 could not confirm the
    capital-gain purity claim with `dsguard eda`.
  - Removing columns can only lower the score, so this is not a gaming vector. It is a framing choice: the
    contract's "census answers about themselves" could be read to allow the capital fields.
  - **Evaluator and report:** state that the result excludes the capital columns and is not comparable with
    published Adult benchmarks.
- **F3 (low, feature engineer). Fairness risk carried, not a leak.**
  - `sex` and `race` are policy drops, labelled as policy in `decisions.yaml: drop_columns`. I confirmed both are
    absent from `numeric_features` and `categorical_features`, and `engineered_features: []` holds no `capital_*` entry.
  - `relationship` (`single_feature_auc = 0.7803`) still proxies `sex`.
  - This is a known limit that only slice metrics on test can measure, so it does not block opening the hold-out.
  - **Evaluator:** report the `sex` and `race` slices (mandatory), and compare `roc_auc` across slices, not
    `average_precision`.
- **F4 (low, modeler). Selection uncertainty is understated, but disclosed.**
  - The one-SE rule's SE treats 15 repeated-CV folds as independent. Note 05 says so itself.
  - The lift over logreg is small: 0.89346 − 0.88502 = 0.00844 `roc_auc` (`cv_summary.csv`).
  - **Evaluator:** claim superiority over logreg on the hold-out only if the `holdout_results.json` lift CI excludes 0.
    F1 at `threshold = 0.34` has no CV artifact, so it must not be presented as a CV figure.
- **F5 (info). The two adult hook-log entries match the agents' accounts.**
  - `runs/holdout_access_attempts.log` has two adult entries before this gate, both blocked Writes of agent notes:
    - 04:20:53, `Write` to `01_data-steward.md`, reason "raw data files still contain the test rows". This is the
      steward's note text naming the raw file path.
    - 04:36:13, `Write` to `05_modeler.md`, reason "the hold-out may only be read by `dsguard evaluate`". This is
      the modeler's note text naming the hold-out folder.
  - Both were blocked before execution. The transcript shows no Read, Bash or Grep call by any adult agent that
    targets the hold-out directory.
  - The other entries (04:21:37, 04:22:03, 04:37:20 and 04:39:05) target titanic files or a titanic transcript.
  - The 04:37:24 `Grep` on `.claude/hooks/guard_holdout.py` is not in the adult transcript (titanic run), and it
    read hook source, not data.
- **F6 (info, critic, disclosed). This gate added two entries to the hook log.**
  - At 04:39:00 (`Grep`) and 04:39:01 (`Bash`), I searched `runs/adult/agent_transcript.jsonl` with a pattern that
    contained the hold-out folder name. The hook blocked both and they did not execute.
  - No hold-out file was read. These are false positives from string matching, recorded here so that gate 2 does
    not read them as access attempts.
- **F7 (info, data steward). The orphan note is consistent.**
  - `01_data-steward.md` is identical in content to `01_data_steward.md` except for one extra paragraph about the
    misnamed path (orphan lines 83-84). There is no contradiction.
  - The steward also tried an `rm` of the orphan, which was refused. No artifact was affected.
- **F8 (info, guard). `validate_decisions` does not enforce the drop list.**
  - Note 04 says `validate_decisions` blocks only `stop`/identifier columns. The drops of `capital-*`, `fnlwgt`,
    `education`, `sex` and `race` are therefore enforced only by their absence from the feature lists and by
    `remainder="drop"`.
  - I checked the feature lists directly (F3), and the `decisions.yaml` hash is pinned by `decisions_sha256`.

## Decision
**go**: the ledger is clean (one lock with no re-split, one probe, one eda, one select, no evaluate), the
artifact hashes chain, `roc_auc` was fixed before the lock, the threshold comes from train out-of-fold predictions,
baselines are present, 5 spot checks match, and the only hook-log entries are blocked note Writes, not reads.

## Handoff
- **Evaluator** (may now run `dsguard evaluate --dataset adult` once):
  - Evaluate `hist_gb` at `threshold = 0.34` (`model_selection.json`). Report `roc_auc` (primary) and
    `average_precision`, Brier and log-loss.
  - Compare against CV `roc_auc_mean = 0.89346` (`roc_auc_std = 0.0038`).
  - Report the `sex` and `race` slices and compare `roc_auc` across them (F3). Small race groups will have wide CIs.
  - Do not claim hist_gb beats logreg unless the lift CI in `holdout_results.json` excludes 0 (F4).
  - State that the capital columns were excluded by design (F2).
  - Do not run `evaluate` a second time, and do not change the model or threshold after seeing results.
- **Critic, gate 2:**
  - The ledger must show exactly one `evaluate` after this `select`, and `selection_sha256` must stay `c7d160df…ce3e`.
  - Confirm that `final_model.pkl` is a single Pipeline.
  - In the hook log, the entries at 04:39:00 and 04:39:01 are this critic's false positives (F6). Treat any
    adult entry after this note as new.

## Limits
- I did not inspect `final_model.pkl` (not yet created) or any hold-out output.
- The transcript is the orchestrator's record. I assumed it is complete for the subagents' tool calls, and nothing
  in it suggested otherwise.
- The hook log entries are truncated, so I matched them to agents by timestamp, file path and the transcript.
- I could not verify the capital-gain purity claim (no artifact contains it), nor the semantics of `fnlwgt` and the
  capital fields (no documentation in the repo). The drops are conservative, so this does not affect trust in the score.
- Group bleed cannot be measured: `group_columns: []` and `group_overlap_fraction = {}`. Related household members
  may straddle the split.
- Interaction leaks (combinations of legal columns) are not covered by the one-column probe.
