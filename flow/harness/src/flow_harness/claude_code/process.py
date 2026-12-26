"""One `claude` process: started for a run, spoken to in JSON lines, gone after it."""

from __future__ import annotations

import os
import shutil

from flow_harness import config as server_config

# Another Claude Code session's ids, the app Flow was started from, and keys that would
# replace the machine's own sign-in.
_DROPPED_ENV = ("CLAUDE", "ANTHROPIC_", "T3", "AI_AGENT", "FLOW_")
# the folder of its settings, and the sign-in of an account chosen for this machine (Claude Code keeps it from its shells)
_KEPT_ENV = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
_SET_ENV = {
	# says when nothing is left to do: a background task's end starts a turn of its own
	"CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS": "1",
	# a Flow tool that waits long stays in the turn
	"CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0",
	# what an agent remembers is the app's to keep, not a hidden folder's
	"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
	# a Flow tool may wait for a background job for hours
	"MCP_TOOL_TIMEOUT": str(24 * 60 * 60 * 1000),
}


def claude_path() -> str:
	path = server_config.CLAUDE_PATH or shutil.which("claude")
	if path is None:
		path = os.path.expanduser("~/.local/bin/claude")
		if not os.path.exists(path):
			raise RuntimeError("Claude Code is not installed: no `claude` on PATH; set FLOW_CLAUDE_PATH")
	return path


def child_env() -> dict[str, str]:
	env = {
		name: value
		for name, value in os.environ.items()
		if name in _KEPT_ENV or not name.startswith(_DROPPED_ENV)
	}
	return {**env, **_SET_ENV}
