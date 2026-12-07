"""Score a bill: the strict reply check, the word-for-word quote check and the scenario.

Plain-language summary
----------------------
The model's reply is never trusted. Three checks run on it, all by script:

1. **Shape** (:func:`validate_reply`). The reply must be one JSON object with a list
   ``mappings`` (and optionally ``not_mapped`` and ``bill_title``). Each mapping is an object
   with exactly the keys ``lever``, ``quote``, ``value`` and ``note`` (``value`` and ``note``
   may be left out or null); ``lever`` must be one of the fixed lever ids; ``quote`` text;
   ``value`` a number, a short numeric text or null. Anything else is rejected and counted;
   more mappings than the limit are dropped and counted.
2. **Quote** (:func:`check_quote`). The quote must be long enough (characters and words, so
   a few common words cannot match by chance) and must be found word for word in the bill
   text (:class:`visionhousing.ask.bill.text.BillText`). Not found: the proposal is kept
   aside as "not checked" and never runs.
3. **Number** (:func:`check_value`). For a lever that takes a number, the model's number is
   used only when the same number is written inside the checked quote (as digits, or as a
   word such as "four") and lies within the lever's bounds. Otherwise the engine's own
   setting is used and the reader is told so.

:func:`check_reply` runs all three and returns what the reader sees.
:func:`build_scenario` turns the levers the reader confirmed (checked again here, because
the browser could send anything) into the engine's reforms and ledger overrides, and names
any two reforms that reach the same lots, which the engine refuses to run together.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from visionhousing.ask.bill.settings import BillSettings, Lever
from visionhousing.ask.bill.text import BillText

__all__ = [
    "Proposal",
    "ReplyError",
    "build_scenario",
    "check_quote",
    "check_reply",
    "check_value",
    "numbers_in",
    "validate_reply",
]

MAPPING_KEYS = frozenset({"lever", "quote", "value", "note"})
TOP_KEYS = frozenset({"mappings", "not_mapped", "bill_title"})
NOT_MAPPED_KEYS = frozenset({"quote", "note"})

_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "seventy-five": 75, "eighty": 80, "ninety": 90, "one hundred": 100, "half": 50,
}  # fmt: skip
"""Number words a bill may use; "half" counts as 50 only for a lever in percent."""

_DIGITS = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![\w])")


class ReplyError(ValueError):
    """The reply is not the expected JSON object at all (nothing can be proposed)."""


@dataclass
class Proposal:
    """One lever proposal after the checks."""

    lever: str
    quote: str
    value: Any = None
    note: str = ""
    checked: bool = False
    reason: str = ""
    bill_words: str = ""
    start: int = -1
    count: int = 0
    value_status: str = "not_asked"
    setting: dict[str, float] = field(default_factory=dict)

    def public(self, levers: Mapping[str, Lever]) -> dict[str, Any]:
        """The proposal as the web page sees it."""
        lever = levers.get(self.lever)
        out: dict[str, Any] = {
            "lever": self.lever,
            "label": lever.label if lever else self.lever,
            "reform": lever.reform if lever else None,
            "checked": self.checked,
            "note": self.note,
        }
        if self.checked:
            out.update(
                {
                    "quote": self.bill_words,
                    "start": self.start,
                    "count": self.count,
                    "value": self.value,
                    "value_status": self.value_status,
                    "setting": dict(self.setting),
                    "engine_note": lever.engine_note if lever else "",
                }
            )
        else:
            out.update({"quote": self.quote, "reason": self.reason})
        return out


def _text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    return value[:limit]


_VALUE = re.compile(r"\d{1,3}(?:,\d{3})*(?:\.\d+)?\s*%?|\d+(?:\.\d+)?\s*%?")
"""A quoted value: a number (thousands commas allowed), optionally a per cent sign."""


def _value_ok(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, int | float):
        return math.isfinite(float(value))
    # At most 24 characters, outer white space stripped before matching: the pattern has
    # no two neighbouring repeats that can share a character, so it runs in linear time.
    return isinstance(value, str) and len(value) <= 24 and bool(_VALUE.fullmatch(value.strip()))


def validate_reply(
    data: Any, settings: BillSettings
) -> tuple[list[Proposal], list[dict[str, str]], dict[str, int]]:
    """Check the reply's shape. Returns (proposals, not_mapped, counts).

    ``counts`` has ``rejected`` (malformed items, unknown levers) and ``over_limit`` (items
    past the limit). Raises :class:`ReplyError` when the reply is not the expected object.
    """
    if not isinstance(data, dict) or not isinstance(data.get("mappings"), list):
        raise ReplyError("the reply has no list of mappings")
    if set(data) - TOP_KEYS:
        raise ReplyError("the reply has keys outside the form")
    max_quote = settings.limit("max_quote_chars")
    max_note = settings.limit("max_note_chars")
    counts = {"rejected": 0, "over_limit": 0}
    items = data["mappings"]
    limit = settings.limit("max_mappings")
    if len(items) > limit:
        counts["over_limit"] = len(items) - limit
        items = items[:limit]
    proposals: list[Proposal] = []
    for item in items:
        if (
            not isinstance(item, dict)
            or set(item) - MAPPING_KEYS
            or not {"lever", "quote"} <= set(item)
            or not isinstance(item.get("lever"), str)
            or settings.lever(item["lever"]) is None
            or not isinstance(item.get("quote"), str)
            or len(item["quote"]) > max_quote * 2
            or not _value_ok(item.get("value"))
            or (item.get("note") is not None and not isinstance(item.get("note"), str))
        ):
            counts["rejected"] += 1
            continue
        proposals.append(
            Proposal(
                lever=item["lever"],
                quote=item["quote"].strip(),
                value=item.get("value"),
                note=_text(item.get("note") or "", max_note) or "",
            )
        )
    not_mapped: list[dict[str, str]] = []
    raw_nm = data.get("not_mapped")
    if raw_nm is not None and not isinstance(raw_nm, list):
        raise ReplyError("not_mapped must be a list")
    for item in (raw_nm or [])[:limit]:
        if isinstance(item, dict) and not set(item) - NOT_MAPPED_KEYS:
            quote, note = _text(item.get("quote"), max_quote), _text(item.get("note"), max_note)
            if quote:
                not_mapped.append({"quote": quote, "note": note or ""})
                continue
        counts["rejected"] += 1
    return proposals, not_mapped, counts


def check_quote(bill: BillText, quote: str, settings: BillSettings) -> tuple[str, list]:
    """``("ok", matches)`` or ``(reason, [])``; reasons: too_short, too_long, not_found."""
    text = " ".join(quote.split())
    if len(text) < settings.limit("min_quote_chars") or len(
        re.findall(r"[A-Za-z0-9]+", text)
    ) < settings.limit("min_quote_words"):
        return "too_short", []
    if len(text) > settings.limit("max_quote_chars"):
        return "too_long", []
    matches = bill.find(text)
    return ("ok", matches) if matches else ("not_found", [])


def numbers_in(text: str, *, percent: bool = False) -> set[float]:
    """Every number written in ``text``: digits (with thousands commas) and number words."""
    found: set[float] = set()
    for m in _DIGITS.finditer(text):
        whole = m.group(1).replace(",", "")
        found.add(float(f"{whole}.{m.group(2)}" if m.group(2) else whole))
    low = " ".join(re.split(r"[\s\-]+", text.lower()))
    for word, number in _WORDS.items():
        if word == "half" and not percent:
            continue
        if re.search(rf"(?<![a-z]){re.escape(word.replace('-', ' '))}(?![a-z])", low):
            found.add(float(number))
    return found


def _as_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value) if math.isfinite(float(value)) else None
    text = str(value).replace(",", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def check_value(lever: Lever, value: Any, quote_words: str) -> tuple[str, Any, dict[str, float]]:
    """The lever's number, checked: ``(status, value, ledger setting)``.

    Status: ``not_asked`` (the lever takes no number), ``none`` (no number proposed),
    ``checked`` (in the quote and in bounds), ``not_checked`` (not in the quote, out of
    bounds, or not a whole number where one is needed). The ledger setting always holds the
    lever's fixed ``set`` values, plus the checked number in the ledger's unit.
    """
    setting = dict(lever.set)
    if lever.value is None:
        return "not_asked", None, setting
    number = _as_number(value)
    if number is None:
        return "none", None, setting
    v = lever.value
    percent = v.unit == "percent"
    in_quote = any(abs(number - n) < 1e-9 for n in numbers_in(quote_words, percent=percent))
    whole = not v.integer or float(number).is_integer()
    if in_quote and whole and v.low <= number <= v.high:
        setting[v.ledger] = round(number * v.scale, 9)
        shown = int(number) if float(number).is_integer() else number
        return "checked", shown, setting
    return "not_checked", None, setting


def check_reply(data: Any, bill: BillText, settings: BillSettings) -> dict[str, Any]:
    """Shape, quote and number checks on one reply; what the reader sees.

    Returns ``{"proposals": [...checked...], "not_checked": [...], "not_mapped": [...],
    "rejected": n, "over_limit": n, "duplicates": n}``. Only the first checked proposal of a
    lever is kept; later ones count as duplicates.
    """
    proposals, not_mapped, counts = validate_reply(data, settings)
    levers = {lv.id: lv for lv in settings.levers}
    kept: list[Proposal] = []
    aside: list[Proposal] = []
    seen: set[str] = set()
    duplicates = 0
    for p in proposals:
        reason, matches = check_quote(bill, p.quote, settings)
        if reason != "ok":
            p.reason = reason
            aside.append(p)
            continue
        if p.lever in seen:
            duplicates += 1
            continue
        seen.add(p.lever)
        p.checked = True
        p.start, p.count = matches[0].start, len(matches)
        p.bill_words = bill.original(matches[0])
        p.value_status, p.value, p.setting = check_value(levers[p.lever], p.value, p.bill_words)
        kept.append(p)
    order = {lv.id: i for i, lv in enumerate(settings.levers)}
    kept.sort(key=lambda p: (order[p.lever], p.start))
    return {
        "proposals": [p.public(levers) for p in kept],
        "not_checked": [p.public(levers) for p in aside],
        "not_mapped": not_mapped,
        "rejected": counts["rejected"],
        "over_limit": counts["over_limit"],
        "duplicates": duplicates,
    }


def build_scenario(
    picks: Sequence[Mapping[str, Any]],
    bill: BillText,
    settings: BillSettings,
    excludes: Mapping[str, Iterable[str]],
) -> dict[str, Any]:
    """The engine scenario for the levers the reader confirmed, each checked again.

    Args:
        picks: ``[{lever, quote, value}]`` as the browser sends them.
        bill: The bill text the quotes must be found in.
        settings: Levers and limits.
        excludes: Reform id -> reform ids it cannot run with (the app's ``/scenarios``).

    Returns:
        ``{"reforms": [...], "overrides": {...}, "picks": [...], "dropped": [...],
        "conflicts": [...]}``. A pick whose quote is not found, or whose lever is unknown, is
        dropped. Two picks of one lever keep the first. Overrides from two levers on the same
        ledger id keep the first lever's (catalogue order).
    """
    levers = {lv.id: lv for lv in settings.levers}
    order = {lv.id: i for i, lv in enumerate(settings.levers)}
    kept: list[Proposal] = []
    dropped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in list(picks)[: settings.limit("max_mappings")]:
        if not isinstance(raw, Mapping) or not isinstance(raw.get("lever"), str):
            dropped.append({"lever": None, "reason": "malformed"})
            continue
        lever = levers.get(raw["lever"])
        quote = raw.get("quote")
        if lever is None or not isinstance(quote, str) or not _value_ok(raw.get("value")):
            dropped.append({"lever": str(raw["lever"])[:48], "reason": "malformed"})
            continue
        reason, matches = check_quote(bill, quote, settings)
        if reason != "ok":
            dropped.append({"lever": lever.id, "reason": reason})
            continue
        if lever.id in seen:
            continue
        seen.add(lever.id)
        p = Proposal(lever=lever.id, quote=quote, checked=True)
        p.start, p.count = matches[0].start, len(matches)
        p.bill_words = bill.original(matches[0])
        p.value_status, p.value, p.setting = check_value(lever, raw.get("value"), p.bill_words)
        kept.append(p)
    kept.sort(key=lambda p: order[p.lever])
    reforms: list[str] = []
    overrides: dict[str, float] = {}
    for p in kept:
        reform = levers[p.lever].reform
        if reform not in reforms:
            reforms.append(reform)
        for key, value in p.setting.items():
            overrides.setdefault(key, value)
    conflicts = []
    for i, a in enumerate(reforms):
        for b in reforms[i + 1 :]:
            if b in set(excludes.get(a, ())) or a in set(excludes.get(b, ())):
                conflicts.append({"a": a, "b": b})
    return {
        "reforms": reforms,
        "overrides": overrides,
        "picks": [p.public(levers) for p in kept],
        "dropped": dropped,
        "conflicts": conflicts,
    }
