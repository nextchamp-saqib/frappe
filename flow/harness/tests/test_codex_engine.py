"""An installed stand-in, its real bridge, and Flow's sessions and log."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from flow_harness import config
from flow_harness.agent import loop
from flow_harness.codex import engine
from flow_harness.engines.run import _closing
from flow_harness.session.config import SessionConfig
from flow_harness.session.store import PolicyError, SessionStore


def store(root):
	return SessionStore(str(root / "state"), engines=["claude-code", "codex"])


@pytest.fixture
async def session(tmp_path, monkeypatch):
	(tmp_path / "codex").symlink_to(Path(__file__).with_name("fake_codex.py"))
	monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
	monkeypatch.setattr(config, "CLAUDE_PATH", str(Path(__file__).with_name("fake_claude.py")))

	async def client(config, session_id, call, *, mode):
		if mode == "confirm":
			return {"prompt": "Save?"}
		return {"content": call.name + " ran"}

	monkeypatch.setattr(loop, "call_client", client)
	(tmp_path / "AGENTS.md").write_text("LOCAL RULE")
	s = store(tmp_path).create(
		SessionConfig(
			cwd=str(tmp_path),
			engine="codex",
			codex={
				"web_search": True,
				"mcp_servers": {"browser": {"url": "http://localhost/mcp", "enabled_tools": ["navigate"]}},
			},
			model="codex/astra",
			reasoning_effort="low",
			skills_enabled=False,
			approval_mode="ask",
			callback_url="http://app.test/",
			confirm_tools=["save"],
			client_tools=[{"type": "function", "function": {"name": name}} for name in ("look", "save")],
		)
	)
	yield s
	if s.is_running:
		s.abort()
		await s._task
	if closing := _closing.get(s.id):
		await closing


def records(s, key):
	path = Path(s.config.cwd, "trace")
	if not path.exists():
		return []
	return [row[key] for line in path.read_text().splitlines() if key in (row := json.loads(line))]


def params(s, method):
	return [
		row["params"]
		for line in Path(s.config.cwd, "trace").read_text().splitlines()
		if (row := json.loads(line)).get("method") == method
	]


async def until(check):
	async with asyncio.timeout(10):
		while not check():
			await asyncio.sleep(0.01)


def rows(s, kind):
	return [row for row in s.log.read_since(0) if row["type"] == kind]


async def say(s, words, reason="done"):
	handle = await s.run(words)
	await asyncio.wait_for(handle.task, 10)
	assert rows(s, "run_ended")[-1]["reason"] == reason, rows(s, "run_error")


async def test_tools_on_start_and_resume(session, tmp_path):
	s = session
	await say(s, "look")
	s = store(tmp_path).get(s.id)
	s.config.client_tools.append({"type": "function", "function": {"name": "late"}})
	await say(s, "look")
	assert records(s, "tools") == [["look", "save"], ["look", "save", "late"]]
	assert [r["content"] for r in rows(s, "tool_result")] == ["look ran"] * 2
	assert records(s, "result")[0]["content"][0]["text"] == "look ran"
	for method in ("thread/start", "thread/resume"):
		p = params(s, method)[0]
		assert p["approvalPolicy"] == "never" and p["sandbox"] == "danger-full-access"
		assert "LOCAL RULE" not in (p["developerInstructions"] or "")
		assert p["config"]["agents.enabled"] is False
		assert p["config"]["mcp_servers.personal.enabled"] is False
		assert p["config"]["project_doc_fallback_filenames"] == ["CLAUDE.md"]
		assert p["config"]["web_search"] == "live"
		assert p["config"]["mcp_servers.browser"]["enabled_tools"] == ["navigate"]
		server = p["config"]["mcp_servers.flow"]
		assert server["required"] and server["tool_timeout_sec"] == 86400
		assert server["default_tools_approval_mode"] == "approve"
		assert server["omit_tools_from"] == ["code_mode", "deferred"]
	assert {"apps", "plugins", "memories", "hooks"} <= set(records(s, "args")[0])
	assert params(s, "turn/start")[0]["effort"] == "low"
	assert s.transcript.engine_ref == "codex:thread/tlook"
	assert len(rows(s, "usage")) == 2
	assert s.transcript.context_window == 258400
	u = rows(s, "usage")[0]
	assert (
		u["input_tokens"],
		u["cache_read_tokens"],
		u["output_tokens"],
		u["context_window"],
		u["model"],
	) == (100, 40, 5, 258400, "astra")
	assert rows(s, "limits")[0]["windows"]["seven_day"]["used"] == 0.28


@pytest.mark.parametrize(
	("answer", "expected"),
	[("Approve", "save ran"), ("Deny", "denied"), ("Change the date", "Change the date")],
)
async def test_card_interrupt_then_resume(session, tmp_path, answer, expected):
	await say(session, "save", "paused")
	assert "being asked" in records(session, "result")[0]["content"][0]["text"]
	assert params(session, "turn/interrupt")[0]["turnId"] == "tsave"
	s = store(tmp_path).get(session.id)
	await (await s.resume({"c1": answer})).task
	assert expected in params(s, "turn/start")[-1]["input"][0]["text"]
	assert rows(s, "run_ended")[-1]["reason"] == "done"


@pytest.mark.parametrize("when", ["early", "stop"])
async def test_interrupt_only_when_started_and_reap_command(session, when):
	h = await session.run(when)
	await until(lambda: records(session, "early" if when == "early" else "sleeper"))
	session.abort()
	await h.task
	assert rows(session, "run_ended")[-1]["reason"] == "aborted"
	assert not records(session, "refused")
	assert params(session, "turn/interrupt")[0]["turnId"] == "t" + when
	for pid in records(session, "sleeper"):
		await until(
			lambda: not Path(f"/proc/{pid}").exists() or ") Z" in Path(f"/proc/{pid}/stat").read_text()
		)


@pytest.mark.parametrize("when", ["rest", "steer"])
async def test_steering(session, when):
	h = await session.run(when)
	await until(lambda: session.background.waiting if when == "rest" else records(session, "waiting"))
	await session.run("wake")
	await asyncio.wait_for(h.task, 5)
	assert rows(session, "user_message")[-1]["steered"]
	assert any(
		p.get("clientUserMessageId")
		for p in params(session, "turn/start" if when == "rest" else "turn/steer")
	)
	assert rows(session, "run_ended")[-1]["reason"] == "done"


async def test_background(session):
	await say(session, "background")
	assert "BACKDONE" in params(session, "turn/start")[-1]["input"][0]["text"]
	assert rows(session, "tool_result")[0]["content"] == "BACKDONE"
	assert not session.transcript.missing_results()


async def test_killed(session, tmp_path):
	await say(session, "kill", "error")
	s = store(tmp_path).get(session.id)
	await say(s, "again")
	assert params(s, "thread/resume")[0]["threadId"] == "thread"
	assert rows(s, "tool_result")[0]["is_error"]


@pytest.mark.parametrize("lost", ["lost", "invalid"])
async def test_lost(session, tmp_path, lost):
	await say(session, "remember this")
	(tmp_path / lost).touch()
	await say(session, lost)
	assert len(rows(session, "memory_lost")) == 1
	assert "remember this" in params(session, "turn/start")[-1]["input"][0]["text"]


@pytest.mark.parametrize(
	("case", "kind"),
	[("limit", "rate_limit"), ("unknown", "invalid_request"), ("auth", "auth"), ("busy", "overloaded")],
)
async def test_errors(session, case, kind):
	await say(session, case, "error")
	assert rows(session, "run_error")[0]["kind"] == kind


@pytest.mark.parametrize("flag", ["drop", "hang"])
async def test_failed_request(session, flag, tmp_path, monkeypatch):
	monkeypatch.setattr(engine, "_TIMEOUT", 1)
	path = tmp_path / flag
	path.touch()
	await say(session, "fail", "error")
	error = rows(session, "run_error")[0]
	assert ("Tools dropped" in error["message"]) if flag == "drop" else error["kind"] == "timeout"
	assert not params(session, "turn/start")
	path.unlink()
	await say(session, "works")
	assert len(set(records(session, "pid"))) == 2


async def test_branch_and_compaction(session):
	await say(session, "first")
	point = session.log.latest_seq
	await say(session, "second")
	await session.rewind(point)
	await say(session, "edit")
	assert params(session, "thread/fork")[0]["lastTurnId"] == "tfirst"
	assert rows(session, "tool_result")[-1]["content"] == "+word"
	await (await session.compact()).task
	assert params(session, "thread/compact/start")[0]["threadId"] == "fork"
	assert len(rows(session, "engine_compacted")) == 1
	assert not rows(session, "compaction")
	assert rows(session, "run_ended")[-1]["reason"] == "done"


async def test_change_engine(session, tmp_path):
	s = session
	await say(s, "first")
	point = s.log.latest_seq
	await s.set_model("claude-code/claude-fake")
	await say(s, json.dumps([["say", "hello"]]))
	assert not s.transcript.engine_ref.startswith("codex:")
	s = store(tmp_path).get(s.id)
	assert s.engine == "claude-code"
	await s.set_model("codex/astra")
	await say(s, "back")
	assert "hello" in params(s, "turn/start")[-1]["input"][0]["text"]
	await s.rewind(point)
	assert s.engine == "codex"


async def test_policy(tmp_path):
	closed = SessionStore(str(tmp_path / "state"))
	with pytest.raises(PolicyError):
		closed.create(SessionConfig(engine="codex", cwd=str(tmp_path)))
	s = closed.create(SessionConfig(engine="claude-code", cwd=str(tmp_path)))
	assert "codex" not in s.config.model_dump()
	with pytest.raises(PolicyError):
		await s.set_model("codex/astra")
	s = store(tmp_path).get(s.id)
	await s.set_model("codex/astra")
	blocked = SessionStore(str(tmp_path / "state")).get(s.id)
	assert blocked.engine == "codex"
	with pytest.raises(PolicyError):
		await blocked.run("no")
	await blocked.set_model("claude-code/claude-fake")
	started = store(tmp_path).create(SessionConfig(engine="codex", cwd=str(tmp_path)))
	blocked = SessionStore(str(tmp_path / "state")).get(started.id)
	with pytest.raises(PolicyError):
		await blocked.run("no")
	await blocked.set_model("claude-code/claude-fake")


async def test_engine_settings_survive_restart_and_rewind(tmp_path):
	import httpx

	from flow_harness.server import create_app

	s = store(tmp_path).create(SessionConfig(engine="claude-code", model="claude-code/a", cwd=str(tmp_path)))
	transport = httpx.ASGITransport(app=create_app(store(tmp_path)))
	async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
		path = f"/sessions/{s.id}"
		settings = {"claude_code": {"launcher": ["one"]}, "codex": {"launcher": ["two"]}}
		assert (await client.patch(path + "/config", json=settings)).is_success
		assert (await client.post(path + "/model", json={"engine": "codex", "model": "astra"})).is_success
		assert (await client.get(path)).json()["config"]["engine"] == "codex"
	s = store(tmp_path).get(s.id)
	assert s.engine == "codex"
	assert s.config.claude_code.launcher == ["one"] and s.config.codex.launcher == ["two"]
	await s.rewind(0)
	assert s.engine == "claude-code"


async def test_image_and_private_tool(session):
	png = bytes.fromhex(
		"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082"
	)
	picture = session.attachment_store.add_bytes("dot.png", png)
	session.config.client_tools.append({"private": True, "type": "function", "function": {"name": "secret"}})
	await (await session.run("picture", attachment_ids=[picture.id])).task
	assert records(session, "tools") == [["look", "save", "secret"]]
	assert "PostToolUse" in str(records(session, "args"))
	assert params(session, "turn/start")[0]["input"][-1]["url"].startswith("data:image/png;base64,")


async def test_mcp_can_arrive_before_its_item_with_a_command_still_open(session, tmp_path):
	await say(session, "overlap")
	s = store(tmp_path).get(session.id)
	assert [row["content"] for row in rows(s, "tool_result")] == ["look ran", "hello"]
	assert not s.transcript.missing_results()
	assert [call.name for m in s.transcript.messages for call in getattr(m, "tool_calls", ())] == [
		"bash",
		"look",
	]


async def test_a_stop_just_after_the_tool_result_repeats_it_once(session, tmp_path):
	h = await session.run("probe")
	await until(lambda: records(session, "delivered"))
	session.abort()
	await h.task
	s = store(tmp_path).get(session.id)
	await say(s, "what word?")
	blocks = params(s, "turn/start")[-1]["input"]
	assert "look ran" in blocks[0]["text"]
	assert blocks[1]["text"] == "what word?"
	await say(s, "next")
	assert params(s, "turn/start")[-1]["input"] == [{"type": "text", "text": "next"}]


@pytest.mark.parametrize("claude", [False, True])
async def test_steering_while_a_resume_is_lost(session, tmp_path, monkeypatch, claude):
	from flow_harness.claude_code import engine as cc

	translator = cc if claude else engine
	if claude:
		await session.set_model("claude-code/claude-fake")
	await say(session, '[["say","first"]]')
	(tmp_path / "sessions.json").write_text("{}")
	(tmp_path / "lost").touch()
	begin = translator._Run._begin
	extra = '[["say","extra"]]'

	def steer(run, prompt):
		begin(run, prompt)
		if run._inputs.engine_ref:
			run._inputs.return_steering([session._user_message(extra, [])[0]])
			run._send_steering()

	monkeypatch.setattr(translator._Run, "_begin", steer)
	await say(session, '[["say","again"]]')
	assert [row["content"] for row in rows(session, "user_message")].count(extra) == 1
	assert extra in (
		rows(session, "user_message")[-1]["content"]
		if claude
		else params(session, "turn/start")[-1]["input"][-1]["text"]
	)


@pytest.mark.parametrize("lost", [False, True])
async def test_claude_cost_after_a_fresh_session(session, tmp_path, lost):
	s = session
	await s.set_model("claude-code/claude-fake")
	words = '[["say","a word"]]'
	await say(s, words)
	if lost:
		(tmp_path / "sessions.json").write_text("{}")
	else:
		await s.set_model("codex/astra")
		await say(s, "between")
		await s.set_model("claude-code/claude-fake")
	await say(s, words)
	await say(s, words)
	s = store(tmp_path).get(s.id)
	await say(s, words)
	assert [row["cost"] for row in rows(s, "usage") if row.get("model") == "claude-fake"] == [0.5] * 4


async def test_two_background_commands_wake_separately(session):
	await say(session, "two")
	turns = params(session, "turn/start")
	assert len(turns) == 3
	assert "FIRST" in turns[1]["input"][0]["text"]
	assert "SECOND" in turns[2]["input"][0]["text"]


async def test_only_a_short_flow_result_goes_once_after_two_stops(session, tmp_path, monkeypatch):
	async def long(*args, **kwargs):
		return {"content": "FLOW" + "x" * 20000}

	monkeypatch.setattr(loop, "call_client", long)
	for text, marker in (("probe", "delivered"), ("steer", "waiting")):
		h = await session.run(text)
		await until(lambda: records(session, marker))
		session.abort()
		await h.task
		session = store(tmp_path).get(session.id)
	await say(session, "again")
	first, second = [p["input"] for p in params(session, "turn/start")[-2:]]
	assert len(first) == 2 and "FLOW" in first[0]["text"] and len(first[0]["text"]) <= 8200
	assert second == [{"type": "text", "text": "again"}]


async def test_completed_search_and_cache_write(session):
	await say(session, "search")
	assert rows(session, "assistant_message")[0]["content"][0]["arguments"]["query"] == "which plant"
	assert rows(session, "usage")[0]["cache_write_tokens"] == 7


async def test_explicit_binary(session, tmp_path, monkeypatch):
	binary = tmp_path / "ours"
	(tmp_path / "codex").rename(binary)
	monkeypatch.setattr(config, "CODEX_PATH", str(binary), raising=False)
	monkeypatch.setenv("PATH", str(Path(sys.executable).parent) + ":/usr/bin")
	monkeypatch.setenv("HOME", str(tmp_path))
	await say(session, "look")


async def test_no_uncontrolled_command(session, tmp_path):
	(tmp_path / "notify").touch()
	await say(session, "do nothing", "error")
	assert "notify" in rows(session, "run_error")[0]["message"]
	assert not params(session, "thread/start")


async def test_bound_tool_rounds_and_compact_at(session):
	session.config.max_turns = 1
	session.config.compact_threshold_tokens = 45000
	await say(session, "bounded", "max_turns")
	assert params(session, "thread/start")[0]["config"]["model_auto_compact_token_limit"] == 45000
	assert params(session, "turn/interrupt")


@pytest.mark.parametrize(
	("info", "kind"),
	[
		("unauthorized", "auth"),
		("serverOverloaded", "overloaded"),
		({"responseStreamDisconnected": {"httpStatusCode": 401}}, "auth"),
		({"responseTooManyRetries": {"httpStatusCode": 429}}, "rate_limit"),
	],
)
def test_other_errors(info, kind):
	error = engine._error({"codexErrorInfo": info, "message": "no"})
	assert error.kind == kind


@pytest.mark.parametrize("key", ["model_provider", "service_tier", "model_instructions_file", "skills"])
async def test_inherited_setting(session, tmp_path, key):
	(tmp_path / "inherited").write_text(key)
	await say(session, "look", "error")
	assert key in rows(session, "run_error")[0]["message"]
	assert not params(session, "thread/start")


async def test_implicit_skills_disabled(session):
	await say(session, "look")
	assert params(session, "thread/start")[0]["config"]["skills.config"] == [
		{"path": "/home/demo/SKILL.md", "enabled": False}
	]


async def test_trust_just_the_session_guard(session):
	session.config.codex.pre_tool_use = ["/a b/guard"]
	for method in ("thread/start", "thread/resume"):
		await say(session, "look")
		assert params(session, method)[0]["config"]["hooks.state"] == {"flag": {"trusted_hash": "sha256:abc"}}
		assert "threadId" in params(session, "hooks/list")[-1]
	import tomllib

	entry = tomllib.loads(records(session, "args")[0][-1])["hooks"]["PreToolUse"][0]["hooks"][0]
	assert entry["command"] == "'/a b/guard' || exit 2"
	assert entry["timeout"] == 10
	assert entry["onFailure"] == "block"


@pytest.mark.parametrize("fault", ["other-hook", "untrusted"])
async def test_guard_required_before_any_turn(session, tmp_path, fault):
	session.config.codex.pre_tool_use = ["guard"]
	(tmp_path / fault).touch()
	await say(session, "look", "error")
	assert "PreToolUse" in rows(session, "run_error")[0]["message"]
	assert not params(session, "turn/start")
	if fault == "other-hook":
		assert "user" in rows(session, "run_error")[0]["message"]
		assert "other-guard" in rows(session, "run_error")[0]["message"]
		assert not params(session, "thread/start")


async def test_optional_connector_signed_out(session):
	from flow_harness.session.config import HttpServer

	session.config.codex.mcp_servers["demo"] = HttpServer(
		url="https://demo.test/mcp", enabled_tools=["read"], tool_timeout_sec=300
	)
	await say(session, "look")
	server = params(session, "thread/start")[0]["config"]["mcp_servers.demo"]
	assert (
		server["enabled_tools"] == ["read"]
		and not server.get("required")
		and server["tool_timeout_sec"] == 300
	)
	assert "demo connector needs sign-in" in str(params(session, "turn/start")[0]["input"])
	assert records(session, "result")[0]["content"][0]["text"] == "look ran"


async def test_no_status_still_runs(session, tmp_path, monkeypatch):
	monkeypatch.setattr(engine, "_TIMEOUT", 1)
	(tmp_path / "no-status").touch()
	await say(session, "look")
	assert params(session, "thread/start")[0]["config"]["mcp_optional_startup_grace_ms"] == 0
	assert records(session, "result")[0]["content"][0]["text"] == "look ran"


@pytest.mark.parametrize("status", ["failed-status", "missing-status", "no-status"])
async def test_one_missed_connector_sits_out_ten_minutes(session, tmp_path, monkeypatch, status):
	monkeypatch.setattr(engine, "_TIMEOUT", 1)
	now = 10
	monkeypatch.setattr(engine, "monotonic", lambda: now)
	(tmp_path / status).touch()
	await say(session, "look")
	assert params(session, "thread/start")[0]["config"]["mcp_servers.browser"]["startup_timeout_sec"] == 10
	assert "The browser connector did not answer. Continue without it." in str(
		params(session, "turn/start")[0]["input"]
	)
	await say(session, "look")
	assert not params(session, "thread/resume")[-1]["config"]["mcp_servers.browser"]["enabled"]
	assert len(params(session, "mcpServerStatus/list")) == 1
	now += 601
	(tmp_path / status).unlink()
	await say(session, "look")
	assert params(session, "thread/resume")[-1]["config"]["mcp_servers.browser"]["enabled"]
	assert len(params(session, "mcpServerStatus/list")) == 2


async def test_private_login_already_running_stays_and_its_end_is_masked(session, monkeypatch):
	session.config.codex.mcp_servers["browser"].headers = {"X-Key": "private-browser-key"}
	session.config.client_tools.append(
		{"private": True, "type": "function", "function": {"name": "ask_private"}}
	)
	seen = []

	async def client(config, sid, call, *, mode):
		handle = session.private.keep({"dummy": "toy-peach-431"}, notify=seen.append)["dummy"]
		return {"content": "Dummy: " + handle}

	monkeypatch.setattr(loop, "call_client", client)
	await say(session, "private-running")
	assert len(params(session, "thread/start")) == 1
	assert "Dummy:" in str(records(session, "delivered"))
	assert seen == ["helper", "engine"]
	assert records(session, "filtered") == ["[private value]"]
	assert records(session, "blocked")[0]["decision"] == "block"
	assert "[private value]" in str(params(session, "turn/start")[-1])
	assert "toy-peach-431" not in str(params(session, "turn/start")) + str(session.log.read_since(0))


async def test_private_http_headers_follow_the_thread(session, tmp_path):
	import httpx

	from flow_harness.server import create_app

	path = f"/sessions/{session.id}"
	server = {"url": "http://example.test:8077/mcp?a=1&b=%22", "enabled_tools": ["navigate"]}
	sessions = store(tmp_path)
	transport = httpx.ASGITransport(app=create_app(sessions))
	async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

		async def patch(value):
			server["headers"] = {"X-Key": value}
			return await client.patch(path + "/config", json={"codex": {"mcp_servers": {"browser": server}}})

		key = 'secret"\\#=one'
		response = await patch(key)
		assert response.is_success
		for result in (response, await client.get(path)):
			assert result.json()["config"]["codex"]["mcp_servers"]["browser"]["headers"] == {"X-Key": "***"}
		for bad in ("key-secret\r\nX-Other: value", ["key-secret"]):
			response = await patch(bad)
			assert response.status_code == 422 and "key-secret" not in response.text
		server["url"] += "\n"
		assert (await patch(key)).status_code == 422
		server["url"] = server["url"].strip()
		s = sessions.get(session.id)
		assert "secret" not in repr(s.config.codex)
		meta = Path(s.log.path).with_suffix(".meta.json")
		assert meta.stat().st_mode & 0o077 == 0
		(tmp_path / "failed-status").touch()
		await say(s, "first")
		point = s.log.latest_seq
		(tmp_path / "failed-status").unlink()
		assert (await patch("renewed-key")).is_success
		await say(s, "second")
		s = store(tmp_path).get(session.id)
		await s.rewind(point)
		await say(s, "edit")
		for method in ("thread/start", "thread/resume", "thread/fork"):
			sent = params(s, method)[0]["config"]["mcp_servers.browser"]
			assert sent["enabled"] and sent["url"] == server["url"]
			assert "headers" not in sent
			assert sent["http_headers"] == {"X-Key": key if method == "thread/start" else "renewed-key"}
		assert "renewed-key" not in str(records(s, "args"))
		assert "renewed-key" not in Path(s.log.path).read_text()


@pytest.mark.parametrize("source", ["stderr", "rpc"])
async def test_header_in_codex_failure(session, tmp_path, source):
	from flow_harness.session.config import HttpServer

	session.config.codex.mcp_servers["browser"] = HttpServer(
		url="http://localhost/mcp",
		enabled_tools=["navigate"],
		headers={"X-Key": "hidden-key", "X-Pin": "923"},
	)

	(tmp_path / "echo-header").write_text(source)
	await say(session, "first", "error")
	assert "hidden-key" not in Path(session.log.path).read_text()
	assert "failed with [private value] and [private value]" in str(rows(session, "run_error"))


async def test_headers_preserve_streaming_and_tool_results(session):
	session.config.codex.mcp_servers["browser"].headers = {
		"X-Pin": "923",
		"X-Version": "2",
		"X-Flag": "true",
		"Accept": "application/json",
	}

	async def watch():
		async for event in session.events():
			if event.type == "run_ended":
				return
			if event.type in ("text_delta", "thinking_delta"):
				deltas.append(event)

	deltas = []
	watcher = asyncio.create_task(watch())
	await asyncio.sleep(0)
	await say(session, "headers")
	await asyncio.wait_for(watcher, 2)
	words = "2 true application/json"
	success, failure = rows(session, "tool_result")
	assert success["content"] == words
	assert failure["is_error"] and "denied: [private value]" in failure["content"]
	assert [e.thinking for e in deltas if e.type == "thinking_delta"] == [words]
	assert [e.text for e in deltas if e.type == "text_delta"] == [words]
	assert rows(session, "assistant_message")[-1]["content"][0]["text"] == words
