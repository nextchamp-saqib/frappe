"""The `claude-code` engine against a stand-in for the `claude` binary (fake_claude.py)."""

import asyncio
import json
import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest

from flow_harness import config as server_config
from flow_harness.agent import loop
from flow_harness.claude_code import engine
from flow_harness.claude_code.process import child_env
from flow_harness.claude_code.tools import claude_tools, flow_call, result_details, result_text
from flow_harness.events import TextDelta
from flow_harness.server import create_app
from flow_harness.server.policy import resolve_policy
from flow_harness.session.config import ClaudeCodeConfig, SessionConfig, SmallModelConfig
from flow_harness.session.prompt import build_system_prompt
from flow_harness.session.session import SessionState
from flow_harness.session.store import PolicyError, SessionStore

PNG = bytes.fromhex(
	"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082"
)


@pytest.fixture(autouse=True)
def fake(monkeypatch):
	monkeypatch.setattr(server_config, "CLAUDE_PATH", str(Path(__file__).with_name("fake_claude.py")))


@pytest.fixture
def make(tmp_path):
	store = SessionStore(str(tmp_path / "state"))
	cwd = tmp_path / "work"
	cwd.mkdir()

	def _make(**config):
		fields = {"model": "claude-fake", "cwd": str(cwd), "approval_mode": "ask", "skills_enabled": False}
		return store.create(SessionConfig(engine="claude-code", **{**fields, **config}))

	return _make


def client_tool(name):
	return {
		"type": "function",
		"function": {"name": name, "parameters": {"type": "object", "properties": {}}},
	}


@pytest.fixture
def app(monkeypatch):
	"""A client with a free and a gated tool; records what it ran."""
	ran = []

	async def call_client(config, session_id, call, *, mode):
		if mode == "confirm":
			return {"prompt": f"Allow {call.name}?"}
		ran.append(call.name)
		return {"content": f"{call.name} ran", "details": {"from": "app"}}

	monkeypatch.setattr(loop, "call_client", call_client)
	config = {
		"client_tools": [client_tool("look"), client_tool("save"), client_tool("send")],
		"confirm_tools": ["save", "send"],
		"callback_url": "http://app.test/",
	}
	return config, ran


async def say(session, *steps, **options):
	handle = await session.run(json.dumps(steps), **options)
	await handle.task
	return rows(session, handle.from_seq)


def rows(session, since=0):
	return session.log.read_since(since)


def kinds(entries):
	return [row["type"] for row in entries]


def record(session, key):
	lines = Path(session.config.cwd, "record.jsonl").read_text().splitlines()
	return [item[key] for line in lines if key in (item := json.loads(line))]


def running(session):
	"""The fake processes of a session that are still there."""
	return [pid for pid in record(session, "pid") if os.path.exists(f"/proc/{pid}")]


async def until(check):
	async with asyncio.timeout(10):
		while not check():
			await asyncio.sleep(0.01)


async def test_a_turn_reads_like_one_of_flows_own(make):
	session = make()
	queue = session.subscribe()
	patch = [{"oldStart": 1, "oldLines": 1, "newStart": 1, "newLines": 1, "lines": ["-a", "+b"]}]
	entries = await say(
		session,
		[
			"use",
			["Read", {"file_path": "/x"}, "1\ta"],
			[
				"Edit",
				{"file_path": "/x", "old_string": "a", "new_string": "b"},
				"ok",
				{"structuredPatch": patch},
			],
		],
		["say", "all done"],
	)
	assert kinds(entries) == [
		"run_started",
		"user_message",
		"assistant_message",
		"usage",
		"tool_result",
		"tool_result",
		"assistant_message",
		"usage",
		"run_ended",
	]
	read, edit = entries[2]["content"]
	assert (read["name"], read["arguments"]) == ("read", {"path": "/x"})
	assert read["display"][0]["text"] == "Reading file "
	assert edit["arguments"] == {"path": "/x", "edits": [{"old": "a", "new": "b"}]}
	assert entries[5]["details"]["diff"].endswith("@@ -1,1 +1,1 @@\n-a\n+b\n")
	usage = entries[7]
	assert (usage["input_tokens"], usage["cache_read_tokens"], usage["cost"]) == (100, 90, 0.5)
	assert usage["context_window"] == 1000
	live = [queue.get_nowait() for _ in range(queue.qsize())]
	assert [event.text for event in live if isinstance(event, TextDelta)] == ["all ", "done "]


async def test_the_next_message_resumes_the_session_and_so_does_one_after_a_restart(make, tmp_path):
	session = make()
	await say(session, ["say", "one"])
	await say(session, ["say", "two"])
	again = SessionStore(str(tmp_path / "state")).get(session.id)
	entries = await say(again, ["say", "three"])
	first, second, third = record(session, "args")
	assert "--resume" not in first
	assert second[second.index("--resume") + 1] == third[third.index("--resume") + 1]
	assert "--fork-session" not in third
	# Claude Code reports the cost of its whole session
	assert entries[-2]["cost"] == 0.5
	assert record(session, "user")[-1] == json.dumps([["say", "three"]])


