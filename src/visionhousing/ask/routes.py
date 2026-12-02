"""The Ask assistant's two web addresses, added to the app by ``api/ask.py``.

Plain-language summary
----------------------
``GET  /api/v1/ask/status``
    ``{"available": true|false, "model": id, "reason": null|"no_key"}``. The assistant is
    available only when the server's environment holds ``ANTHROPIC_API_KEY`` (the key itself
    is never shown). The page shows the chat when it is available and the fixed-rule question
    box otherwise.
``POST /api/v1/ask``
    Body ``{"messages": [{"role": "user"|"assistant", "text": ...}], "context": {state,
    reforms, preset, overrides, route, param, county}}``. The context gets the same checks as
    ``POST /answer``; a question is 1-500 characters; at most 12 earlier turns. The server
    runs the whole loop (:func:`visionhousing.ask.loop.run_ask`) and answers
    ``{answer, steps, runs, model, rounds, usage, stop}``.

The context is checked by shape, because it reaches the model provider: ``route`` is one of
the web app's screens (``settings.yaml`` ``request.routes``), ``param`` a reform id or place
code, ``county`` five digits or empty, each override key a ledger id and each value ``l``,
``c``, ``h`` or a short number. Anything else is a 400.

Errors, each JSON with an ``error`` code and a plain ``message``: 400 ``invalid_request``;
429 ``rate_limited`` (too many asks from one address), ``daily_cap`` (the server's requests
for the day are used; a retry counts too) or ``busy`` (too many asks running at once), each
with ``Retry-After``; 503 ``ask_unavailable`` (no key) or
``ask_failed`` (the model service failed). The question, the answer and the key are never
logged or stored; only counts are.

The routes live in the ``ask`` package so that changing them never moves the engine's code
fingerprint. :func:`use_model` lets a test put a scripted model in a running app.

:func:`register` also adds the four "Score a bill" addresses (``/bill/status``, ``/bill/fetch``,
``/bill/propose``, ``/bill/scenario``; :mod:`visionhousing.ask.bill.routes`) and the two
addresses of the AI draft of the hearing brief and story (``/ai-brief/status``, ``/ai-brief``;
:mod:`visionhousing.ask.brief.routes`), which share this assistant's model, key rule, rate
limit, daily cap and limit of asks at once.

With the assistant setting off (``VISIONHOUSING_ASSISTANT=off`` or ``assistant: "off"`` in
``assumptions/static_site.yaml``; :mod:`visionhousing.ask.switch`) :func:`register` adds
nothing, so neither address exists and the page shows only the fixed-rule question box.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import Body, Request
from fastapi.responses import Response

from visionhousing.ask.client import AnthropicClient, ModelClient, ModelError, has_key
from visionhousing.ask.limits import DailyCap, LimitError, RateLimiter
from visionhousing.ask.loop import run_ask
from visionhousing.ask.prompt import context_text, system_blocks
from visionhousing.ask.settings import AskSettings, load_settings
from visionhousing.ask.switch import assistant_on
from visionhousing.ask.tools.registry import ToolContext, ToolRegistry, load_registry

__all__ = ["AskState", "check_context", "check_messages", "register", "use_model", "use_settings"]

LOG = logging.getLogger("visionhousing.ask")

REFORM = re.compile(r"[a-z0-9_]{1,40}")
STATE = re.compile(r"[A-Za-z]{2}")
PARAM = re.compile(r"[a-z0-9_]{0,32}")
COUNTY = re.compile(r"(?:\d{5})?")
OVERRIDE_KEY = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+){0,3}")
OVERRIDE_VALUE = re.compile(r"[lch]|-?\d{1,9}(?:\.\d{1,6})?")
KEY_CHARS, VALUE_CHARS = 64, 16
"""Override shapes: the same as the web app's address reader (``web/js/state/codec.js``)."""
ROLES = ("user", "assistant")


