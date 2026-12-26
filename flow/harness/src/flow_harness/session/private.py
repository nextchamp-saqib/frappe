"""Handles and masks belong to one chat and last until its turn ends."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import glob
import json
import logging
import os
import re
import secrets
import shlex
import shutil
import stat
import tempfile
from collections.abc import Collection, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, quote_plus, urlsplit

from flow_harness.events import AnyEvent, AssistantMessage, RunError, ToolCallDisplayReady, ToolResult

_logger = logging.getLogger("flow")

HIDDEN = "[private value]"
_PREFIX = "flow-private-"
_SEARCHED = 6  # characters: a shorter value is part of too many words, so it is looked for as a whole word
_WORD = 4  # and one of up to three characters not at all: as a word it is any count, size or line number
_CODE = 12  # the same for a part of a web address, such as the code a sign-in page sends back


class PrivateValues:
	def __init__(self) -> None:
		# No value goes into this directory. Leave room for a command socket.
		self.place = _place()
		self._short = set()
		self._server = None
		self._handles = {}
		self._notifications = []
		self._found: list[str] = []
		self._words: re.Pattern | None = None

	def __bool__(self) -> bool:
		return bool(self._short or self._handles or self._found or self._words)

	def make(self) -> str:
		os.makedirs(self.place, 0o700, exist_ok=True)
		return self.place

	async def serve(self):
		if not self._server:
			self._server = await asyncio.start_unix_server(
				self._exchange, str(Path(self.make()) / "broker"), limit=8 * 1024 * 1024
			)
		return {
			"FLOW_PRIVATE": self.place,
			"FLOW_PRIVATE_HELPER": str(Path(__file__).with_name("private_command.py")),
		}

	async def _exchange(self, reader, writer):
		server = self._server
		try:
			request = json.loads(await asyncio.wait_for(reader.readline(), 10))
			if not server or self._server is not server:
				return
			if "handles" in request:
				keys = set(request["handles"])
				reply = {h: self._handles[h] for h in keys} if keys <= self._handles.keys() else None
			elif "output" in request:
				reply = self._release(request["output"], request["more"])
			else:
				reply = self.hide(request["check"]) == request["check"]
			writer.write(json.dumps(reply).encode())
			await writer.drain()
		except (ValueError, KeyError, TypeError, ConnectionError, TimeoutError):
			pass  # no reply means no command or no output
		finally:
			writer.close()

	def keep(self, values: dict[str, str], shown: Collection[str] = (), notify=None) -> dict[str, str]:
		"""Give out random references. Neither the value nor a path to it goes through the tool."""
		Path(self.make(), "active").touch(mode=0o600)
		handles = {name: "p_" + secrets.token_urlsafe(24) for name in values}
		for name, handle in handles.items():
			self._handles[handle] = values[name]
		hidden = [value for name, value in values.items() if name not in shown and value]
		forms = self._look_for(hidden)
		if notify and hidden:
			self._notifications.append((forms, notify, set()))
		return handles

	def _release(self, text, more):
		"""Keep only a suffix which another read could complete into a secret."""
		end = len(text)
		if more:
			for value in (*self._found, *self._short):
				start = text.find(value[0], max(0, len(text) - len(value) + 1), end)
				while start >= 0:
					if value.startswith(text[start:]):
						end = start
						break
					start = text.find(value[0], start + 1, end)
			# A possible suffix may overlap a complete secret. Never split that match.
			while end < len(text):
				previous = end
				for value in (*self._found, *self._short):
					start = text.find(value, max(0, end - len(value) + 1))
					if 0 <= start < end:
						end = start
				if end == previous:
					break
		return self.hide(text[:end], where="helper"), text[end:]

	def _look_for(self, values: Collection[str]) -> set[str]:
		short = {form for v in values if 0 < len(v) < _SEARCHED for form in {v, *_as_printed(v)} if form}
		self._short.update(short)
		forms = _parts(values) | short
		self._found = sorted(
			{*self._found, *(v for v in forms if len(v) >= _SEARCHED)}, key=len, reverse=True
		)
		words = [re.escape(one.strip()) for one in values if _WORD <= len(one.strip()) < _SEARCHED]
		if words:
			before = [self._words.pattern] if self._words else []
			self._words = re.compile("|".join([*before, rf"(?<!\w)(?:{'|'.join(words)})(?!\w)"]))

		return forms

	def written_in(self, *folders: str) -> None:
		"""Where an engine keeps output of the run's commands in files, as it was (glob patterns). Noted in the place,
		as the next server cleans them when this one is killed."""
		Path(self.make(), "written").write_text("\n".join(folders))

	def clear(self) -> None:
		"""Never fails: a run's end and the server's start go on after it."""
		try:
			if self:
				for file in self._written_files():
					self._clean(file)
		except Exception:
			_logger.exception("what %s names was not cleaned of private values", self.place)
		if self._server:
			self._server.close()
			self._server = None
		self._short.clear()
		self._handles.clear()
		self._notifications.clear()
		shutil.rmtree(self.place, ignore_errors=True)
		self.place = _place()
		self._found, self._words = [], None

	def _written_files(self) -> Iterator[str]:
		written = Path(self.place, "written")
		for pattern in written.read_text().splitlines() if written.exists() else ():
			for folder in glob.glob(pattern):
				# the folder, its session's and its project's: a link may lead to what is not this run's
				if any(one.is_symlink() for one in (Path(folder), *Path(folder).parents[:2])):
					continue
				for within, _, names in os.walk(folder):  # into no link
					yield from (os.path.join(within, name) for name in names)

	def _clean(self, path: str) -> None:
		"""A text file of this run's alone: a link, a file with another name elsewhere and a binary one stay."""
		try:
			about = os.lstat(path)
			if not stat.S_ISREG(about.st_mode) or about.st_nlink > 1:
				return
			data = Path(path).read_bytes()
			if b"\0" in data:
				return
			text = data.decode(errors="surrogateescape")
			if (hidden := self.hide(text)) != text:
				Path(path).write_bytes(hidden.encode(errors="surrogateescape"))
		except FileNotFoundError:
			pass
		except OSError as error:
			_logger.warning("not cleaned of private values: %s", error)

	def hide(self, data: Any, *, where="engine") -> Any:
		"""Mask all known representations before release, reporting once per affected question."""
		if isinstance(data, str):
			original = data
			for value in self._found:
				data = data.replace(value, HIDDEN)
			for value in sorted(self._short, key=len, reverse=True) if where == "helper" else ():
				data = data.replace(value, HIDDEN)
			if self._words:
				data = self._words.sub(HIDDEN, data)
			if original != data:
				for forms, notify, reported in self._notifications:
					if where not in reported and any(form and form in original for form in forms):
						reported.add(where)
						notify(where)
			return data
		if isinstance(data, dict):
			return {self.hide(key, where=where): self.hide(value, where=where) for key, value in data.items()}
		if isinstance(data, list):
			return [self.hide(value, where=where) for value in data]
		return data

	def hide_in(self, event: AnyEvent) -> None:
		"""In place: the agent loop hands the model the same object the log gets."""
		if not self:
			return
		if isinstance(event, ToolCallDisplayReady):
			event.arguments = self.hide(event.arguments)
			event.display = self.hide(event.display)
		elif isinstance(event, RunError):
			event.message, event.detail = self.hide(event.message), self.hide(event.detail)
		elif isinstance(event, ToolResult):
			event.content, event.details = self.hide(event.content), self.hide(event.details)
		elif isinstance(event, AssistantMessage):
			for block in event.content:
				for name in ("text", "thinking", "arguments", "display"):
					if getattr(block, name, None):
						setattr(block, name, self.hide(getattr(block, name)))


