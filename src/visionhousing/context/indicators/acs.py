"""American Community Survey cells for the state context layer: one shared reader.

Plain-language summary
----------------------
The American Community Survey (ACS) is the Census Bureau's yearly household
survey. Its 5-year estimates (here 2020-2024, and 2015-2019 for one change)
pool five years of answers so that counties and census tracts have numbers.
Every estimate comes with a *margin of error* (MOE): the published 90% range
is the estimate plus or minus the margin.

This module is the only place the context layer reads ACS cells. Every context
item that needs one (prices and rents, renter-occupied single-family homes,
moves, mortgages, seasonal homes) takes it from here, so there is one reader,
one set of rules and one download. The cells never go into the state packs:
a pack change would move the data fingerprint and every run id.

What it writes (registry ids in ``assumptions/context/indicators.yaml``, all
``feeds_model: false``):

- renter-occupied one-unit homes: the count, the share of occupied one-unit
  homes that are rented (B25032), and the change in that share since
  2015-2019 (county and state only: tracts were redrawn in 2020);
- the medians as published: home value (B25077), family income (B19113),
  household income (B19013), gross rent (B25064);
- ratios worked out here from county (or tract) cells, never by averaging
  tract medians: home value to family income, rent to household income, and
  gross rent yield (12 x median gross rent / median home value; a stand-in,
  labelled ``proxy``, with the caveat that it is not a cap rate);
- shares of people who lived in another county, another state or abroad a
  year ago (B07003), of owned homes with no mortgage (B25081), and of homes
  held vacant for seasonal use (B25004 over B25002).

The rules
---------
- **Codes are not data.** The Bureau writes special codes as large negative
  numbers. An estimate code means "no estimate" (the row is ``missing``). A
  margin of ``-555555555`` means the estimate is fixed by the Bureau's controls,
  so its margin is 0; any other margin code (not computed, median in an open
  interval) leaves the margin blank: an impossible margin is never shown.
- **Top-coded medians.** A median in the top open interval is published as
  "2,000,000+" (the annotation ends in ``+``). It is kept with the label
  ``at_least`` ("this much or more") and no margin. A ratio with it on top is
  ``at_least`` too; with it underneath, or a median in the bottom open
  interval (annotation ending in ``-``), the ratio is left blank, because its
  direction is unknown. Gross rent yield carries the label ``proxy`` already,
  so any open-interval median leaves it blank.
- **Derived margins** follow the Bureau's approximations (ACS handbook,
  "Calculating Measures of Error for Derived Estimates"): a sum's margin is
  the square root of the summed squared margins; a proportion's is
  ``sqrt(MOE_x^2 - p^2 MOE_y^2) / y``, falling back to the ratio formula
  ``sqrt(MOE_x^2 + r^2 MOE_y^2) / y`` when the term under the root is
  negative; a difference's is the root of the two squared margins. ``low`` and
  ``high`` are the 90% range (estimate minus and plus the margin), never below
  zero, and a share's range never above one.
- **Thin data.** ``n`` is the count a value is built from (homes, people,
  families; for a median, its universe). Under the context settings'
  ``suppress_below`` the build withholds the value; under the thin-data
  ``min_count`` it is kept and flagged ``thin``. ``window`` is 5: the survey
  pools five years.
- **Basis.** Every value is ``observed``: a published cell, or plain arithmetic
  on published cells with its margin carried along; nothing is modelled.
- **Labels are checked.** Before anything is fetched, the label of every cell
  used is read from the API's table list and compared with
  :data:`EXPECTED_LABELS`; a mismatch stops the fetch, because the Bureau
  sometimes renumbers cells between vintages.

Fetching
--------
``python -m visionhousing.context.indicators.acs fetch --state ST`` (``US`` for
every state's own row) asks the Census Data API (``api.census.gov``, registry
rows ``acs5_context_2024`` and ``acs5_context_2019``) for these cells only. The
API needs a free key in ``CENSUS_API_KEY`` (load it with ``uv run --env-file
.env``); the key is never written to disk or printed. Each reply is kept as it
came, under ``data/context/_raw/context_acs/<year>/`` (git-ignored), with a
fetch log; :func:`build` then reads those files and uses no network. Only a
few hundred KB per state are moved, so no national summary file is streamed.

``record-fixture`` cuts a fetched state down to a few counties for the tests
(``tests/fixtures/context_acs/``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows, thin_rule
from visionhousing.context.store import DATA_ROOT, TESTLAND, US

__all__ = [
    "CHANGE_VINTAGE",
    "EXPECTED_LABELS",
    "FOLDER",
    "INDICATORS",
    "RAW_ROOT",
    "SOURCES",
    "VINTAGE",
    "Cell",
    "build",
    "check_labels",
    "diff_moe",
    "fetch",
    "load_level",
    "main",
    "parse_cell",
    "parse_moe",
    "proportion_moe",
    "ratio_moe",
    "reconcile",
    "record_fixture",
    "sum_moe",
    "variables",
]

VINTAGE = 2024
"""End year of the main 5-year estimates (2020-2024)."""
CHANGE_VINTAGE = 2019
"""End year of the earlier estimates (2015-2019), used only for the renter-share change."""
WINDOW = 5
"""Years the survey pools into each estimate."""
FOLDER = "context_acs"
"""Sub-folder of the download folder that holds the replies."""
RAW_ROOT = DATA_ROOT / "_raw"
"""Default download folder for these replies (inside ``data/``, so git-ignored)."""
SOURCES = {VINTAGE: "acs5_context_2024", CHANGE_VINTAGE: "acs5_context_2019"}
"""Registry source id by vintage."""
PERIOD = {VINTAGE: "2020-2024", CHANGE_VINTAGE: "2015-2019"}
CHANGE_PERIOD = "2015-2019 to 2020-2024"
API_BATCH = 48
"""Variables per API call (the API takes 50, GEO_ID included)."""
CONTROLLED = -555555555
"""Margin code: the estimate is fixed by the Bureau's controls, so its margin is 0."""
TESTLAND_FIPS = "99"

