"""Where and when a state's housing rights reach, place by place (Oregon, Washington, Maine).

Plain-language summary
----------------------
Oregon, Washington and Maine already have state laws that do part of what the ADU,
missing-middle, parking and transit-oriented density benchmarks ask. Their rights
hold in the no-reform case as well as under the reform, so the benchmarks may count
only what goes beyond them (the already-legal method). This module answers the law
side of that question; :mod:`visionhousing.engine.place_rights` turns the answer into
the inputs the benchmark funnels take.

The settings are the ``or_application``, ``wa_application`` and ``me_application``
blocks of ``assumptions/law/statutory_rights.yaml``. Each block names:

- **place groups**: kinds of places a statute reaches, tested by script on the counts
  in the pack (``places_2020``: each place's 2020 population, kind and counties;
  ``counties``: each county's 2020 population). For example "cities of more than 2,500
  people" or "the unincorporated part of counties of 50,000 or more". Where a block
  names a state population estimate as its count (``population_count``; Washington:
  the Office of Financial Management's April 1 estimates, the count its statutes
  name), a city's size is that estimate (the engine joins it in); county sizes keep
  the 2020 counts. No list of places is typed anywhere: the groups are rules,
  applied to the counts.
- **parts** (``adu``, ``missing_middle``, ``parking``, ``tod``): the provision, the
  areas it reaches (one or more place groups, each with the day it starts there), and
  for missing middle the homes it already allows on a lot (read from the provision's
  own terms).

A part reaches an area in a window year only when (a) a verified timeline record has
its provision in force on the block's read day of that year, known by the run's
knowledge date, and (b) the area's own start date (a county group's deadline, a city
size's deadline) is on or before that day. Each tract's share of its 2020 homes in a
reached area is then the tract's covered share that year (``tract_places``: each
tract's homes split by place). Two special groups need no place table: ``statewide``
(every tract) and ``growth_area_stand_in`` (a per-tract share the engine works out
from the tract's Census urban class and two judgement entries).

Unknown stays unknown: a county name in the settings that matches no county of the
pack, or a county that no county group names, stops with an error, never a guess.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.law.rights import load_rights
from visionhousing.law.timeline import TimelineRecord

__all__ = [
    "APPLICATION_KEYS",
    "TRACT_GROUPS",
    "add_months",
    "application",
    "application_states",
    "area_masks",
    "part_tests_sizes",
    "part_years",
    "place_rows",
    "read_dates",
    "term",
    "tract_shares",
    "uses_place_tables",
]

APPLICATION_KEYS = ("or_application", "wa_application", "me_application")
"""Blocks of ``assumptions/law/statutory_rights.yaml`` read by this module."""

TRACT_GROUPS = ("statewide", "growth_area_stand_in")
"""Place groups that are worked out per tract, without the place tables."""

INCORPORATED = "incorporated"
"""``places_2020.place_type`` of a city, town or village."""


def application(state: str, rights: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """The state's block, or ``None`` when no block of this module names the state."""
    rights = load_rights() if rights is None else rights
    st = str(state).upper()
    for key in APPLICATION_KEYS:
        block = rights.get(key) or {}
        if st in {str(s).upper() for s in block.get("states") or ()}:
            return {**dict(block), "key": key}
    return None


def application_states(rights: Mapping[str, Any] | None = None) -> tuple[str, ...]:
    """Every state a block of this module names."""
    rights = load_rights() if rights is None else rights
    out = {
        str(s).upper()
        for key in APPLICATION_KEYS
        for s in (rights.get(key) or {}).get("states") or ()
    }
    return tuple(sorted(out))


