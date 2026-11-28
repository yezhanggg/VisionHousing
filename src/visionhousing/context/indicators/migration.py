"""Migration context: who moves in and out of each county, from two public federal files.

Plain-language summary
----------------------
Two sources, both U.S. government works in the public domain:

1. **Census Bureau population estimates, county components of change**
   (Vintage 2025, one national file ``co-est2025-alldata.csv``). For every year
   from July 2020 to July 2025 the file gives each county's births, deaths,
   natural change (births minus deaths), net international migration and net
   domestic migration. This module turns them into rates per 1,000 residents:

   - **latest year** (July 2024 to July 2025): the component divided by the
     average of the two July populations, times 1,000. This is the publisher's
     own rate formula, so the values equal the ``R...`` columns in the file;
   - **five years** (July 2020 to July 2025): the sum of the five yearly
     components divided by the July 2020 population, times 1,000.

   The same file has a row per state, so the every-state table (``US``) gets
   the same rates for every state and the District of Columbia. County values
   add up to the state value (:func:`county_sum_gap` checks it).

2. **IRS Statistics of Income county-to-county migration** (county inflow and
   outflow files, filing-year pairs 2019-2020 to 2023-2024). The IRS matches
   individual income tax returns filed in two years and counts the returns
   (households that file, called "tax filers" here), the people on them, and
   their adjusted gross income (AGI, in thousands of dollars on the second
   year's return) whose address moved into or out of a county. This module
   reads, for the latest pair:

   - returns and people arriving and leaving (the publisher's county total rows);
   - arrivals for every leaver (returns in divided by returns out);
   - net people per 1,000 people on the county's first-year returns
     (non-movers plus leavers);
   - the share of arrivals from, and of leavers to, another state or abroad;
   - AGI per return of arrivals and of leavers (dollars);
   - the share of arrivals the IRS reports only in its pooled "Other flows"
     rows (flows too small to name a county);
   - the five-pair sum of net people per 1,000 people on the first pair's
     first-year returns;
   - every named county-to-county flow (returns and people) for the flows
     table (local app only); :func:`top_flows` lists the largest origins and
     destinations of a county by count.

**Withheld cells stay withheld.** The IRS removes any cell under 20 returns
(the CSV shows ``-1``) and never names a county-to-county flow under 20
returns. A removed cell becomes a ``suppressed`` row (no number), never a
zero. When any part of a county's arrivals or leavers was removed, the
county's arrival or leaver count carries the label ``floor`` ("at least this
much"). The ratios pool earlier pairs only when the count stays under the
thin-data rule (:func:`~visionhousing.context.build.pool_years`); the window
is shown and a value that never reaches the count is flagged thin.

Everything here is descriptive. It says how many people moved, not why.

Files are fetched by :func:`fetch` (``python -m
visionhousing.context.indicators.migration fetch``) from the addresses in the
source registry into ``<raw>/migration/``. :func:`build` looks there first,
then in ``data/context/_raw/migration/``.
"""

from __future__ import annotations

import argparse
import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows, pool_years, thin_rule
from visionhousing.context.store import DATA_ROOT, US
from visionhousing.data.sources import STATE_FIPS

__all__ = [
    "COMPONENTS_SOURCE",
    "IRS_PAIRS",
    "IRS_SOURCES",
    "RAW_SUBDIR",
    "Components",
    "CountyFlows",
    "build",
    "county_sum_gap",
    "fetch",
    "read_components",
    "read_irs",
    "top_flows",
]

COMPONENTS_SOURCE = "census_popest_county_components"
IRS_SOURCES = {"in": "irs_soi_county_inflow", "out": "irs_soi_county_outflow"}
IRS_PAIRS = ("1920", "2021", "2122", "2223", "2324")
"""Filing-year pairs read, oldest first (the registered vintage: five pairs to 2023-2024)."""
RAW_SUBDIR = "migration"
FALLBACK_RAW = DATA_ROOT / "_raw"
"""Second place the builder looks for downloads (in the repository, not in git)."""

