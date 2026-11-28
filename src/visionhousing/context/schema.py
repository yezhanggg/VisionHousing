"""The context contract: indicator registry, settings and the columns of every context table.

Plain-language summary
----------------------
The state context layer shows background facts (migration, jobs at large firms,
home-purchase loans, prices and rents, sun and shade). This module fixes what a
context fact must say about itself, so every builder writes the same shape and
every screen reads it the same way.

**The indicator registry** (``assumptions/context/indicators.yaml``): one checked
entry per indicator, with its title, unit, group, levels, source ids, period,
formula, denominator, caveat, basis (observed or modeled), label, thin-data rule,
whether it reaches the static site, and the module that builds it. Every entry
says ``feeds_model: false``; any other value stops the load. Every source id must
be in the main source registry (``data/sources.yaml``), which gives its licence.
Only a file marked ``synthetic: true`` (the Testland example) may list its own
made-up sources.

**The tables** in ``data/context/<ST>/`` are long tables, one row per value:

==============  ==============================================================
column          meaning
==============  ==============================================================
``indicator``   registry id
``level``       ``state``, ``county`` or ``tract``
``geoid``       Census code of the place (2, 5 or 11 digits)
``period``      the years the value covers (its vintage), for example ``2020-2024``
``value``       the number, blank when the value state says there is none
``low/high``    a range around it (required for modeled values)
``moe``         the publisher's margin of error, if any
``value_state`` ``observed`` or one of the six value states (``true_zero``,
                ``missing``, ``suppressed``, ``imputed``, ``not_applicable``,
                ``feed_failure``); a gap is never written as zero
``label``       ``proxy``, ``floor``, ``at_least``, ``assumed`` or blank
``basis``       ``observed`` (the publisher measured it) or ``modeled``
``n``           the count it is built from (loans, filers, homes), if any
``window``      years pooled to reach the thin-data count, if pooled
``coverage``    share (0-1) of the place the value covers, if partial
``thin``        ``1`` when the count stayed under the thin-data rule
``source_ids``  the sources this row used, separated by ``;``
==============  ==============================================================

``flows_county`` (local app only) has one row per flow between two counties.

:func:`load_registry` reads and checks a registry; :func:`load_settings` reads
the settings; :func:`check_row` checks one table row against the contract.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from visionhousing.intake.value_state import OBSERVED, VALUE_STATES
from visionhousing.ledger.loader import ROOT

__all__ = [
    "BASES",
    "COLUMNS",
    "CONTEXT_ASSUMPTIONS",
    "FLOW_COLUMNS",
    "LABELS",
    "LEVELS",
    "REGISTRY_PATH",
    "STATES_WITH_VALUE",
    "ContextError",
    "Indicator",
    "Registry",
    "SourceInfo",
    "ThinData",
    "check_flow",
    "check_row",
    "load_registry",
    "load_settings",
]

CONTEXT_ASSUMPTIONS = ROOT / "assumptions" / "context"
"""The context settings folder (left out of every run fingerprint)."""
REGISTRY_PATH = CONTEXT_ASSUMPTIONS / "indicators.yaml"
SETTINGS_PATH = CONTEXT_ASSUMPTIONS / "settings.yaml"

LEVELS = ("state", "county", "tract")
GEOID_DIGITS = {"state": 2, "county": 5, "tract": 11}
BASES = ("observed", "modeled")
LABELS = ("", "proxy", "floor", "at_least", "assumed")
STATES_WITH_VALUE = (OBSERVED, "true_zero", "imputed")
"""Value states that carry a number; every other state leaves ``value`` blank."""

COLUMNS = (
    "indicator",
    "level",
    "geoid",
    "period",
    "value",
    "low",
    "high",
    "moe",
    "value_state",
    "label",
    "basis",
    "n",
    "window",
    "coverage",
    "thin",
    "source_ids",
)
"""Columns of ``context_county``, ``context_tract`` and ``US/context_state``, in order."""

FLOW_COLUMNS = (
    "indicator",
    "origin",
    "destination",
    "period",
    "value",
    "value_state",
    "n",
    "source_ids",
)
"""Columns of ``flows_county`` (one row per flow; local app only)."""

ID = r"^[a-z][a-z0-9_]*$"
MODULE = r"^visionhousing\.context\.indicators\.[a-z][a-z0-9_]*$"


class ContextError(ValueError):
    """A registry, settings file or table row breaks the context contract."""


class ThinData(BaseModel):
    """The thin-data rule: pool more years until the count reaches ``min_count``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_count: int = Field(ge=1)
    windows: tuple[int, ...] = Field(min_length=1)

    @field_validator("windows")
    @classmethod
    def _increasing(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if any(w < 1 for w in value) or list(value) != sorted(set(value)):
            raise ValueError("windows must be distinct whole years, smallest first")
        return value


class Indicator(BaseModel):
    """One registry entry. Field meanings are in ``docs/modules/context.md``."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    id: str = Field(pattern=ID)
    title: str = Field(min_length=3)
    what: str = Field(min_length=10)
    unit: str = Field(min_length=2)
    group: str = Field(pattern=ID)
    levels: tuple[Literal["state", "county", "tract"], ...] = Field(min_length=1)
    sources: tuple[str, ...] = Field(min_length=1)
    period: str = Field(min_length=4)
    formula: str = Field(min_length=3)
    denominator: str = ""
    caveat: str = ""
    feeds_model: Literal[False]
    basis: Literal["observed", "modeled"] = "observed"
    label: Literal["", "proxy", "floor", "at_least", "assumed"] = ""
    thin_data: ThinData | None = None
    static: bool = True
    module: str = Field(pattern=MODULE)

    @property
    def text_fields(self) -> dict[str, str]:
        """Every field shown to a reader, by name (the wording test reads these)."""
        return {
            "title": self.title,
            "what": self.what,
            "unit": self.unit,
            "period": self.period,
            "formula": self.formula,
            "denominator": self.denominator,
            "caveat": self.caveat,
        }


@dataclass(frozen=True)
class SourceInfo:
    """What a record needs to say about one source: its name, publisher and licence."""

    id: str
    name: str
    publisher: str
    licence: str
    synthetic: bool = False


@dataclass(frozen=True)
class Registry:
    """A checked indicator registry.

    Attributes:
        path: The file it was read from.
        indicators: Entries by id, in file order.
        sources: Every source an entry names, by id.
        synthetic: True for a made-up example registry (Testland).
        sha256: Fingerprint of the file's bytes (stored in each build's manifest).
    """

    path: Path
    indicators: dict[str, Indicator]
    sources: dict[str, SourceInfo]
    synthetic: bool = False
    sha256: str = ""
    by_module: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def __iter__(self):
        """Iterate over the entries in file order."""
        return iter(self.indicators.values())


@lru_cache(maxsize=8)
def _settings(path: str, stamp: tuple[int, int]) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ContextError(f"{path}: settings must be a mapping")
    for key in ("badge", "not_built", "suppress_below", "thin_data", "groups", "wording"):
        if key not in data:
            raise ContextError(f"{path}: missing setting '{key}'")
    ThinData.model_validate(data["thin_data"])
    return data


def load_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/settings.yaml`` (cached until the file changes)."""
    p = Path(path) if path is not None else SETTINGS_PATH
    st = p.stat()
    return _settings(str(p), (st.st_size, st.st_mtime_ns))