_MAIN = {
    "B25032": (1, 2, 3, 4, 13, 14, 15),
    "B07003": (1, 4, 7, 10, 13, 16),
    "B25081": (1, 2, 9),
    "B25004": (1, 6),
    "B25002": (1,),
    "B25003": (1, 2, 3),
    "B11001": (2,),
    "B25063": (2,),
}
MEDIANS = {"B25077": "B25003_002", "B19113": "B11001_002", "B19013": "B25003_001",
           "B25064": "B25063_002"}  # fmt: skip
"""Each median table and the count of its universe (the ``n`` it is built from)."""

_INCOME = "in the past 12 months (in {year} inflation-adjusted dollars)"
EXPECTED_LABELS: dict[str, str] = {
    "B25032_001": "Total",
    "B25032_002": "Total > Owner-occupied housing units",
    "B25032_003": "Total > Owner-occupied housing units > 1, detached",
    "B25032_004": "Total > Owner-occupied housing units > 1, attached",
    "B25032_013": "Total > Renter-occupied housing units",
    "B25032_014": "Total > Renter-occupied housing units > 1, detached",
    "B25032_015": "Total > Renter-occupied housing units > 1, attached",
    "B07003_001": "Total",
    "B07003_004": "Total > Same house 1 year ago",
    "B07003_007": "Total > Moved within same county",
    "B07003_010": "Total > Moved from different county within same state",
    "B07003_013": "Total > Moved from different state",
    "B07003_016": "Total > Moved from abroad",
    "B25081_001": "Total",
    "B25081_002": "Total > Housing units with a mortgage, contract to purchase, or similar debt",
    "B25081_009": "Total > Housing units without a mortgage",
    "B25004_001": "Total",
    "B25004_006": "Total > For seasonal, recreational, or occasional use",
    "B25002_001": "Total",
    "B25003_001": "Total",
    "B25003_002": "Total > Owner occupied",
    "B25003_003": "Total > Renter occupied",
    "B11001_002": "Total > Family households",
    "B25063_002": "Total > With cash rent",
    "B25077_001": "Median value (dollars)",
    "B19113_001": f"Median family income {_INCOME}",
    "B19013_001": f"Median household income {_INCOME}",
    "B25064_001": "Median gross rent",
}
"""Expected label of every cell used (``{year}`` is the vintage), parts joined by `` > ``."""