def term(rights: Mapping[str, Any], provision: str, version: str, path: str) -> Any:
    """A value of a provision version's terms by dotted path, following ``inherits``.

    ``path`` like ``"missing_middle.large.units_max_per_lot"``; a number in the path
    indexes a list (``"missing_middle.units_per_lot_min.0.base"``).

    Raises:
        KeyError: The path is not in the version's terms nor in the version it inherits.
    """
    versions = rights["provisions"][provision]["versions"]
    seen: set[str] = set()
    vid = version
    while vid and vid not in seen:
        seen.add(vid)
        node: Any = versions[vid]
        found = True
        for part in path.split("."):
            if isinstance(node, list) and part.isdigit() and int(part) < len(node):
                node = node[int(part)]
            elif isinstance(node, Mapping) and part in node:
                node = node[part]
            else:
                found = False
                break
        if found:
            return node
        top = versions[vid].get(path.split(".")[0]) if isinstance(versions[vid], Mapping) else None
        vid = str(top.get("inherits")) if isinstance(top, Mapping) and top.get("inherits") else ""
    raise KeyError(f"{provision}/{version}: no term {path!r}")


def read_dates(app: Mapping[str, Any], years: Iterable[int]) -> tuple[date, ...]:
    """The day each window year is read on (``read_on`` of the block, month-day)."""
    month, day = (int(x) for x in str(app.get("read_on", "07-01")).split("-"))
    return tuple(date(int(y), month, day) for y in years)


def part_years(
    app: Mapping[str, Any],
    part: Mapping[str, Any],
    state: str,
    years: Sequence[int],
    *,
    rights: Mapping[str, Any] | None = None,
    records: Iterable[TimelineRecord] | None = None,
    as_of: date | None = None,
) -> tuple[tuple[str, ...], tuple[Mapping[str, Any] | None, ...]]:
    """For each window year: the record id in force on its read day, and that version's terms.

    ``("", None)`` for a year when no verified record known by ``as_of`` has the
    part's provision in force on that day.
    """
    from visionhousing.law.state_rights import right_in_force

    rights = load_rights() if rights is None else rights
    recs = list(records) if records is not None else None
    ids: list[str] = []
    terms: list[Mapping[str, Any] | None] = []
    spec = {"provision": part["provision"], "read_on": app.get("read_on", "07-01")}
    for y in years:
        rid, t = right_in_force(spec, state, int(y), rights=rights, records=recs, as_of=as_of)
        ids.append(rid)
        terms.append(t)
    return tuple(ids), tuple(terms)


def uses_place_tables(part: Mapping[str, Any]) -> bool:
    """Whether any area of the part names a place group (not a tract-level group)."""
    return any(
        g not in TRACT_GROUPS for area in part.get("areas") or () for g in area.get("groups") or ()
    )


SIZE_TESTS = frozenset(
    {"more_than", "at_least", "less_than", "at_most", "county_has_place_at_least"}
)
"""Place-group keys that test a city's own size (the count a population-count rule sets);
the ``county_population_*`` keys test county sizes, which keep the 2020 counts."""


def part_tests_sizes(app: Mapping[str, Any], part: Mapping[str, Any]) -> bool:
    """Whether a place group of the part (its ``areas`` or ``levels``) tests a city's size.

    A part that tests only county sizes and place kinds (Washington's ADU and
    station-area rules) reads no city count, so its population-count rule is not used.
    """
    groups = app.get("place_groups") or {}
    names = {
        str(g)
        for area in [*(part.get("areas") or ()), *(part.get("levels") or ())]
        for g in area.get("groups") or ()
    }
    return any(set(groups.get(g) or {}) & SIZE_TESTS for g in names)


def _county_word(name: str) -> str:
    text = " ".join(str(name).split())
    return text[: -len(" County")] if text.endswith(" County") else text


