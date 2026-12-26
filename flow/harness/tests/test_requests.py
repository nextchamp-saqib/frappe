"""Requests a client names: asked about, sent again, and turns named by the request that began them."""

import asyncio
import json
import shutil
from pathlib import Path

import httpx
import pytest

from flow_harness import config as server_config
from flow_harness.events import AssistantMessage, ToolCall
from flow_harness.model import Model, ModelRequest
from flow_harness.model.mock import MockModel
from flow_harness.server import create_app
from flow_harness.session.config import SessionConfig
from flow_harness.session.session import SessionConflict, StateMoved
from flow_harness.session.store import SessionStore


class Held(Model):
	"""Answers once released, with `replies` as `MockModel`'s."""

	name = "held"

	def __init__(self, *replies):
		self.started, self.release = asyncio.Event(), asyncio.Event()
		self.mock = MockModel(replies=[*replies, *[AssistantMessage(content="ok")] * 3])

	async def run(self, request: ModelRequest):
		self.started.set()
		await self.release.wait()
		async for event in self.mock.run(request):
			yield event


READ = AssistantMessage(content=[ToolCall(id="c1", name="read", arguments={"path": "a.txt"})])


@pytest.fixture
def session(tmp_path):
	return _store(tmp_path / "state").create(
		SessionConfig(cwd=str(tmp_path), approval_mode="ask", confirm_tools=["read"], suggest_replies=False)
	)


def _store(root):
	return SessionStore(str(root))


async def _say(session, message, model=None, **named):
	handle = await session.run(message, model=model or MockModel(), **named)
	if handle.task:
		await handle.task
	return handle


async def _hold(session, message="first", *replies, **named):
	model = Held(*replies)
	handle = await session.run(message, model=model, **named)
	await model.started.wait()
	return handle, model


def _said(session):
	return [row["content"] for row in session.log.read_since(0) if row["type"] == "user_message"]


def _after_a_crash(session, tmp_path, *, rows=None, name="crashed"):
	"""The session as a new daemon finds it, with only the log's first `rows` written."""
	root = tmp_path / name
	shutil.copytree(tmp_path / "state", root)
	log = root / Path(session.log.path).relative_to(tmp_path / "state")
	if rows is not None:
		log.write_text("".join(log.read_text().splitlines(keepends=True)[:rows]))
	return _store(root).get(session.id)


async def test_the_same_request_twice_is_taken_once_and_gets_the_first_answer(session, tmp_path):
	first = await _say(session, "hi", request_id="q1", expect="start")
	again = await _say(session, "hi", request_id="q1", expect="start", after_seq=0)
	assert (again.status, again.run_id, again.task) == ("started", first.run_id, None)
	assert _said(session) == ["hi"]
	found = session.requests.outcome("q1")
	assert found == {"state": "recorded", "status": "started", "run_id": first.run_id, "seq": 2}
	assert session.requests.outcome("q2") == {"state": "unknown"}
	reopened = _after_a_crash(session, tmp_path)
	assert reopened.requests.outcome("q1") == found
	assert (await _say(reopened, "hi", request_id="q1")).run_id == first.run_id
	assert _said(reopened) == ["hi"]


async def test_two_copies_sent_at_once_start_one_turn(session):
	model = Held()
	first, second = await asyncio.gather(*(session.run("hi", model=model, request_id="q1") for _ in range(2)))
	assert (first.status, first.run_id) == (second.status, second.run_id)
	model.release.set()
	await (first.task or second.task)
	assert _said(session) == ["hi"]

	third = await session.run("more", model=MockModel(), request_id="q2")
	assert session.requests.outcome("q2")["state"] == "waiting"  # admitted, and nothing logged yet
	await third.task
	assert session.requests.outcome("q2")["state"] == "recorded"


@pytest.mark.parametrize(
	("rows", "state"), [(0, "unknown"), (1, "began"), (2, "recorded")], ids=["before", "between", "after"]
)
async def test_a_crash_around_the_two_rows(session, tmp_path, rows, state):
	first = await _say(session, "hi", request_id="q1")
	crashed = _after_a_crash(session, tmp_path, rows=rows)
	assert crashed.requests.outcome("q1")["state"] == state
	again = await _say(crashed, "hi", request_id="q1")
	assert (again.run_id == first.run_id) is (state == "recorded")
	assert _said(crashed) == ["hi"]
	assert crashed.requests.outcome("q1")["run_id"] == again.run_id


async def test_a_joined_message_waits_then_is_recorded_and_a_crash_or_an_end_loses_it(session, tmp_path):
	first, model = await _hold(session, request_id="q1")
	joined = await session.run("and this", request_id="q2", expect="join")
	assert (joined.status, joined.run_id) == ("steered", first.run_id)
	assert (await session.run("and this", request_id="q2", expect="join")).status == "steered"
	waiting = {"state": "waiting", "status": "steered", "run_id": first.run_id}
	assert session.requests.outcome("q2") == waiting
	assert _after_a_crash(session, tmp_path).requests.outcome("q2") == {"state": "unknown"}
	model.release.set()
	await first.task
	assert _said(session) == ["first", "and this"]
	assert session.requests.outcome("q2")["state"] == "recorded"

	stopped, model = await _hold(session, "second", request_id="q3")
	await session.run("lost", request_id="q4")
	assert session.abort("q3") is True
	assert session.requests.outcome("q4") == {"state": "unknown"}
	model.release.set()
	await stopped.task
	assert session.requests.outcome("q4") == {"state": "unknown"}


