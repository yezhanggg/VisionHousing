"""State rights of Oregon, Washington and Maine in the no-reform case, as benchmark inputs.

Plain-language summary
----------------------
Oregon, Washington and Maine already give, by state law, part of what four benchmark
reforms ask: an ADU with a house, two to four homes on a lot, lower parking minimums
and (Oregon, Washington) denser zoning near transit. Those rights hold with and without
the reform, so each benchmark counts only what goes beyond them, the same "already
legal" idea the tool uses for local rules. :mod:`visionhousing.law.place_rights` says
where and in which window years a right reaches (place groups tested on the 2020
Census counts, county-group and city-size start dates); this module turns that into
the plain inputs the benchmark funnels already take. A city's size is the count the
state's block names (``population_count``; Washington: the Office of Financial
Management's April 1 estimates, the count RCW 36.70A.635 and RCW 35.21.994 name,
joined in from the pack table ``places_state_estimate``); a block naming none uses the
2020 Census counts. A named variant's option ``population_count`` picks another count
of the block (Washington: ``census_2020``). County sizes keep the 2020 counts.

- **ADU** (:func:`adu_rule`): a per-tract already-legal rule for the ADU funnel,
  ``legal = s + c x d x r x (1 - s)``: ``s`` the statewide already-legal range
  (``adu.already_legal_share``), ``c`` the tract's share of 2020 homes in reached places
  (averaged over the window years), ``d`` the share of reached lots holding the homes the
  statute names, ``r`` the reach entry the state's block names (Oregon and Washington:
  ``adu.state_right_reach_share``; Maine: one minus ``adu.me_cap_below_benchmark_share``,
  the lots in towns capping ADU size below the benchmark's).
- **Missing middle** (:func:`middle_floor`): a dated floor for the missing-middle
  funnel (:class:`visionhousing.scenarios.missing_middle.MiddleFloor`). Oregon and
  Washington: on reached lots the homes the statute allows (read from the provision's
  terms) are "already allowed", year by year; elsewhere one home. Maine: two service
  classes (in a growth area or served by public water and sewer, or not), from the
  tract's Census urban class and two judgement shares, with the 2024 and 2027 texts on
  their own dates and the 2024 text as the rights the permit history already holds.
- **Parking** (:func:`parking_reach`): one factor per county,
  ``1 - q x (homes-weighted reached share)``, ``q`` a fixed delivered-share entry,
  multiplied into the county reach factor of the parking benchmark.
- **Transit-oriented density** (:func:`tod_land`): per draw and tract, the share of
  developable land near stops the benchmark may still use, ``1 - c x q``, ``q`` the
  land-share entry (drawn), passed to the TOD funnel as its land factor.

A state without a block, or a right not in force in any window year (or not known by
the run's knowledge date), leaves the benchmark exactly as it was. A right in force
whose areas need the place tables (``tract_places``, ``places_2020``) in a pack that
lacks them stops with :class:`~visionhousing.engine.state_rights.StateRightsTablesMissingError`.
The scenario modules never import the law package; plain arrays are passed in.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.engine.state_rights import (
    LEGAL_PARAM,
    NOTE_PREFIXES,
    StateRightsTablesMissingError,
    _table,
    estimate_or_census,
    uses_estimate,
)

__all__ = [
    "COUNTED_NOWHERE",
    "PLACE_SOURCES",
    "Coverage",
    "PlaceAduRight",
    "adu_rule",
    "coverage",
    "middle_floor",
    "parking_reach",
    "tod_land",
]

YEAR_PARAMS = ("baseline.first_year", "baseline.horizon_years")
PLACE_SOURCES = ("census_baf_2020_place", "census_place_codes_2020", "tiger_2020_tabblock")
"""Sources of the place tables the place groups are tested on."""

COUNTED_NOWHERE = (
    "Homes built under the state law itself are in the baseline (it follows past permits) "
    "and are not counted again by the benchmark."
)


def _as_of(as_of: Any) -> Any:
    if as_of != "run":
        return as_of
    from visionhousing.law.inforce import knowledge_date, resolve_as_of

    return knowledge_date(resolve_as_of(None))


def _years(ledger: Any) -> tuple[int, ...]:
    first = int(ledger[YEAR_PARAMS[0]].central)
    return tuple(range(first, first + int(ledger[YEAR_PARAMS[1]].central)))


def _urban(state: Any, app: Mapping[str, Any]) -> np.ndarray:
    """1 for a tract whose area type counts as Census urban (growth-area stand-in), else 0."""
    spec = app.get("growth_area_stand_in") or {}
    kinds = {str(k) for k in spec.get("urban_area_types") or ()}
    col = state.tracts.get("area_type")
    if col is None:
        return np.zeros(len(state.tracts))
    return col.astype(str).isin(kinds).to_numpy(float)


def _growth_share(state: Any, app: Mapping[str, Any], ledger: Any) -> np.ndarray:
    """Per tract, central share of lots in a growth area or served (``a x urban + b x rural``)."""
    spec = app["growth_area_stand_in"]
    urban = _urban(state, app)
    a = float(ledger[str(spec["in_urban"])].central)
    b = float(ledger[str(spec["in_rural"])].central)
    return np.clip(urban * a + (1.0 - urban) * b, 0.0, 1.0)


@dataclass(frozen=True)
class Coverage:
    """Where one part of a state's block reaches, year by year.

    Attributes:
        key: Part name (``adu``, ``missing_middle``, ``parking``, ``tod``).
        years: Window years.
        records: Timeline record in force on each year's read day (``""`` if none).
        share: ``(years, tracts)`` share of each tract's 2020 homes reached.
        places: Names of the incorporated places reached in some year, largest first.
        groups: Tract-level groups used (``statewide``, ``growth_area_stand_in``).
        sources: Registry ids: the records' sources, and the place tables' when used.
        ids: Ledger ids the coverage read (the window years, and the growth-area
            shares when that group is used), for the records' ``assumption_ids``.
    """

    key: str
    years: tuple[int, ...]
    records: tuple[str, ...]
    share: np.ndarray
    places: tuple[str, ...]
    groups: tuple[str, ...]
    sources: tuple[str, ...]
    count: Mapping[str, Any] | None = None
    ids: tuple[str, ...] = ()

    @property
    def mean(self) -> np.ndarray:
        """Per tract, the share averaged over the window years (each year read on its day)."""
        return self.share.mean(axis=0)

    @property
    def in_force_years(self) -> tuple[int, ...]:
        """The window years in which the provision is in force."""
        return tuple(y for y, r in zip(self.years, self.records, strict=True) if r)


def count_rule(
    app: Mapping[str, Any] | None, population_count: str | None, state: Any = None
) -> dict[str, Any]:
    """The population-count rule a run's place sizes use (``{}``: the 2020 Census counts).

    ``population_count`` (a named variant's option) names a key of the block's
    ``population_count_variants``; without it the block's default ``population_count``
    (a key of the same map, or ``census_2020_decennial``) is used, and a block naming
    neither uses the 2020 Census.
    With ``state``, a default that reads a state estimate the pack does not hold gives
    the 2020 Census in its place, with a note that says so
    (:func:`~visionhousing.engine.state_rights.estimate_or_census`).

    Raises:
        ValueError: the option (or the default) names no count of the state's block.
    """
    from visionhousing.engine.state_rights import CENSUS_COUNTS

    app = app or {}
    name = population_count or app.get("population_count")
    if not name:
        return {}
    variants = app.get("population_count_variants") or {}
    if name not in variants:
        if not population_count and str(name) in CENSUS_COUNTS:
            return {}  # a block whose default is the 2020 Census (Oregon, Maine)
        raise ValueError(
            f"population_count {name!r} is not a population count of this state's "
            f"law block (known: {sorted(variants) or 'none'})"
        )
    rule = dict(variants[name])
    if not population_count and state is not None:
        rule = estimate_or_census(state, rule)
    return rule


def _rows(
    state: Any, population_count: str | None = None, *, census: bool = False
) -> pd.DataFrame | None:
    """Tract pieces with what the place groups test.

    The place sizes are the count :func:`count_rule` names (the block's default, or a
    named variant's option ``population_count``); ``census``: the 2020 Census counts
    whatever the block names (Washington's middle-housing levels sized on the 2020
    data, RCW 36.70A.635(11)(a)).
    """
    from visionhousing.engine.state_rights import estimate_column
    from visionhousing.law.place_rights import application, place_rows

    tp, places = _table(state, "tract_places"), _table(state, "places_2020")
    counties = _table(state, "counties")
    if counties is None:
        counties = getattr(state, "counties", None)
    if tp is None or places is None or counties is None:
        return None
    rule = {} if census else count_rule(application(state.state), population_count, state)
    est = uses_estimate(rule)
    key = ("place_rights", "rows", *((str(rule["count"]),) if est else ()))
    derived = getattr(state, "derived", None)
    if derived is not None and key in derived:
        return derived[key]
    estimate = None
    if est:
        joined, _missing = estimate_column(state, places, str(rule["count"]))
        estimate = dict(
            zip(
                joined["place"].astype(str).str.zfill(5),
                joined["population_estimate"].astype(float),
                strict=True,
            )
        )
    rows = place_rows(tp, places, counties, estimate)
    if derived is not None:
        derived[key] = rows
    return rows


def _count_words(app: Mapping[str, Any], rule: Mapping[str, Any]) -> str:
    """How the place groups were found, for the run notes.

    ``rule`` is the count the part's place sizes used (``{}``: the 2020 Census, with the
    block's ``statute_count`` words); a rule's own ``note`` follows its words.
    """
    note = " ".join(str(rule.get("note") or "").split())
    if uses_estimate(rule):
        words = f"found by script from {rule.get('words') or rule.get('count')}."
    elif rule:
        words = f"found by script from {rule.get('words') or 'the 2020 Census counts'}."
    else:
        words = "found by script from the 2020 Census counts."
        note = str(app.get("statute_count") or "").strip()
    return f"{words} {note}".strip()


def _record_sources(state: str, ids: Sequence[str], records: Any) -> set[str]:
    from visionhousing.law.state_rights import state_records

    recs = list(records) if records is not None else state_records(state)
    want = {i for i in ids if i}
    return {str(r.source_id) for r in recs if r.record_id in want and getattr(r, "source_id", "")}


def _citation(state: str, ids: Sequence[str], records: Any) -> str:
    from visionhousing.law.state_rights import state_records

    recs = list(records) if records is not None else state_records(state)
    want = list(dict.fromkeys(i for i in ids if i))
    cites = [str(r.citation) for i in want for r in recs if r.record_id == i and r.citation]
    return "; ".join(dict.fromkeys(cites)) or ", ".join(want)


def _part(state: Any, key: str, rights: Any) -> tuple[dict[str, Any] | None, Any]:
    from visionhousing.law.place_rights import application

    app = application(state.state, rights)
    if app is None or not app.get(key):
        return None, None
    return app, app[key]


def coverage(
    state: Any,
    key: str,
    ledger: Any,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
    population_count: str | None = None,
) -> Coverage | None:
    """Where part ``key`` of the state's block reaches in each window year, or ``None``.

    ``population_count`` (a named variant's option): place sizes from the state
    estimate the block's ``population_count_variants`` names.

    ``None`` when the state has no block or part, or the part's provision is in force
    in no window year (known by the knowledge date ``as_of``).

    Raises:
        StateRightsTablesMissingError: the part is in force and names place groups, but
            the pack has no place tables (run ``tract-crosswalks``).
    """
    from visionhousing.law.place_rights import (
        TRACT_GROUPS,
        area_masks,
        part_tests_sizes,
        part_years,
        read_dates,
        tract_shares,
        uses_place_tables,
    )

    app, part = _part(state, key, rights)
    rule = count_rule(app, population_count)  # an unknown option stops here
    if part is None:
        return None
    # A part that tests no city size (only county sizes and place kinds) reads no city
    # count: its places are found on the 2020 counts and it cites no estimate.
    sized = part_tests_sizes(app, part)
    rule = count_rule(app, population_count, state) if sized else {}
    years = _years(ledger)
    when = _as_of(as_of)
    ids, terms = part_years(
        app, part, state.state, years, rights=rights, records=records, as_of=when
    )
    live = np.array([t is not None for t in terms], dtype=float)
    if not live.any():
        return None
    geoids = state.tracts["geoid"].astype(str)
    n = len(geoids)
    share = np.zeros((len(years), n))
    places: tuple[str, ...] = ()
    used: list[str] = []
    read: list[str] = list(YEAR_PARAMS)
    sources = _record_sources(state.state, ids, records)
    areas = list(part.get("areas") or ())
    if uses_place_tables(part):
        rows = _rows(state, population_count, census=not sized)
        if rows is None:
            raise StateRightsTablesMissingError(
                f"{state.state}: a state {key} right is in force in the window ({ids[-1]}), but "
                "the pack has no place tables (tract_places, places_2020). Run `visionhousing "
                f"tract-crosswalks --state {state.state}` first; without them the benchmark "
                "would count homes the state law already allows."
            )
        place_areas = {
            "areas": [
                {**a, "groups": [g for g in a["groups"] if g not in TRACT_GROUPS]}
                for a in areas
                if any(g not in TRACT_GROUPS for g in a["groups"])
            ]
        }
        masks = area_masks(app, place_areas, rows, read_dates(app, years))
        hit = np.zeros((len(years), len(rows)), dtype=bool)
        for m in masks:
            hit |= m
        share = np.maximum(share, tract_shares(rows, geoids, hit.astype(float)))
        reached = rows.loc[hit.any(axis=0) & rows["incorporated"].to_numpy(bool)]
        names = _place_names(state, reached)
        places = names
        sources |= set(PLACE_SOURCES)
        if uses_estimate(rule) and rule.get("source_id"):
            sources.add(str(rule["source_id"]))
    for a in areas:
        for g in a.get("groups") or ():
            if g == "statewide":
                share = np.maximum(share, np.ones((len(years), n)))
                used.append(g)
            elif g == "growth_area_stand_in":
                share = np.maximum(
                    share, np.tile(_growth_share(state, app, ledger), (len(years), 1))
                )
                used.append(g)
                spec = app["growth_area_stand_in"]
                read += [str(spec["in_urban"]), str(spec["in_rural"])]
    share = share * live[:, None]
    return Coverage(
        key=key,
        years=years,
        records=ids,
        share=np.clip(share, 0.0, 1.0),
        places=places,
        groups=tuple(dict.fromkeys(used)),
        sources=tuple(sorted(sources)),
        count=rule or None,
        ids=tuple(dict.fromkeys(read)),
    )


def _place_names(state: Any, reached: pd.DataFrame) -> tuple[str, ...]:
    places = _table(state, "places_2020")
    if places is None or reached.empty:
        return ()
    pl = places.assign(place=places["place"].astype(str).str.zfill(5))
    pl = pl[pl["place"].isin(set(reached["place"]))].copy()
    pl["pop"] = pd.to_numeric(pl["population_2020"], errors="coerce").fillna(0)
    return tuple(str(n) for n in pl.sort_values("pop", ascending=False)["name"])


def _names(places: Sequence[str], k: int = 5) -> str:
    head = list(places[:k])
    more = len(places) - len(head)
    return ", ".join(head) + (f" and {more} more" if more > 0 else "")


def _years_words(cov: Coverage) -> str:
    live = cov.in_force_years
    if len(live) == len(cov.years):
        return f"in force in every window year ({cov.years[0]}-{cov.years[-1]})"
    return "in force in " + ", ".join(str(y) for y in live) + " (read on each year's read day)"


def _common_notes(app: Mapping[str, Any], cov: Coverage, records: Any, state: str) -> list[str]:
    out = [
        f"The law: {_citation(state, cov.records, records)}.",
        f"The right is {_years_words(cov)}.",
    ]
    if cov.places:
        out.append(
            f"Places reached ({len(cov.places)}): {_names(cov.places)}; "
            + _count_words(app, cov.count or {})
        )
    elif (cov.count or {}).get("stand_in_for"):
        # The statute's count is missing from the pack: say so even with no place reached.
        out.append(" ".join(str((cov.count or {}).get("note") or "").split()))
    out += [str(s) for s in app.get("stand_ins") or ()]
    return out


# ---------------------------------------------------------------- ADU


@dataclass(frozen=True)
class PlaceAduRight:
    """Each tract's already-legal ADU share with a state ADU right (per draw).

    Attributes:
        ids: Ledger ids the rule draws (the statewide share and the reach entry).
        covered: Tract share of 2020 homes reached by the right (window-year mean).
        homes: Tract homes by structure (``units_1_detached`` ...).
        building_types: The lot kinds the scenario reaches.
        host_types: The lot kinds the statute names (``sf_detached``, ``sf_attached``).
        reach_id: Ledger id of the reach entry.
        one_minus: The reach is one minus the entry (Maine: lots in towns capping size).
        version: Timeline record in force in the first window year with the right.
        notes: Plain notes for the run.
        source_ids: Registry ids behind the rule.
    """

    ids: tuple[str, ...]
    covered: np.ndarray
    homes: Mapping[str, np.ndarray]
    building_types: tuple[str, ...]
    host_types: tuple[str, ...]
    reach_id: str
    one_minus: bool
    version: str
    notes: tuple[str, ...]
    source_ids: tuple[str, ...] = ()
    blends_base: bool = True
    record_key: str = "already_legal_share_state_right"
    record_name: str = (
        "share of reached lots where the benchmark ADU is already legal (state ADU right where "
        "it reaches, local rules elsewhere)"
    )
    record_expression: str = (
        "sum over tracts of lots x (s + c x d x r x (1 - s)) / sum of lots, in each draw"
    )

    def host_share(self, col: Mapping[str, np.ndarray]) -> np.ndarray:
        """``(draws, tracts)`` share of reached lots that hold a home the statute names."""
        from visionhousing.engine.state_rights import HOMES_PER_BUILDING

        det = self.homes["units_1_detached"][None, :] if "sf_detached" in self.building_types else 0
        att = self.homes["units_1_attached"][None, :] if "sf_attached" in self.building_types else 0
        two = 0.0
        if "two_to_four" in self.building_types:
            two = (
                self.homes["units_2"][None, :] / col[HOMES_PER_BUILDING["units_2"]]
                + self.homes["units_3_4"][None, :] / col[HOMES_PER_BUILDING["units_3_4"]]
            )
        host = (det if "sf_detached" in self.host_types else 0) + (
            att if "sf_attached" in self.host_types else 0
        )
        total = det + att + two
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.where(total > 0, host / np.where(total > 0, total, 1.0), 0.0)
        return np.asarray(share, dtype=float)

    def reach(self, col: Mapping[str, np.ndarray]) -> np.ndarray:
        """``(draws, 1)`` reach ``r`` (one minus the entry when ``one_minus``)."""
        r = np.asarray(col[self.reach_id], dtype=float)
        return 1.0 - r if self.one_minus else r

    def share(self, col: Mapping[str, np.ndarray], base: np.ndarray | None = None) -> np.ndarray:
        """``(draws, tracts)`` already-legal shares: ``s + c x d x r x (1 - s)``."""
        s = np.asarray(col[LEGAL_PARAM] if base is None else base, dtype=float)
        lift = self.covered[None, :] * self.host_share(col) * self.reach(col)
        return np.clip(s + lift * (1.0 - s), 0.0, 1.0)


def _homes(tracts: pd.DataFrame) -> dict[str, np.ndarray]:
    out = {}
    for c in ("units_1_detached", "units_1_attached", "units_2", "units_3_4"):
        v = pd.to_numeric(tracts[c], errors="coerce") if c in tracts else pd.Series(0.0)
        out[c] = np.clip(np.nan_to_num(np.asarray(v, dtype=float)), 0, None)
    return out


def adu_rule(
    state: Any,
    ledger: Any,
    building_types: Sequence[str],
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
) -> PlaceAduRight | None:
    """The state ADU right as a per-tract already-legal rule, or ``None`` (the benchmark range)."""
    app, part = _part(state, "adu", rights)
    if part is None:
        return None
    reach = part.get("reach") or {}
    reach_id = str(reach.get("param", ""))
    if not reach_id or reach_id not in ledger:
        return None
    cov = coverage(state, "adu", ledger, rights=rights, records=records, as_of=as_of)
    if cov is None:
        return None
    homes = _homes(state.tracts)
    hosts = tuple(str(h) for h in part.get("host_types") or ("sf_detached",))
    c = cov.mean
    host = sum(
        homes["units_1_detached" if h == "sf_detached" else "units_1_attached"] for h in hosts
    )
    det_share = float((c * host).sum() / host.sum()) if host.sum() > 0 else 0.0
    head = str(part.get("note") or NOTE_PREFIXES[0] + ".").format(
        places=f"{len(cov.places):,}", year=cov.years[0]
    )
    sentences = [" ".join(head.split())]
    sentences += _common_notes(app, cov, records, state.state)
    sentences.append(
        f"Reached lots hold {det_share:.0%} of the state's single-family homes the statute names "
        f"(2020 counts); there the share already legal is raised by the reach entry {reach_id}"
        + (" (one minus it)" if reach.get("use") == "one_minus" else "")
        + ". Everywhere else the benchmark keeps the statewide range."
    )
    sentences.append(COUNTED_NOWHERE)
    first = next(r for r in cov.records if r)
    return PlaceAduRight(
        ids=(LEGAL_PARAM, reach_id),
        covered=c,
        homes=homes,
        building_types=tuple(building_types),
        host_types=hosts,
        reach_id=reach_id,
        one_minus=reach.get("use") == "one_minus",
        version=first,
        notes=(" ".join(sentences),),
        source_ids=cov.sources,
    )


# ---------------------------------------------------------------- parking


def parking_reach(
    state: Any,
    counties: Sequence[str],
    ledger: Any,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
    population_count: str | None = None,
    with_ids: bool = False,
) -> tuple[Any, ...]:
    """County factors ``1 - q x (homes-weighted reached share)``, or ``(None, ())``.

    ``population_count``: a named variant's state estimate for the place sizes.
    ``with_ids``: also return the ledger ids read (``q`` and the coverage's ids), as a
    third item, so the parking records can list them in ``assumption_ids``.
    """
    none: tuple[Any, ...] = (None, (), ()) if with_ids else (None, ())
    app, part = _part(state, "parking", rights)
    count_rule(app, population_count)  # an unknown option stops here
    if part is None:
        return none
    q_id = str((part.get("delivered") or {}).get("param", ""))
    if not q_id or q_id not in ledger:
        return none
    cov = coverage(state, "parking", ledger, rights=rights, records=records, as_of=as_of,
                   population_count=population_count)  # fmt: skip
    if cov is None:
        return none
    q = float(ledger[q_id].central)
    tracts = state.tracts
    homes = pd.to_numeric(tracts.get("housing_units"), errors="coerce").fillna(0.0).to_numpy(float)
    county = tracts["county"].astype(str).str.zfill(5).to_numpy(str)
    reached = pd.Series(homes * cov.mean).groupby(county).sum()
    total = pd.Series(homes).groupby(county).sum()
    share = (reached / total.where(total > 0)).fillna(0.0)
    factor = np.array(
        [1.0 - q * float(share.get(str(c).zfill(5), 0.0)) for c in counties], dtype=float
    )
    head = " ".join(
        str(part.get("note") or NOTE_PREFIXES[1] + ".")
        .format(places=f"{len(cov.places):,}", year=cov.years[0])
        .split()
    )
    notes = [head, *_common_notes(app, cov, records, state.state)]
    notes.append(
        f"Each county's parking reach is multiplied by 1 - q x (its homes-weighted reached "
        f"share), q = {q_id} = {q:.0%} (a fixed team judgement: the share of the benchmark's "
        "effect the state law already delivers where it applies)."
    )
    notes.append(COUNTED_NOWHERE)
    out = np.clip(factor, 0.0, 1.0), (" ".join(notes),)
    return (*out, tuple(dict.fromkeys((q_id, *cov.ids)))) if with_ids else out


# ---------------------------------------------------------------- transit-oriented density


def tod_land(
    state: Any,
    ledger: Any,
    draws: int,
    seed: int,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
) -> tuple[np.ndarray | None, dict[str, Any], tuple[str, ...]]:
    """Per draw and tract, the share of developable land the TOD benchmark may still use.

    Returns ``(land_factor (draws, tracts), record, notes)``; ``(None, {}, ())`` when
    the state has no TOD part in force. ``record`` holds what the engine needs for the
    ``state_law_land_share`` record: the draws of the reached share and the ids.
    """
    from visionhousing.ledger.sampling import sample

    app, part = _part(state, "tod", rights)
    if part is None:
        return None, {}, ()
    q_id = str((part.get("delivered") or {}).get("param", ""))
    if not q_id or q_id not in ledger:
        return None, {}, ()
    cov = coverage(state, "tod", ledger, rights=rights, records=records, as_of=as_of)
    if cov is None:
        return None, {}, ()
    q = sample(ledger, n=draws, seed=seed, ids=[q_id])[q_id]
    c = cov.mean
    factor = np.clip(1.0 - c[None, :] * q[:, None], 0.0, 1.0)
    head = " ".join(
        str(part.get("note") or "State transit-area law in force.")
        .format(places=f"{len(cov.places):,}", year=cov.years[0])
        .split()
    )
    notes = [head, *_common_notes(app, cov, records, state.state)]
    notes.append(
        f"Each tract's developable land near stops is multiplied by 1 - c x q: c the tract's "
        f"reached share (averaged over the window years), q = {q_id} (team judgement, drawn), "
        "record state_law_land_share."
    )
    return factor, {"c": c, "q": q, "q_id": q_id, "sources": cov.sources}, (" ".join(notes),)


# ---------------------------------------------------------------- missing middle


def _freeze_on(rights: Mapping[str, Any]) -> date:
    raw = rights["freeze_comparison"]["freeze_on"]
    return raw if isinstance(raw, date) else date.fromisoformat(str(raw))


def middle_floor(
    state: Any,
    ledger: Any,
    method: str = "mix",
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
    population_count: str | None = None,
) -> tuple[Any, tuple[str, ...]]:
    """The dated floor for the missing-middle funnel, and notes; ``(None, ())`` without one.

    ``population_count``: a named variant's count for the place sizes (without it, the
    block's default count).
    """
    from visionhousing.law import place_rights as lp
    from visionhousing.law.place_rights import part_years, term
    from visionhousing.law.rights import MiddleFloorSchedule
    from visionhousing.scenarios.missing_middle import MiddleFloor

    rights = lp.load_rights() if rights is None else rights
    app, part = _part(state, "missing_middle", rights)
    count_rule(app, population_count)  # an unknown option stops here
    if part is None:
        return None, ()
    rule = count_rule(app, population_count, state) if lp.part_tests_sizes(app, part) else {}
    years = _years(ledger)
    when = _as_of(as_of)
    ids, terms = part_years(
        app, part, state.state, years, rights=rights, records=records, as_of=when
    )
    if not any(t is not None for t in terms):
        return None, ()
    if method != "mix":
        return None, (
            f"State floor ({part['provision']}) not applied under the {method} method; it "
            "applies to the benchmark mix method only.",
        )
    provision = str(part["provision"])
    freeze_on = _freeze_on(rights)
    f_ids, _ = part_years(
        {**app, "read_on": freeze_on.strftime("%m-%d")},
        part,
        state.state,
        [freeze_on.year],
        rights=rights,
        records=records,
        as_of=when,
    )
    srcs = _record_sources(state.state, [*ids, *f_ids], records)
    head = str(part.get("note") or "")
    if "service_units" in part:
        units = part["service_units"]

        def level(rid: str, cls: str) -> int:
            if not rid:
                return 1
            return int(term(rights, provision, rid, str(units[rid][cls])))

        current = {c: tuple(level(r, c) for r in ids) for c in ("served", "unserved")}
        frozen = {c: (level(f_ids[0], c),) * len(years) for c in ("served", "unserved")}
        hist = part["history"]
        history = {c: level(str(hist["version"]), c) for c in ("served", "unserved")}
        spec = app["growth_area_stand_in"]
        params = {
            "water_share_in_sewer_area": str(spec["in_urban"]),
            "served_share_no_sewer_record": str(spec["in_rural"]),
        }
        sched = MiddleFloorSchedule(
            state=state.state,
            provision=provision,
            years=years,
            dates=tuple(date(y, 7, 1) for y in years),
            versions=ids,
            freeze_on=freeze_on,
            frozen_version=f_ids[0],
            current={**current, "unknown": current["unserved"]},
            frozen={**frozen, "unknown": frozen["unserved"]},
            history={**history, "unknown": history["unserved"]},
            history_version=str(hist["version"]),
            history_since=date.fromisoformat(str(hist["since"])),
            service_params=params,
            why=f"{provision} by service class per window year (versions "
            f"{', '.join(dict.fromkeys(i or 'none' for i in ids))})",
        )
        lo = min(min(v) for v in current.values())
        hi = max(max(v) for v in current.values())
        words = {
            "served_name": "share of eligible lots in a designated growth area or served by "
            "public water and sewer ({state}; stand-in from the Census urban class)",
            "served_expression": "the sum over tracts of eligible lots x (urban x "
            f"{params['water_share_in_sewer_area']} + (1 - urban) x "
            f"{params['served_share_no_sewer_record']}) / eligible lots, urban = 1 for a "
            "Census urban tract",
            "alt_expression": "the sum over tracts and k of lots redeveloped with k-unit "
            "buildings where k is newly allowed x m x min(p_m, p_k) / p_k, m = homes the "
            "state law already allows on the lot",
        }
        floor = MiddleFloor(sched, _urban(state, app), tuple(sorted(srcs)), words=words)
        notes = [" ".join(head.format(low=lo, high=hi).split())]
        notes += [f"The law: {_citation(state.state, ids, records)}."]
        notes += [str(s) for s in app.get("stand_ins") or ()]
        notes.append(
            "Already allowed is the larger of the state text in force that year and the 2024 "
            f"text the permits since {hist['since']} already reflect; a redeveloped lot is read "
            "as a vacant lot. " + COUNTED_NOWHERE
        )
        return floor, (" ".join(notes),)
    if uses_estimate(rule) and rule.get("source_id"):
        srcs = set(srcs) | {str(rule["source_id"])}
    return _place_floor(
        state, app, part, ledger, years, ids, f_ids, freeze_on, srcs, rights, records,
        population_count,
    )  # fmt: skip


LEVEL_COUNTS = ("census_2020",)
"""Values of a missing-middle level's ``count``: ``census_2020`` sizes the level's places
on the 2020 Census whatever the block's count (Washington: RCW 36.70A.635(11)(a), cities
that met a line on the 2020 data, from their county group's plan update)."""


def _level_rows(state: Any, level: Mapping[str, Any], population_count: str | None) -> Any:
    """The tract pieces a missing-middle level's place groups are tested on."""
    count = level.get("count")
    if count is not None and str(count) not in LEVEL_COUNTS:
        raise ValueError(f"missing-middle level {level.get('name')!r}: unknown count {count!r}")
    return _rows(state, population_count, census=count is not None)


def _place_floor(
    state: Any,
    app: Mapping[str, Any],
    part: Mapping[str, Any],
    ledger: Any,
    years: tuple[int, ...],
    ids: tuple[str, ...],
    f_ids: tuple[str, ...],
    freeze_on: date,
    srcs: set[str],
    rights: Mapping[str, Any],
    records: Any,
    population_count: str | None = None,
) -> tuple[Any, tuple[str, ...]]:
    """Oregon and Washington: one class (one home), and each level's reached places."""
    from visionhousing.law.place_rights import area_masks, read_dates, term, tract_shares
    from visionhousing.law.rights import MiddleFloorSchedule
    from visionhousing.scenarios.missing_middle import LocalLevel, MiddleFloor

    provision = str(part["provision"])
    levels = list(part.get("levels") or ())
    level_rows = [_level_rows(state, lv, population_count) for lv in levels]
    rows = _rows(state, population_count)
    if rows is None or any(r is None for r in level_rows):
        raise StateRightsTablesMissingError(
            f"{state.state}: a state middle-housing right is in force in the window, but the pack "
            "has no place tables (tract_places, places_2020). Run `visionhousing "
            f"tract-crosswalks --state {state.state}` first."
        )
    days = read_dates(app, years)
    geoids = state.tracts["geoid"].astype(str)
    # Units per level and year (1 where the provision is not in force that year).
    lv_units = []
    for lv in levels:
        path = str(lv["units"]["term"])
        lv_units.append(
            (
                tuple(int(term(rights, provision, r, path)) if r else 1 for r in ids),
                int(term(rights, provision, f_ids[0], path)) if f_ids[0] else 1,
            )
        )
    # Every level's pieces are the same tract pieces in the same order; only the place
    # sizes its groups are tested on may differ (``count: census_2020``).
    masks = [
        area_masks(app, {"areas": [lv]}, r, days)[0]
        for lv, r in zip(levels, level_rows, strict=True)
    ]
    f_masks = [
        area_masks(app, {"areas": [lv]}, r, (freeze_on,))[0][0]
        for lv, r in zip(levels, level_rows, strict=True)
    ]
    # Each piece takes the largest level reaching it (per year); pieces then pool by level.
    best = np.ones((len(years), len(rows)), dtype=int)
    best_f = np.ones(len(rows), dtype=int)
    for (cur, frz), m, fm in zip(lv_units, masks, f_masks, strict=True):
        best = np.maximum(best, np.where(m, np.array(cur)[:, None], 1))
        best_f = np.maximum(best_f, np.where(fm, frz, 1))
    # Pieces with the same schedule (per-year homes allowed, and on the freeze date) form
    # one level entry; a piece the right never reaches keeps one home.
    keys = [
        (*(int(best[i][k]) for i in range(len(years))), int(best_f[k])) for k in range(len(rows))
    ]
    groups: dict[tuple[int, ...], list[int]] = {}
    for k, key in enumerate(keys):
        if max(key) > 1:
            groups.setdefault(key, []).append(k)
    if not groups:
        return None, ()
    entries = []
    reached_any = np.zeros(len(rows), dtype=bool)
    for key, members in sorted(groups.items(), key=lambda kv: (-max(kv[0]), kv[0])):
        sel = np.zeros(len(rows), dtype=bool)
        sel[members] = True
        reached_any |= sel
        share = tract_shares(rows, geoids, sel[None, :].astype(float))[0]
        names = _place_names(state, rows.loc[sel & rows["incorporated"].to_numpy(bool)])
        first = next((y for y, u in zip(years, key[:-1], strict=True) if u > 1), years[-1])
        label = f"{max(key[:-1])} homes from {first}: {_names(names, 3)}"
        entries.append(
            LocalLevel(
                place_id=f"{provision}:{'-'.join(map(str, key))}",
                name=label,
                share=share,
                current=key[:-1],
                frozen=key[-1],
            )
        )
    one = (1,) * len(years)
    sched = MiddleFloorSchedule(
        state=state.state,
        provision=provision,
        years=years,
        dates=days,
        versions=ids,
        freeze_on=freeze_on,
        frozen_version=f_ids[0],
        current={c: one for c in ("served", "unserved", "unknown")},
        frozen={c: one for c in ("served", "unserved", "unknown")},
        history={c: 1 for c in ("served", "unserved", "unknown")},
        history_version=next(r for r in ids if r),
        history_since=days[0],
        service_params={},
        why=f"{provision} by place group per window year (versions "
        f"{', '.join(dict.fromkeys(i or 'none' for i in ids))})",
    )
    words = {
        "served_name": "share of eligible lots in a second service class ({state}: none; one "
        "class)",
        "served_expression": "0: the state's floor is read by place, not by water and sewer",
        "alt_expression": "the sum over tracts and k of lots redeveloped with k-unit buildings "
        "where k is newly allowed x m x min(p_m, p_k) / p_k, m = homes the state law already "
        "allows on a lot in the place",
        "local_name": "share of eligible lots in places where the state law sets the homes "
        "already allowed ({state}: {names})",
        "local_expression": "the sum over tracts of eligible lots x share of the tract's 2020 "
        "housing units inside a reached place / eligible lots; there already allowed = the "
        "homes the statute allows on a lot (read from its terms, year by year)",
    }
    srcs = set(srcs) | set(PLACE_SOURCES)
    floor = MiddleFloor(
        sched, np.zeros(len(geoids)), tuple(sorted(srcs)), local=tuple(entries), words=words
    )
    cov_places = _place_names(state, rows.loc[reached_any & rows["incorporated"].to_numpy(bool)])
    top = max(max(e.current) for e in entries)
    head = " ".join(
        str(part.get("note") or "").format(places=f"{len(cov_places):,}", top=top).split()
    )
    notes = [head, f"The law: {_citation(state.state, ids, records)}."]
    notes.append(
        "Levels: "
        + "; ".join(
            f"{lv['name']} {max(u[0])} homes" for lv, u in zip(levels, lv_units, strict=True)
        )
        + f". Places reached ({len(cov_places)}): {_names(cov_places)}; "
        + _count_words(app, count_rule(app, population_count, state))
    )
    notes += [str(s) for s in app.get("stand_ins") or ()]
    notes.append(COUNTED_NOWHERE)
    return floor, (" ".join(notes),)
