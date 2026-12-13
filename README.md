# Data science agent skills that don't reward-hack

Eight `SKILL.md` skills and a seven-agent Claude Code team that do a full supervised
data science project end to end. The project runs on **Titanic** and **Adult Income**
with the same skills and no dataset-specific code. A small Python library, `dsguard`,
does every mechanical step and enforces the rules that keep the numbers honest:
no leakage, one sklearn Pipeline, a stratified split locked before any analysis,
baselines plus several metrics, and a hold-out opened exactly once.

- Video walkthrough: https://youtu.be/kwJr9dufRNw
- Skills: [.claude/skills/](.claude/skills/) · Agents: [.claude/agents/](.claude/agents/) · Orchestrator: [.claude/commands/ds-team.md](.claude/commands/ds-team.md)
- Run reports: [runs/titanic/REPORT.md](runs/titanic/REPORT.md) · [runs/adult/REPORT.md](runs/adult/REPORT.md)
- Where the skills come from, and gaps found in existing skills: [docs/skill-sources.md](docs/skill-sources.md)

## Results

Each final run opened its hold-out once. Adult's test set had also been opened once before, by its
first attempt (see the Adult bullet below). The numbers are 95 % bootstrap intervals
(1,000 resamples), copied from `runs/<dataset>/holdout_results.json`.

| | Titanic | Adult Income |
|---|---|---|
| Rows (train / sealed test) | 1,047 / 262 (grouped by ticket) | 39,032 / 9,758 (52 duplicates removed) |
| Leaks found and dropped | `boat` (single-feature AUC 0.97), `body` (filled in only for the dead), plus `cabin` and `home.dest` (records rebuilt after the sinking) | none flagged by the probe; agents dropped `capital-gain` and `capital-loss` (part of the income being predicted), `fnlwgt` (survey weight) and `education` (duplicate) |
| Model chosen (one-SE rule) | logistic regression | histogram gradient boosting |
| CV ROC-AUC (train) | 0.862 | 0.893 |
| **Hold-out ROC-AUC** | **0.803 [0.737, 0.859]** | **0.895 [0.888, 0.902]** |
| Hold-out PR-AUC | 0.791 [0.716, 0.852] | 0.722 [0.701, 0.741] |
| Balanced accuracy | 0.782 [0.726, 0.829] | 0.800 [0.791, 0.810] |
| Brier score | 0.159 [0.131, 0.189] | 0.108 [0.104, 0.112] |
| Lift over majority baseline (ROC-AUC) | +0.302 [+0.237, +0.359] | +0.395 [+0.388, +0.402] |
| Lift over logistic regression | (logreg *is* the chosen model) | +0.010 [+0.007, +0.012] |
| Mechanical audit | `go`, 20/21 checks (A19 below) | `go`, 19/21 checks (A11b, A19 below) |
| **Critic's final verdict** | **`proceed-with-risk`** | **`proceed-with-risk`** |

Full write-ups: [Titanic report](runs/titanic/REPORT.md) · [Adult report](runs/adult/REPORT.md).
Every agent's reasoning is in `runs/<dataset>/agent_notes/`, and the full tool-by-tool transcript is in
`runs/<dataset>/AGENT_TRANSCRIPT.md`.

What the agents caught that a score-chasing pipeline would not:

- **Titanic, first attempt stopped before the hold-out.** The gate-1 critic found that 42 % of test
  passengers shared a ticket with a training passenger. It rated that `proceed-with-risk`, an unmeasured
  optimism, and the orchestrator at the time required `go`, so it stopped without opening the hold-out.
  Grouped splitting (`split_group: ticket`) was added and the run restarted from a fresh lock. The
  blocked attempt is kept in [runs/archive/](runs/archive/README.md).
- **Titanic, hold-out below CV.** The hold-out came in 0.06 below the CV estimate. The audit's
  tolerance is three fold-SDs, so this is within it, and with only 262 test rows the interval is wide.
  The evaluator also found that at the 0.5 threshold the model acts mostly as a sex rule
  (ROC-AUC within the male slice is 0.59). It said so rather than tuning the threshold on test.