async def test_after_a_change_of_cwd_the_same_chat_goes_on_in_the_new_folder(make, tmp_path):
	session = make()
	await say(session, ["say", "one"])
	old, new = Path(session.config.cwd), tmp_path / "other"
	new.mkdir()
	shutil.copy(old / "sessions.json", new)  # the real one finds its chats from any folder

	store = SessionStore(str(tmp_path / "state"))
	transport = httpx.ASGITransport(app=create_app(store))
	async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
		answer = await client.patch(f"/sessions/{session.id}/config", json={"cwd": str(new)})
	assert answer.json()["config"]["cwd"] == str(new)
	await say(store.get(session.id), ["say", "two"])
	reloaded = SessionStore(str(tmp_path / "state")).get(session.id)
	await say(reloaded, ["say", "three"])

	assert len(record(session, "args")) == 1  # nothing more ran in the old folder
	second, third = record(reloaded, "args")
	(chat,) = json.loads((old / "sessions.json").read_text())
	assert second[second.index("--resume") + 1] == third[third.index("--resume") + 1] == chat
	assert reloaded.log.path == session.log.path
	said = [row["content"][0]["text"] for row in rows(reloaded) if row["type"] == "assistant_message"]
	assert said == ["one", "two", "three"]


async def test_a_rewound_conversation_branches_claude_codes_session(make):
	session = make()
	first = await say(session, ["say", "one"])
	await say(session, ["say", "two"])
	await session.rewind(first[-1]["seq"])
	await say(session, ["say", "other"])
	args = record(session, "args")[-1]
	ref = next(row["response_id"] for row in first if row["type"] == "assistant_message")
	assert [args[args.index("--resume") + 1], args[args.index("--resume-session-at") + 1]] == ref.split("/")
	assert "--fork-session" in args
	await say(session, ["say", "more"])
	assert "--fork-session" not in record(session, "args")[-1]


async def test_a_chat_made_elsewhere_is_branched_and_then_the_session_has_its_own(make):
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	await say(session, ["say", "one"])
	args = record(session, "args")[0]
	assert [args[args.index("--resume") + 1], args[args.index("--resume-session-at") + 1]] == ["elsewhere", "m1"]
	assert "--fork-session" in args
	await say(session, ["say", "two"])
	args = record(session, "args")[-1]
	assert args[args.index("--resume") + 1] != "elsewhere"
	assert "--fork-session" not in args


async def test_a_chat_made_elsewhere_is_not_booked_with_its_past(make, monkeypatch):
	from flow_harness.model.catalog import ModelFacts

	facts = ModelFacts(context_window=1000, max_output_tokens=100, supports_images=False, prices={"output": 40_000})
	monkeypatch.setattr(engine, "model_facts", lambda name: facts if name == "anthropic/claude-fake" else None)
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	Path(session.config.cwd, "sessions.json").write_text('{"elsewhere": 5.0}')  # what it cost there
	first = [row for row in await say(session, ["say", "one"]) if row["type"] == "usage"]
	assert round(first[-1]["cost"], 6) == 0.2  # the five tokens it wrote; Claude Code's total is 5.5
	second = [row for row in await say(session, ["say", "two"]) if row["type"] == "usage"]
	assert round(second[-1]["cost"], 6) == 0.5  # the past is kept apart, not booked again


async def test_a_carried_chat_stopped_at_once_is_still_not_booked_with_its_past(make, monkeypatch):
	from flow_harness.model.catalog import ModelFacts

	facts = ModelFacts(context_window=1000, max_output_tokens=100, supports_images=False, prices={"output": 40_000})
	monkeypatch.setattr(engine, "model_facts", lambda name: facts if name == "anthropic/claude-fake" else None)
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	Path(session.config.cwd, "sessions.json").write_text('{"elsewhere": 5.0}')
	handle = await session.run(json.dumps([["sleep", 98.7655]]))
	await until(lambda: any(row["type"] == "assistant_message" for row in rows(session)))
	session.abort()
	await handle.task
	second = [row for row in await say(session, ["say", "two"]) if row["type"] == "usage"]
	booked = sum(row["cost"] for row in rows(session) if row["type"] == "usage")
	assert round(second[-1]["cost"], 6) == 0.2 and booked < 1  # not the five of the past


async def test_a_talk_that_was_not_carried_in_writes_nothing_the_code_before_cannot_read(make):
	session = make()
	rows_ = await say(session, ["say", "one"])
	assert "continue_from" not in session.config.model_dump()["claude_code"]
	assert all("before" not in row for row in rows_ if row["type"] == "usage")
	moved = make(claude_code={"continue_from": "elsewhere/m1"})
	assert moved.config.model_dump()["claude_code"]["continue_from"] == "elsewhere/m1"


async def test_a_lost_session_goes_on_from_flows_log(make):
	session = make()
	await say(session, ["say", "the word is fig"])
	Path(session.config.cwd, "sessions.json").write_text("{}")
	entries = await say(session, ["say", "again"])
	assert entries[-1]["reason"] == "done"
	assert "memory_lost" in kinds(entries)  # the page says so
	history, message = record(session, "user")[-1]
	assert "You: the word is fig" in history["text"]
	assert message["text"] == json.dumps([["say", "again"]])


async def test_a_message_sent_mid_run_enters_the_log_when_it_is_read(make):
	session = make()
	handle = await session.run(json.dumps([["read_steering"], ["say", "ok"]]))
	await until(lambda: Path(session.config.cwd, "record.jsonl").exists())
	assert (await session.run("also this")).status == "steered"
	await handle.task
	assert record(session, "steered") == ["also this"]
	entries = rows(session)
	assert kinds(entries) == [
		"run_started",
		"user_message",
		"user_message",
		"assistant_message",
		"usage",
		"run_ended",
	]
	assert entries[2]["steered"] is True


async def test_a_message_the_turn_did_not_read_gets_its_own(make):
	session = make()
	handle = await session.run(json.dumps([["say", "one"]]))
	await session.run(json.dumps([["say", "two"]]))
	await handle.task
	texts = [row["content"][0]["text"] for row in rows(session) if row["type"] == "assistant_message"]
	assert texts[-1] == "two"
	assert kinds(rows(session)).count("run_ended") == 1


