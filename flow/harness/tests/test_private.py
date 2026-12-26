"""A call that waits on the user, and the values they give it in private (`session/private.py`)."""

import asyncio
import base64
import json
import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
import pytest

from flow_harness import config as server_config
from flow_harness.agent import client_tools
from flow_harness.claude_code import engine
from flow_harness.server import create_app
from flow_harness.session import private
from flow_harness.session.private import HIDDEN, PrivateValues
from flow_harness.session.store import SessionStore

CODE = "made-up-code-4711-abcdef"
VALUE = f"http://localhost:9876/callback?code={CODE}&state=xyz"
SHORT = "made-up pass"
TOOL = {
	"type": "function",
	"private": True,
	"function": {"name": "ask_private", "parameters": {"type": "object", "properties": {}}},
}


@pytest.fixture(autouse=True)
def places(monkeypatch, tmp_path):
	monkeypatch.setattr(server_config, "CLAUDE_PATH", str(Path(__file__).with_name("fake_claude.py")))
	(memory := tmp_path / "memory").mkdir()
	monkeypatch.setenv("XDG_RUNTIME_DIR", str(memory))
	return memory


class Asked:
	"""A session of the `claude-code` engine whose client leaves `ask_private` waiting."""

	def __init__(self, tmp_path, monkeypatch, **pending):
		self.work = tmp_path / "work"
		self.work.mkdir()
		self.state = tmp_path / "state"
		self.tokens: asyncio.Queue[str] = asyncio.Queue()
		self.notices = []
		self.over: list[str] = []
		self.whys: list[str | None] = []

		async def post(config, url, payload):
			if payload["callback_type"] == "private_printed":
				self.notices.append(payload)
				return {}
			if payload["callback_type"] == "tool_over":
				self.over.append(payload["result_token"])
				self.whys.append(payload.get("why"))
				return {}
			self.tokens.put_nowait(payload["result_token"])
			return {"pending": True, "timeout": 5, "on_timeout": "nobody", "on_message": "wrote", **pending}

		monkeypatch.setattr("flow_harness.agent.client_tools._post", post)
		self.app_store = SessionStore(str(self.state))
		transport = httpx.ASGITransport(app=create_app(self.app_store))
		self.http = httpx.AsyncClient(transport=transport, base_url="http://test")

	async def start(self, *steps, **more) -> str:
		config = {
			"engine": "claude-code",
			"model": "claude-fake",
			"cwd": str(self.work),
			"client_tools": [TOOL],
			"callback_url": "https://client.invalid/tools",
			"skills_enabled": False,
			**more,
		}
		self.sid = (await self.http.post("/sessions", json=config)).json()["session_id"]
		await self.http.post(f"/sessions/{self.sid}/run", json={"message": json.dumps(steps)})
		return await asyncio.wait_for(self.tokens.get(), 5)

	async def give(self, token, **secrets) -> bool:
		body = {"token": token, "content": "Given.", "secrets": secrets}
		return (await self.http.post(f"/sessions/{self.sid}/tool_result", json=body)).json()["delivered"]

	async def ended(self, seconds=5) -> list[dict]:
		for _ in range(seconds * 100):
			if not (await self.http.get(f"/sessions/{self.sid}")).json()["running"]:
				return (await self.http.get(f"/sessions/{self.sid}/entries")).json()["entries"]
			await asyncio.sleep(0.01)
		raise AssertionError("the run goes on")

	def record(self) -> list[dict]:
		return [json.loads(line) for line in (self.work / "record.jsonl").read_text().splitlines()]


def results(entries):
	return [row["content"] for row in entries if row["type"] == "tool_result"]


HELPER = 'python3 -I "$FLOW_PRIVATE_HELPER"'