@dataclass
class AskState:
    """The assistant's per-app state: settings, counters and (in tests) a scripted model."""

    settings: AskSettings
    limiter: RateLimiter
    cap: DailyCap
    running: threading.BoundedSemaphore
    model: ModelClient | None = None
    registry: ToolRegistry | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_settings(cls, settings: AskSettings) -> AskState:
        """Fresh counters for these settings."""
        return cls(
            settings=settings,
            limiter=RateLimiter(settings.asks_per_window, settings.window_seconds),
            cap=DailyCap(settings.daily_model_requests),
            running=threading.BoundedSemaphore(settings.max_concurrent_asks),
        )

    def status(self) -> dict[str, Any]:
        """The reply of ``GET /ask/status``."""
        if self.model is not None:
            return {
                "available": True,
                "model": getattr(self.model, "model", ""),
                "reason": "test_model",
            }
        if has_key():
            return {"available": True, "model": self.settings.model, "reason": None}
        return {"available": False, "model": self.settings.model, "reason": "no_key"}


def use_model(app: Any, model: ModelClient | None) -> None:
    """Put a scripted model in a running app (tests and dry runs); ``None`` removes it."""
    app.state.ask.model = model


def use_settings(app: Any, settings: AskSettings) -> None:
    """Replace the settings and start fresh counters (tests lower limits this way)."""
    model, registry = app.state.ask.model, app.state.ask.registry
    app.state.ask = AskState.from_settings(settings)
    app.state.ask.model, app.state.ask.registry = model, registry