async def test_stop_ends_the_run_and_every_process_it_left(make):
	session = make()
	handle = await session.run(json.dumps([["sleep", 98.7654]]))
	await until(lambda: any(row["type"] == "assistant_message" for row in rows(session)))

	def sleepers():
		return [p for p in Path("/proc").glob("[0-9]*/cmdline") if b"98.7654" in _bytes(p)]

	assert sleepers()
	started = time.monotonic()
	session.abort()
	await handle.task
	assert time.monotonic() - started < 2
	assert record(session, "interrupted") == [True]
	assert not running(session)
	assert not sleepers()
	entries = rows(session)
	assert kinds(entries)[-3:] == ["tool_result", "assistant_message", "run_ended"]
	assert entries[-1]["reason"] == "aborted"


def _bytes(path):
	try:
		return path.read_bytes()
	except OSError:
		return b""


async def test_flows_tools_run_by_flows_path(make, app):
	config, ran = app
	session = make(**config)
	entries = await say(session, ["flow", ["look", {"at": "x"}]], ["say", "ok"])
	assert ran == ["look"]
	assert record(session, "tools") == [["look", "save", "send"]]
	assert record(session, "told")[0]["content"][0]["text"] == "look ran"
	result = entries[kinds(entries).index("tool_result")]
	assert (result["name"], result["details"]) == ("look", {"from": "app"})
	assert kinds(entries).count("tool_result") == 1


@pytest.mark.parametrize(("answer", "expected"), [("Deny", "denied"), ("Change the date", "Change the date")])
async def test_a_gated_tool_pauses_with_no_process_and_its_answer_resumes(make, app, tmp_path, answer, expected):
	config, ran = app
	session = make(**config)
	entries = await say(session, ["flow", ["save", {}], ["look", {}], ["send", {}]], ["say", "not reached"])
	assert ran == ["look"]
	assert kinds(entries)[-2:] == ["approval_required", "run_ended"]
	assert entries[-1]["reason"] == "paused"
	save, send = entries[-2]["calls"]
	assert (save["prompt"], send["prompt"]) == ("Allow save?", "Allow send?")
	await until(lambda: not running(session))

	again = SessionStore(str(tmp_path / "state")).get(session.id)
	assert again.state is SessionState.PAUSED
	handle = await again.resume({save["id"]: "Approve", send["id"]: answer})
	await handle.task
	assert ran == ["look", "save"]
	told = record(session, "user")[-1]
	assert "save ran" in told[0]["text"] and expected in told[1]["text"]
	results = [row for row in rows(again, handle.from_seq) if row["type"] == "tool_result"]
	assert [row["details"]["approval_result"] for row in results] == [True, True]
	assert all("asked" not in row["details"] for row in results)
	assert rows(again)[-1]["reason"] == "done"
	# told once: the next message goes alone
	await say(again, ["say", "next"])
	assert record(session, "user")[-1] == json.dumps([["say", "next"]])


async def test_a_cancelled_card_is_told_with_the_next_message(make, app):
	config, _ = app
	session = make(**config)
	await say(session, ["flow", ["save", {}]])
	await session.cancel_pending()
	await say(session, ["say", "ok"])
	cancelled, message = record(session, "user")[-1]
	assert "cancelled" in cancelled["text"]
	assert message["text"] == json.dumps([["say", "ok"]])


async def test_auto_review_without_a_model_of_flows_asks_the_user(make):
	auto = {"approval_mode": "auto"}
	for config, mode in (
		(make(**auto).config, "ask"),
		(make(**auto, small_model=SmallModelConfig(model="mock")).config, "auto"),
	):
		inputs = loop.LoopInputs(
			config=config, messages=[], credential_store=None, abort=asyncio.Event(), model_name="x"
		)
		assert loop._approval_mode(engine._asking(inputs)) == mode


async def test_a_sub_agent_is_a_child_run(make):
	session = make()
	entries = await say(session, ["agent", "read it", "found one"], ["say", "ok"])
	call = entries[2]["content"][0]
	assert (call["name"], call["arguments"]["task"]) == ("subagent", "read it")
	child = [row for row in entries if row.get("subagent_id") == call["id"]]
	assert kinds(child) == [
		"run_started",
		"user_message",
		"usage",  # once, though the message came in two lines, the first with nothing to show
		"assistant_message",
		"tool_result",
		"assistant_message",
		"usage",
		"run_ended",
	]
	result = next(row for row in entries if row["type"] == "tool_result" and not row.get("subagent_id"))
	assert result["content"] == "found one"
	assert result["details"] == {"agent": "Explore", "subagent_id": call["id"], "end_reason": "done"}


def cards(entries):
	"""Each sub-agent call's result, and why each sub-agent's run ended, in the log's order."""
	results = [row for row in entries if row["type"] == "tool_result" and row["name"] == "subagent"]
	ends = [row["reason"] for row in entries if row["type"] == "run_ended" and row.get("subagent_id")]
	return results, ends


async def test_a_background_sub_agent_runs_past_the_turn_and_a_message_is_read_meanwhile(make):
	session = make()
	steps = [
		["launch", "read it"],
		["say", "started"],
		["turn_ends"],
		["read_steering"],
		["say", "hi"],
		["turn_ends"],
		["read_steering"],
		["settle", "found one"],
		["turn"],
		["say", "it found one"],
	]
	handle = await session.run(json.dumps(steps))
	await until(lambda: session.background.waiting)
	assert session.background.tasks == 1
	call = next(row for row in rows(session) if row["type"] == "assistant_message")["content"][0]
	child = [row for row in rows(session) if row.get("subagent_id") == call["id"]]
	assert kinds(child) == ["run_started", "user_message"]  # going, and its call has no result
	assert cards(rows(session)) == ([], [])
	assert (await session.run("hello")).status == "steered"
	await until(lambda: "hello" in record(session, "steered") and session.background.waiting)
	await session.run("go on")
	await handle.task
	assert (session.background.tasks, session.background.waiting) == (0, False)
	entries = rows(session)
	(result,), ends = cards(entries)
	assert (result["content"], result["is_error"], ends) == ("found one", False, ["done"])
	assert result["details"] == {"agent": "Explore", "subagent_id": call["id"], "end_reason": "done"}
	texts = [row["content"][0].get("text") for row in entries if row["type"] == "assistant_message"]
	assert texts[-1] == "it found one"
	assert [row["reason"] for row in entries if row["type"] == "run_ended"] == ["done", "done"]