async def test_waiting_command_and_later_output(tmp_path, monkeypatch, places):
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(
		["sh_leaves", HELPER + ' --wait login -- sh -c "echo ready; read word; echo done >done" >seen'],
		["flow", ["ask_private", {}]],
		["sh", "until grep -q ready seen; do sleep .01; done; " + HELPER + " --send login {handle}"],
		["sh", "until test -f done; do sleep .01; done; echo made-up-code-4711-abc''def"],
	)
	assert await asked.give(token, address=VALUE)
	entries = await asked.ended()
	assert HIDDEN in results(entries)[-1]
	assert VALUE not in str(entries)
	assert str(places) not in results(entries)[1]
	assert any(n["where"] == "engine" for n in asked.notices)
	assert list(places.iterdir()) == []


async def test_the_output_of_a_command_that_fails_is_hidden_too(tmp_path, monkeypatch, places):
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(
		["sh", "echo before; exit 4"],
		["flow", ["ask_private", {}]],
		["sh", HELPER + ' --stdin {handle} -- sh -c "cat; exit 3"'],
	)
	assert await asked.give(token, address=VALUE)
	told = results(await asked.ended())
	assert told[0] == "Exit code 4\nbefore\n"  # as Claude Code shows it: nothing is held yet
	assert told[2] == f"{HIDDEN}\nExit code 3\n"
	# what the model read: Claude Code's hook that hides is not run for a command that failed
	assert [row["read"]["stdout"] for row in asked.record() if "read" in row][-1] == told[2]


def test_a_hooks_exit_code_is_never_changed(tmp_path):
	(tmp_path / "active").touch()

	def code(command, held):
		env = {**os.environ, "FLOW_PRIVATE": str(tmp_path if held else tmp_path / "none")}
		return subprocess.run([engine._SHELL, command], env=env, capture_output=True).returncode

	own = "eval 'exit 2' < /dev/null && pwd -P >| /dev/null"
	assert [code("exit 2", True), code("exit 2", False), code(own, False), code(own, True)] == [2, 2, 2, 0]


async def test_no_answer_ends_the_wait_and_the_client_hears_of_it(tmp_path, monkeypatch):
	asked = Asked(tmp_path, monkeypatch, timeout=0.05)
	token = await asked.start(["flow", ["ask_private", {}]], ["say", "on"])
	assert results(await asked.ended()) == ["nobody"]
	assert asked.over == [token]
	assert not await asked.give(token, a="late one")


async def test_a_message_of_the_user_is_the_answer_and_one_of_an_app_is_not(tmp_path, monkeypatch):
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(["flow", ["ask_private", {}]], ["read_steering"], ["read_steering"])
	run = f"/sessions/{asked.sid}/run"
	await asked.http.post(run, json={"message": "news", "source": {"kind": "report"}})
	waiting = await asked.http.post(f"/sessions/{asked.sid}/tool_waiting", json={"token": token})
	assert waiting.json() == {"waiting": True}
	await asked.http.post(run, json={"message": "which one?"})
	entries = await asked.ended()
	assert results(entries) == ["wrote"]
	said = [row["content"] for row in entries if row["type"] == "user_message"]
	assert said[1:] == ["news", "which one?"]
	assert asked.over == [token]


def test_a_short_value_is_hidden_as_a_whole_word_and_ordinary_output_stays(places):
	async def keep():
		values.keep({"PIN": "4711", "Code": "a-b.c", "Digits": "12", "User": "sample"}, shown=["User"])

	values = PrivateValues()
	asyncio.run(keep())
	assert values.hide("typed 4711, (4711) a-b.c") == f"typed {HIDDEN}, ({HIDDEN}) {HIDDEN}"
	ordinary = "-rw-r--r-- 1 sample sample 14711 Dec 12 /home/sample/x4711y a-bxc"
	assert values.hide(ordinary) == ordinary
	values.clear()
	assert values.hide("4711") == "4711"


