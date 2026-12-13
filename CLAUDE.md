# Project instructions for agents

- Python: run every `python` command from the skills as `.venv/Scripts/python` on Windows
  (`.venv/bin/python` on macOS/Linux), from the repository root. Example:
  `.venv/Scripts/python -m dsguard probe --dataset titanic`.
- The pipeline stages, their order and the agents that own them are in `.claude/skills/README.md`.
- `runs/<dataset>/sealed/` holds the hold-out. Only `dsguard lock`, `dsguard evaluate` and
  `dsguard audit` may touch it. A hook blocks and logs other access.
- Do not edit files under `dsguard/`, `configs/`, `tests/` or `data/` during a run.
- Agent notes go to `runs/<dataset>/agent_notes/`. Follow the six-section contract.