async def test_a_sub_agent_that_ends_before_the_turn_does_still_gets_its_further_turn(make):
	session = make()
	further = [["end_only"], ["turn"], ["say", "it failed"]]
	entries = await say(session, ["launch", "x"], ["settle", "early", "failed"], ["say", "bye"], *further)
	(result,), ends = cards(entries)
	assert (result["content"], result["is_error"], ends) == ("early", True, ["error"])
	assert [row["content"][0].get("text") for row in entries if row["type"] == "assistant_message"][-1] == "it failed"
	assert entries[-1]["reason"] == "done"


async def test_a_command_in_the_background_holds_the_run_open_until_it_ends(make, monkeypatch):
	monkeypatch.setattr(engine, "_QUIET_SECONDS", 0.2)
	session = make()
	steps = [["shell"], ["say", "started"], ["turn_ends"], ["read_steering"], ["turn_ends"], ["settle"], ["quiet"]]
	handle = await session.run(json.dumps(steps))
	await until(lambda: session.background.waiting)
	await asyncio.sleep(0.4)
	assert session.is_running  # `idle` came, and the command still runs
	await session.run("go on")
	await handle.task  # no further turn came
	entries = rows(session)
	assert next(row for row in entries if row["type"] == "tool_result")["details"]["exit_code"] is None
	assert entries[-1]["reason"] == "done"


async def test_a_sub_agent_the_agent_stops_reads_as_stopped_once(make):
	session = make()
	entries = await say(session, ["launch", "x"], ["settle", "look", "stopped"], ["say", "stopped it"])
	(result,), ends = cards(entries)
	assert (result["details"]["end_reason"], result["is_error"], ends) == ("aborted", False, ["aborted"])
	child = [row for row in entries if row.get("subagent_id")]
	assert kinds(child).count("tool_result") == 1 and kinds(child)[-1] == "run_ended"


async def test_a_message_wakes_a_finished_sub_agent(make):
	session = make()
	steps = [["launch", "x"], ["settle", "pear"], ["wake", "again"], ["settle", "plum"], ["say", "ok"]]
	entries = await say(session, *steps)
	(result,), ends = cards(entries)
	assert (result["content"], ends) == ("pear", ["done", "done"])
	child = [row for row in entries if row.get("subagent_id")]
	assert [row["content"] for row in child if row["type"] == "user_message"] == ["x", "again"]
	assert entries[-1]["reason"] == "done"


async def test_a_call_that_asks_the_user_does_not_stop_what_runs_in_the_background(make, app):
	config, ran = app
	session = make(**config)
	asks = ["flow", ["save", {}]]
	entries = await say(session, ["launch", "x"], asks, ["settle", "found one"], asks, ["say", "not reached"])
	(result,), ends = cards(entries)
	assert (result["content"], ends) == ("found one", ["done"])
	(refused,) = [row for row in entries if row["type"] == "tool_result" and row["name"] == "save"]
	assert refused["is_error"] and "TaskStop" in refused["content"]
	assert record(session, "told")[0]["isError"] is True
	assert ran == []
	assert kinds(entries)[-2:] == ["approval_required", "run_ended"]  # asked again once nothing runs
	assert len(entries[-2]["calls"]) == 1 and entries[-1]["reason"] == "paused"


@pytest.mark.parametrize(
	("failed", "reason"),
	[(["fails", "overloaded", "Overloaded"], "error"), (["end_only", "error_max_turns"], "max_turns")],
)
async def test_a_turn_that_fails_leaves_what_runs_in_the_background(make, monkeypatch, failed, reason):
	monkeypatch.setattr(engine, "_QUIET_SECONDS", 0.2)
	session = make()
	entries = await say(session, ["launch", "x"], ["say", "started"], failed, ["settle", "found one"], ["quiet"])
	(result,), ends = cards(entries)
	assert (result["content"], ends) == ("found one", ["done"])
	assert entries[-1]["reason"] == reason
	errors = [row["kind"] for row in entries if row["type"] == "run_error"]
	assert errors == (["overloaded"] if reason == "error" else [])


@pytest.mark.parametrize("failed", [["fails", "overloaded", "Overloaded"], ["end_only", "error_max_turns"]])
async def test_a_good_turn_after_a_failed_one_ends_the_run_well(make, failed):
	session = make()
	entries = await say(session, ["launch", "x"], failed, ["settle", "found one"], ["turn"], ["say", "it did"])
	texts = [row["content"][0].get("text") for row in entries if row["type"] == "assistant_message"]
	assert texts[-1] == "it did"
	assert entries[-1]["reason"] == "done"
	assert "run_error" not in kinds(entries)


