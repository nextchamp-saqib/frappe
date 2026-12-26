"""One external process per run. Translators speak its protocol, Flow owns the log and tools."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import cast

from flow_harness.agent import loop
from flow_harness.agent.loop import LoopInputs
from flow_harness.engines.process import Process
from flow_harness.events import (
	AnyEvent,
	ApprovalRequired,
	AssistantMessage,
	CompactionReason,
	MemoryLost,
	PendingCall,
	RunEnded,
	RunEndReason,
	RunStarted,
	ToolCall,
	ToolResult,
	Usage,
	UserMessage,
)
from flow_harness.model import ProviderError
from flow_harness.model.cancellation import ModelCancelled
from flow_harness.model.content import resolve_tool_images, resolve_user_content
from flow_harness.session.subagents import CANCELLED
from flow_harness.session.transcript import COMPACTION_SUMMARY_PREFIX, PendingApproval
from flow_harness.tools.tool import display_template_variables

_SERVER = "flow"
_HISTORY_CHARS = 200_000
_WAITING = (
	"The user is being asked. This call has not run yet; its result comes as the next message. Stop here."
)
_NO_ASKING = (
	"This tool asks the user first, which a sub-agent cannot do. Finish without it and say in your "
	"report what should be done, so the main agent can call it."
)
_logger = logging.getLogger(__name__)
# a process still leaving, by Flow session: the next one must not share its engine session
_closing: dict[str, asyncio.Task[None]] = {}


class _SessionLost(Exception):
	"""The engine no longer has the session to go on from."""


def _unheard(inputs: LoopInputs, *, replay_stopped_results: bool) -> list[dict]:
	"""The answers and messages since the engine last spoke."""
	answers: list[dict] = []
	words: list[dict] = []
	told = False  # what was said before a stopped run went out with that run
	for message in reversed(inputs.messages):
		if isinstance(message, AssistantMessage):
			if message.response_id is not None or (told and replay_stopped_results):
				break
			told = True
		elif isinstance(message, ToolResult):
			if told and replay_stopped_results and message.details.get("flow_tool"):
				short = message.model_copy(update={"content": message.content[:8000], "details": {}})
				answers.insert(0, _answer_blocks(short, inputs)[0])
			elif _was_asked(message):
				answers = [*_answer_blocks(message, inputs), *answers]
		elif not told and not message.text.startswith(COMPACTION_SUMMARY_PREFIX):
			words = [*_user_blocks(message, inputs), *words]
	return [*answers, *words]


def _was_asked(result: ToolResult) -> bool:
	"""Whether the engine was told this call's result would come later: it waited for the user."""
	return result.details.get("approval_result") is True or "asked" in result.details or result.content == CANCELLED


def _answer_blocks(result: ToolResult, inputs: LoopInputs) -> list[dict]:
	images = resolve_tool_images(result, resolve_attachment=inputs.resolve_attachment)
	text = (
		f'<tool_result tool="{result.name}" call="{result.tool_call_id}">\n{result.content}\n</tool_result>'
	)
	return [{"type": "text", "text": text}, *map(_image_block, images)]


def _user_blocks(message: UserMessage, inputs: LoopInputs) -> list[dict]:
	text, images = resolve_user_content(message, resolve_attachment=inputs.resolve_attachment)
	return [*([{"type": "text", "text": text}] if text else []), *map(_image_block, images)]


def _image_block(image) -> dict:
	data = base64.b64encode(image.data).decode("ascii")
	return {"type": "image", "source": {"type": "base64", "media_type": image.mime_type, "data": data}}


def _history(inputs: LoopInputs) -> list[dict]:
	"""A new engine session's first message: the newest words as they are, after what came before
	them as text."""
	messages = inputs.messages
	newest = [messages[-1]] if messages and isinstance(messages[-1], UserMessage) else []
	lines = []
	for message in messages[: len(messages) - len(newest)]:
		if isinstance(message, UserMessage):
			lines.append(f"User: {resolve_user_content(message, resolve_attachment=None)[0]}")
		elif isinstance(message, ToolResult):
			lines.append(f"Result of {message.name}: {message.content[:2000]}")
		else:
			lines += [f"You: {message.text}"] if message.text else []
			lines += [
				f"You called {call.name}: {json.dumps(call.arguments)[:1000]}" for call in message.tool_calls
			]
	blocks = [block for message in newest for block in _user_blocks(message, inputs)]
	if lines:
		text = "\n\n".join(lines)[-_HISTORY_CHARS:]
		intro = f"The conversation so far, from its log:\n<conversation>\n{text}\n</conversation>"
		blocks.insert(0, {"type": "text", "text": intro})
	return blocks


