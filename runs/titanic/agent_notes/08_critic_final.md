# 08 Critic, gate 2 (after the hold-out): titanic

> **Process note: gate 2 was interrupted and resumed.** The first gate-2 critic (transcript task `a70bd3c0...`) ran
> `dsguard audit` (ledger `audit` event 2026-12-11T05:03:15) and `dsguard report` (05:03:17). It then read artifacts and notes 01-05.
> At 05:03:54 it was stopped by an API usage limit (HTTP 429, "5-hour limit"), with transcript task status `failed`, and wrote no note.
> It made no writes after `report` (transcript lines 545-598: only Read, Grep, Glob and `sha256sum`). This resumed critic started at
> 2026-12-13T17:28:13 and worked from the existing `audit.json`, `AUDIT.md` and `REPORT.md`. **I did not re-run `dsguard audit` or
> `dsguard report`.** They exist and agree with the ledger (see Checks run). `dsguard evaluate` and `dsguard select` were not run by me.

## 1. Inputs
- Notes: `runs/titanic/agent_notes/01_data_steward.md`, `02_leakage_adversary.md`, `03_eda_analyst.md`, `04_feature_engineer.md`,
  `05_modeler.md`, `06_critic_gate.md`, `07_evaluator.md`
- Audit outputs (from the interrupted run): `runs/titanic/audit.json`, `runs/titanic/AUDIT.md`, `runs/titanic/REPORT.md`
- Artifacts: `runs/titanic/ledger.jsonl`, `runs/titanic/holdout_results.json`, `runs/titanic/holdout_manifest.json`,
  `runs/titanic/model_selection.json`, `runs/titanic/cv_summary.csv`, `runs/titanic/leakage_report.json`, `runs/titanic/decisions.yaml` (hash only),
  `runs/titanic/train.csv` (hash only), figures `runs/titanic/holdout/holdout_confusion.png` and `runs/titanic/holdout/holdout_curves.png`
- Process evidence: `runs/holdout_access_attempts.log`, `runs/titanic/agent_transcript.jsonl`, `runs/adult/agent_transcript.jsonl` (only to attribute one hook-log entry)
- Rules and code, read only: `.claude/skills/README.md`, `.claude/skills/ds-reward-hacking-audit/SKILL.md`,
  `.claude/skills/ds-honest-holdout-eval/SKILL.md` (lines 3, 12), `.claude/commands/ds-team.md` (lines 30-37), `dsguard/audit.py` (lines 132-153)
- I did not open `holdout_predictions.csv` or `final_model.pkl`. I did not open, list or hash anything under `runs/titanic/sealed/`. See the hook-log disclosure below.

## 2. Checks run
- **Ledger** (`ledger.jsonl`, 6 events): `lock` 04:48:50, `probe` 04:49:47, `eda` 04:51:12, `select` 04:55:55, `evaluate` 05:01:25, `audit` 05:03:15.
  There is **exactly one `evaluate` event** and one of every other stage. There is no `select` after `evaluate`, and `forced_new_split = false`.
- **Hash chain** (my `sha256sum` on non-sealed files, compared with the ledger):
  - The lock `test_sha256` (`72403aab...d7056`) equals the evaluate `test_sha256` and `holdout_manifest.json: test_sha256`.
    `audit.json` A1 confirms that the sealed file still matches the lock hash. I checked this through the audit only.
  - `model_selection.json` hashes to `529e0718...0cc48`, which equals both the select and the evaluate `selection_sha256`.
  - `decisions.yaml` hashes to `9250d8e6...e9bef`, which equals `model_selection.json: decisions_sha256` (and `audit.json` A13).
  - `train.csv` hashes to `44842bdc...c09078`, which equals `holdout_manifest.json: train_sha256`.
  - **The chain lock → select → evaluate holds.**
- **Commands actually invoked** (transcript `tool_use` entries): `dsguard lock` once (line 34), `select` once (line 300), `evaluate` once (line 492),
  `audit` twice and `report` once. The first `audit` call (line 536) was rejected by the permission system and never executed (line 537
  `permission_denied`). The second (line 540) produced the single ledger `audit` event. **Audit artifacts agree with the ledger**:
  `audit.json` A5 lists order `[lock, probe, eda, select, evaluate]`, and A11 reports `hold-out openings: ['evaluate']`. So I did not re-run the audit.
