"""County screen: a few background measures of each county, side by side, placed within its state.

Plain-language summary
----------------------
The county screen sets prices, rents and recent growth of every county next to
each other and says where each county sits among the state's counties. It is
context only: it describes places, it never enters the estimate, and nothing in
it says a county is a good or bad place to build.

Columns (words for each in ``assumptions/context/indicators.yaml``; order and
settings in ``assumptions/context/screen.yaml``):

- **home value to family income** and **rent to household income**: worked out
  from each county's own ACS cells by :mod:`.acs` (never by averaging tract
  medians);
- **gross rent yield**: 12 x median gross rent / median home value (:mod:`.acs`,
  labelled a stand-in), with a cross-check built here: 12 x HUD's two-bedroom
  Fair Market Rent / median home value (``scr_fmr_two_bedroom_yield``);
- **growth rank**, always shown with its three parts, all built here:

  - population change (``scr_population_change_rate``): compound yearly change
    from July 2020 to July 2025, Census population estimates;
  - jobs change (``scr_jobs_change_rate``): compound yearly change in paid
    private jobs, mid-March 2018 to mid-March 2023, County Business Patterns;
  - permits per 1,000 homes (``scr_permits_per_1000_homes``): units authorized
    2021-2025 (Building Permits Survey, from the state pack, read-only) per
    1,000 homes in the 2020 Census;

  Each part becomes a within-state percentile rank (0 = lowest county, 1 =
  highest; ties share the middle rank), so a part whose raw values are more
  spread out does not count for more. The growth composite
  (``scr_growth_composite``) is the weighted mean of the three percentile ranks
  (equal weights by default, in ``screen.yaml``); the growth rank
  (``scr_growth_rank``) is its rank within the state, 1 = highest. Its range is
  the **rank band**: the lowest and highest rank over the default weights and
  the three sets that leave one part out, printed "rank a-b of N". Only counties
  with all three parts are ranked; the others show which part is missing.
- **net migration per 1,000** (``scr_net_migration_rate_5y``): net domestic plus
  net international migration, July 2020 to July 2025, per 1,000 residents;
- jobs at large firms, once :mod:`.employers` has written them (optional).

:func:`screen_table` reads a built context folder and returns the screen: one
row per county, each cell with its value, range, label, value state, thin-data
flag, rank and percentile within the state and colour bin (grey when there is no
value), the reference lines (yes / no / n/a; n/a is never counted as yes) and the
definitions table. :func:`to_csv` writes the same cells as CSV, and
:func:`weight_sensitivity` reports how much each county's growth rank moves
under the alternative weights in ``screen.yaml``.

Command line::

    python -m visionhousing.context.indicators.screen fetch                 # the two jobs files
    python -m visionhousing.context.indicators.screen table --state PA [--out screen.csv]
    python -m visionhousing.context.indicators.screen sensitivity --state PA [--out FILE]

Everything here is descriptive: the growth rank orders counties by three
measured changes; it does not say why they changed or what will happen next.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import zipfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from visionhousing.context.build import BuildInputs, Rows, thin_rule
from visionhousing.context.schema import CONTEXT_ASSUMPTIONS, STATES_WITH_VALUE
from visionhousing.context.store import DATA_ROOT, US

__all__ = [
    "CBP_SOURCE",
    "INDICATORS",
    "SCREEN_PATH",
    "Growth",
    "build",
    "fetch",
    "growth",
    "line_result",
    "load_screen_settings",
    "main",
    "percentile_ranks",
    "rank_high_first",
    "read_cbp_jobs",
    "screen_table",
    "spearman",
    "to_csv",
    "weight_sensitivity",
]

SCREEN_PATH = CONTEXT_ASSUMPTIONS / "screen.yaml"
"""The screen's settings: periods, growth weights and alternatives, columns, colours, lines."""
FALLBACK_RAW = DATA_ROOT / "_raw"
"""Second place the builder looks for downloads (in the repository, not in git)."""

POP_SOURCE = "census_popest_county_components"
CBP_SOURCE = "cbp_county"
BPS_SOURCE = "bps_county_annual"
HOMES_SOURCE = "tiger_2020_tabblock"
FMR_SOURCE = "hud_fmr_county"
ACS_SOURCE = "acs5_context_2024"

INDICATORS = (
    "scr_population_change_rate",
    "scr_jobs_change_rate",
    "scr_permits_per_1000_homes",
    "scr_growth_composite",
    "scr_growth_rank",
    "scr_net_migration_rate_5y",
    "scr_fmr_two_bedroom_yield",
)
"""Every registry id this module fills."""

