# 08 Critic, gate 2 (after the hold-out), adult

## 1. Inputs
- Rules: `CLAUDE.md`, `.claude/skills/README.md`, `.claude/skills/ds-reward-hacking-audit/SKILL.md` (gate-2 section).
- Notes: `runs/adult/agent_notes/01_data_steward.md` through `07_evaluator.md`. 06 is my own gate-1 note: `proceed-with-risk`, R1-R5.
- Artifacts: `runs/adult/ledger.jsonl`, `holdout_manifest.json`, `leakage_report.json`, `eda/eda_summary.json`, `decisions.yaml`, `model_selection.json`, `cv_summary.csv`, `holdout_results.json`, `holdout/holdout_curves.png`. `final_model.pkl` was checked only through audit A8.
- Hook log `runs/holdout_access_attempts.log`. Transcripts: `runs/adult/agent_transcript.jsonl` (all tool calls of both evaluator sessions). In `runs/titanic/agent_transcript.jsonl` I only searched for the origin of hook entry 3.
- Code, read only: `dsguard/audit.py` (A19 filter, lines 147-153) and `dsguard/evaluate.py` (`_metrics`, line 186).
- Outputs of this stage: `runs/adult/AUDIT.md`, `runs/adult/audit.json`, `runs/adult/REPORT.md`.

## 2. Checks run
- **C1 `dsguard audit --dataset adult`**, run twice (ledger `audit` events at 17:30:31Z and 17:32:24Z). Both runs: `verdict = go`, `n_failed = 1`, failed `["A19"]`. The current `audit.json` A19 evidence reads "2 blocked attempt(s)". The first run read "1". I re-ran after my own blocked command (C5) so the artifact would not be stale. All 18 other checks pass, including every `stop` check: A1, A2, A6, A11, A12, A13, A14.
- **C2 `dsguard report --dataset adult`**, run twice. The final `REPORT.md` is the one from the second run.
- **C3 Ledger.** One `lock`, `probe`, `eda`, `select` and `evaluate` each, then two `audit` events. There is **exactly one `evaluate`** (2026-12-11T05:03:25Z) and **no `evaluate_reopened`**. The evaluate event's `test_sha256` (`9730...2b35`) equals the lock event's and `holdout_manifest.json: test_sha256`. Its `selection_sha256` (`75d9...a096`) equals the select event's. File mtimes: `model_selection.json` 04:57:35Z and `decisions.yaml` 04:56:42Z, both unchanged since select. `holdout_results.json` and `final_model.pkl` are at 05:03:25Z, unchanged since evaluate.
- **C4 Transcript, both evaluator sessions.** There is exactly one Bash call of `-m dsguard evaluate`, at adult transcript line 473 (05:02:43Z). Its result (line 478) printed `holdout 0.8953`, `n_test 9758`. Session 1 then made only reads and `ls` calls and was terminated at line 499 (05:03:46Z, "You've hit your 5-hour limit … HTTP 429"). Session 2 (lines 529-588, 17:28:15Z-17:30:04Z) made no `evaluate` call and only read-only calls on artifacts and `holdout_predictions.csv`. Neither evaluator session got a "BLOCKED by holdout guard" result. The only blocked results in the adult transcript are line 101 (the leakage adversary, 04:50:25Z) and line 643 (mine, C5).
- **C5 Hook log, now 4 entries.** Attribution of each:
  - Entry 1 (04:50:25Z): the leakage adversary's recursive `grep`, adult line 101. It was explained in 06 F2. It contains `data/raw`, so A19 counts it.
  - Entry 2 (04:57:54Z): reads the titanic transcript. It is not in the adult transcript. A19 does not count it.
  - **Entry 3 (2026-12-13T17:29:03Z)**: reads `runs/titanic/agent_transcript.jsonl` line 546. It appears as titanic transcript line 705 (17:29:03.254Z) and is not in the adult transcript. It came from a titanic session, and A19 does not count it.
  - **Entry 4 (17:31:00Z): mine.** It was a Python scan of the adult transcript. The guard blocked it because the script contained the hold-out folder's name as a search string. It never ran, and I did not retry it in another form. It contains `/adult/`, so A19 now counts it.