async def test_a_restart_that_waits_ends_the_wait_once_nothing_else_runs(tmp_path, monkeypatch):
	asked = Asked(tmp_path, monkeypatch, on_restart="restarts")
	token = await asked.start(["flow", ["ask_private", {}]], ["say", "later"])

	async def restart():
		await asked.http.get("/healthz?drain=true&restart=true")
		return client_tools.is_waiting(asked.sid, token)

	assert await restart()  # the user may be answering
	monkeypatch.setattr(client_tools, "_STANDS_SECONDS", 0)
	await asked.http.get("/healthz?drain=true")
	assert client_tools.is_waiting(asked.sid, token)  # only a look
	client_tools.end_waits_for_restart({asked.sid, "another at work"})
	assert client_tools.is_waiting(asked.sid, token)
	assert not await restart()
	assert results(await asked.ended()) == ["restarts"]
	assert asked.whys == ["restart"]
	assert not (await asked.http.get("/healthz?drain=true")).json()["running"]


async def test_a_stop_ends_the_wait(tmp_path, monkeypatch, places):
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(["flow", ["ask_private", {}]])
	await asked.http.post(f"/sessions/{asked.sid}/abort")
	await asked.ended()
	await asyncio.sleep(0)
	assert asked.over == [token]
	assert not await asked.give(token, a="late one")
	assert list(places.iterdir()) == []


def test_everything_goes_with_the_run_and_what_a_dead_server_left_at_the_next_start(tmp_path, places):
	values = PrivateValues()
	Path(values.make(), "out").write_text(VALUE)  # what the command that waited wrote there
	handles = values.keep({"PIN": "4711", "Pass word": SHORT, "Pass-word": "other one"})
	assert len(set(handles.values())) == 3
	assert not Path(values.place, "values").exists()
	# Simulate an old daemon leaving the former private files at an upgrade.
	old = Path(values.place, "values", "answer")
	old.mkdir(parents=True)
	(old / "pin").write_text("4711")
	(old / "word").write_text(SHORT)
	assert stat.S_IMODE(os.stat(values.place).st_mode) == 0o700
	(kept := tmp_path / "engine [1]" / "tasks").mkdir(parents=True)
	(kept / "a.output").write_bytes(f"it was {SHORT}, 4711\n".encode() + b"\xff")
	values.written_in(str(tmp_path / "engine [[]1]" / "tasks"))
	dead = Path(values.place).rename(places / "flow-private-999999999-x")
	(theirs := places / f"flow-private-{os.getppid()}-x").mkdir()

	private.clear_left()
	assert not dead.exists() and theirs.exists()
	assert (kept / "a.output").read_bytes() == f"it was {HIDDEN}, {HIDDEN}\n".encode() + b"\xff"


