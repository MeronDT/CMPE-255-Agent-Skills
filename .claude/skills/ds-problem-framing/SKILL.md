---
name: ds-problem-framing
description: Turn a dataset and a vague goal into a precise prediction contract - target, positive class, unit of prediction, decision time, and what information exists at that moment. Use at the very start of a supervised tabular project, before any data is split or explored.
---

# Problem framing

## Mission
Write down, before touching the data, what is being predicted, for whom, and *when*.
Every later leakage judgment is made against the **decision time** you fix here: a column
is legal only if its value is known at that moment.

## Inputs
- `configs/<dataset>.yaml` (target, positive label, decision time, seed, slice columns)
- The raw file's header only: column names and dtypes. Do not profile values yet.

## Procedure
1. Read the dataset contract. Restate in your own words:
   - **Unit**: one row = one what? (a passenger, a census respondent)
   - **Target and positive class**, and the base rate if the contract gives it
   - **Decision time**: the moment the prediction would be made
   - **Who acts on it and how** (even for a teaching dataset, say what a real use would be)
2. Classify every column, from its name and the documented source, as
   `known-at-decision-time`, `unknown/after-outcome`, `identifier`, or `unclear`.
   This is a hypothesis list for the leakage adversary, not a final verdict.
3. Pick the evaluation stance:
   - Primary metric candidate. Use a ranking metric (`roc_auc`) when a threshold is
     not fixed. Use `average_precision` when positives are rare (< 20 %) and the positives
     are what matter.
   - Which subgroups need a separate look (`slice_columns`), and why.
4. Name what would make the project a **stop**: e.g. the target is not defined at
   decision time, or the only strong columns are recorded after the outcome.

## Judgment rules
- If the documentation for a column is missing, mark it `unclear`. Do not guess `known`.
- A famous dataset is not a safe dataset. Public versions often carry columns added
  after the fact (Titanic: lifeboat and body numbers).

## Red lines
- Do not compute statistics on any rows before the hold-out is locked.
- Do not choose the primary metric by looking at which one makes results look best.
  It is fixed now, and the modeler copies it unchanged.

## Output
Write `runs/<dataset>/agent_notes/01_data_steward.md` (shared six-section contract, see
`.claude/skills/README.md`). Include a column table:

| Column | Class (known / after-outcome / identifier / unclear) | Why |

The decision is `go` unless the target or decision time is undefined.
