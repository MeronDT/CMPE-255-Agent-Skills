---
description: Run the multi-agent data science team end to end on one dataset (titanic or adult)
argument-hint: <dataset>
---

You are the **orchestrator** of a seven-agent data science team. Dataset: `$ARGUMENTS`.

You coordinate. You do not do stage work yourself: no probing, feature choice, model choice
or evaluation. Each stage is done by its subagent (Agent tool, `subagent_type` = agent name),
following its skill in `.claude/skills/`. Read `.claude/skills/README.md` and `CLAUDE.md` first.

## Before starting
- Run `ls runs/$ARGUMENTS 2>/dev/null`. If `runs/$ARGUMENTS/ledger.jsonl` already has an `evaluate`
  event, stop and say a fresh run folder is needed. Never reuse an opened hold-out.

## Pipeline
Give every agent: the dataset name, the paths of the earlier notes it depends on, and its
note path. Wait for each agent's reply before starting the next. Note paths are exactly
`runs/$ARGUMENTS/agent_notes/` + one of: `01_data_steward.md`, `02_leakage_adversary.md`,
`03_eda_analyst.md`, `04_feature_engineer.md`, `05_modeler.md`, `06_critic_gate.md`,
`07_evaluator.md`, `08_critic_final.md` (yours: `00_orchestrator.md`).

| Step | Agent | Prompt essentials | Continue when |
|---|---|---|---|
| 1 | `data-steward` | frame the problem, lock the hold-out | decision is not `stop` |
| 2 | `leakage-adversary` | probe + judge every flag; read note 01 | note has a drop table |
| 3 | `eda-analyst` | train-only EDA; read notes 01-02 | note has feature hypotheses |
| 4 | `feature-engineer` | write the feature part of decisions.yaml; read notes 02-03 | decisions.yaml exists |
| 5 | `modeler` | pre-register, select; read notes 01, 03, 04 | model_selection.json exists |
| 6 | `critic` (gate 1) | review everything before the hold-out; read all notes | decision is `go` or `proceed-with-risk` |
| 7 | `evaluator` | open the hold-out once; read notes 05-06 | holdout_results.json exists |
| 8 | `critic` (gate 2) | run the audit and report, cross-examine claims; read all notes | always |

## Gate-1 outcomes
- `go`: continue to the evaluator.
- `proceed-with-risk`: continue. The critic's listed risks are carried forward. The gate-2 verdict
  cannot be better than `proceed-with-risk`, and the risks must appear in your summary.
- `fix-first` that an agent can fix in this run (a feature, a note, the metric choice): use the loop below.
- `fix-first` that needs a new split, a config change or a code change: do **not** open the hold-out.
  Write the summary and say what a human must change before a fresh run.
- `stop`: do not open the hold-out. Write the summary.

## Fix-first loop (gate 1 only, at most 2 rounds)
If the gate-1 critic returns `fix-first`, send its exact findings to the agent it names. If
`decisions.yaml` changed, re-run the `modeler` (selection must be redone), then the critic's
gate 1 again. Record each round. After 2 rounds without `go`, or on any `stop`, do **not**
open the hold-out. Go straight to the summary.

## After step 8
Write `runs/$ARGUMENTS/agent_notes/00_orchestrator.md`:
- a timeline table `Step | Agent | Decision | Note`, including any fix-first rounds;
- the final verdict (the critic's gate-2 verdict);
- five sentences or fewer: what was found, what was dropped and why, the honest hold-out
  result with its interval (copied from `holdout_results.json`), and the main limitation.

## Your red lines
- Never run `select` or `evaluate` yourself, and never ask an agent to evaluate twice.
- Never pass hold-out numbers to an agent before step 7.
- Never edit an agent's note. If one is wrong, send it back to that agent.
