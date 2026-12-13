"""PreToolUse hook: a tripwire that keeps agents away from test data and finished artifacts.

Blocks (exit code 2, reason on stderr) and logs to runs/holdout_access_attempts.log:
  * any file path, search path or shell command that points at the sealed hold-out folder;
  * reading the raw data files beyond their header (they still contain the test rows);
  * Grep searches whose scope would include a sealed folder;
  * Write/Edit to run artifacts other than decisions.yaml and agent_notes/.

dsguard's own commands never name these paths, so they pass. This is a tripwire, not a
sandbox: the guarantees that matter (test hash, one-time opening, frozen selection) are
enforced by dsguard and re-checked by the audit. Standard library only.
"""
import json
import os
import posixpath
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
LOG = ROOT / "runs" / "holdout_access_attempts.log"
SEALED = re.compile(r"(^|[^a-z0-9_])sealed")   # "sealed", "sealed/", "sealed_dir" in a path or shell command
RUNS_GLOB = re.compile(r"runs/\S*[*?\[]")      # shell globs under runs/ (e.g. runs/titanic/se*/)
HEADER_ONLY = re.compile(r"^\s*head\s+(-n\s*1|-1|-n1)\s+[\w./\\-]+\s*$")   # one plain `head -1 file`, nothing chained
WRITABLE = re.compile(r"runs[/\\][^/\\]+[/\\](decisions\.yaml|agent_notes[/\\].+)$")


def block(reason, tool, payload):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "tool": tool, "reason": reason, "input": payload[:300]}) + "\n")
    print(f"BLOCKED by holdout guard: {reason}", file=sys.stderr)
    sys.exit(2)


def norm(p):
    return str(p or "").replace("\\", "/")


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = event.get("tool_name", "")
    ti = event.get("tool_input", {}) or {}
    payload = json.dumps(ti)
    # Only the places a call *points at* are screened, never the text an agent writes or searches for,
    # so a note that mentions the hold-out folder is not mistaken for an attempt to read it.
    path = posixpath.normpath(norm(ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or "") or ".").lower()
    command = norm(ti.get("command") or "").lower() if tool in ("Bash", "PowerShell") else ""
    target = f"{path} {command}"

    if SEALED.search(target):
        block("the sealed hold-out may only be read by `dsguard evaluate`", tool, payload)
    if RUNS_GLOB.search(command):
        block("no shell globs under runs/; name files explicitly", tool, payload)

    if "data/raw" in target or "raw_path" in target:
        if tool == "Read" and int(ti.get("limit") or 10**9) <= 5 and not ti.get("offset"):
            pass                                  # header peek is fine
        elif tool in ("Bash", "PowerShell") and HEADER_ONLY.match(ti.get("command", "")):
            pass
        else:
            block("raw data files still contain the test rows; use runs/<dataset>/train.csv", tool, payload)

    if tool == "Grep":
        scope = (ROOT / norm(ti.get("path") or ".")).resolve()
        sealed_dirs = [d for d in (ROOT / "runs").rglob("sealed") if d.is_dir()] if (ROOT / "runs").exists() else []
        covers = any(scope == d.resolve() or scope in d.resolve().parents for d in sealed_dirs)
        filt = (ti.get("type") or "") or (ti.get("glob") or "")
        if covers and (not filt or "csv" in filt or filt.strip() in ("*", "**", "**/*")):
            block("this Grep scope includes a sealed folder; narrow the path or add a non-CSV glob", tool, payload)

    if tool in ("Write", "Edit", "NotebookEdit"):
        if "/runs/" in "/" + path.lstrip("/") or path.startswith("runs/"):
            if not WRITABLE.search(path):
                block("run artifacts are written only by dsguard; agents may write decisions.yaml and "
                      "agent_notes/ only", tool, payload)
    sys.exit(0)


if __name__ == "__main__":
    main()