INDICATORS = (
    "acs_renter_one_unit_homes",
    "acs_renter_one_unit_share",
    "acs_renter_one_unit_share_change",
    "acs_median_home_value",
    "acs_median_family_income",
    "acs_median_household_income",
    "acs_median_gross_rent",
    "acs_home_value_to_family_income",
    "acs_rent_to_household_income",
    "acs_gross_rent_yield",
    "acs_moved_from_other_county_share",
    "acs_moved_from_other_state_share",
    "acs_moved_from_abroad_share",
    "acs_owned_without_mortgage_share",
    "acs_seasonal_vacant_share",
)
"""Every registry id this module fills."""


def _cells(year: int) -> dict[str, tuple[int, ...]]:
    if year == CHANGE_VINTAGE:
        return {"B25032": _MAIN["B25032"]}
    return {**_MAIN, **{t: (1,) for t in MEDIANS}}


def variables(year: int = VINTAGE) -> list[str]:
    """API variables asked for: estimate and margin of each cell; annotations for medians."""
    out: list[str] = []
    for table, cells in _cells(year).items():
        for c in cells:
            base = f"{table}_{c:03d}"
            out += [f"{base}E", f"{base}M"]
            if table in MEDIANS:
                out += [f"{base}EA", f"{base}MA"]
    return out


# --------------------------------------------------------------------------- cells


@dataclass(frozen=True)
class Cell:
    """One published cell: its estimate, margin and open-interval flag.

    ``flag`` is ``""`` (an ordinary value), ``"top"`` (a median in the top open
    interval: this much or more), ``"bottom"`` (in the bottom open interval) or
    ``"missing"`` (no estimate).
    """

    value: float | None
    moe: float | None
    flag: str = ""


def parse_moe(text: Any) -> float | None:
    """A margin from the API: a number, 0 for a controlled estimate, else blank."""
    try:
        m = float(text)
    except (TypeError, ValueError):
        return None
    if m == CONTROLLED:
        return 0.0
    return m if m >= 0 and math.isfinite(m) else None


def parse_cell(estimate: Any, moe: Any = None, annotation: Any = None) -> Cell:
    """Turn the API's strings into a :class:`Cell` (codes become blanks, never zeros)."""
    try:
        e = float(estimate)
    except (TypeError, ValueError):
        return Cell(None, None, "missing")
    if e < 0 or not math.isfinite(e):
        return Cell(None, None, "missing")
    note = str(annotation or "").strip()
    if len(note) > 1 and note.endswith("+"):
        return Cell(e, None, "top")
    if len(note) > 1 and note.endswith("-"):
        return Cell(e, None, "bottom")
    return Cell(e, parse_moe(moe), "")


def sum_moe(moes: Iterable[float | None]) -> float | None:
    """Margin of a sum: root of the summed squares (blank if any part is blank)."""
    moes = list(moes)
    if any(m is None for m in moes):
        return None
    return math.sqrt(sum(m * m for m in moes))


def proportion_moe(x: float, mx: float | None, y: float, my: float | None) -> float | None:
    """Margin of ``x / y`` when ``x`` is part of ``y`` (ratio formula if the root is negative)."""
    if mx is None or my is None or y <= 0:
        return None
    p = x / y
    under = mx * mx - p * p * my * my
    if under < 0:
        return ratio_moe(x, mx, y, my)
    return math.sqrt(under) / y


def ratio_moe(x: float, mx: float | None, y: float, my: float | None) -> float | None:
    """Margin of ``x / y`` for two separate estimates."""
    if mx is None or my is None or y <= 0:
        return None
    r = x / y
    return math.sqrt(mx * mx + r * r * my * my) / y


def diff_moe(m1: float | None, m2: float | None) -> float | None:
    """Margin of a difference of two estimates."""
    return sum_moe([m1, m2])


