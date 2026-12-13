"""Stage 5 - open the sealed hold-out exactly once.

Preconditions (all checked, all logged):
* the sealed test file still matches the SHA-256 recorded when it was locked;
* model selection is finished and model_selection.json has not changed since;
* the hold-out has not been opened before in this run.

The chosen model is refit on all training rows and scored once on test. The two
pre-declared baselines are scored too, for reference only; they cannot replace the
chosen model after the fact. Every metric gets a 95 % bootstrap interval, and the
lift over each baseline gets a paired bootstrap interval.
"""
from __future__ import annotations

import pickle
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score, brier_score_loss,
                             confusion_matrix, f1_score, log_loss, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score, roc_curve)

from .common import (GuardViolation, binarize_target, registry_add, registry_openings, run_id, load_config, load_train, log_event, read_json, read_ledger,
                     run_dir, sealed_dir, sha256_file, write_json)
from .modeling import build_pipeline, load_decisions, validate_decisions

N_BOOT = 1000
INK2, GRID = "#666666", "#e6e6e6"
COLORS = {"chosen": "#257de0", "logreg": "#f47230", "dummy_prior": "#9c9c9c"}


def _metrics(y, p, thr) -> dict:
    yhat = (p >= thr).astype(int)
    out = {
        "accuracy": accuracy_score(y, yhat),
        "balanced_accuracy": balanced_accuracy_score(y, yhat),
        "precision": precision_score(y, yhat, zero_division=0),
        "recall": recall_score(y, yhat, zero_division=0),
        "f1": f1_score(y, yhat, zero_division=0),
        "brier_score": brier_score_loss(y, p),
        "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1]),
    }
    if len(np.unique(y)) == 2:
        out["roc_auc"] = roc_auc_score(y, p)
        out["average_precision"] = average_precision_score(y, p)
    return {k: float(v) for k, v in out.items()}


def _bootstrap(y, preds: dict, thr, seed, primary):
    rng = np.random.default_rng(seed)
    n = len(y)
    draws = {k: [] for k in preds}
    diffs = {k: [] for k in preds if k != "chosen"}
    for _ in range(N_BOOT):
        idx = rng.integers(0, n, n)
        if len(np.unique(y[idx])) < 2:
            continue
        m = {k: _metrics(y[idx], p[idx], thr) for k, p in preds.items()}
        for k in preds:
            draws[k].append(m[k])
        for k in diffs:
            diffs[k].append(m["chosen"][primary] - m[k][primary])
    ci = {}
    for k, rows in draws.items():
        df = pd.DataFrame(rows)
        ci[k] = {c: [round(float(df[c].quantile(0.025)), 4), round(float(df[c].quantile(0.975)), 4)] for c in df}
    lift = {k: {"mean": round(float(np.mean(v)), 4),
                "ci95": [round(float(np.quantile(v, 0.025)), 4), round(float(np.quantile(v, 0.975)), 4)]}
            for k, v in diffs.items()}
    return ci, lift


def _slices(X_test, y, p, thr, cols) -> dict:
    out = {}
    yhat = (p >= thr).astype(int)
    for c in cols:
        if c not in X_test.columns:
            continue
        rows = {}
        for g, idx in X_test.groupby(X_test[c].astype(str)).groups.items():
            ii = X_test.index.get_indexer(idx)
            yy, pp, hh = y[ii], p[ii], yhat[ii]
            neg = (yy == 0).sum()
            rows[g] = {"n": int(len(ii)), "positive_rate": round(float(yy.mean()), 4),
                       "predicted_positive_rate": round(float(hh.mean()), 4),
                       "accuracy": round(float((hh == yy).mean()), 4),
                       "recall": round(float(hh[yy == 1].mean()), 4) if (yy == 1).any() else None,
                       "false_positive_rate": round(float(hh[yy == 0].mean()), 4) if neg else None,
                       "roc_auc": round(float(roc_auc_score(yy, pp)), 4) if len(np.unique(yy)) == 2 else None}
        out[c] = rows
    return out


def _plots(out_dir, y, preds, thr, chosen_name):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for k, p in preds.items():
        label = f"{chosen_name} (chosen)" if k == "chosen" else k
        fpr, tpr, _ = roc_curve(y, p)
        axes[0].plot(fpr, tpr, color=COLORS[k], lw=2, label=f"{label}  AUC {roc_auc_score(y, p):.3f}")
        if k == "dummy_prior":  # a constant score has no curve: precision equals the base rate everywhere
            axes[1].axhline(y.mean(), color=COLORS[k], lw=2, label=f"{label}  AP {average_precision_score(y, p):.3f}")
        else:
            pr, rc, _ = precision_recall_curve(y, p)
            axes[1].plot(rc, pr, color=COLORS[k], lw=2, label=f"{label}  AP {average_precision_score(y, p):.3f}")
    frac, mean_pred = calibration_curve(y, preds["chosen"], n_bins=10, strategy="quantile")
    axes[2].plot([0, 1], [0, 1], color=GRID, lw=1.5)
    axes[2].plot(mean_pred, frac, "o-", color=COLORS["chosen"], lw=2, ms=6, label=f"{chosen_name} (chosen)")
    titles = ["ROC curve (hold-out)", "Precision-recall (hold-out)", "Calibration, 10 quantile bins (hold-out)"]
    xl = ["False positive rate", "Recall", "Mean predicted probability"]
    yl = ["True positive rate", "Precision", "Observed positive rate"]
    for ax, t, a, b in zip(axes, titles, xl, yl):
        ax.set_title(t, loc="left", fontsize=10)
        ax.set_xlabel(a, fontsize=8, color=INK2)
        ax.set_ylabel(b, fontsize=8, color=INK2)
        ax.legend(frameon=False, fontsize=7, loc="lower left" if t.startswith("Precision") else "lower right")
        ax.set_ylim(0, 1.02)
        ax.grid(color=GRID, lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "holdout_curves.png", dpi=130)
    plt.close(fig)

    cm = confusion_matrix(y, (preds["chosen"] >= thr).astype(int))
    fig, ax = plt.subplots(figsize=(4, 3.6))
    ax.imshow(cm, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]}", ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "#191919", fontsize=12)
    ax.set_xticks([0, 1], ["pred 0", "pred 1"])
    ax.set_yticks([0, 1], ["true 0", "true 1"])
    ax.set_title(f"Confusion matrix at threshold {thr:.2f}", loc="left", fontsize=10)
    fig.tight_layout()
    fig.savefig(out_dir / "holdout_confusion.png", dpi=130)
    plt.close(fig)