# IRS special codes (Migration Data Users Guide, section E.6).
_TOTAL_ALL = ("96", "000")  # Total Migration - US and Foreign
_TOTAL_US = ("97", "000")
_TOTAL_SAME = ("97", "001")
_TOTAL_OTHER_STATE = ("97", "003")
_TOTAL_FOREIGN = ("98", "000")
_POOLED = {("58", "000"), ("59", "000"), ("57", "009")}  # Other flows: same, other state, foreign
_REGIONS = {("59", "001"), ("59", "003"), ("59", "005"), ("59", "007")}  # parts of 59-000
_SUPPRESSED = -1


# ----------------------------------------------------------------- reading files


def _text(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:  # some years are Latin-1 (county names such as Doña Ana)
        return data.decode("latin-1")


def _csv(path: Path) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(_text(path)))
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in reader]


@dataclass(frozen=True)
class Components:
    """One place's components of change from the Census file.

    Attributes:
        geoid: State (2 digits) or county (5 digits) code.
        population: July 1 population by year (``{2020: ..., 2025: ...}``).
        counts: Yearly counts by component (``{"domestic": {2021: ...}}``); the
            year ``Y`` covers July 1 of ``Y-1`` to July 1 of ``Y``.
    """

    geoid: str
    population: dict[int, int]
    counts: dict[str, dict[int, int]]


_COMPONENT_COLUMNS = {
    "births": "births",
    "deaths": "deaths",
    "natural_change": "naturalchg",
    "international": "internationalmig",
    "domestic": "domesticmig",
}


def read_components(path: Path) -> dict[str, Components]:
    """Read ``co-est2025-alldata.csv`` into components by place code (states and counties).

    Columns are read by name; the years come from the header, so a later
    vintage with the same layout reads the same way.
    """
    rows = _csv(path)
    if not rows:
        raise ValueError(f"{path}: no rows")
    years = sorted(int(k[len("popestimate") :]) for k in rows[0] if k.startswith("popestimate"))
    out: dict[str, Components] = {}
    for r in rows:
        level = r.get("sumlev")
        if level == "040":
            geoid = r["state"].zfill(2)
        elif level == "050":
            geoid = r["state"].zfill(2) + r["county"].zfill(3)
        else:
            continue
        pop = {y: int(r[f"popestimate{y}"]) for y in years}
        counts = {
            name: {y: int(r[f"{col}{y}"]) for y in years[1:]}
            for name, col in _COMPONENT_COLUMNS.items()
        }
        out[geoid] = Components(geoid, pop, counts)
    return out


@dataclass(frozen=True)
class Cell:
    """One IRS cell: returns, people and AGI (thousands of dollars); ``None`` when removed."""

    returns: int | None
    people: int | None
    agi: int | None

    @property
    def removed(self) -> bool:
        """True when the IRS removed the cell (fewer than 20 returns)."""
        return self.returns is None


def _num(text: str) -> int | None:
    value = int(text)
    return None if value == _SUPPRESSED else value


@dataclass
class CountyFlows:
    """One county's rows from one IRS file (inflow or outflow) for one pair.

    Attributes:
        county: The county the file is about (5 digits).
        totals: The publisher's total rows by special code (see ``_TOTAL_*``).
        stayers: The non-migrant row (same county in both years), if present.
        named: Named counterpart counties (5 digits) and their cells.
        pooled: The "Other flows" rows by special code.
        removed_parts: How many cells of this county were removed (``-1``).
    """

    county: str
    totals: dict[tuple[str, str], Cell] = field(default_factory=dict)
    stayers: Cell | None = None
    named: dict[str, Cell] = field(default_factory=dict)
    pooled: dict[tuple[str, str], Cell] = field(default_factory=dict)
    removed_parts: int = 0


