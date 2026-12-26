"""The deploy process holds an exclusive lock while Flow drains and restarts."""

from pathlib import Path


def draining(path: Path) -> bool:
	try:
		gate = path.open("rb")
	except FileNotFoundError:
		return False
	with gate:
		import fcntl

		try:
			fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
		except BlockingIOError:
			return True
	return False
