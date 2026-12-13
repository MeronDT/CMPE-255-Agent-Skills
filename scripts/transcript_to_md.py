"""Turn a Claude Code stream-json transcript into a readable Markdown timeline.

Usage: python scripts/transcript_to_md.py runs/titanic/agent_transcript.jsonl runs/titanic/AGENT_TRANSCRIPT.md
"""
import json
import sys
from pathlib import Path


def short(s, n=400):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n] + " ..."


def tool_summary(name, inp):
    if name == "Bash":
        return f"`{short(inp.get('command', ''), 200)}`"
    if name in ("Read", "Write", "Edit"):
        return f"`{inp.get('file_path', '')}`"
    if name in ("Agent", "Task"):
        return f"**{inp.get('subagent_type', '?')}**: {short(inp.get('description', ''), 120)}"
    if name in ("Grep", "Glob"):
        return f"`{inp.get('pattern', '')}` in `{inp.get('path', '.')}`"
    return short(json.dumps(inp), 160)


def main(src, dst):
    lines = [json.loads(l) for l in Path(src).read_text(encoding="utf-8").splitlines() if l.strip()]
    who = {}          # Agent tool_use id -> subagent name
    out = ["# Agent transcript", "",
           f"Converted from `{Path(src).name}` (raw Claude Code stream-json, kept next to this file). "
           "Tool results are truncated; agent notes hold the full write-ups.", ""]
    for ev in lines:
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            out += [f"- Model: `{ev.get('model')}`", f"- Agents available: {', '.join(ev.get('agents', []) or [])}",
                    f"- Skills available: {', '.join(ev.get('skills', []) or [])}", ""]
            continue
        if t == "result":
            out += ["", "## Run summary", "",
                    f"- Turns: {ev.get('num_turns')}", f"- Duration: {round((ev.get('duration_ms') or 0) / 60000, 1)} min",
                    f"- Cost (USD, as reported by Claude Code): {ev.get('total_cost_usd')}",
                    f"- Final message: {short(ev.get('result', ''), 1500)}"]
            continue
        if t not in ("assistant", "user"):
            continue
        agent = who.get(ev.get("parent_tool_use_id"), "orchestrator")
        for block in ev.get("message", {}).get("content", []) or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and t == "assistant" and block.get("text", "").strip():
                out.append(f"**[{agent}]** {short(block['text'], 800)}")
                out.append("")
            elif block.get("type") == "tool_use":
                if block["name"] in ("Agent", "Task"):
                    who[block["id"]] = block["input"].get("subagent_type", "subagent")
                    out += ["", f"### -> {who[block['id']]}", ""]
                out.append(f"- [{agent}] {block['name']}: {tool_summary(block['name'], block.get('input', {}))}")
            elif block.get("type") == "tool_result":
                content = block.get("content")
                if isinstance(content, list):
                    content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
                flag = " **(error/blocked)**" if block.get("is_error") else ""
                out.append(f"  - result{flag}: {short(content, 300)}")
    Path(dst).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