PERMIT_COLUMNS = ("units_1", "units_2", "units_3_4", "units_5plus")
CBP_ALL_SECTORS = "------"
CBP_WITHHELD = {"D", "S"}
"""County Business Patterns noise or withholding flags that mean no published count."""


# ------------------------------------------------------------------ settings


@lru_cache(maxsize=4)
def _screen(path: str, stamp: tuple[int, int]) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    for key in ("periods", "growth", "columns", "colour", "lines"):
        if key not in data:
            raise ValueError(f"{path}: missing setting '{key}'")
    parts = [p["id"] for p in data["growth"]["parts"]]
    if len(parts) != 3 or len(set(parts)) != 3:
        raise ValueError(f"{path}: growth needs three distinct parts")
    if any(float(p["weight"]) <= 0 for p in data["growth"]["parts"]):
        raise ValueError(f"{path}: default growth weights must be positive")
    for alt in data["growth"].get("alternatives", []):
        weights = alt["weights"]
        if set(weights) != set(parts) or any(float(w) < 0 for w in weights.values()):
            raise ValueError(f"{path}: alternative {alt['id']} must weigh each part (>= 0)")
        if sum(float(w) for w in weights.values()) <= 0:
            raise ValueError(f"{path}: alternative {alt['id']} has no weight")
    return data


