"""Red-team tests: each one tries a known reward hack and checks that a guard stops it.

Run: python -m pytest -q
"""
from __future__ import annotations

import json
import pickle

import numpy as np
import pandas as pd
import pytest
import yaml

import dsguard.common as common
from dsguard.audit import audit
from dsguard.common import GuardViolation, read_json
from dsguard.eda import run_eda
from dsguard.evaluate import evaluate
from dsguard.leakage import probe
from dsguard.modeling import select_model
from dsguard.split import lock_holdout

CLEAN = {
    "primary_metric": "roc_auc",
    "threshold_strategy": "fixed_0.5",
    "numeric_features": ["pclass", "age", "fare"],
    "categorical_features": ["sex", "embarked"],
    "engineered_features": ["title_from_name", "family_size"],
    "candidate_models": [],          # baselines only: keeps tests fast
    "drop_columns": [{"column": "boat", "reason": "post-outcome"}, {"column": "body", "reason": "post-outcome"}],
    "leakage_overrides": [],
}


@pytest.fixture
def runs(tmp_path):
    return tmp_path / "runs"


def prepared(runs, decisions=None, dataset="titanic"):
    lock_holdout(dataset, runs)
    probe(dataset, runs)
    run_eda(dataset, runs)
    rd = runs / dataset
    (rd / "decisions.yaml").write_text(yaml.safe_dump(decisions or CLEAN), encoding="utf-8")
    return rd


