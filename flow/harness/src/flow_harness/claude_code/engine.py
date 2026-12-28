"""Runs a session's turns on Claude Code, and yields Flow's events for them.

`run`, `resume` and `compact` stand in for the ones of `agent/loop.py`: they yield events and
raise errors, and the session saves them as they arrive. Claude Code keeps its own transcript;
Flow's log holds what a person reads, plus the place to go on from: every assistant message
carries `<claude session>/<claude message>` as its `response_id`.

One process serves one run. A turn that leaves sub-agents or commands going in the background does not
end the run: it waits for them and takes the turns Claude Code starts when they finish. An idle or
paused session holds no process, and one that comes back, also after a restart of the daemon, resumes
Claude Code's session.

The session's own tools reach Claude Code as an MCP server spoken over the same pipe, and run by
`loop.settle_calls`. A call that needs the user ends the turn: Claude Code is told the answer comes
later, the run pauses in the log, and `resume` gives the result to a new process as a message.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import glob
import json
import logging
import os
import re
import shlex
import tempfile
import time
import uuid
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from flow_harness.agent import loop
from flow_harness.agent.loop import LoopInputs
from flow_harness.claude_code import tools as names
from flow_harness.claude_code.process import child_env, claude_path
from flow_harness.engines.process import Process
from flow_harness.engines.run import _SERVER, Run, _SessionLost
from flow_harness.engines.run import _asking as _asking
from flow_harness.engines.run import _closing as _closing
from flow_harness.events import (
	AnyEvent,
	AssistantContent,
	AssistantMessage,
	AttachmentContent,
	Compaction,
	CompactionEnded,
	CompactionStarted,
	Limits,
	LimitWindow,
	ProviderErrorKind,
	Retry,
	RunEnded,
	RunEndReason,
	RunStarted,
	StopReason,
	TextContent,
	TextDelta,
	ThinkingContent,
	ThinkingDelta,
	ToolCall,
	ToolCallStarted,
	ToolResult,
	Usage,
	UserMessage,
)
from flow_harness.model import ProviderError
from flow_harness.model.catalog import model_facts
from flow_harness.model.tool_display import tool_call_display_ready_event
from flow_harness.session.config import ClaudeCodeConfig
from flow_harness.session.transcript import interrupted_result

NAME = "claude-code"
_SHELL = Path(__file__).with_name("shell.sh")
_PREFIX = f"mcp__{_SERVER}__"
_EFFORT = {"off": "low", "minimal": "low"}
_INTERRUPT_SECONDS = 1.0
_QUIET_SECONDS = 10.0  # with no background task left, how long a further turn may take to begin
_COMPACT_AT = 300_000  # tokens, when the session sets none: a larger chat costs much with each turn
_LEAST_WINDOW = 100_000  # the smallest Claude Code takes
_WOULD_STOP = (
	"This call asks the user, which pauses the chat and would stop your background work that is still "
	"running. It has not run. Wait for that work to end (end your turn: you are told when it does), or stop "
	"it with TaskStop, and then make this call again."
)
_STOPS: dict[str, StopReason] = {"tool_use": "tool_use", "max_tokens": "length"}
_TASK_ENDS: dict[str, RunEndReason] = {"completed": "done", "failed": "error"}
_ERRORS: dict[str, tuple[ProviderErrorKind, bool]] = {
	"authentication_failed": ("auth", False),
	"oauth_org_not_allowed": ("auth", False),
	"billing_error": ("rate_limit", False),
	"rate_limit": ("rate_limit", False),
	"overloaded": ("overloaded", True),
	"server_error": ("overloaded", True),
	"invalid_request": ("invalid_request", False),
	"model_not_found": ("invalid_request", False),
}
_logger = logging.getLogger(__name__)
_context_windows: dict[str, int] = {}


async def compact(instructions: str | None, inputs: LoopInputs) -> AsyncIterator[AnyEvent]:
	yield RunStarted(run_id=uuid.uuid4().hex[:12])
	if inputs.engine_ref is None:
		raise RuntimeError("nothing to compact")
	command = f"/compact {instructions}" if instructions else "/compact"
	async for event in _Run(inputs, compacting=True).events([{"type": "text", "text": command}]):
		yield event


@dataclass
class _Streaming:
	"""The main agent's message while its pieces arrive."""

	id: str
	model: str
	content: list[AssistantContent] = field(default_factory=list)
	uuid: str = ""
	stop_reason: str | None = None
	usage: dict = field(default_factory=dict)


