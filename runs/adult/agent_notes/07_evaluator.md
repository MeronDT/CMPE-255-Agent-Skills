# 07 Evaluator: honest hold-out evaluation (adult)

## 1. Inputs
- `CLAUDE.md`, `.claude/skills/README.md`, `.claude/skills/ds-honest-holdout-eval/SKILL.md`
- Notes: `runs/adult/agent_notes/05_modeler.md`, `runs/adult/agent_notes/06_critic_gate.md` (gate-1 decision `proceed-with-risk`, risks R1-R5)
- Evaluate outputs, read only: `runs/adult/holdout_results.json`, `runs/adult/holdout/holdout_predictions.csv`, `runs/adult/holdout/holdout_curves.png`, `runs/adult/holdout/holdout_confusion.png`. `runs/adult/final_model.pkl` exists (I checked that it is present and did not open it).
- Selection artifacts, read only: `runs/adult/model_selection.json`, `runs/adult/cv_summary.csv`
- `runs/adult/ledger.jsonl`, `runs/holdout_access_attempts.log` (read in full again for the gate-2 revision, see E6)
- Code, read only: `dsguard/evaluate.py` (`_metrics`, `_bootstrap`, `_slices`, `_plots`, `evaluate`), to see how baselines, the bootstrap and slices are computed.
- I did not open, list or name the sealed folder in any command.

## 2. Checks run
- **E0 One opening, done in an earlier session.** `dsguard evaluate --dataset adult` ran **once**, in the earlier evaluator session that was interrupted. `ledger.jsonl` line 5 records it as `{"time": "2026-12-11T05:03:25+00:00", "stage": "evaluate", "chosen": "hist_gb", "primary": "roc_auc", "holdout_score": 0.8953}`. That session hit an account usage limit (HTTP 429) before it wrote this note. **I wrote this note afterwards from the saved outputs, and I did not run `evaluate` again** or any other command that reads the sealed folder.
- **E1 Ledger integrity.** `ledger.jsonl` has 5 events: lock → probe → eda → select → evaluate. There is exactly one `evaluate` event and no `evaluate_reopened` event. The evaluate event's `test_sha256` (`9730...2b35`) equals the lock event's. Its `selection_sha256` (`75d9...a096`) equals the select event's. So the hold-out file and the selection were unchanged when the hold-out was opened.
- **E2 Hook log (corrected after gate-2 review).** `runs/holdout_access_attempts.log` now has **4 entries**. The first draft said "still has only the 2 entries" because the `wc -l` I ran early in this session returned 2. Entry 3 was logged later, before the note was written, and entry 4 after it, so that statement was already out of date. All four were blocked, and none was executed:
  1. 2026-12-11T04:50:25Z: the leakage adversary's recursive `grep`, from the adult session. Explained in 06 F2.
  2. 2026-12-11T04:57:54Z: a read of `runs/titanic/agent_transcript.jsonl`, attributed in 06 F2 to another session.
  3. **2026-12-13T17:29:03Z:** a `.venv/Scripts/python -c` read of `runs/titanic/agent_transcript.jsonl` (`L[546]`). The command text concerns the titanic run. The gate-2 critic attributes it to a titanic session (titanic transcript line 705).
  4. **2026-12-13T17:31:00Z:** a `.venv/Scripts/python -c` read of `runs/adult/agent_transcript.jsonl`, lines 473-581. This came after my note was written. Its source is not identified in the material I have. It reads the adult transcript, so it most likely comes from the gate-2 review, but that is an inference.

  Neither new entry comes from my session. My only Bash calls were the predictions check with `ls` (E4) and the `wc`/`cut` of this log. Neither was blocked, and neither read a transcript. I did **not** confirm the sources of entries 3 and 4 against the transcripts. The hook blocked both of those transcript reads, so a read of my own would probably have been blocked and logged as a fifth attempt. For entry 3 I rely on the command text and the critic's citation. Matching the log text for the A19 patterns, only entry 1 (`data/raw`) and entry 4 (`/adult/`) contain them, so A19 should now count **2** attempts, not 1. `dsguard audit` gives the authoritative count.
