import pytest

import dsguard.common as common


@pytest.fixture(autouse=True)
def isolated_registry(tmp_path, monkeypatch):
    """Tests must never read or write the repo's real registry of opened hold-outs."""
    monkeypatch.setattr(common, "REGISTRY", tmp_path / "opened_holdouts.jsonl")
