"""State statute rights in the no-reform case, applied to the ADU and parking benchmarks.

Plain-language summary
----------------------
:mod:`visionhousing.law.state_rights` says which state rights hold in the window and
where (North Carolina: an ADU right in cities of 50,000 or more outside the coastal
area from January 2027, and no parking minimums outside the coastal area from
January 2027). This module turns them into the two inputs the benchmark funnels
already take, so the benchmarks count only what goes beyond state law:

- **ADU** (:func:`adu_rule`): a per-tract already-legal rule. For a draw with
  statewide already-legal share ``s`` (``adu.already_legal_share``, the local rules)
  and reach ``r`` (``adu.state_right_reach_share``: the share of covered lots the
  state right fully reaches), a tract whose covered share is ``c`` and whose reached
  lots are a share ``d`` single-family detached (the only homes the statute names)::

      legal = s + c x d x r x (1 - s)

  Outside covered cities (``c = 0``) this is the benchmark's own ``s``, so the rule
  changes nothing there. It is passed to the ADU funnel in place of the statewide
  range (``legal_rule``) and keeps it as its base.
- **Parking** (:func:`parking_reach`): one factor per county, 0 where the state
  already bars parking minimums for the whole window and 1 in the coastal-area
  counties that keep them. It multiplies the county reach factor the parking
  benchmark already has for read local law.

A state without a rights block, or a right not in force on its read day, leaves the
benchmark exactly as it was. A state whose ADU right IS in force but whose pack lacks
the place tables (``tract_places``, ``places_2020``: the ``tract-crosswalks`` step)
stops with :class:`StateRightsTablesMissingError`, so such a state never ships the benchmark
that counts homes the state law already allows. The scenario modules never import the
law package; the plain arrays are passed in from here.

The run notes are short sentences: the first says what the law does and what the
benchmark then counts (the decision view repeats it, :func:`rights_sentence`); then the
law cited by its own words, the reach, the reading the tool takes where the words leave
room, and that homes built under the state law itself are counted in neither the
baseline number nor the benchmark. The formula stays in the trace record.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "NOTE_PREFIXES",
    "REACH_PARAM",
    "SOURCE_IDS",
    "StateAduRight",
    "StateRightsTablesMissingError",
    "adu_rule",
    "parking_reach",
    "place_inputs",
    "rights_sentence",
]

NOTE_PREFIXES = (
    "State ADU right in force in the window",
    "State parking law in force in the window",
)
"""How the run notes of a state right begin (read by :func:`rights_sentence`)."""

COUNTED_NOWHERE = (
    "Homes built under the state law itself are counted in neither the baseline number "
    "(it follows past permits) nor the benchmark."
)


class StateRightsTablesMissingError(RuntimeError):
    """A state ADU right is in force in the window but the pack lacks its place tables."""


def rights_sentence(notes: Sequence[str]) -> str | None:
    """The first sentence of the first state-rights note in ``notes``, or ``None``."""
    for note in notes:
        text = str(note)
        if text.startswith(NOTE_PREFIXES):
            head = text.split(". ", 1)[0]
            return head if head.endswith(".") else head + "."
    return None


def _citation(state: str, rid: str, records: Any) -> str:
    """The timeline record's own citation of the law (the record id if none is found)."""
    from visionhousing.law import state_rights as lr

    recs = list(records) if records is not None else lr.state_records(state)
    for r in recs:
        if getattr(r, "record_id", None) == rid and getattr(r, "citation", ""):
            return str(r.citation)
    return rid


REACH_PARAM = "adu.state_right_reach_share"
"""Ledger id: share of single-family detached lots in covered cities that the state ADU
right fully reaches (team judgement; see ``assumptions/parameters.yaml``)."""

LEGAL_PARAM = "adu.already_legal_share"
HOMES_PER_BUILDING = {
    "units_2": "adu.homes_per_building_two_family",
    "units_3_4": "adu.homes_per_building_three_four",
}
SOURCE_IDS = (
    "nc_session_laws",
    "census_baf_2020_place",
    "census_place_codes_2020",
    "tiger_2020_tabblock",
)
"""Sources of the ADU rule: the session law, and the 2020 place and block files."""

_TABLES = {
    "tract_places": {"tract": str, "county": str, "place": str},
    "places_2020": {"place": str, "counties": str},
    "counties": {"geoid": str},
}


def _table(state: Any, name: str) -> pd.DataFrame | None:
    """A pack table, read once per context (``state.derived[("state_rights", name)]``)."""
    key = ("state_rights", name)
    derived = getattr(state, "derived", None)
    if derived is not None and key in derived:
        return derived[key]
    table = None
    if not getattr(state, "synthetic", False):
        from visionhousing.scenarios.extra_common import _folder

        folder = _folder(state)
        if folder is not None:
            for cand in (folder / f"{name}.csv.gz", folder / f"{name}.csv"):
                if cand.is_file():
                    table = pd.read_csv(cand, dtype=_TABLES[name])
                    break
    if derived is not None:
        derived[key] = table
    return table


