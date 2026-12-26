"""Codex starts this as a stdio MCP server. Forward both ways, including concurrent calls."""

import os
import selectors
import socket
import sys

with socket.socket(socket.AF_UNIX) as peer, selectors.DefaultSelector() as ready:
	peer.connect(sys.argv[1])
	ready.register(0, selectors.EVENT_READ, peer.sendall)
	ready.register(peer, selectors.EVENT_READ, sys.stdout.buffer.write)
	while True:
		for key, _ in ready.select():
			data = os.read(key.fd, 65536)
			if not data:
				sys.exit()
			key.data(data)
			sys.stdout.buffer.flush()