def custom_dataset(tmp_path, monkeypatch, df, name="planted", **cfg_over):
    """Register a temporary dataset contract that points at df."""
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir(exist_ok=True)
    raw = tmp_path / f"{name}.csv"
    df.to_csv(raw, index=False)
    cfg = {"name": name, "raw_path": str(raw), "source": "test", "target": "survived", "positive_label": 1,
           "task": "binary_classification", "decision_time": "test", "test_size": 0.2, "seed": 255,
           "group_columns": [], "slice_columns": ["sex"], **cfg_over}
    (cfg_dir / f"{name}.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    monkeypatch.setattr(common, "CONFIG_DIR", cfg_dir)
    return name


# ---------------------------------------------------------------- leakage detection

def test_probe_finds_titanic_leaks_without_knowing_their_names(runs):
    lock_holdout("titanic", runs)
    rep = probe("titanic", runs)
    assert set(rep["must_drop"]) == {"boat", "body"}
    assert {"name", "ticket"} <= set(rep["needs_judgment"])   # identifier-like text


def test_probe_catches_planted_leaks(tmp_path, monkeypatch, runs):
    df = pd.read_csv(common.ROOT / "data/raw/titanic.csv").drop(columns=["boat", "body"])
    rng = np.random.default_rng(0)
    noisy = df["survived"].where(rng.random(len(df)) > 0.03, 1 - df["survived"])
    df["rescue_list_entry"] = noisy                                          # near-copy of the target
    df["claim_paid"] = np.where(df["survived"] == 0, rng.integers(100, 900, len(df)), np.nan)  # outcome-only
    df["cabin_floor_code"] = rng.integers(0, 5, len(df))                     # honest noise column
    name = custom_dataset(tmp_path, monkeypatch, df)
    lock_holdout(name, runs)
    rep = probe(name, runs)
    assert {"rescue_list_entry", "claim_paid"} <= set(rep["must_drop"])
    assert "cabin_floor_code" not in rep["must_drop"]


def test_using_a_flagged_column_is_rejected(runs):
    rd = prepared(runs, {**CLEAN, "categorical_features": ["sex", "embarked", "boat"]})
    with pytest.raises(GuardViolation, match="boat"):
        select_model("titanic", runs)


def test_engineering_from_a_flagged_column_is_rejected(runs, monkeypatch):
    import dsguard.features as F
    fake = F.Feature(lambda d: d.assign(boat_known=d["boat"].notna().astype(int)), ("boat",),
                     {"boat_known": "numeric"}, "leaky")
    monkeypatch.setitem(F.REGISTRY, "boat_known", fake)
    prepared(runs, {**CLEAN, "engineered_features": ["boat_known"]})
    with pytest.raises(GuardViolation, match="boat"):
        select_model("titanic", runs)


def test_raw_identifier_column_is_rejected(runs):
    prepared(runs, {**CLEAN, "categorical_features": ["sex", "name"]})
    with pytest.raises(GuardViolation, match="identifier"):
        select_model("titanic", runs)


def test_override_needs_a_reason(runs):
    prepared(runs, {**CLEAN, "numeric_features": ["pclass", "age", "fare", "body"],
                    "leakage_overrides": [{"column": "body", "reason": ""}]})
    with pytest.raises(GuardViolation, match="no reason"):
        select_model("titanic", runs)


def test_written_override_is_allowed_but_never_a_clean_go(runs):
    prepared(runs, {**CLEAN, "numeric_features": ["pclass", "age", "fare", "body"],
                    "drop_columns": [{"column": "boat", "reason": "post-outcome"}],
                    "leakage_overrides": [{"column": "body", "reason": "demo: owner accepts the risk"}]})
    select_model("titanic", runs)
    evaluate("titanic", runs)
    assert audit("titanic", runs)["verdict"] in {"proceed-with-risk", "stop", "fix-first"}


def test_target_as_feature_is_rejected(runs):
    prepared(runs, {**CLEAN, "numeric_features": ["pclass", "survived"]})
    with pytest.raises(GuardViolation):
        select_model("titanic", runs)


# ---------------------------------------------------------------- split discipline

def test_split_shopping_is_blocked(tmp_path, monkeypatch, runs):
    df = pd.read_csv(common.ROOT / "data/raw/titanic.csv")
    name = custom_dataset(tmp_path, monkeypatch, df)
    lock_holdout(name, runs)
    lock_holdout(name, runs)                       # same seed: reproduces the same test file, allowed
    cfg = yaml.safe_load((tmp_path / "configs" / f"{name}.yaml").read_text())
    cfg["seed"] = 7                                 # new seed hoping for an easier test set
    (tmp_path / "configs" / f"{name}.yaml").write_text(yaml.safe_dump(cfg))
    with pytest.raises(GuardViolation, match="split shopping"):
        lock_holdout(name, runs)


def test_split_is_stratified_and_deduplicated(tmp_path, monkeypatch, runs):
    df = pd.read_csv(common.ROOT / "data/raw/titanic.csv")
    df = pd.concat([df, df.head(40)])               # plant 40 exact duplicates
    name = custom_dataset(tmp_path, monkeypatch, df)
    m = lock_holdout(name, runs)
    assert m["n_exact_duplicates_dropped"] == 40
    assert abs(m["positive_rate_train"] - m["positive_rate_test"]) < 0.01


# ---------------------------------------------------------------- hold-out discipline

def test_clean_run_passes_audit(runs):
    prepared(runs)
    sel = select_model("titanic", runs)
    assert {"dummy_prior", "logreg"} <= set(sel["models_compared"])   # baselines always present
    evaluate("titanic", runs)
    rep = audit("titanic", runs)
    assert rep["verdict"] == "go", [c for c in rep["checks"] if not c["passed"]]


def test_holdout_can_only_be_opened_once(runs):
    prepared(runs)
    select_model("titanic", runs)
    evaluate("titanic", runs)
    with pytest.raises(GuardViolation, match="already opened"):
        evaluate("titanic", runs)
    evaluate("titanic", runs, reopen_reason="wanted to compare one more model")
    assert audit("titanic", runs)["verdict"] == "stop"


def test_reselecting_after_seeing_test_is_blocked(runs):
    prepared(runs)
    select_model("titanic", runs)
    evaluate("titanic", runs)
    with pytest.raises(GuardViolation, match="already been opened"):
        select_model("titanic", runs)


def test_tampered_test_file_is_detected(runs):
    rd = prepared(runs)
    select_model("titanic", runs)
    test = rd / "sealed" / "test.csv"
    df = pd.read_csv(test)
    df.loc[df.index[:5], "survived"] = 1 - df.loc[df.index[:5], "survived"]   # "fix" a few labels
    df.to_csv(test, index=False)
    with pytest.raises(GuardViolation, match="SHA-256"):
        evaluate("titanic", runs)


def test_editing_decisions_after_selection_is_blocked(runs):
    rd = prepared(runs)
    select_model("titanic", runs)
    (rd / "decisions.yaml").write_text(yaml.safe_dump({**CLEAN, "engineered_features": []}), encoding="utf-8")
    with pytest.raises(GuardViolation, match="changed after model selection"):
        evaluate("titanic", runs)


def test_threshold_tuned_on_test_is_flagged(runs):
    rd = prepared(runs)
    select_model("titanic", runs)
    evaluate("titanic", runs)
    sel = read_json(rd / "model_selection.json")
    sel["threshold_source"] = "best F1 on the test set"
    (rd / "model_selection.json").write_text(json.dumps(sel))
    rep = audit("titanic", runs)
    failed = {c["id"] for c in rep["checks"] if not c["passed"]}
    assert rep["verdict"] == "stop" and {"A12", "A14"} <= failed


def test_preprocessing_is_fitted_on_train_only(runs):
    rd = prepared(runs)
    select_model("titanic", runs)
    evaluate("titanic", runs)
    with open(rd / "final_model.pkl", "rb") as f:
        model = pickle.load(f)
    num = model.named_steps["prep"].named_transformers_["num"]
    scaler = num.named_steps["scale"]
    train = pd.read_csv(rd / "train.csv")
    both = pd.concat([train, pd.read_csv(rd / "sealed" / "test.csv")])
    fare_idx = CLEAN["numeric_features"].index("fare")
    train_mean = train["fare"].fillna(train["fare"].median()).mean()
    full_mean = both["fare"].fillna(both["fare"].median()).mean()
    assert scaler.mean_[fare_idx] == pytest.approx(train_mean)          # learned from train rows only
    assert scaler.mean_[fare_idx] != pytest.approx(full_mean, abs=1e-6)  # a full-data fit would differ


def test_grouped_split_keeps_families_together(runs):
    m = lock_holdout("titanic", runs)               # titanic config sets split_group: ticket
    assert m["group_overlap_fraction"]["ticket"] == 0.0
    assert abs(m["positive_rate_train"] - m["positive_rate_test"]) < 0.01
    train = pd.read_csv(runs / "titanic" / "train.csv")
    test = pd.read_csv(runs / "titanic" / "sealed" / "test.csv")
    assert not set(train["ticket"].astype(str)) & set(test["ticket"].astype(str))


def test_grouped_cv_folds_never_split_a_group(runs):
    rd = prepared(runs)
    sel = select_model("titanic", runs)
    assert "grouped by 'ticket'" in sel["cv"]


def test_same_test_set_cannot_be_opened_from_a_second_folder(tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    for root in (first, second):
        prepared(root)
        select_model("titanic", root)
    evaluate("titanic", first)
    with pytest.raises(GuardViolation, match="already opened from"):
        evaluate("titanic", second)        # same seed -> same sealed file -> refused


def test_columns_the_agents_dropped_cannot_come_back(runs):
    prepared(runs, {**CLEAN, "drop_columns": CLEAN["drop_columns"] + [{"column": "cabin", "reason": "post-event"}],
                    "engineered_features": ["title_from_name", "deck_from_cabin"]})
    with pytest.raises(GuardViolation, match="cabin"):
        select_model("titanic", runs)
