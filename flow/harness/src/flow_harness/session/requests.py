"""Which of a client's requests a session took, and the turn each went to.

A client names a request with an id of its own. After a crash or a lost answer it asks what became of
that id, or sends it again and gets the first answer. The index is filled once from the log at load and
kept current by the session, so asking never reads the log.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from flow_harness.events import AnyEvent, RunEnded, RunStarted, ToolResult, UserMessage, parse_event

_KINDS = ("run_started", "user_message", "tool_result", "run_ended")


@dataclass
class Turn:
	"""What one request began, with the messages that joined it and the answers that took it on after a pause."""

	run_id: str | None = None  # of its latest run: an answer goes on under a new one
	request_id: str | None = None  # the request that began it


class Requests:
	def __init__(self, rows: Iterable[dict] = ()) -> None:
		self.turn = Turn()  # the latest
		self.turn_seq = 0  # the last entry that began or ended a run
		self._turns: dict[str, Turn] = {}
		self._recorded: dict[str, int] = {}  # the entry of each request's message
		self._waiting: set[str | None] = set()  # taken, and the message is not in the log yet
		self._paused = False
		for row in rows:
			# a result only matters after a pause, and may be large
			if row["type"] in _KINDS and (row["type"] != "tool_result" or self._paused):
				self.observe(parse_event(row))

	def begin(self, run_id: str, request_id: str | None, *, resumed: bool = False) -> None:
		if resumed:
			self.turn.run_id = run_id
			return
		self.turn = Turn(run_id, request_id)
		if request_id is not None:
			self._turns[request_id] = self.turn

	def take(self, request_id: str) -> None:
		"""The session holds this request's message for the latest turn."""
		self._turns[request_id] = self.turn
		self._waiting.add(request_id)

	def drop(self, request_id: str | None) -> None:
		"""The session threw this request's message away."""
		self._waiting.discard(request_id)

	def drop_waiting(self) -> None:
		self._waiting.clear()

	def observe(self, event: AnyEvent) -> None:
		"""Take one durable event into account; a sub-agent's are not the client's."""
		if event.subagent_id is not None:
			return
		if isinstance(event, RunStarted):
			if event.run_id != self.turn.run_id:  # from the log: a live one is known since its admission
				self.begin(event.run_id, event.request_id, resumed=self._paused)
			self._paused = False
			self.turn_seq = event.seq or 0
		elif isinstance(event, UserMessage) and event.request_id is not None:
			self._turns[event.request_id] = self.turn
			self._recorded[event.request_id] = event.seq or 0
			self._waiting.discard(event.request_id)
		elif isinstance(event, ToolResult):  # after a pause with no run: the batch was cancelled
			self._paused = False
		elif isinstance(event, RunEnded):
			self._paused = event.reason == "paused"
			self.turn_seq = event.seq or 0
			if not self._paused:
				self.drop_waiting()

	def outcome(self, request_id: str) -> dict:
		"""What became of a request: `recorded` (its message is the entry `seq`), `waiting` (held for the turn, in
		memory only), `began` (its turn started and ended with no message in the log) or `unknown`. All but the last
		say how it was taken and the turn's latest run."""
		turn = self._turns.get(request_id)
		began = turn is not None and turn.request_id == request_id
		if request_id in self._recorded:
			state = "recorded"
		elif request_id in self._waiting:
			state = "waiting"
		elif began:
			state = "began"
		else:
			return {"state": "unknown"}
		assert turn is not None
		found = {"state": state, "status": "started" if began else "steered", "run_id": turn.run_id}
		if state == "recorded":
			found["seq"] = self._recorded[request_id]
		return found
