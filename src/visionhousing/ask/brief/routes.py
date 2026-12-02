"""The AI draft's two web addresses, added by the Ask assistant's ``register``.

Plain-language summary
----------------------
``GET  /api/v1/ai-brief/status``
    ``{"available", "model", "reason", "words"}``. Available when the Ask assistant is (the
    server's environment holds ``ANTHROPIC_API_KEY``, or a test put a scripted model in), or
    when the server replays recorded drafts (``VISIONHOUSING_AI_BRIEF_REPLAY``; reason
    ``recorded``). ``words`` holds every label the page shows.
``POST /api/v1/ai-brief``
    Body: the scenario on screen ``{state, reforms, overrides, preset}`` (checked like the Ask
    assistant's context). The server runs the scenario through ``POST /run`` (the engine; same
    seed and draws as the screens), builds the fixed-rule brief's facts from it, asks the model
    once for a draft (:func:`visionhousing.ask.brief.draft.write_draft`), checks every number
    in the draft against the engine's text for that run
    (:func:`visionhousing.ask.brief.check.check_draft`) and answers the checked draft, the
    removed sentences with the numbers that failed, the counts and the run id.

Limits and privacy are the Ask assistant's: one draft counts in its rate limit, its daily cap
and its limit of asks at once (the same 429 replies); without a key (and no replay) it is a 503
``ai_brief_unavailable``. Neither the draft nor the facts are logged; only counts are.

With the assistant setting off (:mod:`visionhousing.ask.switch`) neither address exists,
because the Ask assistant's ``register`` adds nothing.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from fastapi import Body, Request
from fastapi.responses import Response

from visionhousing.ask.brief.check import check_draft, engine_tokens
from visionhousing.ask.brief.draft import (
    BriefSettings,
    RecordedModel,
    brief_facts,
    load_brief_settings,
    replay_folder,
    write_draft,
)
from visionhousing.ask.client import AnthropicClient, ModelError
from visionhousing.ask.limits import LimitError

__all__ = ["register"]

LOG = logging.getLogger("visionhousing.ask.brief")


def _status(app: Any) -> dict[str, Any]:
    ask = app.state.ask.status()
    if not ask["available"] and replay_folder() is not None:
        return {"available": True, "model": "recorded", "reason": "recorded"}
    return {"available": ask["available"], "model": ask["model"], "reason": ask["reason"]}


def register(
    app: Any,
    *,
    api: str,
    error: Callable[[int, str, str], Exception],
    call: Callable[..., tuple[int, bytes]],
    settings: BriefSettings | None = None,
) -> None:
    """Add ``{api}/ai-brief/status`` and ``POST {api}/ai-brief`` (after the Ask assistant's)."""
    from visionhousing.api import service
    from visionhousing.api.answers import run_id
    from visionhousing.ask.routes import check_context
    from visionhousing.ask.tools._common import run_body, scenario_key

    app.state.ai_brief = settings or load_brief_settings()

    def reply(body: Any, status: int = 200, headers: dict | None = None) -> Response:
        return Response(service.dumps(body), status, headers, media_type="application/json")

    @app.get(f"{api}/ai-brief/status")
    def ai_brief_status() -> Response:
        """Whether the AI draft is on, and the page's words."""
        s: BriefSettings = app.state.ai_brief
        return reply({**_status(app), "words": s.words})

    @app.post(f"{api}/ai-brief")
    def ai_brief(request: Request, payload: dict = Body(...)) -> Response:  # noqa: B008
        """One AI draft of the brief and story; every number checked against the engine."""
        s: BriefSettings = app.state.ai_brief
        ask = app.state.ask
        status = _status(app)
        if not status["available"]:
            raise error(503, "ai_brief_unavailable", s.message("unavailable"))
        try:
            ctx = check_context(payload, ())
        except ValueError as exc:
            raise error(400, "invalid_request", str(exc)) from None
        sc = {k: ctx[k] for k in ("state", "reforms", "overrides", "preset")}
        key = scenario_key(sc)
        client_address = request.client.host if request.client else "unknown"
        try:
            ask.limiter.check(client_address)
        except LimitError as exc:
            return _limited(exc)
        if not ask.running.acquire(blocking=False):
            return _limited(LimitError("busy", ask.settings.busy_retry_seconds))
        try:
            code, raw = call("POST", f"{api}/run", run_body(sc, drivers=len(sc["reforms"]) == 1))
            if code != 200:
                raise error(502, "run_failed", s.message("run_failed"))
            run = json.loads(raw)
            facts = brief_facts(run)
            if status["reason"] == "recorded" and ask.model is None:
                model = RecordedModel(replay_folder()).for_scenario(sc["state"], key)
            else:
                ask.cap.take()
                model = ask.model or AnthropicClient(ask.settings, before_retry=ask.cap.take)
            draft = write_draft(model, s, facts)
        except LimitError as exc:
            return _limited(exc)
        except ModelError as exc:
            LOG.warning("ai-brief: model failed (%s)", exc.kind)
            if exc.kind in ("bad_reply", "no_recording"):
                raise error(502, "bad_reply", s.message("bad_reply")) from None
            raise error(503, "ai_brief_failed", s.message("failed")) from None
        finally:
            ask.running.release()
        allowed = engine_tokens(facts)
        checked = check_draft(draft, allowed, s.limits)
        LOG.info(
            "ai-brief: %d numbers checked, %d sentences removed",
            checked.checked,
            len(checked.removed),
        )
        return reply(
            {
                **checked.to_dict(),
                "mode": status["reason"] or "live",
                "model": status["model"],
                "run_id": run_id(run, key),
                "scenario": sc,
            }
        )

    def _limited(exc: LimitError) -> Response:
        words = app.state.ask.settings
        return reply(
            {"error": exc.code, "message": words.message(exc.code)},
            429,
            {"Retry-After": str(exc.retry_after)},
        )
