"""One codex app-server over stdio. Its own MCP child talks back over a private socket."""

import asyncio
import contextlib
import json
import os
import shlex
import shutil
import sys
import tempfile
import uuid
from time import monotonic
from typing import cast

from flow_harness import config as server_config
from flow_harness.codex import tools
from flow_harness.engines.process import Process
from flow_harness.engines.run import Run, _SessionLost, _user_blocks
from flow_harness.events import (
	AssistantMessage,
	CompactionEnded,
	CompactionStarted,
	EngineCompacted,
	Limits,
	LimitWindow,
	ProviderErrorKind,
	RunStarted,
	TextDelta,
	ThinkingContent,
	ThinkingDelta,
	ToolCallStarted,
	Usage,
)
from flow_harness.model import ProviderError
from flow_harness.model.tool_display import tool_call_display_ready_event
from flow_harness.session.private import HIDDEN

_TIMEOUT = 60
# A miss belongs to one chat and endpoint. Forget it when this daemon ends.
_retry_at: dict[tuple[str, str, str, int], float] = {}
_OFF = ("hooks", "apps", "plugins", "memories", "browser_use", "computer_use")


def codex_path() -> str:
	path = server_config.CODEX_PATH or shutil.which("codex")
	if not path:
		path = os.path.expanduser("~/.local/bin/codex")
		if not os.path.exists(path):
			raise RuntimeError("Codex is not installed: no `codex` on PATH; set FLOW_CODEX_PATH")
	return path


def _input(blocks):
	items = []
	for block in blocks:
		if block["type"] == "image":
			source = block["source"]
			items.append({"type": "image", "url": f"data:{source['media_type']};base64,{source['data']}"})
		else:
			items.append(block)
	return items


def _error(error, redact=str):
	info = error.get("codexErrorInfo")
	detail = error["message"]
	if any(
		s in detail.lower()
		for s in ("invalid_encrypted_content", "no rollout found", "thread not found", "no thread found")
	):
		return _SessionLost()
	status = None
	if isinstance(info, dict):
		status = next(
			(
				value["httpStatusCode"]
				for value in info.values()
				if isinstance(value, dict) and value.get("httpStatusCode")
			),
			info.get("httpStatusCode"),
		)
	kinds: dict[int, ProviderErrorKind] = {401: "auth", 403: "auth", 429: "rate_limit", 503: "overloaded"}
	kind: ProviderErrorKind = kinds.get(status, "unknown")
	if info == "unauthorized":
		kind = "auth"
	elif info == "serverOverloaded":
		kind = "overloaded"
	elif info == "usageLimitExceeded":
		kind = "rate_limit"
	elif info == "modelNotFound":
		kind = "invalid_request"
	return ProviderError(
		kind=kind, retryable=kind == "overloaded", provider="codex", status_code=status, detail=redact(detail)
	)


