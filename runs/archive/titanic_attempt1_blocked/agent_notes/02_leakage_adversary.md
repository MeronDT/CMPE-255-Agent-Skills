# 02 Leakage adversary: titanic

## 1. Inputs
- `runs/titanic/agent_notes/01_data_steward.md` (column table, decision time, group-overlap warning)
- `configs/titanic.yaml` (`decision_time`, `target`, `group_columns = [ticket]`)
- `runs/titanic/holdout_manifest.json` (`group_overlap_fraction.ticket`, cited via the steward note)
- `runs/titanic/leakage_report.json` (written by the probe below, train rows only)
- `dsguard/features.py` (feature registry: which derived features exist and what they read)
- `dsguard/modeling.py` `validate_decisions` and `.claude/skills/ds-pipeline-features/SKILL.md`
  (how drops, overrides and identifier columns are enforced, and the fact that the numeric imputer uses
  `add_indicator=True`)
- The locked hold-out was not opened. No raw file was read.

## 2. Checks run
- `.venv/Scripts/python -m dsguard probe --dataset titanic` printed `decision = fix-first`,
  `must_drop = [boat, body]`, `needs_judgment = [name, ticket]`.
- `leakage_report.json`: `rows_probed = 1047`, `probed_on = "train only"`, thresholds `stop_auc = 0.9`,
  `review_auc = 0.8`, `redundant_pairs = []`. One split finding: "42% of test rows share a 'ticket' value
  with a training row".
- Per-column probe values (all from `leakage_report.json: columns[*]`):

| Column | severity | single_feature_auc | missing_rate | missingness_auc | n_unique |
|---|---|---|---|---|---|
| boat | stop | 0.9718 | 0.6313 | 0.9704 | 26 |
| body | stop (outcome_only_field) | 0.5819 | 0.8988 | 0.5819 | 106 |
| name | review (identifier-like) | n/a | 0.0 | n/a | 1047 |
| ticket | review (identifier-like) | n/a | 0.0 | n/a | 783 |
| sex | ok | 0.7553 | 0.0 | n/a | 2 |
| fare | ok | 0.6704 | 0.0 | n/a | 268 |
| pclass | ok | 0.6672 | 0.0 | n/a | 3 |
| cabin | ok | 0.6358 | 0.7746 | 0.6312 | 160 |
| home.dest | ok | 0.6328 | 0.4155 | 0.6056 | 325 |
| parch | ok | 0.5799 | 0.0 | n/a | 8 |
| sibsp | ok | 0.5748 | 0.0 | n/a | 7 |
| embarked | ok | 0.559 | 0.0019 | n/a | 3 |
| age | ok | 0.5474 | 0.1901 | 0.5385 | 95 |

## 3. Findings
1. **`boat` is the textbook post-outcome leak.** `leakage_report.json: boat single_feature_auc = 0.9718`,
   `missingness_auc = 0.9704`, plus seven pure categories, all 100.0 % positive (e.g. `boat='13'`: 33 rows,
   `boat='15'`: 30 rows). The boat is assigned during the sinking, so it is not known at boarding. Almost all
   of its signal is in whether it is filled at all (0.9704 vs 0.9718), which shows it records "got into a
   lifeboat". **Drop.**
2. **`body` is an outcome-only field.** `leakage_report.json: body outcome_only_field = true`: it is filled
   for 106 rows, and 0.0 % of them are positive. A body ID is assigned when a corpse is recovered, which is
   after death by definition. Its single-feature AUC (0.5819) is modest only because 89.88 % of rows are missing
   (`missing_rate = 0.8988`). Where it is filled, it reveals the label exactly. **Drop.**
