"""The PreToolUse hook blocks agents from test data and finished artifacts."""
import json
import subprocess
import sys

import pytest

from dsguard.common import ROOT

HOOK = ROOT / ".claude" / "hooks" / "guard_holdout.py"


def run(tool, tool_input, tmp_path):
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path), "PATH": ""}
    (tmp_path / "runs" / "titanic" / "sealed").mkdir(parents=True, exist_ok=True)
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                       capture_output=True, text=True, env=env)
    return p.returncode


@pytest.mark.parametrize("tool,ti", [
    ("Read", {"file_path": "runs/titanic/sealed/test.csv"}),
    ("Read", {"file_path": r"C:\repo\runs\titanic\sealed\test.csv"}),
    ("Glob", {"pattern": "*.csv", "path": "runs/titanic/sealed"}),
    ("Bash", {"command": ".venv/Scripts/python -c \"import pandas; pandas.read_csv('runs/titanic/sealed/test.csv')\""}),
    ("Bash", {"command": "cat data/raw/titanic.csv | wc -l"}),
    ("Bash", {"command": "head -1 data/raw/titanic.csv; cat data/raw/titanic.csv"}),
    ("Read", {"file_path": "data/raw/adult.csv"}),
    ("Grep", {"pattern": "survived", "path": "runs/titanic"}),
    ("Grep", {"pattern": "1", "path": "runs", "glob": "*.csv"}),
    ("Write", {"file_path": "runs/titanic/holdout_results.json", "content": "{}"}),
    ("Write", {"file_path": "runs/titanic/agent_notes/../holdout_results.json", "content": "{}"}),
    ("Bash", {"command": "cat runs/titanic/se*/test.csv"}),
    ("Read", {"file_path": "data/raw/titanic.csv", "offset": 900, "limit": 5}),
    ("Bash", {"command": ".venv/Scripts/python -c \"from dsguard.common import load_config; print(load_config('titanic')['raw_path'])\""}),
    ("Bash", {"command": ".venv/Scripts/python -c \"from dsguard.common import sealed_dir\""}),
    ("Edit", {"file_path": "runs/titanic/ledger.jsonl", "old_string": "a", "new_string": "b"}),
])
def test_blocked(tool, ti, tmp_path):
    assert run(tool, ti, tmp_path) == 2
    assert (tmp_path / "runs" / "holdout_access_attempts.log").exists()


@pytest.mark.parametrize("tool,ti", [
    ("Bash", {"command": ".venv/Scripts/python -m dsguard evaluate --dataset titanic"}),
    ("Bash", {"command": "head -1 data/raw/titanic.csv"}),
    ("Read", {"file_path": "data/raw/titanic.csv", "limit": 2}),
    ("Read", {"file_path": "runs/titanic/leakage_report.json"}),
    ("Grep", {"pattern": "auc", "path": "runs/titanic", "glob": "*.json"}),
    ("Write", {"file_path": "runs/titanic/decisions.yaml", "content": "x"}),
    ("Write", {"file_path": "runs/titanic/agent_notes/02_leakage_adversary.md", "content": "x"}),
    # mentioning the folders in note text or a search pattern is not access
    ("Write", {"file_path": "runs/titanic/agent_notes/01_data_steward.md",
               "content": "The lock wrote runs/titanic/sealed/test.csv; raw file data/raw/titanic.csv not read."}),
    ("Grep", {"pattern": "sealed|data/raw", "path": "runs/titanic/agent_notes"}),
    ("Bash", {"command": ".venv/Scripts/python -m dsguard audit --dataset titanic"}),
])
def test_allowed(tool, ti, tmp_path):
    assert run(tool, ti, tmp_path) == 0
