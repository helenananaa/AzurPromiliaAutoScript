"""Serve the real read-only transport on an ephemeral loopback socket during browser tests."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path

import uvicorn

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB.parent))

from tests.home_fixtures import mixed
from apas.console import serve
from apas.home_state import HomeClock
from apas.preferences import configure, schema
from autoscript.agent.runtime import background
from autoscript.hub import ConsoleHub
from autoscript.server import create_app


def main():
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        directory = stack.enter_context(tempfile.TemporaryDirectory(prefix="ui-"))
        instances, node = mixed(Path(directory), single=True)
        hub = configure(ConsoleHub(instances, node=node, demo=True))
        stack.enter_context(background(node, demo=True))
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(hub, port),
                ws="websockets-sansio",
                proxy_headers=False,
                access_log=False,
                log_level="warning",
            )
        )
        worker = threading.Thread(target=serve, args=(server, sock), daemon=True)
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Console startup timed out")
            tracker = HomeClock(time.monotonic)
            values = schema(True, True, compact=True).defaults
            tracker.observe(instances[0].snapshot().payload["farm"], 1, values)
            subprocess.run(
                ["node", "e2e/check.mjs", f"http://127.0.0.1:{port}/"],
                cwd=WEB,
                env=dict(os.environ, APAS_PYTHON=sys.executable,
                         APAS_TEST_STATE=json.dumps(tracker.report(values))),
                check=True,
            )
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError("Console shutdown timed out")
            if server.server_state.connections:
                raise RuntimeError("Console retained closed browser connections")


if __name__ == "__main__":
    main()
