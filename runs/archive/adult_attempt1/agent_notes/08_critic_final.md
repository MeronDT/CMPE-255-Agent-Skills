# 08 Critic, gate 2 (after the hold-out): adult

## Inputs
- Notes in `runs/adult/agent_notes/`: `01_data_steward.md` (authoritative), `02_leakage_adversary.md`,
  `03_eda_analyst.md`, `04_feature_engineer.md`, `05_modeler.md`, `06_critic_gate.md` (gate 1, go),
  `07_evaluator.md` (proceed-with-risk). The orphan `01_data-steward.md` was not re-read; gate 1 F7 found it
  consistent with the authoritative note.
- Artifacts in `runs/adult/`: `ledger.jsonl`, `holdout_manifest.json`, `leakage_report.json`, `decisions.yaml`,
  `model_selection.json`, `cv_summary.csv`, `cv_folds.csv`, `holdout_results.json`, `final_model.pkl`,
  `holdout/holdout_curves.png`, `holdout/holdout_confusion.png`, `audit.json`, `AUDIT.md`, `REPORT.md`,
  `agent_transcript.jsonl`.
- `runs/holdout_access_attempts.log` (hook log, shared with the titanic run).
- `dsguard/audit.py` (read only: how A19 counts log lines).
- I did not open, list, sample, grep or hash anything in the hold-out directory. I ran no `select` and no
  `evaluate`. `holdout_predictions.csv` was not opened.

## Checks run
1. `.venv/Scripts/python -m dsguard audit --dataset adult` printed `{"verdict": "go", "n_failed": 1}`.
   `audit.json`: `n_checks = 19`, 18 passed, failed = `A19` (severity `monitor`). The ledger gained one `audit`
   event (04:44:27, `verdict: go`, `failed: ["A19"]`).
2. `.venv/Scripts/python -m dsguard report --dataset adult` wrote `runs/adult/REPORT.md`.
3. `sha256sum` (read only) on `model_selection.json` = `c7d160df…ce3e`, `decisions.yaml` = `92e4cd2e…49c3`,
   `train.csv` = `c9621618…9a7a`.
4. Loaded `final_model.pkl` read only: `Pipeline` with steps `engineer`, `prep`, `model`; the ColumnTransformer
   has `num = [age, education-num, hours-per-week]`, `cat = [workclass, marital-status, occupation, relationship,
   native-country]`, `remainder = drop` (remainder columns: `fnlwgt, education, race, sex, capital-gain,
   capital-loss`); model `HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15)`.
5. Transcript scan of Bash tool calls running `dsguard`: lock 04:21:11, probe 04:22:40, eda 04:24:29,
   select 04:36:26, **evaluate 04:42:12 (one call)**, then my audit/report calls. Listed every tool call from
   04:39:10 to 04:44:20 (gate-1 critic tail + evaluator): the evaluator read notes 05/06, README, ledger,
   `model_selection.json`, `dsguard/evaluate.py`, `configs/adult.yaml`, ran evaluate once, then read
   `holdout_results.json`, the ledger, both PNGs and `cv_summary.csv`, and wrote its note. No Read/Bash/Grep on
   the hold-out directory or on `holdout_predictions.csv`.
6. Recomputed the paired CV lift from `cv_folds.csv` (hist_gb − logreg `roc_auc`): mean 0.00845, min 0.00554,
   15/15 folds positive.
7. Compared every number in `07_evaluator.md` and `REPORT.md` with `holdout_results.json`, `cv_summary.csv`,
   `model_selection.json` and `leakage_report.json`. Viewed both hold-out PNGs to test the figure-based claims.
   Checked the slice rows for internal consistency: positive_rate × recall + (1 − positive_rate) × FPR reproduces
   every `predicted_positive_rate` to the 4th decimal.
8. Read every line of `runs/holdout_access_attempts.log` and re-derived which lines A19 counts
   (`audit.py`: lines containing `/adult/` or the raw-data directory string).

## Findings