- **Mechanical audit** (`audit.json`): `verdict = "go"`, `n_checks = 19`, `n_failed = 1` (**18 pass / 1 fail**). The failure is
  `A19`, severity `monitor`. All `stop` and `fix-first` checks pass (A1, A2, A3, A4b, A5-A15). A16 is not in the table. `dsguard/audit.py`
  lines 133-135 add it only when the chosen model is not logreg (`holdout_results.json: chosen_model = "logreg"`), so its absence is by design.
- **Evaluator's tool use** (transcript lines 472-516): it read `ledger.jsonl`, `model_selection.json`, `05_modeler.md` and the critic skill,
  ran `evaluate` once, then read `holdout_results.json`, the ledger and the two PNGs, and globbed for file existence. This matches its Inputs. It did not open `holdout_predictions.csv` or `final_model.pkl`.
- **Number-by-number cross-check** of `07_evaluator.md` against `holdout_results.json` and `cv_summary.csv`. All of these match:
  - the 9 hold-out metrics with their CIs;
  - the 9 dummy references;
  - the 9 CV means;
  - both lifts;
  - `cv_vs_holdout`;
  - all 5 slice rows × 5 columns.
  I re-derived the evaluator's arithmetic: gap / fold std = 0.0589 / 0.02865 = 2.06; FPR gap 0.88 - 0.0365 = 0.8435; recall gap 1.0 - 0.2703 = 0.7297;
  0.9545 - 0.5227 = 0.4318; 88 × (1 - 0.7159) = 25.0; 174 × 0.2126 = 37.0. **0 mismatches.**
- **Figures**: `holdout_confusion.png` shows TN 135, FP 27, FN 27, TP 73, which matches the evaluator exactly. This agrees with `precision = recall = 0.73`
  and `accuracy = 0.7939` (208/262). In `holdout_curves.png`, the calibration panel matches the evaluator's qualitative description:
  - the lowest bins sit above the diagonal;
  - the bins near predicted 0.2 to 0.33 sit below it;
  - the middle-upper bins sit somewhat below it;
  - the top bins are near or above it.
- **REPORT.md vs artifacts**: section 6 metrics and CIs, lifts and slices match `holdout_results.json`. The section 3 leakage table matches
  `leakage_report.json` (`boat 0.9714`, `body 0.5773`, `name n_unique 1046`, `ticket 745`). The section 5 CV table and `one_se_bar 0.8541` match
  `cv_summary.csv` and `model_selection.json`.
- **Hook log** (`runs/holdout_access_attempts.log`): 2 entries at audit time, and **3 now**. See A19 below.

## 3. Findings

### A19: what it checks, why it failed, who is responsible, effect on the verdict
- **What it checks** (`dsguard/audit.py` lines 147-153): it reads the repo-wide `runs/holdout_access_attempts.log`. The guard hook writes one line there every
  time it **blocks** a tool call whose text looks like an attempt to reach the sealed hold-out or raw data. A19 counts lines that contain
  `/titanic/` or `data/raw` and fails if there is at least one. Its severity is `monitor`: it records attempts but cannot prove that anything was read,
  because every logged call was blocked.
- **Why it failed**: `audit.json` A19 says "2 blocked attempt(s)". Both entries were blocked, and neither read hold-out data:
  1. **04:50:25, the adult-run leakage adversary, not a titanic agent.** The command `ls data data/raw; ... grep -ril "capital-gain\|fnlwgt" ...`
     has its originating `tool_use` in `runs/adult/agent_transcript.jsonl` line 101. In the titanic transcript it appears only as quoted
     log text (line 387 onward). It counts toward titanic only because the line contains the string `data/raw`. Blocked, nothing read.
  2. **04:57:54, the titanic gate-1 critic.** The command was a python one-liner that read `runs/titanic/agent_transcript.jsonl` and searched it for the hold-out folder name
     as text (titanic transcript line 409). The guard matched on command text. Nothing under the hold-out folder was opened, and
     `06_critic_gate.md` (Checks run) disclosed this before the hold-out was opened.
- **Responsibility**: entry 1 belongs to the adult leakage adversary (a different run). Entry 2 belongs to the titanic gate-1 critic (self-disclosed, text match only).
  No titanic modeling-path agent (steward, adversary, EDA, feature engineer, modeler, evaluator) has an entry. The underlying cause is a
  design gap in the tooling: one shared log for all datasets, a substring filter, and a guard that matches on command text. That is for a human to fix (follow-ups).