# --------------------------------------------------------------------------- files


def _folder(raw: Path) -> Path:
    """The replies folder: ``<raw>/context_acs`` when present, else the default."""
    mine = Path(raw) / FOLDER
    return mine if mine.is_dir() else RAW_ROOT / FOLDER


def _fips(state: str) -> str:
    if state == US:
        return "us"
    if state == TESTLAND:
        return TESTLAND_FIPS
    from visionhousing.data.sources import state_fips

    return state_fips(state)


def _reply_files(folder: Path, year: int, fips: str, level: str) -> list[Path]:
    return sorted((folder / str(year)).glob(f"{fips}_{level}_*.json"))


def load_level(folder: Path, year: int, fips: str, level: str) -> dict[str, dict[str, str]]:
    """Read every saved reply of one level into ``{geoid: {variable: text}}``.

    Raises:
        FileNotFoundError: Nothing was fetched for this state, year and level.
    """
    files = _reply_files(Path(folder), year, fips, level)
    if not files:
        raise FileNotFoundError(
            f"ACS {PERIOD[year]} {level} replies for {fips} not fetched "
            f"(run: uv run --env-file .env python -m visionhousing.context.indicators.acs "
            f"fetch --state <ST>)"
        )
    out: dict[str, dict[str, str]] = {}
    for path in files:
        rows = json.loads(path.read_text(encoding="utf-8"))
        head = rows[0]
        for r in rows[1:]:
            rec = dict(zip(head, r, strict=True))
            geoid = str(rec["GEO_ID"]).split("US", 1)[1]
            out.setdefault(geoid, {}).update(rec)
    return out


# --------------------------------------------------------------------------- rows


def _source(year: int = VINTAGE) -> str:
    return SOURCES[year]


def _get(rec: Mapping[str, str], var: str) -> Cell:
    if var.split("_")[0] in MEDIANS:
        return parse_cell(rec.get(f"{var}E"), rec.get(f"{var}M"), rec.get(f"{var}EA"))
    return parse_cell(rec.get(f"{var}E"), rec.get(f"{var}M"))


def _total(rec: Mapping[str, str], vars_: Iterable[str]) -> Cell:
    cells = [_get(rec, v) for v in vars_]
    if any(c.value is None for c in cells):
        return Cell(None, None, "missing")
    return Cell(sum(c.value for c in cells), sum_moe(c.moe for c in cells))


def _rng(value: float, moe: float | None, *, share: bool = False) -> dict[str, float | None]:
    if moe is None:
        return {"moe": None}
    high = value + moe
    return {"moe": moe, "low": max(0.0, value - moe), "high": min(1.0, high) if share else high}


class _Maker:
    """Writes rows with the shared fields (period, window, thin flag, sources)."""

    def __init__(self, inputs: BuildInputs) -> None:
        self.inputs = inputs

    def row(
        self,
        ident: str,
        geoid: str,
        value: float | None,
        *,
        n: float | None = None,
        moe: float | None = None,
        share: bool = False,
        label: str | None = None,
        state: str | None = None,
        period: str = PERIOD[VINTAGE],
        sources: str = SOURCES[VINTAGE],
    ) -> dict[str, Any]:
        ind = self.inputs.indicator(ident)
        out: dict[str, Any] = {
            "indicator": ident,
            "geoid": geoid,
            "period": period,
            "window": WINDOW,
            "source_ids": sources,
            "n": None if n is None else round(n),
        }
        if value is None:
            out.update(value=None, value_state=state or "missing")
            return out
        out.update(value=value, value_state="observed", **_rng(value, moe, share=share))
        if label is not None:
            out["label"] = label
        rule = thin_rule(ind, self.inputs.settings)
        out["thin"] = 1 if n is not None and n < rule.min_count else 0
        return out


def _share(mk: _Maker, ident: str, geoid: str, num: Cell, den: Cell) -> dict[str, Any]:
    if num.value is None or den.value is None:
        return mk.row(ident, geoid, None)
    if den.value == 0:
        return mk.row(ident, geoid, None, n=0, state="not_applicable")
    p = num.value / den.value
    moe = proportion_moe(num.value, num.moe, den.value, den.moe)
    return mk.row(ident, geoid, p, n=den.value, moe=moe, share=True)


