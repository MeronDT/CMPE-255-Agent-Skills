#!/usr/bin/env bash
# Resume an interrupted /ds-team run (e.g. after a usage limit) in the same Claude Code session.
#   scripts/resume_team.sh <dataset> <session_id>
# The session id is in the first "init" line of runs/<dataset>/agent_transcript.jsonl.
# Output is appended to the same transcript. dsguard still refuses a second hold-out opening.
set -euo pipefail
DATASET="${1:?usage: scripts/resume_team.sh <dataset> <session_id>}"
SESSION="${2:?usage: scripts/resume_team.sh <dataset> <session_id>}"
CLAUDE="${CLAUDE_BIN:-claude}"
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python
ALLOWED=(Read Glob Grep Write Edit Agent Task
  "Bash(.venv/Scripts/python -m dsguard:*)" "Bash(.venv/bin/python -m dsguard:*)" "Bash(python -m dsguard:*)"
  "Bash(.venv/Scripts/python -c:*)" "Bash(.venv/bin/python -c:*)"
  "Bash(head:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(wc:*)" "Bash(mkdir:*)")

MSG="The run was interrupted by an account usage limit (HTTP 429) while a subagent was working. Continue the
/ds-team pipeline for $DATASET from where it stopped. Use runs/$DATASET/ledger.jsonl and runs/$DATASET/agent_notes/
to see which steps are complete. If the ledger has an evaluate event, the hold-out has already been opened once and
no agent may run dsguard evaluate again. If the note of a step that already ran is missing, send that agent back to
write it from the existing artifacts. Then finish the remaining steps and your summary, and record the interruption
and resume in the timeline."

"$CLAUDE" -p "$MSG" --resume "$SESSION" \
  --permission-mode acceptEdits --allowedTools "${ALLOWED[@]}" \
  --output-format stream-json --verbose \
  < /dev/null >> "runs/$DATASET/agent_transcript.jsonl"

"$PY" scripts/transcript_to_md.py "runs/$DATASET/agent_transcript.jsonl" "runs/$DATASET/AGENT_TRANSCRIPT.md"
echo "Resumed run finished for $DATASET"