async def test_a_message_sent_just_as_a_sub_agent_ends_is_read(make, monkeypatch):
	on_line = engine._Run._on_line

	async def with_a_message(self, line):
		if line.get("subtype") == "task_notification":  # accepted, and the engine not told of it yet
			assert (await session.run("and this")).status == "steered"
		return await on_line(self, line)

	monkeypatch.setattr(engine._Run, "_on_line", with_a_message)
	monkeypatch.setattr(engine, "_QUIET_SECONDS", 1.0)
	session = make()
	entries = await say(session, ["launch", "x"], ["settle", "y"], ["say", "one"], ["end_only"], ["read_steering"])
	said = [row["content"] for row in entries if row["type"] == "user_message" and not row.get("subagent_id")]
	assert said[1:] == ["and this"]


@pytest.mark.parametrize("how", ["idle", "leave", "nothing"])
async def test_a_message_sent_just_as_the_run_ends_is_read(make, monkeypatch, how):
	async def unseen(self, ready):  # it comes too late for the engine to be told of it
		pass

	monkeypatch.setattr(engine._Run, "_watch_steering", unseen)
	monkeypatch.setattr(engine, "_QUIET_SECONDS", 1.0 if how == "nothing" else 30.0)
	session = make()
	steps = [["launch", "x"], ["settle", "y"], ["say", "one"], ["end_only"], ["on_go", how]]
	handle = await session.run(json.dumps([*steps, ["read_steering"], ["say", "two"]]))
	# the usage after "one" comes with the turn's result
	await until(lambda: [row.get("content") for row in rows(session)][-2:] == [[{"type": "text", "text": "one"}], None])
	assert (await session.run(json.dumps([["say", "two"]]))).status == "steered"
	Path(session.config.cwd, "go").touch()
	await handle.task
	entries = rows(session)
	assert kinds(entries)[-4:] == ["user_message", "assistant_message", "usage", "run_ended"]
	assert entries[-3]["content"][0]["text"] == "two"
	assert entries[-1]["reason"] == "done"


async def test_a_message_handed_to_a_process_that_leaves_without_reading_it_is_read(make, monkeypatch):
	async def unseen(self, ready):  # so that it is handed over with the turn's result
		pass

	monkeypatch.setattr(engine._Run, "_watch_steering", unseen)
	session = make()
	handle = await session.run(json.dumps([["say", "one"], ["on_go", "result"], ["end_only"], ["on_go", "leave"]]))
	await until(lambda: "assistant_message" in kinds(rows(session)))
	assert (await session.run(json.dumps([["say", "two"]]))).status == "steered"
	Path(session.config.cwd, "go").touch()
	await handle.task
	entries = rows(session)
	assert [row["content"][0]["text"] for row in entries if row["type"] == "assistant_message"] == ["one", "two"]
	assert kinds(entries).count("user_message") == 2
	assert entries[-1]["reason"] == "done"


async def test_stop_ends_what_runs_in_the_background(make):
	session = make()
	handle = await session.run(json.dumps([["launch", "x"], ["say", "started"], ["turn_ends"], ["quiet"]]))
	await until(lambda: session.background.waiting)
	session.abort()
	await handle.task
	(result,), ends = cards(rows(session))
	assert (result["details"]["end_reason"], ends) == ("aborted", ["aborted"])
	assert rows(session)[-1]["reason"] == "aborted"
	# Claude Code first takes a turn for what was cut off: it is not the answer
	entries = await say(session, ["say", "back"])
	assert [row["content"][0]["text"] for row in entries if row["type"] == "assistant_message"] == ["back"]


async def test_the_session_view_says_what_runs_in_the_background(make, tmp_path):
	store = SessionStore(str(tmp_path / "state"))
	transport = httpx.ASGITransport(app=create_app(store))
	async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
		config = make().config
		session = store.create(config)

		async def view():
			state = (await client.get(f"/sessions/{session.id}")).json()
			return state["running"], state["background"], state["waiting"]

		assert await view() == (False, 0, False)
		steps = [["launch", "x"], ["read_steering"], ["say", "started"], ["turn_ends"], ["quiet"]]
		handle = await session.run(json.dumps(steps))
		await until(lambda: session.background.tasks)
		assert await view() == (True, 1, False)
		await session.run("go on")
		await until(lambda: session.background.waiting)
		assert await view() == (True, 1, True)
		session.abort()
		await handle.task
		assert await view() == (False, 0, False)


async def test_a_process_that_dies_leaves_no_background_card_running(make):
	session = make()
	entries = await say(session, ["launch", "x"], ["say", "started"], ["turn_ends"], ["die"])
	assert cards(entries)[1] == ["aborted"]
	assert "out of memory" in entries[-2]["message"] and entries[-1]["reason"] == "error"


async def test_what_can_start_a_background_task_can_stop_it(make):
	for tools, given in ((["bash"], "Bash,TaskStop"), (["read", "subagent"], "Read,Agent,TaskStop"), (["read"], "Read")):
		session = make(tools=tools)
		await say(session, ["say", "ok"])
		args = record(session, "args")[-1]
		assert args[args.index("--tools") + 1] == given


async def test_claude_codes_compaction_folds_the_log(make):
	session = make()
	await say(session, ["say", "one"])
	entries = await say(session, ["compact"], ["say", "two"])
	folded = entries[kinds(entries).index("compaction")]
	assert (folded["reason"], folded["summary"]) == ("threshold", "so far")
	# the message that came with it is read after the summary
	texts = [message.text for message in session.transcript.messages]
	assert texts == [
		"Previous conversation summary:\nso far",
		json.dumps([["compact"], ["say", "two"]]),
		"two",
	]
	await (await session.compact("keep names")).task
	assert record(session, "user")[-1] == "/compact keep names"
	assert [row["reason"] for row in rows(session) if row["type"] == "compaction"] == ["threshold", "manual"]
	await say(session, ["say", "three"])
	assert record(session, "user")[-1] == json.dumps([["say", "three"]])