def _year(ledger: Any) -> int:
    return int(ledger["baseline.first_year"].central)


def _as_of() -> Any:
    from visionhousing.law.inforce import knowledge_date, resolve_as_of

    return knowledge_date(resolve_as_of(None))


def place_inputs(
    state: Any, block: Mapping[str, Any]
) -> tuple[pd.DataFrame, dict[str, str]] | None:
    """The covered cities and the coastal-area counties, or ``None`` without the pack tables."""
    from visionhousing.law.state_rights import coastal_counties, covered_places

    places = _table(state, "places_2020")
    counties = _table(state, "counties")
    if counties is None:
        counties = getattr(state, "counties", None)
    if places is None or counties is None:
        return None
    rule = (block.get("adu") or {}).get("city_population_rule") or {}
    return covered_places(places, rule), coastal_counties(block, counties)


@dataclass(frozen=True)
class StateAduRight:
    """Each tract's already-legal share with a state ADU right in covered cities (per draw).

    Attributes:
        ids: Ledger ids the rule draws (the statewide share it keeps as its base, and the reach).
        covered: Tract share of 2020 homes in covered cities outside excluded counties.
        homes: Tract homes by structure (``units_1_detached`` ...), for the detached share.
        building_types: The lot kinds the scenario reaches.
        version: Timeline record in force.
        notes: Plain notes for the run.
    """

    ids: tuple[str, ...]
    covered: np.ndarray
    homes: Mapping[str, np.ndarray]
    building_types: tuple[str, ...]
    version: str
    notes: tuple[str, ...]
    blends_base: bool = True
    record_key: str = "already_legal_share_state_right"
    record_name: str = (
        "share of reached lots where the benchmark ADU is already legal (state ADU right in "
        "covered cities, local rules elsewhere)"
    )
    record_expression: str = (
        "sum over tracts of lots x (s + c x d x r x (1 - s)) / sum of lots, in each draw"
    )
    source_ids: tuple[str, ...] = SOURCE_IDS

    def detached_share(self, col: Mapping[str, np.ndarray]) -> np.ndarray:
        """``(draws, tracts)`` share of reached lots that hold a single-family detached home."""
        det = self.homes["units_1_detached"][None, :] if "sf_detached" in self.building_types else 0
        att = self.homes["units_1_attached"][None, :] if "sf_attached" in self.building_types else 0
        two = 0.0
        if "two_to_four" in self.building_types:
            two = (
                self.homes["units_2"][None, :] / col[HOMES_PER_BUILDING["units_2"]]
                + self.homes["units_3_4"][None, :] / col[HOMES_PER_BUILDING["units_3_4"]]
            )
        total = det + att + two
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.where(total > 0, det / np.where(total > 0, total, 1.0), 0.0)
        return np.asarray(share, dtype=float)

    def share(self, col: Mapping[str, np.ndarray], base: np.ndarray | None = None) -> np.ndarray:
        """``(draws, tracts)`` already-legal shares: ``s + c x d x r x (1 - s)``."""
        s = np.asarray(col[LEGAL_PARAM] if base is None else base, dtype=float)
        lift = self.covered[None, :] * self.detached_share(col) * col[REACH_PARAM]
        return np.clip(s + lift * (1.0 - s), 0.0, 1.0)


def _homes(tracts: pd.DataFrame) -> dict[str, np.ndarray]:
    out = {}
    for c in ("units_1_detached", "units_1_attached", "units_2", "units_3_4"):
        v = pd.to_numeric(tracts[c], errors="coerce") if c in tracts else pd.Series(0.0)
        out[c] = np.clip(np.nan_to_num(np.asarray(v, dtype=float)), 0, None)
    return out


def _names(covered: pd.DataFrame, k: int = 5) -> str:
    names = [str(n) for n in covered["name"].head(k)]
    more = len(covered) - len(names)
    return ", ".join(names) + (f" and {more} more" if more > 0 else "")