def test_only_the_runs_own_text_files_are_cleaned(tmp_path):
	(tasks := tmp_path / "project" / "session" / "tasks").mkdir(parents=True)
	(theirs := tmp_path / "theirs").mkdir()
	(theirs / "a.txt").write_text(VALUE)
	(theirs / "b.txt").write_text(VALUE)
	(tasks / "linked").symlink_to(theirs)
	(tasks / "linked.txt").symlink_to(theirs / "a.txt")
	(tasks / "same.txt").hardlink_to(theirs / "b.txt")
	(tasks / "binary").write_bytes(b"\0" + VALUE.encode())
	os.mkfifo(tasks / "pipe")  # reading it would wait for good
	(tasks / "own.output").write_text(VALUE)
	(tasks.parent / "scratchpad").mkdir()
	(tasks.parent / "scratchpad" / "a.txt").write_text(VALUE)
	(tmp_path / "project" / "other").symlink_to(tmp_path / "elsewhere")
	(tmp_path / "elsewhere" / "tasks").mkdir(parents=True)
	(tmp_path / "elsewhere" / "tasks" / "a.output").write_text(VALUE)
	values = PrivateValues()
	values.keep({"address": VALUE})
	values.written_in(str(tmp_path / "project" / "*" / "tasks"))
	values.clear()
	assert (tasks / "own.output").read_text() == HIDDEN
	assert (tasks / "binary").read_bytes() == b"\0" + VALUE.encode()
	for file in (
		"theirs/a.txt",
		"theirs/b.txt",
		"elsewhere/tasks/a.output",
		"project/session/scratchpad/a.txt",
	):
		assert (tmp_path / file).read_text() == VALUE, file


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads and writes everything")
async def test_what_cannot_be_cleaned_holds_up_neither_the_runs_end_nor_a_start(
	tmp_path, monkeypatch, places, caplog
):
	(tasks := tmp_path / "session" / "tasks").mkdir(parents=True)
	for name, mode in (("a", 0o400), ("b", 0o000), ("c", 0o600)):
		(tasks / name).write_text(VALUE)
		(tasks / name).chmod(mode)
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(["flow", ["ask_private", {}]], ["say", "done"])
	values = asked.app_store.get(asked.sid).private
	values.written_in(str(tasks))
	assert await asked.give(token, address=VALUE)
	assert (await asked.ended())[-1]["type"] == "run_ended"
	assert (tasks / "a").read_text() == VALUE and (tasks / "c").read_text() == HIDDEN
	assert caplog.text.count("not cleaned of private values") == 2 and CODE not in caplog.text
	assert not values and list(places.iterdir()) == []

	(tasks / "c").write_text(VALUE)
	for name, what in (("x", VALUE.encode()), ("y", b"\xff"), ("z", b"unreadable")):
		(held := places / f"flow-private-99999999{ord(name)}-{name}" / "values" / "1").mkdir(parents=True)
		(held / "address").write_bytes(what)
		(held / "address").chmod(0o000 if name == "z" else 0o600)
		(held.parents[1] / "written").write_text(str(tasks))
	app = create_app(asked.app_store)
	async with app.router.lifespan_context(app):
		assert (tasks / "c").read_text() == HIDDEN
		assert list(places.iterdir()) == []


def test_a_value_is_hidden_as_tools_print_it():
	value = """Pa"ss\\w0rd 'made'&up!é"""
	values = PrivateValues()
	values.keep({"Password": value})
	try:
		for shown in (
			json.dumps(value),
			json.dumps(value, ensure_ascii=False),
			urlencode({"p": value}),
			quote(value),
			shlex.quote(value),
			subprocess.run(["bash", "-xc", 'true "$1"', "x", value], capture_output=True, text=True).stderr,
		):
			assert "ss" not in values.hide(shown) and HIDDEN in values.hide(shown), shown
	finally:
		values.clear()


@pytest.fixture
async def broker():
	values = PrivateValues()
	yield values, await values.serve()
	values.clear()


async def helper(env, *args):
	return await asyncio.create_subprocess_exec(
		sys.executable,
		"-I",
		env["FLOW_PRIVATE_HELPER"],
		*args,
		env={**os.environ, **env},
		stdout=-1,
		stderr=-1,
	)


async def run(env, *args):
	proc = await helper(env, *args)
	out, err = await asyncio.wait_for(proc.communicate(), 5)
	assert VALUE.encode() not in out + err
	return proc.returncode, out, err


async def test_handles_work_again_in_this_chat_until_turn_end():
	one, other = PrivateValues(), PrivateValues()
	try:
		env = await one.serve()
		seen = []
		h = one.keep(dict.fromkeys("abcd", VALUE), notify=seen.append)
		flags = ["--stdin", h["a"], "--env", "WORD=" + h["b"]]
		flags += ["--file", "CONFIG=" + h["c"], "--arg", "CODE=" + h["d"]]
		code = """
import os, sys
assert 'FLOW_PRIVATE' not in os.environ
v = sys.stdin.read()
assert v == os.environ['WORD'] == open(os.environ['CONFIG']).read() == open(os.environ['CONFIG']).read()
assert sys.argv[1] == 'code='+v
print(v, file=sys.stderr)
sys.exit(7)
"""
		command = [*flags, "--", sys.executable, "-c", code, "code=@CODE@"]
		assert (await run(await other.serve(), *command))[0] == 2
		assert await run(env, *command) == (7, b"", (HIDDEN + "\n").encode())
		assert seen == ["helper"]
		assert (await run(env, *command))[0] == 7
		one.clear()
		await one.serve()
		assert (await run(env, *command))[0] != 0
	finally:
		one.clear()
		other.clear()