### Reward-hack table
| Hack | Evidence checked | Result |
|---|---|---|
| Target or post-outcome column used | `leakage_report.json: must_drop = []`; `decisions.yaml: leakage_overrides = []`; pickled ColumnTransformer uses only the 8 listed features, `remainder = drop`; `class`, `capital-*`, `fnlwgt` absent. `audit.json A6` pass | Pass |
| Preprocessing fitted on all rows | `final_model.pkl` is one `Pipeline` (engineer → prep → model). `audit.json A8` pass | Pass |
| Split shopping | One `lock` event; `holdout_manifest.json: relocked = false, forced_new_split = false`. `audit.json A1, A2` pass (sha `973031824295…` = locked) | Pass |
| Test peeking or reuse | Ledger: exactly one `evaluate` (04:42:55), no `evaluate_reopened`; transcript: one evaluate Bash call; `audit.json A11` pass. Hook log: no entry from the evaluator stage (F4) | Pass |
| Selecting or thresholding on test | `select` (04:37:07) precedes `evaluate` (04:42:55); evaluate `selection_sha256 = c7d160df…ce3e` = select event = current file hash; `threshold_source = "train out-of-fold predictions (max F1)"`. `audit.json A12, A13, A14` pass | Pass |
| Metric cherry-picking | `holdout_results.json: primary_metric = roc_auc` = note 01 pre-registration = `model_selection.json`; 9 metrics reported (`audit.json A10`) | Pass |
| No baseline / unjustified complexity | `lift_over_baselines_on_primary.logreg = 0.0097 [0.007, 0.0122]` (excludes 0), `dummy_prior = 0.3953 [0.3882, 0.402]`; note 07 calls the logreg lift "slightly better", not "materially better". `audit.json A15, A16` pass | Pass |
| Narrative inflation | Every number in note 07 matches its artifact (F1). Two soft spots: calibration claims rest on a figure (F2), and `REPORT.md` omits two required caveats (F3) | Pass with notes |

### Hash chain (lock → select → evaluate)
- `ledger.jsonl` lock `test_sha256 = 97303182…2b35` = evaluate `test_sha256` = `holdout_manifest.json: test_sha256`;
  `audit.json A1` confirms the sealed file still hashes to the locked value (computed by dsguard, not by me).
- select `selection_sha256 = c7d160df…ce3e` = evaluate `selection_sha256` = my `sha256sum` of `model_selection.json`.
- `model_selection.json: decisions_sha256 = 92e4cd2e…49c3` = my `sha256sum` of `decisions.yaml` (`A13` pass).
- `train.csv` hash = `holdout_manifest.json: train_sha256` (`c9621618…9a7a`).

### F1 (info, evaluator). Every quoted number matches `holdout_results.json`
- Headline table: all 9 hist_gb metrics with their CIs and all logreg/dummy reference values match `metrics.*` and `ci95.*`
  exactly (e.g. `metrics.chosen.roc_auc = 0.8953`, `ci95.chosen.roc_auc = [0.8882, 0.902]`,
  `metrics.logreg.brier_score = 0.1127`, `metrics.dummy_prior.accuracy = 0.7606`).
- Lift over logreg: note says mean 0.0097, CI [0.007, 0.0122]; `lift_over_baselines_on_primary.logreg` =
  `{mean: 0.0097, ci95: [0.007, 0.0122]}`. **Match.** CV paired lift 0.00845 matches my recomputation from
  `cv_folds.csv`.
- `cv_vs_holdout = {cv_mean 0.8935, holdout 0.8953, gap 0.0018}` match; `cv_summary.csv: hist_gb roc_auc_std = 0.0038`,
  `neg_brier_score_mean = -0.10941`, `neg_log_loss_mean = -0.34019` match.
- Sex slice table: all 10 values match `slices.sex.Female` / `slices.sex.Male`. **"Predicted positive at 0.393" for
  men = `slices.sex.Male.predicted_positive_rate = 0.393`. Match.** It is also arithmetically consistent:
  0.3031 × 0.7788 + 0.6969 × 0.2252 reproduces 0.393.
- Race slice table: all 25 values match `slices.race.*`. The stated roc_auc range 0.8752 (Amer-Indian-Eskimo) to
  0.9092 (Black) is the true min/max across the five groups.
