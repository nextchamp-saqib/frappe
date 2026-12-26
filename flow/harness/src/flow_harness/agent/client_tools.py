"""Dispatch tools and terminal notifications over a session's callback URL.

A client (e.g. Flow) registers tool schemas plus a `callback_url`; the loop sends the
call there instead of running a builtin. `mode="execute"` runs the tool client-side;
`mode="confirm"` only asks the client for the human-facing approval prompt. An execute
callback may answer `{"pending": true, "timeout": N}` and post the result within N
seconds to `POST /sessions/{sid}/tool_result` with the call's `result_token`. For a call that
waits on a person it adds `on_timeout`, the result when nobody answered, and `on_message`, the
result when they wrote a message instead, which is then read at once. `on_restart` is the result
when the server has to restart and only such calls keep it from that.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from flow_harness.events import ToolCall
from flow_harness.session.config import SessionConfig

_TERMINAL_RETRY_DELAYS = (1, 5, 15, 30, 60)  # seconds between tries; the last one repeats
_STANDS_SECONDS = 120  # a call keeps a restart waiting this long: the person may be answering
_AWAY_SECONDS = 30  # how long a call waits for a client that restarts


@dataclass
class _Wait:
	session_id: str
	result: asyncio.Future[dict]
	on_message: str | None = None
	on_restart: str | None = None
	since: float = 0  # when the client said that the result comes later


_WAITING: dict[str, _Wait] = {}  # by the call's token
_telling: set[asyncio.Task] = set()


async def call_client(config: SessionConfig, session_id: str, call: ToolCall, *, mode: str) -> dict:
	url = config.callback_url
	if not url:
		raise RuntimeError(f"no callback_url configured; cannot dispatch client tool {call.name!r}")
	payload = {
		"callback_type": "tool",
		"session_id": session_id,
		"tool": call.name,
		"args": call.args,
		"user_context": config.user_context,
		"mode": mode,
	}
	if mode == "confirm":  # only asks: the approval prompt, or that the call needs none
		return await _post_when_back(config, url, payload)
	# registered before the callback, so a quick job can't post too early
	token = secrets.token_urlsafe(16)
	wait = _WAITING[token] = _Wait(session_id, asyncio.get_running_loop().create_future())
	given, why = False, None
	response: dict = {}
	try:
		response = await _post_when_back(config, url, {**payload, "result_token": token})
		if not response.get("pending"):
			return response
		wait.on_message, wait.on_restart = response.get("on_message"), response.get("on_restart")
		wait.since = time.monotonic()
		try:
			result = await asyncio.wait_for(wait.result, response.get("timeout"))
			why = result.pop("unasked", None)
			given = why is None
			return result
		except TimeoutError:
			if response.get("on_timeout"):
				return {"content": response["on_timeout"]}
			raise RuntimeError(f"background tool {call.name!r} sent no result in time") from None
	finally:
		del _WAITING[token]
		if response.get("on_timeout") and not given:  # the client still shows what it asks
			over = {"callback_type": "tool_over", "session_id": session_id, "result_token": token}
			if why:
				over["why"] = why
			task = asyncio.create_task(_tell(config, url, over))
			_telling.add(task)
			task.add_done_callback(_telling.discard)


def deliver_result(session_id: str, token: str, result: dict) -> bool:
	"""Hand a background tool's result to the call waiting on `token`; False if none is."""
	if not is_waiting(session_id, token):
		return False
	_WAITING[token].result.set_result(result)
	return True


def message_came(session_id: str) -> None:
	"""The user wrote while a call waits on them: that was their answer, and the message waits no longer."""
	for wait in _WAITING.values():
		if wait.session_id == session_id and wait.on_message and not wait.result.done():
			wait.result.set_result({"content": wait.on_message, "unasked": "message"})


def end_waits_for_restart(running: set[str]) -> None:
	"""The server is to restart. Once no running session does anything but wait for a result, the calls that wait
	on a person end and say so."""
	waiting = [wait for wait in _WAITING.values() if wait.since and not wait.result.done()]
	if running <= {wait.session_id for wait in waiting}:
		for wait in waiting:
			if wait.on_restart and time.monotonic() - wait.since >= _STANDS_SECONDS:
				wait.result.set_result({"content": wait.on_restart, "unasked": "restart"})


def is_waiting(session_id: str, token: str) -> bool:
	"""Whether a call still waits on `token`; false once it got a result, stopped or gave up."""
	waiting = _WAITING.get(token)
	return waiting is not None and waiting.session_id == session_id and not waiting.result.done()


def notify_private(config, sid, token, engine, where):
	if config.callback_url:
		payload = dict(
			callback_type="private_printed", session_id=sid, result_token=token, engine=engine, where=where
		)
		task = asyncio.create_task(_tell(config, config.callback_url, payload))
		_telling.add(task)
		task.add_done_callback(_telling.discard)


async def _tell(config: SessionConfig, url: str, payload: dict) -> None:
	try:
		await _post_when_back(config, url, payload)
	except httpx.HTTPError as error:  # the run's end tells the client too
		logging.getLogger("flow").warning("callback %s failed: %s", payload["callback_type"], error)


async def notify_run_ended(
	config: SessionConfig, session_id: str, terminal_seq: int, *, still_needed: Callable[[], bool]
) -> bool:
	"""Report a run's end until the client confirms it or `still_needed()` turns false; repeats are safe."""
	url = config.callback_url
	if not url or not config.notify_run_ended:
		return False
	payload = {
		"callback_type": "run_ended",
		"session_id": session_id,
		"terminal_seq": terminal_seq,
	}
	attempt = 0
	while still_needed():
		try:
			await _post(config, url, payload)
			return True
		except httpx.HTTPError as error:
			if attempt == len(_TERMINAL_RETRY_DELAYS) - 1:  # the quick retries are spent
				logging.getLogger("flow").warning(
					"terminal callback for session %s at seq %s keeps failing, retrying every %s s: %s",
					session_id,
					terminal_seq,
					_TERMINAL_RETRY_DELAYS[-1],
					error,
				)
		await asyncio.sleep(_TERMINAL_RETRY_DELAYS[min(attempt, len(_TERMINAL_RETRY_DELAYS) - 1)])
		attempt += 1
	return False


async def _post_when_back(config: SessionConfig, url: str, payload: dict) -> dict:
	"""A refused connection never reached the client, so asking again cannot run a tool twice."""
	give_up = asyncio.get_running_loop().time() + _AWAY_SECONDS
	while True:
		try:
			return await _post(config, url, payload)
		except httpx.ConnectError:
			if asyncio.get_running_loop().time() >= give_up:
				raise
		await asyncio.sleep(1)


async def _post(config: SessionConfig, url: str, payload: dict) -> dict:
	headers = httpx.Headers(config.callback_headers)
	if config.callback_token:
		site_token = config._read_site_token() if config._read_site_token else None
		headers["X-Harness-Token"] = site_token or config.callback_token
	async with httpx.AsyncClient(timeout=config.callback_timeout) as client:
		response = await client.post(url, json=payload, headers=headers)
		response.raise_for_status()
		body = response.json()
		# a client may wrap its return in an envelope (Frappe uses {"message": ...})
		if isinstance(body, dict) and isinstance(body.get("message"), dict):
			return body["message"]
		return body if isinstance(body, dict) else {}
