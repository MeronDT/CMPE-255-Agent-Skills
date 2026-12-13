"""Stage 3 - exploratory analysis on training rows only.

Looking at test rows during EDA is a quiet form of leakage: what you see shapes the
features you build. This stage only ever reads train.csv and records its row count
so the audit can confirm that.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .common import load_config, load_train, log_event, read_json, run_dir, write_json

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
NEG, POS = "#257de0", "#f47230"   # categorical slots 1 and 2 of the reference palette


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def run_eda(dataset: str, runs_root=None) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    X, y = load_train(rd, cfg)
    leak = read_json(rd / "leakage_report.json") if (rd / "leakage_report.json").exists() else {"columns": []}
    skip = {c["column"] for c in leak["columns"] if c["severity"] == "stop" or "identifier" in " ".join(c["flags"])}
    out = rd / "eda"
    out.mkdir(exist_ok=True)

    numeric = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c]) and c not in skip]
    categorical = [c for c in X.columns if c not in numeric and c not in skip and X[c].nunique() <= 45]
    base = float(y.mean())

    # 1. target rate by category (top categories by count), small multiples
    cats = categorical[:8]
    if cats:
        ncol = 2
        nrow = int(np.ceil(len(cats) / ncol))
        fig, axes = plt.subplots(nrow, ncol, figsize=(10, 2.6 * nrow), squeeze=False)
        for ax, c in zip(axes.flat, cats):
            g = pd.DataFrame({"v": X[c].astype("object").fillna("(missing)").astype(str), "y": y})
            s = g.groupby("v")["y"].agg(["mean", "size"]).sort_values("size", ascending=False).head(8)
            s = s.sort_values("mean")
            ax.barh(s.index, s["mean"], color=NEG, height=0.6)
            ax.axvline(base, color=INK2, linewidth=1, linestyle="--")
            for i, (m, n) in enumerate(zip(s["mean"], s["size"])):
                ax.text(m + 0.01, i, f"{m:.0%}  n={n}", va="center", fontsize=7, color=INK2)
            ax.set_xlim(0, 1.15)
            _style(ax, f"{c}: positive rate (dashed = overall {base:.0%})")
        for ax in list(axes.flat)[len(cats):]:
            ax.axis("off")
        fig.tight_layout()
        fig.savefig(out / "categorical_target_rate.png", dpi=130)
        plt.close(fig)

    # 2. numeric distributions by class, small multiples
    nums = numeric[:8]
    if nums:
        ncol = 2
        nrow = int(np.ceil(len(nums) / ncol))
        fig, axes = plt.subplots(nrow, ncol, figsize=(10, 2.4 * nrow), squeeze=False)
        for ax, c in zip(axes.flat, nums):
            v = X[c]
            lo, hi = np.nanpercentile(v, [0.5, 99.5])
            bins = np.linspace(lo, hi, 30) if hi > lo else 10
            ax.hist(v[y == 0].dropna(), bins=bins, density=True, color=NEG, alpha=0.55, label="negative")
            ax.hist(v[y == 1].dropna(), bins=bins, density=True, color=POS, alpha=0.55, label="positive")
            _style(ax, f"{c} by class (density, 0.5-99.5 pct range)")
            ax.grid(axis="y", color=GRID, linewidth=0.8)
        axes.flat[0].legend(frameon=False, fontsize=8)
        for ax in list(axes.flat)[len(nums):]:
            ax.axis("off")
        fig.tight_layout()
        fig.savefig(out / "numeric_by_class.png", dpi=130)
        plt.close(fig)

    # 3. missingness
    miss = X.isna().mean().sort_values(ascending=False)
    miss = miss[miss > 0]
    if len(miss):
        fig, ax = plt.subplots(figsize=(7, 0.35 * len(miss) + 1))
        ax.barh(miss.index[::-1], miss.values[::-1], color=NEG, height=0.6)
        for i, m in enumerate(miss.values[::-1]):
            ax.text(m + 0.01, i, f"{m:.1%}", va="center", fontsize=8, color=INK2)
        ax.set_xlim(0, 1.1)
        _style(ax, "Share of training rows missing each column")
        fig.tight_layout()
        fig.savefig(out / "missingness.png", dpi=130)
        plt.close(fig)

    corr = X[numeric].corr(numeric_only=True).round(3) if len(numeric) > 1 else pd.DataFrame()
    summary = {
        "dataset": dataset,
        "computed_on": "train only",
        "n_rows": len(X),
        "positive_rate": round(base, 4),
        "numeric_columns": numeric,
        "categorical_columns": categorical,
        "excluded_from_plots": sorted(skip),
        "missing_rate": {k: round(float(v), 4) for k, v in X.isna().mean().items() if v > 0},
        "numeric_describe": X[numeric].describe().round(3).to_dict() if numeric else {},
        "numeric_correlation": corr.to_dict(),
        "category_positive_rates": {
            c: pd.DataFrame({"v": X[c].astype("object").fillna("(missing)").astype(str), "y": y})
                 .groupby("v")["y"].agg(["mean", "size"]).sort_values("size", ascending=False).head(12)
                 .round(4).to_dict(orient="index")
            for c in categorical
        },
        "figures": sorted(p.name for p in out.glob("*.png")),
    }
    write_json(out / "eda_summary.json", summary)
    log_event(rd, "eda", n_rows=len(X))
    return summary