def test_base64_and_json_forms():
	value = 'made-up+"\\é例' * 11
	values = PrivateValues()
	try:
		values.keep({"secret": value})
		for encode in (base64.b64encode, base64.urlsafe_b64encode):
			for width in (64, 76, 1000):
				text = encode(value.encode()).decode()
				for sep in ("\n", "\r\n"):
					encoded = sep.join(text[i : i + width] for i in range(0, len(text), width))
					assert values.hide(encoded) == values.hide(encoded.rstrip("=")) == HIDDEN
		assert values.hide(json.dumps(value)) == json.dumps(HIDDEN)
	finally:
		values.clear()


async def test_stop_after_delivery_closes_the_broker_and_kills_the_child(tmp_path, monkeypatch):
	asked = Asked(tmp_path, monkeypatch)
	token = await asked.start(
		["flow", ["ask_private", {}]],
		["sh", HELPER + " --stdin {handle} -- sh -c 'echo $$ > child; cat; sleep 30'"],
	)
	assert await asked.give(token, secret=VALUE)
	values = asked.app_store.get(asked.sid).private
	broker = Path(values.place, "broker")
	child = asked.work / "child"
	async with asyncio.timeout(5):
		while not child.exists():
			await asyncio.sleep(0.02)
	assert broker.exists()
	await asked.http.post(f"/sessions/{asked.sid}/abort")
	entries = await asked.ended()
	assert not broker.exists() and not values and VALUE not in str(entries)
	pid = int(child.read_text())
	async with asyncio.timeout(5):
		while Path(f"/proc/{pid}/stat").exists() and Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z":
			await asyncio.sleep(0.02)


async def test_visible_names_never_trigger_a_warning(broker):
	v, env = broker
	notices, user = [], "ordinary-user"
	h = v.keep({"account": user, "pin": "4711"}, ["account"], notify=notices.append)
	assert v.hide(user) == user
	assert await run(env, "--stdin", h["account"], "--", "cat") == (0, user.encode(), b"")
	assert not notices


async def test_prompt_after_password_bad_handle_and_second_send(broker):
	v, env = broker
	h = v.keep({"a": VALUE, "b": SHORT})
	cmd = 'echo ready; read a; echo "$a"; echo code; read b; echo "$b"'
	login = await helper(env, "--wait", "login", "--", "sh", "-c", cmd)
	try:
		async with asyncio.timeout(5):
			assert await login.stdout.readline() == b"ready\n"
			for handle, ok in (("unknown", False), (h["a"], True), (h["b"], True)):
				status, _, _ = await run(env, "--send", "login", handle)
				assert (status == 0) == ok
				if ok:
					assert await login.stdout.readline() == b"[private value]\n"
				if handle == h["a"]:
					assert await login.stdout.readline() == b"code\n"
			assert await login.wait() == 0
	finally:
		if login.returncode is None:
			login.kill()
			await login.wait()


async def test_stream_separate_pipes_until_direct_child_exits(broker):
	v, env = broker
	h = v.keep({"a": VALUE})["a"]
	cmd = """import os,sys,time,subprocess
s=os.environ["PW"]
print("x"*1100000)
print("ready",flush=True)
sys.stderr.write(s[:12]);sys.stderr.flush()
time.sleep(.3)
sys.stderr.write(s[12:])
subprocess.Popen(["sleep","3"])
"""
	async with asyncio.timeout(2.5):
		proc = await helper(env, "--env", "PW=" + h, "--", sys.executable, "-c", cmd)
		assert await proc.stdout.readexactly(1100007) == b"x" * 1100000 + b"\nready\n"
		assert proc.returncode is None
		assert await proc.communicate() == (b"", HIDDEN.encode())
		assert proc.returncode == 0