# --- one run --------------------------------------------------------------


class Run[Reply](ABC):
	_replay_stopped_results = False
	_call_key: str
	_would_stop: str

	@abstractmethod
	async def _start(self) -> Process: ...

	@abstractmethod
	def _begin(self, prompt: list[dict]) -> None: ...

	@abstractmethod
	def _send_user(self, message_id: str, blocks: list[dict]) -> None: ...

	@abstractmethod
	async def _on_line(self, line: dict) -> RunEndReason | Exception | None: ...

	@abstractmethod
	async def _interrupt(self) -> None: ...

	@abstractmethod
	def _reply(self, request_id: Reply, message: dict, result: dict, /) -> None: ...

	def _failure_text(self, text: str) -> str:
		return text

	@abstractmethod
	def _cleanup(self) -> None: ...

	_message = None
	_cost = 0.0
	_carried = False

	@classmethod
	async def run(cls, message: UserMessage, inputs: LoopInputs) -> AsyncIterator[AnyEvent]:
		yield RunStarted(run_id=uuid.uuid4().hex[:12])
		yield message
		async for event in cls._continue(inputs):
			yield event

	@classmethod
	async def resume(
		cls,
		approval: PendingApproval,
		answers: dict[str, str],
		inputs: LoopInputs,
	) -> AsyncIterator[AnyEvent]:
		yield RunStarted(run_id=uuid.uuid4().hex[:12])
		async for result in loop.settle_answers(approval, answers, inputs):
			result.details["approval_result"] = True
			yield result
		async for event in cls._continue(inputs):
			yield event

	@classmethod
	async def _continue(cls, inputs: LoopInputs) -> AsyncIterator[AnyEvent]:
		"""Take turns on what the log holds and the engine has not heard."""
		while (message := inputs.next_steering() if inputs.next_steering else None) is not None:
			yield message
		if inputs.engine_ref is not None:
			run = cls(inputs)
			try:
				async for event in run.events(
					_unheard(inputs, replay_stopped_results=cls._replay_stopped_results)
				):
					yield event
				return
			except _SessionLost:
				_logger.warning("the engine lost the session of %s", inputs.session_id)
				inputs = replace(inputs, engine_ref=None)
				yield MemoryLost()
				for message in [*run._steered.values(), *run._queued()]:
					yield message
		async for event in cls(inputs).events(_history(inputs)):
			yield event

	def __init__(self, inputs: LoopInputs, *, compacting: bool = False) -> None:
		self._inputs = inputs
		self._compacting = compacting
		self._server_tools = inputs.server_tools or {}
		self._reviewer = loop.Reviewer(inputs)
		self._ctx = loop.tool_context(inputs)
		self._budget = inputs.budget or loop.TokenBudget(inputs.config.token_budget)
		self._background = inputs.background or loop.Background()
		self._inbox: asyncio.Queue[tuple[str, object]] = asyncio.Queue()
		self._tasks: set[asyncio.Task] = set()
		self._templates = _display_templates(inputs)
		self._held: list[AnyEvent] = []  # what happened while the message was still coming
		self._spoke = False
		self._calls: dict[
			str, tuple[ToolCall, str | None]
		] = {}  # every call seen, and the sub-agent it is of
		self._open: dict[str, str | None] = {}  # those without a result yet
		self._own_calls: set[str] = set()  # calls of Flow's tools: their result comes from Flow
		self._waiting_calls: list[tuple[Reply, dict]] = []  # MCP requests for a call not in the log yet
		self._gated: list[PendingCall] = []
		self._steered: dict[str, UserMessage] = {}  # sent, not read by the engine yet
		# how the run ends once nothing is left; None during a turn
		self._resting: RunEndReason | Exception | None = None
		self._failure: RunEndReason | Exception | None = None  # the last turn's, while the run goes on
		self._between = False  # the last turn ended well and no further one began
		self._compact_reason: CompactionReason = "manual" if compacting else "threshold"
		self._ref = ""  # the engine's session
		self._error: ProviderError | None = None
		self._out: list[AnyEvent] = []

	async def events(self, prompt: list[dict]) -> AsyncIterator[AnyEvent]:
		inputs = self._inputs
		leaving = _closing.get(inputs.session_id)
		if leaving is not None:
			await asyncio.wait([leaving])
		if inputs.abort.is_set():
			raise ModelCancelled
		process: Process | None = None
		finished = False
		try:
			process = self._process = await self._start()
			self._begin(prompt)
			self._spawn(self._read_lines())
			self._spawn(self._watch_abort())
			if inputs.steering_ready is not None and not self._compacting:
				self._spawn(self._watch_steering(inputs.steering_ready))
			ended: RunEndReason | Exception | None = None
			while ended is None:
				kind, item = await self._inbox.get()
				if kind == "line":
					assert isinstance(item, dict)
					ended = await self._on_line(item)
				elif kind == "event":
					self._emit(cast(AnyEvent, item))
				elif kind == "steering":
					self._send_steering()
				elif kind == "abort":
					await self._interrupt()
					for event in self._cut_children():
						yield event
					raise ModelCancelled
				elif kind == "failed":
					assert isinstance(item, BaseException)
					raise item
				elif kind == "quiet":
					ended = self._end_at_rest()
				elif self._failure is not None and self._resting is not None:
					ended = self._failure
				elif (self._resting or (self._between and self._steered)) and not self._background.tasks:
					ended = self._resting
					# no process is left to read them: they get one of their own
					if queued := [*self._steered.values(), *self._queued()]:
						self._leave(process)
						finished = True
						for message in queued:
							yield message
						async for event in type(self)._continue(self._gone_on()):
							yield event
						return
				else:  # the process ended before its result
					raise self._error or RuntimeError(self._failure_text(await process.failure()))
				for event in self._take():
					yield event
				if isinstance(ended, Exception):
					raise ended
				self._start_waiting_calls()
				if (
					ended is None
					and self._budget.exhausted
					and None not in self._open.values()
					and self._message is None
				):
					ended = "budget"
			if ended == "budget" or self._background.tasks:
				await process.stop()
			else:
				self._leave(process)
			finished = True
			for event in self._cut_children():
				yield event
			if self._gated:
				yield ApprovalRequired(calls=self._gated)
			yield RunEnded(reason=ended)
		except Exception:
			if self._has_children():  # their cards would read as running for good
				for event in self._cut_children():
					yield event
			raise
		finally:
			self._rest(None)
			for task in self._tasks:
				task.cancel()
			if process is not None and not finished:
				process.kill()  # first, since a second cancellation may cut the wait short
				await process.stop()
			self._cleanup()

	def _has_children(self):
		return False

	def _cut_children(self):
		return self._take()

	def _spawn(self, work) -> None:
		async def guarded() -> None:
			try:
				await work
			except (asyncio.CancelledError, ModelCancelled):
				raise
			except Exception as error:
				self._inbox.put_nowait(("failed", error))

		task = asyncio.create_task(guarded())
		self._tasks.add(task)
		task.add_done_callback(_mark_retrieved)

	async def _read_lines(self) -> None:
		async for line in self._process.lines():
			self._inbox.put_nowait(("line", line))
		self._inbox.put_nowait(("eof", None))

	async def _watch_abort(self) -> None:
		await self._inputs.abort.wait()
		self._inbox.put_nowait(("abort", None))

	async def _watch_steering(self, ready: asyncio.Event) -> None:
		while True:
			await ready.wait()
			ready.clear()
			self._inbox.put_nowait(("steering", None))

	def _queued(self) -> list[UserMessage]:
		take = self._inputs.next_steering
		return list(iter(take, None)) if take is not None else []

	def _send_steering(self) -> bool:
		"""Hand queued messages to the running turn; each enters the log when the engine reads it."""
		if self._gated:  # the turn is ending: they wait for the answer
			return False
		sent = False
		for message in self._queued():
			message_id = str(uuid.uuid4())
			self._steered[message_id] = message
			self._send_user(message_id, _user_blocks(message, self._inputs))
			self._rest(None)
			sent = True
		return sent

	def _leave(self, process: Process) -> None:
		session_id = self._inputs.session_id
		for task in self._tasks:
			task.cancel()
		task = _closing[session_id] = asyncio.create_task(process.close())

		def left(done: asyncio.Task[None]) -> None:
			_mark_retrieved(done)
			if _closing.get(session_id) is done:
				del _closing[session_id]

		task.add_done_callback(left)

	# --- events ---

	def _emit(self, event: AnyEvent) -> None:
		"""Queue an event; one that belongs after a message still coming waits for it."""
		if self._message is not None and event.durable:
			self._held.append(event)
		else:
			self._out.append(event)

	def _take(self) -> list[AnyEvent]:
		events, self._out = self._out, []
		return events

	def _end_at_rest(self) -> RunEndReason | Exception | None:
		"""How the run ends now that nothing is left; None: a turn is going, or a message just began one."""
		if self._resting is None or self._send_steering():
			return None
		return self._resting

	def _gone_on(self) -> LoopInputs:
		"""The inputs of a new process that goes on where this one left."""
		spoken = (
			one.response_id for one in reversed(self._inputs.messages) if isinstance(one, AssistantMessage)
		)
		ref = next(filter(None, spoken), None)
		return replace(
			self._inputs,
			engine_ref=ref,
			engine_tail=ref,
			engine_cost=self._cost,
			engine_carried=self._carried,
		)

	def _rest(self, reason: RunEndReason | Exception | None) -> None:
		"""A turn is over and the run ends with `reason` once nothing is left; None: a turn is going."""
		self._resting = reason
		self._background.waiting = reason is not None and self._background.tasks > 0

	def _hand_back(self) -> None:
		if self._steered and self._inputs.return_steering is not None:
			self._inputs.return_steering(list(self._steered.values()))
		self._steered.clear()

	def _on_mcp(self, request_id: Reply, message: dict) -> None:
		method = message.get("method")
		if method == "tools/call":
			self._own_calls.add(message["params"]["_meta"][self._call_key])
			self._waiting_calls.append((request_id, message))
		elif method == "tools/list":
			self._reply(request_id, message, {"tools": self._tool_list()})
		elif method == "initialize":
			self._reply(
				request_id,
				message,
				{
					"protocolVersion": message["params"]["protocolVersion"],
					"capabilities": {"tools": {}},
					"serverInfo": {"name": _SERVER, "version": "1"},
				},
			)
		else:
			self._reply(request_id, message, {})

	def _tool_list(self) -> list[dict]:
		return [
			{
				"name": schema["function"]["name"],
				"description": schema["function"].get("description", ""),
				"inputSchema": schema["function"].get("parameters") or {"type": "object", "properties": {}},
			}
			for schema in loop.tool_schemas(self._server_tools, self._inputs.config)
		]

	def _start_waiting_calls(self) -> None:
		"""Run the calls whose message is in the log: their events and the reviewer need it there."""
		if self._message is not None:
			return
		waiting, self._waiting_calls = self._waiting_calls, []
		for request_id, message in waiting:
			self._spawn(self._run_own_call(request_id, message))

	async def _run_own_call(self, request_id: Reply, message: dict) -> None:
		params = message["params"]
		call_id = params["_meta"][self._call_key]
		known = self._calls.get(call_id)
		call = known[0] if known else ToolCall(id=call_id, name=params["name"], arguments=params["arguments"])
		parent = known[1] if known else None
		gated: list[PendingCall] = []
		result: ToolResult | None = None
		async for event in loop.settle_calls(
			(call,), self._server_tools, self._ctx, _asking(self._inputs), gated, self._reviewer
		):
			if isinstance(event, Usage):
				self._budget.add(event)
			elif isinstance(event, ToolResult):
				result = event
				if self._replay_stopped_results:
					event.details["flow_tool"] = True
			event.subagent_id = parent
			self._inbox.put_nowait(("event", event))
		if gated and parent is None and not self._background.tasks:
			self._gated += gated
			self._open.pop(call_id, None)
			self._reply(request_id, message, _mcp_text(_WAITING))
			return
		if gated:
			result = ToolResult(
				tool_call_id=call_id,
				name=call.name,
				content=self._would_stop if parent is None else _NO_ASKING,
				is_error=True,
				subagent_id=parent,
			)
			self._inbox.put_nowait(("event", result))
		assert result is not None
		if self._inputs.private:
			self._inputs.private.hide_in(result)
		images = resolve_tool_images(result, resolve_attachment=self._inputs.resolve_attachment)
		answer = _mcp_text(result.content, is_error=result.is_error)
		answer["content"] += [
			{
				"type": "image",
				"mimeType": image.mime_type,
				"data": base64.b64encode(image.data).decode("ascii"),
			}
			for image in images
		]
		self._open.pop(call_id, None)
		self._reply(request_id, message, answer)


def _asking(inputs: LoopInputs) -> LoopInputs:
	"""Auto-review needs a model Flow can call; without one the user decides. Read per call, since
	the mode can change during a run."""
	config = inputs.approval_config or inputs.config
	if config.approval_mode != "auto" or config.small_model is not None:
		return inputs
	return replace(inputs, approval_config=config.model_copy(update={"approval_mode": "ask"}))


def _display_templates(inputs: LoopInputs) -> dict[str, str]:
	"""The activity text of Flow's tools and the client's; a malformed one is left out."""
	templates = {
		tool.name: tool.display_template
		for tool in (inputs.server_tools or {}).values()
		if tool.display_template is not None
	}
	for client_tool in inputs.config.client_tools:
		if template := client_tool.get("display_template"):
			with contextlib.suppress(TypeError, ValueError):
				display_template_variables(template)
				templates[client_tool["function"]["name"]] = template
	return templates


def _mcp_text(text: str, *, is_error: bool = False) -> dict:
	return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _mark_retrieved(task: asyncio.Task) -> None:
	if not task.cancelled():
		task.exception()