def _parts(values) -> set[str]:
	out = set()
	for value in values:
		lines = [line.strip() for line in value.splitlines()]
		out |= {one for one in (value, value.strip(), *lines) if len(one) >= _SEARCHED}
		with contextlib.suppress(ValueError):
			address = urlsplit(value.strip())
			if address.scheme and address.query:
				raw = [pair.partition("=")[2] for pair in address.query.split("&")]
				out |= {one for one in (*raw, *(v for _, v in parse_qsl(address.query))) if len(one) >= _CODE}
	return out | {form for one in out for form in _as_printed(one)}


def _base64(value):
	for encode in (base64.b64encode, base64.urlsafe_b64encode):
		text = encode(value.encode()).decode()
		for form in (text, text.rstrip("=")):
			yield form
			for width in (64, 76):
				for separator in ("\n", "\r\n"):
					yield separator.join(form[n : n + width] for n in range(0, len(form), width))


def _as_printed(value: str) -> set[str]:
	"""As tools print it by themselves: in JSON, quoted for a shell, in a web address."""
	return {
		*_base64(value),
		json.dumps(value)[1:-1],
		json.dumps(value, ensure_ascii=False)[1:-1],
		value.replace("'", "'\\''"),
		shlex.quote(value).strip("'"),
		quote(value),
		quote(value, safe=""),
		quote_plus(value),
	}


def _place():
	root = _memory() or tempfile.gettempdir()
	if len(os.fsencode(root)) > 48:
		root = "/tmp"
	return os.path.join(root, f"{_PREFIX}{os.getpid()}-{secrets.token_hex(6)}")


def _memory() -> str | None:
	"""The user's own memory-backed folder, else the usual temporary one."""
	folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
	return folder if os.path.isdir(folder) and os.access(folder, os.W_OK) else None


def clear_left() -> None:
	"""What a server that was killed left behind."""
	roots = {Path(_memory() or tempfile.gettempdir()), Path(_place()).parent}
	for folder in (child for root in roots for child in root.glob(f"{_PREFIX}*")):
		if folder.is_symlink() or folder.stat().st_uid != os.getuid():
			continue
		pid = folder.name.removeprefix(_PREFIX).partition("-")[0]
		if pid.isdigit() and not _alive(int(pid)):
			left = PrivateValues()
			left.place = str(folder)
			try:
				values = [file.read_text() for file in folder.glob("values/*/*")]
				left._look_for(values)
			except (OSError, ValueError) as error:
				_logger.warning("the values of a server that was killed cannot be read: %s", error)
			left.clear()


def _alive(pid: int) -> bool:
	try:
		os.kill(pid, 0)
	except (ProcessLookupError, OverflowError):
		return False
	except PermissionError:
		return True
	return True