- **E3 Preconditions, after the fact.** The skill requires (1) a gate decision of `go`, (2) `model_selection.json` present and unedited, and (3) no earlier evaluate event. (2) holds: the hash matched at evaluate time (E1). (3) held at 05:03:25: evaluate is the first event of its kind. (1) was **not met literally**: gate 1 decided `proceed-with-risk`, not `go`. Its Handoff authorised one evaluate with R1-R5 carried forward ("Evaluator: you may open the hold-out once with `dsguard evaluate`"). I record this deviation from the skill's literal precondition. I do not undo it, because the opening cannot be reversed and a second opening is forbidden.
- **E4 Outputs agree with each other** (read-only `.venv/Scripts/python` on `holdout_predictions.csv`, an evaluate output, not the sealed file). Row count equals `holdout_results.json: n_test = 9758`. ROC-AUC, AP and Brier recomputed from `p_chosen`, and ROC-AUC from `p_logreg`, equal the JSON values to 4 decimals. Confusion counts at 0.34 equal `holdout_confusion.png`: TN 6247, FP 1175, FN 563, TP 1773. This check only confirms that the files agree. I quote no number from it that the artifacts do not already show.
- **E5 Fixed settings.** `holdout_results.json: chosen_model = hist_gb`, `threshold = 0.34`, `threshold_source = "train out-of-fold predictions (max F1)"`, all equal to `model_selection.json`. No threshold, feature or model was changed after the hold-out was opened.
- **E6 Revised after gate-2 review.** At the gate-2 critic's request, relayed by the coordinator, I changed three things. (a) E2 and the Handoff now give the actual 4 hook-log entries and where each came from, replacing "only the 2 entries" and "no entries after gate 1". (b) H6 no longer states as fact that the sex and race recall gaps come from thresholding and base rates rather than poorer ranking. The per-group AUCs are consistent with that reading, but they have no CIs, so it is not established. (c) The A19 expectation in the Handoff is updated. No metric, finding count or decision changed. `evaluate` and `audit` were not run.

## 3. Findings

**H1. Primary metric.** `holdout_results.json: metrics.chosen.roc_auc = 0.8953`, `ci95.chosen.roc_auc = [0.8882, 0.902]` (95 % bootstrap). Secondary `average_precision = 0.7217`, CI `[0.7007, 0.7408]`, against a base rate of `metrics.dummy_prior.average_precision = 0.2394`.

Full hold-out table (`holdout_results.json: metrics`, `ci95`; n_test = 9758). Threshold metrics use 0.34 for **all three** models (`evaluate.py` `_metrics(y, p, thr)`), and 0.34 was tuned for hist_gb, not for logreg:

| metric | hist_gb (chosen) [95 % CI] | logreg [95 % CI] | dummy_prior |
|---|---|---|---|
| roc_auc | **0.8953** [0.8882, 0.902] | 0.8857 [0.8779, 0.8924] | 0.5 |
| average_precision | 0.7217 [0.7007, 0.7408] | 0.6958 [0.6747, 0.7167] | 0.2394 |
| brier_score | 0.1083 [0.1044, 0.1124] | 0.1127 [0.1087, 0.1167] | 0.1821 |
| log_loss | 0.3377 [0.3267, 0.3492] | 0.3511 [0.3407, 0.3629] | 0.5504 |
| balanced_accuracy @0.34 | 0.8003 [0.7908, 0.8101] | 0.7883 [0.7784, 0.7989] | 0.5 |
| precision @0.34 | 0.6014 [0.584, 0.6176] | 0.6067 [0.588, 0.6245] | 0.0 |
| recall @0.34 | 0.759 [0.742, 0.7773] | 0.7243 [0.7068, 0.7432] | 0.0 |
| f1 @0.34 | 0.6711 [0.6559, 0.6855] | 0.6603 [0.6445, 0.6753] | 0.0 |
| accuracy @0.34 | 0.8219 [0.8142, 0.8294] | 0.8216 [0.8142, 0.8294] | 0.7606 |

Accuracy is not the headline. The classes are imbalanced, and dummy_prior reaches 0.7606 by predicting no one positive.

**H2. Lift over baselines (paired bootstrap on roc_auc).**
- Over logreg: `lift_over_baselines_on_primary.logreg.mean = 0.0097`, `ci95 = [0.007, 0.0122]`. The interval excludes 0, so on this hold-out hist_gb ranks better than logistic regression. The gain is small in absolute terms. It agrees with the CV lift (`cv_summary.csv`: hist_gb `roc_auc_mean = 0.89346` vs logreg `0.88502`).
- Over dummy_prior: `mean = 0.3953`, `ci95 = [0.3882, 0.402]`. The model clearly carries signal.
- **R1:** random_forest was not scored on the hold-out, and I make no claim that hist_gb beats random_forest. In CV the two were a near-tie (`cv_summary.csv`: 0.89346 vs 0.89149), and the one-SE cut that excluded RF uses an SE that is too small (06 F4a).

**H3. CV vs hold-out gap (threshold-free metrics only).** `cv_vs_holdout: cv_mean = 0.8935, holdout = 0.8953, gap = 0.0018`. The CV fold SD is `cv_summary.csv: hist_gb roc_auc_std = 0.0038`, so the gap is under half of one fold SD. That is far inside the ~3-SD "normal" band. The hold-out is slightly *better* than CV, but by too little to be a warning sign: the CV mean 0.89346 lies inside the hold-out CI [0.8882, 0.902]. The other threshold-free metrics agree. AP is 0.7217 vs CV `average_precision_mean = 0.71779`. Brier is 0.1083 vs CV `-neg_brier_score_mean = 0.10941`. Log loss is 0.3377 vs CV `0.34019`. Each CV value lies inside the corresponding hold-out CI. logreg behaves the same way (hold-out 0.8857 vs CV 0.88502). I see no sign of overfitting to CV or of a lucky split.