class _Run(Run[str]):
	_call_key = "claudecode/toolUseId"
	_would_stop = _WOULD_STOP

	def __init__(self, inputs: LoopInputs, *, compacting: bool = False) -> None:
		super().__init__(inputs, compacting=compacting)
		self._message: _Streaming | None = None
		self._counted: dict[str, dict] = {}  # a sub-agent's message by id: what of its usage is counted
		self._last_usage: Usage | None = None  # waits for the window and the cost, known at the end
		self._cost = inputs.engine_cost if inputs.engine_ref else 0.0  # Claude Code counts the whole session
		# a chat made elsewhere (`continue_from`): its total holds a past this log never paid for
		self._carried = inputs.engine_ref is not None and inputs.engine_carried
		self._priced = 0.0  # this run's own calls at the list's prices
		self._stop_reason: StopReason = "stop"
		self._children: dict[str, str] = {}  # running sub-agents: call id -> agent
		self._launched: set[str] = set()  # those in the background whose call has no result in the log yet
		self._agents: dict[str, str] = {}  # background tasks that are sub-agents: task id -> call id
		self._woken: dict[str, str] = {}  # finished sub-agents sent a message: task id -> the message
		self._said: dict[str, str] = {}  # each sub-agent's last words
		self._used_background = False
		self._quiet: asyncio.TimerHandle | None = None
		self._summary_next = False
		self._limit_resets: float | None = None
		self._config_path: str | None = None

	async def _start(self):
		config = self._inputs.config
		return await Process.start(
			name="Claude Code",
			args=[claude_path(), *self._arguments()],
			cwd=config.cwd,
			launcher=config.claude_code.launcher,
			env={**child_env(), **await self._private_env()},
		)

	def _begin(self, prompt):
		config = self._inputs.config
		self._send_control(
			"start",
			{
				"subtype": "initialize",
				"sdkMcpServers": [_SERVER],
				"hooks": {
					"PostToolUse": [
						{"matcher": f"{_PREFIX}.*", "hookCallbackIds": ["settled"]},
						# only where a tool may bring one: each call then waits for Flow's answer
						*([{"hookCallbackIds": ["private"]}] if self._may_hold_private() else ()),
					]
				},
				**({"appendSystemPrompt": config.system_prompt} if config.system_prompt else {}),
				**({} if self._keeps_prompt() else {"systemPromptSnapshot": False}),
			},
		)
		self._send_user(str(uuid.uuid4()), prompt)

	def _cleanup(self):
		if self._config_path is not None:
			with contextlib.suppress(OSError):
				os.unlink(self._config_path)

	def _keeps_prompt(self) -> bool:
		"""Whether a resumed chat goes on with the prompt and tools Claude Code recorded, which keeps its cache.
		A chat made elsewhere holds the other app's until a compaction."""
		own = self._inputs.config.claude_code
		return own.prompt_snapshot and not (own.continue_from and not self._inputs.engine_compacted)

	def _arguments(self) -> list[str]:
		inputs, config, own = self._inputs, self._inputs.config, self._inputs.config.claude_code
		tools = list(own.tools if own.tools is not None else names.claude_tools(config.tools))
		if {"Agent", "Bash"} & set(tools) and "TaskStop" not in tools:
			tools.append("TaskStop")
		# only with tool search does Claude Code keep the cache of a chat that gains or loses a tool
		changeable = self._own_tools() or own.mcp_servers or own.own_mcp
		if changeable and not {"default", "ToolSearch"} & set(tools):
			tools.append("ToolSearch")
		arguments = [
			*("-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"),
			*("--include-partial-messages", "--replay-user-messages", "--forward-subagent-text"),
			# what it may do is `--tools`, the launcher, and Flow's own gate for Flow's tools
			*("--permission-mode", own.permission_mode, "--tools", ",".join(tools)),
			*(() if own.own_mcp else ("--strict-mcp-config",)),
			*("--mcp-config", self._mcp_config()),
			*("--setting-sources", ",".join(own.setting_sources)),
			*(("--disallowedTools", ",".join(disallowed)) if (disallowed := _hidden(own)) else ()),
			*(("--settings", json.dumps(settings)) if (settings := self._settings()) else ()),
			*("--max-turns", str(config.max_turns)),
		]
		provider, _, model = inputs.model_name.rpartition("/")
		if "mock" not in (provider, model):
			arguments += ["--model", model]
		if inputs.reasoning_effort is not None:
			arguments += ["--effort", _EFFORT.get(inputs.reasoning_effort, inputs.reasoning_effort)]
		compact_at = config.compact_threshold_tokens or _COMPACT_AT
		arguments += ["--autocompact", str(max(compact_at, _LEAST_WINDOW))]
		for folder in own.add_dirs:
			arguments += ["--add-dir", folder]
		if inputs.engine_ref is not None:
			session, _, message = inputs.engine_ref.partition("/")
			arguments += ["--resume", session]
			if inputs.engine_ref != inputs.engine_tail:  # the conversation was rewound: branch there
				arguments += ["--resume-session-at", message, "--fork-session"]
		return arguments

	def _mcp_config(self) -> str:
		"""Inline when each server is a bare address (a fenced launcher may not let the process
		read the temp folder); else in a private file, as it may carry keys and arguments are public."""
		servers = self._inputs.config.claude_code.mcp_servers
		data = json.dumps({"mcpServers": {**servers, _SERVER: {"type": "sdk", "name": _SERVER}}})
		if all(_keyless(server) for server in servers.values()):
			return data
		handle, self._config_path = tempfile.mkstemp(prefix="flow-mcp-", suffix=".json")
		with os.fdopen(handle, "w") as file:
			file.write(data)
		return self._config_path

	# --- the process ---

	def _send_user(self, message_id: str, blocks: list[dict]) -> None:
		text = blocks[0]["text"] if len(blocks) == 1 and blocks[0]["type"] == "text" else None
		self._process.send(
			{
				"type": "user",
				"uuid": message_id,
				"session_id": "",
				"parent_tool_use_id": None,
				"message": {"role": "user", "content": text if text is not None else blocks},
			}
		)

	def _send_control(self, request_id: str, request: dict) -> None:
		self._process.send({"type": "control_request", "request_id": request_id, "request": request})

	def _respond(self, request_id: str, response: dict) -> None:
		self._process.send(
			{
				"type": "control_response",
				"response": {"subtype": "success", "request_id": request_id, "response": response},
			}
		)

	async def _interrupt(self) -> None:
		"""Let Claude Code note the stop in its own transcript, then end whatever is left."""
		self._send_control("stop", {"subtype": "interrupt"})
		with contextlib.suppress(TimeoutError):
			async with asyncio.timeout(_INTERRUPT_SECONDS):
				while True:
					kind, item = await self._inbox.get()
					if kind == "eof" or (
						kind == "line" and isinstance(item, dict) and item["type"] == "result"
					):
						break
		await self._process.stop()

	def _has_children(self):
		return bool(self._launched)

	def _cut_children(self) -> list[AnyEvent]:
		"""The run's last events: what still runs ends with it, also when it stops amid a message."""
		if self._message is not None:
			self._message = None
			self._out += [event for event in self._held if event.subagent_id is not None]
			self._held = []
		for child in list(self._children):
			self._end_child(child, "aborted")
		return self._take()

	def _end_child(self, child: str, reason: RunEndReason, note: str = "") -> None:
		agent = self._children.pop(child, None)
		if agent is not None:
			for call_id in [call_id for call_id, parent in self._open.items() if parent == child]:
				del self._open[call_id]
				self._emit(
					interrupted_result(self._calls[call_id][0]).model_copy(update={"subagent_id": child})
				)
			self._emit(RunEnded(reason=reason, subagent_id=child))
		if child in self._launched:
			self._launched.discard(child)
			call, parent = self._calls[child]
			said = self._said.get(child, "") if reason == "done" else ""
			self._emit(
				ToolResult(
					tool_call_id=child,
					name=call.name,
					content=said or note or "The sub-agent was stopped before it finished.",
					is_error=reason == "error",
					details={"agent": agent, "subagent_id": child, "end_reason": reason},
					subagent_id=parent,
				)
			)

	def _rest(self, reason: RunEndReason | Exception | None) -> None:
		super()._rest(reason)
		if self._quiet is not None:
			self._quiet.cancel()
			self._quiet = None
		if reason is not None and not self._background.tasks:
			# `idle` or a further turn follows at once; a task that was stopped may bring neither
			self._quiet = asyncio.get_running_loop().call_later(
				_QUIET_SECONDS, self._inbox.put_nowait, ("quiet", None)
			)

	async def _on_line(self, line: dict) -> RunEndReason | Exception | None:
		kind = line.get("type")
		if kind == "stream_event" and line.get("parent_tool_use_id") is None:
			self._on_stream(line["event"])
		elif kind == "assistant":
			self._on_assistant(line)
		elif kind == "user":
			await self._on_user(line)
		elif kind == "control_request":
			self._on_request(line)
		elif kind == "system":
			return self._on_system(line)
		elif kind == "rate_limit_event":
			info = line.get("rate_limit_info", {})
			if info.get("status") == "rejected":
				self._limit_resets = info.get("resetsAt")
			if windows := _limits(info):
				self._emit(Limits(windows=windows))
		elif kind == "result":
			return self._on_result(line)
		return None

	def _on_stream(self, event: dict) -> None:
		kind = event["type"]
		if kind == "message_start":
			message = event["message"]
			self._flush_usage()
			if self._message is not None:  # the last one broke off, and Claude Code asks again
				if self._message.content:
					self._finish_message(self._message)
				else:
					self._out.append(Retry(status="started", attempt=2))
			self._message = _Streaming(
				message["id"], message["model"], usage=dict(message.get("usage") or {})
			)
		elif self._message is None:
			return
		elif kind == "content_block_start":
			block = event["content_block"]
			if block["type"] == "tool_use":
				self._emit(ToolCallStarted(id=block["id"], name=self._name(block["name"])))
		elif kind == "content_block_delta":
			delta = event["delta"]
			if delta["type"] == "text_delta" and delta["text"]:
				self._emit(TextDelta(text=delta["text"]))
			elif delta["type"] == "thinking_delta" and delta["thinking"]:
				self._emit(ThinkingDelta(thinking=delta["thinking"]))
		elif kind == "message_delta":
			self._message.stop_reason = event["delta"].get("stop_reason")
			self._message.usage |= {k: v for k, v in (event.get("usage") or {}).items() if v is not None}
		elif kind == "message_stop":
			self._finish_message(self._message)

	def _on_assistant(self, line: dict) -> None:
		message, parent = line["message"], line.get("parent_tool_use_id")
		if parent is not None and (words := self._woken.pop(line.get("agent_id") or "", None)) is not None:
			self._agents[line["agent_id"]] = parent
			self._start_child(parent, words)
		blocks = [block for item in message["content"] if (block := self._block(item)) is not None]
		if line.get("error"):  # Claude Code's words for a failed request, not the model's
			if parent is None:
				self._error = self._provider_error(line["error"], blocks)
				self._message, held = None, self._held
				self._held = []
				self._out += held
			return
		for block in blocks:
			if isinstance(block, ToolCall):
				self._calls[block.id] = (block, parent)
				self._open[block.id] = parent
				if parent is None:
					ready = tool_call_display_ready_event(
						block.id,
						block.name,
						block.arguments,
						display_template=self._templates.get(block.name),
					)
					if ready is not None:
						self._emit(ready)
		streaming = self._message
		if parent is None and streaming is not None and streaming.id == message["id"]:
			streaming.content += blocks
			streaming.uuid = line["uuid"]
			self._ref = line["session_id"]
			return
		# not streamed: a sub-agent's, or Claude Code fell back to a plain request
		spent = message.get("usage") or {}
		if parent is not None:
			spent = self._uncounted(message["id"], spent)
		whole = _Streaming(message["id"], message["model"], blocks, line["uuid"], usage=spent)
		self._ref = line["session_id"]
		self._finish_message(whole, parent)

	def _uncounted(self, message_id: str, usage: dict) -> dict:
		"""What of a sub-agent's message is not counted yet: it comes a line for each of its blocks, and each line repeats its usage."""
		known = self._counted.get(message_id, {})
		now = {key: value for key, value in usage.items() if isinstance(value, int)}
		self._counted[message_id] = {
			**known,
			**{key: max(value, known.get(key, 0)) for key, value in now.items()},
		}
		return {key: max(value - known.get(key, 0), 0) for key, value in now.items()}

	def _finish_message(self, message: _Streaming, parent: str | None = None) -> None:
		calls = any(isinstance(block, ToolCall) for block in message.content)
		stop: StopReason = "tool_use" if calls else _STOPS.get(message.stop_reason or "", "stop")
		usage = _usage(message.usage, _context_windows.get(message.model), message.model)
		if message.content:
			event = AssistantMessage(
				content=message.content,
				api=NAME,
				provider=NAME,
				model=message.model,
				response_id=f"{self._ref}/{message.uuid}" if parent is None else None,
				stop_reason=stop,
				subagent_id=parent,
			)
			if parent is None:
				self._out.append(event)
				self._stop_reason, self._spoke = stop, True
			else:
				self._emit(event)
				self._said[parent] = event.text or self._said.get(parent, "")
		self._budget.add(usage)
		if self._carried and (facts := model_facts(f"anthropic/{message.model}")):
			self._priced += facts.cost(usage)
		if parent is not None:
			if not usage.input_tokens and not usage.output_tokens:
				return
			self._emit(usage.model_copy(update={"subagent_id": parent}))
			return
		if calls:
			self._out.append(usage)
		else:
			self._last_usage = usage
		self._message = None
		self._out += self._held
		self._held = []

	def _flush_usage(self) -> None:
		if self._last_usage is not None:
			self._out.append(self._last_usage)
			self._last_usage = None

	def _block(self, item: dict) -> AssistantContent | None:
		if item["type"] == "text":
			return TextContent(text=item["text"]) if item["text"] else None
		if item["type"] == "thinking":  # often only a signature, which is Claude Code's to keep
			return ThinkingContent(thinking=item["thinking"]) if item.get("thinking") else None
		if item["type"] != "tool_use":
			return None
		name, arguments = self._name(item["name"]), item["input"]
		if not item["name"].startswith(_PREFIX):
			name, arguments = names.flow_call(item["name"], arguments)
		shown = names.display(name, arguments, self._templates.get(name))
		return ToolCall(id=item["id"], name=name, arguments=arguments, display=shown)

	def _name(self, name: str) -> str:
		return name.removeprefix(_PREFIX) if name.startswith(_PREFIX) else names.flow_name(name)

	async def _on_user(self, line: dict) -> None:
		content, parent = line["message"]["content"], line.get("parent_tool_use_id")
		if self._summary_next and not line.get("isReplay"):
			self._summary_next = False
			self._on_summary(names.result_text(content))
			return
		steered = self._steered.pop(line.get("uuid") or "", None)
		if steered is not None:
			self._between = False
			self._flush_usage()
			self._emit(steered)
			return
		results = [b for b in content if b.get("type") == "tool_result"] if isinstance(content, list) else []
		if parent in self._open and not results:  # one that has ended still gets a line when it was stopped
			self._start_child(parent, names.result_text(content))
		for block in results:
			await self._on_tool_result(block, parent, line.get("tool_use_result"))

	def _start_child(self, child: str, task: str) -> None:
		if child in self._children:
			return
		call = self._calls.get(child)
		self._children[child] = str(call[0].arguments.get("agent") or "general") if call else "general"
		self._emit(RunStarted(run_id=uuid.uuid4().hex[:12], subagent_id=child))
		self._emit(UserMessage(content=task, subagent_id=child))

	async def _on_tool_result(self, block: dict, parent: str | None, raw: object) -> None:
		call_id = block["tool_use_id"]
		if call_id in self._own_calls:  # Flow ran it, or is asking the user
			return
		known = self._calls.get(call_id)
		if parent is not None and known and call_id not in self._open:
			return  # closed when its sub-agent was stopped
		self._open.pop(call_id, None)
		name, arguments = (known[0].name, known[0].arguments) if known else ("unknown", {})
		if name == "subagent" and isinstance(raw, dict) and raw.get("status") == "async_launched":
			self._launched.add(call_id)
			self._agents[str(raw.get("agentId"))] = call_id
			self._start_child(call_id, str(arguments.get("task") or ""))
			return
		content, failed = block.get("content"), bool(block.get("is_error"))
		text = names.result_text(content)
		details = names.result_details(name, arguments, text, raw)
		if name == "subagent":
			agent = self._children.get(call_id, str(arguments.get("agent") or "general"))
			ended = "error" if failed else "done"
			self._end_child(call_id, ended)
			details = {"agent": agent, "subagent_id": call_id, "end_reason": ended}
			if isinstance(raw, dict) and raw.get("content"):  # the report without the note around it
				text = names.result_text(raw["content"])
		self._emit(
			ToolResult(
				tool_call_id=call_id,
				name=name,
				content=text,
				is_error=failed,
				details=details,
				attachments=await self._store_images(call_id, content) if parent is None else [],
				subagent_id=parent,
			)
		)

	async def _store_images(self, call_id: str, content: object) -> list[AttachmentContent]:
		stored: list[AttachmentContent] = []
		if self._inputs.store_image is None or not isinstance(content, list):
			return stored
		for block in content:
			source = block.get("source", {}) if block.get("type") == "image" else {}
			if source.get("type") != "base64":
				continue
			name = f"{call_id}.{source['media_type'].rpartition('/')[2]}"
			try:
				stored.append(await self._inputs.store_image(name, base64.b64decode(source["data"])))
			except Exception:
				_logger.warning("Could not store the image of call %s", call_id, exc_info=True)
		return stored

	def _on_system(self, line: dict) -> RunEndReason | Exception | None:
		kind = line.get("subtype")
		if kind == "status" and line.get("status") == "compacting":
			self._emit(CompactionStarted(reason=self._compact_reason))
		elif kind == "status" and line.get("compact_result") not in (None, "success"):
			message = str(line.get("compact_error") or "compaction failed")
			self._emit(CompactionEnded(reason=self._compact_reason, error_message=message))
		elif kind == "compact_boundary":
			self._summary_next = True
		elif kind == "api_retry":
			self._emit(
				Retry(
					status="scheduled",
					attempt=int(line.get("attempt") or 1),
					max_attempts=line.get("max_retries"),
					delay_seconds=(line.get("retry_delay_ms") or 0) / 1000,
				)
			)
		elif kind == "init" or (kind == "session_state_changed" and line.get("state") == "running"):
			self._between = False
			self._rest(None)
		elif kind == "session_state_changed" and line.get("state") == "idle" and not self._background.tasks:
			return self._end_at_rest()
		elif kind == "background_tasks_changed":
			self._background.tasks = len(line["tasks"])
			self._used_background = self._used_background or bool(line["tasks"])
			self._rest(self._resting)
		elif kind == "task_started" and line.get("task_type") == "local_agent":
			call = self._calls.get(line.get("tool_use_id") or "")
			if call is not None and call[0].name != "subagent":  # a message to one that had finished
				self._woken[line["task_id"]] = str(line.get("prompt") or "")
		elif kind == "task_notification" and (child := self._agents.pop(line["task_id"], None)) is not None:
			reason = _TASK_ENDS.get(line.get("status") or "", "aborted")
			self._end_child(child, reason, str(line.get("summary") or "") if reason != "aborted" else "")
		return None

	def _on_summary(self, summary: str) -> None:
		self._flush_usage()
		summary = summary.partition("\nSummary:\n")[2] or summary  # without its words to the model
		covered = list(self._inputs.messages)
		while not self._spoke and covered and isinstance(covered[-1], UserMessage):
			covered.pop()  # it is read after the summary
		up_to = max((message.seq or 0 for message in covered), default=0)
		self._emit(Compaction(reason=self._compact_reason, summary=summary, compact_up_to_seq=up_to))
		self._emit(CompactionEnded(reason=self._compact_reason))

	def _on_result(self, line: dict) -> RunEndReason | None:
		for model, spent in (line.get("modelUsage") or {}).items():
			if spent.get("contextWindow"):
				_context_windows[model] = spent["contextWindow"]
		cost = float(line.get("total_cost_usd") or 0)
		if self._carried and self._priced:
			self._cost = max(cost - self._priced, 0)  # what it cost before this run is not this run's
			self._out.append(Usage(before=self._cost, standalone=True))
			self._carried = False
		if self._last_usage is not None:
			self._last_usage.cost = max(cost - self._cost, 0)
			self._last_usage.context_window = self._last_usage.context_window or _window(line)
		elif cost > self._cost:  # the turn ended on a tool call, or only compacted
			self._last_usage = Usage(cost=cost - self._cost, standalone=True)
		self._cost = cost
		self._flush_usage()
		if str(line.get("startup_failure_reason") or "").startswith("resume"):
			raise _SessionLost
		if self._gated:
			self._hand_back()
			return "paused"
		failure = self._failure = self._failed_with(line)
		if failure is not None:
			if not self._background.tasks:
				if isinstance(failure, Exception):
					raise failure
				return failure
			self._error = None  # what runs in the background goes on
		if not self._used_background and (line.get("origin") or {}).get("kind") == "task-notification":
			# a task the last process left unfinished gets a turn before the prompt does
			self._spoke = False
			return None
		if self._compacting:
			return "done"
		# a command of Claude Code's own, such as /context
		if failure is None and not self._spoke and line.get("result"):
			self._emit(AssistantMessage(content=line["result"], api=NAME, provider=NAME, model=NAME))
		self._between = self._failure is None
		self._send_steering()
		if self._steered:  # they start the next turn of this process
			self._spoke = False
			return None
		reason: RunEndReason = "length" if self._stop_reason == "length" else "done"
		if not self._used_background:
			return reason
		self._spoke = False
		self._rest(failure or reason)
		return None

	def _failed_with(self, line: dict) -> RunEndReason | Exception | None:
		if line.get("subtype") == "error_max_turns":
			return "max_turns"
		if self._error is not None:
			return self._error
		if line.get("is_error") or line.get("subtype") != "success":
			errors = line.get("errors") or [line.get("result") or line.get("subtype")]
			return RuntimeError("; ".join(str(error) for error in errors))
		return None

	def _provider_error(self, error: str, blocks: Iterable[AssistantContent]) -> ProviderError:
		kind, retryable = _ERRORS.get(error, ("unknown", False))
		detail = " ".join(block.text for block in blocks if isinstance(block, TextContent)) or error
		if kind == "rate_limit" and self._limit_resets:
			detail += f" (resets {time.strftime('%a %d %b %H:%M %Z', time.localtime(self._limit_resets))})"
		return ProviderError(kind=kind, retryable=retryable, status_code=None, provider=NAME, detail=detail)

	# --- Flow's tools, over MCP ---

	def _on_request(self, line: dict) -> None:
		request, request_id = line["request"], line["request_id"]
		if request["subtype"] == "hook_callback":
			if request.get("callback_id") == "private":
				self._respond(request_id, self._without_private(request.get("input") or {}))
				return
			# ends the turn once the calls of this message are done
			stop = {"continue": False, "stopReason": "The user is being asked."}
			self._respond(request_id, stop if self._gated else {})
		elif request["subtype"] == "mcp_message":
			self._on_mcp(request_id, request["message"])
		else:
			self._process.send(
				{
					"type": "control_response",
					"response": {
						"subtype": "error",
						"request_id": request_id,
						"error": f"unsupported request: {request['subtype']}",
					},
				}
			)

	def _may_hold_private(self) -> bool:
		return any(tool.get("private") for tool in self._inputs.config.client_tools)

	async def _private_env(self) -> dict[str, str]:
		private = self._inputs.private
		if private is None or not self._may_hold_private():
			return {}
		return {"CLAUDE_CODE_SHELL_PREFIX": str(_SHELL), **await private.serve()}

	def _without_private(self, call: dict) -> dict:
		"""What the model reads in place of a tool's output that shows a value the user gave in private."""
		shown, private = call.get("tool_response"), self._inputs.private
		if private and (transcript := call.get("transcript_path")):
			# long output is kept beside the transcript, a background command's among the temporary files
			kept, session = glob.escape(transcript.removesuffix(".jsonl")), Path(transcript).stem
			private.written_in(
				f"{kept}/tool-results",
				f"{kept}/subagents",
				*(f"{folder}/claude-{os.getuid()}/*/{session}/tasks" for folder in ("/tmp", "/var/tmp")),
			)
		if not private or (hidden := private.hide(shown)) == shown:
			return {}
		return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": hidden}}

	def _reply(self, request_id: str, message: dict, result: dict) -> None:
		answer = {"jsonrpc": "2.0", "id": message.get("id", 0), "result": result}
		self._respond(request_id, {"mcp_response": answer})

	def _settings(self) -> dict:
		"""What `--settings` adds to Claude Code's own: the session's `settings`, the gate (`_gate`), and the
		CLAUDE.md files it skips."""
		own = self._inputs.config.claude_code
		return {
			**own.settings,
			**(_gate(own, self._own_tools()) if own.mcp_tools or not own.own_mcp else {}),
			**({"claudeMdExcludes": own.memory_excludes} if own.memory_excludes else {}),
		}

	def _own_tools(self) -> list[str]:
		return [
			schema["function"]["name"]
			for schema in loop.tool_schemas(self._server_tools, self._inputs.config)
		]

	def _tool_list(self) -> list[dict]:
		deferred = set(self._inputs.config.claude_code.deferred_tools)
		tools = super()._tool_list()
		for tool in tools:
			if tool["name"] not in deferred:
				tool["_meta"] = {"anthropic/alwaysLoad": True}
		return tools


