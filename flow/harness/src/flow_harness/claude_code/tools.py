"""Claude Code's built-in tools under Flow's names, so the log and the chat know them."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable

from flow_harness.events import ToolDisplay
from flow_harness.tools import BUILTIN_TOOLS, BUNDLED_TOOLS
from flow_harness.tools.tool import render_tool_display

# a session's `tools` -> what Claude Code is started with
CLAUDE_TOOLS = {
	"bash": ("Bash",),
	"read": ("Read",),
	"write": ("Write",),
	"edit": ("Edit",),
	"grep": ("Grep", "Glob"),
	"web_search": ("WebSearch",),
	"web_fetch": ("WebFetch",),
	"subagent": ("Agent",),
	"skill": ("Skill",),
}
_FLOW_NAMES = {claude: flow for flow, names in CLAUDE_TOOLS.items() for claude in names} | {"Glob": "glob"}
_ARGUMENTS = {
	"read": {"file_path": "path"},
	"write": {"file_path": "path"},
	"edit": {"file_path": "path"},
	"grep": {"glob": "include"},
	"subagent": {"prompt": "task", "subagent_type": "agent"},
}
_DISPLAYS = {
	**{
		name: tool.display_template
		for name, tool in {**BUILTIN_TOOLS, **BUNDLED_TOOLS}.items()
		if tool.display_template is not None
	},
	"glob": "Finding files {{ pattern }}",
	"skill": "Using skill {{ skill }}",
}
_EXIT_CODE = re.compile(r"\AExit code (\d+)\n?")


def claude_tools(names: Iterable[str]) -> list[str]:
	return [claude for name in names for claude in CLAUDE_TOOLS.get(name, ())]


def flow_call(name: str, arguments: dict) -> tuple[str, dict]:
	"""A Claude Code call as Flow would have written it."""
	flow_name = _FLOW_NAMES.get(name, name)
	renamed = _ARGUMENTS.get(flow_name, {})
	arguments = {renamed.get(key, key): value for key, value in arguments.items()}
	if flow_name == "edit" and "old_string" in arguments:
		arguments = {
			"path": arguments.get("path", ""),
			"edits": [{"old": arguments["old_string"], "new": arguments.get("new_string", "")}],
		}
	return flow_name, arguments


def flow_name(name: str) -> str:
	return _FLOW_NAMES.get(name, name)


def display(name: str, arguments: dict, template: str | None = None) -> ToolDisplay:
	template = template or _DISPLAYS.get(name)
	if template is None:
		return None
	try:
		return render_tool_display(template, arguments)
	except (TypeError, ValueError):
		return None


def result_details(name: str, arguments: dict, content: str, raw: object) -> dict:
	"""What Flow's own tool would have put beside its result, from Claude Code's structured one."""
	raw = raw if isinstance(raw, dict) else {}
	if name == "bash":
		failed = _EXIT_CODE.match(content)
		unknown = raw.get("interrupted") or raw.get("backgroundTaskId")
		code = int(failed[1]) if failed else (None if unknown else 0)
		return {"command": arguments.get("command", ""), "exit_code": code}
	if name == "read":
		return {"path": arguments.get("path", "")}
	if name == "edit":
		return {"path": arguments.get("path", ""), "edits": 1, **_diff(raw, str(arguments.get("path", "")))}
	if name == "write":
		text = str(arguments.get("content", ""))
		return {"path": arguments.get("path", ""), "chars": len(text), "lines": len(text.splitlines())}
	if name in ("grep", "glob"):
		matches = raw.get("numMatches") or raw.get("numLines") or raw.get("numFiles")
		return {"pattern": arguments.get("pattern", ""), **({"matches": matches} if matches else {})}
	return {}


def _diff(raw: dict, path: str) -> dict:
	hunks = raw.get("structuredPatch")
	if not isinstance(hunks, list) or not hunks:
		return {}
	lines = [f"--- {path}", f"+++ {path}"]
	added = removed = 0
	for hunk in hunks:
		lines.append(f"@@ -{hunk['oldStart']},{hunk['oldLines']} +{hunk['newStart']},{hunk['newLines']} @@")
		lines.extend(hunk["lines"])
		added += sum(line.startswith("+") for line in hunk["lines"])
		removed += sum(line.startswith("-") for line in hunk["lines"])
	return {"lines_added": added, "lines_removed": removed, "diff": "\n".join(lines) + "\n"}


def result_text(content: object) -> str:
	"""A tool result's text; a picture in it is named, not shown."""
	if isinstance(content, str):
		return content
	if not isinstance(content, list):
		return "" if content is None else json.dumps(content)
	parts = []
	for block in content:
		if isinstance(block, dict) and block.get("type") == "text":
			parts.append(str(block.get("text", "")))
		elif isinstance(block, dict) and block.get("type") == "image":
			parts.append("[image]")
		elif isinstance(block, dict) and block.get("type") == "tool_reference":  # what a tool search found
			parts.append(str(block.get("tool_name", "")))
	return "\n".join(parts)