**H4. Threshold metrics have no CV counterpart (R4).** Hold-out precision 0.6014, recall 0.759, F1 0.6711 and accuracy 0.8219 are at threshold 0.34. The `cv_summary.csv` threshold metrics are at sklearn's 0.5 cut (06 F4b). Differences between them, for example hold-out recall 0.759 vs CV `recall_mean = 0.58748`, come mostly from the different cut, and **I do not call them a generalisation gap.** At 0.34 the model flags TP 1773 + FP 1175 rows and misses FN 563 positives (`holdout_confusion.png`). Because logreg is scored at hist_gb's threshold, the threshold-metric comparison between the two models is not like for like. The threshold-free lift in H2 is the fair comparison.

**H5. Calibration.** The probabilities are usable as probabilities at the population level. Brier is 0.1083 [0.1044, 0.1124], better than logreg's 0.1127 and well below dummy's 0.1821. Log loss is 0.3377. `holdout_curves.png` (right panel, 10 quantile bins) shows the reliability curve close to the diagonal across the range, with at most a slight under-prediction in the highest bin. I read that off the plot only and quote no number for it. Calibration *within* sex or race slices was not produced by `evaluate`, so it is unknown.

**H6. Slices (`holdout_results.json: slices`, at threshold 0.34; no CIs are reported for slices).**

*Sex* (Female n = 3208, Male n = 6550):
| | positive_rate | predicted_positive_rate | recall | false_positive_rate | roc_auc |
|---|---|---|---|---|---|
| Female | 0.1094 | 0.1166 | 0.6467 | 0.0515 | 0.9253 |
| Male | 0.3031 | 0.393 | 0.7788 | 0.2252 | 0.8688 |

- Recall gap: Male 0.7788 vs Female 0.6467, a gap of about 0.13. Qualified women are missed more often.
- FPR gap: Male 0.2252 vs Female 0.0515, a gap of about 0.17. Men without the outcome are flagged more than four times as often.
- These gaps come with very different base rates (0.3031 vs 0.1094) and one shared cut. With a single global threshold, error rates tend to diverge when base rates differ, which is one possible cause of the gaps. That does not make them acceptable. The per-group AUCs (Female 0.9253, Male 0.8688) are *consistent with* reading the recall gap as a thresholding and base-rate effect rather than poorer ranking for women. But `holdout_results.json` gives no CIs for slice AUCs, so this reading is **not established**. A ranking difference cannot be ruled out from these artifacts.
- **R5:** `sex` is not a model input (`excluded_by_policy`, 06 F3), but `relationship` proxies sex (03 E3, confirmed in 06 G4). The model is **not sex-blind**, and the exclusion is no fairness guarantee. The statements above rest only on these slice metrics.

*Race* (smallest groups are tiny):
| group | n | positive_rate | recall | false_positive_rate | roc_auc |
|---|---|---|---|---|---|
| White | 8284 | 0.2536 | 0.7668 | 0.1739 | 0.8913 |
| Black | 999 | 0.1311 | 0.6718 | 0.0634 | 0.9092 |
| Asian-Pac-Islander | 295 | 0.2847 | 0.75 | 0.1185 | 0.8937 |
| Amer-Indian-Eskimo | 98 | 0.0918 | 0.7778 | 0.191 | 0.8752 |
| Other | 82 | 0.1341 | 0.3636 | 0.0423 | 0.9091 |

- Biggest recall gap overall: Amer-Indian-Eskimo 0.7778 vs Other 0.3636. Both groups are tiny. n × positive_rate gives about 9 and about 11 positives, so these recalls are roughly 7/9 and 4/11 and say almost nothing.
- Among groups large enough to read (n ≥ 999): recall is White 0.7668 vs Black 0.6718, a gap of about 0.10. FPR is White 0.1739 vs Black 0.0634, a gap of about 0.11. As with sex, the gaps line up with the base-rate difference (0.2536 vs 0.1311). The per-group AUCs (Black 0.9092, White 0.8913) are consistent with a threshold and base-rate effect, but without slice CIs that is not established either.
- Biggest FPR gap overall: Amer-Indian-Eskimo 0.191 (n = 98) vs Other 0.0423 (n = 82). These are small-sample values.
- `evaluate` reports no slice CIs. The error-rate gaps for sex and for White vs Black rest on hundreds to thousands of rows, but I cannot formally say which slice gaps, in AUC or in error rates, are beyond sampling noise.

