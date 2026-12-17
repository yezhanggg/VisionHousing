"""The Ask assistant on the hosted static site: one function at ``/api/ask``, no engine.

Plain-language summary
----------------------
The public site (Vercel) is the static build: no Python server, no engine. This module lets
it offer the same Ask assistant as the local server anyway. ``api/ask.py`` at the repository
root is the host's function; it hands each request to :func:`handle` here.

What is the same as the local server (nothing is copied or reworded):

- the standing instructions, the context block and the tool descriptions
  (``assumptions/ask/prompt.yaml``, ``tools.yaml``; :mod:`visionhousing.ask.prompt`);
- the tools themselves (:mod:`visionhousing.ask.tools`) and their checks, the loop
  (:func:`visionhousing.ask.loop.run_ask`), the model client and its key rules
  (:class:`visionhousing.ask.client.AnthropicClient`), the request checks
  (:mod:`visionhousing.ask.request`) and the reply ``{answer, steps, runs, model, rounds,
  usage, stop}``.

What is different:

- **The data.** The tools read the run files the static site already serves, through
  :class:`visionhousing.ask.saved_site.SavedSiteCaller`. Anything the site does not hold is
  "not in the tool's data", so the model can only cite saved records and run ids.
- **The settings.** ``hosted:`` in ``assumptions/ask/settings.yaml``
  (:func:`visionhousing.ask.settings.load_hosted_settings`): its own model id, fewer rounds,
  shorter replies, a per-visitor rate limit, a daily cap and a largest request size.
- **The switches.** ``ASK_LIVE=off`` in the host's environment turns it off at once; so does
  ``VISIONHOUSING_ASSISTANT=off`` (:mod:`visionhousing.ask.switch`); no ``ANTHROPIC_API_KEY``
  or no address for the run files also means off. Off, ``GET /api/ask`` says so and
  ``POST /api/ask`` answers 503 ``ask_unavailable``; the page's Ask box then says in one
  line that the assistant is not available and keeps the question to try again.

Limits, honestly: the counters live in the memory of one running copy of the function. The
host may run several copies at once and starts fresh ones, so "10 questions in 10 minutes"
and the daily cap hold per copy, not for the whole site. The hard limit on spending is the
monthly limit set in the model provider's console.

Keys and privacy: the key is read from the environment by the model client at the moment of
each call; it is never in a reply, a log line or an error text (every error is a fixed code
and message). Only counts are logged: never the question, the answer or the address.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from visionhousing.ask.client import AnthropicClient, ModelClient, ModelError, has_key
from visionhousing.ask.limits import DailyCap, LimitError, RateLimiter
from visionhousing.ask.loop import run_ask
from visionhousing.ask.prompt import context_text, system_blocks
from visionhousing.ask.request import check_context, check_messages, state_row
from visionhousing.ask.saved_site import SavedSiteCaller, SiteFiles, folder_reader, http_reader
from visionhousing.ask.settings import AskSettings, HostedLimits, load_hosted_settings
from visionhousing.ask.switch import assistant_on
from visionhousing.ask.tools.registry import ToolContext, ToolRegistry, load_registry

__all__ = [
    "API",
    "DATA_DIR_ENV",
    "DATA_ORIGIN_ENV",
    "KILL_ENV",
    "HostedState",
    "Reply",
    "client_address",
    "handle",
    "status",
]

LOG = logging.getLogger("visionhousing.ask")

KILL_ENV = "ASK_LIVE"
"""``ASK_LIVE=off`` (or 0 / no / false) in the host's environment turns the assistant off."""

DATA_ORIGIN_ENV = "ASK_DATA_ORIGIN"
"""Optional: the https address the run files are read from (default: the site's own)."""

DATA_DIR_ENV = "ASK_DATA_DIR"
"""Optional: a folder holding the run files (a local check); wins over the address."""

PRODUCTION_ENV = "VERCEL_PROJECT_PRODUCTION_URL"
"""The host's own variable: the site's production domain (no ``https://``)."""

API = "/api/v1"
"""The address prefix the tools are written for (answered from the files, not a server)."""

_OFF = {"off", "0", "no", "false"}
_HOST = frozenset("abcdefghijklmnopqrstuvwxyz0123456789.-:")

Reply = tuple[int, dict[str, Any], dict[str, str]]
"""``(status, JSON body, extra headers)``."""


def _data_reader(env: Mapping[str, str]) -> Any:
    """Where the run files come from: a folder, an https address, or ``None`` (none known)."""
    folder = env.get(DATA_DIR_ENV, "").strip()
    if folder:
        return folder_reader(Path(folder))
    origin = env.get(DATA_ORIGIN_ENV, "").strip().rstrip("/")
    if not origin:
        host = env.get(PRODUCTION_ENV, "").strip().lower()
        if not host or not set(host) <= _HOST:
            return None
        origin = f"https://{host}"
    if not origin.startswith("https://"):
        return None
    return http_reader(f"{origin}/data")