async def test_descriptor_survives_a_grandchild_and_ssh_keygen(tmp_path, broker):
	v, env = broker
	key = tmp_path / "invented"
	subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
	h = v.keep({"key": key.read_text()})["key"]
	cmd = 'import subprocess,os; subprocess.run(["ssh-keygen","-y","-f",os.environ["KEY"]],check=True)'
	got = await run(env, "--file", "KEY=" + h, "--", sys.executable, "-c", cmd)
	assert got == (0, key.with_suffix(".pub").read_bytes(), b"")


async def test_typos_before_handle_lookup(broker):
	_, env = broker
	for bad, reason in (
		(["--env", "bad-name=unknown", "--", "true"], b"name"),
		(["--stdin", "unknown", "--", "missing-program-for-test"], b"command"),
	):
		code, _, err = await run(env, *bad)
		assert code and reason in err.lower() and b"unknown handle" not in err.lower()


@pytest.mark.parametrize("delay", ["reader", "broker"])
async def test_slow_reader_or_broker_does_not_cut_off_output(delay, monkeypatch):
	v = PrivateValues()
	original = v._exchange

	async def slow(reader, writer):
		await asyncio.sleep(0.25)
		await original(reader, writer)

	if delay == "broker":
		monkeypatch.setattr(v, "_exchange", slow)
	try:
		h = v.keep({"hidden": VALUE})["hidden"]
		cmd = (
			["head", "-c", "200000", "/dev/zero"]
			if delay == "reader"
			else ["sh", "-c", "(sleep .08; head -c 100 /dev/zero) &"]
		)
		proc = await helper(await v.serve(), "--stdin", h, "--", *cmd)
		if delay == "reader":
			data = bytearray()
			while chunk := await proc.stdout.read(20000):
				data.extend(chunk)
				await asyncio.sleep(0.15)
			assert data == bytes(200000)
		else:
			assert await proc.stdout.read() == bytes(100)
		assert await proc.stderr.read() == b""
		assert await proc.wait() == 0
	finally:
		v.clear()


async def test_quiet_login_follows_termination_and_broker_cleanup(broker):
	v, env = broker
	path = Path(v.place, "wait-login")
	for stop in ("term", "clear"):
		proc = await helper(env, "--wait", "login", "--", "sh", "-c", "echo $$; exec sleep 15")
		pid = int(await proc.stdout.readline())
		try:
			if stop == "term":
				proc.terminate()
			else:
				v.clear()
			await asyncio.wait_for(proc.wait(), 2)
			assert not path.exists()
			assert not Path(f"/proc/{pid}").exists()
		finally:
			if proc.returncode is None:
				proc.kill()
				await proc.wait()
			if Path(f"/proc/{pid}").exists():
				os.kill(pid, 15)


async def test_stale_login_socket_is_replaced(broker):
	import socket

	v, env = broker
	with socket.socket(socket.AF_UNIX) as sock:
		sock.bind(str(Path(v.place, "wait-login")))
	assert await run(env, "--wait", "login", "--", "true") == (0, b"", b"")


def test_a_complete_short_secret_can_still_be_part_of_a_longer_one():
	v = PrivateValues()
	try:
		v.keep({"a": "hunter2", "b": "hunter2-Longer-Secret99"})
		shown = tail = ""
		for part in ("prompt: hunter2", "-Longer", "-Secret99\n"):
			out, tail = v._release(tail + part, True)
			shown += out
		assert shown == "prompt: " + HIDDEN + "\n" and not tail
		v.keep({"overlap": "ter2-from-elsewhere"})
		assert v._release("prompt: hunter2-f", True) == ("prompt: ", "hunter2-f")
	finally:
		v.clear()
