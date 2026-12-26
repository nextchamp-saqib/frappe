#!/usr/bin/env python3
"""Recorded app-server exchanges, selected by the last input text. Start the real MCP bridge."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

trace = Path("trace")
turn = None
bridge = None


def record(**fields):
	with trace.open("a") as f:
		print(json.dumps(fields), file=f)


def send(**fields):
	print(json.dumps(fields), flush=True)


def event(method, **params):
	send(method=method, params=params)


def item(kind, key, done=True, **fields):
	event("item/completed" if done else "item/started", item=dict(type=kind, id=key, **fields), turnId=turn)


def end(status="completed", error=None):
	event("turn/completed", turn=dict(id=turn, status=status, error=error))


def mcp(method, before_reply=None, **params):
	print(
		json.dumps(dict(jsonrpc="2.0", method=method, id=method, params=params)),
		file=bridge.stdin,
		flush=True,
	)
	if before_reply:
		before_reply()
	return json.loads(bridge.stdout.readline())["result"]


def usage():
	event(
		"thread/tokenUsage/updated",
		turnId=turn,
		tokenUsage=dict(
			last=dict(inputTokens=100, cachedInputTokens=40, cacheWriteInputTokens=7, outputTokens=5),
			modelContextWindow=258400,
		),
	)


def answer():
	event("item/agentMessage/delta", delta="ok")
	item("agentMessage", "a", text="ok")
	usage()
	event(
		"account/rateLimits/updated",
		rateLimits=dict(primary=dict(usedPercent=28, windowDurationMins=10080, resetsAt=12345)),
	)
	end()


def start(params):
	global turn
	turn = "t" + str(params["input"][-1].get("text", "picture"))[:12]
	text = params["input"][-1].get("text", "")
	send(id=req["id"], result={"turn": {"id": turn}})
	if text == "early":
		record(early=True)
		time.sleep(0.25)
		if __import__("select").select([sys.stdin], [], [], 0)[0]:
			record(refused=True)
			return
	event("turn/started", turn=dict(id=turn, status="inProgress"))
	item("userMessage", "u", content=params["input"], clientId=params.get("clientUserMessageId"))
	if text in ("early", "steer"):
		record(waiting=True)
		return
	if text == "headers":
		words = "2 true application/json"
		event("item/reasoning/summaryTextDelta", delta=words)
		item("reasoning", "r", summary=[words])
		fields = dict(server="browser", tool="navigate", arguments={})
		item("mcpToolCall", "web", False, **fields)
		item("mcpToolCall", "web", result={"content": [{"text": words}]}, status="completed", **fields)
		item("mcpToolCall", "denied", False, **fields)
		item("mcpToolCall", "denied", status="failed", error={"message": "denied: 923"}, **fields)
		event("item/agentMessage/delta", delta=words)
		item("agentMessage", "a", text=words)
		end()
		return
	if text == "private-running":
		item("commandExecution", "login", False, command="login")
		fields = dict(server="flow", tool="ask_private", arguments={})
		item("mcpToolCall", "asking", False, **fields)
		result = mcp("tools/call", name="ask_private", arguments={}, _meta={"callId": "asking"})
		record(delivered=result)
		item("mcpToolCall", "asking", result=result, **fields)
		handle = result["content"][0]["text"].split()[-1]
		helper = [sys.executable, "-I", os.environ["FLOW_PRIVATE_HELPER"]]
		out = subprocess.check_output([*helper, "--stdin", handle, "--", "cat"], text=True)
		record(filtered=out)
		word = "toy-peach-431"
		cmd = next(a for a in sys.argv if a.startswith("hooks.PostToolUse"))
		hook = json.JSONDecoder().raw_decode(cmd.split("command=", 1)[1])[0]
		record(
			blocked=json.loads(
				subprocess.check_output(
					hook, shell=True, input=json.dumps({"tool_response": word}), text=True
				)
			)
		)
		answer()
		item("commandExecution", "login", command="login", aggregatedOutput=word, exitCode=0)
		return
	if text == "bounded":
		item("commandExecution", "limit", False, command="echo one")
		item("commandExecution", "limit", command="echo one", exitCode=0, aggregatedOutput="one")
		usage()
		return
	if text == "two":
		for key in ("one", "two"):
			item("commandExecution", key, False, command=key)
		answer()
		item("commandExecution", "one", command="one", exitCode=0, aggregatedOutput="FIRST")
		return
	if "FIRST" in text:
		item("commandExecution", "two", command="two", exitCode=0, aggregatedOutput="SECOND")
	if text == "search":
		item("webSearch", "query", False, query="")
		item("webSearch", "query", query="which plant")
	if text == "overlap":
		item("commandExecution", "exec", False, command="echo hello")
		fields = dict(server="flow", tool="look", arguments={})

		def announce():
			time.sleep(0.1)
			item("mcpToolCall", "c1", False, **fields)

		result = mcp("tools/call", before_reply=announce, name="look", arguments={}, _meta={"callId": "c1"})
		item("mcpToolCall", "c1", result=result, **fields)
		item("commandExecution", "exec", command="echo hello", aggregatedOutput="hello", exitCode=0)
	if text == "probe":
		item("commandExecution", "local", False, command="echo native")
		item("commandExecution", "local", command="echo native", exitCode=0, aggregatedOutput="native")
		fields = dict(server="flow", tool="look", arguments={})
		item("mcpToolCall", "c1", False, **fields)
		result = mcp("tools/call", name="look", arguments={}, _meta={"callId": "c1"})
		item("mcpToolCall", "c1", result=result, **fields)
		record(delivered=True)
		return
	if text in ("look", "save"):
		fields = dict(server="flow", tool=text, arguments={})
		item("mcpToolCall", "c1", False, **fields)
		result = mcp("tools/call", name=text, arguments={}, _meta={"callId": "c1"})
		record(result=result)
		item("mcpToolCall", "c1", result=result, **fields)
		if text == "save":
			return
	if text in ("stop", "background", "kill", "rest"):
		item("commandExecution", "exec", False, command="sleep 60")
		if text == "stop":
			child = subprocess.Popen(
				["sleep", "60"],
				start_new_session=True,
				stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL,
				stdin=subprocess.DEVNULL,
			)
			record(sleeper=child.pid)
			return
		if text == "kill":
			os.kill(os.getpid(), signal.SIGKILL)
		answer()
		if text == "rest":
			return
		time.sleep(0.1)
		item("commandExecution", "exec", command="sleep 60", exitCode=0, aggregatedOutput="BACKDONE")
		return
	if text in ("limit", "unknown", "auth", "busy", "invalid"):
		info = {
			"limit": "usageLimitExceeded",
			"unknown": "modelNotFound",
			"auth": {"httpConnectionFailed": {"httpStatusCode": 401}},
			"busy": {"httpConnectionFailed": {"httpStatusCode": 503}},
			"invalid": "other",
		}[text]
		if text != "invalid" or len(params["input"]) == 1:
			end(
				"failed",
				dict(
					message={
						"unknown": "The model does not exist",
						"invalid": "invalid_encrypted_content",
					}.get(text, text),
					codexErrorInfo=info,
				),
			)
			return
	if text == "edit":
		change = dict(path="file", diff="+word")
		for done in (False, True):
			item("fileChange", "e", done, changes=[change])
	answer()


record(pid=os.getpid(), args=sys.argv[1:])
for line in sys.stdin:
	req = json.loads(line)
	method = req.get("method")
	p = req.get("params", {})
	record(method=method, params=p)
	if method == "initialize":
		if Path("hang").exists():
			continue
		send(id=req["id"], result={})
	elif method == "mcpServerStatus/list":
		if Path("no-status").exists():
			continue
		data = [{"name": "demo", "runtimeStatus": "authenticationRequired"}]
		if not Path("missing-status").exists():
			data.append(
				{
					"name": "browser",
					"runtimeStatus": "failed" if Path("failed-status").exists() else "connected",
				}
			)
		send(id=req["id"], result={"data": data})
	elif method == "skills/list":
		send(id=req["id"], result={"data": [{"skills": [{"path": "/home/demo/SKILL.md", "enabled": True}]}]})
	elif method == "hooks/list":
		command = json.JSONDecoder().raw_decode(sys.argv[-1].split("command=", 1)[1])[0]
		hook = dict(
			key="flag",
			currentHash="sha256:abc",
			source="sessionFlags",
			command=command,
			matcher=".*",
			eventName="preToolUse",
			trustStatus="trusted" if "threadId" in p and not Path("untrusted").exists() else "untrusted",
			enabled=True,
		)
		hook["async"] = False
		hooks = [
			dict(
				hook,
				key="post" if "PostToolUse" in arg else "flag",
				eventName="postToolUse" if "PostToolUse" in arg else "preToolUse",
				command=json.JSONDecoder().raw_decode(arg.split("command=", 1)[1])[0],
			)
			for arg in sys.argv
			if arg.startswith("hooks.")
		]
		if Path("other-hook").exists():
			hooks.append(dict(hook, source="user", command="other-guard"))
		send(id=req["id"], result={"data": [{"hooks": hooks}]})
	elif method == "config/read":
		config = {"mcp_servers": {"personal": {"command": "unused"}}}
		if Path("inherited").exists():
			config[Path("inherited").read_text()] = "custom"
		if Path("notify").exists():
			config["notify"] = ["unused"]
		send(id=req["id"], result={"config": config})
	elif method in ("thread/start", "thread/resume", "thread/fork"):
		if method == "thread/resume" and Path("lost").exists():
			send(id=req["id"], error={"message": "no rollout found for thread id"})
			continue
		if Path("echo-header").exists():
			headers = p["config"]["mcp_servers.browser"]["http_headers"]
			message = "failed with " + " and ".join(headers.values())
			if Path("echo-header").read_text() == "stderr":
				print(message, file=sys.stderr)
				sys.exit(1)
			send(id=req["id"], error={"message": message})
			continue
		srv = p["config"]["mcp_servers.flow"]
		if (
			not srv.get("required")
			or srv.get("omit_tools_from") != ["code_mode", "deferred"]
			or Path("drop").exists()
		):
			event("mcpServer/startupStatus/updated", name="flow", status="failed", error="Tools dropped")
			continue
		if bridge:
			bridge.stdin.close()
			bridge.wait()
		bridge = subprocess.Popen(
			[srv["command"], *srv["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
		)
		assert mcp("initialize", protocolVersion="2025-06-18")["capabilities"] == {"tools": {}}
		record(tools=[t["name"] for t in mcp("tools/list")["tools"]])
		if method == "thread/resume":
			usage()
		send(
			id=req["id"],
			result={"thread": {"id": "fork" if method == "thread/fork" else p.get("threadId", "thread")}},
		)
	elif method == "turn/start":
		if p["input"][0].get("text") == "wake":
			item("commandExecution", "exec", command="sleep 60", exitCode=0, aggregatedOutput="done")
		start(p)
	elif method == "turn/steer":
		assert p["expectedTurnId"] == turn
		send(id=req["id"], result={"turnId": turn})
		item("userMessage", "s", clientId=p["clientUserMessageId"], content=p["input"])
		answer()
	elif method == "turn/interrupt":
		assert p["turnId"] == turn
		send(id=req["id"], result={})
		end("interrupted")
	elif method == "thread/compact/start":
		send(id=req["id"], result={})
		event("turn/started", turn={"id": "compaction"})
		item("contextCompaction", "x", False)
		item("contextCompaction", "x")
		end()
if bridge:
	bridge.stdin.close()
	bridge.wait()
