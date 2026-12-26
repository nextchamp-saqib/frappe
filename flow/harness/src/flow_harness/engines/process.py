"""One engine process: started for a run, spoken to in JSON lines, gone after it."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import signal
import sys
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from pathlib import Path

# Set on the process and so on everything it starts: how a stop finds what left its group.
_MARK = "FLOW_CLAUDE_RUN"
_LINE_LIMIT = 64 * 1024 * 1024  # a message can carry pictures
_STDERR_KEPT = 4000
_CLOSE_SECONDS = 10
_TERM_SECONDS = 0.4


class Process:
	name: str

	def __init__(self, proc: asyncio.subprocess.Process, mark: str) -> None:
		self._proc = proc
		self._mark = mark
		self._stderr = ""
		self._stderr_task = asyncio.create_task(self._keep_stderr())

	@classmethod
	async def start(
		cls,
		args: Sequence[str],
		*,
		cwd: str,
		launcher: Sequence[str] = (),
		env: Mapping[str, str],
		name: str,
	) -> Process:
		mark = uuid.uuid4().hex
		command = [*launcher, *args]
		setpriv = shutil.which("setpriv") if sys.platform == "linux" else None
		if setpriv is not None:  # a daemon that is killed takes its runs with it
			command = [setpriv, "--pdeathsig", "TERM", "--", *command]
		proc = await asyncio.create_subprocess_exec(
			*command,
			cwd=cwd,
			env={**env, _MARK: mark},
			stdin=asyncio.subprocess.PIPE,
			stdout=asyncio.subprocess.PIPE,
			stderr=asyncio.subprocess.PIPE,
			limit=_LINE_LIMIT,
			start_new_session=True,
		)
		process = cls(proc, mark)
		process.name = name
		return process

	@property
	def pid(self) -> int:
		return self._proc.pid

	def send(self, message: dict) -> None:
		assert self._proc.stdin is not None
		if not self._proc.stdin.is_closing():
			self._proc.stdin.write(json.dumps(message).encode() + b"\n")

	async def lines(self) -> AsyncIterator[dict]:
		assert self._proc.stdout is not None
		async for line in self._proc.stdout:
			try:
				message = json.loads(line)
			except ValueError:
				continue  # a launcher may print lines of its own
			if isinstance(message, dict):
				yield message

	async def failure(self) -> str:
		"""What the process said before it ended by itself."""
		code = await self._proc.wait()
		await asyncio.wait([self._stderr_task], timeout=1)
		return self._stderr.strip() or f"{self.name} ended early (exit {code})"

	async def close(self) -> None:
		"""Let a process whose work is done leave by itself."""
		assert self._proc.stdin is not None
		self._proc.stdin.close()
		drain = asyncio.create_task(self._drain())
		try:
			await asyncio.wait_for(self._proc.wait(), _CLOSE_SECONDS)
		except TimeoutError:
			await self.stop()
		finally:
			drain.cancel()
			self._stderr_task.cancel()

	async def stop(self) -> None:
		"""End the process and everything it started, also what moved to a group of its own."""
		with contextlib.suppress(ProcessLookupError):
			self._proc.terminate()
		with contextlib.suppress(TimeoutError):
			await asyncio.wait_for(self._proc.wait(), _TERM_SECONDS)
		for _ in range(20):  # again for what was forked meanwhile
			self.kill()
			await asyncio.sleep(0.02)
			if not _marked(self._mark):
				break
		await self._proc.wait()
		self._stderr_task.cancel()

	def kill(self) -> None:
		for pid in _marked(self._mark):
			with contextlib.suppress(ProcessLookupError, PermissionError):
				os.kill(pid, signal.SIGKILL)
		with contextlib.suppress(ProcessLookupError, PermissionError):
			os.killpg(self._proc.pid, signal.SIGKILL)

	async def _drain(self) -> None:
		async for _ in self.lines():
			pass

	async def _keep_stderr(self) -> None:
		assert self._proc.stderr is not None
		while chunk := await self._proc.stderr.read(4096):
			self._stderr = (self._stderr + chunk.decode("utf-8", "replace"))[-_STDERR_KEPT:]


def _marked(mark: str) -> list[int]:
	"""Processes that carry a run's mark in their environment (Linux)."""
	needle = f"{_MARK}={mark}".encode()
	found = []
	for entry in Path("/proc").glob("[0-9]*/environ") if os.path.isdir("/proc") else ():
		try:
			if needle in entry.read_bytes().split(b"\0"):
				found.append(int(entry.parent.name))
		except OSError:
			continue  # gone, or another user's
	return found