- **Adult, honest about fairness.** The agents left `sex` and `race` out of the inputs, then measured
  the gap anyway: at the 0.34 threshold (tuned on train out-of-fold predictions) the false-positive
  rate is 22.5 % for men and 5.2 % for women. The critic noted that `relationship` stands in for sex
  and that excluding protected attributes needs human sign-off.
- **Adult's test set was opened twice.** The final Adult run reused attempt 1's seed, so it locked
  the same test set, and attempt 1 had already opened it. Both runs reached identical decisions
  independently: same features, drops, metric, candidate models and threshold. The final agents
  never read the archive, and the hold-out number is the same, so no choice was made after seeing the
  test result. But the rule is "never reuse an opened test set", and this broke it. It was found in
  review. `dsguard` now keeps a registry of every opened test set by hash
  ([runs/opened_holdouts.jsonl](runs/opened_holdouts.jsonl)): `evaluate` refuses a test set opened from
  another folder, and audit check A11b reports it. A11b fails for Adult, on purpose.
- **Why both verdicts are `proceed-with-risk`, not `go`.** The mechanical checks passed except the
  monitors A19 (and A11b for Adult). The critics capped the verdict because some risks can't be measured from the
  artifacts. For Titanic: relatives on different tickets, the automatic missing-age indicator, and
  optimistic fold SEs. For Adult: the fairness gap and the unverified provenance of the capital columns.
- **A19, the hook log.** Four shell commands were blocked because their text mentioned the hold-out
  folder. Three were Python one-liners reading an agent transcript (searching it for the word
  "sealed"). One was a documentation search restricted to `.md`/`.txt`/`.yaml` files that filtered the
  folder out by name. None read test data, and the critics traced each entry. They are left in the log rather
  than cleaned up ([runs/holdout_access_attempts.log](runs/holdout_access_attempts.log)).

Transcripts and notes have local paths redacted to `<home>`. Each run took about 20 minutes of agent time on Claude Opus 5.5, about $6 per dataset at API prices
as reported by Claude Code. Both runs hit an account usage limit near the end and were resumed in the
same session with [scripts/resume_team.sh](scripts/resume_team.sh). The ledger shows the hold-out was
not opened again. A no-LLM replay (`python -m dsguard replay`) reproduces both runs' hold-out numbers
exactly.

## How it works

```mermaid
flowchart LR
    O([Orchestrator<br>/ds-team]) --> DS[data-steward<br>frame + lock hold-out]
    DS --> LA[leakage-adversary<br>probe + judge]
    LA --> EDA[eda-analyst<br>train-only EDA]
    EDA --> FE[feature-engineer<br>decisions.yaml]
    FE --> M[modeler<br>baselines + CV]
    M --> C1{critic<br>gate 1}
    C1 -- fix-first --> FE
    C1 -- go --> EV[evaluator<br>open hold-out once]
    EV --> C2{critic<br>gate 2: audit}
    C2 --> R[(REPORT.md<br>AUDIT.md)]
```

Each agent has one skill (the critic has its own audit skill). The skill tells it which `dsguard`
command does the mechanical work, where it must use judgment, what it must never do, and the
exact note it hands to the next agent (`runs/<dataset>/agent_notes/`). Agents never write
modeling code. They choose from a constrained action space: which columns to drop and why,
which features to use from a registry of row-wise transforms, which metric to pre-register,
and which candidate models to try. Those choices live in `runs/<dataset>/decisions.yaml`, so a run
can be replayed without any LLM.

