"""A model server on this computer for a test. It is a real HTTP server, so a stdio server in another process can call it too.
`gate` holds every answer back until it is set."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from test_source_processing_api import extraction

GATE_TIMEOUT_SECONDS = 30  # a test that forgets to open the gate ends its server calls instead of hanging


class ScriptedModel:
    def __init__(self) -> None:
        self.gate = threading.Event()
        self.gate.set()
        gate = self.gate

        class Answer(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers.get("content-length", 0)))
                gate.wait(GATE_TIMEOUT_SECONDS)
                body = json.dumps(extraction("Analyst")).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                """Silent: a test run is not the place for access logs."""

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/v1"

    def release_after(self, seconds: float) -> None:
        """Holds the answers back for `seconds`, so a job is still running when a client first looks."""
        self.gate.clear()
        threading.Timer(seconds, self.gate.set).start()

    def close(self) -> None:
        self.gate.set()
        self._server.shutdown()
        self._server.server_close()
