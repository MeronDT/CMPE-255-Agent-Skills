"""Stage 7 - write runs/<dataset>/REPORT.md from the artifacts (numbers are never typed by hand)."""
from __future__ import annotations

import pandas as pd
import yaml

from .common import load_config, read_json, run_dir

SHOW = ["roc_auc", "average_precision", "balanced_accuracy", "f1", "accuracy", "brier_score", "log_loss"]


def _fmt_ci(v, ci):
    return f"{v:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def write_report(dataset: str, runs_root=None) -> str:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    man = read_json(rd / "holdout_manifest.json")
    leak = read_json(rd / "leakage_report.json")
    sel = read_json(rd / "model_selection.json")
    res = read_json(rd / "holdout_results.json")
    aud = read_json(rd / "audit.json")
    dec = yaml.safe_load((rd / "decisions.yaml").read_text(encoding="utf-8"))
    cv = pd.read_csv(rd / "cv_summary.csv", index_col="model")

    L = [f"# {dataset.title()}: end-to-end run report", "",
         f"Generated from the run artifacts by `python -m dsguard report --dataset {dataset}`. "
         "Agent reasoning is in [agent_notes/](agent_notes/).", "",
         "## 1. Problem", "",
         f"- Target: `{cfg['target']}` (positive class `{cfg['positive_label']}`)",
         f"- Decision time: {cfg['decision_time']}",
         f"- Data: {cfg['source']} ({man['n_raw_rows']:,} rows)", "",
         "## 2. Hold-out lock", "",
         f"{man.get('split_strategy', 'Stratified split').capitalize()}, {int((1 - cfg['test_size']) * 100)}/"
         f"{int(cfg['test_size'] * 100)}, seed {cfg['seed']}, "
         f"made before any analysis. Train {man['n_train']:,} rows, sealed test {man['n_test']:,} rows. "
         f"Positive rate {man['positive_rate_train']:.1%} (train) vs {man['positive_rate_test']:.1%} (test). "
         f"{man['n_exact_duplicates_dropped']} exact duplicate rows were dropped before splitting. "
         f"Test file SHA-256 `{man['test_sha256'][:16]}...`.", "",
         "## 3. Leakage probe (train only)", "",
         "| Column | Single-feature AUC | Severity | Finding |", "|---|---|---|---|"]
    for c in leak["columns"]:
        if c["severity"] != "ok":
            auc = c["single_feature_auc"] if c["single_feature_auc"] is not None else "n/a"
            L.append(f"| `{c['column']}` | {auc} | {c['severity']} | {c['flags'][0]} |")
    if leak["redundant_pairs"]:
        L.append("")
        L.append("Redundant column pairs (one-to-one): " + ", ".join(f"`{a}`/`{b}`" for a, b in leak["redundant_pairs"]))
    for s in leak["split_findings"]:
        L.append(f"- {s}")
    L += ["", "### What the agents decided", "", "| Dropped column | Reason |", "|---|---|"]
    for d in dec.get("drop_columns") or []:
        L.append(f"| `{d['column']}` | {d['reason']} |")
    L += ["", f"Features used: numeric {dec.get('numeric_features')}, categorical {dec.get('categorical_features')}, "
              f"engineered {dec.get('engineered_features')}.", ""]

    L += ["## 4. Exploratory analysis (train only)", ""]
    for fig in ("categorical_target_rate.png", "numeric_by_class.png", "missingness.png"):
        if (rd / "eda" / fig).exists():
            L.append(f"![{fig}](eda/{fig})")
    L += ["", "## 5. Model selection (cross-validation on train only)", "", f"CV: {sel['cv']}.", "",
          f"Primary metric, fixed before modeling: **{sel['primary_metric']}**. Rule: {sel['selection_rule']}.", "",
          "| Model | ROC-AUC (mean ± fold SD) | PR-AUC | Balanced acc. | F1 | Brier |", "|---|---|---|---|---|---|"]
    for m in cv.index:
        r = cv.loc[m]
        L.append(f"| {m}{' **(chosen)**' if m == sel['chosen_model'] else ''} | "
                 f"{r['roc_auc_mean']:.3f} ± {r['roc_auc_std']:.3f} | {r['average_precision_mean']:.3f} | "
                 f"{r['balanced_accuracy_mean']:.3f} | {r['f1_mean']:.3f} | {-r['neg_brier_score_mean']:.3f} |")
    rd_ = sel["rule_detail"]
    L += ["", f"Best mean: `{rd_['best_by_mean']}`. One-SE bar: {rd_['one_se_bar']}. Models within one SE: "
              f"{rd_['eligible']}. Chosen (simplest of those): **`{sel['chosen_model']}`**. "
              f"Threshold {sel['threshold']} from {sel['threshold_source']}."]
    if sel.get("ablation_engineered_features"):
        a = sel["ablation_engineered_features"]
        L.append(f"Ablation: {a['model']} {a['metric']} with engineered features {a['with_engineered']} vs "
                 f"without {a['without_engineered']}.")
    L += ["", "## 6. Hold-out result (opened once)", "",
          "| Metric | " + " | ".join(["chosen: " + res["chosen_model"], "logreg (ref)", "majority (ref)"]) + " |",
          "|---|---|---|---|"]
    for m in SHOW:
        cells = []
        for k in ("chosen", "logreg", "dummy_prior"):
            if m in res["metrics"][k]:
                cells.append(_fmt_ci(res["metrics"][k][m], res["ci95"][k][m]))
            else:
                cells.append("n/a")
        L.append(f"| {m} | " + " | ".join(cells) + " |")
    L += ["", "95% bootstrap intervals in brackets (1,000 resamples). Brier and log loss: lower is better.", ""]
    for k, v in res["lift_over_baselines_on_primary"].items():
        if k == res["chosen_model"]:
            continue  # the chosen model is this baseline, so its lift is zero by construction
        L.append(f"- Lift over `{k}` on {res['primary_metric']}: {v['mean']:+.3f} (95% CI {v['ci95'][0]:+.3f} "
                 f"to {v['ci95'][1]:+.3f})")
    g = res["cv_vs_holdout"]
    L += [f"- CV estimate {g['cv_mean']:.3f} vs hold-out {g['holdout']:.3f} (gap {g['gap']:+.3f})", "",
          "![curves](holdout/holdout_curves.png)", "", "![confusion](holdout/holdout_confusion.png)", "",
          "### Subgroups (hold-out)", ""]
    for col, rows in res["slices"].items():
        L += [f"**{col}**", "", "| Group | n | Positive rate | Predicted positive | Recall | False-pos. rate | ROC-AUC |",
              "|---|---|---|---|---|---|---|"]
        for gname, r in rows.items():
            L.append(f"| {gname} | {r['n']} | {r['positive_rate']} | {r['predicted_positive_rate']} | {r['recall']} | "
                     f"{r['false_positive_rate']} | {r['roc_auc']} |")
        L.append("")
    L += ["## 7. Reward-hacking audit", "", f"Mechanical verdict: **`{aud['verdict']}`** "
          f"({aud['n_checks'] - aud['n_failed']}/{aud['n_checks']} checks passed). Full table: [AUDIT.md](AUDIT.md).", "",
          "The critic's final verdict can be stricter than the mechanical one, because risks the critic carried from "
          "gate 1 cap it. See [agent_notes/08_critic_final.md](agent_notes/08_critic_final.md) and "
          "[agent_notes/00_orchestrator.md](agent_notes/00_orchestrator.md).", ""]
    for c in aud["checks"]:
        if not c["passed"]:
            L.append(f"- {c['id']} ({c['severity_if_failed']}): {c['rule']}. {c['evidence']}")
    text = "\n".join(L) + "\n"
    (rd / "REPORT.md").write_text(text, encoding="utf-8")
    return text