def place_rows(
    tract_places: pd.DataFrame,
    places: pd.DataFrame,
    counties: pd.DataFrame,
    place_population: Mapping[str, float] | None = None,
) -> pd.DataFrame:
    """One row per tract piece, with what the place-group rules test.

    Columns: ``tract``, ``county``, ``place``, ``homes`` (2020 housing units of the
    piece), ``incorporated``, ``place_pop`` (2020 count; 0 outside incorporated
    places), ``county_pop`` (2020 count), ``county_name`` (without " County"),
    ``county_top_place_pop`` (2020 count of the county's largest incorporated place).

    ``place_population`` (the state estimate the run's population count reads, place
    code to count) replaces the 2020 count of each place it names in ``place_pop`` and
    ``county_top_place_pop``; a place it does not name keeps its 2020 count. The
    homes and county counts stay the 2020 ones.
    """
    pop = pd.to_numeric(places["population_2020"], errors="coerce").fillna(0.0)
    code = places["place"].astype(str).str.zfill(5)
    if place_population is not None:
        est = {str(k).zfill(5): float(v) for k, v in place_population.items()}
        pop = code.map(est).fillna(pop).astype(float)
    pl = places.assign(
        place=code,
        pop=pop,
        inc=places["place_type"].astype(str) == INCORPORATED,
    )
    inc_pop = pl.loc[pl["inc"]].set_index("place")["pop"]
    rows = pd.DataFrame(
        {
            "tract": tract_places["tract"].astype(str),
            "county": tract_places["county"].astype(str).str.zfill(5),
            "place": tract_places["place"].astype(str).str.zfill(5),
            "homes": pd.to_numeric(tract_places["housing_units_2020"], errors="coerce").fillna(0.0),
        }
    )
    rows["incorporated"] = rows["place"].isin(set(inc_pop.index))
    rows["place_pop"] = rows["place"].map(inc_pop).fillna(0.0).astype(float)
    cpop_col = "population_2020" if "population_2020" in counties else "population"
    cty = counties.assign(geoid=counties["geoid"].astype(str).str.zfill(5))
    cpop = pd.to_numeric(cty[cpop_col], errors="coerce").fillna(0.0)
    rows["county_pop"] = rows["county"].map(dict(zip(cty["geoid"], cpop, strict=True))).fillna(0.0)
    names = {g: _county_word(n) for g, n in zip(cty["geoid"], cty["name"], strict=True)}
    rows["county_name"] = rows["county"].map(names).fillna("")
    top = rows.loc[rows["incorporated"]].groupby("county")["place_pop"].max()
    rows["county_top_place_pop"] = rows["county"].map(top).fillna(0.0)
    return rows


_POP_TESTS = {
    "more_than": ("place_pop", np.greater),
    "at_least": ("place_pop", np.greater_equal),
    "less_than": ("place_pop", np.less),
    "at_most": ("place_pop", np.less_equal),
    "county_population_more_than": ("county_pop", np.greater),
    "county_population_at_least": ("county_pop", np.greater_equal),
    "county_population_less_than": ("county_pop", np.less),
    "county_has_place_at_least": ("county_top_place_pop", np.greater_equal),
}
GROUP_KEYS = frozenset({"kind", "in_counties", "not_in_counties", *_POP_TESTS})
"""Keys a place group may use (anything else stops with an error)."""


def _check_counties(names: Iterable[str], rows: pd.DataFrame, where: str) -> None:
    known = set(rows["county_name"])
    missing = sorted(str(n) for n in names if str(n) not in known)
    if missing:
        raise ValueError(f"{where}: counties not in the pack: {', '.join(missing)}")


def group_mask(rows: pd.DataFrame, name: str, spec: Mapping[str, Any]) -> np.ndarray:
    """Which tract pieces a place group holds (``spec`` from ``place_groups``)."""
    unknown = sorted(set(spec) - GROUP_KEYS)
    if unknown:
        raise ValueError(f"place group {name}: unknown keys {unknown}")
    kind = str(spec.get("kind", INCORPORATED))
    if kind == INCORPORATED:
        mask = rows["incorporated"].to_numpy(bool).copy()
    elif kind == "unincorporated":
        mask = ~rows["incorporated"].to_numpy(bool)
    else:
        raise ValueError(f"place group {name}: kind must be incorporated or unincorporated")
    for key, (col, op) in _POP_TESTS.items():
        if key in spec:
            mask &= op(rows[col].to_numpy(float), float(spec[key]))
    for key, keep in (("in_counties", True), ("not_in_counties", False)):
        if key in spec:
            names = [str(n) for n in spec[key]]
            _check_counties(names, rows, f"place group {name}")
            hit = rows["county_name"].isin(names).to_numpy(bool)
            mask &= hit if keep else ~hit
    return mask