@dataclass
class HostedState:
    """One running copy's settings, counters, tools and file cache (made once, reused)."""

    settings: AskSettings
    limits: HostedLimits
    limiter: RateLimiter
    cap: DailyCap
    running: threading.BoundedSemaphore
    model: ModelClient | None = None
    registry: ToolRegistry | None = None
    files: SiteFiles | None = None
    opener: Any = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(cls, folder: Path | str | None = None) -> HostedState:
        """Fresh counters for the hosted settings (``folder``: ``assumptions/ask``)."""
        settings, limits = load_hosted_settings(folder)
        return cls.from_settings(settings, limits)

    @classmethod
    def from_settings(cls, settings: AskSettings, limits: HostedLimits) -> HostedState:
        """Fresh counters for these settings (tests lower a limit this way)."""
        return cls(
            settings=settings,
            limits=limits,
            limiter=RateLimiter(settings.asks_per_window, settings.window_seconds),
            cap=DailyCap(settings.daily_model_requests, now=lambda: datetime.now(UTC)),
            running=threading.BoundedSemaphore(settings.max_concurrent_asks),
        )

    def site_files(self, env: Mapping[str, str]) -> SiteFiles | None:
        """The run files (read lazily, kept in memory), or ``None`` when no source is known."""
        if self.files is None:
            reader = _data_reader(env)
            if reader is None:
                return None
            self.files = SiteFiles(reader, self.limits.data_cache_bytes)
        return self.files


def _switched_off(env: Mapping[str, str]) -> bool:
    if env.get(KILL_ENV, "").strip().lower() in _OFF:
        return True
    try:
        return not assistant_on(env)
    except ValueError:  # a malformed setting is read as off, never as on
        return True


def status(state: HostedState, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """``{available, model, reason}``: reason ``off``, ``no_key``, ``no_data`` or ``None``."""
    env = os.environ if env is None else env
    model = state.settings.model
    if _switched_off(env):
        return {"available": False, "model": model, "reason": "off"}
    if state.model is None and not has_key():
        return {"available": False, "model": model, "reason": "no_key"}
    if state.files is None and _data_reader(env) is None:
        return {"available": False, "model": model, "reason": "no_data"}
    return {"available": True, "model": getattr(state.model, "model", "") or model, "reason": None}


def client_address(headers: Mapping[str, str]) -> str:
    """The visitor's address as the host reports it (its own header first), else ``unknown``."""
    low = {str(k).lower(): str(v) for k, v in headers.items()}
    for name in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
        value = low.get(name, "").split(",")[0].strip()
        if value:
            return value[:64]
    return "unknown"


def _error(status_code: int, code: str, message: str, retry: int = 0) -> Reply:
    headers = {"Retry-After": str(retry)} if retry else {}
    return status_code, {"error": code, "message": message}, headers


def _limited(exc: LimitError, words: AskSettings) -> Reply:
    return _error(429, exc.code, words.message(exc.code), exc.retry_after)


def handle(
    method: str,
    headers: Mapping[str, str],
    body: bytes,
    state: HostedState,
    env: Mapping[str, str] | None = None,
) -> Reply:
    """Answer one request to ``/api/ask``: ``GET`` is the status, ``POST`` one ask.

    Never raises: every failure is a JSON reply with an ``error`` code and a plain message,
    and none of them holds the key, the question or a service's own error text.
    """
    env = os.environ if env is None else env
    words = state.settings
    if method == "GET":
        return 200, status(state, env), {}
    if method != "POST":
        return _error(405, "method_not_allowed", "Use GET for the status or POST to ask.")
    now = status(state, env)
    if not now["available"]:
        message = words.message("hosted_off" if now["reason"] == "off" else "unavailable")
        return _error(503, "ask_unavailable", message)
    if len(body) > state.limits.max_body_bytes:
        return _error(413, "invalid_request", "The request is too large.")
    try:
        payload = json.loads(body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("the request must be a JSON object")
        turns = check_messages(payload.get("messages"), words)
        ctx = check_context(payload.get("context"), words.routes)
    except UnicodeDecodeError:
        return _error(400, "invalid_request", "The request is not text.")
    except ValueError as exc:  # json errors are ValueErrors too; the check words are ours
        text = str(exc) if not isinstance(exc, json.JSONDecodeError) else "not JSON"
        return _error(400, "invalid_request", text[:200])
    try:
        state.limiter.check(client_address(headers))
    except LimitError as exc:
        return _limited(exc, words)
    if not state.running.acquire(blocking=False):
        return _limited(LimitError("busy", words.busy_retry_seconds), words)
    try:
        files = state.site_files(env)
        if files is None:
            return _error(503, "ask_unavailable", words.message("unavailable"))
        if state.registry is None:
            state.registry = load_registry(words.folder)
        tc = ToolContext(call=SavedSiteCaller(files, API), api=API, context=ctx, settings=words)
        name, thin = state_row(tc)
        system = system_blocks(words, context_text(ctx, words, name=name, thin=thin))
        model = state.model or AnthropicClient(
            words, opener=state.opener, before_retry=state.cap.take
        )
        result = run_ask(
            turns,
            system=system,
            client=model,
            registry=state.registry,
            tool_context=tc,
            settings=words,
            daily_cap=state.cap,
        )
    except LimitError as exc:
        return _limited(exc, words)
    except ModelError as exc:
        LOG.warning("hosted ask: model service failed (%s, status %s)", exc.kind, exc.status)
        return _error(503, "ask_failed", words.message("failed"))
    except Exception as exc:  # anything else: a fixed reply, only the kind is logged
        LOG.warning("hosted ask failed: %s", type(exc).__name__)
        return _error(503, "ask_failed", words.message("failed"))
    finally:
        state.running.release()
    return 200, result.to_dict(), {}
