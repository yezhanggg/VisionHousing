"""State statute rights that belong to the no-reform case (North Carolina's 2027 laws).

Plain-language summary
----------------------
Some states have already passed laws that do part of what a benchmark reform asks,
with a start date inside the five-year window. North Carolina is the case in this
edition:

- **ADUs.** G.S. 160D-917 (Session Law 2026-59, s. 44): every city of 50,000 people
  or more outside the coastal area must allow at least one accessory dwelling unit
  for each single-family detached home, attached or detached, with no minimum
  parking and a local size cap no lower than 800 sq ft. It applies to ADU permit
  applications from January 15, 2027.
- **Parking.** G.S. 160D-702(c)(2a) (Session Law 2026-39): from January 1, 2027 no
  zoning rule may require a minimum number of parking spaces, except that local
  governments in the coastal area keep their minimums (outside historic
  properties).

These rights hold in the no-reform case as well as under the reform (the tool's
current-law convention: an enacted law with a later start date applies from that
date in both). So the ADU and parking benchmarks count only what goes beyond them,
the way already-legal homes are handled in the other states.

What this module reads (all from ``assumptions/``; it holds no legal number):

- the state's block in ``assumptions/law/statutory_rights.yaml`` (``nc_application``):
  the provisions, the day of the year the right is read on, the population rule for
  cities, and the coastal-area county names quoted from G.S. 113A-103;
- the dated timeline records of those provisions (``assumptions/law/timeline.yaml``,
  or the state's own file in ``assumptions/law/states/``): a right counts only when
  a verified record has it in force on the read day of the window's first year,
  and only records verified by the run's knowledge date.

From the pack it reads two tables the tract-crosswalk step writes: ``places_2020``
(each Census place's 2020 population, kind and counties, sums of its blocks) and
``tract_places`` (each tract's 2020 homes split by place). A **covered city** is an
incorporated place (a city, town or village; a census-designated place is not a
city) whose 2020 count is at least the statute's minimum. A tract's **covered
share** is the share of its 2020 homes in covered cities outside the coastal-area
counties. The 2020 decennial count is used because the statute names no count and
the decennial count is the one the same session law names for its other rule; the
choice is printed with every run.

Unknown stays unknown: a county name in the settings that does not match the pack
stops the run with an error, never a silent guess.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.law.rights import load_rights
from visionhousing.law.timeline import TimelineRecord, eligibility_status, load_timeline

__all__ = [
    "APPLICATION_KEYS",
    "application",
    "application_states",
    "coastal_counties",
    "covered_places",
    "covered_share",
    "right_in_force",
    "state_records",
]

ROOT = Path(__file__).resolve().parents[3]
STATES_DIR = ROOT / "assumptions" / "law" / "states"
"""Each state's law file; its ``records`` (when present) are timeline records too."""

APPLICATION_KEYS = ("nc_application",)
"""Blocks of ``assumptions/law/statutory_rights.yaml`` that put state rights in the
no-reform case. Each has ``states``; its ``adu`` and ``parking`` parts name a provision."""

INCORPORATED = "incorporated"
"""``places_2020.place_type`` of a city, town or village (G.S. 160A-1(2): a city is any
incorporated city, town or village)."""