def evaluate(dataset: str, runs_root=None, reopen_reason: str | None = None, replay: bool = False) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    ledger = read_ledger(rd)
    manifest = read_json(rd / "holdout_manifest.json")
    test_path = sealed_dir(rd) / "test.csv"

    if sha256_file(test_path) != manifest["test_sha256"]:
        raise GuardViolation("The sealed test file does not match its locked SHA-256. It was edited or replaced.")
    selects = [e for e in ledger if e["stage"] == "select"]
    if not selects:
        raise GuardViolation("No model selection recorded. Select on train CV before opening the hold-out.")
    if sha256_file(rd / "model_selection.json") != selects[-1]["selection_sha256"]:
        raise GuardViolation("model_selection.json changed after selection was recorded.")
    if any(e["stage"].startswith("evaluate") for e in ledger):
        if not reopen_reason:
            raise GuardViolation("The hold-out was already opened once in this run. Opening it again to compare or "
                                 "re-pick models is how test sets get overfit. Start a fresh run instead.")
        log_event(rd, "evaluate_reopened", reason=reopen_reason)
    elsewhere = [r for r in registry_openings(manifest["test_sha256"])
                 if r["run_dir"] != run_id(rd) and not r.get("replay")]
    if elsewhere and not replay:
        raise GuardViolation(f"This test set (same SHA-256) was already opened from {elsewhere[0]['run_dir']}. Re-locking "
                             "the same split in another folder does not make it fresh. Use a new seed in a new config.")

    X_train, y_train = load_train(rd, cfg)
    decisions = load_decisions(rd)
    validate_decisions(decisions, rd, cfg, X_train.columns)
    sel = read_json(rd / "model_selection.json")
    if sel["decisions_sha256"] != sha256_file(rd / "decisions.yaml"):
        raise GuardViolation("decisions.yaml changed after model selection. Re-run selection on train first.")
    thr, metric, chosen = sel["threshold"], sel["primary_metric"], sel["chosen_model"]

    test = pd.read_csv(test_path)
    y_test = binarize_target(test[cfg["target"]], cfg).to_numpy()
    X_test = test.drop(columns=[cfg["target"]])

    preds, fitted = {}, {}
    for key, name in (("chosen", chosen), ("logreg", "logreg"), ("dummy_prior", "dummy_prior")):
        pipe = build_pipeline(decisions, name, cfg["seed"])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pipe.fit(X_train, y_train)
        fitted[key] = pipe
        preds[key] = pipe.predict_proba(X_test)[:, 1]

    point = {k: {m: round(v, 4) for m, v in _metrics(y_test, p, thr).items()} for k, p in preds.items()}
    ci, lift = _bootstrap(y_test, preds, thr, cfg["seed"], metric)
    cv_mean = sel["cv_means"][chosen][metric]
    hold = point["chosen"][metric]

    out_dir = rd / "holdout"
    out_dir.mkdir(exist_ok=True)
    _plots(out_dir, y_test, preds, thr, chosen)
    pd.DataFrame({"y_true": y_test, "p_chosen": preds["chosen"], "p_logreg": preds["logreg"],
                  "p_dummy": preds["dummy_prior"]}).round(5).to_csv(out_dir / "holdout_predictions.csv", index=False)
    with open(rd / "final_model.pkl", "wb") as f:
        pickle.dump(fitted["chosen"], f)

    results = {
        "dataset": dataset,
        "n_test": int(len(y_test)),
        "chosen_model": chosen,
        "primary_metric": metric,
        "threshold": thr,
        "threshold_source": sel["threshold_source"],
        "metrics": point,
        "ci95": ci,
        "lift_over_baselines_on_primary": lift,
        "cv_vs_holdout": {"cv_mean": cv_mean, "holdout": hold, "gap": round(hold - cv_mean, 4)},
        "slices": _slices(X_test.reset_index(drop=True), y_test, preds["chosen"], thr, cfg.get("slice_columns", [])),
        "note": "Baselines are scored for reference only; the chosen model was fixed before the hold-out was opened.",
    }
    write_json(rd / "holdout_results.json", results)
    if not replay:  # replays rerun committed decisions on an already-registered test set
        registry_add({"dataset": dataset, "test_sha256": manifest["test_sha256"], "run_dir": run_id(rd),
                      "replay": replay, "decisions_sha256": sel["decisions_sha256"]})
    log_event(rd, "evaluate", test_sha256=manifest["test_sha256"], selection_sha256=selects[-1]["selection_sha256"],
              chosen=chosen, primary=metric, holdout_score=hold, replay=replay)
    return results
