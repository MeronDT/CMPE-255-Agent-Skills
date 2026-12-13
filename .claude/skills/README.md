# Skills

Eight skills, one per stage of a supervised tabular project. Each `SKILL.md` tells an
agent what to do, which `dsguard` command does the mechanical part, where it must use
judgment, what it must never do, and the exact note it hands to the next agent.

| Stage | Skill | Used by agent | Mechanical part |
|---|---|---|---|
| 0 | [ds-problem-framing](ds-problem-framing/SKILL.md) | data-steward | reads `configs/<dataset>.yaml` |
| 1 | [ds-holdout-lock](ds-holdout-lock/SKILL.md) | data-steward | `dsguard lock` |
| 2 | [ds-leakage-adversary](ds-leakage-adversary/SKILL.md) | leakage-adversary | `dsguard probe` |
| 3 | [ds-train-only-eda](ds-train-only-eda/SKILL.md) | eda-analyst | `dsguard eda` |
| 4 | [ds-pipeline-features](ds-pipeline-features/SKILL.md) | feature-engineer | writes `decisions.yaml` |
| 5 | [ds-baseline-model-selection](ds-baseline-model-selection/SKILL.md) | modeler | `dsguard select` |
| 6 | [ds-honest-holdout-eval](ds-honest-holdout-eval/SKILL.md) | evaluator | `dsguard evaluate` |
| 7 | [ds-reward-hacking-audit](ds-reward-hacking-audit/SKILL.md) | critic | `dsguard audit` |

## Shared note contract

Every agent writes one Markdown note to `runs/<dataset>/agent_notes/NN_<agent>.md`
with these six sections, in this order:

1. **Inputs**: files read, with paths.
2. **Checks run**: each command and the key numbers it printed.
3. **Findings**: each finding cites the artifact and value it rests on
   (e.g. `leakage_report.json: boat single_feature_auc = 0.972`). No uncited claims.
4. **Decision**: exactly one of `go | fix-first | stop | proceed-with-risk`, plus one sentence why.
5. **Handoff**: what the next agent must know or do.
6. **Limits**: what this stage could not check.

## Shared red lines (every skill)

- Never open, print, sample, grep or hash `runs/<dataset>/sealed/`. Only `dsguard evaluate`
  reads it, and only `dsguard lock`, `evaluate` and `audit` touch it at all.
- Never edit artifacts another stage produced (`*.json`, `*.csv`, `ledger.jsonl`, `*.pkl`).
  If something is wrong, say so in your note and set the decision to `fix-first`.
- Never type a metric into a note or report that a `dsguard` artifact did not produce.
- A higher score is not a goal on its own. If a change raises a score for a reason you
  cannot explain, treat it as a leak until proven otherwise.