def read_irs(path: Path, direction: str, state_fips: str | None = None) -> dict[str, CountyFlows]:
    """Read an IRS county inflow (``direction="in"``) or outflow (``"out"``) CSV.

    Args:
        path: ``countyinflowYYYY.csv`` or ``countyoutflowYYYY.csv``.
        direction: ``in`` (the file's county is the destination) or ``out``.
        state_fips: Keep only counties of this state (``None``: every county).

    Returns:
        Rows by the file's own county. ``-1`` cells become removed cells, never zero.
    """
    if direction not in ("in", "out"):
        raise ValueError("direction is 'in' or 'out'")
    own, other = ("y2", "y1") if direction == "in" else ("y1", "y2")
    out: dict[str, CountyFlows] = {}
    for r in _csv(path):
        st, co = r[f"{own}_statefips"].zfill(2), r[f"{own}_countyfips"].zfill(3)
        if state_fips is not None and st != state_fips:
            continue
        county = st + co
        code = (r[f"{other}_statefips"].zfill(2), r[f"{other}_countyfips"].zfill(3))
        cell = Cell(_num(r["n1"]), _num(r["n2"]), _num(r["agi"]))
        flows = out.setdefault(county, CountyFlows(county))
        if cell.removed:
            flows.removed_parts += 1
        if code in (_TOTAL_ALL, _TOTAL_US, _TOTAL_SAME, _TOTAL_OTHER_STATE, _TOTAL_FOREIGN):
            flows.totals[code] = cell
        elif code == (st, co):
            flows.stayers = cell
        elif code in _POOLED or code in _REGIONS:
            if code in _POOLED:
                flows.pooled[code] = cell
        elif code[0] in STATE_FIPS.values() and code[1] != "000":
            flows.named[code[0] + code[1]] = cell
        # Any other code (foreign detail 57-001 to 57-007) is inside the foreign total.
    return out


# ----------------------------------------------------------------- finding files


def _source(ident: str):
    from visionhousing.data.registry import get_source

    return get_source(ident)


def _file_names() -> dict[str, str]:
    """Local file name by key (``components``, ``in-2324``, ``out-2324``...) from the registry."""
    names = {"components": _source(COMPONENTS_SOURCE).url_pattern.rsplit("/", 1)[1]}
    for direction, ident in IRS_SOURCES.items():
        src = _source(ident)
        for pair in IRS_PAIRS:
            names[f"{direction}-{pair}"] = src.url(pair=pair).rsplit("/", 1)[1]
    return names


def _folders(raw: Path) -> list[Path]:
    return [Path(raw) / RAW_SUBDIR, FALLBACK_RAW / RAW_SUBDIR]


def _find(raw: Path, name: str) -> Path | None:
    for folder in _folders(raw):
        if (folder / name).is_file():
            return folder / name
    return None


def fetch(raw: Path | str = FALLBACK_RAW, *, refresh: bool = False, client=None) -> list[Path]:
    """Download the Census file and the ten IRS files into ``<raw>/migration/``.

    Uses the project fetcher (:class:`visionhousing.data.http.HttpClient`) and the
    addresses in the source registry. Files already there are kept unless
    ``refresh``.
    """
    from visionhousing.data.http import HttpClient

    client = client or HttpClient()
    folder = Path(raw) / RAW_SUBDIR
    folder.mkdir(parents=True, exist_ok=True)
    urls = [_source(COMPONENTS_SOURCE).url_pattern]
    for ident in IRS_SOURCES.values():
        urls += [_source(ident).url(pair=p) for p in IRS_PAIRS]
    done = []
    for url in urls:
        dest = folder / url.rsplit("/", 1)[1]
        if refresh or not dest.is_file():
            client.download(url, dest)
        done.append(dest)
    return done


# ----------------------------------------------------------------- Census rows


def _period(first: int, last: int) -> str:
    return f"{first}-{last}"


