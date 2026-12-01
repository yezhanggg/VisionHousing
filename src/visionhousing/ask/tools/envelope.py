"""The one shape of every Ask tool result (the *envelope*): build it, check it, trim it.

Plain-language summary
----------------------
Every tool hands the model a plain dictionary of the same shape:

``status``
    ``ok``, ``not_found`` (the tool's data has no answer), ``unavailable`` (the tool could
    not read it) or ``busy`` (the run is still working).
``facts``
    Records copied from the engine: a label, the engine's own rounded text (``shown``),
    either the three percentiles ``p10``/``p50``/``p90`` or one ``value`` (never both, never a
    lone middle value), unit, period, formula, assumption ids, source ids, data tier.
``run``
    The run the facts came from: run id, seed, draws, the three fingerprints.
``sources``
    Sources the model may cite: id, title, link, date.
``notes``, ``say_exactly``, ``how_to_answer``
    Plain sentences: context, the exact words to use when there is no answer
    ("Not in this tool's data."), and instructions such as "This is a check on the baseline,
    not the estimate."

A tool never works out a number; it copies records. :func:`check_envelope` lists what is
wrong with a result (the tests run it on every tool), and :func:`trim` shortens a result to
the size limit by dropping rows from the end and saying how many were left out.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable, Mapping
from typing import Any

__all__ = [
    "FACT_KEYS",
    "NOT_FOUND_TEXT",
    "STATUSES",
    "TOP_KEYS",
    "busy",
    "check_envelope",
    "envelope",
    "envelope_for_status",
    "fact",
    "not_found",
    "size",
    "source",
    "trim",
    "unavailable",
]

STATUSES = ("ok", "not_found", "unavailable", "busy")
"""The four result states."""

TOP_KEYS = ("status", "facts", "run", "sources", "notes", "say_exactly", "how_to_answer")
"""The envelope's keys, in order."""

FACT_KEYS = (
    "record_id", "label", "shown", "p10", "p50", "p90", "value", "unit", "period",
    "formula", "assumption_ids", "source_ids", "tier",
)  # fmt: skip
"""A fact's keys, in order."""

NOT_FOUND_TEXT = "Not in this tool's data."
"""Default ``say_exactly`` words of a not-found result (the prompt file has the same words)."""

_RANGE = ("p10", "p50", "p90")


def _strings(items: Iterable[Any]) -> list[str]:
    return [str(x) for x in items if x is not None and str(x) != ""]


def fact(
    label: str,
    *,
    record_id: str | None = None,
    shown: str | None = None,
    p10: float | None = None,
    p50: float | None = None,
    p90: float | None = None,
    value: Any = None,
    unit: str | None = None,
    period: str | None = None,
    formula: str | None = None,
    assumption_ids: Iterable[str] = (),
    source_ids: Iterable[str] = (),
    tier: int | None = None,
) -> dict[str, Any]:
    """One fact row, copied from an engine record (pass its values as they are)."""
    return {
        "record_id": record_id,
        "label": str(label),
        "shown": shown,
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "value": value,
        "unit": unit,
        "period": period,
        "formula": formula,
        "assumption_ids": _strings(assumption_ids),
        "source_ids": _strings(source_ids),
        "tier": tier,
    }


def source(id: str, title: str, url: str | None = None, date: str | None = None) -> dict[str, Any]:
    """One citable source."""
    return {"id": str(id), "title": str(title), "url": url, "date": date}


def envelope(
    status: str,
    *,
    facts: Iterable[Mapping[str, Any]] = (),
    run: Mapping[str, Any] | None = None,
    sources: Iterable[Mapping[str, Any]] = (),
    notes: Iterable[str] = (),
    say_exactly: str | None = None,
    how_to_answer: Iterable[str] = (),
) -> dict[str, Any]:
    """Build a result. A ``not_found`` result gets :data:`NOT_FOUND_TEXT` unless told otherwise."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    if status == "not_found" and not say_exactly:
        say_exactly = NOT_FOUND_TEXT
    return {
        "status": status,
        "facts": [dict(f) for f in facts],
        "run": dict(run) if run is not None else None,
        "sources": [dict(s) for s in sources],
        "notes": _strings(notes),
        "say_exactly": say_exactly,
        "how_to_answer": _strings(how_to_answer),
    }


def not_found(say_exactly: str = NOT_FOUND_TEXT, notes: Iterable[str] = ()) -> dict[str, Any]:
    """The tool's data has no answer; the model must say ``say_exactly``."""
    return envelope("not_found", say_exactly=say_exactly, notes=notes)


def busy(
    notes: Iterable[str] = ("The run is still working. Ask again shortly.",),
) -> dict[str, Any]:
    """The run behind the answer is still working (queue full or past the time limit)."""
    return envelope("busy", notes=notes)


def unavailable(notes: Iterable[str] = ("The tool could not read this.",)) -> dict[str, Any]:
    """The tool could not read its data."""
    return envelope("unavailable", notes=notes)


