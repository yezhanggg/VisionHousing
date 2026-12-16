"""State statute rights in the no-reform case, applied to the ADU and parking benchmarks.

Plain-language summary
----------------------
:mod:`visionhousing.law.state_rights` says which state rights hold in the window and
where (North Carolina: an ADU right in cities of 50,000 or more outside the coastal
area from January 2027, and no parking minimums outside the coastal area from
January 2027). This module turns them into the two inputs the benchmark funnels
already take, so the benchmarks count only what goes beyond state law:

- **Which cities count** (:func:`city_rule`): a city's size is the State-certified
  estimate (G.S. 160D-202(a): "the most recent annual estimate of population as
  certified"; ``adu.city_population_rule`` of the block), read from the pack table
  ``places_state_estimate``. The named variant ``nc_adu_census_2020_population``
  (option ``population_count: census_2020``) uses the 2020 Census count instead. A
  pack without the estimate's rows falls back to the 2020 Census, and the run note
  says so.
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
    "ESTIMATE_TABLE",
    "NOTE_PREFIXES",
    "REACH_PARAM",
    "SOURCE_IDS",
    "StateAduRight",
    "StateRightsTablesMissingError",
    "adu_rule",
    "city_rule",
    "estimate_column",
    "estimate_or_census",
    "first_sentence",
    "has_estimate",
    "parking_reach",
    "place_inputs",
    "rights_sentence",
    "uses_estimate",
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


def first_sentence(text: str) -> str:
    """``text`` up to its first sentence end: ". " and a capital letter, outside brackets.

    A citation's short forms do not end it: a word of one or two letters, or one with a
    dot inside ("c.", "Pt. A", "M.R.S. §"); a number does ("s. 44. The").
    """
    depth = 0
    for i, ch in enumerate(text):
        depth += 1 if ch == "(" else -1 if ch == ")" else 0
        if ch != "." or depth > 0 or text[i + 1 : i + 2] != " ":
            continue
        word = text[:i].rsplit(" ", 1)[-1]
        short = (word.isalpha() and len(word) <= 2) or "." in word
        if text[i + 2 : i + 3].isupper() and word and not short:
            return text[: i + 1]
    return text


def rights_sentence(notes: Sequence[str]) -> str | None:
    """The first sentence of the first state-rights note in ``notes``, or ``None``.

    Cut by :func:`first_sentence`, so a citation ("30-A M.R.S. § 4364-B") stays whole.
    """
    for note in notes:
        text = str(note)
        if text.startswith(NOTE_PREFIXES):
            head = first_sentence(text)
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

ESTIMATE_TABLE = "places_state_estimate"
"""Pack table of state population estimates (``data.sources.state_estimates``): the city
sizes of North Carolina's and Washington's statutes (the count each statute names), read
by the benchmark; the named 2020 Census variants do not read it."""

ESTIMATE_COLUMN = "population_estimate"
"""Column a state estimate is joined into on ``places_2020``."""

CENSUS_COUNTS = frozenset({"census_2020_decennial", "census_2020_decennial_default"})
"""``count`` values of a population-count rule that mean the pack's 2020 Census counts."""

CENSUS_COUNT = "census_2020_decennial"
"""The 2020 Census count, as a rule's ``count``."""