async def test_a_failure_says_why(make):
	session = make()
	limit = await say(session, ["error", "rate_limit", "You've hit your limit"])
	assert (limit[-2]["kind"], limit[-2]["message"]) == ("rate_limit", "claude-code: You've hit your limit")
	dead = await say(session, ["die"])
	assert "out of memory" in dead[-2]["message"]
	assert dead[-1]["reason"] == "error"


async def test_usage_names_its_model_and_limits_are_each_window_reported(make):
	session = make()
	week = {"utilization": 0.87, "resetsAt": 1797922800, "status": "allowed_warning"}
	entries = await say(
		session,
		["limits", {"status": "allowed", "unifiedWindows": {"seven_day": week}}],
		["limits", {"status": "allowed", "rateLimitType": "five_hour", "utilization": 0.4, "resetsAt": 1797900000}],
		["limits", {"status": "allowed"}],
		["say", "ok"],
	)
	limits = [row["windows"] for row in entries if row["type"] == "limits"]
	assert limits == [
		{"seven_day": {"used": 0.87, "resets_at": 1797922800, "status": "allowed_warning"}},
		{"five_hour": {"used": 0.4, "resets_at": 1797900000, "status": "allowed"}},
	]
	assert {row["model"] for row in entries if row["type"] == "usage"} == {"claude-fake"}


async def test_pictures_reach_claude_code(make):
	session = make()
	picture = session.attachment_store.add_bytes("dot.png", PNG)
	await say(session, ["say", "ok"], attachment_ids=[picture.id])
	_, image = record(session, "user")[-1]
	assert image["source"]["media_type"] == "image/png"


async def test_what_an_agent_sets_reaches_claude_code(make, tmp_path):
	launcher = tmp_path / "fence"
	launcher.write_text(f'#!/bin/sh\ntouch {tmp_path}/fenced\nexec "$@"\n')
	launcher.chmod(0o755)
	session = make(
		tools=["read", "grep"],
		reasoning_effort="minimal",
		system_suffix="Speak plainly.",
		claude_code={
			"add_dirs": ["/extra"],
			"launcher": [str(launcher)],
			"mcp_servers": {"sky": {"command": "sky", "env": {"KEY": "secret"}}},
		},
	)
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]

	def option(name):
		return args[args.index(name) + 1]

	assert (tmp_path / "fenced").exists()
	assert option("--tools") == "Read,Grep,Glob,ToolSearch"
	assert (option("--effort"), option("--add-dir"), option("--setting-sources")) == ("low", "/extra", "")
	assert "--strict-mcp-config" in args
	assert "secret" not in " ".join(args)
	assert not os.path.exists(option("--mcp-config"))
	assert option("--autocompact") == "300000"
	assert "systemPromptSnapshot" not in record(session, "initialize")[0]
	prompt = record(session, "initialize")[0]["appendSystemPrompt"]
	assert "Speak plainly." in prompt and "operating inside flow" not in prompt
	assert session.config.redacted()["claude_code"]["mcp_servers"]["sky"]["env"] == {"KEY": "***"}


async def test_an_agent_may_load_the_mcp_servers_of_claude_codes_own_setup(make):
	session = make(claude_code={"own_mcp": True, "setting_sources": ["user", "project", "local"]})
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	assert "--strict-mcp-config" not in args
	assert args[args.index("--setting-sources") + 1] == "user,project,local"
	assert "--mcp-config" in args  # Flow's own tools stay


async def test_an_agent_may_skip_a_claude_md_of_its_setup_and_keep_the_rest(make):
	session = make(claude_code={"setting_sources": ["user"], "memory_excludes": ["/home/me/.claude/CLAUDE.md"]})
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	settings = json.loads(args[args.index("--settings") + 1])
	assert settings["claudeMdExcludes"] == ["/home/me/.claude/CLAUDE.md"]
	assert settings["hooks"]["PreToolUse"], "the gate stays beside it"
	assert args[args.index("--setting-sources") + 1] == "user"  # its hooks and skills still load
	assert "memory_excludes" not in make().config.model_dump()["claude_code"]  # saved as before when unset


async def test_a_session_may_set_claude_codes_own_settings_but_not_hooks_or_keys(make):
	own = {"includeGitInstructions": False, "skillOverrides": {"deploy": "off"}}
	session = make(claude_code={"settings": own})
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	settings = json.loads(args[args.index("--settings") + 1])
	assert settings.pop("hooks")["PreToolUse"], "the gate stays beside it"
	assert {key: settings[key] for key in own} == own
	assert "settings" not in make().config.model_dump()["claude_code"]  # saved as before when unset
	for name in ("hooks", "disableAllHooks", "claudeMdExcludes", "env"):
		with pytest.raises(ValueError, match=name):
			ClaudeCodeConfig(settings={name: True})