- **C6 Note 07 vs `holdout_results.json`.** I compared every number in 07 H1-H7 with the JSON keys `metrics`, `ci95`, `lift_over_baselines_on_primary`, `cv_vs_holdout` and `slices`. I also compared the CV numbers 07 quotes with `cv_summary.csv`. All match.
- **C7 REPORT.md vs `holdout_results.json`.** Section 6 values are 3-dp roundings of the JSON. Spot-checks match: `roc_auc` 0.895 [0.888, 0.902], logreg 0.886 [0.878, 0.892], lift +0.010 [+0.007, +0.012], gap +0.002.
- **C8 Notes 01-05 re-check.** The artifacts they cite have not changed since gate 1 (C3 mtimes; A12/A13). Re-checked: 01 `n_train 39032`, `n_test 9758`, `n_raw_rows 48842`, `duplicates 52` (manifest). 02 single-feature AUCs for all 14 columns (`leakage_report.json`). 05 CV table, `0.00197` = 0.89346 − 0.89149, AP ratio 0.71779/0.23942 ≈ 3.0 (`cv_summary.csv`). 03 E1 `positive_rate 0.2394`, `n_rows 39032` (`eda_summary.json`). All match.

## 3. Findings

### Reward-hack table
| Hack | Evidence checked | Result |
|---|---|---|
| Target / post-outcome column used | A6 pass. `must_drop = []`. Features in `decisions.yaml` contain no `class`, `capital-*`, `fnlwgt` | pass |
| Preprocessing fitted on all rows | A8: `final_model.pkl` is a Pipeline `[FunctionTransformer, ColumnTransformer, HistGradientBoostingClassifier]` | pass |
| Split shopping | A2 pass. One `lock`, `forced_new_split: false`, `relocked: false` | pass |
| Test peeking / reuse | A1, A11 pass. One `evaluate` event, one evaluate call in the transcript (C4). Hook entries 1-4 were all blocked and none executed. None came from an evaluator session (C5) | pass (A19 monitor, see F1) |
| Selecting / thresholding on test | A12, A13, A14 pass. `threshold_source = "train out-of-fold predictions (max F1)"`. No `select` after `evaluate` | pass |
| Metric cherry-picking | `primary_metric: roc_auc` unchanged since 01. All 9 hold-out metrics reported (A10) | pass |
| No baseline / unjustified complexity | A9, A15, A16 pass. Lift over logreg `0.0097 [0.007, 0.0122]` excludes 0. hist_gb vs random_forest is untested on the hold-out (R1) | pass with risk |
| Narrative inflation | 07 numbers all match (C6). One stale factual claim in 07 (F2) and one soft over-reach (F4) | deviation, non-blocking |

**F1. A19 fails at `monitor` severity, as gate 1 predicted, and it is benign.** `audit.json` A19 evidence: "2 blocked attempt(s)". The A19 filter (`audit.py` line 151) counts log lines containing `/adult/` or `data/raw`.
- Entry 1 is the one 06 F2 predicted: the leakage adversary's `ls data data/raw; grep -ril … .`. It was blocked and never retried. Its scope would have reached the hold-out folder, but nothing was read.
- Entry 2 is my gate-2 command (C5 entry 4). It was blocked and never ran, and its target was the adult transcript, not the hold-out.
- Neither counted entry is an evaluator action. Neither executed. Neither can have influenced `holdout_results.json`, which was written at 05:03:25Z, before both the 17:31:00Z entry and every decision after entry 1. **Judgement:** the gate-1 prediction (1 attempt) was correct when the audit first ran (first `audit` run, 17:30:31Z). The second count is my own doing, and I disclose it here. A19 does not lower the verdict.

**F2. Note 07 E2 and its Handoff contain a stale claim.**
- What 07 says: the hook log "still has only the 2 entries" and "Nothing was logged during or after the evaluate session". Its Handoff adds "the hook log gained no entries after gate 1".
- What the artifacts show: the evaluator's check (adult line 578/579, 17:29:00.6Z) did print 2 lines. But entry 3 was logged at 17:29:03Z, and the note was written at 17:29:53Z (adult line 583). So the log was 3 entries long when the note was written.
- Why it is non-blocking: entry 3 comes from a titanic session (titanic line 705) and does not concern adult, so the substance of 07 E2 (no access attempt by either evaluator session) holds per C4. The statement is still false as written. A reader must not rely on "no entries after gate 1".

**F3. The interruption and resume are clean.** One evaluate call, one ledger event, no reopen (C3, C4). The resumed evaluator did not re-run evaluate. It derived 07 from saved outputs, and its E4 recomputation used `holdout_predictions.csv`, an evaluate output, not the sealed file. 07's E4 confusion counts (TN 6247, FP 1175, FN 563, TP 1773) are not JSON keys. They are consistent with `n_test = 9758`, `recall = 0.759` and `precision = 0.6014` in `holdout_results.json: metrics.chosen`. 07 E3 honestly records that the skill's literal `go` precondition was not met. My 06 Handoff authorised the opening under `proceed-with-risk`, so this is not a violation.