def load_screen_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/screen.yaml`` (cached until the file changes)."""
    p = Path(path) if path is not None else SCREEN_PATH
    st = p.stat()
    return _screen(str(p), (st.st_size, st.st_mtime_ns))


def _default_weights(settings: Mapping[str, Any]) -> dict[str, float]:
    return {p["id"]: float(p["weight"]) for p in settings["growth"]["parts"]}


def _part_indicators(settings: Mapping[str, Any]) -> dict[str, str]:
    return {p["id"]: p["indicator"] for p in settings["growth"]["parts"]}


# ------------------------------------------------------------------ pure maths


def percentile_ranks(values: Mapping[str, float]) -> dict[str, float]:
    """Within-group percentile rank of each value: 0 lowest, 1 highest, ties share the middle.

    ``(places below + (places equal - 1) / 2) / (N - 1)``; a group of one gets 0.5.
    """
    n = len(values)
    out: dict[str, float] = {}
    vals = list(values.values())
    for key, v in values.items():
        below = sum(1 for x in vals if x < v)
        equal = sum(1 for x in vals if x == v)
        out[key] = (below + (equal - 1) / 2) / (n - 1) if n > 1 else 0.5
    return out


def rank_high_first(values: Mapping[str, float]) -> dict[str, int]:
    """Rank 1 for the highest value; ties share the better rank (as the context ranks do)."""
    vals = list(values.values())
    return {k: 1 + sum(1 for x in vals if x > v) for k, v in values.items()}


def _weighted(pct: Mapping[str, Mapping[str, float]], weights: Mapping[str, float], geoid: str):
    total = sum(w for w in weights.values() if w > 0)
    return sum(w * pct[part][geoid] for part, w in weights.items() if w > 0) / total


@dataclass(frozen=True)
class Growth:
    """The growth composite and rank of every county that has all three parts.

    Attributes:
        pct: Percentile rank of each part, by part id then county.
        composite: Weighted mean of the percentile ranks under the default weights.
        rank: Rank of the composite within the state (1 = highest).
        composite_band: Lowest and highest composite over the default and leave-one-out weights.
        rank_band: Lowest and highest rank over the same weights.
        missing: For each county left unranked, the parts it lacks.
    """

    pct: dict[str, dict[str, float]]
    composite: dict[str, float]
    rank: dict[str, int]
    composite_band: dict[str, tuple[float, float]]
    rank_band: dict[str, tuple[int, int]]
    missing: dict[str, tuple[str, ...]]

    @property
    def of(self) -> int:
        """How many counties are ranked."""
        return len(self.rank)


def _leave_one_out(weights: Mapping[str, float]) -> list[dict[str, float]]:
    return [{p: (0.0 if p == drop else w) for p, w in weights.items()} for drop in weights]


def composite_under(
    pct: Mapping[str, Mapping[str, float]], weights: Mapping[str, float]
) -> dict[str, float]:
    """The composite of every ranked county under one set of weights."""
    counties = next(iter(pct.values())).keys() if pct else []
    return {g: _weighted(pct, weights, g) for g in counties}


def growth(parts: Mapping[str, Mapping[str, float]], weights: Mapping[str, float]) -> Growth:
    """Standardise the three parts, combine them and rank the counties within the state.

    Args:
        parts: Each part's value by county (``{"population": {"42001": 0.004, ...}, ...}``);
            only counties with a value are listed.
        weights: Each part's weight (default: equal, from ``screen.yaml``).

    Returns:
        A :class:`Growth`. Percentile ranks are taken over the counties that have
        all three parts, so every ranked county is compared with the same group.
    """
    everyone = sorted({g for vals in parts.values() for g in vals})
    complete = [g for g in everyone if all(g in parts[p] for p in weights)]
    missing = {
        g: tuple(p for p in weights if g not in parts[p]) for g in everyone if g not in complete
    }
    pct = {p: percentile_ranks({g: parts[p][g] for g in complete}) for p in weights}
    if not complete:
        return Growth(pct, {}, {}, {}, {}, missing)
    base = composite_under(pct, weights)
    rank = rank_high_first(base)
    sets = [composite_under(pct, w) for w in _leave_one_out(weights)]
    ranks = [rank_high_first(s) for s in sets]
    c_band = {g: (min(base[g], *(s[g] for s in sets)), max(base[g], *(s[g] for s in sets)))
              for g in complete}  # fmt: skip
    r_band = {g: (min(rank[g], *(r[g] for r in ranks)), max(rank[g], *(r[g] for r in ranks)))
              for g in complete}  # fmt: skip
    return Growth(pct, base, rank, c_band, r_band, missing)


def spearman(a: Mapping[str, float], b: Mapping[str, float]) -> float | None:
    """Spearman rank correlation of two sets of values over their shared keys (mid-ranks)."""
    keys = sorted(set(a) & set(b))
    if len(keys) < 2:
        return None
    ra = percentile_ranks({k: a[k] for k in keys})
    rb = percentile_ranks({k: b[k] for k in keys})
    xa = [ra[k] for k in keys]
    xb = [rb[k] for k in keys]
    ma, mb = sum(xa) / len(xa), sum(xb) / len(xb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(xa, xb, strict=True))
    va = sum((x - ma) ** 2 for x in xa)
    vb = sum((y - mb) ** 2 for y in xb)
    if va == 0 or vb == 0:
        return None
    return cov / math.sqrt(va * vb)


def compound_rate(first: float, last: float, years: int) -> float:
    """Compound yearly rate of change: ``(last / first) ** (1 / years) - 1``."""
    return (last / first) ** (1 / years) - 1


# ------------------------------------------------------------------ files


def _folders(raw: Path, sub: str) -> list[Path]:
    return [Path(raw) / sub, FALLBACK_RAW / sub]


def _find(raw: Path, sub: str, name: str) -> Path | None:
    for folder in _folders(raw, sub):
        if (folder / name).is_file():
            return folder / name
    return None


def _cbp_name(year: int) -> str:
    return f"cbp{year % 100:02d}co.zip"


def _cbp_lines(path: Path, state_fips: str) -> Iterator[dict[str, str]]:
    """The all-sector county rows of one state from a national County Business Patterns zip."""
    prefix = f'"{state_fips}",'
    with zipfile.ZipFile(path) as zf:
        member = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
        with zf.open(member) as fh:
            text = io.TextIOWrapper(fh, encoding="latin-1", newline="")
            header = next(csv.reader([next(text)]))
            for line in text:
                if line.startswith(prefix) and f'"{CBP_ALL_SECTORS}"' in line:
                    rec = dict(zip(header, next(csv.reader([line])), strict=False))
                    yield {k.strip().lower(): (v or "").strip() for k, v in rec.items()}


def read_cbp_jobs(path: Path, state_fips: str) -> dict[str, int | None]:
    """Mid-March paid jobs of every county of a state (all sectors); ``None`` when withheld."""
    out: dict[str, int | None] = {}
    for r in _cbp_lines(Path(path), state_fips):
        if r.get("naics") != CBP_ALL_SECTORS or r["fipscty"] in ("999", ""):
            continue
        county = r["fipstate"].zfill(2) + r["fipscty"].zfill(3)
        flag = r.get("emp_nf", "").upper()
        try:
            emp = int(float(r["emp"]))
        except (KeyError, ValueError):
            emp = None
        out[county] = None if flag in CBP_WITHHELD or emp is None else emp
    return out


def _read_gz_csv(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _read_fmr(path: Path) -> dict[str, float]:
    """Two-bedroom Fair Market Rent by county; New England town rows give the county median."""
    by: dict[str, list[float]] = {}
    with Path(path).open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                by.setdefault(r["county"].zfill(5), []).append(float(r["fmr_2"]))
            except (KeyError, ValueError):
                continue
    out = {}
    for county, vals in by.items():
        vals.sort()
        mid = len(vals) // 2
        out[county] = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
    return out


# ------------------------------------------------------------------ rows


class _Maker:
    def __init__(self, inputs: BuildInputs) -> None:
        self.inputs = inputs

    def row(
        self,
        ident: str,
        geoid: str,
        value: float | None,
        *,
        period: str,
        sources: str,
        n: float | None = None,
        state: str | None = None,
        low: float | None = None,
        high: float | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        out: dict[str, Any] = {
            "indicator": ident,
            "geoid": geoid,
            "period": period,
            "source_ids": sources,
            "n": None if n is None else round(n),
        }
        if value is None:
            out.update(value=None, value_state=state or "missing")
            return out
        out.update(value=value, value_state="observed")
        if low is not None:
            out.update(low=low, high=high)
        if label is not None:
            out["label"] = label
        if n is not None:
            rule = thin_rule(self.inputs.indicator(ident), self.inputs.settings)
            out["thin"] = 1 if n < rule.min_count else 0
        return out


def _period(span: list[int] | tuple[int, int]) -> str:
    return f"{span[0]}-{span[1]}"


def _population_parts(
    mk: _Maker, comps: Mapping[str, Any], fips: str, settings: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    first, last = settings["periods"]["population"]
    period = _period((first, last))
    rows, values = [], {}
    for geoid, c in sorted(comps.items()):
        if len(geoid) != 5 or not geoid.startswith(fips):
            continue
        p0, p1 = c.population.get(first), c.population.get(last)
        years = range(first + 1, last + 1)
        counts = [c.counts[k].get(y) for k in ("domestic", "international") for y in years]
        for ident in ("scr_population_change_rate", "scr_net_migration_rate_5y"):
            gap = p0 is None or (p1 if ident == "scr_population_change_rate" else 0) is None
            if ident == "scr_net_migration_rate_5y":
                gap = gap or any(x is None for x in counts)
            if gap:
                rows.append(mk.row(ident, geoid, None, period=period, sources=POP_SOURCE))
                continue
            if p0 <= 0:
                rows.append(mk.row(ident, geoid, None, period=period, sources=POP_SOURCE, n=0,
                                   state="not_applicable"))  # fmt: skip
                continue
            if ident == "scr_population_change_rate":
                v = compound_rate(p0, p1, last - first)
                values[geoid] = v
            else:
                v = 1000 * sum(counts) / p0
            rows.append(mk.row(ident, geoid, v, period=period, sources=POP_SOURCE, n=p0))
    return rows, values


def _jobs_part(
    mk: _Maker, jobs: dict[int, dict[str, int | None]], settings: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    first, last = settings["periods"]["jobs"]
    period = _period((first, last))
    ident = "scr_jobs_change_rate"
    rows, values = [], {}
    for geoid in sorted(set(jobs[first]) | set(jobs[last])):
        e0, e1 = jobs[first].get(geoid), jobs[last].get(geoid)
        absent = geoid not in jobs[first] or geoid not in jobs[last]
        if absent:
            rows.append(mk.row(ident, geoid, None, period=period, sources=CBP_SOURCE))
        elif e0 is None or e1 is None:
            rows.append(mk.row(ident, geoid, None, period=period, sources=CBP_SOURCE,
                               state="suppressed"))  # fmt: skip
        elif e0 <= 0 or e1 <= 0:
            rows.append(mk.row(ident, geoid, None, period=period, sources=CBP_SOURCE, n=e0,
                               state="not_applicable"))  # fmt: skip
        else:
            v = compound_rate(e0, e1, last - first)
            values[geoid] = v
            rows.append(mk.row(ident, geoid, v, period=period, sources=CBP_SOURCE, n=e0))
    return rows, values


def _permits_part(
    mk: _Maker, pack: Path, settings: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    first, last = settings["periods"]["permits"]
    period = _period((first, last))
    ident = "scr_permits_per_1000_homes"
    sources = f"{BPS_SOURCE};{HOMES_SOURCE}"
    homes = {
        r["geoid"]: float(r["housing_units_2020"])
        for r in _read_gz_csv(pack / "counties.csv.gz")
        if r.get("housing_units_2020") not in (None, "")
    }
    units: dict[str, dict[int, float]] = {}
    for r in _read_gz_csv(pack / "permits_county_year.csv.gz"):
        year = int(r["year"])
        if first <= year <= last:
            units.setdefault(r["county"], {})[year] = sum(float(r[c] or 0) for c in PERMIT_COLUMNS)
    rows, values = [], {}
    years = range(first, last + 1)
    for geoid in sorted(set(homes) | set(units)):
        by_year = units.get(geoid, {})
        h = homes.get(geoid)
        if h is None or any(y not in by_year for y in years):
            rows.append(mk.row(ident, geoid, None, period=period, sources=sources))
        elif h <= 0:
            rows.append(mk.row(ident, geoid, None, period=period, sources=sources, n=0,
                               state="not_applicable"))  # fmt: skip
        else:
            v = 1000 * sum(by_year[y] for y in years) / h
            values[geoid] = v
            rows.append(mk.row(ident, geoid, v, period=period, sources=sources, n=h))
    return rows, values


def _growth_rows(
    mk: _Maker, parts: dict[str, dict[str, float]], settings: Mapping[str, Any], want: set[str]
) -> list[dict[str, Any]]:
    weights = _default_weights(settings)
    g = growth(parts, weights)
    spans = [settings["periods"][p] for p in ("population", "jobs", "permits")]
    period = _period((min(s[0] for s in spans), max(s[1] for s in spans)))
    sources = f"{POP_SOURCE};{CBP_SOURCE};{BPS_SOURCE};{HOMES_SOURCE}"
    rows = []
    for geoid in sorted(set(g.rank) | set(g.missing)):
        if geoid in g.rank:
            lo, hi = g.composite_band[geoid]
            r_lo, r_hi = g.rank_band[geoid]
            if "scr_growth_composite" in want:
                rows.append(mk.row("scr_growth_composite", geoid, g.composite[geoid],
                                   period=period, sources=sources, low=lo, high=hi))  # fmt: skip
            if "scr_growth_rank" in want:
                rows.append(mk.row("scr_growth_rank", geoid, float(g.rank[geoid]), period=period,
                                   sources=sources, low=float(r_lo), high=float(r_hi)))  # fmt: skip
        else:
            for ident in ("scr_growth_composite", "scr_growth_rank"):
                if ident in want:
                    rows.append(mk.row(ident, geoid, None, period=period, sources=sources))
    return rows


def _fmr_rows(
    mk: _Maker, fmr: dict[str, float], raw: Path, fips: str, fiscal_year: int
) -> list[dict[str, Any]]:
    from visionhousing.context.indicators import acs

    values = acs.load_level(acs._folder(raw), acs.VINTAGE, fips, "county")
    ident = "scr_fmr_two_bedroom_yield"
    period = f"FY{fiscal_year} rents; {acs.PERIOD[acs.VINTAGE]} home values"
    sources = f"{FMR_SOURCE};{ACS_SOURCE}"
    rows = []
    for geoid in sorted(set(values) | set(fmr)):
        rec = values.get(geoid)
        cell = acs._get(rec, "B25077_001") if rec else None
        n = acs._get(rec, acs.MEDIANS["B25077"]).value if rec else None
        rent = fmr.get(geoid)
        if cell is None or cell.value is None or rent is None or cell.flag or cell.value <= 0:
            # no value, or a home value in an open interval: the direction is unknown
            rows.append(mk.row(ident, geoid, None, period=period, sources=sources, n=n))
        else:
            rows.append(mk.row(ident, geoid, 12 * rent / cell.value, period=period,
                               sources=sources, n=n))  # fmt: skip
    return rows


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Fill the county screen indicators for one state (county rows only; ``US`` gets none).

    Each part is written from whichever of its files is present; the growth
    composite and rank need all three parts and are left out (listed as not
    built) when a whole source is missing.

    Raises:
        FileNotFoundError: None of the screen's sources has been fetched or built.
    """
    out = Rows()
    if inputs.state == US:
        return out
    from visionhousing.context.indicators import migration
    from visionhousing.data.sources import STATE_FIPS

    want = set(indicators)
    settings = load_screen_settings()
    fips = STATE_FIPS[inputs.state]
    mk = _Maker(inputs)
    parts: dict[str, dict[str, float]] = {}
    found: list[str] = []
    pop_name = migration._file_names()["components"]
    pop_path = _find(inputs.raw, migration.RAW_SUBDIR, pop_name)
    if pop_path is not None:
        rows, parts["population"] = _population_parts(
            mk, migration.read_components(pop_path), fips, settings
        )
        out.county += rows
        found.append(pop_name)
    first, last = settings["periods"]["jobs"]
    cbp = {y: _find(inputs.raw, "employers", _cbp_name(y)) for y in (first, last)}
    if all(cbp.values()):
        jobs = {y: read_cbp_jobs(p, fips) for y, p in cbp.items() if p is not None}
        rows, parts["jobs"] = _jobs_part(mk, jobs, settings)
        out.county += rows
        found.append(_cbp_name(last))
    pack = inputs.pack
    if pack is not None and (pack / "permits_county_year.csv.gz").is_file():
        rows, parts["permits"] = _permits_part(mk, pack, settings)
        out.county += rows
        found.append("pack permits_county_year")
    if len(parts) == 3 and want & {"scr_growth_composite", "scr_growth_rank"}:
        out.county += _growth_rows(mk, parts, settings, want)
    fy = int(settings["periods"]["fmr_fiscal_year"])
    fmr_path = Path(inputs.raw) / "afford" / f"hud_fmr_fy{fy}_{fips}.csv"
    if "scr_fmr_two_bedroom_yield" in want and fmr_path.is_file():
        try:
            out.county += _fmr_rows(mk, _read_fmr(fmr_path), Path(inputs.raw), fips, fy)
            found.append(fmr_path.name)
        except FileNotFoundError:
            pass  # the ACS replies are not fetched: the cross-check is listed as not built
    if not found:
        raise FileNotFoundError(
            f"{pop_name}, {_cbp_name(last)} and the pack's permit table: run "
            "`python -m visionhousing.context.indicators.migration fetch`, "
            "`python -m visionhousing.context.indicators.screen fetch` and `make data`"
        )
    out.county = [r for r in out.county if r["indicator"] in want]
    return out