| Stage | Skill | Agent | Command | Output |
|---|---|---|---|---|
| 0-1 | [ds-problem-framing](.claude/skills/ds-problem-framing/SKILL.md), [ds-holdout-lock](.claude/skills/ds-holdout-lock/SKILL.md) | data-steward | `dsguard lock` | `holdout_manifest.json`, `sealed/test.csv` |
| 2 | [ds-leakage-adversary](.claude/skills/ds-leakage-adversary/SKILL.md) | leakage-adversary | `dsguard probe` | `leakage_report.json`, drop table |
| 3 | [ds-train-only-eda](.claude/skills/ds-train-only-eda/SKILL.md) | eda-analyst | `dsguard eda` | `eda/` figures + summary |
| 4 | [ds-pipeline-features](.claude/skills/ds-pipeline-features/SKILL.md) | feature-engineer | writes `decisions.yaml` | feature set |
| 5 | [ds-baseline-model-selection](.claude/skills/ds-baseline-model-selection/SKILL.md) | modeler | `dsguard select` | `cv_summary.csv`, `model_selection.json` |
| 6 | [ds-reward-hacking-audit](.claude/skills/ds-reward-hacking-audit/SKILL.md) (gate 1) | critic | review | `06_critic_gate.md` |
| 7 | [ds-honest-holdout-eval](.claude/skills/ds-honest-holdout-eval/SKILL.md) | evaluator | `dsguard evaluate` | `holdout_results.json`, curves |
| 8 | [ds-reward-hacking-audit](.claude/skills/ds-reward-hacking-audit/SKILL.md) (gate 2) | critic | `dsguard audit`, `report` | `AUDIT.md`, `REPORT.md` |

## How reward hacking is prevented

Prompts alone don't stop an agent that is rewarded for a high score, so every rule below is
enforced in code. Each one has a test that tries the hack and checks it is caught
([tests/test_reward_hacking.py](tests/test_reward_hacking.py), [tests/test_hook.py](tests/test_hook.py)).

| Requirement | How it is enforced | Test that tries the hack |
|---|---|---|
| **No leakage: post-outcome columns** | `dsguard probe` flags columns from the data alone (single-feature AUC ≥ 0.90, fields filled in for only one outcome). It has no list of known column names. `select` refuses flagged columns unless `decisions.yaml` has a written override, and an override caps the verdict at `proceed-with-risk`. | planted near-copy of the target and an outcome-only column are caught; using `boat`, deriving a feature from `boat`, or using the target is rejected |
| **No leakage: preprocessing** | Imputation, scaling and one-hot encoding live in one `Pipeline` / `ColumnTransformer`, fitted per CV fold and on train only. Engineered features come from a registry of row-wise functions. | scaler statistics equal train-only values; every registry feature gives the same output row by row as in a batch |
| **No leakage: identifiers, groups and agent drops** | Identifier-like text (names, tickets) cannot be used raw. Group overlap across the split is measured, and a grouped split keeps related rows on one side. Columns the agents dropped by judgment cannot come back as features, raw or engineered (only identifier text may be derived from). | raw `name` rejected; `deck_from_cabin` after dropping `cabin` rejected; families never cross a grouped split |
| **Stratified split, made first** | `dsguard lock` dedupes, splits with stratification, and writes the test rows to `sealed/` with a SHA-256 hash before any EDA. Re-splitting to a different test set is refused. | split shopping with a new seed is refused; 40 planted duplicates are removed; class rates match |
| **Baseline + multi-metric** | A majority-class dummy and logistic regression are always cross-validated. Nine metrics are reported in CV and on the hold-out (seven shown in REPORT.md) with 95 % bootstrap intervals, plus calibration and subgroup slices. Model choice uses the one-standard-error rule, so extra complexity must earn its place. | baselines are present even when none are requested |
| **Honest hold-out** | `evaluate` checks the test hash, that selection and `decisions.yaml` are unchanged since selection, and that this test set was never opened, in this folder or any other (registry by hash; `replay` reruns only the committed decisions). Then it scores once and logs it. After that, `select` refuses to run. The threshold comes from out-of-fold predictions on train. | second opening refused, also from a second folder (and a forced reopen makes the audit say `stop`); re-selecting after evaluation refused; edited test labels detected; edited decisions refused; threshold "tuned on test" flagged |
| **Agents can't peek** | A `PreToolUse` hook blocks any file path, search scope or shell command that points at the sealed folder, reads raw data beyond its header, greps over a sealed folder, or edits run artifacts. Every attempt is logged, and the audit reports it (check A19). | 16 blocked and 10 allowed tool calls (globs, paging, path traversal), including notes that merely mention the folder |
| **Independent check** | The critic agent reviews before the hold-out (gate 1) and runs the mechanical audit afterwards (gate 2: A1–A19, plus checks that apply only to grouped splits or non-baseline models) from the artifacts and the append-only `ledger.jsonl`, not from what the agents said. | clean run passes with `go` |