run = _Run.run
resume = _Run.resume

# The hook before each call of an MCP tool. Of a server `mcp_tools` names, a tool not listed is refused (exit 2). Without
# `own_mcp` it is put before every MCP tool, and refuses one of any server the session did not name: `--strict-mcp-config`
# leaves out the user's setup's servers, not those an agent's definition carries (a user's or a cloned repository's
# `.claude/agents/`), which load for that agent. A call the hook could not judge is refused too (`|| exit 2`), since Claude
# Code lets a call go when a hook fails otherwise.
_GATE = """import json, sys
given = json.loads(sys.argv[1])
name = json.load(sys.stdin).get("tool_name", "")
limits = given["limits"]
# a server's name may hold `__`: the longest one named that the tool's name begins with
server = max((one for one in limits if name.startswith(f"mcp__{one}__")), key=len, default=None)
tool = name.removeprefix(f"mcp__{server}__")
if server is not None:
    # `__` in a tool of a server with no list: it may be the tool of another server, whose name begins with this one's
    listed = limits[server]
    if (tool not in listed) if listed is not None else ("__" in tool):
        print(f"{name} is not one of the tools this agent may use.", file=sys.stderr)
        sys.exit(2)
elif given["only"]:
    print(f"{name} is of a server this agent was not given.", file=sys.stderr)
    sys.exit(2)
"""


