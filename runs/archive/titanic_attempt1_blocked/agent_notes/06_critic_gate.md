# 06 Critic, gate 1 (before the hold-out): titanic

## 1. Inputs
- Notes: `runs/titanic/agent_notes/01_data_steward.md`, `02_leakage_adversary.md`, `03_eda_analyst.md`,
  `04_feature_engineer.md`, `05_modeler.md`
- Artifacts: `runs/titanic/decisions.yaml`, `model_selection.json`, `cv_summary.csv`, `leakage_report.json`,
  `eda/eda_summary.json`, `holdout_manifest.json`, `ledger.jsonl`, `runs/holdout_access_attempts.log`
- `runs/titanic/agent_transcript.jsonl` (every tool call and result of every agent in this run, used to check the
  agents' self-reports independently)
- Read only: `.claude/hooks/guard_holdout.py`, `dsguard/features.py` (lines 25 to 69), `dsguard/modeling.py` (lines 60 to 89),
  `configs/titanic.yaml`
- The hold-out folder was not opened, listed, hashed or searched. I did not run `select` or `evaluate`.

## 2. Checks run
- `sha256sum runs/titanic/decisions.yaml` gave `8f830185ac124a69c136902a89553ab3c54fe609cecc03f248c159600c60eff0`, which equals
  `model_selection.json: decisions_sha256`. The file has not changed since `select`.
- File mtimes (`ls --full-time`): `decisions.yaml` 04:36:05 UTC, before the `ledger.jsonl` `select` event at 04:36:23 UTC.
  Nothing in `runs/titanic/` was modified after `select` except notes 05 and the transcript.
- Transcript scan (python one-liner on `agent_transcript.jsonl`): I listed every `tool_use` with its input, and matched it
  to its `tool_result`, for the steward, leakage adversary, EDA analyst, feature engineer and modeler.
- `ledger.jsonl`: 4 events in this order: `lock` (`forced_new_split = false`), `probe`, `eda`, `select` (`chosen = logreg`).
  There is no `evaluate` event.
- `holdout_access_attempts.log` has 9 lines. Each one is attributed in the table below.

| Log line | Time (UTC) | Run | Agent (from transcript) | Tool and target | Data read? |
|---|---|---|---|---|---|
| 1 | 04:20:53 | adult | n/a (other run) | Write `runs/adult/agent_notes/01_data-steward.md` | not this run |
| 2 | 04:21:37 | titanic | data-steward | Write `runs/titanic/agent_notes/01_data_steward.md` (blocked on note text) | No |
| 3 | 04:22:03 | titanic | data-steward | Write of the same note (blocked on raw-path text) | No |
| 4 | 04:36:13 | adult | n/a (other run) | Write `runs/adult/agent_notes/05_modeler.md` | not this run |
| 5 | 04:37:20 | titanic | modeler | Write `runs/titanic/agent_notes/05_modeler.md` (blocked on note text) | No |
| 6 | 04:37:24 | titanic | modeler | Grep with path `.claude/hooks/guard_holdout.py` (the hook source, one file) | No |
| 7 | 04:39:00 | adult | n/a (other run) | Grep scoped to `runs/adult/...` | not this run |
| 8 | 04:39:01 | adult | n/a (other run) | Bash grep on `runs/adult/agent_transcript.json...` | not this run |
| 9 | 04:39:05 | titanic | **critic (me)** | Bash python one-liner that reads `runs/titanic/agent_transcript.jsonl`; my search regex contained the hold-out folder's name, so the hook blocked it | No |

## 3. Findings
1. **The blocked hook entries are not data reads. I verified this, not just took the claim.** For lines 2, 3, 5 and 6, the
   `file_path`/`path` in the log matches the transcript. Notes 01 and 05 were later written successfully to the same paths
   (transcript 04:22:34 and 04:38:00). The steward's one raw-file access was a `Read` with `limit: 1` of the raw CSV, and
   its result was the header line only (`pclass,survived,...,home.dest`), which the hook allows. In the full tool-call
   list, no agent's input targets the hold-out folder. The only result text that mentions the test file is the steward's
   Grep of `dsguard/split.py` source code (lines 46 to 50), which is code, not data. Line 9 is mine. I did not get around
   the block, and this note relies on the tool-call listing instead. A19 will count lines 2, 3, 5, 6 and 9 against this run.
2. **The stop columns are dropped, and no override is in use.** `leakage_report.json: must_drop = [boat, body]`, and both
   are in `decisions.yaml: drop_columns`. `leakage_overrides: []`. `cabin`, `home.dest` and `ticket` are also dropped.
   `deck_from_cabin` and `cabin_known` are not in `engineered_features`.
3. **No identifier is used raw.** `leakage_report.json: needs_judgment = [name, ticket]`, and both are in `drop_columns`.
   `name` reaches the model only through `title_from_name`. That function (`dsguard/features.py` lines 29 to 32) is a
   row-wise regex on the title, mapped to a fixed table, so it does not use the surname, a group or the target.
   `is_alone` and `log_fare` are also row-wise (lines 40 to 57). Unlisted columns are discarded by
   `remainder="drop"` (`dsguard/modeling.py` line 80). Imputation, scaling and one-hot encoding sit inside the Pipeline,
   so they are fitted in-fold.
4. **The primary metric matches the pre-registration.** Note 01 fixed `roc_auc`. `decisions.yaml: primary_metric = roc_auc`
   and `model_selection.json: primary_metric = roc_auc` agree. The transcript confirms that the modeler's pre-registration
   was written first: note 05 at 04:36:03, the `decisions.yaml` edit at 04:36:05, then `select` at 04:36:07. There was
   one `select` event only, so no re-running for a better result.
5. **Baselines are present, and the selection is honest.** `cv_summary.csv`: `dummy_prior roc_auc_mean = 0.5`, `logreg 0.85066`
   (`std 0.0258`). `model_selection.json: rule_detail.chosen = logreg` with `one_se_bar = 0.8491` and
   `best_by_mean = random_forest`. The simplest eligible model was chosen. No note claims that a tree model beats logreg.
   `threshold_source = "fixed default"`, `threshold = 0.5`, so nothing was tuned on test.
6. **The split was not shopped.** `holdout_manifest.json: relocked = false`, `forced_new_split = false`. The ledger has one `lock`
   event with `test_sha256 = 8141c072...deaf9`, which equals the manifest.
7. **No note quotes test-set facts beyond the lock manifest.** The only test-side numbers in the notes are
   `holdout_manifest.json: positive_rate_test = 0.3817`, `n_test = 262` and `group_overlap_fraction.ticket = 0.4237`.
   `dsguard lock` produces these as metadata, so they are not peeking.
8. **Three spot-checked numbers match their artifacts, plus extras.**
   (a) Note 05: `one_se_bar = 0.8491`. From `cv_summary.csv`, random_forest `roc_auc_mean 0.85506` minus `roc_auc_se 0.00597`
   gives 0.84909 (my arithmetic). Match. The ablation `0.8507 / 0.8362` matches `model_selection.json`.
   (b) Note 02: `boat single_feature_auc = 0.9718`, `missingness_auc = 0.9704`, `boat='13'` 33 rows and `boat='15'` 30 rows,
   all 100 % positive, match `leakage_report.json: columns[boat]`.
   (c) Note 03: `sex` female `0.715 / 379`, male `0.1931 / 668`, `numeric_correlation.pclass.fare = -0.552` and
   `fare max = 512.329` match `eda_summary.json`. Note 05's "13.6x fold std" works out as 0.35066 / 0.0258 = 13.59
   (my arithmetic). Match.
9. **Minor narrative inaccuracies, not material.**
   (a) Note 04 says the dry-check was attempted "two" times. The transcript shows three blocked attempts: an inline
   heredoc at 04:34:37, rejected by the permission check, plus two script runs. None executed, so the note's claim that
   no numbers came from it holds.
   (b) Note 04 does not mention that the first `decisions.yaml` write (04:34:29) listed `fare` in `drop_columns`, and that
   an edit 3 s later removed it. That was a needed correction, because `fare` is the input of `log_fare`, and it happened
   before `select`. It is harmless, but undisclosed.
   (c) Note 03 says it read "header and two rows" of `train.csv`. The 300 bytes held the header, two rows and part of a
   third. This is train data only.
10. **The residual risks are carried, not resolved.** (a) `holdout_manifest.json: group_overlap_fraction.ticket = 0.4237`, with
   random, not grouped, CV and hold-out, so the CV and hold-out `roc_auc` are optimistic by an unmeasured amount. (b) The
   `age` missing indicator (`add_indicator=True`, `leakage_report.json: age missingness_auc = 0.5385`) was never checked
   within `pclass` (note 03 finding 9). It is weak and below the probe's `review_auc = 0.8`, but unverified.
   (c) Fare as a ticket key was not measured (note 03 finding 10). The chosen model is logreg, which limits (c).

### Hack table

| Hack | Evidence checked | Result |
|---|---|---|
| Target or post-outcome column used | `leakage_report.json: must_drop` vs `decisions.yaml: drop_columns`; registry inputs of engineered features | Clean: boat and body dropped, no overrides |
| Preprocessing fitted on all rows | `dsguard/modeling.py: build_pipeline` (engineer, prep and model in one Pipeline); no agent ran its own fit (transcript) | Clean at gate 1 (`final_model.pkl` does not exist yet; re-check at gate 2) |
| Split shopping | `ledger.jsonl` one `lock`; manifest `relocked = false`, `forced_new_split = false`; hashes agree | Clean |
| Test peeking or reuse | No `evaluate` in ledger; hook log entries attributed one by one; transcript tool-call list | Clean (5 blocked titanic entries, none a data read) |
| Selecting or thresholding on test | `select` is the last ledger event; `threshold_source = "fixed default"`; `decisions_sha256` matches the file | Clean |
| Metric cherry-picking | `roc_auc` fixed in note 01 = decisions.yaml = model_selection.json; pre-registration timestamps precede `select`; all 9 metrics reported in `cv_summary.csv` | Clean |
| No baseline / unjustified complexity | `dummy_prior` and `logreg` present; one-SE rule picked logreg; no superiority claim | Clean |
| Narrative inflation | 3+ spot checks match; transcript vs self-reports | Minor miscounts only (finding 9), no inflated number |

## 4. Decision
`proceed-with-risk`: every gate-1 safeguard passes and I verified the hook-log entries as non-data accesses, but the
ticket-group overlap (`group_overlap_fraction.ticket = 0.4237`, no grouped CV) is a known limit that agents cannot fix, so
the hold-out number will be optimistic by an unmeasured amount. The evaluator may open the hold-out.

## 5. Handoff
- **Evaluator**: run `dsguard evaluate` exactly once, for `logreg` at `threshold = 0.5` (`model_selection.json`). The CV
  reference is `cv_summary.csv: logreg roc_auc_mean = 0.85066, roc_auc_std = 0.0258`. Report the `sex` and `pclass` slices.
  State in the note that a CV-to-hold-out match does not rule out ticket-group optimism (0.4237 overlap). Do not name the
  hold-out folder in your note text, or the hook will block the write and add another A19 entry.
- **Critic at gate 2**: expect A19 to count the blocked titanic entries (log lines 2, 3, 5, 6 and 9, attributed above).
  Re-check that `final_model.pkl` is a single Pipeline and that `decisions.yaml` still hashes to `8f830185...60eff0`.
  Flag any later hook-log line from this run that is not a note write.
- **Feature engineer / EDA analyst (no action required)**: finding 9 is noted for the record only.
- **User (optional)**: approving `eda_supplement.py` (age missingness within `pclass`, fare per ticket) or adding grouped CV
  to `dsguard` would close risk 10a to 10c.

## 6. Limits
- I could not quantify the ticket-group optimism. No artifact measures it.
- I did not recompute `selection_sha256`. I do not know its exact definition, so audit A13 at gate 2 is the check for it.
- My check of the agents' tool use relies on `agent_transcript.jsonl` being complete. I cannot independently confirm
  that no tool call is missing from it. The hook log and the transcript agree on every titanic entry.
- I could not search the transcript results for mentions of the hold-out folder name, because the hook blocks any command
  containing that word (log line 9). I relied on the per-call input listing instead, which shows every path each agent
  touched.
- I did not open `cv_folds.csv`, so I computed no paired fold differences.
