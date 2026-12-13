# 01 Data steward: problem framing and hold-out lock (titanic)

## 1. Inputs
- `configs/titanic.yaml` (dataset contract: target, positive label, decision time, seed, test size, group and slice columns)
- The raw CSV at `configs/titanic.yaml: raw_path`, header row only (one-line Read). No values were read or profiled before the lock.
- `runs/titanic/holdout_manifest.json` and `runs/titanic/ledger.jsonl`, produced by `dsguard lock`
- `dsguard/split.py` (read only, to confirm how the manifest keys are defined)
- `.claude/hooks/guard_holdout.py` (read only, to understand two blocked note writes, see Limits)

## 2. Checks run
- `.venv/Scripts/python -m dsguard lock --dataset titanic` printed `n_train = 1047`, `n_test = 262`,
  `test_sha256 = 8141c072dc61515472240e54f1c90cf79f8f697290391d54eb5321acb89deaf9`.
- Read `holdout_manifest.json`: `n_raw_rows = 1309`, `n_exact_duplicates_dropped = 0`,
  `positive_rate_train = 0.382`, `positive_rate_test = 0.3817`, `test_rows_with_feature_twin_in_train = 0`,
  `group_overlap_fraction.ticket = 0.4237`, `relocked = false`, `forced_new_split = false`.
- `ledger.jsonl`: exactly one `lock` event, with the same `test_sha256` as the manifest and `forced_new_split = false`.

### Problem framing (stage 0)
- **Unit**: one row is one passenger on the Titanic's 1912 maiden voyage (`configs/titanic.yaml: source` = OpenML 40945).
- **Target**: `survived` (`configs/titanic.yaml: target`), and the positive class is `1` = survived (`positive_label: 1`).
  The contract gives no base rate. After the lock, the train base rate is `holdout_manifest.json: positive_rate_train = 0.382`.
- **Decision time**: "At boarding, before the voyage: predict whether a passenger survives." (`configs/titanic.yaml: decision_time`).
  A column is legal only if its value was known when the passenger boarded.
- **Who acts on it and how**: this is a teaching dataset. In a real setting, a ship operator or safety planner would use
  a boarding-time risk score to see which passengers are least likely to reach a lifeboat (for example by deck, class
  or family situation) and to plan where to put crew help and how to direct passengers to boats. The score ranks people.
  It does not decide anything for one person by itself.
- **Primary metric (fixed now, the modeler copies it unchanged)**: `roc_auc`. No operating threshold is given, so a
  ranking metric fits. Positives are not rare (`positive_rate_train = 0.382`, above the 20 % cut-off for
  `average_precision`).
- **Slices** (`configs/titanic.yaml: slice_columns = [sex, pclass]`): the evacuation followed a "women and children
  first" rule, and access to the boat deck depended on class and deck, so both columns are expected to drive survival
  strongly. Per-slice results will show whether the model only learns "sex/class implies outcome" and whether its
  errors land unevenly on, for example, third-class men or first-class women. Age bands would be a useful extra slice
  (children), but they are not in the contract. I suggest them and did not add them.
- **Stop conditions**: (a) the target turns out not to be defined at decision time (it is defined: survival of the
  passenger on this voyage); (b) the only strong signal comes from columns recorded after the outcome (`boat`,
  `body`), so no honest model beats a sex/class baseline in a meaningful way; (c) a column judged `known` turns out to
  have been recorded or filled in after the sinking in a way that encodes the outcome (for example missingness).

### Column table (hypotheses for the leakage adversary, not verdicts)

| Column | Class (known / after-outcome / identifier / unclear) | Why |
|---|---|---|
| pclass | known | The ticket class is bought before boarding. |
| survived | (target) | The outcome being predicted. |
| name | identifier | It identifies a person. The title (Mr/Mrs/Master) is known at boarding, but the surname links family members, whose labels would leak through a group. |
| sex | known | Recorded at booking. |
| age | known (how it was recorded: unclear) | Age is known at boarding, but many ages in public versions were rebuilt after the sinking. Whether an age is missing may depend on survival. |
| sibsp | known | The number of siblings or spouses aboard is set by who boarded together. |
| parch | known | The number of parents or children aboard is set by who boarded together. |
| ticket | identifier | This is the group key (`configs/titanic.yaml: group_columns = [ticket]`). Families share one ticket. It must not be used as a raw feature or for per-ticket target statistics. |
| fare | known (group quasi-identifier) | It is paid before boarding. It is the price of the whole ticket, shared by the group, so together with pclass and embarked it can stand in for `ticket`. |
| cabin | unclear | A cabin is assigned at boarding, but the recorded values come largely from a recovered first-class deck plan and survivor accounts. The pattern of missing values may encode the outcome. |
| embarked | known | The port of embarkation is known at boarding. |
| boat | after-outcome | The lifeboat number is assigned during the sinking and is present almost only for survivors. This is the textbook leak. |
| body | after-outcome | The body identification number is assigned when a body was recovered, after death. |
| home.dest | unclear | Home and destination are known in principle, but the values were collected after the fact from biographical sources. Coverage may differ by outcome. There is no documentation in the contract. |