def _keyless(server: dict) -> bool:
	"""A remote server named by an address without a query or user, signed in by Claude Code's own OAuth."""
	address = str(server.get("url", ""))
	return (
		server.get("type") in ("http", "sse")
		and set(server) <= {"type", "url", "oauth", "timeout"}
		and set(server.get("oauth") or {}) <= {"callbackPort"}
		and re.fullmatch(r"https?://[^/?#@\s]+(/[^?#@\s]*)?", address) is not None
	)


def _hidden(own: ClaudeCodeConfig) -> list[str]:
	"""`disallowed_tools`, and without `own_mcp` the tools that read a server's resources, which the gate's hook cannot judge:
	their server is in their input, not their name."""
	return [*own.disallowed_tools, *(() if own.own_mcp else ("ListMcpResourcesTool", "ReadMcpResourceTool"))]


def _gate(own: ClaudeCodeConfig, own_tools: list[str]) -> dict:
	"""Settings with the hook that lets through only the listed tools of the servers `mcp_tools` names, and without
	`own_mcp` no tool of a server the session did not name; of Flow's own, only the tools it lists (`own_tools`). A clone's
	own settings cannot turn the hooks off: these outrank them."""
	# Claude Code writes a server's name in its tools' names with each character but letters, digits, `_` and `-` as `_`
	limits = {re.sub(r"[^A-Za-z0-9_-]", "_", server): None for server in own.mcp_servers}
	limits |= {**own.mcp_tools, _SERVER: own_tools}
	given = {"only": not own.own_mcp, "limits": limits}
	# `python3` of the path the run has: a launcher's sandbox may not show the daemon's own interpreter
	command = f"{shlex.join(['python3', '-I', '-c', _GATE, json.dumps(given)])} || exit 2"
	# Claude Code reads the matcher as a JavaScript regex: plain names (the config allows no other), no Python escapes
	matcher = "mcp__.*" if given["only"] else f"mcp__({'|'.join(own.mcp_tools)})__.*"
	hooks = {"PreToolUse": [{"matcher": matcher, "hooks": [{"type": "command", "command": command}]}]}
	return {"disableAllHooks": False, "hooks": hooks}


def _usage(raw: dict, context_window: int | None, model: str) -> Usage:
	read, written = raw.get("cache_read_input_tokens") or 0, raw.get("cache_creation_input_tokens") or 0
	return Usage(
		input_tokens=(raw.get("input_tokens") or 0) + read + written,
		output_tokens=raw.get("output_tokens") or 0,
		cache_read_tokens=read,
		cache_write_tokens=written,
		context_window=context_window,
		model=model,
	)


def _limits(info: dict) -> dict[str, LimitWindow]:
	"""Each window Claude Code reports, by its own name; an older report names one window only (`rateLimitType`)."""
	windows = info.get("unifiedWindows") or (
		{info["rateLimitType"]: info} if info.get("rateLimitType") and "utilization" in info else {}
	)
	return {
		name: LimitWindow(
			used=window.get("utilization"), resets_at=window.get("resetsAt"), status=window.get("status")
		)
		for name, window in windows.items()
		if isinstance(window, dict)
	}


def _window(result: dict) -> int | None:
	return (
		max((m.get("contextWindow") or 0 for m in (result.get("modelUsage") or {}).values()), default=0)
		or None
	)