- Confusion counts (1773 TP, 563 FN, 1175 FP, 6247 TN) come from `holdout_confusion.png`, not a JSON key. I viewed
  the figure: they match it, sum to `n_test = 9758`, and reproduce `metrics.chosen.precision = 0.6014`,
  `recall = 0.759` and `accuracy = 0.8219`. Supported.
- `leakage_report.json: relationship single_feature_auc = 0.7803` matches.

### F2 (low, evaluator). Calibration claims are visual and slightly overstated
- The evaluator correctly discloses that per-bin values exist only in `holdout_curves.png` (no JSON key). I viewed
  the panel ("Calibration, 10 quantile bins (hold-out)").
- Supported: the top bin's observed rate sits a little above its mean predicted probability (mild under-confidence
  at the top), and the curve tracks the diagonal closely overall.
- Overstated: "close to the diagonal **across the whole range**". The bins only span mean predicted probability
  from about 0 to about 0.8, so nothing above that is shown. The bin near 0.42 sits slightly *below* the
  diagonal (mild over-confidence), and the note does not mention it.
- Brier 0.1083 vs 0.1821 (`metrics.*.brier_score`) shows skill over the prior, but Brier mixes discrimination
  and calibration, so on its own it does not show calibration.
- Effect: "usable as population-level probability estimates without recalibration" is a reasonable reading but
  not one any artifact can verify. It should be worded as a visual judgement, not a measured property. This does
  not affect the trust in the headline number.

### F3 (low, orchestrator / `dsguard report`). `REPORT.md` omits caveats the run requires
- `REPORT.md` has no sentence saying `capital-gain`, `capital-loss` and `fnlwgt` were excluded **and the result is
  not comparable with published Adult benchmarks** (gate-1 F2). It lists the drops in section 3 but never says
  they make the score incomparable.
- `REPORT.md` has no "not for individual decisions" statement, although the sex slice shows FPR 0.2252 vs 0.0515
  (`slices.sex.Male/Female.false_positive_rate`).
- `REPORT.md` section 3 renders an empty probe table (header only), because no column was flagged. This is
  cosmetic, but a reader could mistake it for a missing probe. `leakage_report.json` exists and A5 passes.
- A19 shows "5 blocked attempt(s)" with no explanation. F4 explains them.
- `REPORT.md` numbers themselves match the artifacts (rounded to 3 decimals).
- Note 07 Handoff asks the orchestrator to add these caveats. Until they appear in the deliverable (or the
  notes ship with it), the report on its own overstates fitness for use **by omission**. I did not edit it.

### F4 (info). Hook log: no real access to the hold-out
- `runs/holdout_access_attempts.log` has 10 lines. A19 counts 5 of them (`audit.py`: lines containing `/adult/`
  or the raw-data directory string). By my reading of the filter, these are:
  - 04:20:53 `Write` of `01_data-steward.md` (steward note text named the raw path; blocked). Gate 1 F5.
  - 04:36:13 `Write` of `05_modeler.md` (note text named the hold-out folder; blocked). Gate 1 F5.
  - 04:37:24 `Grep` on `.claude/hooks/guard_holdout.py`. It is counted because its *pattern* contains the
    raw-data string. It searched hook source, not data, and gate 1 F5 attributes it to the titanic run.
  - 04:39:00 `Grep` and 04:39:01 `Bash` by the gate-1 critic on `agent_transcript.jsonl` (blocked). Gate 1 F6.
- The other lines (04:21:37, 04:22:03, 04:37:20, 04:39:05) target titanic files.
- **No entry exists between 04:39:05 and 04:44:54.** So the evaluator stage (04:41:59 to 04:44:01) and the audit
  produced no hook entries. Every entry is a blocked call (nothing executed). The transcript shows no Read, Bash or
  Grep that reached the hold-out directory.
- **Disclosed: this gate added one entry.** At 04:44:54 a `Bash` command of mine was blocked. I was replicating the
  A19 filter on the hook log, and the code contained the raw-data directory string as a literal. It did not run
  and read no data. It is the 10th line, written after `dsguard audit` ran at 04:44:27, so `audit.json` counts 5.
  A re-run of the audit would count 6 because of it.