3. **`name` is a unique identifier.** `leakage_report.json: name n_unique = 1047` in 1047 rows. The raw value cannot
   generalise. The title (Mr/Mrs/Miss/Master/...) is known at boarding and is a real "women and children first"
   signal, and `title_from_name` in `dsguard/features.py` reads only that row's name. The surname is a family key.
   Families cross the split (finding 5), so any surname-based feature would carry ticket-mates' labels into test.
   **Derive `title_from_name` only. No surname feature.**
4. **`ticket` is the group key.** `leakage_report.json: ticket n_unique = 783` in 1047 rows, so many tickets are
   shared. It is known at boarding, but the raw string has no causal meaning beyond identifying the party, and the
   registry has no row-wise ticket feature. **Drop.**
5. **Group bleed is real. Forbid all per-group target statistics.** `holdout_manifest.json:
   group_overlap_fraction.ticket = 0.4237` (and the matching `leakage_report.json: split_findings[0]`). No per-ticket,
   per-surname, per-cabin or per-`home.dest` survival rate, target encoding or group count may be built. None exists
   in the registry, and the registry is row-wise by construction (`dsguard/features.py` module docstring), so the
   feature engineer can only break this by asking for code changes, which are not allowed during a run.
6. **`fare` is legal, but it is also a group quasi-identifier.** `leakage_report.json: fare single_feature_auc = 0.6704`,
   `n_unique = 268` in 1047 rows. It is paid before boarding and it causally tracks class and cabin location, so it is
   **kept**. But it is the price of the whole ticket and is shared by ticket-mates. With 268 distinct values, a
   high-capacity tree can isolate individual ticket groups and memorise their outcome. Given finding 5, this would
   inflate random-split CV and hold-out scores. On its own, fare adds little over class (`pclass single_feature_auc =
   0.6672` vs `fare = 0.6704`). `log_fare` is a monotone transform, so it does **not** stop tree splits from isolating
   groups. Its only use is scaling for linear models. Use `fare` or `log_fare`, not both (they would be a one-to-one
   redundant pair). Per-person fare (fare / group size) is not in the registry and would need cross-row counting, so it
   is not available.
7. **For `cabin`, the signal is in whether it was recorded, not in the cabin.** `leakage_report.json: cabin
   single_feature_auc = 0.6358`, `missingness_auc = 0.6312`, `missing_rate = 0.7746`. Only 0.0046 of AUC comes from the
   cabin value beyond filled/not-filled. Per the steward's column table, recorded cabins come largely from a recovered
   first-class list and survivor accounts, so "cabin is known" is plausibly a post-outcome recording process. The
   other explanation (cabin known means first class) is already covered by `pclass`. The filled values are also
   near-identifiers: 160 distinct among about 236 filled rows (1047 × (1 − 0.7746), my arithmetic from the report
   values), so shared cabins are a family key (group bleed). `cabin_known` is exactly the suspect missingness signal.
   `deck_from_cabin` maps every missing value to `'U'`, so it contains `cabin_known` in full. **Drop `cabin`, and do not
   derive `deck_from_cabin` or `cabin_known`.**
8. **`home.dest` has the same pattern as `cabin`.** `leakage_report.json: home.dest single_feature_auc = 0.6328`,
   `missingness_auc = 0.6056`, `missing_rate = 0.4155`, `n_unique = 325`. Most of its signal is whether it is filled.
   The steward notes the values were compiled after the fact from biographical sources, and coverage of that kind
   favours survivors and notable passengers. With 325 distinct values among about 612 filled rows (1047 × (1 − 0.4155)),
   it is also a family key. There is no registry derivation. **Drop.**
9. **`age` is kept, with a watched missingness signal.** `leakage_report.json: age missingness_auc = 0.5385`,
   `missing_rate = 0.1901`, `single_feature_auc = 0.5474`. The missingness signal is weak, well below review level. The
   pipeline's numeric imputer uses `add_indicator=True` (ds-pipeline-features SKILL), so an `age`-missing indicator
   will enter the model automatically. That indicator is the channel through which any "age was reconstructed after
   the sinking" effect would flow. Acceptable at 0.5385, but see Limits.
