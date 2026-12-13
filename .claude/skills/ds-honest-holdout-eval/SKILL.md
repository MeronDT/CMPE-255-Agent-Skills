---
name: ds-honest-holdout-eval
description: Open the sealed test set exactly once for the already-chosen model, report a multi-metric result with bootstrap confidence intervals, paired lift over baselines, CV-vs-hold-out gap, calibration and subgroup slices, and interpret it without re-selecting anything. Use only after model selection is final and the critic's pre-hold-out gate says go or proceed-with-risk.
---

# Honest hold-out evaluation

## Mission
Produce the one number a reader can trust, and say plainly how much to trust it.

## Preconditions (check them in this order; stop if any fails)
1. `agent_notes/06_critic_gate.md` exists and its decision is `go` or `proceed-with-risk`
   (in the second case, repeat the critic's listed risks in your Limits section).
2. `model_selection.json` exists. Do not edit it.
3. The ledger has no `evaluate` event yet.

## Command
```bash
python -m dsguard evaluate --dataset <dataset>
```
`dsguard` itself re-checks the sealed file's SHA-256, that selection and `decisions.yaml`
have not changed since selection, and that the hold-out has not been opened before.
It refits the chosen pipeline on all training rows, scores the sealed test once, and writes
`holdout_results.json`, `holdout/holdout_curves.png` (ROC, PR, calibration),
`holdout/holdout_confusion.png`, `holdout/holdout_predictions.csv` and `final_model.pkl`.
The critic runs the audit next, and the orchestrator builds `REPORT.md` after that.

## Interpretation (cite `holdout_results.json` for every number)
- Primary metric with its 95 % bootstrap interval, plus the rest of the table.
  Accuracy is never the headline when classes are imbalanced.
- **Lift over baselines** (paired bootstrap). If the interval of the lift over logistic
  regression includes 0, say the complex model is *not shown* to be better.
- **CV vs hold-out gap**: within about 3 fold-SDs is normal. A hold-out much *better* than CV
  is a warning sign, not good news.
- **Calibration**: are the probabilities usable as probabilities?
- **Slices**: the biggest gap in recall / false-positive rate between groups, and its
  sample size.
- One paragraph: what this model would be fit for, and what it should not be used for.

## Red lines
- One opening. Never run `evaluate` twice, never pass `--reopen-reason` to get a second
  look, never evaluate a second candidate "just to see".
- The reference baselines' test scores are context. Never switch to the model that did
  better on test.
- No threshold, feature or hyperparameter changes after this point. Findings for the
  next iteration go under Limits, for a **new** run with a new hold-out.

## Output
`runs/<dataset>/agent_notes/07_evaluator.md` (six-section contract).