**H7. What this model is fit for, and what it is not fit for.** hist_gb, trained without `capital-*`, `fnlwgt`, `sex` and `race`, ranks census respondents by their chance of income >50K with ROC-AUC 0.8953 [0.8882, 0.902]. Its probabilities are reasonably calibrated overall. That makes it fit for teaching and methods demonstrations, and for population-level analysis where a well-ranked, roughly calibrated score is needed. Its CV estimate held up on untouched data. It is **not fit** for decisions about individuals: credit, hiring, eligibility, pricing, or anything else where the 0.34 cut would allocate outcomes. The reasons are the error-rate gaps by sex (recall 0.6467 vs 0.7788, FPR 0.0515 vs 0.2252) and by race, the sex proxy through `relationship`, the fact that the 0.34 threshold rests on F1 as a stand-in for unknown real costs (05 Limits), and the 1994-era census source. **R3:** these scores must not be compared with published Adult benchmarks. Those benchmarks use `capital-gain`/`capital-loss`/`fnlwgt`, which this run dropped.

I quote no EDA inline numbers ([C3]/[C4]) or modeler M4 numbers (R2, 06 F1).

## 4. Decision
**proceed-with-risk**. The single, hash-verified opening gives a hold-out ROC-AUC of 0.8953 [0.8882, 0.902]. That is within half a fold SD of CV, and the paired lift over logreg excludes 0. The verdict stays capped by the gate-1 risks R1-R5, by the sex/race error-rate gaps, and by the skill's `go` precondition not being met literally (E3). The gate-2 corrections (E6) change none of this: the new hook-log entries were blocked and did not execute, and none comes from the evaluate session.

## 5. Handoff
- **Critic, gate 2 (`dsguard audit`):** the ledger has exactly one `evaluate` event (2026-12-11T05:03:25Z) and no reopen. Its hashes match lock and select (E1). The hook log now has **4** blocked entries (E2): two explained at gate 1 (06 F2), one at 2026-12-13T17:29:03Z that reads the titanic transcript (you attribute it to titanic transcript line 705), and one at 2026-12-13T17:31:00Z that reads the adult transcript and whose source I could not verify. Going by its patterns, A19 (`monitor`) should now count 2 attempts (entries 1 and 4), not 1. Please confirm the source of entry 4. `final_model.pkl` now exists for the single-Pipeline check. Note the E3 precondition deviation (gate `proceed-with-risk`, not `go`, with evaluate authorised by the 06 Handoff). Keep R1-R5 as caps.
- **Orchestrator (`REPORT.md`):** the headline is `roc_auc = 0.8953`, 95 % CI `[0.8882, 0.902]`, with lift over logreg `0.0097 [0.007, 0.0122]`. Do not lead with accuracy. Make no hist_gb-over-random_forest claim (R1) and no comparison with published benchmarks (R3). Do not present threshold-metric differences from CV as a generalisation gap (R4). Report the sex and race slice gaps with their n and the `relationship` proxy caveat (R5). Do not state that the slice gaps are "only" a base-rate effect, because slice AUCs have no CIs. Flag the race groups "Other" (n = 82) and "Amer-Indian-Eskimo" (n = 98) as too small to interpret. Quote no [C3]/[C4]/M4 numbers (R2).
- **Everyone:** the hold-out is spent. Do not run `evaluate` again, with or without `--reopen-reason`. Do not change the threshold, features or model in this run.

## 6. Limits
- I did not run `evaluate`. This note interprets the saved outputs of the one run at 2026-12-11T05:03:25Z. I cannot see the console output of that interrupted session. E4 shows that the saved outputs agree with each other.
- I did not verify the sources of hook-log entries 3 and 4 against the session transcripts. Transcript reads are what the hook blocked in those entries, so attempting one would probably add another logged attempt. The attributions rest on the command text, the timestamps and the gate-2 critic's report.
- Slice metrics have no confidence intervals, and slice calibration was not produced. Gaps for groups with fewer than about 300 rows cannot be separated from noise. Whether the sex and race recall gaps reflect ranking differences is unresolved.
- Threshold metrics at 0.34 have no CV counterpart (R4). logreg was scored at hist_gb's threshold, not its own.
- The reading of the calibration plot is visual only. `evaluate` writes no per-bin calibration numbers.
- **For a new run with a new hold-out (not this one):** have human sign-off on the `sex`/`race` policy and measure its cost. Consider group-aware threshold or fairness constraints fixed before opening the hold-out. Use a cost-based rather than F1 threshold if a real use case exists. Use a corrected SE for repeated CV, which may change the hist_gb vs random_forest choice (R1). Add slice CIs, including CIs for slice AUCs, and slice calibration to `evaluate`. Enforce `drop_columns` in `validate_decisions` for engineered features (R2).