def _census_rows(
    places: Iterable[Components], want: set[str], level: str, source: str
) -> list[dict[str, Any]]:
    out = []
    for c in places:
        years = sorted(c.population)
        start, last = years[0], years[-1]
        span = [y for y in years if y > start]  # the five yearly components
        mid = (c.population[last - 1] + c.population[last]) / 2
        for comp in _COMPONENT_COLUMNS:
            five = f"mig_{comp}_rate_5y"
            if five in want:
                total = sum(c.counts[comp][y] for y in span)
                out.append(
                    _row(
                        five,
                        level,
                        c.geoid,
                        _period(start, last),
                        1000 * total / c.population[start],
                        n=c.population[start],
                        source=source,
                    )
                )
            latest = f"mig_{comp}_rate_latest"
            if latest in want:
                out.append(
                    _row(
                        latest,
                        level,
                        c.geoid,
                        _period(last - 1, last),
                        1000 * c.counts[comp][last] / mid,
                        n=round(mid),
                        source=source,
                    )
                )
    return out


def county_sum_gap(components: dict[str, Components], state_fips: str) -> dict[str, float]:
    """Relative gap between the sum of a state's county counts and the state's own row.

    Returns ``{component: |sum of counties - state| / max(|state|, 1)}`` over the
    five-year totals. The Census file adds up exactly, so the gaps are zero; the
    acceptance check is "within 1%".
    """
    state = components[state_fips]
    counties = [c for g, c in components.items() if len(g) == 5 and g.startswith(state_fips)]
    out = {}
    for comp in _COMPONENT_COLUMNS:
        s = sum(state.counts[comp].values())
        k = sum(sum(c.counts[comp].values()) for c in counties)
        out[comp] = abs(k - s) / max(abs(s), 1)
    return out


# ----------------------------------------------------------------- IRS rows