def _main_sources() -> dict[str, SourceInfo]:
    from visionhousing.data.registry import load_registry as load_sources

    return {s.id: SourceInfo(s.id, s.name, s.publisher, s.licence) for s in load_sources().values()}


def load_registry(
    path: Path | str | None = None, *, settings: dict[str, Any] | None = None
) -> Registry:
    """Read and check an indicator registry.

    Args:
        path: The registry file (default ``assumptions/context/indicators.yaml``).
        settings: Context settings (default :func:`load_settings`).

    Returns:
        The checked :class:`Registry`.

    Raises:
        ContextError: A field is wrong or missing, an id repeats, a group or source
            is unknown, ``feeds_model`` is not false, or a text field uses a banned word.
    """
    from visionhousing.context.wording import banned_hits

    p = Path(path) if path is not None else REGISTRY_PATH
    raw = p.read_bytes()
    data = yaml.safe_load(raw) or {}
    if not isinstance(data, dict) or not isinstance(data.get("indicators"), list):
        raise ContextError(f"{p}: registry must be a mapping with an 'indicators' list")
    settings = settings if settings is not None else load_settings()
    synthetic = data.get("synthetic", False) is True
    own = data.get("sources")
    if own is not None and not synthetic:
        raise ContextError(
            f"{p}: only a synthetic example registry may list its own sources; "
            "register real sources in src/visionhousing/data/sources.yaml"
        )
    known = (
        {
            s["id"]: SourceInfo(s["id"], s["name"], s["publisher"], s["licence"], True)
            for s in own or []
        }
        if synthetic
        else _main_sources()
    )
    groups = set(settings["groups"])
    indicators: dict[str, Indicator] = {}
    by_module: dict[str, list[str]] = {}
    for index, entry in enumerate(data["indicators"]):
        ident = entry.get("id") if isinstance(entry, dict) else None
        label = f"indicator '{ident}'" if ident else f"indicator #{index + 1}"
        try:
            ind = Indicator.model_validate(entry)
        except ValidationError as err:
            problems = "; ".join(
                f"{'.'.join(str(x) for x in e['loc']) or 'entry'}: {e['msg']}" for e in err.errors()
            )
            raise ContextError(f"{p}: {label}: {problems}") from None
        if ind.id in indicators:
            raise ContextError(f"{p}: {label}: duplicate id")
        if ind.group not in groups:
            raise ContextError(f"{p}: {label}: group '{ind.group}' is not in settings.yaml")
        missing = [s for s in ind.sources if s not in known]
        if missing:
            raise ContextError(f"{p}: {label}: unknown source ids {missing}")
        if ind.module.endswith(".synthetic") and not synthetic:
            raise ContextError(f"{p}: {label}: the synthetic builder is for Testland only")
        for name, text in ind.text_fields.items():
            hits = banned_hits(text, caveat=name == "caveat", settings=settings)
            if hits:
                raise ContextError(f"{p}: {label}: {name} uses banned words {hits}")
        indicators[ind.id] = ind
        by_module.setdefault(ind.module, []).append(ind.id)
    used = {s for ind in indicators.values() for s in ind.sources}
    return Registry(
        path=p,
        indicators=indicators,
        sources={k: v for k, v in known.items() if k in used},
        synthetic=synthetic,
        sha256=hashlib.sha256(raw).hexdigest(),
        by_module={k: tuple(v) for k, v in by_module.items()},
    )