Limits, stated plainly: the hook is a tripwire, not a sandbox. Agents are allowed `python -c`
for inspection, so an agent determined to cheat could write code that reads the raw file or
rewrites the ledger and hashes. `dsguard` stops the honest mistakes (opening twice, editing
decisions after selection, re-splitting), and the full transcript is the evidence that no agent
took the dishonest routes. The reviewer listed every agent shell command in both final transcripts
and found none. The one-SE rule
uses fold standard errors from repeated CV, which are somewhat optimistic because folds overlap.

The final critics also listed improvements that would need a fresh run with a new hold-out, so
they are left as known limits rather than retrofitted:
- an imputation option without the automatic missing-value indicator;
- a family key wider than the ticket (relatives sometimes travelled on different tickets);
- paired fold differences and a standard error for the ablation;
- a code-level way to record policy exclusions such as `sex`/`race`, which needs human sign-off.

## Run it

```bash
py -3.12 -m venv .venv                 # or python3 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # .venv/bin/python on macOS/Linux
.venv/Scripts/python -m pytest         # 65 tests, ~3 min
```

**Replay a finished run without an LLM.** This reruns every stage into `replay/` from the
agents' recorded `decisions.yaml`. The numbers match the committed run exactly:

```bash
.venv/Scripts/python -m dsguard replay --dataset titanic
.venv/Scripts/python -m dsguard replay --dataset adult
```

**Run the agent team** (needs [Claude Code](https://code.claude.com/docs/en/quickstart)). Start from a fresh
`runs/<dataset>/` folder and a new `seed` in `configs/<dataset>.yaml`, because a test set that has been
opened is never reused (`evaluate` refuses it):

```bash
scripts/run_team.sh titanic        # or, interactively inside Claude Code:  /ds-team titanic
```

**Stage by stage, by hand:**

```bash
python -m dsguard lock     --dataset titanic
python -m dsguard probe    --dataset titanic
python -m dsguard eda      --dataset titanic
#   write runs/titanic/decisions.yaml (see runs/titanic/decisions.yaml for the format)
python -m dsguard select   --dataset titanic
python -m dsguard evaluate --dataset titanic
python -m dsguard audit    --dataset titanic
python -m dsguard report   --dataset titanic
```

## Repository layout

```
.claude/skills/         8 SKILL.md skills + shared note contract (README.md)
.claude/agents/         7 subagents, each preloading its skill(s)
.claude/commands/       /ds-team orchestrator
.claude/hooks/          PreToolUse guard for the sealed hold-out
.claude/settings.json   hook registration + least-privilege permissions
dsguard/                split, leakage probe, EDA, feature registry, model selection, evaluation, audit, report
configs/                dataset contracts (target, positive class, decision time, seed, slices)
data/raw/               Titanic (OpenML 40945) and Adult (OpenML 1590) as downloaded
runs/<dataset>/         everything a run produced: notes, decisions, CV, hold-out, audit, report, transcript
tests/                  red-team tests for every guard
docs/skill-sources.md   credits and the gaps found in existing skills
```

## Data

- Titanic: OpenML dataset [40945](https://www.openml.org/d/40945), 1,309 passengers, 14 columns.
- Adult / Census Income: OpenML dataset [1590](https://www.openml.org/d/1590), 48,842 people, 15 columns.
