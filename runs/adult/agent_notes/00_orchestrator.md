# 00 Orchestrator: adult

## Timeline

| Step | Agent | Decision | Note |
|---|---|---|---|
| 0 | orchestrator | n/a | `runs/adult` had no ledger and no notes, so this was a fresh run. |
| 1 | data-steward | go | `01_data_steward.md`. The ledger has one `lock` (2026-12-11T04:48:55Z, `forced_new_split: false`). |
| 2 | leakage-adversary | go | `02_leakage_adversary.md`. The drop table is in the note. One grep was blocked by the hold-out hook and never ran. |
| 3 | eda-analyst | go | `03_eda_analyst.md`. Hypotheses H1–H11. Some numbers were computed inline and are not in any artifact (gate-1 R2). |
| 4 | feature-engineer | go | `04_feature_engineer.md`. `decisions.yaml` was written. `sex`/`race` were left out as inputs by agent policy. |
| 5 | modeler | go | `05_modeler.md`. One `select` (2026-12-11T04:57:35Z) chose hist_gb, threshold 0.34. |
| 6 | critic (gate 1) | proceed-with-risk | `06_critic_gate.md`. Risks R1–R5 carried forward. No fix-first rounds. |
| 7a | evaluator | (interrupted) | `dsguard evaluate` ran **once** (ledger 2026-12-11T05:03:25Z). The agent was then cut off by an account usage limit (HTTP 429) before it wrote its note. |
| — | orchestrator | resume | Resumed 2026-12-13. The ledger had one `evaluate` event and `holdout_results.json` existed. Note 07 was missing, so evaluate was **not** re-run. |
| 7b | evaluator (resumed) | proceed-with-risk | `07_evaluator.md` was written from the saved evaluate outputs only. The ledger still shows one `evaluate`. |
| 8 | critic (gate 2) | proceed-with-risk | `08_critic_final.md`, `audit.json`, `AUDIT.md`, `REPORT.md`. 18 of 19 checks pass. A19 (monitor) failed on 2 blocked hook attempts, neither from an evaluator and neither executed. |
| 8a | evaluator (correction) | proceed-with-risk | Gate 2 found an error in note 07: it said the hook log had no new entries. The evaluator corrected it and softened an overstated slice interpretation (H6). The numbers and decision are unchanged. |

## Final verdict

**proceed-with-risk**. This is the gate-2 critic's verdict, capped by gate 1. The mechanical `audit.json`/`REPORT.md` verdict is `go`, but that does not override the cap.

Carried risks:
- **R1:** the one-SE rule's SE understates the uncertainty, so there is no claim that hist_gb beats random forest.
- **R2:** the capital-gain/capital-loss exclusion is not enforced by code, and its evidence was computed outside any artifact.
- **R3:** where the capital columns and fnlwgt come from is unverified, so there is no comparison with published Adult benchmarks.
- **R4:** threshold metrics at 0.34 have no CV counterpart.
- **R5:** `sex`/`race` were left out without human sign-off, and `relationship` stands in for sex.

## Summary

The probe flagged no column, but decision-time review dropped four:
- `capital-gain` and `capital-loss`, because they are part of the same-year income being predicted;
- `fnlwgt`, because it is a survey weight the Census Bureau computes;
- `education`, because it duplicates `education-num` one to one.

By agent policy, `sex` and `race` were left out as inputs and kept only as slice columns. On the hold-out, which was opened once (n = 9,758), the chosen hist_gb scored roc_auc **0.8953 (95% CI [0.8882, 0.902])**. That is 0.0097 [0.007, 0.0122] above logistic regression, with a CV-vs-hold-out gap of 0.0018. The main limitation is uneven error rates by sex at the shared 0.34 threshold: recall 0.6467 (Female) vs 0.7788 (Male), false-positive rate 0.0515 vs 0.2252. The model also uses `relationship`, which stands in for sex, and dropping `sex`/`race` had no human sign-off.