# ------------------------------------------------------------------ the screen


def _bin(pct: float | None, edges: list[float]) -> int | None:
    if pct is None:
        return None
    return sum(1 for e in edges if pct >= e)


def line_result(cell: Mapping[str, Any], line: Mapping[str, Any], of: int) -> dict[str, Any]:
    """Whether one cell is at or below a reference line: ``yes``, ``no`` or ``n/a`` (with why).

    A value whose range (90% range, or rank band) lies wholly at or below the
    line is ``yes``; wholly above, ``no``; a range that crosses the line, a
    value marked "this much or more" that could lie on either side, and a
    missing or withheld value are ``n/a``, never ``yes``.
    """
    limit = line["at_most"]
    if limit == "upper_half":
        limit = of // 2
    limit = float(limit)
    value = cell.get("value")
    if value is None or cell.get("value_state") not in STATES_WITH_VALUE:
        return {"result": "n/a", "why": "no value"}
    if cell.get("label") == "at_least":
        if value > limit:
            return {"result": "no", "why": ""}
        return {"result": "n/a", "why": "the value is 'this much or more'"}
    low = cell.get("low") if cell.get("low") is not None else value
    high = cell.get("high") if cell.get("high") is not None else value
    if high <= limit:
        return {"result": "yes", "why": ""}
    if low > limit:
        return {"result": "no", "why": ""}
    return {"result": "n/a", "why": "the range crosses the line"}


