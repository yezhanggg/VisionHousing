"""Score a bill: limits, official sources, levers and words, read from ``bill_score.yaml``.

Plain-language summary
----------------------
:func:`load_bill_settings` reads ``assumptions/ask/bill_score.yaml`` into one
:class:`BillSettings` object and checks its shape: every source has a host and a robots
verdict, every lever names a reform, a fixed setting (``set``) or a bounded value read from
the bill (``value``) names a ledger id. Nothing here is a number about housing: the numbers
are request limits, lever bounds and fixed lever settings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ask.settings import ASK_DIR

__all__ = ["BILL_FILE", "BillSettings", "Lever", "LeverValue", "Source", "load_bill_settings"]

BILL_FILE = "bill_score.yaml"
"""The file under ``assumptions/ask/`` that holds this feature's settings."""

LEDGER_ID = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+){1,3}")
LEVER_ID = re.compile(r"[a-z][a-z0-9_]{1,48}")
STATE = re.compile(r"[A-Z]{2}")


class BillSettingsError(ValueError):
    """``bill_score.yaml`` is missing a value or has one of the wrong kind."""


@dataclass(frozen=True)
class LeverValue:
    """A lever setting read from the bill: ledger id, unit, bounds, whole number or not, scale."""

    ledger: str
    unit: str
    low: float
    high: float
    integer: bool
    scale: float


@dataclass(frozen=True)
class Lever:
    """One engine lever a provision can map to."""

    id: str
    label: str
    reform: str
    meaning: str
    engine_note: str
    set: dict[str, float] = field(default_factory=dict)
    value: LeverValue | None = None

    def public(self) -> dict[str, Any]:
        """The lever as the web page sees it."""
        value = None
        if self.value is not None:
            value = {"unit": self.value.unit, "low": self.value.low, "high": self.value.high}
        return {
            "id": self.id,
            "label": self.label,
            "reform": self.reform,
            "meaning": self.meaning,
            "engine_note": self.engine_note,
            "value": value,
        }


@dataclass(frozen=True)
class Source:
    """One official legislature site."""

    state: str
    name: str
    host: str
    paths: tuple[str, ...]
    gap_seconds: float
    fetch: bool
    robots: str
    example: str
    examples: tuple[dict[str, str], ...]

    def public(self) -> dict[str, Any]:
        """The source as the web page sees it."""
        return {
            "state": self.state,
            "name": self.name,
            "host": self.host,
            "fetch": self.fetch,
            "robots": self.robots,
            "example": self.example,
            "examples": [dict(e) for e in self.examples],
        }


@dataclass(frozen=True)
class BillSettings:
    """Everything "Score a bill" reads from ``bill_score.yaml``."""

    limits: dict[str, float]
    sources: tuple[Source, ...]
    levers: tuple[Lever, ...]
    prompt: dict[str, str]
    messages: dict[str, str]

    def limit(self, key: str) -> int:
        """One whole-number limit."""
        return int(self.limits[key])

    def lever(self, lever_id: str) -> Lever | None:
        """The lever with this id, or ``None``."""
        return next((lv for lv in self.levers if lv.id == lever_id), None)

    def source_for(self, state: str) -> Source | None:
        """The official source of one state, or ``None``."""
        return next((s for s in self.sources if s.state == state), None)

    def message(self, key: str, **fill: Any) -> str:
        """One plain message, with ``{name}`` filled."""
        text = self.messages[key]
        return text.format(**fill) if fill else text


def _need(data: dict[str, Any], key: str, kind: type | tuple[type, ...], where: str) -> Any:
    if not isinstance(data, dict) or key not in data:
        raise BillSettingsError(f"{where}: missing {key}")
    value = data[key]
    if isinstance(value, bool) and kind is not bool:
        raise BillSettingsError(f"{where}: {key} has the wrong kind")
    if not isinstance(value, kind):
        raise BillSettingsError(f"{where}: {key} has the wrong kind")
    return value


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise BillSettingsError(f"{where} must be a number")
    return float(value)


