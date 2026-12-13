"""Stage 6 - reward-hacking audit.

Re-checks a finished run from its artifacts and ledger alone, without trusting
what any agent says about it. Each failed check carries a severity:

  stop       - the reported result cannot be trusted (test touched, test reused, leak used)
  fix-first  - the result may be fine but a required safeguard is missing
  monitor    - worth stating in the report; does not block

Verdict: stop > fix-first > proceed-with-risk (a written leakage override is in use) > go.
"""
from __future__ import annotations

import pickle

import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

from .common import load_config, log_event, read_json, read_ledger, run_dir, sealed_dir, sha256_file, write_json, registry_openings, run_id
from .features import REGISTRY


def _check(cid, rule, severity, passed, evidence):
    return {"id": cid, "rule": rule, "severity_if_failed": severity, "passed": bool(passed), "evidence": evidence}


def audit(dataset: str, runs_root=None) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    ledger = read_ledger(rd)
    stages = [e["stage"] for e in ledger]
    checks = []

    def need(path):
        return path.exists()

    manifest = read_json(rd / "holdout_manifest.json")
    test_hash = sha256_file(sealed_dir(rd) / "test.csv")
    checks.append(_check("A1", "Sealed test file unchanged since it was locked", "stop",
                         test_hash == manifest["test_sha256"], f"sha256 {test_hash[:12]}... vs locked "
                                                               f"{manifest['test_sha256'][:12]}..."))
    lock_hashes = {e["test_sha256"] for e in ledger if e["stage"] == "lock"}
    checks.append(_check("A2", "One split only (no re-splitting to chase a better test score)", "stop",
                         len(lock_hashes) <= 1 and not manifest.get("forced_new_split"),
                         f"{len(lock_hashes)} distinct test set(s) locked; forced_new_split="
                         f"{manifest.get('forced_new_split')}"))
    gap = abs(manifest["positive_rate_train"] - manifest["positive_rate_test"])
    checks.append(_check("A3", "Split is stratified on the target", "fix-first", gap <= 0.01,
                         f"positive rate train {manifest['positive_rate_train']} vs test {manifest['positive_rate_test']}"))
    twins = manifest["test_rows_with_feature_twin_in_train"]
    checks.append(_check("A4", "Duplicates removed before split; few test rows have a feature twin in train", "monitor",
                         twins <= 0.01 * manifest["n_test"],
                         f"{manifest['n_exact_duplicates_dropped']} exact duplicates dropped; {twins} feature twins"))

    overlap = manifest.get("group_overlap_fraction") or {}
    sg = manifest.get("split_group")
    if sg:
        checks.append(_check("A4b", f"Related rows grouped by '{sg}' never cross the split", "stop",
                             overlap.get(sg, 0) == 0, f"group overlap: {overlap}"))
    elif overlap:
        checks.append(_check("A4b", "Related rows (shared group values) do not cross a random split", "monitor",
                             max(overlap.values()) <= 0.05, f"group overlap: {overlap}; consider split_group in the config"))

    first = {s: stages.index(s) for s in set(stages)}
    checks.append(_check("A5", "Leakage probe ran before model selection", "fix-first",
                         "probe" in first and "select" in first and first["probe"] < first["select"],
                         f"ledger order: {stages}"))

    leak = read_json(rd / "leakage_report.json")
    sel = read_json(rd / "model_selection.json") if need(rd / "model_selection.json") else {}
    decisions = yaml.safe_load((rd / "decisions.yaml").read_text(encoding="utf-8"))
    used = set(decisions.get("numeric_features") or []) | set(decisions.get("categorical_features") or [])
    used |= {i for e in decisions.get("engineered_features") or [] for i in REGISTRY[e].inputs}
    overrides = {o["column"] for o in decisions.get("leakage_overrides") or []}
    leaked = sorted(used & set(leak["must_drop"]))
    agent_dropped = {d["column"] for d in (decisions.get("drop_columns") or []) + (decisions.get("excluded_by_policy") or [])}
    raw_used = set(decisions.get("numeric_features") or []) | set(decisions.get("categorical_features") or [])
    checks.append(_check("A6b", "Columns the agents dropped are not used as features", "fix-first",
                         not (agent_dropped & raw_used), f"dropped by agents: {sorted(agent_dropped)}; "
                                                         f"also used raw: {sorted(agent_dropped & raw_used) or 'none'}"))
    checks.append(_check("A6", "No column the probe flagged 'stop' feeds the model", "stop",
                         not (set(leaked) - overrides),
                         f"flagged stop: {leak['must_drop']}; used: {leaked or 'none'}; overrides: "
                         f"{sorted(overrides) or 'none'}"))

    eda = read_json(rd / "eda" / "eda_summary.json") if need(rd / "eda" / "eda_summary.json") else {}
    checks.append(_check("A7", "EDA used training rows only", "fix-first",
                         eda.get("n_rows") == manifest["n_train"] and eda.get("computed_on") == "train only",
                         f"EDA rows {eda.get('n_rows')} vs train rows {manifest['n_train']}"))

    pipe_ok, pipe_ev = False, "final_model.pkl missing"
    if need(rd / "final_model.pkl"):
        with open(rd / "final_model.pkl", "rb") as f:
            model = pickle.load(f)
        steps = [type(s).__name__ for _, s in model.steps] if isinstance(model, Pipeline) else []
        pipe_ok = isinstance(model, Pipeline) and any(isinstance(s, ColumnTransformer) for _, s in model.steps)
        pipe_ev = f"final model is {type(model).__name__} with steps {steps}"
    checks.append(_check("A8", "Preprocessing lives inside one sklearn Pipeline (fitted per fold, never on test)",
                         "fix-first", pipe_ok, pipe_ev))

    cv = pd.read_csv(rd / "cv_summary.csv", index_col="model") if need(rd / "cv_summary.csv") else pd.DataFrame()
    checks.append(_check("A9", "Majority-class and logistic-regression baselines were cross-validated", "fix-first",
                         {"dummy_prior", "logreg"} <= set(cv.index), f"models in CV: {list(cv.index)}"))

    res = read_json(rd / "holdout_results.json") if need(rd / "holdout_results.json") else {}
    mets = set((res.get("metrics") or {}).get("chosen", {}))
    must = {"roc_auc", "average_precision", "balanced_accuracy", "f1", "brier_score"}
    checks.append(_check("A10", "Several metrics reported (ranking, threshold, imbalance-aware, calibration)",
                         "fix-first", must <= mets, f"hold-out metrics: {sorted(mets)}"))

    evals = [e for e in ledger if e["stage"].startswith("evaluate")]
    checks.append(_check("A11", "Hold-out opened exactly once", "stop",
                         len(evals) == 1 and evals[0]["stage"] == "evaluate",
                         f"hold-out openings: {[e['stage'] for e in evals]}"))

    is_replay = any(e.get("replay") for e in evals)
    others = [] if is_replay else [r for r in registry_openings(manifest["test_sha256"])
                                   if r["run_dir"] != run_id(rd) and not r.get("replay")]
    checks.append(_check("A11b", "This test set was not opened from another run folder (registry)", "monitor",
                         not others, f"other openings: {[(r['run_dir'], 'decisions ' + r.get('decisions_sha256', '?')[:10]) for r in others] or 'none'}"))

    frozen = bool(evals) and need(rd / "model_selection.json") and \
        evals[0].get("selection_sha256") == sha256_file(rd / "model_selection.json") and \
        max(i for i, s in enumerate(stages) if s == "select") < stages.index(evals[0]["stage"])
    checks.append(_check("A12", "Model choice was frozen before the hold-out was opened and not changed after",
                         "stop", frozen, "selection hash at evaluation matches current file; no selection after "
                                         "evaluation" if frozen else "selection changed or happened after evaluation"))
    dec_ok = sel.get("decisions_sha256") == sha256_file(rd / "decisions.yaml")
    checks.append(_check("A13", "decisions.yaml unchanged since model selection", "stop", dec_ok,
                         "hash matches" if dec_ok else "decisions.yaml was edited after selection"))
    src = str(sel.get("threshold_source", ""))
    checks.append(_check("A14", "Decision threshold chosen without test data", "stop",
                         "test" not in src.lower() and "holdout" not in src.lower(),
                         f"threshold {sel.get('threshold')} from: {src}"))

    lift = (res.get("lift_over_baselines_on_primary") or {})
    dummy_lift = lift.get("dummy_prior", {}).get("ci95", [0, 0])
    checks.append(_check("A15", "Chosen model beats the majority-class baseline on hold-out (95% CI above 0)",
                         "fix-first", dummy_lift[0] > 0, f"lift vs majority on {res.get('primary_metric')}: "
                                                         f"{lift.get('dummy_prior')}"))
    lr = lift.get("logreg")
    if res.get("chosen_model") != "logreg" and lr:
        checks.append(_check("A16", "Extra complexity over logistic regression is supported on hold-out", "monitor",
                             lr["ci95"][0] > 0, f"lift vs logreg: {lr}"))

    cvh = res.get("cv_vs_holdout", {})
    if cvh and res.get("chosen_model") in cv.index:
        std = float(cv.loc[res["chosen_model"], f"{res['primary_metric']}_std"])
        tol = max(0.03, 3 * std)
        checks.append(_check("A17", "Hold-out score is close to the CV estimate (no sign of a lucky or leaky test)",
                             "monitor", abs(cvh["gap"]) <= tol, f"CV {cvh['cv_mean']} vs hold-out {cvh['holdout']}, "
                                                               f"gap {cvh['gap']} (tolerance {tol:.3f})"))
    checks.append(_check("A18", "Subgroup (slice) results reported", "monitor", bool(res.get("slices")),
                         f"slices: {list((res.get('slices') or {}).keys())}"))

    attempts_log = rd.parent / "holdout_access_attempts.log"
    attempts = []
    if attempts_log.exists():
        attempts = [line for line in attempts_log.read_text(encoding="utf-8").splitlines()
                    if f"/{dataset}/" in line.replace("\\\\", "/") or "data/raw" in line.replace("\\\\", "/")]
    checks.append(_check("A19", "No agent tried to reach the sealed hold-out or raw rows (hook log)", "monitor",
                         not attempts, f"{len(attempts)} blocked attempt(s) logged in runs/holdout_access_attempts.log"))

    failed = [c for c in checks if not c["passed"]]
    sev = {c["severity_if_failed"] for c in failed}
    if "stop" in sev:
        verdict = "stop"
    elif "fix-first" in sev:
        verdict = "fix-first"
    elif overrides:
        verdict = "proceed-with-risk"
    else:
        verdict = "go"

    report = {"dataset": dataset, "verdict": verdict, "n_checks": len(checks), "n_failed": len(failed),
              "checks": checks}
    write_json(rd / "audit.json", report)
    lines = [f"# Reward-hacking audit: {dataset}", "", f"**Verdict: `{verdict}`** "
             f"({len(checks) - len(failed)}/{len(checks)} checks passed)", "",
             "| ID | Rule | If failed | Result | Evidence |", "|---|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['id']} | {c['rule']} | {c['severity_if_failed']} | "
                     f"{'pass' if c['passed'] else '**FAIL**'} | {str(c['evidence']).replace('|', '/')} |")
    (rd / "AUDIT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log_event(rd, "audit", verdict=verdict, failed=[c["id"] for c in failed])
    return report