def _median(mk: _Maker, ident: str, geoid: str, cell: Cell, n: Cell) -> dict[str, Any]:
    if cell.value is None or cell.flag == "bottom":
        return mk.row(ident, geoid, None, n=n.value)
    label = "at_least" if cell.flag == "top" else None
    return mk.row(ident, geoid, cell.value, n=n.value, moe=cell.moe, label=label)


def _ratio(
    mk: _Maker,
    ident: str,
    geoid: str,
    top: Cell,
    bottom: Cell,
    n: float | None,
    *,
    scale: float = 1.0,
    proxy: bool = False,
) -> dict[str, Any]:
    if top.value is None or bottom.value is None or bottom.value == 0:
        return mk.row(ident, geoid, None, n=n)
    if bottom.flag or top.flag == "bottom" or (proxy and top.flag):
        return mk.row(ident, geoid, None, n=n)  # open interval: direction unknown
    value = scale * top.value / bottom.value
    if top.flag == "top":
        return mk.row(ident, geoid, value, n=n, label="at_least")
    moe = ratio_moe(top.value, top.moe, bottom.value, bottom.moe)
    return mk.row(ident, geoid, value, n=n, moe=None if moe is None else scale * moe)


def _n_min(*cells: Cell) -> float | None:
    vals = [c.value for c in cells if c.value is not None]
    return min(vals) if len(vals) == len(cells) else None


def _rows_2024(mk: _Maker, geoid: str, rec: Mapping[str, str], want: set[str]) -> list[dict]:
    g = lambda v: _get(rec, v)  # noqa: E731 - a short local reader
    renter1 = _total(rec, ["B25032_014", "B25032_015"])
    one_unit = _total(rec, ["B25032_003", "B25032_004", "B25032_014", "B25032_015"])
    value, fam, hh, rent = (g(f"{t}_001") for t in ("B25077", "B19113", "B19013", "B25064"))
    n_value, n_fam, n_hh, n_rent = (g(MEDIANS[t]) for t in ("B25077", "B19113", "B19013", "B25064"))
    people = g("B07003_001")
    out = {
        "acs_renter_one_unit_homes": lambda: mk.row(
            "acs_renter_one_unit_homes", geoid, renter1.value, n=renter1.value, moe=renter1.moe
        ),
        "acs_renter_one_unit_share": lambda: _share(
            mk, "acs_renter_one_unit_share", geoid, renter1, one_unit
        ),
        "acs_median_home_value": lambda: _median(
            mk, "acs_median_home_value", geoid, value, n_value
        ),
        "acs_median_family_income": lambda: _median(
            mk, "acs_median_family_income", geoid, fam, n_fam
        ),
        "acs_median_household_income": lambda: _median(
            mk, "acs_median_household_income", geoid, hh, n_hh
        ),
        "acs_median_gross_rent": lambda: _median(mk, "acs_median_gross_rent", geoid, rent, n_rent),
        "acs_home_value_to_family_income": lambda: _ratio(
            mk, "acs_home_value_to_family_income", geoid, value, fam, _n_min(n_value, n_fam)
        ),
        "acs_rent_to_household_income": lambda: _ratio(
            mk, "acs_rent_to_household_income", geoid, rent, hh, _n_min(n_rent, n_hh), scale=12
        ),
        "acs_gross_rent_yield": lambda: _ratio(
            mk,
            "acs_gross_rent_yield",
            geoid,
            rent,
            value,
            _n_min(n_rent, n_value),
            scale=12,
            proxy=True,
        ),
        "acs_moved_from_other_county_share": lambda: _share(
            mk, "acs_moved_from_other_county_share", geoid, g("B07003_010"), people
        ),
        "acs_moved_from_other_state_share": lambda: _share(
            mk, "acs_moved_from_other_state_share", geoid, g("B07003_013"), people
        ),
        "acs_moved_from_abroad_share": lambda: _share(
            mk, "acs_moved_from_abroad_share", geoid, g("B07003_016"), people
        ),
        "acs_owned_without_mortgage_share": lambda: _share(
            mk, "acs_owned_without_mortgage_share", geoid, g("B25081_009"), g("B25081_001")
        ),
        "acs_seasonal_vacant_share": lambda: _share(
            mk, "acs_seasonal_vacant_share", geoid, g("B25004_006"), g("B25002_001")
        ),
    }
    return [make() for ident, make in out.items() if ident in want]


