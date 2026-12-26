#!/usr/bin/env python3
"""Stands in for the `claude` binary: speaks its stream-json protocol, and does what the message
tells it to. A message is a JSON list of steps; any other text is answered with `heard: <text>`.

  ["say", text]                  one streamed reply
  ["use", [name, input, result, structured]...]   one reply calling built-in tools
  ["flow", [name, input]...]     one reply calling the session's own tools over MCP
  ["read_steering"]              wait for another message and take it into this turn
  ["agent", task, report]        a sub-agent that reads one file
  ["compact"]  ["error", kind, text]  ["sleep", seconds]  ["leave_child"]  ["die"]
  ["limits", info]               a rate_limit_event with that rate_limit_info
  ["launch", task]               a sub-agent in the background
  ["shell"]                      a command moved to the background
  ["settle", report, status]     the oldest background task ends (and says `report`)
  ["wake", words]                a message to the last sub-agent that ended
  ["turn_ends"]  ["turn"]        the turn is over; Claude Code starts another by itself
  ["end_only"]                   the turn is over, and a further one is already due
  ["fails", kind, text]          the turn ends in an API error, and the process stays
  ["on_go", how]                 once a file `go` exists: `idle`, `leave` (exit), or nothing
  ["quiet"]                      nothing more comes
  ["sh", command]                really runs it; `{handle}` is the handle the last Flow tool answered with
  ["sh_leaves", command]         really starts it, and leaves it going

It keeps its sessions in `sessions.json` and what it was told in `record.jsonl`, in its cwd.
"""

import json
import os
import shlex
import subprocess
import sys
import time
import uuid

args = sys.argv[1:]


def option(name):
	return args[args.index(name) + 1] if name in args else None


def note(**what):
	with open("record.jsonl", "a") as file:
		file.write(json.dumps(what) + "\n")


sessions = json.load(open("sessions.json")) if os.path.exists("sessions.json") else {}
session = option("--resume") or str(uuid.uuid4())
note(args=args, pid=os.getpid(), env=sorted(os.environ))


def put(message, **more):
	print(json.dumps({**message, "session_id": session, "uuid": str(uuid.uuid4()), **more}), flush=True)


def stream(event):
	put({"type": "stream_event", "event": event, "parent_tool_use_id": None})


def reply(*blocks, stop="end_turn"):
	"""One message, streamed: each block's line comes before the message ends."""
	message_id = f"msg_{uuid.uuid4().hex[:8]}"
	base = {"id": message_id, "model": "claude-fake", "role": "assistant"}
	usage = {"input_tokens": 2, "cache_read_input_tokens": 90, "cache_creation_input_tokens": 8}
	stream({"type": "message_start", "message": {**base, "content": [], "usage": usage}})
	for index, block in enumerate(blocks):
		start = {**block, "text": ""} if block["type"] == "text" else {**block, "input": {}}
		stream({"type": "content_block_start", "index": index, "content_block": start})
		if block["type"] == "text":
			for word in block["text"].split(" "):
				delta = {"type": "text_delta", "text": word + " "}
				stream({"type": "content_block_delta", "index": index, "delta": delta})
		put({"type": "assistant", "message": {**base, "content": [block]}, "parent_tool_use_id": None})
		yield block
	stream({"type": "message_delta", "delta": {"stop_reason": stop}, "usage": {"output_tokens": 5}})
	stream({"type": "message_stop"})


def text(value):
	return {"type": "text", "text": value}


def call(name, arguments):
	return {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:8]}", "name": name, "input": arguments}


def result(block, content, structured=None, parent=None, is_error=False):
	found = {"type": "tool_result", "tool_use_id": block["id"], "content": content, "is_error": is_error}
	put(
		{"type": "user", "message": {"role": "user", "content": [found]}, "parent_tool_use_id": parent},
		tool_use_result=structured,
	)


answered = ""  # what the last of the session's own tools said
queue = []
background = []  # what is going: (task id, call id of its sub-agent, call id it answers)
ended = []  # sub-agents that ended


def system(subtype, **more):
	put({"type": "system", "subtype": subtype, **more})


def start_task(task, kind, prompt=""):
	background.append(task)
	open("unfinished", "w").close()
	system("background_tasks_changed", tasks=[{"task_id": one[0]} for one in background])
	system(
		"task_started",
		task_id=task[0],
		tool_use_id=task[2],
		task_type=kind,
		is_backgrounded=True,
		prompt=prompt,
	)


def turn_ends():
	end()
	if not any(child for _, child, _ in background):
		system("session_state_changed", state="idle")


def receive():
	line = sys.stdin.readline()
	if not line:
		sys.exit(0)
	return json.loads(line)


def ask(request):
	"""A control request to the engine; messages that come meanwhile are queued."""
	request_id = uuid.uuid4().hex
	put({"type": "control_request", "request_id": request_id, "request": request})
	while True:
		message = receive()
		if message["type"] == "control_response" and message["response"]["request_id"] == request_id:
			return message["response"]["response"]
		take(message)


