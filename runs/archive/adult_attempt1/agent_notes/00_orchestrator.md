# 00 — Orchestrator summary (adult)

## Timeline

| Step | Agent | Decision | Note |
|---|---|---|---|
| 0 | orchestrator | — | Pre-check: `runs/adult/` had no `ledger.jsonl` and no notes, so the run was fresh |
| 1 | data-steward | go | `01_data_steward.md` |
| 1b | data-steward (rename) | — | The orchestrator gave the wrong path (`01_data-steward.md`). The steward rewrote the note at the canonical name. The permission system refused deletion of the hyphenated copy, so it remains as a stale orphan (gate-1 F7: no contradiction) |
| 2 | leakage-adversary | go | `02_leakage_adversary.md` |
| 3 | eda-analyst | go | `03_eda_analyst.md` |
| 4 | feature-engineer | proceed-with-risk | `04_feature_engineer.md` |
| 5 | modeler | go | `05_modeler.md` (`dsguard select` run once) |
| 6 | critic (gate 1) | go | `06_critic_gate.md` (no fix-first rounds) |
| 7 | evaluator | proceed-with-risk | `07_evaluator.md` (`dsguard evaluate` run once, no reopen) |
| 8 | critic (gate 2) | proceed-with-risk | `08_critic_final.md` (audit 18/19 passed; A19 counts blocked hook entries, none of which read hold-out data) |

## Final verdict

**proceed-with-risk** (critic, gate 2).

## Summary

The leakage probe flagged nothing mechanically. On decision-time judgment, the leakage adversary dropped `capital-gain` and `capital-loss` (same-year income), `fnlwgt` (a post-survey sampling weight) and `education` (an exact duplicate of `education-num`). The feature engineer also removed `sex` and `race` as inputs as a policy choice, keeping them as slice columns only. The chosen `hist_gb` model scored hold-out roc_auc 0.8953, 95% bootstrap CI [0.8882, 0.902], with a paired lift over logistic regression of 0.0097 [0.007, 0.0122] (`holdout_results.json`). Because the capital columns were excluded, this result is not comparable with published Adult benchmarks. The main limitation is a large error-rate gap by sex at threshold 0.34 (male FPR 0.2252 vs female 0.0515), carried by `relationship` as a proxy and reported without slice confidence intervals. The model therefore suits aggregate or research use, not decisions about individuals.