def envelope_for_status(status: int, body: Any) -> dict[str, Any] | None:
    """Turn a non-200 reply of an app address into a result; ``None`` for a 200.

    404 -> ``not_found``; 503 (busy) and 504 (time limit) -> ``busy``; anything else ->
    ``unavailable``. The reply's own plain ``message`` goes in the notes.
    """
    if status == 200:
        return None
    message = body.get("message") if isinstance(body, dict) else None
    notes = [str(message)] if message else []
    if status == 404:
        return not_found(notes=notes)
    if status in (503, 504):
        return busy(notes=notes or ["The run is still working. Ask again shortly."])
    return unavailable(notes=notes or [f"The address answered {status}."])


def _is_number(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def check_envelope(env: Any) -> list[str]:
    """Everything wrong with a result, as plain lines; an empty list means it is valid."""
    if not isinstance(env, dict):
        return ["the result is not a mapping"]
    problems: list[str] = []
    extra = sorted(set(env) - set(TOP_KEYS))
    if extra:
        problems.append(f"unknown keys: {', '.join(map(str, extra))}")
    for key in TOP_KEYS:
        if key not in env:
            problems.append(f"missing key: {key}")
    status = env.get("status")
    if status not in STATUSES:
        problems.append(f"status must be one of {', '.join(STATUSES)}")
    for key in ("facts", "sources", "notes", "how_to_answer"):
        if key in env and not isinstance(env[key], list):
            problems.append(f"{key} must be a list")
    for key in ("notes", "how_to_answer"):
        if isinstance(env.get(key), list) and not all(isinstance(x, str) for x in env[key]):
            problems.append(f"{key} must hold text only")
    for i, f in enumerate(env.get("facts") or []):
        if not isinstance(f, dict):
            problems.append(f"fact {i} is not a mapping")
            continue
        if not f.get("label"):
            problems.append(f"fact {i} has no label")
        bad = sorted(set(f) - set(FACT_KEYS))
        if bad:
            problems.append(f"fact {i} has unknown keys: {', '.join(map(str, bad))}")
        given = [k for k in _RANGE if f.get(k) is not None]
        if given and len(given) != 3:
            problems.append(f"fact {i} must give p10, p50 and p90 together (never a lone middle)")
        if given and not all(_is_number(f[k]) for k in given):
            problems.append(f"fact {i} percentiles must be numbers")
        if given and f.get("value") is not None:
            problems.append(f"fact {i} gives both a range and a value")
        for key in ("assumption_ids", "source_ids"):
            if key in f and not (
                isinstance(f[key], list) and all(isinstance(x, str) for x in f[key])
            ):
                problems.append(f"fact {i} {key} must be a list of text")
    for i, s in enumerate(env.get("sources") or []):
        if not isinstance(s, dict) or not s.get("id"):
            problems.append(f"source {i} needs an id")
    run = env.get("run")
    if run is not None and not (isinstance(run, dict) and run.get("run_id")):
        problems.append("run must be a mapping with a run_id, or null")
    if status == "not_found" and not env.get("say_exactly"):
        problems.append("a not_found result needs say_exactly")
    if status == "busy" and not env.get("notes"):
        problems.append("a busy result needs a note")
    try:
        json.dumps(env, allow_nan=False)
    except (TypeError, ValueError):
        problems.append("the result is not plain JSON")
    return problems


def size(env: Any) -> int:
    """Characters of the result as sent to the model (compact JSON)."""
    return len(json.dumps(env, ensure_ascii=False, separators=(",", ":"), default=str))


def trim(
    env: dict[str, Any], max_chars: int, more_rows: str = "{n} more rows not shown."
) -> dict[str, Any]:
    """A copy of ``env`` no longer than ``max_chars``.

    Facts are dropped from the end, then sources, then notes are shortened. A note says how
    many rows were left out.
    """
    if size(env) <= max_chars:
        return env
    out = copy.deepcopy(env)
    out.setdefault("notes", [])
    dropped = 0
    note_at = len(out["notes"])
    out["notes"].append(more_rows.format(n=0))

    def fits() -> bool:
        out["notes"][note_at] = more_rows.format(n=dropped)
        return size(out) <= max_chars

    for key in ("facts", "sources"):
        rows = out.get(key) or []
        while rows and not fits():
            rows.pop()
            dropped += 1
    if not fits():
        out["how_to_answer"] = [h[:200] for h in out.get("how_to_answer") or []]
        out["notes"] = [n[:200] for n in out["notes"]]
    if not fits():  # last resort: keep only what the model must have
        out = {
            **envelope(out["status"], say_exactly=out.get("say_exactly"), run=None),
            "notes": [more_rows.format(n=dropped)],
        }
        if out["status"] == "not_found" and not out["say_exactly"]:
            out["say_exactly"] = NOT_FOUND_TEXT
    return out
