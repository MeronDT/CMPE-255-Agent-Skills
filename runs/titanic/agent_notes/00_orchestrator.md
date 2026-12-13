# 00 Orchestrator: titanic

## Timeline

| Step | Agent | Decision | Note |
|---|---|---|---|
| 0 | orchestrator | start | Fresh folder: no `ledger.jsonl`, no `evaluate` event. |
| 1 | data-steward | go | `01_data_steward.md`. Target `survived`; primary metric `roc_auc`. Stratified split grouped by `ticket` (1047 train / 262 test, ticket overlap 0.0). One `lock` event. |
| 2 | leakage-adversary | fix-first (until the drops are in `decisions.yaml`) | `02_leakage_adversary.md`. Drop: `boat`, `body`, `name`, `ticket`, `cabin`, `home.dest`. Only `title_from_name` comes from `name`. No cabin features, no group survival rates. |
| 3 | eda-analyst | go | `03_eda_analyst.md`. Hypotheses H1–H6. An extra script was not approved, so some readings are approximate figure readings, labelled as such. |
| 4 | feature-engineer | proceed-with-risk | `04_feature_engineer.md`. Drop table copied, `leakage_overrides: []`. Flags the pipeline's automatic age-missing indicator. |
| 5 | modeler | go | `05_modeler.md`. `roc_auc` registered before the run. One `select` event. Chosen `logreg`. |
| 6 | critic (gate 1) | proceed-with-risk | `06_critic_gate.md`. No fix-first items. Carries R1, R2, R3 (see below). No fix-first rounds were needed. |
| 7 | evaluator | proceed-with-risk | `07_evaluator.md`. Hold-out opened once (one `evaluate` event, 2026-12-11T05:01:25). |
| 8a | critic (gate 2) | interrupted | Ran `dsguard audit` (ledger `audit` event 05:03:15: mechanical `go`, failed `A19`) and generated `AUDIT.md`/`REPORT.md`, then stopped on an account usage limit (HTTP 429) before writing its note. |
| 8b | orchestrator | resume | 2026-12-13: ledger and notes checked. Steps 1–7 complete with notes. One `evaluate` event, so the hold-out is spent and no re-evaluation was allowed. Gate 2 restarted from the existing audit artifacts. |
| 8c | critic (gate 2, resumed) | proceed-with-risk | `08_critic_final.md`. Audit not re-run: 18/19 pass, A19 (`monitor`) failed on hook-log entries that read no data. Ledger unchanged afterwards (6 events, 1 `evaluate`). |

## Final verdict

**proceed-with-risk.** This is the gate-2 critic's verdict. Gate 1's risks cap it, even though the mechanical audit said `go`.

Carried risks:
- **R1:** the fixed pipeline adds an age-missing indicator to `age` (`missingness_auc = 0.5451`).
- **R2:** relatives on different tickets may cross the split and the CV folds. This was not measured.
- **R3:** the CV SE is optimistic (repeated folds, no SE for the ablation). No claim that `logreg` beats `random_forest` or that the engineered features are proven.

## Summary

The leakage probe found post-outcome fields: `boat` (single-feature AUC 0.9714) and `body` (outcome-only). These were dropped with the identifiers `name` and `ticket`. `cabin` and `home.dest` were also dropped, because their missingness predicts survival and suggests the records were rebuilt after the disaster. Grouped CV picked logistic regression on boarding-time features plus title, family size, `is_alone` and log fare (CV ROC-AUC 0.8615). The single hold-out opening gave ROC-AUC **0.8026, 95% CI [0.7373, 0.8586]** (`holdout_results.json`, n_test = 262), +0.3019 over the prior baseline. The main limitation is that the hold-out came in below CV (gap −0.0589), and the model at the 0.5 threshold acts mostly as a sex rule with weak ranking within each sex (male-slice AUC 0.5919). R1–R2 are also unmeasured, so the result is honest but not ready for individual-level use.

## Human follow-ups (from `08_critic_final.md`)

1. Change the evaluator skill's precondition to allow `go` or `proceed-with-risk`, matching ds-team and the critic skill.
2. Add an option to impute without a missing-value indicator (R1).
3. Add a family or surname grouping key for the split and folds, in a fresh run (R2).
4. Report paired fold differences and an SE for the ablation (R3).
5. Make the hook log per dataset, or tag each entry with dataset and agent. Match the paths actually opened, not command text. (A19 false positives.)
6. Have `REPORT.md` show the capped verdict and the risks. Label "±" as the fold std. Hide the zero lift-over-logreg row.
7. Fix the stale archive path in the `configs/titanic.yaml` comment.
