"""Stage 1 - lock the hold-out.

One stratified train/test split, made once, before anyone looks at the data.
The test rows go to runs/<dataset>/sealed/ and a SHA-256 of the file is written
to the manifest. From here on only `dsguard evaluate` may read the sealed file.

Re-splitting with a new seed until the test score looks good ("split shopping")
is blocked: locking again must reproduce the same test file byte for byte.
"""
from __future__ import annotations

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

from .common import (GuardViolation, binarize_target, load_config, log_event, read_json,
                     run_dir, sealed_dir, sha256_file, write_json)


def lock_holdout(dataset: str, runs_root=None, force_new_split: bool = False) -> dict:
    cfg = load_config(dataset)
    rd = run_dir(dataset, runs_root)
    manifest_path = rd / "holdout_manifest.json"
    previous = read_json(manifest_path) if manifest_path.exists() else None

    raw = pd.read_csv(cfg["raw_path"])
    n_raw = len(raw)
    target = cfg["target"]

    # Exact duplicate rows would land on both sides of the split and inflate the test score.
    raw = raw.drop_duplicates().reset_index(drop=True)
    n_exact_dups = n_raw - len(raw)

    y = binarize_target(raw[target], cfg)
    group_col = cfg.get("split_group")
    if group_col:
        # Related rows (a family on one ticket) stay on the same side. Of the k group folds, take the one whose
        # positive rate is closest to the overall rate; this looks only at class balance, never at a model score.
        k = int(round(1 / cfg["test_size"]))
        groups = raw[group_col].astype(str).fillna("__missing__")
        sgkf = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=cfg["seed"])
        folds = [te for _, te in sgkf.split(raw, y, groups)]
        best = min(folds, key=lambda te: abs(y.iloc[te].mean() - y.mean()))
        test = raw.iloc[best]
        train = raw.drop(index=test.index)
        strategy = f"stratified group split on '{group_col}' (StratifiedGroupKFold, k={k})"
    else:
        train, test = train_test_split(raw, test_size=cfg["test_size"], random_state=cfg["seed"], stratify=y)
        strategy = "stratified random split"

    feature_cols = [c for c in raw.columns if c != target]
    # Rows in test whose features exactly match a training row (labels may differ).
    train_keys = set(pd.util.hash_pandas_object(train[feature_cols], index=False))
    test_keys = pd.util.hash_pandas_object(test[feature_cols], index=False)
    cross_feature_dups = int(test_keys.isin(train_keys).sum())

    group_overlap = {}
    for g in dict.fromkeys(list(cfg.get("group_columns") or []) + ([group_col] if group_col else [])):
        tr = set(train[g].dropna().astype(str))
        te = test[g].dropna().astype(str)
        group_overlap[g] = round(float(te.isin(tr).mean()), 4) if len(te) else 0.0

    sd = sealed_dir(rd)
    sd.mkdir(parents=True, exist_ok=True)
    tmp_test = sd / "test.csv.tmp"
    test.to_csv(tmp_test, index=False)
    new_hash = sha256_file(tmp_test)

    if previous and previous["test_sha256"] != new_hash and not force_new_split:
        tmp_test.unlink()
        raise GuardViolation(
            "A hold-out is already locked for this dataset and this split would produce a different "
            "test set. Re-splitting to chase a better test score is split shopping. "
            "Use --force-new-split only with a written reason; the audit will flag it.")

    tmp_test.replace(sd / "test.csv")
    train.to_csv(rd / "train.csv", index=False)

    y_tr, y_te = binarize_target(train[target], cfg), binarize_target(test[target], cfg)
    manifest = {
        "dataset": dataset,
        "seed": cfg["seed"],
        "test_size": cfg["test_size"],
        "stratified_on": target,
        "split_strategy": strategy,
        "split_group": group_col,
        "n_raw_rows": n_raw,
        "n_exact_duplicates_dropped": n_exact_dups,
        "n_train": len(train),
        "n_test": len(test),
        "positive_rate_train": round(float(y_tr.mean()), 4),
        "positive_rate_test": round(float(y_te.mean()), 4),
        "test_rows_with_feature_twin_in_train": cross_feature_dups,
        "group_overlap_fraction": group_overlap,
        "raw_sha256": sha256_file(cfg["raw_path"]),
        "train_sha256": sha256_file(rd / "train.csv"),
        "test_sha256": new_hash,
        "relocked": bool(previous),
        "forced_new_split": bool(previous and previous["test_sha256"] != new_hash),
    }
    write_json(manifest_path, manifest)
    log_event(rd, "lock", test_sha256=new_hash, forced_new_split=manifest["forced_new_split"])
    return manifest
