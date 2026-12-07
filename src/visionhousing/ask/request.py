"""The checks every Ask request gets, shared by the server and the hosted site's function.

Plain-language summary
----------------------
An ask carries the person's turns and the view on screen. Both reach the model provider, so
both are checked by shape before anything else happens:

- :func:`check_messages`: 1 to ``max_past_turns + 1`` turns, each ``user`` or ``assistant``
  text of the allowed length; the last one is the question.
- :func:`check_context`: the state, reforms, preset, overrides, screen, place code and county,
  each by shape (the same checks as ``POST /answer``), so no free text from the request
  reaches the model's context block.
- :func:`state_row`: the state's name and thin-data flag, read through the tools' own reader.

They live here, with no web framework imported, so the local server
(:mod:`visionhousing.ask.routes`) and the hosted site's function
(:mod:`visionhousing.ask.hosted`) run exactly the same checks.
"""

from __future__ import annotations

import re
import string
from typing import Any

from visionhousing.ask.settings import AskSettings
from visionhousing.ask.tools.registry import ToolContext

__all__ = ["ROLES", "check_context", "check_messages", "state_row"]

REFORM = re.compile(r"[a-z0-9_]{1,40}")
STATE = re.compile(r"[A-Za-z]{2}")
PARAM = re.compile(r"[a-z0-9_]{0,32}")
COUNTY = re.compile(r"(?:\d{5})?")
_KEY_ALPHABET = frozenset(string.ascii_lowercase + string.digits + "_")
"""An override key is ``[a-z][a-z0-9_]*(?:\\.[a-z0-9_]+){0,3}``, checked part by part below."""
OVERRIDE_VALUE = re.compile(r"[lch]|-?\d{1,9}(?:\.\d{1,6})?")
KEY_CHARS, VALUE_CHARS = 64, 16
"""Override shapes: the same as the web app's address reader (``web/js/state/codec.js``)."""
ROLES = ("user", "assistant")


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


def _override_key_ok(key: str) -> bool:
    """A ledger id: 1 to 4 dot-separated parts of ``a-z0-9_``, the first starting a-z.

    Checked with set lookups, not a regular expression, so the time is linear in the
    (already length-limited) key whatever the caller sends.
    """
    parts = key.split(".")
    return (
        len(parts) <= 4
        and "a" <= key[:1] <= "z"
        and all(part and set(part) <= _KEY_ALPHABET for part in parts)
    )


def _override_ok(key: Any, value: Any) -> bool:
    if not isinstance(key, str) or len(key) > KEY_CHARS or not _override_key_ok(key):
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


def state_row(tc: ToolContext) -> tuple[str, bool]:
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