10. **`sex`, `pclass`, `sibsp`, `parch` and `embarked` are clean, boarding-time signal.** All have `severity = ok`, and
    none is above 0.7553 (`sex`). Each has a pre-outcome causal story (evacuation priority, deck access, travelling
    party). `family_size` and `is_alone` are row-wise derivations of `sibsp`/`parch` and are allowed.
11. **No column needs a `leakage_overrides` entry.** Both `stop` columns are dropped.

### Drop table (feature engineer: copy verbatim into `decisions.yaml`)

| Column | Probe evidence (cited) | Known at decision time? | Verdict (drop/derive/keep) | Reason |
|---|---|---|---|---|
| boat | `leakage_report.json: boat single_feature_auc = 0.9718, missingness_auc = 0.9704, severity = stop`; 7 pure categories at 100.0 % positive | No | drop | Lifeboat assigned during the sinking; records the outcome. |
| body | `leakage_report.json: body outcome_only_field = true` (106 filled, 0.0 % positive), `severity = stop` | No | drop | Body ID assigned on recovery of a corpse, after death. |
| name | `leakage_report.json: name n_unique = 1047` of 1047, identifier-like, `severity = review` | Yes (identifier) | derive (`title_from_name`) | Raw is a unique ID; title is boarding-time signal; surname is a family key and is forbidden. |
| ticket | `leakage_report.json: ticket n_unique = 783` of 1047, identifier-like, `severity = review`; `holdout_manifest.json: group_overlap_fraction.ticket = 0.4237` | Yes (identifier) | drop | Group key shared by families across the split; no row-wise derivation; raw use or per-ticket stats would leak labels. |
| cabin | `leakage_report.json: cabin single_feature_auc = 0.6358, missingness_auc = 0.6312, missing_rate = 0.7746, n_unique = 160` | Unclear (recorded largely after the fact) | drop (no `deck_from_cabin`, no `cabin_known`) | Signal is almost all in whether it was recorded, a plausible post-outcome process; filled values are a family key. |
| home.dest | `leakage_report.json: home.dest single_feature_auc = 0.6328, missingness_auc = 0.6056, missing_rate = 0.4155, n_unique = 325` | Unclear (compiled after the fact) | drop | Coverage likely depends on survival; near-identifier family key; no registry derivation. |
| fare | `leakage_report.json: fare single_feature_auc = 0.6704, n_unique = 268, severity = ok` | Yes | keep (`fare` or `log_fare`, not both) | Paid before boarding; but it is a per-ticket group marker, so the modeler must not lean on high-capacity memorisation (see Handoff). |
| age | `leakage_report.json: age single_feature_auc = 0.5474, missingness_auc = 0.5385, missing_rate = 0.1901` | Yes (recording unclear) | keep | Real signal (children first); missingness signal weak. |
| sex | `leakage_report.json: sex single_feature_auc = 0.7553, severity = ok` | Yes | keep | Evacuation priority; recorded at booking. |
| pclass | `leakage_report.json: pclass single_feature_auc = 0.6672, severity = ok` | Yes | keep | Ticket class; deck and boat access. |
| sibsp | `leakage_report.json: sibsp single_feature_auc = 0.5748, severity = ok` | Yes | keep (`family_size`, `is_alone` allowed) | Travelling party set at boarding. |
| parch | `leakage_report.json: parch single_feature_auc = 0.5799, severity = ok` | Yes | keep (`family_size`, `is_alone` allowed) | Travelling party set at boarding. |
| embarked | `leakage_report.json: embarked single_feature_auc = 0.559, missing_rate = 0.0019, severity = ok` | Yes | keep | Port of embarkation, known at boarding. |