_TABLES = {
    "tract_places": {"tract": str, "county": str, "place": str},
    "places_2020": {"place": str, "counties": str},
    "counties": {"geoid": str},
    ESTIMATE_TABLE: {"geoid": str},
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


def estimate_column(
    state: Any, places: pd.DataFrame, count_id: str, geography: str = "place"
) -> tuple[pd.DataFrame, list[str]]:
    """``places`` with the state estimate ``count_id`` joined in as ``population_estimate``.

    A place with no estimate keeps its 2020 count there; their names are returned so the
    run can say so. The estimate rows come from the pack table ``places_state_estimate``
    (built by ``python -m visionhousing.data.sources.state_estimates``).

    Raises:
        StateRightsTablesMissingError: the pack has no rows of that estimate.
    """
    table = _table(state, ESTIMATE_TABLE)
    rows = None
    if table is not None:
        rows = table.loc[(table["count_id"].astype(str) == count_id)
                         & (table["geography"].astype(str) == geography)]  # fmt: skip
    if rows is None or rows.empty:
        raise StateRightsTablesMissingError(
            f"{state.state}: the population count {count_id!r} is asked for, but the pack has "
            f"no {ESTIMATE_TABLE} rows of it. Build them with `python -m "
            "visionhousing.data.sources.state_estimates`."
        )
    rows = rows.loc[rows["geoid"].notna() & (rows["geoid"].astype(str) != "")]
    est = pd.Series(
        pd.to_numeric(rows["population"], errors="coerce").to_numpy(float),
        index=rows["geoid"].astype(str).str.zfill(5),
    )
    out = places.copy()
    key = out["place"].astype(str).str.zfill(5)
    base = pd.to_numeric(out["population_2020"], errors="coerce").fillna(0.0)
    out[ESTIMATE_COLUMN] = key.map(est).fillna(base)
    inc = out["place_type"].astype(str) == "incorporated"
    missing = [str(n) for n in out.loc[inc & ~key.isin(est.index), "name"]]
    return out, missing


def uses_estimate(rule: Mapping[str, Any] | None) -> bool:
    """Whether a population-count rule reads a state estimate (not the 2020 Census)."""
    return bool(rule) and str((rule or {}).get("count") or CENSUS_COUNT) not in CENSUS_COUNTS


def has_estimate(state: Any, count_id: str, geography: str = "place") -> bool:
    """Whether the pack's ``places_state_estimate`` holds rows of the estimate ``count_id``."""
    table = _table(state, ESTIMATE_TABLE)
    if table is None or table.empty:
        return False
    hit = (table["count_id"].astype(str) == count_id) & (
        table["geography"].astype(str) == geography
    )
    return bool(hit.any())


def estimate_or_census(
    state: Any, rule: Mapping[str, Any], census_words: str = "the 2020 Census counts"
) -> dict[str, Any]:
    """``rule``, or the 2020 Census in its place when the pack holds no rows of its estimate.

    Used for a block's default count only (a named variant that asks for an estimate
    stops instead, :func:`estimate_column`). The stand-in rule keeps the threshold and
    says in its note which count it stands in for, so the run notes show it.
    """
    out = dict(rule)
    if not uses_estimate(out) or has_estimate(state, str(out["count"])):
        return out
    named = str(out.get("words") or out.get("count"))
    return {
        **{k: v for k, v in out.items() if k not in ("source_id", "words", "note")},
        "count": CENSUS_COUNT,
        "words": census_words,
        "note": (
            f"The count the statute names ({named}) is not in this pack (table "
            f"{ESTIMATE_TABLE}), so the 2020 Census count stands in; places that passed a "
            "line after 2020 are then sized on their 2020 count. Build the table with the "
            "pack's state-estimates step."
        ),
        "stand_in_for": str(rule.get("count")),
    }


def _variant_rule(block: Mapping[str, Any], population_count: str) -> dict[str, Any]:
    """The ADU city rule a ``population_count`` option names in the state's block."""
    variants = (block.get("adu") or {}).get("city_population_rule_variants") or {}
    if population_count not in variants:
        raise ValueError(
            f"population_count {population_count!r} is not a city-population rule of this "
            f"state's ADU law (known: {sorted(variants) or 'none'})"
        )
    return dict(variants[population_count])


CENSUS_WORDS = "in the 2020 Census"
"""How the ADU note names the 2020 Census count."""


def city_rule(
    state: Any, block: Mapping[str, Any], population_count: str | None = None
) -> dict[str, Any]:
    """The ADU city-size rule a run uses.

    ``population_count`` (a named variant's option) names one of the block's
    ``adu.city_population_rule_variants``; without it the block's own
    ``adu.city_population_rule`` is used (the benchmark: North Carolina's certified
    estimate), with the 2020 Census in its place when the pack lacks the estimate.
    """
    if population_count:
        return _variant_rule(block, population_count)
    rule = dict((block.get("adu") or {}).get("city_population_rule") or {})
    return estimate_or_census(state, rule, CENSUS_WORDS)


def place_inputs(
    state: Any, block: Mapping[str, Any], population_count: str | None = None
) -> tuple[pd.DataFrame, dict[str, str]] | None:
    """The covered cities and the coastal-area counties, or ``None`` without the pack tables.

    The city size is the count :func:`city_rule` names: a state estimate joined in from
    ``places_state_estimate``, or the 2020 Census count.
    """
    from visionhousing.law.state_rights import coastal_counties, covered_places

    places = _table(state, "places_2020")
    counties = _table(state, "counties")
    if counties is None:
        counties = getattr(state, "counties", None)
    if places is None or counties is None:
        return None
    rule = city_rule(state, block, population_count)
    if uses_estimate(rule):
        places, _missing = estimate_column(state, places, str(rule["count"]))
        return covered_places(places, rule, ESTIMATE_COLUMN), coastal_counties(block, counties)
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
    population_count: str | None = None,
) -> StateAduRight | None:
    """The state ADU right as a per-tract already-legal rule, or ``None`` (the benchmark range).

    ``None`` when the state has no rights block, its ADU right is not in force on the
    read day of the window's first year, or the ledger has no reach entry (then the
    run notes nothing and equals the benchmark).

    The 50,000 rule is tested on the count :func:`city_rule` names: ``None`` (the
    benchmark) the block's ``city_population_rule`` (North Carolina: the State-certified
    estimate); ``population_count`` (option of the named variant
    ``nc_adu_census_2020_population``) a rule of ``city_population_rule_variants``.

    Raises:
        ValueError: ``population_count`` is given but the state's block does not name it.
        StateRightsTablesMissingError: the right is in force but the pack has no place
            tables, so the covered cities cannot be found (run ``tract-crosswalks``).
    """
    from visionhousing.law.state_rights import application, covered_share, right_in_force

    block = application(state.state, rights)
    if population_count and (block is None or not block.get("adu")):
        raise ValueError(
            f"population_count {population_count!r}: {state.state} has no state ADU law block"
        )
    if population_count:
        _variant_rule(block, population_count)  # an unknown option stops here
    if block is None or not block.get("adu") or REACH_PARAM not in ledger:
        return None
    when = _as_of() if as_of == "run" else as_of
    year = _year(ledger)
    rid, terms = right_in_force(block["adu"], state.state, year, rights=rights, records=records,
                                as_of=when)  # fmt: skip
    if terms is None:
        return None
    inputs = place_inputs(state, block, population_count)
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
    rule = city_rule(state, block, population_count)
    tp = tract_places.assign(county=tract_places["county"].astype(str).str.zfill(5),
                             place=tract_places["place"].astype(str).str.zfill(5))  # fmt: skip
    homes_out = pd.to_numeric(tp["housing_units_2020"], errors="coerce").fillna(0) > 0
    reached = set(tp.loc[homes_out & ~tp["county"].isin(set(coastal)), "place"])
    inland = covered[covered["place"].isin(reached)]
    left = len(covered) - len(inland)
    n = len(inland)
    cities = "city" if n == 1 else "cities"
    county_word = "county" if len(coastal) == 1 else "counties"
    count_words = CENSUS_WORDS
    extra_sources: tuple[str, ...] = ()
    if uses_estimate(rule):
        count_words = str(rule.get("words") or f"on the estimate {rule.get('count')}")
        if rule.get("source_id"):
            extra_sources = (str(rule["source_id"]),)
    elif rule.get("words"):
        count_words = str(rule["words"])
    sentences = [
        f"{NOTE_PREFIXES[0]}: from {year}, one ADU per single-family detached home is already "
        f"legal in {n} {cities}, so the benchmark counts only ADUs beyond that right.",
        f"The law: {_citation(state.state, rid, records)}.",
        f"The right applies in {n} {cities} ({_names(inland)}): incorporated places of at least "
        f"{int(rule.get('min', 0)):,} people {count_words}, outside the {len(coastal)} "
        f"coastal-area {county_word}.",
    ]
    if rule.get("note"):
        sentences.append(" ".join(str(rule["note"]).split()))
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
        source_ids=(*SOURCE_IDS, *extra_sources),
    )


def parking_reach(
    state: Any,
    counties: Sequence[str],
    ledger: Any,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
    with_ids: bool = False,
) -> tuple[Any, ...]:
    """County factors where state law already bars parking minimums (0) or not (1).

    ``(None, ())`` when the state has no rights block or its parking right is not in
    force on the read day of the window's first year. ``with_ids``: also return the
    ledger ids read (the window's first year), as a third item.
    """
    from visionhousing.law.state_rights import application, coastal_counties, right_in_force

    none: tuple[Any, ...] = (None, (), ()) if with_ids else (None, ())
    block = application(state.state, rights)
    if block is None or not block.get("parking"):
        return none
    when = _as_of() if as_of == "run" else as_of
    year = _year(ledger)
    rid, terms = right_in_force(block["parking"], state.state, year, rights=rights,
                                records=records, as_of=when)  # fmt: skip
    if terms is None:
        return none
    table = _table(state, "counties")
    if table is None:
        table = getattr(state, "counties", None)
    if table is None:
        return none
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
    return (keep, (note,), ("baseline.first_year",)) if with_ids else (keep, (note,))