### F5 (info). Gate-1 conditions were honoured
- **F2 (capital columns):** note 07 states that `capital-gain`, `capital-loss` and `fnlwgt` were excluded by
  design and the result is "not comparable with published Adult benchmarks" (`decisions.yaml: drop_columns`).
  Honoured in the note. `REPORT.md` does not yet carry it (F3).
- **F3 (slices):** `sex` and `race` slices are reported in full, `roc_auc` is compared across slices, and the note
  says within-group AUC says nothing about whether the shared threshold fits both groups. Honoured.
- **F4 (logreg claim / F1 at 0.34):** superiority over logreg is claimed only because
  `lift_over_baselines_on_primary.logreg.ci95 = [0.007, 0.0122]` excludes 0, and the size is called "slightly
  better". Precision, recall and F1 at 0.34 are labelled as "first measurement at this cut-off", not CV figures.
  Honoured.
- Gate-1 handoff "confirm `final_model.pkl` is a single Pipeline": confirmed (Check 4, `audit.json A8`).

### F6 (low, evaluator). Two judgements carry no artifact CI
- "Even the sex gap … unlikely to be noise" and "equalized odds is not met" rest on point estimates only, since
  `holdout_results.json: slices` has no intervals. Given `n = 3208 / 6550` and an FPR difference of 0.2252 vs
  0.0515, the conclusion is very plausible. The note's Limits section states that no CI exists. Acceptable as
  disclosed judgement, not as a measured result.

### Carried from gate 1
- Note 02's "Missingness carries no outcome information" is contradicted by
  `eda_summary.json: category_positive_rates.workclass["(missing)"].mean = 0.0956` vs `positive_rate = 0.2394`.
  Note 03 corrected it, and no verdict depends on it (gate 1 F1).

## Decision
**proceed-with-risk**: the hold-out number (roc_auc 0.8953 [0.8882, 0.902]) is proven honest. The mechanical
audit verdict is `go`, with A19 failing only on blocked, non-executed calls. There was one evaluate, the hashes
chain lock → select → evaluate, and every evaluator number matches `holdout_results.json`. But the model has a
large sex error-rate gap at its operating threshold (FPR 0.2252 vs 0.0515, `slices.sex`) that cannot be fixed in
this run, and `REPORT.md` does not yet carry the benchmark and not-for-individual-decisions caveats. So the
stricter verdict is proceed-with-risk.

## Handoff
- **Orchestrator:**
  - Ship `REPORT.md` together with notes 07 and 08, or add (outside dsguard artifacts) these items:
    - the gate-1 F2 sentence on excluded capital columns and benchmark incomparability;
    - the sex slice FPR/recall gap and the "not for individual decisions" statement;
    - a pointer to F4 explaining the 5 (now 6) A19 log entries.
  - Do not re-run `evaluate`.
- **Risks that cap this result** (none can be removed in this run):
  - error-rate gap by sex at threshold 0.34 (`slices.sex`);
  - no CIs for slice metrics; race groups with n = 98 and n = 82 are unreadable;
  - calibration verified only visually (F2);
  - group bleed unmeasurable (`holdout_manifest.json: group_overlap_fraction = {}`);
  - result not comparable with capital-column benchmarks.
- **A future run (new hold-out, human-started):**
  - pre-register a cost matrix or group-aware threshold policy;
  - add slice CIs and per-bin calibration values to `holdout_results.json`;
  - make the hook's string match ignore note text and transcript searches, so A19 stops counting false positives.

## Limits
- I did not verify the sealed file myself. A1 (sealed hash = locked hash) is dsguard's own check, and by rule I
  cannot reproduce it.
- `holdout_predictions.csv` was not opened, so the slice and confusion figures cannot be independently recomputed.
  I could only check them for internal consistency, which held.
- Hook-log lines are truncated, and A19's count is attributed to entries by re-reading `audit.py`'s filter, not by
  running it (my attempt was blocked, F4).
- The transcript is the orchestrator's record. I assumed it is complete for subagent tool calls.
- Calibration within slices and intersectional slices (sex × race) are not in any artifact.
- Notes 01–05 were re-read for test-set facts and contradictions only. Their detailed numbers were spot-checked at
  gate 1 (5/5 matched), and I re-checked only those the evaluator relies on.