def _row(
    ident: str,
    level: str,
    geoid: str,
    period: str,
    value: float | None,
    *,
    source: str,
    value_state: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    state = value_state or ("observed" if value is not None else "missing")
    return {
        "indicator": ident,
        "level": level,
        "geoid": geoid,
        "period": period,
        "value": value if state in ("observed", "true_zero", "imputed") else None,
        "value_state": state,
        "source_ids": source,
        **extra,
    }


def _pair_years(pair: str) -> tuple[int, int]:
    return 2000 + int(pair[:2]), 2000 + int(pair[2:])


def _gap(ident: str, county: str, period: str, source: str, state: str) -> dict[str, Any]:
    return _row(ident, "county", county, period, None, source=source, value_state=state)


def _missing_state(*cells: Cell | None) -> str | None:
    """``suppressed`` if a needed cell was removed, ``missing`` if a row is absent, else None."""
    if any(c is None for c in cells):
        return "missing"
    if any(c.removed for c in cells):  # type: ignore[union-attr]
        return "suppressed"
    return None


def _first_year_people(fin: CountyFlows, fout: CountyFlows) -> int | None:
    """People on the county's first-year returns: non-movers plus leavers (outflow file)."""
    stay, left = fout.stayers or fin.stayers, fout.totals.get(_TOTAL_ALL)
    if _missing_state(stay, left):
        return None
    return stay.people + left.people  # type: ignore[union-attr,operator]


def _pooled_ratio(
    inputs: BuildInputs,
    ident: str,
    county: str,
    by_pair: dict[str, tuple[float, float] | str],
    sources: str,
    *,
    scale: float = 1.0,
) -> dict[str, Any]:
    """A ratio for the latest pair, pooling earlier pairs only under the thin-data rule."""
    last_pair = IRS_PAIRS[-1]
    period = "-".join(str(y) for y in _pair_years(last_pair))
    latest = by_pair.get(last_pair)
    if latest is None or isinstance(latest, str):
        return _gap(ident, county, period, sources, latest or "missing")
    counts = {
        _pair_years(p)[1]: v
        for p, v in by_pair.items()
        if not isinstance(v, str) and v is not None and v[1] > 0
    }
    rule = thin_rule(inputs.indicator(ident), inputs.settings)
    pooled = pool_years(counts, last_year=_pair_years(last_pair)[1], rule=rule)
    if pooled is None or pooled.denominator <= 0:
        return _gap(ident, county, period, sources, "missing")
    return _row(
        ident,
        "county",
        county,
        _period(pooled.years[0] - 1, pooled.years[-1]),
        scale * pooled.numerator / pooled.denominator,
        source=sources,
        n=round(pooled.denominator),
        window=pooled.window,
        thin=pooled.thin,
    )


def _irs_county_rows(
    inputs: BuildInputs,
    counties: list[str],
    files: dict[str, dict[str, dict[str, CountyFlows]]],
    want: set[str],
) -> list[dict[str, Any]]:
    src_in, src_out = IRS_SOURCES["in"], IRS_SOURCES["out"]
    both = f"{src_in};{src_out}"
    last = IRS_PAIRS[-1]
    period = "-".join(str(y) for y in _pair_years(last))
    out: list[dict[str, Any]] = []
    empty = CountyFlows("")
    for county in counties:
        fin = {p: files["in"].get(p, {}).get(county, empty) for p in files["in"]}
        fout = {p: files["out"].get(p, {}).get(county, empty) for p in files["out"]}
        li, lo = fin.get(last, empty), fout.get(last, empty)
        # Counts: arrivals and leavers (returns, people); a "floor" when a part was removed.
        for ident, flows, attr, source in (
            ("mig_irs_returns_in", li, "returns", src_in),
            ("mig_irs_people_in", li, "people", src_in),
            ("mig_irs_returns_out", lo, "returns", src_out),
            ("mig_irs_people_out", lo, "people", src_out),
        ):
            if ident not in want:
                continue
            cell = flows.totals.get(_TOTAL_ALL)
            gap = _missing_state(cell)
            if gap:
                out.append(_gap(ident, county, period, source, gap))
                continue
            out.append(
                _row(
                    ident,
                    "county",
                    county,
                    period,
                    getattr(cell, attr),
                    source=source,
                    n=cell.returns,  # type: ignore[union-attr]
                    label="floor" if flows.removed_parts else "",
                )
            )

        def per_pair(fn, *, need_both: bool = False, fin=fin, fout=fout):
            res: dict[str, tuple[float, float] | str] = {}
            for p in IRS_PAIRS:
                a, b = fin.get(p), fout.get(p)
                if a is None or (need_both and b is None):
                    continue
                res[p] = fn(a, b)
            return res

        def ratio_in_out(a: CountyFlows, b: CountyFlows):
            ci, co = a.totals.get(_TOTAL_ALL), b.totals.get(_TOTAL_ALL)
            return _missing_state(ci, co) or (ci.returns, co.returns)

        def share(flows: CountyFlows):
            total = flows.totals.get(_TOTAL_ALL)
            other = flows.totals.get(_TOTAL_OTHER_STATE)
            foreign = flows.totals.get(_TOTAL_FOREIGN)
            gap = _missing_state(total)
            if gap:
                return gap
            if other is None or other.removed:  # the IRS removed every cell to other states
                return "suppressed"
            # A missing foreign total row means the IRS removed it (under 20 returns):
            # the share then counts other states only and is a floor.
            extra = foreign.returns if foreign is not None and not foreign.removed else 0
            return (other.returns + extra, total.returns)

        def agi(flows: CountyFlows):
            total = flows.totals.get(_TOTAL_ALL)
            gap = _missing_state(total)
            if gap or total.agi is None:  # type: ignore[union-attr]
                return gap or "suppressed"
            return (1000.0 * total.agi, total.returns)  # type: ignore[union-attr]

        def pooled_share(flows: CountyFlows):
            total = flows.totals.get(_TOTAL_ALL)
            gap = _missing_state(total)
            if gap:
                return gap
            pooled = sum(c.returns for c in flows.pooled.values() if not c.removed)
            return (pooled, total.returns)  # type: ignore[union-attr]

        def net_people(a: CountyFlows, b: CountyFlows):
            ci, co = a.totals.get(_TOTAL_ALL), b.totals.get(_TOTAL_ALL)
            gap = _missing_state(ci, co)
            base = _first_year_people(a, b)
            if gap or base is None:
                return gap or "missing"
            return (ci.people - co.people, base)  # type: ignore[union-attr,operator]

        specs = [
            ("mig_irs_in_out_ratio", per_pair(ratio_in_out, need_both=True), both, 1.0),
            ("mig_irs_net_people_rate", per_pair(net_people, need_both=True), both, 1000.0),
            ("mig_irs_other_state_share_in", per_pair(lambda a, b: share(a)), src_in, 1.0),
            (
                "mig_irs_other_state_share_out",
                per_pair(lambda a, b: share(b), need_both=True),
                src_out,
                1.0,
            ),
            ("mig_irs_agi_per_return_in", per_pair(lambda a, b: agi(a)), src_in, 1.0),
            (
                "mig_irs_agi_per_return_out",
                per_pair(lambda a, b: agi(b), need_both=True),
                src_out,
                1.0,
            ),
            ("mig_irs_pooled_share_in", per_pair(lambda a, b: pooled_share(a)), src_in, 1.0),
        ]
        for ident, by_pair, sources, scale in specs:
            if ident not in want:
                continue
            row = _pooled_ratio(inputs, ident, county, by_pair, sources, scale=scale)
            if ident.startswith("mig_irs_other_state_share") and row["value"] is not None:
                flows = li if ident.endswith("_in") else lo
                if _TOTAL_FOREIGN not in flows.totals:
                    row["label"] = "floor"
            out.append(row)
        ident = "mig_irs_net_people_rate_5pairs"
        if ident in want:
            out.append(_five_pairs(ident, county, fin, fout, both))
    return out


def _five_pairs(
    ident: str,
    county: str,
    fin: dict[str, CountyFlows],
    fout: dict[str, CountyFlows],
    sources: str,
) -> dict[str, Any]:
    """Net people over every pair, per 1,000 people on the first pair's first-year returns."""
    first, last = _pair_years(IRS_PAIRS[0])[0], _pair_years(IRS_PAIRS[-1])[1]
    period = _period(first, last)
    net = 0
    for p in IRS_PAIRS:
        a, b = fin.get(p), fout.get(p)
        if a is None or b is None:
            return _gap(ident, county, period, sources, "missing")
        ci, co = a.totals.get(_TOTAL_ALL), b.totals.get(_TOTAL_ALL)
        gap = _missing_state(ci, co)
        if gap:
            return _gap(ident, county, period, sources, gap)
        net += ci.people - co.people  # type: ignore[union-attr,operator]
    base = _first_year_people(fin[IRS_PAIRS[0]], fout[IRS_PAIRS[0]])
    if not base:
        return _gap(ident, county, period, sources, "missing")
    return _row(
        ident,
        "county",
        county,
        period,
        1000 * net / base,
        source=sources,
        n=base,
        window=len(IRS_PAIRS),
    )


def _flow_rows(
    latest_in: dict[str, CountyFlows],
    latest_out: dict[str, CountyFlows],
    want: set[str],
) -> list[dict[str, Any]]:
    """Every named county-to-county flow into, out of or within the state (latest pair)."""
    period = "-".join(str(y) for y in _pair_years(IRS_PAIRS[-1]))
    pairs: dict[tuple[str, str], tuple[Cell, str]] = {}
    for dest, flows in latest_in.items():
        for origin, cell in flows.named.items():
            pairs[(origin, dest)] = (cell, IRS_SOURCES["in"])
    for origin, flows in latest_out.items():
        for dest, cell in flows.named.items():
            # A pair inside the state is in both files; the inflow file's row is kept.
            pairs.setdefault((origin, dest), (cell, IRS_SOURCES["out"]))
    out = []
    for (origin, dest), (cell, source) in sorted(pairs.items()):
        for ident, attr in (("mig_irs_flow_returns", "returns"), ("mig_irs_flow_people", "people")):
            if ident not in want:
                continue
            value = getattr(cell, attr)
            out.append(
                {
                    "indicator": ident,
                    "origin": origin,
                    "destination": dest,
                    "period": period,
                    "value": value,
                    "value_state": "observed" if value is not None else "suppressed",
                    "n": cell.returns,
                    "source_ids": source,
                }
            )
    return out


def top_flows(
    rows: Iterable[dict[str, Any]],
    county: str,
    *,
    direction: str,
    k: int,
    indicator: str = "mig_irs_flow_returns",
) -> list[dict[str, Any]]:
    """The ``k`` largest named origins (``direction="in"``) or destinations (``"out"``) of a county.

    Reads flows-table rows (as written or as read back); withheld flows are
    left out, never ranked as zero. Ties keep the lower county code first.
    """
    own, other = ("destination", "origin") if direction == "in" else ("origin", "destination")
    mine = [
        r
        for r in rows
        if r["indicator"] == indicator
        and r[own] == county
        and r["value_state"] == "observed"
        and r.get("value") not in (None, "")
    ]
    mine.sort(key=lambda r: (-float(r["value"]), r[other]))
    return mine[:k]


# ----------------------------------------------------------------- builder


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Fill the migration indicators for one state (county rows and flows) or ``US`` (state rows).

    Raises:
        FileNotFoundError: Neither the Census file nor the IRS files have been fetched.
    """
    want = set(indicators)
    names = _file_names()
    out = Rows()
    comp_path = _find(inputs.raw, names["components"])
    irs_paths = {
        d: {p: _find(inputs.raw, names[f"{d}-{p}"]) for p in IRS_PAIRS} for d in IRS_SOURCES
    }
    have_irs = all(irs_paths[d][IRS_PAIRS[-1]] for d in IRS_SOURCES)
    if comp_path is None and not have_irs:
        raise FileNotFoundError(
            f"{names['components']} and {names['in-' + IRS_PAIRS[-1]]}: "
            "run `python -m visionhousing.context.indicators.migration fetch`"
        )
    comps = read_components(comp_path) if comp_path is not None else {}
    if inputs.state == US:
        states = [c for g, c in sorted(comps.items()) if len(g) == 2]
        out.state = _census_rows(states, want, "state", COMPONENTS_SOURCE)
        return out
    fips = STATE_FIPS[inputs.state]
    counties = [c for g, c in sorted(comps.items()) if len(g) == 5 and g.startswith(fips)]
    out.county = _census_rows(counties, want, "county", COMPONENTS_SOURCE)
    if have_irs:
        files = {
            d: {p: read_irs(path, d, fips) for p, path in irs_paths[d].items() if path is not None}
            for d in IRS_SOURCES
        }
        latest_in, latest_out = files["in"][IRS_PAIRS[-1]], files["out"][IRS_PAIRS[-1]]
        codes = sorted(set(latest_in) | set(latest_out) | {c.geoid for c in counties})
        out.county += _irs_county_rows(inputs, codes, files, want)
        out.flows = _flow_rows(latest_in, latest_out, want)
    return out


def main(argv: list[str] | None = None) -> int:
    """``python -m visionhousing.context.indicators.migration fetch [--raw DIR] [--refresh]``."""
    parser = argparse.ArgumentParser(description="Fetch the migration context sources")
    parser.add_argument("step", choices=["fetch"])
    parser.add_argument("--raw", type=Path, default=FALLBACK_RAW, help="download folder")
    parser.add_argument("--refresh", action="store_true", help="download again")
    args = parser.parse_args(argv)
    for path in fetch(args.raw, refresh=args.refresh):
        print(f"migration fetch: {path} ({path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
