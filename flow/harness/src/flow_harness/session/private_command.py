"""One child. No value in our arguments or on disk. Run with python3 -I."""

import argparse
import codecs
import contextlib
import errno
import fcntl
import json
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ["FLOW_PRIVATE"])


def exchange(**request):
	with socket.socket(socket.AF_UNIX) as sock:
		sock.connect(str(ROOT / "broker"))
		sock.sendall(json.dumps(request).encode() + b"\n")
		return json.load(sock.makefile("rb"))


def endpoint(name):
	if not re.fullmatch(r"[a-zA-Z0-9_-]{1,20}", name):
		sys.exit("Choose a login name of 1 to 20 letters, digits, dashes or underscores.")
	return str(ROOT / ("wait-" + name))


def pump(proc, listener, data):
	"""Keep the login open for further prompts. A descendant may inherit a pipe."""
	streams = {proc.stdout: sys.stdout, proc.stderr: sys.stderr}
	decode = {pipe: codecs.getincrementaldecoder("utf8")("replace") for pipe in streams}
	tail = dict.fromkeys(streams, "")
	waited = 0.0
	while streams or proc.poll() is None:
		if not (ROOT / "broker").exists():
			raise FileNotFoundError
		ended = proc.poll() is not None
		if not data and not listener:
			proc.stdin.close()
		before = time.monotonic()
		readable, writable, _ = select.select(
			[*streams, *([listener] if listener else [])], [proc.stdin] if data else [], [], 0.05
		)
		if ended:
			# Only charge time waiting for pipes, never filtering or writing to a slow reader.
			waited += time.monotonic() - before
			if waited >= 0.2 and not readable:
				break
		if writable:
			try:
				data = data[os.write(proc.stdin.fileno(), data[:4096]) :]
			except BrokenPipeError:
				proc.stdin.close()
				data = b""
		for pipe in readable:
			if pipe == listener:
				with listener.accept()[0] as conn:
					conn.settimeout(2)
					handle = conn.makefile("rb").readline(128).decode().strip()
					if not handle:  # another helper probing for a stale socket
						continue
					values = exchange(handles=[handle])
					if values is None:
						conn.sendall(b"Unknown handle for this chat and turn.")
					elif proc.stdin.closed:
						conn.sendall(b"The command closed its input.")
					else:
						data += (values[handle] + "\n").encode()
						conn.sendall(b"ok")
				continue
			raw = os.read(pipe.fileno(), 65536)
			if raw and waited >= 0.2:
				sys.exit("Output continued after the command ended and was cut short.")
			text = tail[pipe] + decode[pipe].decode(raw, final=not raw)
			public, tail[pipe] = exchange(output=text, more=bool(raw))
			streams[pipe].write(public)
			streams[pipe].flush()
			if not raw:
				del streams[pipe]
	for pipe, stream in streams.items():
		stream.write(exchange(output=tail[pipe] + decode[pipe].decode(b"", final=True), more=False)[0])
	return proc.returncode


def main():
	if sys.argv[1:] == ["--check"]:
		try:
			event = json.load(sys.stdin)
			if exchange(check=event["tool_response"]) is True:
				return 0
		except Exception:
			pass
		print(json.dumps({"decision": "block", "reason": "Output withheld to protect private input."}))
		return 0
	parser = argparse.ArgumentParser()
	for flag in ("env", "file", "arg"):
		parser.add_argument("--" + flag, action="append", default=[])
	parser.add_argument("--stdin")
	parser.add_argument("--wait")
	parser.add_argument("--send", nargs=2)
	parser.add_argument("command", nargs=argparse.REMAINDER)
	args = parser.parse_args()
	if args.send:
		if args.command or args.wait or args.stdin or args.env or args.file or args.arg:
			parser.error("--send takes just a login name and handle.")
		with socket.socket(socket.AF_UNIX) as sock:
			try:
				sock.connect(endpoint(args.send[0]))
			except (FileNotFoundError, ConnectionRefusedError):
				parser.error("No active login by that name.")
			sock.sendall(args.send[1].encode() + b"\n")
			reply = sock.recv(256)
			if reply != b"ok":
				parser.error(reply.decode() or "The login ended before taking the input.")
		return 0
	command = args.command[1:] if args.command[:1] == ["--"] else args.command
	if not command or not shutil.which(command[0]):
		parser.error("Give a command that can run here.")
	bindings = []
	for mode in ("env", "file", "arg"):
		for entry in getattr(args, mode):
			name, _, handle = entry.partition("=")
			if not handle or not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", name):
				parser.error(f"--{mode} needs a valid name and handle in NAME=HANDLE.")
			if mode == "arg" and not any(f"@{name}@" in a for a in command[1:]):
				parser.error(f"Missing @{name}@ in the arguments.")
			bindings.append((mode, name, handle))
	handles = [handle for _, _, handle in bindings] + ([args.stdin] if args.stdin else [])
	if bool(args.wait) == bool(handles):
		parser.error("Choose --wait or give one or more inputs.")
	env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_PRIVATE")}
	with contextlib.ExitStack() as stack:
		listener = None
		if args.wait:
			listener = stack.enter_context(socket.socket(socket.AF_UNIX))
			path = endpoint(args.wait)
			with socket.socket(socket.AF_UNIX) as probe:
				if probe.connect_ex(path) == errno.ECONNREFUSED:
					Path(path).unlink(missing_ok=True)
			listener.bind(path)
			stack.callback(Path(path).unlink, missing_ok=True)
			listener.listen()
		values = exchange(handles=handles)
		if values is None:
			parser.error("Unknown handle for this chat and turn.")
		data = values[args.stdin].encode() if args.stdin else b""
		for mode, name, handle in bindings:
			value = values[handle]
			if mode == "env":
				env[name] = value
			elif mode == "file":
				fd = os.memfd_create("private", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
				stack.callback(os.close, fd)
				os.write(fd, value.encode())
				os.lseek(fd, 0, 0)
				os.fchmod(fd, 0o400)
				fcntl.fcntl(
					fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
				)
				env[name] = f"/proc/{os.getpid()}/fd/{fd}"
			else:
				command[1:] = [arg.replace(f"@{name}@", value) for arg in command[1:]]
		try:
			proc = subprocess.Popen(command, env=env, stdin=-1, stdout=-1, stderr=-1)
		except OSError as error:
			parser.error(f"Cannot start the command. {error.strerror}")
		try:
			return pump(proc, listener, data)
		finally:
			if proc.poll() is None:
				proc.kill()
				proc.wait()


if __name__ == "__main__":
	try:
		signal.signal(signal.SIGTERM, lambda sig, _: sys.exit(128 + sig))
		sys.exit(main())
	except (FileNotFoundError, ConnectionRefusedError):
		sys.exit("The private turn ended. Input or output was withheld.")
	except OSError as error:
		sys.exit(f"Private command failed. {error.strerror or error}")
	except (ValueError, KeyError):
		sys.exit("Private input or output withheld because the helper could not verify it.")