async def test_a_turn_that_moved_on_takes_nothing(session):
	await _say(session, "one", request_id="q1")
	known = session.log.latest_seq
	with pytest.raises(StateMoved, match="no turn is running"):
		await session.run("join", request_id="q2", expect="join")
	handle, model = await _hold(session, "two", request_id="q3", after_seq=known)
	for expect, after_seq in (("start", None), ("join", known), (None, known)):
		with pytest.raises(StateMoved):
			await session.run("late", request_id="q4", expect=expect, after_seq=after_seq)
	assert session.requests.outcome("q4") == {"state": "unknown"}

	for stop in (session.abort, session.cancel_pending):
		with pytest.raises(StateMoved):
			await _maybe(stop("q1"))
		with pytest.raises(StateMoved):
			await _maybe(stop(run_id="another"))
	assert session.is_running and not session.abort_signal.is_set()
	assert session.abort(run_id=handle.run_id) is True
	with pytest.raises(StateMoved, match="aborting"):
		await session.run("join", expect="join")
	with pytest.raises(SessionConflict, match="aborting") as plain:
		await session.run("join")
	assert not isinstance(plain.value, StateMoved)
	model.release.set()
	await handle.task
	assert session.abort("q3") is False  # its own turn, already over
	assert _said(session) == ["one", "two"]


async def _maybe(result):
	return await result if asyncio.iscoroutine(result) else result


async def test_an_answer_to_a_pause_keeps_the_turn_under_its_new_run(session, tmp_path):
	(tmp_path / "a.txt").write_text("x")
	first = await _say(session, "read", MockModel(replies=[READ]), request_id="q1")
	assert session.state == "paused"
	paused = _after_a_crash(session, tmp_path)
	resumed = await session.resume({"c1": "Approve"}, model=MockModel())
	await resumed.task
	assert resumed.run_id != first.run_id
	started = [row for row in session.log.read_since(0) if row["type"] == "run_started"]
	assert [(row["run_id"], row["request_id"]) for row in started] == [
		(first.run_id, "q1"),
		(resumed.run_id, "q1"),
	]
	found = session.requests.outcome("q1")
	assert (found["run_id"], found["seq"]) == (resumed.run_id, 2)
	assert _after_a_crash(session, tmp_path, name="later").requests.outcome("q1") == found
	assert session.abort("q1") is False

	assert await paused.cancel_pending("q1") is True
	after = await _say(paused, "next")
	assert paused.requests.outcome("q1")["run_id"] == first.run_id
	assert paused.requests.turn.run_id == after.run_id


async def test_a_message_claude_took_but_never_echoed_is_unknown_after_a_crash(tmp_path, monkeypatch):
	"""Claude may then read it twice; the log has it once."""
	monkeypatch.setattr(server_config, "CLAUDE_PATH", str(Path(__file__).with_name("fake_claude.py")))
	cwd = tmp_path / "work"
	cwd.mkdir()
	session = _store(tmp_path / "state").create(
		SessionConfig(engine="claude-code", model="claude-fake", cwd=str(cwd), skills_enabled=False)
	)
	handle = await session.run(json.dumps([["sleep", 1]]), request_id="q1")
	async with asyncio.timeout(10):
		while not any(row["type"] == "assistant_message" for row in session.log.read_since(0)):
			await asyncio.sleep(0.01)
	await session.run("and this", request_id="q2", expect="join")
	async with asyncio.timeout(10):
		while session._steering_queue:
			await asyncio.sleep(0.01)
	assert session.requests.outcome("q2")["state"] == "waiting"

	crashed = _after_a_crash(session, tmp_path)
	assert crashed.requests.outcome("q1")["state"] == "recorded"
	assert crashed.requests.outcome("q2") == {"state": "unknown"}
	with pytest.raises(StateMoved):
		await crashed.run("and this", request_id="q2", expect="join")
	await (await crashed.run(json.dumps([["say", "ok"]]), request_id="q2", expect="start")).task
	assert crashed.requests.outcome("q2")["state"] == "recorded"
	assert len(_said(crashed)) == 2

	session.abort()
	await handle.task


async def test_the_routes_name_requests_and_say_when_the_turn_moved(tmp_path):
	store = _store(tmp_path)
	transport = httpx.ASGITransport(app=create_app(store))
	async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
		config = {"cwd": str(tmp_path), "suggest_replies": False}
		sid = (await client.post("/sessions", json=config)).json()["session_id"]
		body = {"message": "hi", "request_id": "q1", "expect": "start", "after_seq": 0}
		first = (await client.post(f"/sessions/{sid}/run", json=body)).json()
		assert (await client.post(f"/sessions/{sid}/run", json=body)).json() == first
		await store.get(sid)._task
		found = await client.get(f"/sessions/{sid}/outcome", params={"request_id": "q1"})
		assert found.json() == {"state": "recorded", **first, "seq": 2}
		assert (await client.get(f"/sessions/{sid}/outcome")).status_code == 422
		moved = await client.post(
			f"/sessions/{sid}/run", json={"message": "x", "request_id": "q2", "expect": "join"}
		)
		assert (moved.status_code, moved.json()["detail"]["error"]) == (409, "state_moved")
		for stop in ("abort", "cancel_pending"):
			assert (await client.post(f"/sessions/{sid}/{stop}")).json() == {"status": "idle"}
			assert (
				await client.post(f"/sessions/{sid}/{stop}", json={"request_id": "q1"})
			).status_code == 200
			refused = await client.post(f"/sessions/{sid}/{stop}", json={"request_id": "q0"})
			assert refused.json()["detail"]["error"] == "state_moved"