def application(state: str, rights: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """The state's rights block, or ``None`` when its law puts no right in the no-reform case."""
    rights = load_rights() if rights is None else rights
    st = str(state).upper()
    for key in APPLICATION_KEYS:
        block = rights.get(key) or {}
        if st in {str(s).upper() for s in block.get("states") or ()}:
            return {**dict(block), "key": key}
    return None


def application_states(rights: Mapping[str, Any] | None = None) -> tuple[str, ...]:
    """Every state named by a rights block (the pack step builds their place tables).

    Includes the states of :mod:`visionhousing.law.place_rights` (Oregon, Washington,
    Maine), whose rights are also applied per tract.
    """
    from visionhousing.law.place_rights import application_states as place_states

    rights = load_rights() if rights is None else rights
    out = {
        str(s).upper()
        for key in APPLICATION_KEYS
        for s in (rights.get(key) or {}).get("states") or ()
    }
    return tuple(sorted(out | set(place_states(rights))))


def state_records(state: str, *, states_dir: Path | None = None) -> list[TimelineRecord]:
    """Timeline records from ``timeline.yaml`` and the state's own law file, one per id."""
    found: dict[str, TimelineRecord] = {r.record_id: r for r in load_timeline()}
    own = Path(states_dir or STATES_DIR) / f"{str(state).lower()}.yaml"
    if own.is_file():
        try:
            extra = load_timeline(own)
        except (KeyError, TypeError, ValueError):
            extra = []
        for r in extra:
            found.setdefault(r.record_id, r)
    return list(found.values())


def right_in_force(
    part: Mapping[str, Any],
    state: str,
    year: int,
    *,
    rights: Mapping[str, Any] | None = None,
    records: Iterable[TimelineRecord] | None = None,
    as_of: date | None = None,
) -> tuple[str, Mapping[str, Any] | None]:
    """``(record id, terms)`` of the part's provision in force on its read day of ``year``.

    ``("", None)`` when no verified record has it in force that day (or none was
    known by ``as_of``). The terms are the provision version's own block in
    ``statutory_rights.yaml`` (for example its ``adu`` terms).
    """
    rights = load_rights() if rights is None else rights
    provision = str(part["provision"])
    spec = rights["provisions"][provision]
    month, day = (int(x) for x in str(part.get("read_on", "07-01")).split("-"))
    recs = list(records) if records is not None else state_records(state)
    e = eligibility_status(
        [r for r in recs if r.provision_id == provision],
        state=str(spec["state"]),
        housing_type=str(spec["housing_type"]),
        on=date(int(year), month, day),
        as_of=as_of,
    )
    if not e.in_force:
        return "", None
    terms = spec["versions"].get(e.record_id)
    if terms is None:
        raise KeyError(f"{e.record_id} has no terms in statutory_rights.yaml ({provision})")
    return e.record_id, terms


def _county_word(name: str) -> str:
    text = " ".join(str(name).split())
    return text[: -len(" County")] if text.endswith(" County") else text


def coastal_counties(block: Mapping[str, Any], counties: pd.DataFrame) -> dict[str, str]:
    """County code to name for the coastal-area counties the block names (joined by name).

    Raises:
        ValueError: A name in the block matches no county of the pack.
    """
    names = [str(n) for n in block.get("coastal_area_counties_as_of_2012_07_01") or ()]
    by_name = {
        _county_word(n): str(g).zfill(5)
        for g, n in zip(counties["geoid"], counties["name"], strict=True)
    }
    missing = [n for n in names if n not in by_name]
    if missing:
        raise ValueError(f"coastal-area counties not in the pack: {', '.join(missing)}")
    return {by_name[n]: n for n in names}


def covered_places(
    places: pd.DataFrame, rule: Mapping[str, Any], column: str = "population_2020"
) -> pd.DataFrame:
    """Incorporated places whose count is at least ``rule["min"]``, largest first.

    ``column`` names the count tested: the 2020 Census count (the benchmark), or the
    state estimate a named variant joins in (``population_estimate``).
    """
    pop = pd.to_numeric(places[column], errors="coerce").fillna(0)
    keep = (places["place_type"].astype(str) == INCORPORATED) & (pop >= float(rule["min"]))
    out = places.loc[keep].copy()
    out["place"] = out["place"].astype(str).str.zfill(5)
    return out.assign(**{column: pop[keep].astype(int)}).sort_values(column, ascending=False)


def covered_share(
    geoids: Iterable[str],
    tract_places: pd.DataFrame,
    covered: pd.DataFrame,
    excluded_counties: Iterable[str],
) -> np.ndarray:
    """Each tract's share of its 2020 homes inside a covered place, outside excluded counties.

    A tract with no row in ``tract_places`` (or no homes) gets 0: the right is not
    known to reach it.
    """
    tp = tract_places.assign(
        tract=tract_places["tract"].astype(str),
        county=tract_places["county"].astype(str).str.zfill(5),
        place=tract_places["place"].astype(str).str.zfill(5),
        homes=pd.to_numeric(tract_places["housing_units_2020"], errors="coerce").fillna(0),
    )
    inside = tp["place"].isin(set(covered["place"])) & ~tp["county"].isin(set(excluded_counties))
    total = tp.groupby("tract")["homes"].sum()
    hit = tp.loc[inside].groupby("tract")["homes"].sum()
    share = (hit / total.where(total > 0)).reindex(total.index).fillna(0.0)
    return np.clip(share.reindex([str(g) for g in geoids]).fillna(0.0).to_numpy(float), 0, 1)
