# Copyright (c) 2026, Frappe Technologies and contributors
# License: MIT. See LICENSE

"""The flow server's session verbs, spoken over its unix socket as one site."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import httpx

TIMEOUT = 15


class DaemonError(Exception):
	"""The flow server refused or failed a call. `status` is None when it was unreachable."""

	def __init__(self, status: int | None, detail: Any):
		super().__init__(
			f"flow server {status}: {detail}" if status else f"flow server unreachable: {detail}"
		)
		self.status = status
		self.detail = detail


class DaemonDown(DaemonError):
	"""Nothing is listening, as while the flow server restarts: it saw nothing of the call."""


class DaemonClient:
	def __init__(
		self,
		socket_path: str,
		token: str | None = None,
		*,
		site: str | None = None,
		transport: httpx.BaseTransport | None = None,
	):
		headers = {"Authorization": f"Bearer {token}"} if token else {}
		if site:
			headers["X-Flow-Site"] = site
		self._http = httpx.Client(
			transport=transport or httpx.HTTPTransport(uds=socket_path),
			base_url="http://flow-server",
			headers=headers,
		)

	@classmethod
	def for_site(cls) -> DaemonClient:
		"""This site's client: the bench daemon's socket, the site's name and secret."""
		import frappe
		from frappe.flow.daemon import lifecycle

		if not frappe.conf.flow_server_secret:
			raise DaemonError(None, "this site is not provisioned; run `bench flow-server setup`")
		return cls(str(lifecycle.socket_path()), frappe.conf.flow_server_secret, site=frappe.local.site)

	def __enter__(self) -> DaemonClient:
		return self

	def __exit__(self, *exc: object) -> None:
		self.close()

	def close(self) -> None:
		self._http.close()

	def _call(self, method: str, path: str, *, timeout: float = TIMEOUT, **request: Any) -> Any:
		return self._send(method, path, timeout=timeout, **request).json()

	def _send(self, method: str, path: str, *, timeout: float = TIMEOUT, **request: Any) -> httpx.Response:
		try:
			response = self._http.request(method, path, timeout=timeout, **request)
		except httpx.ConnectError as exc:
			raise DaemonDown(None, f"{type(exc).__name__}: {exc}") from None
		except httpx.HTTPError as exc:
			raise DaemonError(None, f"{type(exc).__name__}: {exc}") from None
		if response.is_error:
			raise DaemonError(response.status_code, _detail(response))
		return response

	# --- daemon ---------------------------------------------------------

	def healthz(self) -> dict:
		return self._call("GET", "/healthz")

	# --- sessions -------------------------------------------------------

	def create_session(self, config: dict) -> dict:
		from frappe.flow.daemon.lifecycle import draining

		deadline = time.monotonic() + 8
		while True:
			try:
				return self._call("POST", "/sessions", json=config)
			except DaemonDown:
				# A connection refusal means the daemon has not seen this session ID.
				if not draining() or time.monotonic() >= deadline:
					raise
				time.sleep(0.25)

	def get_session(self, sid: str) -> dict:
		return self._call("GET", f"/sessions/{sid}")

	def delete_session(self, sid: str) -> dict:
		return self._call("DELETE", f"/sessions/{sid}")

	def run(
		self,
		sid: str,
		message: str,
		*,
		attachments: list[str] | None = None,
		source: dict | None = None,
		**named: Any,
	) -> dict:
		"""Start a turn and return as soon as the daemon accepts it. `source` says an app wrote it. `named` is
		`request_id`, `expect` and `after_seq`, as `FlowSession.chat` takes them."""
		body = {"message": message, "attachments": attachments or [], "source": source, **named}
		return self._call("POST", f"/sessions/{sid}/run", json=body)

	def resume(self, sid: str, answers: dict[str, str], *, approval_seq: int) -> dict:
		body = {"approval_seq": approval_seq, "answers": answers}
		return self._call("POST", f"/sessions/{sid}/resume", json=body)

	def outcome(self, sid: str, request_id: str) -> dict:
		"""What became of a request sent with `request_id`."""
		return self._call("GET", f"/sessions/{sid}/outcome", params={"request_id": request_id})

	def abort(self, sid: str, **named: str) -> dict:
		"""Stop the turn going; with `request_id`, only the one that request began, or with `run_id` that run."""
		return self._call("POST", f"/sessions/{sid}/abort", json=named or None)

	def cancel_pending(self, sid: str, **named: str) -> dict:
		return self._call("POST", f"/sessions/{sid}/cancel_pending", json=named or None)

	def rewind(self, sid: str, target_seq: int) -> dict:
		return self._call("POST", f"/sessions/{sid}/rewind", json={"target_seq": target_seq})

	def compact(self, sid: str) -> dict:
		"""Start summarizing the conversation; it runs as a turn of its own."""
		return self._call("POST", f"/sessions/{sid}/compact")

	def tool_waiting(self, sid: str, token: str) -> dict:
		return self._call("POST", f"/sessions/{sid}/tool_waiting", json={"token": token})

	def tool_result(self, sid: str, token: str, result: dict) -> dict:
		"""Hand a background tool's result to the call waiting on `token`."""
		return self._call("POST", f"/sessions/{sid}/tool_result", json={"token": token, **result})

	def set_model(
		self,
		sid: str,
		model: str,
		*,
		api_key: str | None = None,
		api_base: str | None = None,
		model_params: dict | None = None,
		engine: str | None = None,
		reasoning_effort: str | None = None,
		api: str | None = None,
	) -> dict:
		body = {
			**({"engine": engine} if engine else {}),
			"model": model,
			"api_key": api_key,
			"api_base": api_base,
		}
		# only a provider of one's own has one; an older flow server refuses the field
		if api:
			body["api"] = api
		if model_params:
			body["model_params"] = model_params
		if reasoning_effort:
			body["reasoning_effort"] = reasoning_effort
		return self._call("POST", f"/sessions/{sid}/model", json=body)

	def patch_config(
		self,
		sid: str,
		*,
		title: str | None = None,
		approval_mode: str | None = None,
		tools: list[str] | None = None,
		client_tools: list[dict] | None = None,
		confirm_tools: list[str] | None = None,
		system_prompt: str | None = None,
		claude_code: dict | None = None,
		codex: dict | None = None,
		cwd: str | None = None,
	) -> dict:
		body = {"title": title, "approval_mode": approval_mode}
		if system_prompt is not None:
			body["system_prompt"] = system_prompt
		if codex is not None:
			body["codex"] = codex
		if claude_code is not None:
			body["claude_code"] = claude_code
		if tools is not None:
			body["tools"] = tools
		if client_tools is not None:
			body["client_tools"] = client_tools
		if confirm_tools is not None:
			body["confirm_tools"] = confirm_tools
		if cwd is not None:
			body["cwd"] = cwd
		return self._call("PATCH", f"/sessions/{sid}/config", json=body)

	def entries(
		self,
		sid: str,
		*,
		since: int = 0,
		path: str = "active",
		limit: int | None = None,
		before: int | None = None,
		reach: int | None = None,
	) -> dict:
		params = {"since": since, "path": path}
		if limit is not None:
			params["limit"] = limit
		if before is not None:
			params["before"] = before
		if reach is not None:
			params["reach"] = reach
		return self._call("GET", f"/sessions/{sid}/entries", params=params)

	def find(self, sid: str, query: str) -> dict:
		return self._call("GET", f"/sessions/{sid}/find", params={"q": query})

	def upload_attachments(self, sid: str, files: list[tuple[str, bytes, str]]) -> dict:
		"""`files` are (name, content, mime type) triples."""
		parts = [("files", (name, data, mime)) for name, data, mime in files]
		return self._call("POST", f"/sessions/{sid}/attachments", files=parts)

	def read_attachment(self, sid: str, attachment_id: str) -> tuple[bytes, str]:
		"""An image sent with a message, and its mime type."""
		response = self._send("GET", f"/sessions/{sid}/attachments/{quote(attachment_id, safe='')}")
		return response.content, response.headers.get("content-type", "application/octet-stream")

	def cleanup_attachments(self, sid: str, attachment_ids: list[str]) -> dict:
		body = {"attachments": attachment_ids}
		return self._call("DELETE", f"/sessions/{sid}/attachments", json=body)


def _detail(response: httpx.Response) -> Any:
	"""The daemon's own explanation. A validation error echoes the request, which may
	carry a model key, so only the field paths and messages are kept."""
	try:
		body = response.json()
	except ValueError:
		return response.text[:500]
	detail = body.get("detail", body) if isinstance(body, dict) else body
	if isinstance(detail, list):
		return [{"loc": item.get("loc"), "msg": item.get("msg")} for item in detail if isinstance(item, dict)]
	return detail