## 3. Findings
1. **The split is stratified correctly.** `holdout_manifest.json: positive_rate_train = 0.382` vs `positive_rate_test = 0.3817`.
   The gap is far below 1 point.
2. **There were no exact duplicates.** `holdout_manifest.json: n_exact_duplicates_dropped = 0`, `n_raw_rows = 1309`, and
   `n_train + n_test = 1047 + 262 = 1309`.
3. **There are no feature twins across the split, but this check is weak here.** `holdout_manifest.json: test_rows_with_feature_twin_in_train = 0`.
   `dsguard/split.py` computes twins over all non-target columns, including `name` and `ticket`, so the zero is almost
   guaranteed by the near-unique names. Once identifiers are dropped there could be twins, and this stage did not measure that.
4. **Ticket groups cross the split heavily.** `holdout_manifest.json: group_overlap_fraction.ticket = 0.4237`. About 42 % of
   test rows share a ticket with at least one training row. Families and travel parties tend to live or die together,
   so any feature that carries a group's training labels into test (ticket or surname target encoding, group survival
   rate, or a flexible model memorizing `fare` + `pclass` + `embarked` combinations) will inflate the hold-out score.
   No dsguard artifact measures how large that optimism is.
5. **The deployment question behind finding 4.** At the stated decision time (boarding), no passenger's outcome is known,
   so a real model would always predict for groups whose labels it has never seen. A grouped split by `ticket` would
   match that more closely. `dsguard lock` only makes a stratified random split (`dsguard/split.py: train_test_split(..., stratify=y)`),
   and re-splitting needs `--force-new-split`, which audit check A2 marks `stop`. Switching to a grouped split is therefore
   a change to the contract or the tooling, and only the user can authorize it. I did not re-split.
6. **The raw file carries two outcome-time columns** (`boat`, `body`), plus three columns of unclear provenance
   (`cabin`, `home.dest`, and how `age` was recorded). These come from the header and the documented source, not from values.

## 4. Decision
`proceed-with-risk`: the target, decision time and stratified hold-out are all sound, but 42 % of test rows share a
ticket with training rows (`group_overlap_fraction.ticket = 0.4237`), so the hold-out score is optimistic by an
unmeasured amount unless group-label leakage is strictly kept out. A grouped split, which would match boarding-time
deployment more closely, needs a contract or tooling change that only the user can approve.

## 5. Handoff
- **Leakage adversary**: probe `boat` and `body` first (expected after-outcome), then `cabin`, `home.dest` and the
  missingness of `age`, which are marked unclear. Treat `name` and `ticket` as identifiers.
- **Feature engineer**: do not use `ticket` as a raw feature. Build no per-ticket, per-surname or per-cabin target
  statistics (group survival rates), because 42 % of test rows have a ticket-mate in train. Treat `fare` as a group
  quasi-identifier, and prefer per-person fare (fare divided by group size, with the size counted on train only) to raw
  fare if fare is kept. Title from `name` is allowed. Surname is not.
- **Modeler**: the primary metric is `roc_auc`, fixed here. Do not change it. dsguard has no grouped CV, so be wary of
  high-capacity models whose CV gains could come from memorizing groups.
- **Evaluator / critic**: report per-slice results for `sex` and `pclass`. When reading the final number, take the
  ticket overlap into account. A gap between CV on train and the hold-out says little here, because both are random splits.
  `runs/holdout_access_attempts.log` has two entries from this agent. Both are blocked Write calls of this note, caused
  by the note's text naming the hold-out folder and the raw-data folder. Neither was a read of data (see Limits).
- **User (needs approval, not actionable by agents)**: consider whether the contract should switch to a grouped split
  on `ticket`. That needs a change to `dsguard` and the config, and a deliberate, documented re-lock.

## 6. Limits
- Column classes come only from the header and the public documentation of the source. No values, dtypes or
  missingness were examined, by design, before the lock, and I did not profile anything after it.
- I did not measure how optimistic the score is because of ticket overlap. No dsguard artifact quantifies it.
- The feature-twin count (0) includes identifier columns, so it does not show whether test rows have twins once
  `name` and `ticket` are dropped.
- Group overlap was checked only for `ticket` (the configured group column). Families split across tickets, linked by
  surname, are not covered.
- The locked hold-out file was never opened. Its row count, class rate and hash are taken from the manifest only.
- The holdout guard hook blocked two earlier Write attempts of this note. It matches any tool payload that contains
  the hold-out folder name or the raw-data path, and the note text named both. Those attempts are logged in
  `runs/holdout_access_attempts.log`. They were writes of this note only. No data file was read beyond the raw header.
