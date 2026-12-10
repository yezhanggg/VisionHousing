"""State caps on parking minimums for two named parking variants (off in the benchmark).

Plain-language summary
----------------------
Some state laws say a town may not require more than a set number of parking
spaces per home. The benchmark parking estimate draws one "old minimum" per
state (``parking.required_spaces_per_unit_*``, 1.0 to 2.0 spaces). Two named
variants put the state caps into that old minimum instead:

- ``vt_parking_cap`` (Vermont, 24 V.S.A. § 4414(4), in force since July 2024):
  no town may require more than 1 space per home where municipal sewer and
  water serve, and 1.5 elsewhere. Every Vermont lot is under one of the two
  caps; the served share of each tract's lots is the one the missing-middle
  floor uses (mapped sewer share and two judgement entries, at central values).
  The two entries and the window years are the caps' ``ids``: read at central
  values only, they still shape every capped number, so the records list them.
- ``parking_cap_in_reach`` (Oregon, Washington, Maine): the benchmark scales
  the parking effect in the places a state parking law reaches by a fixed
  share ``1 - q`` (``engine.place_rights.parking_reach``). This variant drops
  that fixed share and instead caps the drawn minimum at the law's own number
  in the places reached (Washington 0.5, Maine 1, Oregon 1, and 0 in Oregon's
  transit-rich tracts). The places reached and the years in force are the
  benchmark's (``engine.place_rights.coverage``).

Where a cap applies, the old minimum is ``min(m, cap)`` in every draw. What
builders still provide follows the ``reading`` (``scenarios.parking.CAP_READINGS``):
``scale`` (the variants' reading) or ``binding``.

Both functions return ``(caps, notes)``; ``caps`` is ``None`` (and the run
equals the benchmark without the state's reach factor) when the state has no
cap of the variant's kind.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.scenarios.parking import StateCaps, cap_shares

__all__ = ["CAP_CHOICES", "in_reach_caps", "vt_caps"]

CAP_CHOICES = ("none", "in_reach", "vt_4414")
"""Parking option ``state_caps``: ``none`` (benchmark), ``in_reach`` (variant
``parking_cap_in_reach``) or ``vt_4414`` (variant ``vt_parking_cap``)."""

_APT, _SMALL = 3, (1, 2)  # structure-type columns: units_5plus; units_2 and units_3_4


def _cap_row(apartment: float, small: float, transit_zero: bool = False) -> np.ndarray:
    """One cap group, shape (2, 4): transit class x structure type (inf where unreached)."""
    row = np.full(4, np.inf)
    row[_APT] = float(apartment)
    row[list(_SMALL)] = float(small)
    out = np.stack([row.copy(), row.copy()])
    if transit_zero:
        out[0, 1:] = 0.0
    return out


def _version(rights: Mapping[str, Any], provision: str, records: Sequence[str]) -> str:
    versions = rights["provisions"][provision]["versions"]
    for r in records:
        if r and r in versions:
            return str(r)
    if len(versions) != 1:
        raise ValueError(f"{provision}: cannot tell which version's terms set the parking cap")
    return str(next(iter(versions)))


def in_reach_caps(
    state: Any,
    counties: Sequence[str],
    ledger: Any,
    flags: pd.Series,
    *,
    reading: str = "scale",
    rights: Mapping[str, Any] | None = None,
    records: Any = None,
    as_of: Any = "run",
    population_count: str | None = None,
) -> tuple[StateCaps | None, tuple[str, ...]]:
    """Caps of the state's parking law in the places it reaches (Oregon, Washington, Maine).

    The share of each tract's homes reached is the benchmark's coverage
    (averaged over the window years); the cap is read from the provision's
    terms named in the block's ``parking.cap``.
    """
    from visionhousing.engine.place_rights import _common_notes, _part, count_rule, coverage
    from visionhousing.law.place_rights import term
    from visionhousing.law.rights import load_rights

    rights = load_rights() if rights is None else rights
    app, part = _part(state, "parking", rights)
    count_rule(app, population_count)
    if part is None or not part.get("cap"):
        return None, ()
    cov = coverage(state, "parking", ledger, rights=rights, records=records, as_of=as_of,
                   population_count=population_count)  # fmt: skip
    if cov is None:
        return None, ()
    spec = part["cap"]
    provision = str(part["provision"])
    version = _version(rights, provision, cov.records)
    apt = float(term(rights, provision, version, str(spec["apartment"])))
    small = float(term(rights, provision, version, str(spec["small"])))
    zero = bool(spec.get("transit_rich_zero", False))
    caps = _cap_row(apt, small, zero)[None]
    tr, el = cap_shares(state.tracts, flags, counties, np.asarray(cov.mean, dtype=float)[None])
    label = f"{apt:g} per apartment, {small:g} per home in 2-4 unit buildings" + (
        ", none in transit-rich tracts" if zero else ""
    )
    q_id = str((part.get("delivered") or {}).get("param", ""))
    notes = [*_common_notes(app, cov, records, state.state)]
    words = (
        f"Variant, not the benchmark: in the places the state parking law reaches, the old "
        f"minimum is the drawn default capped at the law's own number ({label}; "
        f"{provision}), each draw; elsewhere the labelled default. This replaces the fixed "
        f"delivered share {q_id or '(none)'}: no county reach factor for the state law. "
        "Reached share = each tract's share of 2020 homes in the places reached, averaged "
        "over the window years, weighted by existing homes of the building type in each "
        "transit class. " + _reading_words(reading)
    )
    return StateCaps(
        caps=caps,
        tr=tr,
        el=el,
        reading=reading,
        labels=(label,),
        words=words,
        source_ids=tuple(cov.sources),
        ids=tuple(cov.ids),
    ), tuple(notes)


def vt_caps(
    state: Any,
    counties: Sequence[str],
    ledger: Any,
    flags: pd.Series,
    *,
    reading: str = "scale",
    rights: Mapping[str, Any] | None = None,
) -> tuple[StateCaps | None, tuple[str, ...]]:
    """Vermont's § 4414(4) caps on every lot: served lots at 1, the rest at 1.5.

    The caps' ``ids`` are the window years (read to check that the cap is in force in
    every window year) and the two service shares (``service_share``), read at their
    central values only; both shape every capped number, so the records list them.
    """
    from visionhousing.law.rights import load_rights
    from visionhousing.scenarios.extra_common import pack_table, table_sources

    rights = load_rights() if rights is None else rights
    spec = rights.get("vt_parking_cap") or {}
    code = str(state.state).upper()
    if code not in {str(s).upper() for s in spec.get("states") or ()}:
        return None, (f"No § 4414(4)-type parking cap is read for {code}; the run keeps the "
                      "labelled default (equal to the benchmark).",)  # fmt: skip
    from visionhousing.engine.place_rights import YEAR_PARAMS, _years

    since = pd.Timestamp(str(spec["in_force_from"])).date()
    if since > date(min(_years(ledger)), 1, 1):
        raise ValueError("vt_parking_cap: the cap starts inside the window; years not handled")
    tracts = state.tracts
    infra = pack_table(state, "infra_tract")
    notes: list[str] = []
    sources = {str(spec["source_id"])}
    if infra is not None and "sewer_share" in infra.columns:
        mapped = infra.set_index(infra["geoid"].astype(str))["sewer_share"]
        sewer = tracts["geoid"].astype(str).map(mapped).astype(float).fillna(0.0).to_numpy(float)
        sources |= set(table_sources(infra))
    else:
        sewer = np.zeros(len(tracts))
        notes.append("The pack has no sewer map (infra_tract): every lot counts as no record.")
    ids = spec["service_share"]
    a_id, b_id = str(ids["water_share_in_sewer_area"]), str(ids["served_share_no_sewer_record"])
    a = float(ledger[a_id].central)
    b = float(ledger[b_id].central)
    served = np.clip(np.clip(sewer, 0.0, 1.0) * a + (1.0 - np.clip(sewer, 0.0, 1.0)) * b, 0, 1)
    c = spec["caps"]
    caps = np.stack(
        [
            _cap_row(c["served"]["apartment"], c["served"]["small"]),
            _cap_row(c["unserved"]["apartment"], c["unserved"]["small"]),
        ]
    )
    tr, el = cap_shares(tracts, flags, counties, np.stack([served, 1.0 - served]))
    labels = (
        f"served by municipal sewer and water: {c['served']['apartment']:g} per home",
        f"not served: {c['unserved']['apartment']:g} per home",
    )
    words = (
        "Variant, not the benchmark: Vermont's 24 V.S.A. § 4414(4) (in force since "
        f"{spec['in_force_from']}) caps the old minimum at {c['served']['apartment']:g} space "
        "per home where municipal sewer and water serve and "
        f"{c['unserved']['apartment']:g} elsewhere; the old minimum is the drawn default "
        "capped there, each draw. Served share of a tract's lots = mapped sewer share x "
        f"{ids['water_share_in_sewer_area']} + (1 - mapped sewer share) x "
        f"{ids['served_share_no_sewer_record']} (central values {a:g} and {b:g}). Distance to "
        "public parking is not mapped, so every unserved lot may take the higher cap (leans "
        "high). " + _reading_words(reading)
    )
    return StateCaps(
        caps=caps,
        tr=tr,
        el=el,
        reading=reading,
        labels=labels,
        words=words,
        source_ids=tuple(sorted(sources)),
        ids=tuple(dict.fromkeys((*YEAR_PARAMS, a_id, b_id))),
    ), tuple(notes)


def _reading_words(reading: str) -> str:
    if reading == "binding":
        return (
            "Builders' response: the spaces a project provides with no minimum stay set from "
            "the default minimum, so a cap at or below them avoids nothing."
        )
    return (
        "Builders' response: the cap is the old minimum and the benchmark rule applies to it "
        "(spaces still built = capped minimum x share still built)."
    )
