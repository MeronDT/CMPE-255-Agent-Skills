#!/usr/bin/env bash
# Run the seven-agent team on one dataset with Claude Code in headless mode.
#   scripts/run_team.sh titanic
# Needs Claude Code (`claude` on PATH, or CLAUDE_BIN=/path/to/claude) and the .venv from the README.
set -euo pipefail
DATASET="${1:?usage: scripts/run_team.sh <dataset>}"
CLAUDE="${CLAUDE_BIN:-claude}"
cd "$(dirname "$0")/.."
mkdir -p "runs/$DATASET/agent_notes"
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python

# Least-privilege tool list (close to .claude/settings.json, plus cat/wc/mkdir; passed here so it applies before the
# folder is marked trusted). The PreToolUse hook in .claude/hooks/ still screens every call.
ALLOWED=(Read Glob Grep Write Edit Agent Task
  "Bash(.venv/Scripts/python -m dsguard:*)" "Bash(.venv/bin/python -m dsguard:*)" "Bash(python -m dsguard:*)"
  "Bash(.venv/Scripts/python -c:*)" "Bash(.venv/bin/python -c:*)"
  "Bash(head:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(wc:*)" "Bash(mkdir:*)")

"$CLAUDE" -p "/ds-team $DATASET" \
  --permission-mode acceptEdits \
  --allowedTools "${ALLOWED[@]}" \
  --output-format stream-json --verbose \
  < /dev/null > "runs/$DATASET/agent_transcript.jsonl"

"$PY" scripts/transcript_to_md.py "runs/$DATASET/agent_transcript.jsonl" "runs/$DATASET/AGENT_TRANSCRIPT.md"
echo "Done. See runs/$DATASET/REPORT.md, runs/$DATASET/agent_notes/ and runs/$DATASET/AGENT_TRANSCRIPT.md"
