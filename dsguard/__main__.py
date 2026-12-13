"""Command line: python -m dsguard <stage> --dataset <name> [--runs-root DIR]

Stages, in order: lock, probe, eda, select, evaluate, audit, report.
`replay` copies a finished run's decisions.yaml into a fresh folder and reruns every
stage, so anyone can reproduce the numbers without an LLM.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .audit import audit
from .common import RUNS_DIR, GuardViolation, sha256_file
from .eda import run_eda
from .evaluate import evaluate
from .leakage import probe
from .modeling import select_model
from .report import write_report
from .split import lock_holdout


def _short(obj):
    keys = ("decision", "must_drop", "needs_judgment", "chosen_model", "threshold", "verdict", "n_failed",
            "cv_vs_holdout", "n_train", "n_test", "test_sha256", "n_rows")
    return {k: obj[k] for k in keys if isinstance(obj, dict) and k in obj}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dsguard")
    ap.add_argument("stage", choices=["lock", "probe", "eda", "select", "evaluate", "audit", "report", "replay"])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--runs-root", default=None, help="folder holding run folders (default: runs/)")
    ap.add_argument("--force-new-split", action="store_true")
    ap.add_argument("--reopen-reason", default=None)
    a = ap.parse_args(argv)
    root = Path(a.runs_root) if a.runs_root else None

    try:
        if a.stage == "lock":
            out = lock_holdout(a.dataset, root, force_new_split=a.force_new_split)
        elif a.stage == "probe":
            out = probe(a.dataset, root)
        elif a.stage == "eda":
            out = run_eda(a.dataset, root)
        elif a.stage == "select":
            out = select_model(a.dataset, root)
        elif a.stage == "evaluate":
            out = evaluate(a.dataset, root, reopen_reason=a.reopen_reason)
        elif a.stage == "audit":
            out = audit(a.dataset, root)
        elif a.stage == "report":
            write_report(a.dataset, root)
            out = {"report": str((root or RUNS_DIR) / a.dataset / "REPORT.md")}
        else:  # replay
            target_root = root or Path("replay")
            src = RUNS_DIR / a.dataset / "decisions.yaml"
            committed = json.loads((RUNS_DIR / a.dataset / "model_selection.json").read_text(encoding="utf-8"))
            if sha256_file(src) != committed["decisions_sha256"]:
                raise GuardViolation("replay only reruns the committed decisions.yaml; it has changed since selection")
            dst = target_root / a.dataset
            if dst.exists():
                shutil.rmtree(dst)
            dst.mkdir(parents=True)
            lock_holdout(a.dataset, target_root)
            probe(a.dataset, target_root)
            run_eda(a.dataset, target_root)
            shutil.copy(src, dst / "decisions.yaml")
            select_model(a.dataset, target_root)
            evaluate(a.dataset, target_root, replay=True)
            out = audit(a.dataset, target_root)
            write_report(a.dataset, target_root)
            out = {"verdict": out["verdict"], "report": str(dst / "REPORT.md")}
    except GuardViolation as e:
        print(f"GUARD VIOLATION: {e}", file=sys.stderr)
        return 2
    print(json.dumps(_short(out) or out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
