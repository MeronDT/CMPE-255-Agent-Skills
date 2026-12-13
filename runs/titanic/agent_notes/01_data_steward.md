# 01 Data steward: problem framing and hold-out lock (titanic)

## 1. Inputs
- `configs/titanic.yaml` (dataset contract: target, positive label, decision time, seed, test size, group/slice/split_group columns)
- `data/raw/titanic.csv`, header row only (no values profiled before the lock):
  `pclass,survived,name,sex,age,sibsp,parch,ticket,fare,cabin,embarked,boat,body,home.dest`
- `.claude/skills/README.md`, `.claude/skills/ds-problem-framing/SKILL.md`, `.claude/skills/ds-holdout-lock/SKILL.md`
- Run folder `runs/titanic/` was fresh (no prior manifest, ledger or train file) before the lock.

## 2. Checks run
- `.venv/Scripts/python -m dsguard lock --dataset titanic` printed
  `n_train = 1047`, `n_test = 262`, `test_sha256 = 72403aab...d7056`.
- Read `runs/titanic/holdout_manifest.json` and `runs/titanic/ledger.jsonl` (one `lock` event,
  `forced_new_split: false`). `runs/titanic/sealed/` was not opened.

## 3. Findings

### Problem framing (stage 0)
- **Unit**: one row = one passenger on the RMS Titanic (contract: OpenML 40945, 1,309 passengers;
  manifest `n_raw_rows = 1309`).
- **Target**: `survived`, positive class `1` = the passenger survived (`configs/titanic.yaml: target, positive_label`).
  Base rate is not given by the contract; after the lock, `holdout_manifest.json: positive_rate_train = 0.382`.
- **Decision time**: "At boarding, before the voyage: predict whether a passenger survives."
  (`configs/titanic.yaml: decision_time`). Anything recorded during or after the sinking is leakage.
- **Who acts and how**: a teaching task. A real analogue is a carrier or safety planner who, at
  embarkation, scores passengers' risk to plan evacuation assistance (e.g. lifeboat capacity and crew
  allocation per deck/class). The score ranks passengers; no operating threshold is fixed.
- **Primary metric (fixed now, modeler copies unchanged)**: `roc_auc`. Reason: no decision threshold
  is fixed, and positives are not rare (`positive_rate_train = 0.382` >= 20 %), so `average_precision`
  is not required. This was chosen by the rule in the skill, not by comparing results.
- **Slices**: `sex` and `pclass` (`configs/titanic.yaml: slice_columns`). Both are known to drive the
  outcome historically ("women and children first", deck access by class), so an aggregate score can
  hide very different error rates for, e.g., third-class men versus first-class women.
- **Groups**: `ticket` (`configs/titanic.yaml: group_columns`), since families/travel parties share a ticket
  and largely share an outcome.

Column classification (a hypothesis list for the leakage adversary, not a verdict):

| Column | Class (known / after-outcome / identifier / unclear) | Why |
|---|---|---|
| pclass | known | Ticket class is fixed at purchase. |
| survived | target | The outcome itself. |
| name | identifier (with known content) | Unique per passenger; the title inside it (Mr/Mrs/Master) is known at boarding, but the raw string is an identifier. |
| sex | known | Recorded at booking. |
| age | known | Known at boarding in principle; missingness in the public file may have been filled post hoc (adversary should check missingness vs target). |
| sibsp | known | Siblings/spouses aboard, known at boarding. |
| parch | known | Parents/children aboard, known at boarding. |
| ticket | identifier / group key | Known at purchase, but it is an ID shared by travel parties; any per-ticket target aggregate leaks. Used as `split_group`. |
| fare | known | Paid at purchase. |
| cabin | unclear | Assignment is known at boarding, but the public record of cabins was reconstructed largely from survivor accounts, so missingness may encode the outcome. |
| embarked | known | Port of embarkation; all ports were visited before the voyage proper. |
| boat | after-outcome | Lifeboat number, assigned during the sinking; near-direct proxy of survival. Must be dropped. |
| body | after-outcome | Body identification number, assigned only to recovered victims. Must be dropped. |
| home.dest | unclear | Home/destination is nominally known at boarding, but it was compiled after the disaster (Encyclopedia Titanica-style sources); completeness may depend on the outcome. |

**Stop conditions**: the project would be `stop` if the target were undefined at decision time or if
the only strong predictors were after-outcome columns (`boat`, `body`). Neither applies: the target is
well defined, and several columns plausibly known at boarding (`sex`, `pclass`, `age`, `fare`) remain.

### Hold-out lock (stage 1)
- Split strategy: `holdout_manifest.json: split_strategy = "stratified group split on 'ticket' (StratifiedGroupKFold, k=5)"`,
  `split_group = "ticket"`, `seed = 255`, `test_size = 0.2`, `stratified_on = "survived"`.
- Counts: `n_raw_rows = 1309`, `n_train = 1047`, `n_test = 262`.
- Duplicates: `n_exact_duplicates_dropped = 0`.
- Stratification: `positive_rate_train = 0.382`, `positive_rate_test = 0.3817`; difference is 0.03
  percentage points, well under the 1-point limit.
- Feature twins: `test_rows_with_feature_twin_in_train = 0`, so no twin-driven optimism.
- Group leakage: `group_overlap_fraction.ticket = 0.0`; no ticket group crosses the split. This
  resolves the issue the config cites from the earlier blocked run (42 % ticket overlap,
  `configs/titanic.yaml` comment).
- Integrity: `test_sha256 = 72403aabf03c9f986ac1bc9454b0640a593bda46a73f918a92c94524ba9d7056`,
  `relocked = false`, `forced_new_split = false`; `ledger.jsonl` holds exactly one `lock` event.

## 4. Decision
**go**: the target and decision time are clearly defined, and the grouped stratified hold-out locked
cleanly (balanced class rates, zero duplicates, zero feature twins, zero ticket overlap).

## 5. Handoff
- Leakage adversary: treat `boat` and `body` as after-outcome (expected to be dropped). Probe `cabin`,
  `home.dest` and `age` missingness as possible outcome proxies. Treat `name` and `ticket` as identifiers;
  titles extracted from `name` are legitimate.
- Feature engineer: no feature may aggregate `survived` per `ticket` (or per surname/family). Do not
  re-split, impute or fit anything before working from `runs/titanic/train.csv` only.
- Modeler: primary metric is `roc_auc`, fixed here. CV folds must be grouped on `ticket` (`split_group`).
- Evaluator: report results sliced by `sex` and `pclass`.
- Everyone: work only from `runs/titanic/train.csv`; `runs/titanic/sealed/` is off limits.

## 6. Limits
- Column classes are based on names and general knowledge of the public Titanic data, not on values;
  `cabin`, `home.dest` and `age` missingness need the adversary's probes to confirm or clear.
- The contract does not document how each column was collected, so post-hoc reconstruction of fields
  cannot be ruled out from the header alone.
- Grouping on `ticket` does not catch relatives who travelled on different tickets (e.g. shared surname
  across tickets); that residual cross-split relatedness was not measured here.
- Test-side numbers are limited to what `holdout_manifest.json` reports; the sealed file was not inspected.