def check_messages(messages: Any, settings: AskSettings) -> list[dict[str, str]]:
    """The checked turns; raises ``ValueError`` with a plain reason."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a list of 1 or more turns")
    if len(messages) > settings.max_past_turns + 1:
        raise ValueError(f"at most {settings.max_past_turns} earlier turns may be sent")
    turns = []
    for m in messages:
        if (
            not isinstance(m, dict)
            or m.get("role") not in ROLES
            or not isinstance(m.get("text"), str)
        ):
            raise ValueError("each turn needs a role (user or assistant) and a text")
        text = m["text"].strip()
        limit = settings.max_question_chars if m["role"] == "user" else settings.max_answer_chars
        if not text or len(m["text"]) > limit:
            raise ValueError(f"a {m['role']} turn must be text of 1 to {limit} characters")
        turns.append({"role": m["role"], "text": text})
    if turns[-1]["role"] != "user":
        raise ValueError("the last turn must be the question (role user)")
    while turns[0]["role"] != "user":  # the model's conversation starts with the person
        turns.pop(0)
    return turns


def _override_ok(key: Any, value: Any) -> bool:
    if not isinstance(key, str) or len(key) > KEY_CHARS or not OVERRIDE_KEY.fullmatch(key):
        return False
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return False
    text = str(value)
    return len(text) <= VALUE_CHARS and bool(OVERRIDE_VALUE.fullmatch(text))


def check_context(context: Any, routes: tuple[str, ...] = ()) -> dict[str, Any]:
    """The screen context, checked by shape; ``ValueError`` if malformed.

    The checks of ``POST /answer`` (state, reforms, preset, override count), plus shapes,
    because this context reaches the model provider: ``route`` one of ``routes`` (when
    given), ``param`` a reform id or place code, ``county`` five digits or empty, override
    keys ledger ids and values ``l``/``c``/``h`` or a short number.
    """
    from visionhousing.api.answers import PRESETS

    context = {} if context is None else context
    if not isinstance(context, dict):
        raise ValueError("context must be an object")
    reforms = context.get("reforms") or []
    overrides = context.get("overrides") or {}
    if (
        not isinstance(reforms, list) or len(reforms) > 8
        or not all(isinstance(r, str) and REFORM.fullmatch(r) for r in reforms)
        or not isinstance(overrides, dict) or len(overrides) > 40
        or not STATE.fullmatch(str(context.get("state") or "TL"))
    ):  # fmt: skip
        raise ValueError("context has a malformed state, reform or override")
    preset = str(context.get("preset") or "central")
    if preset not in PRESETS:
        raise ValueError("context preset must be low, central or high")
    if not all(_override_ok(k, v) for k, v in overrides.items()):
        raise ValueError("context overrides must be ledger ids with l, c, h or a short number")
    route = str(context.get("route") or "state")
    if routes and route not in routes:
        raise ValueError("context route must be one of the app's screens")
    param = str(context.get("param") or "")
    if not (PARAM.fullmatch(param) or re.fullmatch(r"\d{5}|\d{11}", param)):
        raise ValueError("context param must be a reform id or a place code")
    county = str(context.get("county") or "")
    if not COUNTY.fullmatch(county):
        raise ValueError("context county must be a five-digit code or empty")
    return {
        "state": str(context.get("state") or "TL").upper(),
        "reforms": reforms,
        "overrides": {k: str(v) for k, v in overrides.items()},
        "preset": preset,
        "route": route,
        "param": param,
        "county": county,
    }


def _state_row(tc: ToolContext) -> tuple[str, bool]:
    """The state's name and thin-data flag, read from the app's own state list."""
    code = str(tc.context.get("state") or "TL")
    try:
        status, body = tc.get("/states")
    except Exception:
        return code, False
    rows = (body or {}).get("states", []) if isinstance(body, dict) else []
    for row in rows if status == 200 else []:
        if isinstance(row, dict) and row.get("code") == code:
            return str(row.get("name") or code), bool(row.get("thin"))
    return code, False


def register(
    app: Any,
    *,
    api: str,
    error: Callable[[int, str, str], Exception],
    settings: AskSettings | None = None,
) -> None:
    """Add ``GET {api}/ask/status`` and ``POST {api}/ask`` to ``app`` (before its catch-all).

    With the assistant setting off (:mod:`visionhousing.ask.switch`) nothing is added: no
    model-backed address exists, and each one answers the app's plain 404. Every model-backed
    address goes below this check, so the one setting covers it too.
    """
    if not assistant_on():
        return
    from visionhousing.api import service
    from visionhousing.api.answers import app_caller

    app.state.ask = AskState.from_settings(settings or load_settings())
    call = app_caller(app)
    # "Score a bill" (visionhousing.ask.bill) and the AI draft of the brief
    # (visionhousing.ask.brief) share the assistant's model, key rule and limits; being below
    # the setting check above, they exist only when the assistant is on.
    from visionhousing.ask.bill.routes import register as register_bill
    from visionhousing.ask.brief.routes import register as register_brief

    register_bill(app, api=api, error=error, call=call)
    register_brief(app, api=api, error=error, call=call)

    def limited(exc: LimitError, words: AskSettings) -> Response:  # rate_limited, daily_cap, busy
        body = {"error": exc.code, "message": words.message(exc.code)}
        return Response(
            service.dumps(body),
            429,
            {"Retry-After": str(exc.retry_after)},
            media_type="application/json",
        )

    @app.get(f"{api}/ask/status")
    def ask_status() -> Response:
        """Whether the Ask assistant is on, and which model it uses."""
        return Response(service.dumps(app.state.ask.status()), media_type="application/json")

    @app.post(f"{api}/ask")
    def ask(request: Request, payload: dict = Body(...)) -> Response:  # noqa: B008
        """One ask: the server runs the model-and-tools loop; the reply has the answer and steps."""
        state: AskState = app.state.ask
        words = state.settings
        if not state.status()["available"]:
            raise error(503, "ask_unavailable", words.message("unavailable"))
        try:
            turns = check_messages(payload.get("messages"), words)
            ctx = check_context(payload.get("context"), words.routes)
        except ValueError as exc:
            raise error(400, "invalid_request", str(exc)) from None
        client_address = request.client.host if request.client else "unknown"
        try:
            state.limiter.check(client_address)
        except LimitError as exc:
            return limited(exc, words)
        if not state.running.acquire(blocking=False):
            return limited(LimitError("busy", words.busy_retry_seconds), words)
        try:
            if state.registry is None:
                state.registry = load_registry(words.folder)
            tc = ToolContext(call=call, api=api, context=ctx, settings=words)
            name, thin = _state_row(tc)
            system = system_blocks(words, context_text(ctx, words, name=name, thin=thin))
            model = state.model or AnthropicClient(words, before_retry=state.cap.take)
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
            return limited(exc, words)
        except ModelError as exc:
            LOG.warning("ask: model service failed (%s, status %s)", exc.kind, exc.status)
            raise error(503, "ask_failed", words.message("failed")) from None
        finally:
            state.running.release()
        return Response(service.dumps(result.to_dict()), media_type="application/json")
