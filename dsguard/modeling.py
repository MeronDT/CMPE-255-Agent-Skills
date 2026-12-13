"""Stage 4 - model selection with cross-validation on training rows only.

Rules this stage enforces:
* Every model is one sklearn Pipeline: engineered features -> ColumnTransformer
  (impute / scale / one-hot, fitted per fold) -> estimator. Nothing is fitted on all rows
  before the split.
* A majority-class baseline and a logistic-regression baseline are always included.
* Many metrics are reported; the primary metric is fixed in decisions.yaml before this runs.
* Model choice uses the one-standard-error rule: the simplest model whose mean primary
  score is within one standard error of the best. More complexity has to earn its place.
* The decision threshold is tuned on out-of-fold predictions on train, never on test.
* Nothing here may run after the hold-out has been opened.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import (RepeatedStratifiedKFold, StratifiedGroupKFold, StratifiedKFold, cross_val_predict,
                                     cross_validate)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from .common import (GuardViolation, load_config, load_train, log_event, read_json, read_ledger, run_dir,
                     sha256_file, write_json)
from .features import REGISTRY, add_engineered

BASELINES = ("dummy_prior", "logreg")
COMPLEXITY = {"dummy_prior": 0, "logreg": 1, "random_forest": 2, "hist_gb": 3}
PRIMARY_METRICS = ("roc_auc", "average_precision", "balanced_accuracy", "f1")
SCORING = {
    "accuracy": "accuracy",
    "balanced_accuracy": "balanced_accuracy",
    "precision": "precision",
    "recall": "recall",
    "f1": "f1",
    "roc_auc": "roc_auc",
    "average_precision": "average_precision",
    "neg_brier_score": "neg_brier_score",
    "neg_log_loss": "neg_log_loss",
}


def make_estimator(name: str, seed: int):
    if name == "dummy_prior":
        return DummyClassifier(strategy="prior")
    if name == "logreg":
        return LogisticRegression(max_iter=3000, C=1.0)
    if name == "random_forest":
        return RandomForestClassifier(n_estimators=300, min_samples_leaf=3, n_jobs=-1, random_state=seed)
    if name == "hist_gb":
        return HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15,
                                              l2_regularization=1.0, random_state=seed)
    raise ValueError(f"Unknown model '{name}'. Options: {sorted(COMPLEXITY)}")


def feature_columns(decisions: dict) -> tuple[list[str], list[str]]:
    num = list(decisions.get("numeric_features") or [])
    cat = list(decisions.get("categorical_features") or [])
    for f in decisions.get("engineered_features") or []:
        for col, kind in REGISTRY[f].outputs.items():
            (num if kind == "numeric" else cat).append(col)
    return num, cat


def build_pipeline(decisions: dict, model_name: str, seed: int) -> Pipeline:
    num, cat = feature_columns(decisions)
    numeric = Pipeline([("impute", SimpleImputer(strategy="median", add_indicator=True)),
                        ("scale", StandardScaler())])
    categorical = Pipeline([("impute", SimpleImputer(strategy="constant", fill_value="__missing__")),
                            ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10,
                                                     sparse_output=False))])
    prep = ColumnTransformer([("num", numeric, num), ("cat", categorical, cat)], remainder="drop")
    return Pipeline([
        ("engineer", FunctionTransformer(add_engineered,
                                         kw_args={"names": list(decisions.get("engineered_features") or [])})),
        ("prep", prep),
        ("model", make_estimator(model_name, seed)),
    ])


def load_decisions(rd) -> dict:
    p = rd / "decisions.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing. The feature-engineer and modeler agents write it.")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def validate_decisions(decisions: dict, rd, cfg: dict, X_columns) -> list[str]:
    """Raise GuardViolation on anything that would leak; return warnings otherwise."""
    problems, warns = [], []
    leak = read_json(rd / "leakage_report.json")
    flagged = {c["column"]: c for c in leak["columns"]}
    overrides = {o["column"]: o for o in decisions.get("leakage_overrides") or []}

    raw_used = list(decisions.get("numeric_features") or []) + list(decisions.get("categorical_features") or [])
    eng = list(decisions.get("engineered_features") or [])
    unknown_eng = [e for e in eng if e not in REGISTRY]
    if unknown_eng:
        problems.append(f"engineered features not in the registry: {unknown_eng}")
    eng_inputs = {i for e in eng if e in REGISTRY for i in REGISTRY[e].inputs}

    if cfg["target"] in raw_used or cfg["target"] in eng_inputs:
        problems.append("the target column is used as a feature")
    for c in raw_used:
        if c not in X_columns:
            problems.append(f"feature '{c}' is not a training column")
    for c in set(raw_used) | eng_inputs:
        info = flagged.get(c)
        if not info:
            continue
        if info["severity"] == "stop" and c not in overrides:
            problems.append(f"'{c}' was flagged 'stop' by the leakage probe ({info['flags'][0][:90]}...) and has no "
                            "written override")
        if c in raw_used and any(f.startswith("identifier-like") for f in info["flags"]) and c not in overrides:
            problems.append(f"'{c}' is identifier-like text and is used raw; derive a feature from it instead")
    dropped = {d["column"] for d in (decisions.get("drop_columns") or []) + (decisions.get("excluded_by_policy") or [])}
    for c in sorted(dropped & set(raw_used)):
        problems.append(f"'{c}' is in drop_columns/excluded_by_policy but is also listed as a feature")
    for c in sorted(dropped & eng_inputs):
        info = flagged.get(c) or {}
        if not any(f.startswith("identifier-like") for f in info.get("flags", [])):
            problems.append(f"'{c}' was dropped but feeds an engineered feature; only identifier text may be derived from")
    if decisions.get("primary_metric") not in PRIMARY_METRICS:
        problems.append(f"primary_metric must be one of {PRIMARY_METRICS}")
    if decisions.get("threshold_strategy", "fixed_0.5") not in ("fixed_0.5", "oof_f1"):
        problems.append("threshold_strategy must be 'fixed_0.5' or 'oof_f1'")
    for o in overrides.values():
        if not str(o.get("reason", "")).strip():
            problems.append(f"override for '{o['column']}' has no reason")
        else:
            warns.append(f"leakage override in use for '{o['column']}': {o['reason']}")
    if problems:
        raise GuardViolation("decisions.yaml rejected:\n  - " + "\n  - ".join(problems))
    return warns


def _one_se_choice(summary: pd.DataFrame, metric: str) -> tuple[str, dict]:
    cand = summary[summary.index != "dummy_prior"]
    best = cand[f"{metric}_mean"].idxmax()
    bar = cand.loc[best, f"{metric}_mean"] - cand.loc[best, f"{metric}_se"]
    eligible = cand[cand[f"{metric}_mean"] >= bar]
    chosen = min(eligible.index, key=lambda m: COMPLEXITY[m])
    return chosen, {"best_by_mean": best, "one_se_bar": round(float(bar), 4),
                    "eligible": list(eligible.index), "chosen": chosen}


def select_model(dataset: str, runs_root=None) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    if any(e["stage"].startswith("evaluate") for e in read_ledger(rd)):
        raise GuardViolation("The hold-out has already been opened for this run. Re-selecting a model now would "
                             "tune on the test set. Start a fresh run instead.")
    if not any(e["stage"] == "probe" for e in read_ledger(rd)):
        raise GuardViolation("Run the leakage probe before modeling.")

    X, y = load_train(rd, cfg)
    decisions = load_decisions(rd)
    warns = validate_decisions(decisions, rd, cfg, X.columns)
    seed = cfg["seed"]
    metric = decisions["primary_metric"]
    models = list(dict.fromkeys(list(BASELINES) + list(decisions.get("candidate_models") or [])))

    group_col = cfg.get("split_group")
    if group_col:
        groups = X[group_col].astype(str).fillna("__missing__")
        cv = [split for r in range(3) for split in
              StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed + r).split(X, y, groups)]
        cv_desc = f"StratifiedGroupKFold(n_splits=5) x 3 repeats on train only, grouped by '{group_col}'"
        oof_cv = list(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(X, y, groups))
    else:
        cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=seed)
        cv_desc = "RepeatedStratifiedKFold(n_splits=5, n_repeats=3) on train only"
        oof_cv = StratifiedKFold(5, shuffle=True, random_state=seed)
    fold_rows, summary_rows = [], {}
    for m in models:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = cross_validate(build_pipeline(decisions, m, seed), X, y, cv=cv, scoring=SCORING,
                                 n_jobs=1, error_score="raise")
        n_folds = len(res["fit_time"])
        row = {}
        for k in SCORING:
            vals = res[f"test_{k}"]
            row[f"{k}_mean"] = float(np.mean(vals))
            row[f"{k}_std"] = float(np.std(vals, ddof=1))
            row[f"{k}_se"] = float(np.std(vals, ddof=1) / np.sqrt(n_folds))
            for i, v in enumerate(vals):
                fold_rows.append({"model": m, "fold": i, "metric": k, "value": float(v)})
        row["fit_seconds_mean"] = float(np.mean(res["fit_time"]))
        summary_rows[m] = row

    summary = pd.DataFrame(summary_rows).T
    pd.DataFrame(fold_rows).to_csv(rd / "cv_folds.csv", index=False)
    summary.round(5).to_csv(rd / "cv_summary.csv", index_label="model")
    chosen, rule = _one_se_choice(summary, metric)

    # Ablation: does feature engineering help the chosen model? (train CV only)
    ablation = None
    if decisions.get("engineered_features"):
        plain = {**decisions, "engineered_features": []}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = cross_validate(build_pipeline(plain, chosen, seed), X, y, cv=cv, scoring={metric: SCORING[metric]})
        ablation = {"model": chosen, "metric": metric,
                    "with_engineered": round(float(summary.loc[chosen, f"{metric}_mean"]), 4),
                    "without_engineered": round(float(np.mean(res[f"test_{metric}"])), 4)}

    threshold, threshold_source = 0.5, "fixed default"
    if decisions.get("threshold_strategy") == "oof_f1":
        oof = cross_val_predict(build_pipeline(decisions, chosen, seed), X, y,
                                cv=oof_cv, method="predict_proba")[:, 1]
        grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
        f1s = [f1_score(y, (oof >= t).astype(int), zero_division=0) for t in grid]
        threshold, threshold_source = float(grid[int(np.argmax(f1s))]), "train out-of-fold predictions (max F1)"

    selection = {
        "dataset": dataset,
        "primary_metric": metric,
        "cv": cv_desc,
        "models_compared": models,
        "selection_rule": "one-standard-error rule on the primary metric; baselines always included",
        "rule_detail": rule,
        "chosen_model": chosen,
        "threshold": threshold,
        "threshold_source": threshold_source,
        "ablation_engineered_features": ablation,
        "decisions_sha256": sha256_file(rd / "decisions.yaml"),
        "warnings": warns,
        "cv_means": {m: {k: round(summary.loc[m, f"{k}_mean"], 4) for k in SCORING} for m in models},
    }
    write_json(rd / "model_selection.json", selection)
    log_event(rd, "select", chosen=chosen, selection_sha256=sha256_file(rd / "model_selection.json"))
    return selection