def _county_group_dates(app: Mapping[str, Any], rows: pd.DataFrame, field: str) -> np.ndarray:
    """Per tract piece, the county group's date ``field`` (object array of dates)."""
    groups = app.get("county_groups") or {}
    by_name: dict[str, date] = {}
    for g, spec in groups.items():
        when = spec[field]
        when = when if isinstance(when, date) else date.fromisoformat(str(when))
        for n in spec["counties"]:
            if str(n) in by_name:
                raise ValueError(f"county {n} is in two county groups")
            by_name[str(n)] = when
        _check_counties(spec["counties"], rows, f"county group {g}")
    missing = sorted(set(rows["county_name"]) - set(by_name))
    if missing:
        raise ValueError(f"counties in no county group: {', '.join(missing)}")
    return rows["county_name"].map(by_name).to_numpy(object)


def add_months(day: date, months: int) -> date:
    """``day`` moved by ``months`` whole months; a month's last day stays its last day."""
    y, m = divmod(day.month - 1 + int(months), 12)
    year, month = day.year + y, m + 1
    last = calendar.monthrange(year, month)[1]
    at_end = day.day == calendar.monthrange(day.year, day.month)[1]
    return date(year, month, last if at_end else min(day.day, last))


START_KEYS = frozenset({"county_group", "after_months"})
"""Keys of a ``start`` given as a county group's date."""


def area_masks(
    app: Mapping[str, Any],
    part: Mapping[str, Any],
    rows: pd.DataFrame,
    days: Sequence[date],
) -> list[np.ndarray]:
    """For each area of the part, a ``(years, pieces)`` boolean: reached on each read day.

    An area's ``start`` is absent (reached whenever the provision is in force), a
    date, or ``{county_group: <field>}`` (the date of that field in the county's
    group, ``county_groups`` of the block), optionally ``after_months: <n>`` whole
    months later (Washington: a city that passed a size line after 2020 takes the
    new level 12 months after its next progress report, five years after its
    county group's plan update, RCW 36.70A.635(11)(b)).
    """
    groups = app.get("place_groups") or {}
    out = []
    for area in part.get("areas") or ():
        names = [str(g) for g in area.get("groups") or ()]
        unknown = [g for g in names if g not in groups]
        if unknown:
            raise ValueError(f"unknown place groups {unknown}")
        hit = np.zeros(len(rows), dtype=bool)
        for g in names:
            hit |= group_mask(rows, g, groups[g])
        start = area.get("start")
        if start is None:
            when = np.full(len(rows), date.min, dtype=object)
        elif isinstance(start, Mapping):
            unknown_keys = sorted(set(start) - START_KEYS)
            if unknown_keys:
                raise ValueError(f"start {dict(start)}: unknown keys {unknown_keys}")
            when = _county_group_dates(app, rows, str(start["county_group"]))
            if start.get("after_months"):
                months = int(start["after_months"])
                when = np.array([add_months(w, months) for w in when], dtype=object)
        else:
            d0 = start if isinstance(start, date) else date.fromisoformat(str(start))
            when = np.full(len(rows), d0, dtype=object)
        reached = np.array([[hit[i] and when[i] <= d for i in range(len(rows))] for d in days])
        out.append(reached.reshape(len(days), len(rows)))
    return out


def tract_shares(rows: pd.DataFrame, geoids: Iterable[str], values: np.ndarray) -> np.ndarray:
    """``(years, tracts)`` homes-weighted mean of a per-piece value over each tract's pieces.

    ``values`` is ``(years, pieces)``. A tract with no piece (or no homes) gets 0.
    """
    vals = np.asarray(values, dtype=float)
    homes = rows["homes"].to_numpy(float)
    tracts = rows["tract"].to_numpy(str)
    order = [str(g) for g in geoids]
    idx = {g: i for i, g in enumerate(order)}
    pos = np.array([idx.get(t, -1) for t in tracts])
    keep = pos >= 0
    out = np.zeros((vals.shape[0], len(order)))
    tot = np.zeros(len(order))
    np.add.at(tot, pos[keep], homes[keep])
    for y in range(vals.shape[0]):
        acc = np.zeros(len(order))
        np.add.at(acc, pos[keep], (homes * vals[y])[keep])
        out[y] = np.where(tot > 0, acc / np.where(tot > 0, tot, 1.0), 0.0)
    return out