def _number(row: dict[str, Any], key: str) -> float | None:
    value = row.get(key)
    if value is None or value == "":
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ContextError(f"{key} must be a number, got {value!r}") from None
    if not math.isfinite(out):
        raise ContextError(f"{key} must be finite")
    return out


def check_row(row: dict[str, Any], indicator: Indicator) -> None:
    """Check one table row against the contract; raise :class:`ContextError` if it breaks it.

    The rules: a known level the indicator has, a Census code of the right length,
    a period, a value state from the shared list, a number exactly when the value
    state carries one (a gap is never zero), ``low <= value <= high``, a range on
    every modeled value, a known label, and only source ids the indicator lists.
    """
    where = f"{indicator.id} {row.get('level')} {row.get('geoid')}"
    level = row.get("level")
    if level not in indicator.levels:
        raise ContextError(f"{where}: level must be one of {indicator.levels}")
    geoid = str(row.get("geoid") or "")
    if not re.fullmatch(rf"\d{{{GEOID_DIGITS[level]}}}", geoid):
        raise ContextError(f"{where}: geoid must be {GEOID_DIGITS[level]} digits")
    if not str(row.get("period") or "").strip():
        raise ContextError(f"{where}: period is required")
    state = row.get("value_state")
    if state != OBSERVED and state not in VALUE_STATES:
        raise ContextError(f"{where}: unknown value state {state!r}")
    try:
        value, low, high = (_number(row, k) for k in ("value", "low", "high"))
        _number(row, "moe")
        n = _number(row, "n")
        coverage = _number(row, "coverage")
        window = _number(row, "window")
    except ContextError as err:
        raise ContextError(f"{where}: {err}") from None
    if state in STATES_WITH_VALUE:
        if value is None:
            raise ContextError(f"{where}: value state {state} needs a value")
        if state == "true_zero" and value != 0:
            raise ContextError(f"{where}: true_zero must be 0")
    elif value is not None or low is not None or high is not None:
        raise ContextError(f"{where}: value state {state} must leave value and range blank")
    if (low is None) != (high is None):
        raise ContextError(f"{where}: low and high come together")
    if low is not None and value is not None and not low <= value <= high:
        raise ContextError(f"{where}: need low <= value <= high")
    basis = row.get("basis") or indicator.basis
    if basis not in BASES:
        raise ContextError(f"{where}: basis must be observed or modeled")
    if basis == "modeled" and value is not None and low is None:
        raise ContextError(f"{where}: a modeled value needs a range (low, high)")
    if (row.get("label") or "") not in LABELS:
        raise ContextError(f"{where}: unknown label {row.get('label')!r}")
    if n is not None and (n < 0 or n != int(n)):
        raise ContextError(f"{where}: n must be a whole count")
    if window is not None and (window < 1 or window != int(window)):
        raise ContextError(f"{where}: window must be whole years")
    if coverage is not None and not 0 <= coverage <= 1:
        raise ContextError(f"{where}: coverage is a share from 0 to 1")
    if row.get("thin") not in (None, "", 0, 1, "0", "1"):  # True and False equal 1 and 0
        raise ContextError(f"{where}: thin is 0 or 1")
    ids = [s for s in str(row.get("source_ids") or "").split(";") if s]
    if not ids or any(s not in indicator.sources for s in ids):
        raise ContextError(f"{where}: source_ids must be some of {indicator.sources}")


def check_flow(row: dict[str, Any], indicator: Indicator) -> None:
    """Check one ``flows_county`` row: two county codes, a period, a value exactly when stated."""
    where = f"{indicator.id} {row.get('origin')}->{row.get('destination')}"
    for key in ("origin", "destination"):
        if not re.fullmatch(r"\d{5}", str(row.get(key) or "")):
            raise ContextError(f"{where}: {key} must be a 5-digit county code")
    if not str(row.get("period") or "").strip():
        raise ContextError(f"{where}: period is required")
    state = row.get("value_state")
    if state != OBSERVED and state not in VALUE_STATES:
        raise ContextError(f"{where}: unknown value state {state!r}")
    try:
        value = _number(row, "value")
        _number(row, "n")
    except ContextError as err:
        raise ContextError(f"{where}: {err}") from None
    if (state in STATES_WITH_VALUE) != (value is not None):
        raise ContextError(f"{where}: value state {state} and value disagree")
    ids = [s for s in str(row.get("source_ids") or "").split(";") if s]
    if not ids or any(s not in indicator.sources for s in ids):
        raise ContextError(f"{where}: source_ids must be some of {indicator.sources}")