`decisions.yaml` fragment:
```yaml
drop_columns:
  - {column: boat, reason: "Post-outcome: lifeboat assigned during the sinking (probe stop, single_feature_auc 0.9718)."}
  - {column: body, reason: "Post-outcome: body ID assigned after death (probe stop, outcome-only field, 0.0% positive)."}
  - {column: name, reason: "Unique identifier; use title_from_name only; surname would leak family labels across the split."}
  - {column: ticket, reason: "Group key; 42% of test rows share a ticket with train; no row-wise derivation."}
  - {column: cabin, reason: "Recorded largely after the fact; signal is almost all missingness (0.6312 of 0.6358); family key. No deck/cabin_known."}
  - {column: home.dest, reason: "Compiled after the fact from biographical sources; coverage likely outcome-dependent; family key."}
leakage_overrides: []
# Allowed engineered features: title_from_name, family_size, is_alone, and optionally log_fare (then omit raw fare).
# Forbidden engineered features: deck_from_cabin, cabin_known. Forbidden in any form: per-group target statistics.
```

## 4. Decision
`fix-first`: two `stop` columns (`boat`, `body`) are not yet excluded in `runs/titanic/decisions.yaml` (it does not
exist yet). Once the feature engineer copies the drop table above, the leakage side is `go`. The steward's
`proceed-with-risk` on ticket-group overlap still applies and cannot be cleared by column choices alone.

## 5. Handoff
- **Feature engineer**: copy the drop table and YAML fragment verbatim. Allowed features: `sex`, `pclass`, `age`,
  `sibsp`, `parch`, `embarked`, and `fare` **or** `log_fare`, plus engineered `title_from_name`, `family_size` and
  `is_alone`. Do not add `deck_from_cabin` or `cabin_known`. `leakage_overrides` stays empty. Do not reinstate any
  dropped column because the score falls without it.
- **EDA analyst**: (a) check whether `age` missingness and survival are related *within* `pclass`, because the imputer's
  missing-indicator will carry any such effect; (b) check how many distinct `fare` values map to a single ticket, to
  size the group-memorisation risk. Report these from `dsguard eda` artifacts only.
- **Modeler**: fare plus 42 % ticket overlap means random-split CV rewards memorising ticket groups. Prefer the
  1-SE simpler model, and be suspicious of any high-capacity model whose CV gain over a regularised linear model is
  large. If the gain cannot be explained by boarding-time structure, treat it as group bleed.
- **Evaluator / critic**: the hold-out score is optimistic by an unmeasured amount because of
  `group_overlap_fraction.ticket = 0.4237`. Read slice results (`sex`, `pclass`) with that in mind. Confirm in the audit
  that `boat`, `body`, `cabin`, `home.dest` and `ticket` do not reach the model as raw columns or as inputs to
  engineered features.

## 6. Limits
- **Proxies the probe cannot judge.** The probe tests each column alone. It cannot see whether `cabin` and `home.dest`
  missingness are outcome-driven *after conditioning on `pclass`*, so those drops rest on documented provenance plus the
  missingness-heavy signal shape, not on a conditional test. The same holds for `age`: its missing-indicator could be a
  weak post-outcome proxy (missingness_auc 0.5385), and I kept it.
- **Group memorisation through `fare` (and through `fare` × `pclass` × `embarked` × `sibsp` × `parch` combinations)
  is not measured** by any dsguard artifact. No grouped CV is available, so its size is unknown.
- **Families on different tickets** (linked only by surname or `home.dest`) are not covered by
  `group_overlap_fraction`, which is computed for `ticket` only. Dropping `name` (raw), `home.dest` and `cabin`
  removes the obvious family keys, but `sibsp`/`parch`/`fare` combinations may still partly identify families.
- The probe flagged no redundant pairs among raw columns (`redundant_pairs = []`). It did not test engineered pairs,
  hence the "`fare` or `log_fare`, not both" rule above.
- Provenance claims for `cabin`, `home.dest` and `age` come from the steward's column table and general knowledge of the
  source, not from documentation inside this repository.