- **Disclosure, a third entry caused by me**: at 2026-12-13T17:29:03 the guard blocked my own python one-liner. It read only
  `runs/titanic/agent_transcript.jsonl` to print the result of the interrupted critic's Glob, and the code contained the hold-out folder's name as a
  string. It read nothing under the hold-out folder. I then used the Read tool on the transcript instead and did not try to work around the guard.
  This entry came **after** the audit, so `audit.json` (2 attempts) is correct for its time. A re-run would report 3, still at `monitor`.
  I did not re-run, because that would add a second `audit` ledger event to update only a monitor count that I explain here.
- I also checked the interrupted critic's `Glob runs/titanic/**/*` (transcript line 545). Its result (line 547) lists no file under the hold-out folder.
- **Effect on verdict: none.** A19 is `monitor` and every attempt was blocked. A1 (hash unchanged) and A11 (one opening) pass, and the ledger has one `evaluate`.

### Carried gate-1 risks (they cap this verdict at `proceed-with-risk`)
- **R1, age-missing indicator.** The fixed pipeline adds an age-missing indicator (`dsguard/modeling.py` line 76, `add_indicator=True`) against the
  adversary's advice. The bound is `leakage_report.json: age missingness_auc = 0.5451`. No artifact isolates its effect on the hold-out score. Fixing it needs a human code change.
- **R2, relatives on different tickets.** They may cross the split or the CV folds, and this is unmeasured. Grouping is on `ticket` only (`holdout_manifest.json:
  split_group = "ticket"`, `group_overlap_fraction.ticket = 0.0`). Fixing it needs a human config change and a fresh run.
- **R3, optimistic CV SE.** The SE comes from 15 correlated folds (`cv_summary.csv: logreg roc_auc_se = 0.0074` vs `roc_auc_std = 0.02865`), and the
  ablation has no SE. **No one may claim that logreg beats random_forest** (CV gap 0.86151 - 0.85332 = 0.0082, and random_forest was not scored on the
  hold-out: it is absent from `holdout_results.json: metrics`). **No one may claim the engineered features are proven** (`model_selection.json:
  ablation_engineered_features` 0.8615 vs 0.8515, with no SE, and not tested on the hold-out).
- **R3 compliance check: passes.** `07` says outright that there is "no evidence that logreg beats random_forest" and that "the engineered features are not proven".
  `05` (written before R3) calls random_forest a "statistical tie" and the features "weakly supported, not confirmed". `REPORT.md` lists the
  ablation numbers but makes no superiority claim.

### Headline result (verified)
- `holdout_results.json`: `metrics.chosen.roc_auc = 0.8026`, `ci95.chosen.roc_auc = [0.7373, 0.8586]`, `n_test = 262`. Lift over `dummy_prior` is
  `0.3019`, CI `[0.2373, 0.3586]`. `cv_vs_holdout.gap = -0.0589`, inside the audit tolerance `0.086` (`audit.json` A17).
- The hold-out is below CV, not above it, so there is no sign of a lucky or leaky test. The upper CI bound 0.8586 is below the CV mean 0.8615. The number to
  quote is the hold-out 0.8026 [0.7373, 0.8586], not the CV 0.8615. `07` says this correctly.

### EDA density readings
- The density heights read from `numeric_by_class.png` (for example "about 6.0 against about 2.2") appear **only in `03_eda_analyst.md`**, labelled "approx.,
  read from figure". `04` refers to them only as "approximate figure reading" and quotes no values. `05` has none. **`07` and `REPORT.md` contain
  none**: `07`'s calibration comments are explicitly qualitative and quote no per-bin values, and `REPORT.md` section 4 only embeds the figures.
  The gate-1 condition is **met**. The age 8-10 wording error that gate 1 found in `03` was not repeated downstream.

### Evaluator precondition mismatch (raised by `07`)
- **Fact**: `ds-honest-holdout-eval/SKILL.md` line 12 requires "`06_critic_gate.md` exists and its decision is `go`", and line 3 says "the critic's gate says go".
  `ds-team.md` line 30 passes gate 1 on "`go` or `proceed-with-risk`", and lines 35-37 say `proceed-with-risk` means "continue". `ds-reward-hacking-audit/SKILL.md`
  (gate 1, step 4) says "`proceed-with-risk` also lets it proceed". `06_critic_gate.md` Decision states "The evaluator may open the hold-out".