def mcp(method, **params):
	body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
	answer = ask({"subtype": "mcp_message", "server_name": "flow", "message": body})
	return answer["mcp_response"]["result"]


def take(message):
	if message["type"] == "user":
		queue.append(message)
	elif message["type"] == "control_request" and message["request"]["subtype"] == "interrupt":
		note(interrupted=True)
		end("error_during_execution")
		sys.exit(1)


def replay(message):
	put({"type": "user", "message": message["message"], "isReplay": True}, uuid=message["uuid"])


def end(subtype="success", **more):
	sessions[session] = sessions.get(session, 0) + 0.5
	json.dump(sessions, open("sessions.json", "w"))
	spent = {"claude-fake": {"contextWindow": 1000}}
	put(
		{
			"type": "result",
			"subtype": subtype,
			"total_cost_usd": sessions[session],
			"modelUsage": spent,
			**more,
		}
	)


def step(kind, *rest):
	"""One step; True when the turn ends here."""
	global answered
	if kind == "say":
		list(reply(text(rest[0])))
	elif kind == "use":
		blocks = [call(name, arguments) for name, arguments, *_ in rest]
		# results come while the reply is still being streamed, as from the real one
		for block, (_, _, content, *structured) in zip(reply(*blocks, stop="tool_use"), rest, strict=False):
			result(block, content, *structured)
	elif kind == "flow":
		blocks = [call(f"mcp__flow__{name}", arguments) for name, arguments in rest]
		list(reply(*blocks, stop="tool_use"))
		stopped = False
		for block, (name, arguments) in zip(blocks, rest, strict=True):
			told = mcp(
				"tools/call", name=name, arguments=arguments, _meta={"claudecode/toolUseId": block["id"]}
			)
			note(told=told)
			answered = told["content"][0]["text"]
			result(block, told["content"])
			hook = ask({"subtype": "hook_callback", "callback_id": "settled", "input": {}})
			stopped = stopped or hook.get("continue") is False
		return stopped
	elif kind in ("sh", "sh_leaves"):
		command = rest[0].replace("{handle}", answered.rpartition(": ")[2])
		shell = call("Bash", {"command": command})
		list(reply(shell, stop="tool_use"))
		if kind == "sh_leaves":
			note(left=subprocess.Popen(["sh", "-c", command]).pid)
			result(shell, "started")
			return False
		wrapped = [
			os.environ.get("CLAUDE_CODE_SHELL_PREFIX") or "sh",
			*([] if "CLAUDE_CODE_SHELL_PREFIX" in os.environ else ["-c"]),
		]
		whole = f"eval {shlex.quote(command)} < /dev/null && pwd -P >| /dev/null"
		done = subprocess.run([*wrapped, whole], capture_output=True, text=True)
		if done.returncode:  # shown as it is: no hook may change it
			note(read={"stdout": done.stdout, "stderr": done.stderr})
			result(shell, f"Exit code {done.returncode}\n{done.stdout}")
			return False
		shown = {"stdout": done.stdout, "stderr": done.stderr}
		if any("private" in one["hookCallbackIds"] for one in hello["request"]["hooks"]["PostToolUse"]):
			said = ask(
				{"subtype": "hook_callback", "callback_id": "private", "input": {"tool_response": shown}}
			)
			shown = said.get("hookSpecificOutput", {}).get("updatedToolOutput", shown)
		note(read=shown)
		result(shell, shown["stdout"], shown)
	elif kind == "read_steering":
		while not queue:
			take(receive())
		message = queue.pop(0)
		note(steered=message["message"]["content"])
		replay(message)
	elif kind == "agent":
		agent = call("Agent", {"description": "look", "prompt": rest[0], "subagent_type": "Explore"})
		list(reply(agent, stop="tool_use"))
		parent = agent["id"]
		task = {"role": "user", "content": [text(rest[0])]}
		put({"type": "user", "message": task, "parent_tool_use_id": parent})
		read = call("Read", {"file_path": "/a.txt"})
		inner = {"id": "msg_child", "model": "claude-fake", "usage": {"input_tokens": 1, "output_tokens": 1}}
		# a sub-agent's message comes a line for each of its blocks, each with the usage of all of it
		thought = {"type": "thinking", "thinking": "", "signature": "x"}
		for block in (thought, read):
			put({"type": "assistant", "message": {**inner, "content": [block]}, "parent_tool_use_id": parent})
		result(read, "1\tone", parent=parent)
		last = {**inner, "id": "msg_child_2", "content": [text(rest[1])]}
		put({"type": "assistant", "message": last, "parent_tool_use_id": parent})
		result(agent, [text(f"[note] {rest[1]}")], {"content": [text(rest[1])]})
	elif kind == "launch":
		agent = call("Agent", {"description": "look", "prompt": rest[0], "subagent_type": "Explore"})
		list(reply(agent, stop="tool_use"))
		start_task((task := f"a{agent['id']}", agent["id"], agent["id"]), "local_agent", rest[0])
		launched = [text("Async agent launched successfully. (internal metadata)")]
		result(agent, launched, {"isAsync": True, "status": "async_launched", "agentId": task})
	elif kind == "shell":
		shell = call("Bash", {"command": "make"})
		list(reply(shell, stop="tool_use"))
		start_task(("b1", None, shell["id"]), "local_bash")
		result(shell, "Command running in background with ID: b1.", {"backgroundTaskId": "b1"})
	elif kind == "settle":
		task, child, answers = background.pop(0)
		if not background:
			os.unlink("unfinished")
		status = rest[1] if len(rest) > 1 else "completed"
		if child:
			ended.append((task, child))
			read = call("Read", {"file_path": "/a.txt"})
			inner = {
				"id": "msg_child",
				"model": "claude-fake",
				"usage": {"input_tokens": 1, "output_tokens": 1},
			}
			said = read if status == "stopped" else text(rest[0])
			line = {"type": "assistant", "message": {**inner, "content": [said]}, "parent_tool_use_id": child}
			put(line, agent_id=task)
		summary = rest[0] if rest else ""
		system("task_notification", task_id=task, tool_use_id=answers, status=status, summary=summary)
		system("background_tasks_changed", tasks=[{"task_id": one[0]} for one in background])
		if child and status == "stopped":
			result(read, "[Tool call not completed]", parent=child)
			cut = {"role": "user", "content": [text("[Request interrupted by user for tool use]")]}
			put({"type": "user", "message": cut, "parent_tool_use_id": child})
	elif kind == "wake":
		task, child = ended[-1]
		message = call("SendMessage", {"to": task, "message": rest[0]})
		list(reply(message, stop="tool_use"))
		start_task((task, child, message["id"]), "local_agent", rest[0])
		result(message, "Resuming agent", {"success": True})
	elif kind == "turn_ends":
		turn_ends()
	elif kind == "end_only":  # a further turn is coming: no `idle` yet
		end(*rest)
	elif kind == "fails":
		words = {"id": "x", "model": "<synthetic>", "content": [text(rest[1])]}
		put({"type": "assistant", "message": words, "parent_tool_use_id": None, "error": rest[0]})
		end(is_error=True)
	elif kind == "on_go":
		while not os.path.exists("go"):
			time.sleep(0.01)
		if rest[0] == "leave":
			sys.exit(0)
		if rest[0] == "idle":
			system("session_state_changed", state="idle")
	elif kind == "turn":
		system("init")
	elif kind == "quiet":
		while True:
			take(receive())
	elif kind == "compact":
		put({"type": "system", "subtype": "status", "status": "compacting"})
		put({"type": "system", "subtype": "status", "status": None, "compact_result": "success"})
		put({"type": "system", "subtype": "compact_boundary", "compact_metadata": {"trigger": "auto"}})
		put({"type": "user", "message": {"role": "user", "content": "Words to the model.\nSummary:\nso far"}})
	elif kind == "limits":
		put({"type": "rate_limit_event", "rate_limit_info": rest[0]})
	elif kind == "error":
		words = {"id": "x", "model": "<synthetic>", "content": [text(rest[1])]}
		put({"type": "assistant", "message": words, "parent_tool_use_id": None, "error": rest[0]})
		end(is_error=True)
		sys.exit(1)
	elif kind == "sleep":
		subprocess.Popen(["sleep", str(rest[0])], start_new_session=True)
		list(reply(call("Bash", {"command": "sleep"}), stop="tool_use"))
		while True:
			take(receive())
	elif kind == "die":
		sys.stderr.write("out of memory\n")
		sys.exit(3)
	return False


