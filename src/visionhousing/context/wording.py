"""Banned words: context text describes places and never claims a cause, a rank of merit or a price.

Plain-language summary
----------------------
A background fact can easily be read as more than it is. "Gross rent yield"
is not a cap rate; a share of home-purchase loans for investment properties is
not the share of homes bought by large investors; two measures that move
together across counties do not show that one causes the other. So some words
never appear in context text. The lists live in
``assumptions/context/settings.yaml`` (``wording``):

- ``everywhere``: words of merit or cause ("score", "best", "drives",
  "causes", "predicts"), banned in every field, caveats included;
- ``outside_caveats``: "cap rate" and "institutional", allowed only in a
  caveat, where the text says what the value is not ("Not a cap rate: ...");
- ``patterns``: words of effect ("effect", "impact", "leads to", "because"),
  also banned in the text of a pattern.

:func:`banned_hits` returns the banned words found in one text;
:func:`scan_payload` walks a whole reply (any JSON-like value) and returns
every hit with its path, treating fields named ``caveat`` or ``caveats`` as
caveats. The registry loader, the builder and the tests all use them.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

__all__ = ["CAVEAT_KEYS", "banned_hits", "scan_payload"]

CAVEAT_KEYS = frozenset({"caveat", "caveats"})
"""Field names whose text is a caveat (where "cap rate" may appear, as a denial)."""


@lru_cache(maxsize=32)
def _compile(words: tuple[str, ...]) -> re.Pattern[str] | None:
    if not words:
        return None
    return re.compile(r"\b(?:" + "|".join(f"(?:{w})" for w in words) + r")\b", re.IGNORECASE)


def _lists(settings: dict[str, Any] | None) -> dict[str, tuple[str, ...]]:
    if settings is None:
        from visionhousing.context.schema import load_settings

        settings = load_settings()
    wording = settings.get("wording") or {}
    return {k: tuple(wording.get(k) or ()) for k in ("everywhere", "outside_caveats", "patterns")}


def banned_hits(
    text: str,
    *,
    caveat: bool = False,
    pattern: bool = False,
    settings: dict[str, Any] | None = None,
) -> list[str]:
    """Return the banned words found in ``text`` (empty when it is clean).

    Args:
        text: The text to check.
        caveat: True when the text is a caveat (the ``outside_caveats`` list is allowed).
        pattern: True when the text describes a pattern (the ``patterns`` list is banned too).
        settings: Context settings (default: ``assumptions/context/settings.yaml``).
    """
    lists = _lists(settings)
    words = lists["everywhere"]
    if not caveat:
        words += lists["outside_caveats"]
    if pattern:
        words += lists["patterns"]
    rx = _compile(words)
    return [m.group(0) for m in rx.finditer(text)] if rx else []


def scan_payload(
    payload: Any,
    *,
    pattern: bool = False,
    settings: dict[str, Any] | None = None,
    path: str = "",
) -> list[str]:
    """Every banned word in a reply, as ``"path: word"`` (fields named caveat count as caveats).

    Keys are not checked, only text values, so an indicator id is never flagged.
    """
    hits: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            sub = f"{path}.{key}" if path else str(key)
            if key in CAVEAT_KEYS:
                texts = value if isinstance(value, list) else [value]
                for t in texts:
                    if isinstance(t, str):
                        hits += [
                            f"{sub}: {w}"
                            for w in banned_hits(t, caveat=True, pattern=pattern, settings=settings)
                        ]
                continue
            hits += scan_payload(value, pattern=pattern, settings=settings, path=sub)
    elif isinstance(payload, list | tuple):
        for i, value in enumerate(payload):
            hits += scan_payload(value, pattern=pattern, settings=settings, path=f"{path}[{i}]")
    elif isinstance(payload, str):
        hits += [f"{path}: {w}" for w in banned_hits(payload, pattern=pattern, settings=settings)]
    return hits