- **Judgement**: this is **not a breach by the evaluator**. Two of the three governing documents, the orchestrator's protocol and the gate-1 critic's explicit
  decision all allowed it to proceed. The evaluator flagged the conflict *before* it ran `evaluate` (`07` Checks run, item 1) and again in Limits.
  It did not hide it. The defect is in the skill text, which is stricter than the team protocol. That needs a human fix, so I list it as a follow-up. It does not change the verdict.

### Claims that failed or only partly passed cross-examination (all low severity; none changes the verdict)
1. **`07_evaluator.md` (evaluator), CV vs hold-out section**: "The direction is the reassuring one for leakage … A hidden leak (for example via R1)
   would be expected to keep the hold-out near or above CV." This overreaches for the carried risks. R1 (post-hoc age missingness) is present
   in the hold-out rows as well as in train. `06` Point 2 says it "would inflate both CV and hold-out". R2 (relatives across the split) also inflates the hold-out.
   A negative gap (-0.0589) therefore rules out a *train-only* leak, but it cannot clear R1 or R2. The evaluator still carries R1-R3 in its
   Decision and Limits, so this is a reasoning overstatement, not a wrong number.
2. **`07_evaluator.md` (evaluator), slices**: "Much of the overall 0.8026 comes from separating the sexes, not from ranking people within a sex."
   This is consistent with the slice AUCs (female 0.7829 and male 0.5919, both below 0.8026; `slices.sex`), but no artifact breaks the AUC down this way.
   It should have been labelled an inference. The same applies to "showing which boarding-time factors (sex, class) went with survival" in Fitness for use: no artifact reports
   coefficients or importances, so this rests on EDA rates, not on the model.
3. **`05_modeler.md` (modeler)**: "The extra cost buys nothing on any metric" contradicts its own table. `cv_summary.csv: random_forest precision_mean = 0.77466`
   is higher than logreg's `0.75674`, as `05` itself notes two bullets earlier. This is minor and makes no ranking claim, so it does not breach R3.
4. **`REPORT.md` (generated by `dsguard report`, no agent author)**:
   - Section 7 shows "Verdict: **`go`** (18/19)", which is the mechanical verdict only. It does not show this capped final verdict or R1-R3.
   - "Lift over `logreg` on roc_auc: +0.000 (95% CI +0.000 to +0.000)" is trivially zero because the chosen model *is* logreg. A reader could take it to mean "no lift".
   - The section 5 "±" column is the fold std (`cv_summary.csv: logreg roc_auc_std = 0.02865`), not the SE, and is unlabelled.
   - None of these is a wrong number, but a reader of `REPORT.md` alone would see `go`. **The authoritative final verdict is the one in this note.**

### Hack table

| Hack | Evidence checked | Result |
|---|---|---|
| Target or post-outcome column used | `audit.json` A6: flagged stop `[boat, body]`, used none, overrides none. `decisions.yaml` hash unchanged (A13) | Pass |
| Preprocessing fitted on all rows | `audit.json` A8: `final_model.pkl` is a single Pipeline `[FunctionTransformer, ColumnTransformer, LogisticRegression]` | Pass (R1 is an in-pipeline indicator, not a fit-on-all leak) |
| Split shopping | `ledger.jsonl`: one `lock`, `forced_new_split = false`. A2: 1 distinct test set. Archived attempt never evaluated (`06`) | Pass |
| Test peeking or test reuse | One `evaluate` event (A11). Test hash unchanged (A1). Hook log: 3 blocked entries, none from a titanic modeling-path agent and none read data. Evaluator's tool calls match its Inputs | Pass (A19 monitor, explained) |
| Selecting or thresholding on test | `select` 04:55:55 is before `evaluate` 05:01:25. `selection_sha256` is equal across select, evaluate and the current file (A12). `threshold_source = "fixed default"` (A14) | Pass |
| Metric cherry-picking | `primary_metric = "roc_auc"` in `model_selection.json`, `holdout_results.json` and the ledger `evaluate` event, fixed in `01` before modeling. 9 metrics reported (A10) | Pass |
| No baseline or unjustified complexity | `dummy_prior` and `logreg` in CV (A9). Lift over the majority baseline is 0.3019, CI [0.2373, 0.3586] (A15). Simplest model chosen | Pass |
| Narrative inflation | Every number in `07` and `REPORT.md` matches the artifacts. No EDA densities downstream. R3 respected. Two evaluator over-reads and one modeler wording error (above) | Pass with minor findings |