def _lever(raw: dict[str, Any]) -> Lever:
    lid = _need(raw, "id", str, "lever")
    where = f"lever {lid}"
    if not LEVER_ID.fullmatch(lid):
        raise BillSettingsError(f"{where}: id must be lower-case letters, digits and _")
    fixed = raw.get("set") or {}
    if not isinstance(fixed, dict) or not all(LEDGER_ID.fullmatch(str(k)) for k in fixed):
        raise BillSettingsError(f"{where}: set must map ledger ids to numbers")
    value = None
    if raw.get("value") is not None:
        v = raw["value"]
        bounds = _need(v, "bounds", list, where)
        if len(bounds) != 2:
            raise BillSettingsError(f"{where}: bounds must be [low, high]")
        low, high = _number(bounds[0], where), _number(bounds[1], where)
        if low > high:
            raise BillSettingsError(f"{where}: bounds low is above high")
        ledger = _need(v, "ledger", str, where)
        if not LEDGER_ID.fullmatch(ledger):
            raise BillSettingsError(f"{where}: value.ledger must be a ledger id")
        value = LeverValue(
            ledger=ledger,
            unit=_need(v, "unit", str, where),
            low=low,
            high=high,
            integer=bool(v.get("integer", False)),
            scale=_number(v.get("scale", 1), where),
        )
    return Lever(
        id=lid,
        label=_need(raw, "label", str, where),
        reform=_need(raw, "reform", str, where),
        meaning=" ".join(_need(raw, "meaning", str, where).split()),
        engine_note=" ".join(_need(raw, "engine_note", str, where).split()),
        set={str(k): _number(x, where) for k, x in fixed.items()},
        value=value,
    )


def _source(raw: dict[str, Any]) -> Source:
    state = _need(raw, "state", str, "source")
    where = f"source {state}"
    if not STATE.fullmatch(state):
        raise BillSettingsError(f"{where}: state must be a two-letter code")
    host = _need(raw, "host", str, where)
    paths = tuple(str(p) for p in raw.get("paths") or [])
    if not all(p.startswith("/") for p in paths):
        raise BillSettingsError(f"{where}: every path starts with /")
    examples = tuple(
        {"label": str(e["label"]), "url": str(e["url"])}
        for e in raw.get("examples") or []
        if isinstance(e, dict) and "label" in e and "url" in e
    )
    return Source(
        state=state,
        name=_need(raw, "name", str, where),
        host=host,
        paths=paths,
        gap_seconds=max(1.0, _number(_need(raw, "gap_seconds", (int, float), where), where)),
        fetch=bool(_need(raw, "fetch", bool, where)),
        robots=" ".join(_need(raw, "robots", str, where).split()),
        example=str(raw.get("example") or ""),
        examples=examples,
    )


def load_bill_settings(folder: Path | str | None = None) -> BillSettings:
    """Read ``bill_score.yaml`` from ``folder`` (default ``assumptions/ask``).

    Raises:
        BillSettingsError: The file is missing, or a value is missing or of the wrong kind.
    """
    path = Path(folder or ASK_DIR) / BILL_FILE
    if not path.is_file():
        raise BillSettingsError(f"missing settings file: {BILL_FILE}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise BillSettingsError(f"{BILL_FILE} must hold a mapping")
    limits = {
        str(k): _number(v, f"limit {k}") for k, v in _need(data, "limits", dict, "file").items()
    }
    levers = tuple(_lever(x) for x in _need(data, "levers", list, "file"))
    if len({lv.id for lv in levers}) != len(levers):
        raise BillSettingsError("lever ids must be unique")
    sources = tuple(_source(x) for x in _need(data, "sources", list, "file"))
    prompt = {str(k): str(v) for k, v in _need(data, "prompt", dict, "file").items()}
    messages = {
        str(k): " ".join(str(v).split()) for k, v in _need(data, "messages", dict, "file").items()
    }
    for key in (
        "max_text_chars", "max_paste_chars", "min_text_chars", "max_output_tokens",
        "max_mappings", "min_quote_chars", "min_quote_words", "max_quote_chars",
        "max_note_chars", "fetches_per_window", "max_page_bytes", "fetch_timeout_seconds",
        "fetch_cache_entries",
    ):  # fmt: skip
        if key not in limits or limits[key] < 1:
            raise BillSettingsError(f"limit {key} must be at least 1")
    return BillSettings(
        limits=limits, sources=sources, levers=levers, prompt=prompt, messages=messages
    )
