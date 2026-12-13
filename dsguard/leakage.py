"""Stage 2 - leakage probe (training rows only).

Mechanical checks that flag columns for the leakage-adversary agent to judge:

* single-feature power: a one-column model with cross-validated ROC-AUC >= 0.90 almost
  never happens with honest features. Severity "stop".
* outcome-only field: a column that is filled in for (almost) only one outcome, e.g. a
  value recorded after the event. Severity "stop".
* pure category: one category value whose rows are >= 99 % one class. Severity "review";
  it can be real signal, so the agent decides.
* identifier-like text, name keywords, and redundant column pairs. Severity "review"/"info".

The probe deliberately has no list of dataset-specific column names. It finds
leaks from the data, so the same code works on any tabular binary task.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

from .common import load_config, load_train, log_event, read_json, run_dir, write_json

STOP_AUC = 0.90
REVIEW_AUC = 0.80
NAME_HINTS = ("outcome", "result", "label", "target", "surviv", "death", "died", "rescue",
              "post_", "after_", "final_", "resolution", "refund", "chargeback", "cancel")


def _single_feature_auc(x: pd.Series, y: pd.Series, numeric: bool, seed: int) -> float:
    X = x.to_frame()
    if numeric:
        model = make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                              DecisionTreeClassifier(max_depth=3, min_samples_leaf=20, random_state=seed))
    else:
        X = X.astype("object").fillna("__missing__").astype(str)
        model = make_pipeline(OneHotEncoder(handle_unknown="ignore", min_frequency=5),
                              LogisticRegression(max_iter=1000))
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(np.mean(cross_val_score(model, X, y, cv=cv, scoring="roc_auc")))


def _probe_column(col: str, x: pd.Series, y: pd.Series, seed: int) -> dict:
    n = len(x)
    numeric = pd.api.types.is_numeric_dtype(x)
    n_unique = int(x.nunique(dropna=True))
    missing_rate = float(x.isna().mean())
    rec = {"column": col, "kind": "numeric" if numeric else "categorical/text",
           "n_unique": n_unique, "missing_rate": round(missing_rate, 4),
           "single_feature_auc": None, "missingness_auc": None, "flags": [], "severity": "ok"}

    identifier = (not numeric) and n_unique / max(n, 1) > 0.5
    if identifier:
        rec["flags"].append(f"identifier-like text ({n_unique} distinct values in {n} rows); "
                            "raw values cannot generalise, and shared values can leak across rows")
    else:
        auc = _single_feature_auc(x, y, numeric, seed)
        rec["single_feature_auc"] = round(auc, 4)
        if auc >= STOP_AUC:
            rec["flags"].append(f"single-feature ROC-AUC {auc:.3f} >= {STOP_AUC}: one column almost "
                                "determines the target; check whether it is recorded after the outcome")
        elif auc >= REVIEW_AUC:
            rec["flags"].append(f"single-feature ROC-AUC {auc:.3f} is high; confirm it is known at decision time")

    if 0.01 < missing_rate < 0.99:
        present = x.notna()
        m_auc = roc_auc_score(y, present.astype(int))
        rec["missingness_auc"] = round(float(max(m_auc, 1 - m_auc)), 4)
        rate_present = float(y[present].mean())
        if present.sum() >= max(20, 0.02 * n) and (rate_present >= 0.99 or rate_present <= 0.01):
            rec["flags"].append(
                f"outcome-only field: filled in for {int(present.sum())} rows and {rate_present:.1%} of them "
                "are the positive class; a field recorded for only one outcome is usually written after it")
            rec["outcome_only_field"] = True

    if not numeric and not identifier:
        stats = pd.DataFrame({"v": x.astype("object").fillna("__missing__"), "y": y}).groupby("v")["y"].agg(["mean", "size"])
        pure = stats[(stats["size"] >= max(20, 0.02 * n)) & ((stats["mean"] >= 0.99) | (stats["mean"] <= 0.01))]
        for value, row in pure.iterrows():
            rec["flags"].append(f"pure category: {col}={value!r} has {int(row['size'])} rows, "
                                f"{row['mean']:.1%} positive")

    low = col.lower()
    hits = [h for h in NAME_HINTS if h in low]
    if hits:
        rec["flags"].append(f"column name suggests an outcome or post-event field ({', '.join(hits)})")

    auc_hit = rec["single_feature_auc"] is not None and rec["single_feature_auc"] >= STOP_AUC
    if auc_hit or rec.get("outcome_only_field"):
        rec["severity"] = "stop"
    elif rec["flags"]:
        rec["severity"] = "review"
    return rec


def _redundant_pairs(X: pd.DataFrame) -> list[list[str]]:
    cols = [c for c in X.columns if X[c].nunique() <= 100]
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            d = X[[a, b]].dropna()
            if len(d) and d.groupby(a)[b].nunique().max() == 1 and d.groupby(b)[a].nunique().max() == 1:
                pairs.append([a, b])
    return pairs


def probe(dataset: str, runs_root=None) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    X, y = load_train(rd, cfg)
    manifest = read_json(rd / "holdout_manifest.json")

    columns = [_probe_column(c, X[c], y, cfg["seed"]) for c in X.columns]
    must_drop = [c["column"] for c in columns if c["severity"] == "stop"]
    needs_judgment = [c["column"] for c in columns if c["severity"] == "review"]

    split_findings = []
    if manifest["n_exact_duplicates_dropped"]:
        split_findings.append(f"{manifest['n_exact_duplicates_dropped']} exact duplicate rows were removed before splitting.")
    if manifest["test_rows_with_feature_twin_in_train"]:
        split_findings.append(f"{manifest['test_rows_with_feature_twin_in_train']} test rows have an identical-feature "
                              "twin in train; expect a small optimistic bias on those rows.")
    for g, frac in manifest["group_overlap_fraction"].items():
        split_findings.append(f"{frac:.0%} of test rows share a '{g}' value with a training row. Do not build "
                              f"target statistics per '{g}' group (e.g. group survival rate): they would leak labels.")

    report = {
        "dataset": dataset,
        "rows_probed": len(X),
        "probed_on": "train only",
        "thresholds": {"stop_auc": STOP_AUC, "review_auc": REVIEW_AUC},
        "columns": columns,
        "must_drop": must_drop,
        "needs_judgment": needs_judgment,
        "redundant_pairs": _redundant_pairs(X),
        "split_findings": split_findings,
        "decision": "fix-first" if must_drop else ("needs-review" if needs_judgment else "go"),
    }
    write_json(rd / "leakage_report.json", report)
    log_event(rd, "probe", must_drop=must_drop, needs_judgment=needs_judgment)
    return report