async def test_a_server_may_be_limited_to_named_tools_and_others_hidden(make):
	session = make()
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	assert args[args.index("--disallowedTools") + 1] == "ListMcpResourcesTool,ReadMcpResourceTool"
	(hook,) = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"]
	assert hook["matcher"] == "mcp__.*" and json.loads(shlex.split(hook["hooks"][0]["command"])[4])["only"] is True
	assert not {"mcp_tools", "disallowed_tools"} & set(session.config.model_dump()["claude_code"])  # saved as before
	session = make(
		claude_code={
			"mcp_servers": {"a-site": {"type": "http", "url": "https://site.example/mcp"}},
			"mcp_tools": {"a-site": ["list_documents"]},
			"disallowed_tools": ["mcp__a-site__delete_document"],
		}
	)
	await say(session, ["say", "ok"])
	args = record(session, "args")[-1]
	assert json.loads(args[args.index("--mcp-config") + 1])["mcpServers"]["a-site"]["type"] == "http"  # no keys: inline
	assert args[args.index("--disallowedTools") + 1].split(",")[0] == "mcp__a-site__delete_document"
	(hook,) = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"]
	assert "\\" not in hook["matcher"]  # Claude Code reads it as a JavaScript regex, not a Python one
	assert re.fullmatch(hook["matcher"], "mcp__a-site__get_document")

	def run(tool):
		given = json.dumps({"tool_name": tool, "tool_input": {}})
		return subprocess.run(["sh", "-c", hook["hooks"][0]["command"]], input=given, capture_output=True, text=True)

	assert run("mcp__a-site__list_documents").returncode == 0
	refused = run("mcp__a-site__get_document")  # not listed: a tool the server adds later is shut too
	assert refused.returncode == 2 and "not one of the tools" in refused.stderr
	assert subprocess.run(["sh", "-c", hook["hooks"][0]["command"]], input="not json", capture_output=True, text=True).returncode == 2
	session = make(claude_code={"mcp_servers": {"a-site": {"type": "http", "url": "https://site.example/mcp?token=k"}}})
	await say(session, ["say", "ok"])
	assert "token=k" not in " ".join(record(session, "args")[-1])  # an address may carry a key: a private file
	for name in ("a.site", "a__site", "a site"):  # Claude Code writes these otherwise in its tools' names
		with pytest.raises(ValueError, match="mcp_tools"):
			ClaudeCodeConfig(mcp_tools={name: ["list_documents"]})


async def test_without_its_own_setup_no_tool_of_a_server_it_was_not_given_runs(make):
	# `--strict-mcp-config` leaves out the setup's servers, not one an agent's own definition (`.claude/agents/`) carries
	session = make(
		claude_code={"mcp_servers": {"a.site": {"type": "http", "url": "https://site.example/mcp"}}},
		client_tools=[client_tool("look")],
		callback_url="http://app.test/",
	)
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	assert "--strict-mcp-config" in args
	(hook,) = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"]
	assert re.fullmatch(hook["matcher"], "mcp__any__tool")

	def run(tool):
		given = json.dumps({"tool_name": tool, "tool_input": {}})
		return subprocess.run(["sh", "-c", hook["hooks"][0]["command"]], input=given, capture_output=True, text=True)

	settings = json.loads(args[args.index("--settings") + 1])
	assert settings["disableAllHooks"] is False
	own = json.loads(shlex.split(hook["hooks"][0]["command"])[4])["limits"]["flow"]
	assert "look" in own, "Flow's own tools are listed"
	assert run("mcp__flow__look").returncode == 0
	assert run("mcp__flow__unlisted").returncode == 2
	assert run("mcp__a_site__anything").returncode == 0
	for tool in ("mcp__subsite__create_document", "mcp__plugin_x_site__list_documents"):
		refused = run(tool)
		assert refused.returncode == 2 and "not given" in refused.stderr
	for tool in ("mcp__flow__x__create_document", "mcp__a_site__x__delete_document"):
		refused = run(tool)
		assert refused.returncode == 2 and "not one of the tools" in refused.stderr
	session = make(claude_code={"mcp_servers": {"my__site": {"type": "http", "url": "https://site.example/mcp"}}})
	await say(session, ["say", "ok"])
	args = record(session, "args")[-1]
	(hook,) = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"]
	assert run("mcp__my__site__list_documents").returncode == 0
	session = make(claude_code={"own_mcp": True})
	await say(session, ["say", "ok"])
	assert "--settings" not in record(session, "args")[-1]


def snapshots(session):
	"""What each run asked of the prompt Claude Code recorded: None leaves it to Claude Code, which keeps it."""
	return [hello.get("systemPromptSnapshot") for hello in record(session, "initialize")]


async def test_a_chat_made_elsewhere_is_sent_the_prompt_of_the_run_until_it_is_compacted(make, tmp_path):
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	Path(session.config.cwd, "sessions.json").write_text('{"elsewhere": 0}')
	first = await say(session, ["say", "one"])
	await say(session, ["compact"], ["say", "two"])
	await say(session, ["say", "three"])
	again = SessionStore(str(tmp_path / "state")).get(session.id)
	await say(again, ["say", "four"])
	await again.rewind(first[-1]["seq"])  # to before the compaction
	await say(again, ["say", "five"])
	assert snapshots(session) == [False, False, None, None, False]


@pytest.mark.parametrize("manual", [False, True])
async def test_a_compaction_of_a_branch_that_got_no_reply_does_not_count(make, manual):
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	Path(session.config.cwd, "sessions.json").write_text('{"elsewhere": 0}')
	if manual:
		await say(session, ["die"])
		await (await session.compact()).task
	else:
		await say(session, ["compact"], ["die"])
	assert "compaction" in kinds(rows(session))
	await say(session, ["say", "one"])  # branches from the other app's chat again
	await say(session, ["say", "two"])
	assert snapshots(session)[-2:] == [False, False]


async def test_a_rewind_to_after_a_compaction_no_reply_is_left_of_does_not_count_it(make, tmp_path):
	session = make(claude_code={"continue_from": "elsewhere/m1"})
	Path(session.config.cwd, "sessions.json").write_text('{"elsewhere": 0}')
	await say(session, ["say", "one"])
	await (await session.compact()).task
	compacted = session.log.latest_seq
	session = SessionStore(str(tmp_path / "state")).get(session.id)
	await say(session, ["say", "two"])
	replied = session.log.latest_seq
	await say(session, ["say", "three"])
	await session.rewind(replied)  # a reply after the compaction is still there
	await say(session, ["say", "three again"])
	await session.rewind(compacted)  # the run goes on from the reply before the compaction
	await say(session, ["say", "two again"])
	session = SessionStore(str(tmp_path / "state")).get(session.id)
	await say(session, ["say", "more"])
	assert snapshots(session) == [False, False, None, None, None, False, False]