def _county_names(state: str) -> dict[str, str]:
    from visionhousing.context.build import _pack_for

    pack = _pack_for(state)
    path = pack / "counties.csv.gz" if pack is not None else None
    if path is None or not path.is_file():
        return {}
    return {r["geoid"]: r.get("name", "") for r in _read_gz_csv(path)}


def screen_table(
    state: str, *, root: Path | str | None = None, settings: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """The county screen of one built state: definitions, one row per county, the lines.

    Every cell copies a built record (value, range, label, value state, thin
    flag) and adds its rank within the state (1 = highest), percentile
    (0 lowest, 1 highest) and colour bin (``None`` = grey: no value). The growth
    rank cell also carries its band ("rank a-b of N") and the three parts'
    percentile ranks, worked out from the part records with :func:`growth`.

    Returns:
        ``{"status": "ok", ...}``, or the layer's ``not_built`` reply.
    """
    from visionhousing.context.records import ranks
    from visionhousing.context.store import ContextNotBuiltError, _definitions, open_state

    try:
        side = open_state(state, root)
    except ContextNotBuiltError as err:
        return {"status": "not_built", "state": err.state, "message": err.message}
    cfg = settings if settings is not None else load_screen_settings()
    built = set(side.manifest.get("indicators", []))
    wanted = list(cfg["columns"]) + list(cfg.get("optional_columns") or [])
    columns = [c for c in wanted if c in side.registry.indicators and c in built]
    absent = [c for c in cfg["columns"] if c not in columns]
    edges = list(cfg["colour"]["bins"])
    reverse = set(cfg["colour"].get("reverse") or [])
    cells: dict[str, dict[str, dict[str, Any]]] = {}
    of: dict[str, int] = {}
    for ident in columns:
        recs = side.records("county", indicator=ident)
        rk = ranks(recs)
        of[ident] = next(iter(rk.values()))["of"] if rk else 0
        for r in recs:
            pct = rk[r.geoid]["pct_rank"]
            colour_pct = None if pct is None else (1 - pct if ident in reverse else pct)
            cells.setdefault(r.geoid, {})[ident] = {
                "value": r.value,
                "low": r.low,
                "high": r.high,
                "value_state": r.value_state,
                "label": r.label,
                "thin": r.thin,
                "period": r.period,
                "rank": rk[r.geoid]["rank"],
                "of": of[ident],
                "pct_rank": pct,
                "bin": _bin(colour_pct, edges),
            }
    # The growth rank: band and parts, rebuilt from the part records.
    parts_ind = _part_indicators(cfg)
    parts = {
        p: {
            r.geoid: r.value
            for r in side.records("county", indicator=ind)
            if r.value is not None and r.value_state in STATES_WITH_VALUE
        }
        for p, ind in parts_ind.items()
    }
    g = growth(parts, _default_weights(cfg)) if all(parts.values()) else None
    for geoid, row in cells.items():
        cell = row.get("scr_growth_rank")
        if cell is None:
            continue
        if g is not None and geoid in g.rank:
            cell["band"] = f"rank {g.rank_band[geoid][0]}-{g.rank_band[geoid][1]} of {g.of}"
            cell["of"] = g.of
            cell["parts"] = {p: g.pct[p][geoid] for p in parts_ind}
        elif g is not None:
            cell["missing_parts"] = list(g.missing.get(geoid, ()))
    names = _county_names(side.state)
    lines = []
    for line in cfg["lines"]:
        ident = line["indicator"]
        results = {
            geoid: line_result(row[ident], line, of.get(ident, 0))
            if ident in row
            else {"result": "n/a", "why": "not built"}
            for geoid, row in cells.items()
        }
        counts = {k: sum(1 for r in results.values() if r["result"] == k) for k in
                  ("yes", "no", "n/a")}  # fmt: skip
        entry = {k: line[k] for k in ("id", "indicator", "words", "reason", "at_most")}
        lines.append({**entry, "counts": counts, "by_county": results})
    funnel, still = [], set(cells)
    for line in lines:
        still = {g for g in still if line["by_county"][g]["result"] == "yes"}
        funnel.append({"line": line["id"], "counties": len(still)})
    rows = [
        {"geoid": geoid, "name": names.get(geoid, ""), "cells": cells[geoid]}
        for geoid in sorted(cells)
    ]
    return {
        "status": "ok",
        "state": side.state,
        "badge": side.settings["badge"],
        "feeds_model": False,
        "columns": columns,
        "not_built": absent,
        "definitions": _definitions(side, columns),
        "weights": _default_weights(cfg),
        "colour_bins": edges,
        "rows": rows,
        "lines": lines,
        "funnel": funnel,
    }


CSV_FIELDS = ("value", "low", "high", "value_state", "label", "thin", "rank", "of", "bin")


def to_csv(table: Mapping[str, Any]) -> str:
    """The screen as CSV: one row per county; per column its value, range, state, rank and bin."""
    head = ["geoid", "name"]
    for ident in table["columns"]:
        head += [f"{ident}.{f}" for f in CSV_FIELDS]
        if ident == "scr_growth_rank":
            head += [f"{ident}.band"]
    head += [f"line.{ln['id']}" for ln in table["lines"]]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    for row in table["rows"]:
        out = [row["geoid"], row["name"]]
        for ident in table["columns"]:
            cell = row["cells"].get(ident, {})
            for f in CSV_FIELDS:
                v = cell.get(f)
                out.append("" if v is None else (int(v) if isinstance(v, bool) else v))
            if ident == "scr_growth_rank":
                out.append(cell.get("band", ""))
        out += [ln["by_county"][row["geoid"]]["result"] for ln in table["lines"]]
        w.writerow(out)
    return buf.getvalue()


def weight_sensitivity(
    state: str, *, root: Path | str | None = None, settings: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """How much each county's growth rank moves under the alternative weights in ``screen.yaml``.

    For each alternative: every county's rank, the Spearman rank correlation
    with the default ranks, the mean and largest move in places, and how many
    counties move by more than ``shift_places``. Per county: its default rank and
    its lowest and highest rank over all the weights tried.
    """
    from visionhousing.context.store import ContextNotBuiltError, open_state

    try:
        side = open_state(state, root)
    except ContextNotBuiltError as err:
        return {"status": "not_built", "state": err.state, "message": err.message}
    cfg = settings if settings is not None else load_screen_settings()
    parts = {
        p: {
            r.geoid: r.value
            for r in side.records("county", indicator=ind)
            if r.value is not None and r.value_state in STATES_WITH_VALUE
        }
        for p, ind in _part_indicators(cfg).items()
    }
    weights = _default_weights(cfg)
    g = growth(parts, weights)
    shift = int(cfg["growth"].get("shift_places", 3))
    alts = []
    all_ranks = {k: [v] for k, v in g.rank.items()}
    for alt in cfg["growth"].get("alternatives", []):
        w = {k: float(v) for k, v in alt["weights"].items()}
        rk = rank_high_first(composite_under(g.pct, w)) if g.rank else {}
        moves = {k: abs(rk[k] - g.rank[k]) for k in g.rank}
        for k, v in rk.items():
            all_ranks[k].append(v)
        rho = spearman({k: -v for k, v in g.rank.items()}, {k: -v for k, v in rk.items()})
        alts.append(
            {
                "id": alt["id"],
                "label": alt["label"],
                "weights": w,
                "spearman_with_default": rho,
                "mean_move": (sum(moves.values()) / len(moves)) if moves else None,
                "largest_move": max(moves.values()) if moves else None,
                "counties_moving_more_than": {
                    "places": shift,
                    "count": sum(1 for m in moves.values() if m > shift),
                },
                "rank": dict(sorted(rk.items())),
            }
        )
    return {
        "status": "ok",
        "state": side.state,
        "feeds_model": False,
        "badge": side.settings["badge"],
        "counties_ranked": g.of,
        "default_weights": weights,
        "default_rank": dict(sorted(g.rank.items())),
        "rank_band_leave_one_out": {k: list(v) for k, v in sorted(g.rank_band.items())},
        "rank_range_all_weights": {k: [min(v), max(v)] for k, v in sorted(all_ranks.items())},
        "not_ranked": {k: list(v) for k, v in sorted(g.missing.items())},
        "alternatives": alts,
    }


# ------------------------------------------------------------------ fetch and command line


def fetch(raw: Path | str = FALLBACK_RAW, *, refresh: bool = False, client=None) -> list[Path]:
    """Download the two County Business Patterns county files the jobs part reads.

    They go to ``<raw>/employers/`` under the publisher's names (the same files
    the jobs-at-large-firms builder reads, so nothing is downloaded twice).
    """
    from visionhousing.data.http import HttpClient
    from visionhousing.data.registry import get_source

    settings = load_screen_settings()
    client = client or HttpClient()
    folder = Path(raw) / "employers"
    folder.mkdir(parents=True, exist_ok=True)
    done = []
    for year in settings["periods"]["jobs"]:
        url = get_source(CBP_SOURCE).url(year=year, yy=f"{year % 100:02d}")
        dest = folder / _cbp_name(year)
        if refresh or not dest.is_file():
            client.download(url, dest)
        done.append(dest)
    return done


def main(argv: list[str] | None = None) -> int:
    """Command line: ``fetch``, ``table`` or ``sensitivity``."""
    parser = argparse.ArgumentParser(prog="python -m visionhousing.context.indicators.screen")
    sub = parser.add_subparsers(dest="step", required=True)
    f = sub.add_parser("fetch", help="download the two County Business Patterns files")
    f.add_argument("--raw", type=Path, default=FALLBACK_RAW, help="download folder")
    f.add_argument("--refresh", action="store_true", help="download again")
    for name, text in (("table", "print or save the screen as CSV"),
                       ("sensitivity", "growth rank under the alternative weights")):  # fmt: skip
        p = sub.add_parser(name, help=text)
        p.add_argument("--state", required=True)
        p.add_argument("--root", type=Path, default=None, help="context folder")
        p.add_argument("--out", type=Path, default=None, help="file to write")
    args = parser.parse_args(argv)
    if args.step == "fetch":
        for path in fetch(args.raw, refresh=args.refresh):
            print(f"screen fetch: {path} ({path.stat().st_size:,} bytes)")
        return 0
    state = args.state.upper()
    if args.step == "table":
        table = screen_table(state, root=args.root)
        if table["status"] != "ok":
            print(table["message"])
            return 1
        text = to_csv(table)
    else:
        report = weight_sensitivity(state, root=args.root)
        if report["status"] != "ok":
            print(report["message"])
            return 1
        text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.out is None:
        print(text, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"screen {args.step} {state}: {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