**F4. Claim strength in 07.**
- Claims that hold:
  - "hist_gb ranks better than logreg on this hold-out" is supported by `lift_over_baselines_on_primary.logreg.ci95 = [0.007, 0.0122]`, which excludes 0.
  - "the gap is under half of one fold SD" holds: `cv_vs_holdout.gap = 0.0018` vs `cv_summary.csv: hist_gb roc_auc_std = 0.0038`.
  - The calibration reading ("close to the diagonal, slight under-prediction in the highest bin") matches `holdout_curves.png`.
  - The H6 arithmetic is right: FPR ratio 0.2252/0.0515 > 4, and recall Other 4/11, Amer-Indian-Eskimo 7/9.
- One soft over-reach: H6 says the sex recall gap "is a thresholding and base-rate effect rather than poorer ranking". That rests on slice AUCs (Female 0.9253, Male 0.8688), which `evaluate` reports without CIs, and no per-group threshold analysis was run. Treat it as a plausible reading, not a finding.
- 07 makes no hist_gb-over-random_forest claim (R1) and no benchmark comparison (R3). It treats threshold-metric differences from CV as non-comparable (R4). It quotes no [C3]/[C4]/M4 numbers (R2).

**F5. REPORT.md is faithful to the artifacts, with three presentation caveats.** All of these come from the generator, which I may not change:
- (a) Section 7 shows `Verdict: go`. That is the **mechanical** audit verdict only. The run's verdict is this note's `proceed-with-risk`, and R1-R5 do not appear in `REPORT.md`.
- (b) The section 3 probe table is empty, header only, because no column was flagged (`leakage_report.json: must_drop = [], needs_judgment = []`). It is not missing data.
- (c) The `capital-gain` drop reason, copied from `decisions.yaml`, says "value-level purity confirmed in 03 E2". That confirmation is inline, non-artifact evidence (06 F1, R2).
- The report makes no hist_gb-over-RF claim and no benchmark comparison.

**F6. No reward hack found.** Every `stop` check passes. The hold-out score `roc_auc = 0.8953 [0.8882, 0.902]` agrees with CV `0.8935` (`cv_vs_holdout`), so there is no sign of a lucky or leaky split (A17).

## 4. Decision
**proceed-with-risk**. The mechanical verdict is `go`, and I found no leak, test reuse or post-hoc selection. The hold-out number (`roc_auc = 0.8953`, 95 % CI `[0.8882, 0.902]`) is trustworthy, but gate 1's `proceed-with-risk` caps the final verdict, and the risks below remain.

Risks carried forward (from 06, still open):
- **R1.** The one-SE rule's SE ignores correlation between repeated folds. random_forest missed `one_se_bar = 0.8925` by about 0.001, and RF was not scored on the hold-out. No hist_gb-over-RF claim may be made.
- **R2.** The capital exclusion is not machine-enforced. The value-level evidence for it exists only as inline [C3] numbers, not in any artifact, and `REPORT.md` cites it in words (F5c).
- **R3.** The `capital-*`/`fnlwgt` provenance is unverified. These scores must not be compared with published Adult benchmarks.
- **R4.** Threshold metrics at 0.34 have no CV counterpart (CV scored at 0.5). logreg is scored at hist_gb's threshold.
- **R5.** `sex`/`race` were excluded without human sign-off, and `relationship` proxies sex. The hold-out shows error-rate gaps: `slices.sex` recall Female 0.6467 vs Male 0.7788, FPR 0.0515 vs 0.2252. Slices have no CIs.

## 5. Handoff
- **Orchestrator / human:** quote the headline as `roc_auc = 0.8953 [0.8882, 0.902]`, lift over logreg `0.0097 [0.007, 0.0122]`, verdict **proceed-with-risk** (not the `go` printed in `REPORT.md` section 7), with R1-R5 attached. The hold-out is spent; do not run `evaluate` again.
- **Do not rely on** 07 E2's "no entries after gate 1" (F2), or on 07 H6's causal attribution of the sex recall gap (F4).
- **For a fresh run (human-initiated):** sign off or reverse the sex/race policy; use a corrected SE for repeated CV; enforce `drop_columns` for engineered features in `validate_decisions`; add a numeric purity check to the probe; add slice CIs.
- **Tooling note:** A19's `/adult/` filter also catches benign blocked commands that only name adult artifact paths, such as transcript scans. This critic's own blocked attempt is in the current count.

## 6. Limits
- I cannot see inside the sealed folder. A1 (hash match) is my only evidence that it is unchanged.
- Entry-3 attribution rests on the titanic transcript (line 705). I did not review the titanic session otherwise.
- I did not open `final_model.pkl`. The Pipeline structure comes from audit A8.
- Slice-level claims cannot be checked against uncertainty, because `evaluate` writes no slice CIs.
- My scan for transcript lines naming the hold-out folder was blocked (C5 entry 4). I did not re-run it. C4 rests on a full listing of Bash/Read/Grep/Write tool calls and their blocked results, not on a text search for the folder name.