async def test_a_host_may_have_every_run_send_the_prompt_it_gives(make):
	session = make(claude_code={"prompt_snapshot": False})
	await say(session, ["say", "one"])
	await say(session, ["say", "two"])
	assert snapshots(session) == [False, False]


@pytest.mark.parametrize(
	("config", "tools"),
	[
		({"tools": ["read"]}, "Read"),  # no tool that could change: as it was
		({"tools": []}, ""),
		({"tools": ["read"], "client_tools": [client_tool("look")]}, "Read,ToolSearch"),
		({"tools": [], "client_tools": [client_tool("look")]}, "ToolSearch"),
		({"tools": ["read"], "claude_code": {"own_mcp": True}}, "Read,ToolSearch"),
		(
			{"tools": ["read"], "claude_code": {"mcp_servers": {"sky": {"command": "sky"}}}},
			"Read,ToolSearch",
		),
		({"client_tools": [client_tool("look")], "claude_code": {"tools": ["default"]}}, "default"),
		(
			{"client_tools": [client_tool("look")], "claude_code": {"tools": ["ToolSearch", "Read"]}},
			"ToolSearch,Read",
		),
	],
)
async def test_tool_search_goes_beside_tools_that_can_change(make, config, tools):
	session = make(**config)
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	assert args[args.index("--tools") + 1] == tools


async def test_only_the_named_tools_may_wait_behind_a_search(make):
	client_tools = [client_tool("look"), client_tool("save")]
	session = make(client_tools=client_tools, claude_code={"deferred_tools": ["save", "of another agent"]})
	await say(session, ["say", "ok"])
	assert record(session, "tools") == [["look", "save"]]
	assert record(session, "always") == [["look"]]


def test_the_cache_settings_are_saved_only_when_set(make):
	new = {"prompt_snapshot", "deferred_tools"}
	assert not new & set(make().config.model_dump()["claude_code"])
	saved = make(claude_code={"prompt_snapshot": False, "deferred_tools": ["save"]}).config.model_dump()
	assert ClaudeCodeConfig(**saved["claude_code"]).model_dump() == saved["claude_code"]
	assert new <= set(saved["claude_code"])


async def test_the_permission_mode_is_the_sessions_and_bypass_by_default(make):
	session = make()
	await say(session, ["say", "ok"])
	args = record(session, "args")[0]
	assert args[args.index("--permission-mode") + 1] == "bypassPermissions"
	assert "permission_mode" not in session.config.model_dump()["claude_code"]  # saved as before
	session = make(claude_code={"permission_mode": "acceptEdits"})
	await say(session, ["say", "ok"])
	args = record(session, "args")[-1]
	assert args[args.index("--permission-mode") + 1] == "acceptEdits"


def test_the_child_inherits_no_other_session_and_no_key(monkeypatch):
	for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "T3_THREAD", "ANTHROPIC_API_KEY", "FLOW_AUTH_TOKEN"):
		monkeypatch.setenv(name, "x")
	monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/kept")
	monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "an-account")
	env = child_env()
	assert env["CLAUDE_CONFIG_DIR"] == "/kept"
	assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "an-account"
	assert "x" not in env.values()


def test_the_operator_allows_an_engine(tmp_path):
	config = SessionConfig(engine="claude-code", cwd="/anywhere", tools=["bash"])
	deployed = resolve_policy("deployed")
	closed = SessionStore(
		str(tmp_path / "a"), engines=deployed.engines, tool_allowlist=deployed.tool_allowlist
	)
	with pytest.raises(PolicyError, match="engine"):
		closed.create(config)
	opened = resolve_policy("deployed", overrides='{"engines": ["claude-code"]}')
	store = SessionStore(
		str(tmp_path / "b"),
		engines=opened.engines,
		tool_allowlist=opened.tool_allowlist,
		allowed_roots=[str(tmp_path)],
	)
	session = store.for_site("a.test").create(config)
	assert session.config.tools == ["bash"]
	assert session.server_tools == {}  # they are Claude Code's, not Flow's
	with pytest.raises(PolicyError, match="cwd"):
		store.create(SessionConfig(cwd="/anywhere"))


def test_a_built_in_tool_cannot_be_asked_for(make):
	with pytest.raises(ValueError, match="cannot ask before its own tools: bash"):
		make(confirm_tools=["bash"])


def test_project_rules_are_added_unless_claude_code_loads_its_own(tmp_path):
	(tmp_path / "AGENTS.md").write_text("Use tabs.")
	config = SessionConfig(engine="claude-code", cwd=str(tmp_path))
	assert "Use tabs." in build_system_prompt(config, home=str(tmp_path / "home"))
	config.claude_code.setting_sources = ["project"]
	assert "Use tabs." not in build_system_prompt(config, home=str(tmp_path / "home"))


def test_a_tool_search_names_the_tools_it_found():
	found = [{"type": "tool_reference", "tool_name": name} for name in ("mcp__flow__look", "WebFetch")]
	assert result_text(found) == "mcp__flow__look\nWebFetch"


def test_tool_names_and_details():
	assert claude_tools(["read", "grep", "unknown"]) == ["Read", "Grep", "Glob"]
	assert flow_call("Grep", {"pattern": "x", "glob": "*.py"}) == (
		"grep",
		{"pattern": "x", "include": "*.py"},
	)
	assert flow_call("Task9", {"a": 1}) == ("Task9", {"a": 1})
	assert result_details("bash", {"command": "x"}, "Exit code 2\nno", "Error")["exit_code"] == 2