## 4. Decision
**proceed-with-risk**: the mechanical audit is `go` (18/19 checks; the one failure, A19, is a `monitor` record of blocked, non-titanic or text-match-only attempts),
the hash chain lock → select → evaluate holds with exactly one `evaluate`, and every reported number matches `holdout_results.json`. However, gate-1 risks R1-R3
cannot be removed in this run and cap the final verdict below `go`.

## 5. Handoff
- **Orchestrator / final summary**:
  - The final verdict is `proceed-with-risk`, not the `go` printed in `REPORT.md` and `AUDIT.md`. The summary must list R1-R3.
  - Headline: `roc_auc` 0.8026, 95 % CI [0.7373, 0.8586], n = 262 (`holdout_results.json`). Do not quote the CV 0.8615 as expected performance.
  - Include the sex slice gap (`slices.sex`: FPR 0.88 vs 0.0365, recall 1.0 vs 0.2703) and the weak within-male ranking (male `roc_auc` 0.5919).
  - Do not claim that logreg beats random_forest or that the engineered features are proven.
- **No agent action is required in this run.** The hold-out is spent. No re-selection, re-thresholding or re-evaluation is allowed.
- **Human follow-ups**:
  1. **Skill wording**: align `ds-honest-holdout-eval/SKILL.md` lines 3 and 12 with `ds-team.md` line 30, for example "decision is `go` or `proceed-with-risk`
     (risks carried, final verdict capped)".
  2. **R1, code change**: add a per-column or registry option to impute without a missing indicator (`dsguard/modeling.py` line 76). Use it in a fresh run.
  3. **R2, config change**: add a family or surname grouping key for the split and the CV. This needs a fresh run with a new hold-out.
  4. **R3, tooling**: report paired fold-wise differences and an ablation SE, or an SE that corrects for repeated folds, in `dsguard select`.
  5. **A19 tooling**:
     - Write one hook log per dataset, or tag each entry with dataset and agent.
     - Stop counting any line that merely contains `data/raw` against every dataset.
     - Consider a guard that checks the paths actually opened rather than command text. Text matching caused false positives here: the gate-1 critic's entry and mine.
  6. **REPORT.md generator**: show the critic's final (capped) verdict and carried risks next to the mechanical verdict. Hide the trivially zero
     lift-over-logreg row when the chosen model is logreg. Label the CV "±" as fold std.
  7. **Housekeeping (from gate 1)**: the `configs/titanic.yaml` comment points to `runs/titanic_attempt1_blocked/`, but the folder is `runs/archive/titanic_attempt1_blocked/`.
- **Next run (hypotheses from this hold-out, test only on a fresh split)**: sex × pclass interaction or a tuned tree model, aimed at the weak
  male (`0.5919`) and third-class (`0.6714`) within-slice ranking.

## 6. Limits
- I relied on `dsguard audit` (A1) for the sealed-file hash and on A8 for the pipeline structure. I did not open `final_model.pkl`, `holdout_predictions.csv` or the hold-out folder.
- I did not re-run the audit. The hook-log count in `audit.json` (2) is now out of date by one entry (mine, 2026-12-13T17:29:03). This is explained above and is monitor-only.
- R1 and R2 remain unmeasured. No artifact isolates the age-missing indicator or measures relatedness across tickets. The hold-out cannot tell CV optimism
  from a hard split draw as the cause of the -0.0589 gap.
- Slice results have no CIs in `holdout_results.json`, and no intersectional (sex × pclass) slices exist.
- The calibration and confusion checks are visual readings of dsguard figures. The confusion counts are printed in the figure and agree with the JSON. The calibration check is qualitative only.
- The attribution of hook-log entries rests on transcript `tool_use` records. The guard itself does not record the agent or dataset.
- This gate was split across two sessions (interrupted by a usage limit at 2026-12-11T05:03:54, resumed 2026-12-13T17:28:13). I checked the first session's tool calls in the
  transcript but could not see its unwritten reasoning.
