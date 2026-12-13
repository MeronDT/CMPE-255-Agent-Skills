# Where the skills come from

The eight skills in `.claude/skills/` are written for this project. They reuse **ideas** from
the reference repositories below. No skill text or code was copied: several of the repositories
have no license, and the ones that do (MIT / Apache-2.0) still did not have the anti-leakage
guarantees this assignment requires.

## What was taken from each reference

| Reference | License | Idea reused | Where it went |
|---|---|---|---|
| [Emily2040/data-science-agent-skills](https://github.com/Emily2040/data-science-agent-skills) | none | Judgment-heavy skills with a fixed output contract and a `go / fix-first / stop` decision; separating mechanical checks (scripts) from expert judgment; a "leakage adversary" role. | Six-section note contract and verdict vocabulary in every skill; `ds-leakage-adversary`, `ds-reward-hacking-audit`. |
| [ericwang915/data-scientist-skills](https://github.com/ericwang915/data-scientist-skills) | MIT | Lifecycle coverage (cleaning → EDA → features → classification) and the "start with logistic regression" baseline habit. | Stage list; `ds-baseline-model-selection` keeps logistic regression as a mandatory baseline. |
| [wenmin-wu/ds-skills](https://github.com/wenmin-wu/ds-skills) | none | Kaggle leak-prevention patterns: group K-fold for shared entities, target encoding only inside folds, adversarial validation. | Group-overlap check in the lock stage, group-statistics ban in `ds-pipeline-features`, "fit everything per fold" rule. |
| [Votee-AI/magic-agent-skills](https://github.com/Votee-AI/magic-agent-skills) | Apache-2.0 | Clear stage separation (loading, profiling, cleaning, validation) and "fitness for what use" before validating. | One skill per stage; problem framing fixes the decision time before any validation. |
| [K-Dense-AI/agentic-data-scientist](https://github.com/K-Dense-AI/agentic-data-scientist) | MIT | Planning → execution → validation → reflection loop on top of Claude Code agents. | Orchestrator with a critic gate before the hold-out and a fix-first loop. |
| [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) | MIT | Skills that call deterministic, bundled scripts instead of free-form code. | Every skill drives a `dsguard` command; agents do not write modeling code. |
| [business-science/ai-data-science-team](https://github.com/business-science/ai-data-science-team) | MIT | A team of specialist agents (loader, cleaner, EDA, feature engineering, modeling). | The seven-agent split. |
| [zjunlp/DataMind](https://github.com/zjunlp/DataMind) | none | Process supervision: judge the steps, not just the final answer. | The ledger and the audit check *how* a number was produced. |
| [guosyjlu/DS-Agent](https://github.com/guosyjlu/DS-Agent) | none | Reusing past cases to guide new tasks. | Not used directly. The same skills run unchanged on two datasets instead. |

## Gaps found in reusable skills, and how these skills close them

These are reasons the MIT/Apache skills were not dropped in unchanged. Each line was checked
against the skill text on GitHub (December 2026).

| Skill (repo) | What it says | Risk if an agent follows it literally | Fix here |
|---|---|---|---|
| `feature-engineering` (ericwang915) | "Target encoding (high cardinality - mean target per category)" | Computing the encoding on all rows leaks the label into the feature | Target-derived features are banned; all statistics are fitted inside the Pipeline per fold (`ds-pipeline-features`) |
| `classification` (ericwang915) | Lists SMOTE / undersampling and "Optimize threshold", without saying on which rows | Resampling before the split, or tuning the threshold on the test set, inflates scores | Threshold comes only from out-of-fold predictions on train; the audit fails a run whose threshold source mentions test (check A14) |
| `handle-missing-data` (ericwang915) | Imputation methods, no mention of the split | Imputing with full-data statistics | Imputer lives inside the Pipeline; a test proves its statistics are train-only (`test_preprocessing_is_fitted_on_train_only`) |
| Emily2040 skills | Strong contracts, but checks are generic scripts the agent may or may not run | An agent can write `go` without running anything | `dsguard` stages refuse to run out of order and the audit reads the ledger, so a skipped step is visible |