def _change_row(mk: _Maker, geoid: str, new: Mapping[str, str], old: Mapping[str, str] | None):
    ident = "acs_renter_one_unit_share_change"
    sources = f"{SOURCES[CHANGE_VINTAGE]};{SOURCES[VINTAGE]}"
    if old is None:
        return mk.row(ident, geoid, None, period=CHANGE_PERIOD, sources=sources)
    parts = []
    for rec in (old, new):
        num = _total(rec, ["B25032_014", "B25032_015"])
        den = _total(rec, ["B25032_003", "B25032_004", "B25032_014", "B25032_015"])
        if num.value is None or den.value is None or den.value == 0:
            return mk.row(ident, geoid, None, period=CHANGE_PERIOD, sources=sources)
        parts.append(
            (num.value / den.value, proportion_moe(num.value, num.moe, den.value, den.moe), den)
        )
    (p1, m1, d1), (p2, m2, d2) = parts
    moe = diff_moe(m1, m2)
    value = p2 - p1
    row = mk.row(
        ident, geoid, value, n=_n_min(d1, d2), period=CHANGE_PERIOD, sources=sources, moe=None
    )
    if moe is not None:
        row.update(moe=moe, low=value - moe, high=value + moe)
    return row


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Write the ACS context rows this registry asks for from the saved replies.

    A state build writes county and tract rows; ``US`` writes each state's own
    row. The renter-share change needs the 2015-2019 replies too; without them
    it is simply not written (the build lists it as not built).

    Raises:
        FileNotFoundError: The 2020-2024 replies for this state were not fetched.
    """
    want = set(indicators)
    folder = _folder(inputs.raw)
    fips = _fips(inputs.state)
    mk = _Maker(inputs)
    out = Rows()
    change = "acs_renter_one_unit_share_change" in want
    levels = ("state",) if inputs.state == US else ("county", "tract")
    for level in levels:
        new = load_level(folder, VINTAGE, fips, level)
        old: dict[str, dict[str, str]] | None = None
        if change and level != "tract" and _reply_files(folder, CHANGE_VINTAGE, fips, level):
            old = load_level(folder, CHANGE_VINTAGE, fips, level)
        target = getattr(out, level)
        for geoid in sorted(new):
            rec = new[geoid]
            target += [{**r, "level": level} for r in _rows_2024(mk, geoid, rec, want)]
            if change and level != "tract" and old is not None:
                target.append({**_change_row(mk, geoid, rec, old.get(geoid)), "level": level})
    for level in ("state", "county", "tract"):
        for r in getattr(out, level):
            r.pop("level", None)
    return out


# --------------------------------------------------------------------------- checks


def reconcile(folder: Path, fips: str, year: int = VINTAGE) -> dict[str, float]:
    """Largest gap, per count cell, between a county's estimate and the sum of its tracts.

    ACS tables are tabulated from the same weighted answers at every level, so
    tract counts add up to their county; a gap means a reply is incomplete.
    """
    counties = load_level(folder, year, fips, "county")
    tracts = load_level(folder, year, fips, "tract")
    gaps: dict[str, float] = {}
    for table, cells in _cells(year).items():
        if table in MEDIANS:
            continue
        for c in cells:
            var = f"{table}_{c:03d}"
            worst = 0.0
            for geoid, rec in counties.items():
                county = _get(rec, var).value
                parts = [_get(t, var).value for k, t in tracts.items() if k[:5] == geoid]
                if county is None or any(p is None for p in parts):
                    continue
                worst = max(worst, abs(county - sum(parts)))
            gaps[var] = worst
    return gaps


def _label_path(label: str) -> str:
    parts = [p.strip().rstrip(":").strip() for p in label.split("!!")]
    return " > ".join(p for p in parts if p and p != "Estimate")


def check_labels(labels: Mapping[str, str], year: int = VINTAGE) -> list[str]:
    """Compare the API's label of every cell used with :data:`EXPECTED_LABELS`."""
    problems = []
    for table, cells in _cells(year).items():
        for c in cells:
            var = f"{table}_{c:03d}"
            want = EXPECTED_LABELS[var].format(year=year)
            got = labels.get(f"{var}E")
            if got is None:
                problems.append(f"{var}E ({year}): missing, expected {want!r}")
            elif _label_path(got) != want:
                problems.append(f"{var}E ({year}): label {got!r}, expected {want!r}")
    return problems


