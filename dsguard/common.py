"""Shared helpers: dataset configs, run folders, hashing, and the append-only run ledger.

The ledger (runs/<dataset>/ledger.jsonl) records every stage that ran, in order.
The critic's audit reads it to prove things like "the leakage probe ran before
modeling" and "the hold-out was opened exactly once".
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "configs"
RUNS_DIR = ROOT / "runs"
# Every hold-out opening from any run folder is appended here, keyed by the test file's SHA-256.
REGISTRY = RUNS_DIR / "opened_holdouts.jsonl"


class GuardViolation(RuntimeError):
    """Raised when a stage would break an anti-reward-hacking rule."""


def load_config(dataset: str) -> dict:
    path = CONFIG_DIR / f"{dataset}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No dataset contract at {path}")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["raw_path"] = str(ROOT / cfg["raw_path"])
    return cfg


def run_dir(dataset: str, runs_root: Path | None = None) -> Path:
    d = Path(runs_root or RUNS_DIR) / dataset
    d.mkdir(parents=True, exist_ok=True)
    return d


def sealed_dir(rd: Path) -> Path:
    return rd / "sealed"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=_json_default), encoding="utf-8")


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _json_default(o):
    if hasattr(o, "item"):
        return o.item()
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def log_event(rd: Path, stage: str, **details) -> None:
    rec = {"time": now(), "stage": stage, **details}
    with open(rd / "ledger.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, default=_json_default) + "\n")


def read_ledger(rd: Path) -> list[dict]:
    p = rd / "ledger.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_id(rd: Path) -> str:
    """Repo-relative id of a run folder (absolute only for folders outside the repo)."""
    p = Path(rd).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def registry_openings(test_sha256: str) -> list[dict]:
    from . import common
    if not common.REGISTRY.exists():
        return []
    rows = [json.loads(l) for l in common.REGISTRY.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r["test_sha256"] == test_sha256]


def registry_add(rec: dict) -> None:
    from . import common
    common.REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    with open(common.REGISTRY, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": now(), **rec}) + "\n")


def load_train(rd: Path, cfg: dict) -> tuple[pd.DataFrame, pd.Series]:
    """Training rows only. Every stage before final evaluation goes through here."""
    df = pd.read_csv(rd / "train.csv")
    y = (df[cfg["target"]].astype(str) == str(cfg["positive_label"])).astype(int)
    return df.drop(columns=[cfg["target"]]), y


def binarize_target(series: pd.Series, cfg: dict) -> pd.Series:
    return (series.astype(str) == str(cfg["positive_label"])).astype(int)
