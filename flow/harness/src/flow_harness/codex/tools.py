"""The fixed MCP declaration and the items Codex uses for tools."""

import sys
from pathlib import Path

from flow_harness.events import ToolCall, ToolResult
from flow_harness.tools.tool import render_tool_display


def server(path):
	# Changing visibility on resume makes Codex tell the model that the tools were removed.
	return {
		"command": sys.executable,
		"args": ["-I", str(Path(__file__).with_name("bridge.py")), path],
		"required": True,
		"omit_tools_from": ["code_mode", "deferred"],
		"tool_timeout_sec": 86400,
		"default_tools_approval_mode": "approve",
	}


def call(item, templates):
	match item["type"]:
		case "commandExecution":
			name, args = "bash", {"command": item["command"]}
		case "fileChange":
			name, args = "edit", {"path": item["changes"][0]["path"], "changes": item["changes"]}
		case "webSearch":
			name, args = "web_search", {"query": item.get("query", "")}
		case "mcpToolCall":
			name, args = item["tool"], item.get("arguments") or {}
			if item["server"] != "flow":
				name = f"mcp__{item['server']}__{name}"
		case _:
			return None
	display = None
	if template := templates.get(name):
		try:
			display = render_tool_display(template, args)
		except (TypeError, ValueError):
			pass
	return ToolCall(id=item["id"], name=name, arguments=args, display=display)


def result(item, call):
	details = {}
	text = item.get("aggregatedOutput") or ""
	if call.name == "bash":
		details["command"] = call.arguments["command"]
		details["exit_code"] = item.get("exitCode")
	elif call.name == "edit":
		text = "\n".join(change["diff"] for change in item["changes"])
		details["path"] = call.arguments["path"]
		details["changes"] = item["changes"]
	elif item.get("result"):
		text = "\n".join(part.get("text", "") for part in item["result"]["content"])
	return ToolResult(
		tool_call_id=call.id,
		name=call.name,
		content=text or str(item.get("error") or ""),
		is_error=item.get("status") in ("failed", "declined") or bool(item.get("exitCode")),
		details=details,
	)
