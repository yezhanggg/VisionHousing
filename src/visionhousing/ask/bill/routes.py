"""Score a bill: the four web addresses, added by the Ask assistant's ``register``.

Plain-language summary
----------------------
``GET  /api/v1/bill/status``
    Whether the AI part is on (the Ask assistant's rule: the server's environment holds
    ``ANTHROPIC_API_KEY``), the model id, the official sources (with their robots verdicts
    and example bills), the levers (label, meaning, what the engine runs, a number's unit and
    bounds), the text limits and the footer words. Answers with or without a key.
``POST /api/v1/bill/fetch``  ``{"url": ...}``
    Reads one bill page from an official legislature site
    (:mod:`visionhousing.ask.bill.fetch`) and answers its title, plain text, size and
    fingerprint (``text_id``). Works without a key (no AI is involved).
``POST /api/v1/bill/propose``  ``{"state", "text" | "text_id"}``
    One model request proposes levers (:mod:`visionhousing.ask.bill.propose`); the script
    checks the reply's shape, every quote and every number
    (:func:`visionhousing.ask.bill.check.check_reply`). Answers the checked proposals, the
    ones set aside as "not checked", the passages the model left unmapped, and counts.
``POST /api/v1/bill/scenario``  ``{"state", "text" | "text_id", "picks": [...]}``
    The levers the reader confirmed, checked again, as the engine's reforms and ledger
    overrides, with any two reforms that reach the same lots named
    (:func:`visionhousing.ask.bill.check.build_scenario`). No AI is involved. The web page
    then runs that scenario through the app's usual addresses (``POST /run`` and the map),
    so the engine makes every number.

Limits and privacy are the Ask assistant's: a propose counts in its rate limit (per client
address), its daily cap of model requests (a retry counts too) and its limit of asks running
at once, with the same 429 replies; without a key a propose is a 503 ``bill_unavailable``.
Fetches have their own limit per client address, and the per-host gaps of the fetcher. No
bill text, quote or proposal is logged or written anywhere; only counts are logged. Pasted
text is not kept after the reply. A fetched page (public text from an official site) is kept
in memory only, so the browser can refer to it by ``text_id``.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import Body, Request
from fastapi.responses import Response

from visionhousing.ask.bill.check import ReplyError, build_scenario, check_reply
from visionhousing.ask.bill.fetch import BillFetcher, FetchRefused
from visionhousing.ask.bill.propose import propose
from visionhousing.ask.bill.settings import BillSettings, load_bill_settings
from visionhousing.ask.bill.text import BillText, text_sha256
from visionhousing.ask.client import AnthropicClient, ModelError
from visionhousing.ask.limits import LimitError, RateLimiter

__all__ = ["BillState", "register", "use_fetcher"]

LOG = logging.getLogger("visionhousing.ask.bill")
STATE = re.compile(r"[A-Za-z]{2}")


@dataclass
class BillState:
    """Per-app state of "Score a bill": settings, the fetcher and its per-client limit."""

    settings: BillSettings
    fetcher: BillFetcher
    fetch_limiter: RateLimiter


def use_fetcher(app: Any, fetcher: BillFetcher) -> None:
    """Put a fetcher with a fake opener in a running app (tests)."""
    app.state.bill.fetcher = fetcher


def register(
    app: Any,
    *,
    api: str,
    error: Callable[[int, str, str], Exception],
    call: Callable[..., tuple[int, bytes]],
    settings: BillSettings | None = None,
) -> None:
    """Add the four ``{api}/bill/...`` addresses to ``app`` (after the Ask assistant's)."""
    from visionhousing.api import service

    bill_settings = settings or load_bill_settings()
    ask_settings = app.state.ask.settings
    app.state.bill = BillState(
        settings=bill_settings,
        fetcher=BillFetcher(bill_settings),
        fetch_limiter=RateLimiter(
            bill_settings.limit("fetches_per_window"), ask_settings.window_seconds
        ),
    )

    def reply(body: Any) -> Response:
        return Response(service.dumps(body), media_type="application/json")

    def limited(exc: LimitError) -> Response:
        words = app.state.ask.settings
        key = exc.code
        message = (
            app.state.bill.settings.message("fetch_limited")
            if key == "fetch_limited"
            else words.message(key)
        )
        return Response(
            service.dumps({"error": key, "message": message}),
            429,
            {"Retry-After": str(exc.retry_after)},
            media_type="application/json",
        )

    def client_of(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def bill_text(payload: dict, *, for_model: bool) -> tuple[str, str]:
        """The bill text of a request (pasted, or a fetched page by ``text_id``) and its state."""
        bs: BillState = app.state.bill
        s = bs.settings
        state = str(payload.get("state") or "").upper()
        if state and not STATE.fullmatch(state):
            raise error(400, "invalid_request", "state must be a two-letter code")
        if payload.get("text_id") is not None:
            page = bs.fetcher.cached(payload.get("text_id"))
            if page is None:
                raise error(409, "gone", s.message("gone"))
            text, state = page.text, state or page.state
            limit = s.limit("max_text_chars")
        else:
            text = payload.get("text")
            if not isinstance(text, str):
                raise error(400, "invalid_request", "send the bill text or a fetched text_id")
            limit = s.limit("max_paste_chars")
        if len(text) > limit:
            raise error(400, "too_long", s.message("too_long", limit=f"{limit:,}"))
        if for_model and len(text.strip()) < s.limit("min_text_chars"):
            raise error(400, "too_short", s.message("too_short", limit=s.limit("min_text_chars")))
        return text, state

    @app.get(f"{api}/bill/status")
    def bill_status() -> Response:
        """Whether the AI part is on; the sources, levers, limits and footer words."""
        s: BillSettings = app.state.bill.settings
        ask = app.state.ask.status()
        return reply(
            {
                "available": ask["available"],
                "model": ask["model"],
                "reason": ask["reason"],
                "sources": [src.public() for src in s.sources],
                "levers": [lv.public() for lv in s.levers],
                "limits": {
                    "max_paste_chars": s.limit("max_paste_chars"),
                    "max_text_chars": s.limit("max_text_chars"),
                    "min_text_chars": s.limit("min_text_chars"),
                },
                "footer": s.message("footer"),
                "messages": {
                    k: s.message(k) for k in ("live_only", "unavailable", "not_checked", "no_fetch")
                },
            }
        )

    @app.post(f"{api}/bill/fetch")
    def bill_fetch(request: Request, payload: dict = Body(...)) -> Response:  # noqa: B008
        """Read one bill page from an official legislature site."""
        bs: BillState = app.state.bill
        s = bs.settings
        url = payload.get("url")
        try:
            from visionhousing.ask.bill.fetch import official_source

            official_source(url, s)
        except FetchRefused as exc:
            raise error(400, exc.code, s.message(exc.code)) from None
        try:
            bs.fetch_limiter.check(client_of(request))
        except LimitError as exc:
            return limited(LimitError("fetch_limited", exc.retry_after))
        try:
            page = bs.fetcher.fetch(url)
        except FetchRefused as exc:
            LOG.warning("bill: fetch failed (%s)", exc.code)
            message = (
                s.message("fetch_failed", why=exc.why)
                if exc.code == "failed"
                else s.message(exc.code)
            )
            raise error(502 if exc.code == "failed" else 400, exc.code, message) from None
        too_long = len(page.text) > s.limit("max_text_chars")
        body = page.public()
        body["too_long"] = too_long
        if too_long:
            body["message"] = s.message("too_long", limit=f"{s.limit('max_text_chars'):,}")
        return reply(body)

    @app.post(f"{api}/bill/propose")
    def bill_propose(request: Request, payload: dict = Body(...)) -> Response:  # noqa: B008
        """One model request proposes levers; the script checks every quote and number."""
        bs: BillState = app.state.bill
        s = bs.settings
        ask = app.state.ask
        if not ask.status()["available"]:
            raise error(503, "bill_unavailable", s.message("unavailable"))
        text, state = bill_text(payload, for_model=True)
        try:
            ask.limiter.check(client_of(request))
        except LimitError as exc:
            return limited(exc)
        if not ask.running.acquire(blocking=False):
            return limited(LimitError("busy", ask.settings.busy_retry_seconds))
        try:
            ask.cap.take()
            model = ask.model or AnthropicClient(ask.settings, before_retry=ask.cap.take)
            data, answer = propose(model, text, state, s)
            checked = check_reply(data, BillText(text), s)
        except LimitError as exc:
            return limited(exc)
        except ModelError as exc:
            LOG.warning("bill: model service failed (%s, status %s)", exc.kind, exc.status)
            raise error(503, "bill_failed", s.message("failed")) from None
        except ReplyError:
            LOG.warning("bill: the model reply did not fit the form")
            raise error(503, "bad_reply", s.message("bad_reply")) from None
        finally:
            ask.running.release()
        LOG.info(
            "bill: proposed %d, not checked %d, rejected %d",
            len(checked["proposals"]),
            len(checked["not_checked"]),
            checked["rejected"],
        )
        return reply(
            {
                "model": answer.model or getattr(model, "model", ""),
                "state": state,
                "text_id": text_sha256(text),
                "chars": len(text),
                **checked,
                "usage": answer.usage,
                "footer": s.message("footer"),
                "not_checked_words": s.message("not_checked"),
            }
        )

    @app.post(f"{api}/bill/scenario")
    def bill_scenario(payload: dict = Body(...)) -> Response:  # noqa: B008
        """The confirmed levers, checked again, as the engine's reforms and overrides."""
        s: BillSettings = app.state.bill.settings
        text, state = bill_text(payload, for_model=False)
        picks = payload.get("picks")
        if not isinstance(picks, list):
            raise error(400, "invalid_request", "picks must be a list")
        status, raw = call("GET", f"{api}/scenarios")
        try:
            body = json.loads(raw) if status == 200 else None
        except ValueError:
            body = None
        rows = body.get("scenarios", []) if isinstance(body, dict) else []
        excludes = {
            str(r.get("id")): [str(x) for x in r.get("excludes") or []]
            for r in rows
            if isinstance(r, dict)
        }
        built = build_scenario(picks, BillText(text), s, excludes)
        titles = {
            str(r.get("id")): str(r.get("title") or r.get("id"))
            for r in rows
            if isinstance(r, dict)
        }
        for c in built["conflicts"]:
            c["message"] = s.message(
                "conflict", a=titles.get(c["a"], c["a"]), b=titles.get(c["b"], c["b"])
            )
        return reply({"state": state, "text_id": text_sha256(text), **built})
