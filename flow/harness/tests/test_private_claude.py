"""The installed Claude Code itself: what a private value's hiding takes from it (its hook, its shell prefix, where it
keeps output) is in no contract, so an update may break it. Its model is a stand-in here: no network, no account."""

import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from test_private import Asked, results

from flow_harness import config as server_config
from flow_harness.session.private import HIDDEN

VALUE = "made-up-secret-4711"
CLAUDE = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")


def installed() -> bool:
	try:
		return "Claude Code" in subprocess.run([CLAUDE, "--version"], capture_output=True, text=True).stdout
	except OSError:
		return False


class Model(BaseHTTPRequestHandler):
	"""Answers each request with the next step: a tool's name and input, or the last word."""

	def log_message(self, *args):
		pass

	def do_POST(self):
		asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		if not asked.get("stream") or not asked.get("tools"):  # a title or a count of its own
			self.answer("application/json", json.dumps({"input_tokens": 1}))
			return
		self.server.asked.append(json.dumps(asked["messages"]))
		given = [
			part
			for message in asked["messages"]
			if isinstance(message["content"], list)
			for part in message["content"]
			if part["type"] == "tool_result"
		]
		steps, at = self.server.steps, len(given)
		if at < len(steps):
			name, args = steps[at]
			handle = (
				json.dumps(given[0]["content"]).rpartition("- address: ")[2].partition('"')[0]
				if given
				else ""
			)
			args = {
				key: v.replace("{handle}", handle) if isinstance(v, str) else v for key, v in args.items()
			}
			block = {"type": "tool_use", "id": f"toolu_{at}", "name": name, "input": {}}
			delta, why = {"type": "input_json_delta", "partial_json": json.dumps(args)}, "tool_use"
		else:
			block, delta, why = (
				{"type": "text", "text": ""},
				{"type": "text_delta", "text": "Done."},
				"end_turn",
			)
		usage = {"input_tokens": 1, "output_tokens": 1}
		message = {
			"id": f"msg_{at}",
			"type": "message",
			"role": "assistant",
			"model": asked["model"],
			"content": [],
		}
		events = [
			{"type": "message_start", "message": {**message, "stop_reason": None, "usage": usage}},
			{"type": "content_block_start", "index": 0, "content_block": block},
			{"type": "content_block_delta", "index": 0, "delta": delta},
			{"type": "content_block_stop", "index": 0},
			{"type": "message_delta", "delta": {"stop_reason": why}, "usage": usage},
			{"type": "message_stop"},
		]
		self.answer(
			"text/event-stream",
			"".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in events),
		)

	def answer(self, kind, body):
		self.send_response(200)
		self.send_header("Content-Type", kind)
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body.encode())


@pytest.mark.skipif(sys.platform != "linux" or not installed(), reason="Claude Code is not installed")
async def test_the_installed_claude_code_keeps_no_value(tmp_path, monkeypatch):
	(memory := tmp_path / "memory").mkdir()
	monkeypatch.setenv("XDG_RUNTIME_DIR", str(memory))
	monkeypatch.setattr(server_config, "CLAUDE_PATH", CLAUDE)
	server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
	server.asked = []
	server.steps = [
		("mcp__flow__ask_private", {}),
		("Bash", {"command": 'python3 -I "$FLOW_PRIVATE_HELPER" --stdin {handle} -- sh -c "cat; exit 3"'}),
		(
			"Bash",
			{"command": "printf made-up-secret-; printf 4711; seq 20000"},
		),  # long: kept whole beside the transcript
		("Bash", {"command": "printf made-up-secret-; printf 4711", "run_in_background": True}),
		("Bash", {"command": "printf made-up-secret-; printf 4711; sleep 9", "timeout": 1500}),
	]
	threading.Thread(target=server.serve_forever, daemon=True).start()
	home = tmp_path / "claude"
	env = {
		"CLAUDE_CONFIG_DIR": home,
		"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
		"ANTHROPIC_API_KEY": "made-up",
		"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
	}
	asked = Asked(tmp_path, monkeypatch, timeout=60)
	try:
		token = await asked.start(
			model="claude-haiku-5-5",
			claude_code={
				"launcher": ["env", *(f"{k}={v}" for k, v in env.items())],
				"permission_mode": "bypassPermissions",
			},
		)
		assert await asked.give(token, address=VALUE)
		entries = await asked.ended(seconds=60)
	finally:
		server.shutdown()

	told = results(entries)
	assert len(told) == len(server.steps), told
	assert HIDDEN in told[1] and "Exit code 3" in told[1]
	assert HIDDEN in told[2]
	assert VALUE not in "".join(server.asked)  # all the model ever read
	(session,) = {file.stem for file in home.glob("projects/*/*.jsonl")}
	kept = [file for file in home.rglob("*") if file.is_file()]
	assert any("tool-results" in file.parts for file in kept)
	tasks = [
		file
		for folder in ("/tmp", "/var/tmp")
		for file in Path(folder).glob(f"claude-{os.getuid()}/*/{session}/tasks/*")
	]
	assert tasks
	for file in [*kept, *tasks, *(one for one in asked.state.rglob("*") if one.is_file())]:
		assert VALUE.encode() not in file.read_bytes(), file
	assert list(memory.glob("flow-private-*")) == []
	for folder in {file.parents[2] for file in tasks}:  # named after this test's own work folder
		shutil.rmtree(folder)
