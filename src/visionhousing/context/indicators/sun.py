"""Sunny-yard context records: the sampled shares turned into state, county and tract rows.

Plain-language summary
----------------------
The sunny-yard sample (:mod:`visionhousing.context.sun_yard`, command
``visionhousing context-sun-yard``) writes ``data/context/<ST>/sun_yard.json``:
the share of single-family lots where at least half the yard gets two hours
or more of direct sun (six hours in June), modelled for every tract, county
and the state from sampled tiles, each with a range. This module reads that
file and writes one row per place and day for the four registry entries
``sun_yard_mar20`` (leaves off), ``sun_yard_sep22`` (leaves on),
``sun_yard_dec21`` and ``sun_yard_jun21``.

Every row is ``basis: modeled`` with its low and high values. ``n`` is the
place's single-family homes (American Community Survey) and ``coverage`` the
share of them that a measured stratum covers. ``thin`` is 1 when at least the
settings' ``thin_row_share`` of those homes get a share borrowed from the other
building type (their own was too thin to report). A place whose ``coverage`` is
below ``min_coverage_to_report`` gets no value (``missing``, with its coverage).
In a state whose yards are
all estimated and whose yard-estimate correction is borrowed from Pennsylvania
and Massachusetts (Vermont, Wyoming), every row carries the label
``assumed``, and ``sun_yard.json`` says why in words. A state whose sample has not
been run raises ``FileNotFoundError``, so the build lists these entries as
"not built" rather than writing anything that could read as zero.

State rows go in the every-state table (``context build --state US``), from
each state's file that exists.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows
from visionhousing.context.store import DATA_ROOT, US

__all__ = ["DAY_OF", "build", "rows_from"]

DAY_OF = {
    "sun_yard_mar20": "mar20",
    "sun_yard_sep22": "sep22",
    "sun_yard_dec21": "dec21",
    "sun_yard_jun21": "jun21",
}
FILE_NAME = "sun_yard.json"
PERIOD = "2027 sun; inputs read 2026-11"


def _row(
    ident: str,
    level: str,
    geoid: str,
    cell: dict[str, Any],
    sources: list[str],
    doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    day = cell.get(DAY_OF[ident])
    base = {
        "indicator": ident,
        "level": level,
        "geoid": geoid,
        "period": PERIOD,
        "basis": "modeled",
        "source_ids": ";".join(sources),
    }
    if not day or not cell.get("homes"):
        return {**base, "value": None, "value_state": "missing"}
    floor = (doc or {}).get("thin_rule", {}).get("min_coverage_to_report")
    if floor is not None and float(day.get("coverage") or 0.0) < float(floor):
        # most of the place's homes are in strata too thin to report
        return {**base, "value": None, "value_state": "missing", "coverage": day.get("coverage")}
    doc = doc or {}
    borrowed = bool(doc.get("yard_estimate_correction", {}).get("borrowed"))
    thin_at = doc.get("thin_rule", {}).get("thin_row_share")
    thin = thin_at is not None and float(day.get("filled_share") or 0.0) >= float(thin_at)
    return {
        **base,
        "label": "assumed" if borrowed else "",
        "thin": 1 if thin else 0,
        "value": day["value"],
        "low": day["low"],
        "high": day["high"],
        "value_state": "observed",
        "n": int(cell["homes"]),
        "coverage": day.get("coverage"),
    }


def rows_from(doc: dict[str, Any], indicators: tuple[str, ...], allowed: tuple[str, ...]) -> Rows:
    """County and tract rows from one state's ``sun_yard.json``."""
    out = Rows()
    sources = [s for s in doc["sources"] + ["acs5_summary_file"] if s in allowed]
    for ident in indicators:
        for geoid, cell in sorted(doc["counties"].items()):
            out.county.append(_row(ident, "county", geoid, cell, sources, doc))
        for geoid, cell in sorted(doc["tracts"].items()):
            out.tract.append(_row(ident, "tract", geoid, cell, sources, doc))
    return out


def _read(state: str, root: Path) -> dict[str, Any]:
    path = root / state / FILE_NAME
    if not path.exists():
        raise FileNotFoundError(
            f"{path} (run `visionhousing context-sun-yard sample` then `aggregate`)"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def build(inputs: BuildInputs, indicators: tuple[str, ...], *, root: Path | None = None) -> Rows:
    """Rows for the sun entries: counties and tracts of a state, or every state's row (``US``)."""
    base = root or DATA_ROOT
    allowed = inputs.indicator(indicators[0]).sources
    if inputs.state != US:
        return rows_from(_read(inputs.state, base), indicators, allowed)
    out = Rows()
    found = 0
    for folder in sorted(
        p for p in base.iterdir() if p.is_dir() and len(p.name) == 2 and p.name != US
    ):
        try:
            doc = _read(folder.name, base)
        except FileNotFoundError:
            continue
        found += 1
        fips = sorted({g[:2] for g in doc["counties"]})[0]
        sources = [s for s in doc["sources"] + ["acs5_summary_file"] if s in allowed]
        for ident in indicators:
            out.state.append(_row(ident, "state", fips, doc["state_share"], sources, doc))
    if not found:
        raise FileNotFoundError(f"no {FILE_NAME} in {base}")
    return out