class _Run(Run[asyncio.StreamWriter]):
	# A stop just after item/completed can leave the result out of Codex's own transcript.
	_replay_stopped_results = True
	_call_key = "callId"
	_would_stop = "A question would stop your background commands. Wait for them to finish before asking."

	async def _start(self):
		config = self._inputs.config
		self._servers = config.codex.mcp_servers
		self._folder = tempfile.TemporaryDirectory(prefix="flow-", dir="/tmp")
		self._path = self._folder.name + "/mcp"
		self._server = await asyncio.start_unix_server(self._connect, self._path, limit=64 * 1024 * 1024)
		env = {
			k: v
			for k, v in os.environ.items()
			if k == "CODEX_HOME"
			or not k.startswith(("CLAUDE", "ANTHROPIC_", "FLOW_", "T3", "CODEX_", "OPENAI_", "AI_AGENT"))
		}
		args = [codex_path(), "app-server"]
		self._guards = {}
		if command := config.codex.pre_tool_use:
			self._guards["preToolUse"] = shlex.join(command) + " || exit 2"
		if any(t.get("private") for t in config.client_tools):
			if self._inputs.private is None:
				raise RuntimeError("Private tools require a private input broker.")
			env.update(await self._inputs.private.serve())
			self._guards["postToolUse"] = shlex.join(
				[sys.executable, "-I", env["FLOW_PRIVATE_HELPER"], "--check"]
			)
		for flag in _OFF:
			args.extend(("--enable" if flag == "hooks" and self._guards else "--disable", flag))
		for event, command in self._guards.items():
			name = event[0].upper() + event[1:]
			args.extend(
				(
					"-c",
					f"hooks.{name}="
					+ '[{matcher=".*",hooks=[{type="command",timeout=10,onFailure="block",command='
					+ json.dumps(command, ensure_ascii=False)
					+ "}]}]",
				)
			)
		return await Process.start(
			args,
			name="Codex",
			cwd=config.cwd,
			launcher=config.codex.launcher,
			env=env,
		)

	def _failure_text(self, text: str) -> str:
		values = {
			form
			for server in self._servers.values()
			for value in server.headers.values()
			if value
			for form in (value, json.dumps(value)[1:-1], repr(value)[1:-1])
		}
		for value in sorted(values, key=len, reverse=True):
			text = text.replace(value, HIDDEN)
		return text

	def _connect(self, reader, writer):
		self._spawn(self._serve(reader, writer))

	async def _serve(self, reader, writer):
		try:
			async for line in reader:
				message = json.loads(line)
				if "id" in message and "method" in message:
					self._inbox.put_nowait(("line", {"mcp": message, "writer": writer}))
		finally:
			writer.close()

	def _reply(self, writer, message, result):
		writer.write(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}).encode() + b"\n")

	def _cleanup(self):
		for _, timer in (*self._pending.values(), *self._early_calls.values()):
			timer.cancel()
		if self._server:
			self._server.close()
		if self._folder:
			self._folder.cleanup()

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._pending = {}
		self._early_calls = {}
		self._opened = ""
		self._first = ""
		self._folder = self._server = None
		self._turn = None
		self._starting = False
		self._commands = set()
		self._outlived = set()
		self._ends = []
		self._rounds = 0
		self._used_tool = False
		self._interrupt_sent = False
		self._serial = 0
		self._model = self._inputs.model_name.rpartition("/")[2]

	def _request(self, method, **params):
		self._serial += 1
		# An unavailable status report must not block the chat. A late reply is harmless.
		if method == "mcpServerStatus/list":
			timeout = ("line", {"id": self._serial, "result": {}})
		else:
			timeout = (
				"failed",
				ProviderError(
					kind="timeout",
					retryable=True,
					status_code=None,
					provider="codex",
					detail=f"No answer to {method}",
				),
			)
		seconds = min(_TIMEOUT, 10) if method == "mcpServerStatus/list" else _TIMEOUT
		timer = asyncio.get_running_loop().call_later(seconds, self._inbox.put_nowait, timeout)
		self._pending[self._serial] = (method, timer)
		self._process.send({"id": self._serial, "method": method, "params": params})

	def _begin(self, prompt):
		self._prompt = prompt
		self._request(
			"initialize", clientInfo={"name": "flow", "version": "1"}, capabilities={"experimentalApi": True}
		)

	def _check_guard(self, result):
		hooks = [h for row in result["data"] for h in row["hooks"] if h["enabled"]]
		loaded = {h["eventName"]: h.get("command") for h in hooks}
		if (
			any(row.get("errors") for row in result["data"])
			or len(hooks) != len(self._guards)
			or loaded != self._guards
			or any(h["source"] != "sessionFlags" or h["matcher"] != ".*" or h["async"] for h in hooks)
		):
			others = ", ".join(
				f"{h.get('sourcePath') or h['source']} ({h['source']}): {h.get('command') or h['eventName']}"
				for h in hooks
				if h["source"] != "sessionFlags" or h.get("command") != self._guards.get(h["eventName"])
			)
			raise RuntimeError(
				"Codex must load only the session PreToolUse and PostToolUse guards. "
				+ (f"Other enabled hooks: {others}" if others else "Check the enabled hooks.")
			)
		return hooks

	def _open_thread(self, inherited, trust=None):
		inputs = self._inputs
		for key in (
			"model_provider",
			"service_tier",
			"model_instructions_file",
			"instructions",
			"developer_instructions",
			"skills",
			"profile",
		):
			if inherited.get(key):
				raise RuntimeError(f"Codex inherited {key}. Remove it before starting this chat.")
		if inherited.get("notify"):
			raise RuntimeError("Codex has a notify command. Remove it before starting this chat.")
		overrides = {"hooks.state": trust} if trust else {}
		for name in inherited.get("mcp_servers") or {}:
			if name in ("flow", *self._servers) or "." in name:
				raise RuntimeError(
					f"Remove the conflicting Codex MCP server {name} before starting this chat."
				)
			overrides[f"mcp_servers.{name}.enabled"] = False
		if threshold := inputs.config.compact_threshold_tokens:
			overrides["model_auto_compact_token_limit"] = threshold
		now = monotonic()
		for key, until in list(_retry_at.items()):
			if until <= now:
				del _retry_at[key]
		self._checking = {}
		for name, server in self._servers.items():
			key = (inputs.session_id, name, server.url, hash(frozenset(server.headers.items())))
			if key not in _retry_at:
				self._checking[name] = key
		params: dict = dict(
			cwd=inputs.config.cwd,
			approvalPolicy="never",
			sandbox="danger-full-access",
			model=self._model,
			developerInstructions=inputs.config.system_prompt or None,
			config={
				**overrides,
				"skills.config": self._disabled_skills,
				# Wait up to each server's startup timeout instead of dropping slow tools after 1s.
				"mcp_optional_startup_grace_ms": 0,
				**{
					f"mcp_servers.{name}": {
						**server.model_dump(exclude_none=True, exclude={"headers"}),
						**({"http_headers": server.headers} if server.headers else {}),
						"enabled": name in self._checking,
						"startup_timeout_sec": 10,
						"omit_tools_from": ["code_mode", "deferred"],
						"default_tools_approval_mode": "approve",
					}
					for name, server in self._servers.items()
				},
				"mcp_servers.flow": tools.server(self._path),
				"web_search": "live" if inputs.config.codex.web_search else "disabled",
				"agents.enabled": False,
				"project_doc_fallback_filenames": ["CLAUDE.md"],
			},
		)
		method = "thread/start"
		if ref := inputs.engine_ref:
			thread, _, turn = ref.removeprefix("codex:").partition("/")
			params.update(threadId=thread, excludeTurns=True)
			method = "thread/resume"
			if ref != inputs.engine_tail:
				method = "thread/fork"
				params["lastTurnId"] = turn
		self._request(method, **params)

	def _answer(self, line):
		if line["id"] not in self._pending:
			return
		method, timer = self._pending.pop(line["id"])
		timer.cancel()
		if method == "mcpServerStatus/list":
			status = {s["name"]: s.get("runtimeStatus") for s in line.get("result", {}).get("data", [])}
			for name, key in self._checking.items():
				if status.get(name) == "authenticationRequired":
					text = f"The {name} connector needs sign-in in Codex. Say so if needed. Continue with other tools."
				elif status.get(name) in (None, "failed"):
					_retry_at[key] = monotonic() + 600
					text = f"The {name} connector did not answer. Continue without it."
				else:
					continue
				self._prompt.insert(0, {"type": "text", "text": text})
			self._start_turn()
			return
		if "error" in line:
			if method == "turn/steer" and "active turn" in line["error"]["message"].lower():
				return  # its unacknowledged words start a new turn at turn/completed
			raise _error(line["error"], self._failure_text)
		if method == "initialize":
			self._process.send({"method": "initialized"})
			self._request("config/read", cwd=self._inputs.config.cwd)
		elif method == "config/read":
			self._inherited = line["result"]["config"]
			self._request("skills/list", cwds=[self._inputs.config.cwd], forceReload=True)
		elif method == "skills/list":
			# The session supplies its own skill instructions. An empty config alone
			# still lets Codex discover skills from its home and the working tree.
			self._disabled_skills = [
				{"path": skill["path"], "enabled": False}
				for row in line["result"]["data"]
				for skill in row["skills"]
				if skill["enabled"]
			]
			if self._guards:
				self._request("hooks/list", cwds=[self._inputs.config.cwd])
			else:
				self._open_thread(self._inherited)
		elif method == "hooks/list":
			hooks = self._check_guard(line["result"])
			if self._opened:
				if any(h["trustStatus"] != "trusted" for h in hooks):
					raise RuntimeError("Codex did not trust the session PreToolUse or PostToolUse guard.")
				self._ready()
			else:
				trust = {h["key"]: {"trusted_hash": h["currentHash"]} for h in hooks}
				self._open_thread(self._inherited, trust)
		elif method in ("thread/start", "thread/resume", "thread/fork"):
			self._opened = line["result"]["thread"]["id"]
			if self._guards:
				self._request("hooks/list", threadId=self._opened)
			else:
				self._ready()

	def _ready(self):
		if self._checking and not self._compacting:
			self._request("mcpServerStatus/list", threadId=self._opened, detail="toolsAndAuthOnly")
		else:
			self._start_turn()

	def _start_turn(self):
		self._ref = self._opened
		if self._compacting:
			self._starting = True
			self._request("thread/compact/start", threadId=self._ref)
		else:
			self._send_user("", self._prompt)

	def _send_user(self, message_id, blocks):
		if self._starting or not self._ref:
			return  # send once the turn exists
		params = dict(threadId=self._ref, input=_input(blocks))
		if message_id:
			params["clientUserMessageId"] = message_id
		if self._turn:
			self._request("turn/steer", expectedTurnId=self._turn, **params)
		else:
			self._starting = True
			self._first = message_id
			effort = self._inputs.reasoning_effort
			self._request("turn/start", effort="low" if effort in ("off", "minimal") else effort, **params)

	async def _interrupt(self):
		# Before turn/started an interrupt is rejected. Never start a turn just to stop it.
		with contextlib.suppress(TimeoutError):
			async with asyncio.timeout(5):
				if self._starting:
					self._turn = await self._wait_turn("turn/started")
				if self._turn:
					self._request("turn/interrupt", threadId=self._ref, turnId=self._turn)
					await self._wait_turn("turn/completed")
		await self._process.stop()

	async def _wait_turn(self, method):
		while True:
			kind, line = await self._inbox.get()
			if kind in ("eof", "failed"):
				return None
			if kind == "line" and isinstance(line, dict) and line.get("method") == method:
				return cast(dict, line)["params"]["turn"]["id"]

	async def _on_line(self, line):
		if "writer" in line:
			message = line["mcp"]
			if message["method"] == "tools/call":
				params = message["params"]
				# The socket can outrun stdout, even turn/started. Only the item owns log order.
				key = params["_meta"]["callId"]
				if key not in self._calls:
					timer = asyncio.get_running_loop().call_later(
						_TIMEOUT,
						self._inbox.put_nowait,
						("failed", TimeoutError("No Codex item for the tool call")),
					)
					self._early_calls[key] = (line, timer)
					return
			self._on_mcp(line["writer"], message)
			return
		method = line.get("method")
		p = line.get("params", {})
		if not method:
			self._answer(line)
		elif "id" in line:
			self._process.send(
				{"id": line["id"], "error": {"code": -32601, "message": "Unsupported request"}}
			)
		elif method == "turn/started":
			self._starting = False
			self._turn = p["turn"]["id"]
			self._between = False
			for key, message in list(self._steered.items()):
				if key != self._first:
					self._send_user(key, _user_blocks(message, self._inputs))
		elif method == "turn/completed":
			return self._completed(p["turn"])
		elif method == "item/agentMessage/delta":
			self._emit(TextDelta(text=p["delta"]))
		elif method == "item/reasoning/summaryTextDelta":
			self._emit(ThinkingDelta(thinking=p["delta"]))
		elif method in ("item/started", "item/completed"):
			self._item(p["item"], method == "item/completed")
		elif (
			method == "thread/tokenUsage/updated" and self._turn and p.get("turnId", self._turn) == self._turn
		):
			usage = p["tokenUsage"]
			last = usage["last"]
			event = Usage(
				input_tokens=last["inputTokens"],
				output_tokens=last["outputTokens"],
				cache_read_tokens=last["cachedInputTokens"],
				cache_write_tokens=last.get("cacheWriteInputTokens") or 0,
				context_window=usage.get("modelContextWindow"),
				model=self._model,
			)
			if event.input_tokens or event.output_tokens:
				self._budget.add(event)
				self._emit(event)
				self._rounds += 1
				if self._rounds >= self._inputs.config.max_turns and self._used_tool and not self._gated:
					await self._interrupt()
					return "max_turns"
				self._used_tool = False
		elif method == "account/rateLimits/updated":
			windows = {}
			for key in ("primary", "secondary"):
				if window := p["rateLimits"].get(key):
					minutes = window.get("windowDurationMins")
					name = {10080: "seven_day", 300: "five_hour"}.get(minutes, key)
					windows[name] = LimitWindow(
						used=window["usedPercent"] / 100,
						resets_at=window.get("resetsAt"),
						status="rejected" if window["usedPercent"] >= 100 else "allowed",
					)
			if windows:
				self._emit(Limits(windows=windows))
		elif method == "mcpServer/startupStatus/updated" and p["name"] == "flow" and p["status"] == "failed":
			raise RuntimeError(self._failure_text(p.get("error") or "Flow tools unavailable"))

	def _completed(self, turn):
		self._turn = None
		if self._gated:
			self._hand_back()
			return "paused"
		if turn.get("error"):
			raise _error(turn["error"], self._failure_text)
		if turn["status"] != "completed":
			return "aborted"
		self._between = True
		self._outlived.update(self._commands)
		if self._ends:
			self._wake()
			return None
		if self._steered:
			key, message = next(iter(self._steered.items()))
			self._send_user(key, _user_blocks(message, self._inputs))
		if self._send_steering() or self._starting:
			return None
		if self._commands:
			self._rest("done")
			return None
		return "done"

	def _assistant(self, content, stop="stop"):
		self._emit(
			AssistantMessage(
				content=content,
				api="codex",
				provider="codex",
				model=self._model,
				response_id=f"codex:{self._ref}/{self._turn}",
				stop_reason=stop,
			)
		)

	def _tool(self, item):
		if item["id"] in self._calls:
			return
		if call := tools.call(item, self._templates):
			self._used_tool = True
			self._calls[call.id] = (call, None)
			self._open[call.id] = None
			self._emit(ToolCallStarted(id=call.id, name=call.name))
			if display := tool_call_display_ready_event(
				call.id, call.name, call.arguments, display_template=self._templates.get(call.name)
			):
				self._emit(display)
			self._assistant([call], "tool_use")
			if early := self._early_calls.pop(call.id, None):
				line, timer = early
				timer.cancel()
				self._inbox.put_nowait(("line", line))
			if item["type"] == "commandExecution":
				self._commands.add(call.id)
				self._background.tasks = len(self._commands)

	def _item(self, item, done):
		kind, key = item["type"], item["id"]
		if kind == "contextCompaction":
			# Codex gives no summary. Keep the log for a switch or a lost thread.
			if done:
				self._emit(EngineCompacted())
			self._emit((CompactionEnded if done else CompactionStarted)(reason=self._compact_reason))
		elif not done:
			if kind != "webSearch":  # its query only comes with the completed item
				self._tool(item)
		elif kind == "agentMessage" and not self._gated:
			self._assistant(item["text"])
		elif kind == "reasoning" and item.get("summary"):
			self._assistant([ThinkingContent(thinking="\n".join(item["summary"]))])
		elif kind == "userMessage":
			if message := self._steered.pop(item.get("clientId"), None):
				self._emit(message)
		elif key in self._own_calls:
			if not self._interrupt_sent and any(call.id == key for call in self._gated):
				self._interrupt_sent = True
				self._request("turn/interrupt", threadId=self._ref, turnId=self._turn)
		elif key in self._open or kind == "webSearch":
			self._tool(item)
			self._open.pop(key)
			result = tools.result(item, self._calls[key][0])
			if kind == "mcpToolCall" and (result.is_error or item.get("error")):
				result.content = self._failure_text(result.content)
			if self._inputs.private:
				self._inputs.private.hide_in(result)
			self._emit(result)
			if key in self._commands:
				self._commands.remove(key)
				self._background.tasks = len(self._commands)
				if key in self._outlived:
					self._outlived.remove(key)
					text = f"Background command ended (exit {item.get('exitCode')}): {item['command']}\n{result.content[-8000:]}"
					self._ends.append({"type": "text", "text": text})
					if self._resting:
						self._wake()

	def _wake(self):
		self._rest(None)
		self._send_user("", self._ends)
		self._ends = []


run = _Run.run
resume = _Run.resume


async def compact(instructions, inputs):
	yield RunStarted(run_id=uuid.uuid4().hex[:12])
	if not inputs.engine_ref:
		raise RuntimeError("nothing to compact")
	if instructions:
		raise ValueError("Codex does not accept compaction instructions")
	async for event in _Run(inputs, compacting=True).events([]):
		yield event