def adu_rule(
    state: Any,
    ledger: Any,
    building_types: Sequence[str],
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
) -> StateAduRight | None:
    """The state ADU right as a per-tract already-legal rule, or ``None`` (the benchmark range).

    ``None`` when the state has no rights block, its ADU right is not in force on the
    read day of the window's first year, or the ledger has no reach entry (then the
    run notes nothing and equals the benchmark).

    Raises:
        StateRightsTablesMissingError: the right is in force but the pack has no place
            tables, so the covered cities cannot be found (run ``tract-crosswalks``).
    """
    from visionhousing.law.state_rights import application, covered_share, right_in_force

    block = application(state.state, rights)
    if block is None or not block.get("adu") or REACH_PARAM not in ledger:
        return None
    when = _as_of() if as_of == "run" else as_of
    year = _year(ledger)
    rid, terms = right_in_force(block["adu"], state.state, year, rights=rights, records=records,
                                as_of=when)  # fmt: skip
    if terms is None:
        return None
    inputs = place_inputs(state, block)
    tract_places = _table(state, "tract_places")
    if inputs is None or tract_places is None:
        missing = sorted(
            n for n in ("places_2020", "tract_places") if _table(state, n) is None
        ) or ["counties"]
        raise StateRightsTablesMissingError(
            f"{state.state}: a state ADU right is in force in the window ({rid}), but the pack "
            f"has no {', '.join(missing)} table. Run `visionhousing tract-crosswalks --state "
            f"{state.state}` first; without it the ADU benchmark would count homes the state "
            "law already allows."
        )
    covered, coastal = inputs
    tracts = state.tracts
    share = covered_share(tracts["geoid"].astype(str), tract_places, covered, coastal)
    homes = _homes(tracts)
    det = homes["units_1_detached"]
    det_share = float((share * det).sum() / det.sum()) if det.sum() > 0 else 0.0
    rule = block["adu"].get("city_population_rule") or {}
    tp = tract_places.assign(county=tract_places["county"].astype(str).str.zfill(5),
                             place=tract_places["place"].astype(str).str.zfill(5))  # fmt: skip
    homes_out = pd.to_numeric(tp["housing_units_2020"], errors="coerce").fillna(0) > 0
    reached = set(tp.loc[homes_out & ~tp["county"].isin(set(coastal)), "place"])
    inland = covered[covered["place"].isin(reached)]
    left = len(covered) - len(inland)
    n = len(inland)
    cities = "city" if n == 1 else "cities"
    county_word = "county" if len(coastal) == 1 else "counties"
    sentences = [
        f"{NOTE_PREFIXES[0]}: from {year}, one ADU per single-family detached home is already "
        f"legal in {n} {cities}, so the benchmark counts only ADUs beyond that right.",
        f"The law: {_citation(state.state, rid, records)}.",
        f"The right applies in {n} {cities} ({_names(inland)}): incorporated places of at least "
        f"{int(rule.get('min', 0)):,} people in the 2020 Census, outside the {len(coastal)} "
        f"coastal-area {county_word}.",
    ]
    if left:
        sentences.append(
            f"{left} more such {'city lies' if left == 1 else 'cities lie'} wholly in the "
            "coastal area."
        )
    sentences += [
        f"These {cities} hold {det_share:.0%} of the state's single-family detached homes. "
        "Everywhere else the benchmark keeps the statewide range.",
        COUNTED_NOWHERE,
    ]
    note = " ".join(sentences)
    return StateAduRight(
        ids=(LEGAL_PARAM, REACH_PARAM),
        covered=share,
        homes=homes,
        building_types=tuple(building_types),
        version=rid,
        notes=(note,),
    )


def parking_reach(
    state: Any,
    counties: Sequence[str],
    ledger: Any,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
) -> tuple[np.ndarray | None, tuple[str, ...]]:
    """County factors where state law already bars parking minimums (0) or not (1).

    ``(None, ())`` when the state has no rights block or its parking right is not in
    force on the read day of the window's first year.
    """
    from visionhousing.law.state_rights import application, coastal_counties, right_in_force

    block = application(state.state, rights)
    if block is None or not block.get("parking"):
        return None, ()
    when = _as_of() if as_of == "run" else as_of
    year = _year(ledger)
    rid, terms = right_in_force(block["parking"], state.state, year, rights=rights,
                                records=records, as_of=when)  # fmt: skip
    if terms is None:
        return None, ()
    table = _table(state, "counties")
    if table is None:
        table = getattr(state, "counties", None)
    if table is None:
        return None, ()
    coastal = coastal_counties(block, table)
    keep = np.array([1.0 if str(c).zfill(5) in coastal else 0.0 for c in counties], dtype=float)
    k = len(coastal)
    area = f"{k} coastal-area {'county' if k == 1 else 'counties'}"
    note = " ".join(
        [
            f"{NOTE_PREFIXES[1]}: from {year}, no minimum number of parking spaces may be "
            f"required outside the {area}, so the parking benchmark adds homes only in the "
            f"{area}.",
            f"The law: {_citation(state.state, rid, records)}.",
            'The tool reads the law\'s words "off-street parking lot" as barring every parking '
            "minimum; that reading is the tool's own and was not tested against guidance or a "
            "court.",
            "Historic properties in the coastal area, where the ban also applies, are not "
            "mapped and keep the benchmark.",
            COUNTED_NOWHERE,
        ]
    )
    return keep, (note,)
