"""The hosted site's Ask function at ``/api/ask`` (Vercel runs every file in ``api/``).

Plain-language summary
----------------------
The public site is the static build (``vercel.json``: ``cd web && npm run build:static``).
This file is its one server part: the host runs it as a function at ``/api/ask``, on the
same address as the page, so the page's content rules (``connect-src 'self'``) still hold.

It does nothing of its own. It reads the request and hands it to
:func:`visionhousing.ask.hosted.handle`, which runs the same Ask assistant as the local
server (same instructions, tools, checks and model client) over the run files the static
site already serves. ``GET /api/ask`` says whether the assistant is on; ``POST /api/ask``
asks one question. The settings are ``hosted:`` in ``assumptions/ask/settings.yaml``;
``ASK_LIVE=off`` in the host's environment turns it off. See ``docs/modules/ask.md``.

The model key comes from the host's environment (``ANTHROPIC_API_KEY``, a server-only
variable); it is read by the model client at the moment of each call and never written to
a reply or a log.
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from visionhousing.ask.hosted import HostedState, handle  # noqa: E402

_STATE: HostedState | None = None


def _state() -> HostedState:
    """This running copy's settings, counters and file cache (made on the first request)."""
    global _STATE
    if _STATE is None:
        _STATE = HostedState.create()
    return _STATE


class handler(BaseHTTPRequestHandler):  # noqa: N801 - the host looks for this name
    """``GET`` (status) and ``POST`` (one ask) at ``/api/ask``."""

    def _answer(self, method: str) -> None:
        try:
            size = int(self.headers.get("content-length") or 0)
        except ValueError:
            size = 0
        state = _state()
        limit = state.limits.max_body_bytes
        body = self.rfile.read(min(size, limit + 1)) if size > 0 else b""
        code, reply, extra = handle(method, dict(self.headers.items()), body, state)
        data = json.dumps(reply, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("cache-control", "no-store")
        self.send_header("x-content-type-options", "nosniff")
        for name, value in extra.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        """Whether the assistant is on: ``{available, model, reason}``."""
        self._answer("GET")

    def do_POST(self) -> None:
        """One ask: ``{messages, context}`` in, ``{answer, steps, runs, ...}`` out."""
        self._answer("POST")

    def do_PUT(self) -> None:
        """Refused (405)."""
        self._answer("PUT")

    def do_DELETE(self) -> None:
        """Refused (405)."""
        self._answer("DELETE")

    def log_message(self, format: str, *args: object) -> None:
        """No request line in the logs (it would carry the visitor's address)."""
