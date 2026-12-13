# First attempts

These are the team's first runs, kept as they finished. The final runs are in `runs/titanic/` and `runs/adult/`.

## titanic_attempt1_blocked

The run stopped after the critic's gate 1 and **the hold-out was never opened** (the ledger has
no `evaluate` event). The critic rated it `proceed-with-risk`, and the orchestrator at the time only
continued on `go`, so it stopped. The critic found that 42 % of test passengers shared a ticket (a family
or travel group) with a training passenger, so the random split and random CV folds would
overstate the score by an unmeasured amount ([agent_notes/06_critic_gate.md](titanic_attempt1_blocked/agent_notes/06_critic_gate.md)).
No agent may re-split, so the fix was a human decision.

What changed before the final run:

- `configs/titanic.yaml` now sets `split_group: ticket`. The hold-out and every CV fold keep each
  ticket group on one side (StratifiedGroupKFold), and the audit fails a run if a group crosses
  the split (check A4b).
- The orchestrator's gate policy was written out. `proceed-with-risk` continues with the risks
  carried forward; a fix that needs a new split or a config change halts for a human.

Because the hold-out was never opened, changing the split did not involve looking at any test
result. The final run started from a fresh folder with a fresh lock.

## adult_attempt1

A complete run, with gate-2 verdict `proceed-with-risk`: hold-out ROC-AUC 0.895 [0.888, 0.902]
for gradient boosting. The final Adult run used the same seed, so it **locked and opened the same test set
again**. The two runs' decisions are identical (features, drops, metric, models, threshold), and the
final agents never read this folder, but a test set should only be opened once. This was found in
review. `dsguard` now refuses it through a registry of opened test sets (`runs/opened_holdouts.jsonl`),
and audit check A11b flags the final Adult run.

## Row data removed

`train.csv`, `sealed/`, hold-out predictions and the fitted model were deleted from both folders.
Titanic's old random split put 221 of the final test rows into its `train.csv`, and any future agent
could have read their labels. Notes, decisions, ledgers, manifests and summary JSON are kept.

## Tooling fixes made after these attempts

- The hook used to block any tool call whose *text* mentioned the sealed folder or the raw data
  folder. That included agents writing notes that only named those paths. It now screens only
  file paths, search scopes and shell commands. `holdout_access_attempts_attempt1.log` shows the
  old false positives. The critics traced every entry and confirmed that none was a data read.
- The orchestrator now gets the exact note filenames. In attempt 1 it told the data steward
  `01_data-steward.md`, which left a stray copy in `adult_attempt1/agent_notes/`.