if option("--resume") and option("--resume") not in sessions:
	put(
		{
			"type": "result",
			"subtype": "error_during_execution",
			"is_error": True,
			"errors": ["No conversation"],
		},
		startup_failure_reason="resume_target_not_found",
	)
	sys.exit(1)
if "--fork-session" in args:
	session = str(uuid.uuid4())
	sessions[session] = sessions[option("--resume")]

hello = receive()
note(initialize=hello["request"])
put({"type": "control_response", "response": {"subtype": "success", "request_id": hello["request_id"]}})
listed = mcp("tools/list")["tools"]
note(tools=[tool["name"] for tool in listed])
note(always=[tool["name"] for tool in listed if tool.get("_meta", {}).get("anthropic/alwaysLoad")])
if option("--resume") and os.path.exists("unfinished"):
	os.unlink("unfinished")
	system("task_notification", task_id="a0", status="stopped", summary="")
	system("init")
	end(origin={"kind": "task-notification"}, result="", num_turns=0)
while True:
	while not queue:
		take(receive())
	message = queue.pop(0)
	content = message["message"]["content"]
	note(user=content)
	replay(message)
	if content == "/compact" or str(content).startswith("/compact "):
		step("compact")
		end()
		continue
	try:
		steps = json.loads(content if isinstance(content, str) else content[-1]["text"])
	except (KeyError, ValueError):
		steps = [["say", "heard"]]
	for item in steps:
		if step(*item):
			break
	turn_ends()
	time.sleep(0)