# --------------------------------------------------------------------------- fetch


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def _plans(state: str) -> list[tuple[int, str, str, dict[str, str]]]:
    fips = _fips(state)
    if fips == "us":
        everywhere = {"for": "state:*"}
        return [(VINTAGE, fips, "state", everywhere), (CHANGE_VINTAGE, fips, "state", everywhere)]
    county = {"for": "county:*", "in": f"state:{fips}"}
    return [
        (VINTAGE, fips, "county", county),
        (VINTAGE, fips, "tract", {"for": "tract:*", "in": f"state:{fips}"}),
        (CHANGE_VINTAGE, fips, "county", county),
    ]


def fetch(
    state: str,
    out: Path | str | None = None,
    *,
    client: Any = None,
    env: Mapping[str, str] | None = None,
    refresh: bool = False,
) -> list[Path]:
    """Fetch the cells for one state's counties and tracts (or every state's row, ``US``).

    Args:
        state: Postal code, or ``US``.
        out: Download folder (default ``data/context/_raw``); replies go in
            ``<out>/context_acs/<year>/``.
        client: A :class:`visionhousing.data.http.HttpClient` (tests pass a fake).
        env: Environment to read ``CENSUS_API_KEY`` from (default ``os.environ``).
        refresh: Fetch again even when a reply is already saved.

    Returns:
        The reply files written or found.

    Raises:
        ValueError: No key, or a cell's label does not match this vintage.
    """
    from visionhousing.data.http import KEY_ENV, HttpClient, redact
    from visionhousing.data.registry import get_source

    code = US if str(state).upper() == US else str(state).upper()
    key = (os.environ if env is None else env).get(KEY_ENV, "").strip()
    if not key:
        raise ValueError(f"the Census Data API needs {KEY_ENV} (use uv run --env-file .env)")
    folder = Path(out if out is not None else RAW_ROOT) / FOLDER
    client = client or HttpClient()
    log_path = folder / "fetch_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []
    written: list[Path] = []
    checked: set[int] = set()
    for year, fips, level, where in _plans(code):
        url = get_source(SOURCES[year]).url()
        if year not in checked:
            labels = _fetch_labels(client, url, folder, year, key)
            problems = check_labels(labels, year)
            if problems:
                raise ValueError("ACS labels do not match:\n" + "\n".join(problems))
            checked.add(year)
        vars_ = variables(year)
        batches = [vars_[i : i + API_BATCH] for i in range(0, len(vars_), API_BATCH)]
        for i, batch in enumerate(batches, start=1):
            dest = folder / str(year) / f"{fips}_{level}_{i}.json"
            if dest.exists() and not refresh:
                written.append(dest)
                continue
            params = {"get": ",".join(["GEO_ID", *batch]), **where}
            data = client.get_bytes(url, {**params, "key": key})
            rows = json.loads(data.decode("utf-8"))
            if not isinstance(rows, list) or not rows or "GEO_ID" not in rows[0]:
                raise ValueError(redact(f"unexpected reply from {url}"))
            _write(dest, data)
            written.append(dest)
            log.append(
                {
                    "file": f"{year}/{dest.name}",
                    "source": SOURCES[year],
                    "url": url,
                    "params": params,
                    "rows": len(rows) - 1,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "fetched_on": date.today().isoformat(),
                }
            )
    _write(log_path, (json.dumps(log, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return written


def _fetch_labels(client: Any, url: str, folder: Path, year: int, key: str) -> dict[str, str]:
    dest = folder / str(year) / "labels.json"
    if dest.exists():
        return json.loads(dest.read_text(encoding="utf-8"))
    labels: dict[str, str] = {}
    for table in _cells(year):
        data = json.loads(client.get_bytes(f"{url}/groups/{table}.json", {"key": key}))
        for var, meta in data.get("variables", {}).items():
            if var.endswith("E") and var.startswith(f"{table}_"):
                labels[var] = meta.get("label", "")
    wanted = {f"{t}_{c:03d}E" for t, cells in _cells(year).items() for c in cells}
    subset = {k: v for k, v in sorted(labels.items()) if k in wanted}
    _write(dest, (json.dumps(subset, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return subset


def record_fixture(state: str, counties: Iterable[str], src: Path, dest: Path) -> list[Path]:
    """Copy a fetched state's replies, cut down to a few counties and their tracts, for tests."""
    fips = _fips(state)
    keep = {str(c) for c in counties}
    src_folder, out_folder = Path(src) / FOLDER, Path(dest) / FOLDER
    written = []
    for year in (VINTAGE, CHANGE_VINTAGE):
        for level in ("county", "tract"):
            for path in _reply_files(src_folder, year, fips, level):
                rows = json.loads(path.read_text(encoding="utf-8"))
                head = rows[0]
                i = head.index("GEO_ID")
                body = [r for r in rows[1:] if r[i].split("US", 1)[1][:5] in keep]
                text = "[" + ",\n".join(json.dumps(r) for r in [head, *body]) + "]\n"
                target = out_folder / str(year) / path.name
                _write(target, text.encode("utf-8"))
                written.append(target)
        labels = src_folder / str(year) / "labels.json"
        if labels.exists():
            _write(out_folder / str(year) / "labels.json", labels.read_bytes())
    return written


def main(argv: list[str] | None = None) -> int:
    """Command line: ``fetch``, ``check`` (labels and tract sums) or ``record-fixture``."""
    parser = argparse.ArgumentParser(prog="python -m visionhousing.context.indicators.acs")
    sub = parser.add_subparsers(dest="step", required=True)
    f = sub.add_parser("fetch", help="fetch the cells from the Census Data API (needs a key)")
    f.add_argument("--state", required=True, help="two-letter code, or US")
    f.add_argument("--out", type=Path, default=RAW_ROOT, help="download folder")
    f.add_argument("--refresh", action="store_true", help="fetch again")
    c = sub.add_parser("check", help="check that tract counts add up to their county")
    c.add_argument("--state", required=True)
    c.add_argument("--raw", type=Path, default=RAW_ROOT)
    r = sub.add_parser("record-fixture", help="cut a fetched state down for the tests")
    r.add_argument("--state", required=True)
    r.add_argument("--counties", required=True, help="comma-separated 5-digit county codes")
    r.add_argument("--raw", type=Path, default=RAW_ROOT)
    r.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "fetch":
        from visionhousing.data.http import KEY_ENV

        if not os.environ.get(KEY_ENV, "").strip():
            print(
                f"acs fetch {args.state.upper()}: skipped. The American Community Survey facts "
                f"need a free {KEY_ENV} (put it in .env); without it they show as not in "
                "this build.",
                file=sys.stderr,
            )
            return 2
        files = fetch(args.state, args.out, refresh=args.refresh)
        print(f"acs fetch {args.state.upper()}: {len(files)} reply files")
        return 0
    if args.step == "check":
        gaps = reconcile(_folder(args.raw), _fips(args.state.upper()))
        worst = max(gaps.values()) if gaps else 0.0
        print(f"acs check {args.state.upper()}: largest county-tract gap {worst:g}")
        return 0 if worst == 0 else 1
    files = record_fixture(args.state.upper(), args.counties.split(","), args.raw, args.out)
    print(f"acs record-fixture: {len(files)} files")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
