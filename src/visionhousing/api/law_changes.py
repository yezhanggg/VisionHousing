"""What a reform or bill changes, place by place, and which ordinance to read next.

Plain-language summary
----------------------
A state reform changes different things in different places. Where ADUs are
already allowed by right, an ADU bill adds nothing; where a hearing is needed,
it removes the hearing; where they are prohibited, it makes them legal; and
where nobody has read the local rule, we do not know. This module gives every
county (and every municipality with a law row) one of four answers for the
reform shown:

- **already allowed**: the rule in force already gives what the reform gives;
- **newly allowed**: the rule in force does not allow it, the reform does;
- **allowed, condition changed**: allowed today, but behind a hearing, a size,
  occupancy or parking condition, or a fee that the reform removes or cuts;
- **unresolved**: no verified rule in force answers the question, so the engine
  uses its statewide fallback range.

A place a bill does not reach (Philadelphia and Pittsburgh under a planning-code
bill, places with no zoning under a bill that amends zoning) is **outside** and
left out of the denominator. The four shares of the denominator add up to 100%.

Which rows count as read is the law layer's own test
(:func:`visionhousing.law.inforce.read_flags`: verified and in force on the
run's as-of date), and the ADU categories are the law layer's
(:func:`visionhousing.law.coverage.adu_category`). Nothing is re-decided here.
"Unknown stays unknown": a row that does not answer the question is unresolved,
never "no".

Each county carries: its answer; the shares of each class in its denominator
(single-family lots for ADUs and missing middle, residents for parking and
fees, homes near a major stop for transit density); the state provision and its
effective date; its municipal rows (section, dates, the district rule read);
whether the engine uses its readings or the statewide fallback (the 50% resident
bar); the model stage each class changes; the **legal additional capacity**
(a low-to-high range: known increments only, up to known plus every unresolved
lot at the reform's increment) and the **additional units authorized** (the
engine's own county range for the reform run alone). Statewide: each class's
share with its denominator, the share outside, and the share of the added homes
that sits in unresolved places: in each draw, the county added homes x the
county's unresolved share, summed over counties, over the state's added homes in
that draw; reported as P10 / P50 / P90 of those draws (percentiles are never
added or divided).

**Read next** (:func:`read_next`) takes the highest-ranked unread review units
from :func:`visionhousing.law.priorities.review_priorities` and runs the engine
twice for each: once with the unit read as permissive and once as restrictive
(the rows in ``assumptions/law_changes.yaml``), on the same seed and draws, for
the reform and for one other option (for example the fee cut). It reports the
change in statewide added homes (in each draw, the run with the reading minus
the run with today's readings, same seed and draws; P10 / P50 / P90 of that
difference), whether the preferred option (more added homes,
middle estimate) would switch, the county's reading coverage after the reading,
and the review effort from the priority score. Results are kept in the
comparisons disk cache, keyed by the pack, ledger, code and assumptions.

**This rule changed here** (:func:`correction`): a municipal planner names a
municipality, the dated provision (section and effective date), what the rule
now says and a quote. A correction is a proposal, never applied. The reply
holds (1) a draft row in the shape of ``assumptions/law/municipal_rules.yaml``
(today's row with the corrected fields) whose status is ``proposed — not
verified``, so the law layer would not count it even if pasted in as it is,
and (2) a what-if, the named sensitivity ``planner_correction``: the engine run
once more with that one row read as verified and in force from the given date,
on the same seed and draws as the benchmark run; the change in statewide added
homes is taken in each draw (what-if minus benchmark) and given as P10 / P50 /
P90 with the share of draws above zero. The benchmark never moves, and the
reply says when the change is zero because the rule is not yet in force or the
county stays under the coverage bar. Nothing is written to disk. Form words:
``assumptions/law_corrections.yaml``.

Interface addresses (registered by :func:`register`):

- ``GET /api/v1/states/{st}/law-changes?r=KEY``: the payload for one reform.
  Opt-in ``&view=districts`` (or ``districts_guidance``): in the zoning-district
  sample (Philadelphia, Pittsburgh, Frankstown) each municipality's single answer
  is replaced by its mix of district answers from the pack's ``rule_area_weights``
  (:func:`district_view`); the default view is unchanged.
- ``GET /api/v1/states/{st}/law-changes/read-next?r=KEY``: the bounding runs.
- ``GET /api/v1/states/{st}/law-changes/correction?r=KEY[&county=FIPS]``: what the
  correction form asks (answer choices, the municipalities it can name).
- ``POST /api/v1/states/{st}/law-changes/correction?r=KEY``: a proposed correction
  (JSON body, :func:`correction`); the reply is the draft and the what-if.

Static site: :func:`write_static` writes ``<ST>/law_changes/<KEY>.json`` (the
exporter calls it when the folder has room). Command:
``python -m visionhousing.api.law_changes --state PA [--estimate] [--read-next]``.

Settings: ``assumptions/law_changes.yaml``. Every number is worked out here on
the server, with its formula and source and assumption ids; the browser only
shows it.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from fastapi import Request, Response

from visionhousing.explain import show
from visionhousing.explain.numbers import TABLE_SIG

__all__ = [
    "CLASSES",
    "OUTSIDE",
    "SETTINGS_PATH",
    "build_payload",
    "check_correction",
    "classify_munis",
    "correction",
    "correction_fields",
    "correction_form",
    "district_view",
    "draft_row",
    "load_corrections",
    "load_settings",
    "pack_denominator",
    "read_next",
    "read_tables",
    "register",
    "size_estimate",
    "write_static",
]

ROOT = Path(__file__).resolve().parents[3]
SETTINGS_PATH = ROOT / "assumptions" / "law_changes.yaml"
CLASSES = ("already_allowed", "changed_condition", "newly_allowed", "unresolved")
"""The four answers, from "nothing changes" to "we do not know"."""
OUTSIDE = "outside"
"""A place the bill does not reach (not one of the four answers; left out of the denominator)."""
PART = "law_read_next"
"""Name the read-next results are kept under in the comparisons disk cache."""
CORRECTION_PART = "law_correction"
"""Name of a correction's what-if in the server's in-memory reply cache (never on disk)."""
TABLE_NAMES = ("muni_zoning_rules", "municipal_planning", "state_law_provisions", "counties")
EXTRA_TABLES = {
    "typology_tract": {"geoid": str},
    "tract_municipalities": {"tract": str, "county": str, "cousub": str},
}
"""Tables the review-priority score also reads (typed as its command reads them)."""
LAW_SOURCE = "pa_municipal_ordinances"
DISTRICT_TABLE = "rule_area_weights"
"""Pack table of the zoning-district sample, read only by the opt-in district view."""
VIEWS = ("default", "districts", "districts_guidance")
"""``default``: the municipal answers (the shipped page). ``districts``: each sample
municipality's answer replaced by its zoning-district mix, verified code only;
``districts_guidance``: also the jurisdiction's published guidance (a sensitivity).
Settings in ``assumptions/law/zone_scope.yaml`` (``law_changes``)."""
BLANK = ("", "nan", "none", "unknown")
RIGHT_RECORD = "already_legal_share_state_right"
"""Run record of the ADU share already legal under a state right the engine applies per tract."""
RIGHT_NOTE_START = "State "
RIGHT_NOTE_MARK = " in force in the window"
"""How the run note of a state right the engine applies begins (``engine.state_rights``,
``engine.place_rights``): "State ADU right in force in the window: ..." and the like."""


# ------------------------------------------------------------------ inputs


def load_settings(path: Path = SETTINGS_PATH) -> dict[str, Any]:
    """``assumptions/law_changes.yaml``."""
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def read_tables(folder: Path) -> dict[str, pd.DataFrame]:
    """The pack tables this module reads (each one optional), as text columns.

    Read as text, the way the engine's context reads the law tables, so a
    rebuilt :class:`~visionhousing.law.hooks.LocalLaw` matches the engine's.
    """
    out: dict[str, pd.DataFrame] = {}
    for name in TABLE_NAMES:
        for path in (folder / f"{name}.csv.gz", folder / f"{name}.csv"):
            if path.is_file():
                out[name] = pd.read_csv(path, dtype=str)
                break
    for name, dtypes in EXTRA_TABLES.items():
        for path in (folder / f"{name}.csv.gz", folder / f"{name}.csv"):
            if path.is_file():
                out[name] = pd.read_csv(path, dtype=dtypes)
                break
    for path in (folder / f"{DISTRICT_TABLE}.csv.gz", folder / f"{DISTRICT_TABLE}.csv"):
        if path.is_file():  # read only by the opt-in district view
            out[DISTRICT_TABLE] = pd.read_csv(path, dtype=str)
            break
    return out


def _text(v: Any) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    t = str(v).strip()
    return "" if t.lower() in ("nan", "none") else t


def _float(v: Any) -> float | None:
    t = _text(v)
    if t.lower() in BLANK:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _num(
    value: float | None,
    unit: str,
    formula: str,
    sources: list[str] | tuple[str, ...] = (),
    assumptions: list[str] | tuple[str, ...] = (),
) -> dict[str, Any] | None:
    """One shown number: its value, text, formula and ids (``None`` stays ``None``)."""
    if value is None or not np.isfinite(value):
        return None
    return {
        "value": float(value),
        "unit": unit,
        "shown": show(float(value), unit, TABLE_SIG),
        "formula": formula,
        "source_ids": sorted(set(sources)),
        "assumption_ids": sorted(set(assumptions)),
    }


def _range(
    low: float, high: float, unit: str, formula: str, sources: Any = (), assumptions: Any = ()
) -> dict[str, Any]:
    return {
        "low": float(low),
        "high": float(high),
        "unit": unit,
        "shown": {
            "low": show(float(low), unit, TABLE_SIG),
            "high": show(float(high), unit, TABLE_SIG),
        },
        "text": (
            show(float(low), unit, TABLE_SIG)
            if np.isclose(low, high)
            else f"{show(float(low), unit, TABLE_SIG)} to {show(float(high), unit, TABLE_SIG)}"
        ),
        "formula": formula,
        "source_ids": sorted(set(sources)),
        "assumption_ids": sorted(set(assumptions)),
    }


def _draw_num(
    draws: np.ndarray,
    unit: str,
    formula: str,
    sources: list[str] | tuple[str, ...] = (),
    assumptions: list[str] | tuple[str, ...] = (),
) -> dict[str, Any] | None:
    """A per-draw quantity as a shown number: ``value`` is the P50, plus P10 and P90.

    The percentiles are taken of the draws themselves (never of other
    percentiles). ``None`` when there are no finite draws.
    """
    arr = np.asarray(draws, dtype=float).ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return None
    p10, p50, p90 = (float(q) for q in np.percentile(arr, [10, 50, 90]))
    return {
        "value": p50,
        "unit": unit,
        "shown": show(p50, unit, TABLE_SIG),
        "formula": f"P10, P50, P90 of {arr.size:,} seeded draws of {formula}",
        "source_ids": sorted(set(sources)),
        "assumption_ids": sorted(set(assumptions)),
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "range": {
            k: show(v, unit, TABLE_SIG) for k, v in (("p10", p10), ("p50", p50), ("p90", p90))
        },
    }


def _state_draws(outcome: Any) -> np.ndarray | None:
    """Statewide added homes per draw of one reform outcome (``None`` when not carried)."""
    d = getattr(outcome, "state_draws", None)
    return None if d is None else np.asarray(d, dtype=float).ravel()


def _record(r: Any) -> dict[str, Any]:
    """An engine record as the screens read it: P10/P50/P90, text, formula, ids."""
    return {
        "name": r.name,
        "unit": r.unit,
        "p10": float(r.p10),
        "p50": float(r.p50),
        "p90": float(r.p90),
        "shown": {k: show(float(getattr(r, k)), r.unit, TABLE_SIG) for k in ("p10", "p50", "p90")},
        "formula": r.formula,
        "source_ids": list(r.source_ids),
        "assumption_ids": list(r.assumption_ids),
    }


def _param(ctx: Any, pid: str) -> Any:
    try:
        return ctx.ledger[pid]
    except (KeyError, TypeError, AttributeError):
        return None


def _fallback_text(ctx: Any, pids: list[str]) -> str:
    """The ledger fallback in words ("adu.already_legal_share: 5% to 25%, central 10%")."""
    parts = []
    for pid in pids:
        p = _param(ctx, pid)
        if p is None:
            continue
        lo, mid, hi = (
            show(float(getattr(p, k)), p.unit, TABLE_SIG) for k in ("low", "central", "high")
        )
        rng = mid if lo == hi else f"{lo} to {hi}, central {mid}"
        parts.append(f"{p.label} ({pid}): {rng}")
    return "; ".join(parts)


# ------------------------------------------------------------------ municipalities


def _munis(tables: Mapping[str, pd.DataFrame]) -> pd.DataFrame | None:
    """Every municipality with its rule row, county, residents and lot weight."""
    rules = tables.get("muni_zoning_rules")
    munis = tables.get("municipal_planning")
    if rules is None or munis is None or rules.empty:
        return None
    m = munis.copy()
    m["geoid"] = m["county"].astype(str).str.zfill(5) + m["cousub"].astype(str).str.zfill(5)
    m["county"] = m["geoid"].str[:5]
    m["residents"] = pd.to_numeric(m["population"], errors="coerce").fillna(0.0)
    r = rules.copy()
    r["geoid"] = r["geoid"].astype(str)
    keep = [c for c in r.columns if c not in ("name", "zoning_regime", "dced_id")]
    out = m[["geoid", "county", "name", "zoning_regime", "residents"]].merge(
        r[keep], on="geoid", how="left"
    )
    out["sf_lots"] = pd.to_numeric(out.get("sf_lots"), errors="coerce").fillna(0.0)
    return out


def _scope_outside(
    m: pd.DataFrame, bill: Mapping[str, Any] | None, outside_mpc: set[str]
) -> pd.Series:
    """True for municipalities the bill does not reach (its ``scope`` column)."""
    if not bill:
        return pd.Series(False, index=m.index)
    scope = _text(bill.get("scope"))
    out = pd.Series(False, index=m.index)
    if scope in ("all_zoned", "mpc_zoned"):
        out |= m["zoning_regime"].astype(str).eq("none")
    if scope in ("mpc", "mpc_zoned"):
        out |= m["geoid"].isin(outside_mpc)
    return out


def _flag_word(v: Any) -> str:
    t = _text(v).lower()
    if t in ("1", "1.0", "true", "yes"):
        return "yes"
    if t in ("0", "0.0", "false", "no"):
        return "no"
    return "not read"


def _rule_words(row: Mapping[str, Any], rule: str) -> str:
    """The district rule read, in words, for the card."""
    if rule == "adu_category":
        status = _text(row.get("adu_status")).replace("_", " ") or "unknown"
        bits = [f"ADU: {status}"]
        if _text(row.get("adu_status")) == "not_addressed":
            clause = _text(row.get("unlisted_uses")).replace("_", " ") or "not read"
            bits.append(f"clause on unlisted uses: {clause}")
        bits.append(f"detached allowed: {_flag_word(row.get('adu_detached'))}")
        bits.append(f"owner must live there: {_flag_word(row.get('adu_owner_occupancy'))}")
        if _text(row.get("occupancy_restriction")):
            bits.append(f"occupancy: {_text(row.get('occupancy_restriction')).replace('_', ' ')}")
        return "; ".join(bits)
    if rule == "max_units":
        units = _text(row.get("max_units_by_right_sf_district")) or "not read"
        lot = _text(row.get("min_lot_sf_smallest_res_district"))
        words = f"homes allowed by right in the single-family district: {units}"
        return words + (f"; smallest residential lot: {lot} sq ft" if lot else "")
    if rule == "parking_min":
        sf = _text(row.get("parking_min_per_unit_sf")) or "not read"
        mf = _text(row.get("parking_min_per_unit_mf")) or "not read"
        return f"parking minimum per single-family home: {sf}; per apartment: {mf}"
    if rule == "impact_fee":
        fee = _text(row.get("transport_impact_fee_ordinance")) or "not read"
        return f"transportation impact fee ordinance: {fee}"
    return "No reading covers this question (height or floor area near transit)."


def _full_gain(rule: str, proposed: float | None) -> float:
    """Added legal units on a lot whose rule is unknown, at most: the reform's full gain.

    For missing middle a single-family lot already has one home, so the gain is the
    reform's top unit count less one; for ADUs it is the ADUs allowed per lot.
    """
    if not proposed:
        return 0.0
    return float(proposed) - 1.0 if rule == "max_units" else float(proposed)


def classify_munis(
    m: pd.DataFrame,
    spec: Mapping[str, Any],
    *,
    proposed: float | None,
    bill: Mapping[str, Any] | None = None,
    outside_mpc: set[str] | None = None,
    hooks: dict[str, Any] | None = None,
    as_of: date | str | None = None,
) -> pd.DataFrame:
    """Each municipality's answer for one reform, with its capacity increment per weight.

    Adds ``read`` (verified and in force), ``answer`` (one of :data:`CLASSES` or
    ``outside``), ``why`` (plain words), ``cap_low`` / ``cap_high`` (added legal
    units per lot: equal for a known answer; 0 to the reform's increment for an
    unresolved one) and ``rule_text``. ``proposed`` is the reform's per-lot
    unit count (``adu.units_per_lot``, or ``missing_middle.max_units``); ``None``
    when the reform adds no legal units (parking, fees, transit density).
    """
    from visionhousing.law.coverage import adu_category
    from visionhousing.law.inforce import read_flags, resolve_as_of
    from visionhousing.law.rights import legal_increment

    when = resolve_as_of(as_of)
    out = m.copy().reset_index(drop=True)
    read, adu_read = read_flags(out, when, hooks)
    out["read"] = read.to_numpy()
    rule = str(spec["rule"])
    answers, whys, lo, hi = [], [], [], []
    outside = _scope_outside(out, bill, outside_mpc or set())
    for i, row in out.iterrows():
        rec = row.to_dict()
        is_read = bool(out.at[i, "read"])
        if bool(outside.iloc[i]):
            answers.append(OUTSIDE)
            regime = _text(rec.get("zoning_regime"))
            whys.append(
                "No zoning ordinance on record for the bill to change."
                if regime == "none"
                else "Outside the Municipalities Planning Code, which this bill amends."
            )
            lo.append(0.0)
            hi.append(0.0)
            continue
        status = _text(rec.get("status"))
        if not is_read:
            if status == "verified":
                why = f"Verified, but not in force on {when.isoformat()} (dates unknown or later)."
            elif _text(rec.get("method")) in ("", "unread"):
                why = "Not read."
            else:
                why = "Read, but the reading is a draft (not verified)."
        else:
            why = ""
        cls, c_lo, c_hi = "unresolved", 0.0, _full_gain(rule, proposed)
        if rule == "adu_category":
            if bool(adu_read.iloc[i]):
                cat = adu_category(rec, hooks, as_of=when)
                cls = {
                    "already_permitted": "already_allowed",
                    "by_right_conditions": "changed_condition",
                    "discretionary": "changed_condition",
                    "prohibited": "newly_allowed",
                }.get(cat, "unresolved")
                gain = float(proposed or 0.0) if cat in ("discretionary", "prohibited") else 0.0
                c_lo = c_hi = gain
                why = {
                    "already_permitted": "By right, detached allowed, no owner or occupancy rule.",
                    "by_right_conditions": (
                        "By right, but with a condition the reform drops (attached only, owner "
                        "rule, relatives only, or conditions not read)."
                    ),
                    "discretionary": (
                        "Allowed only after a hearing (conditional use or special exception); the "
                        "reform makes it by right."
                    ),
                    "prohibited": (
                        "Prohibited, or not listed where a verified clause bars unlisted uses."
                    ),
                }.get(cat, why)
            elif is_read:
                why = (
                    "Read, but the reading does not answer the ADU question (not addressed, with "
                    "no clause on unlisted uses read)."
                )
        elif rule == "max_units" and is_read:
            cur = _float(rec.get("max_units_by_right_sf_district"))
            if cur is not None and proposed:
                inc = legal_increment(int(cur), int(proposed))
                if not inc:
                    cls, c_lo, c_hi = "already_allowed", 0.0, 0.0
                    why = (
                        f"Already allows {int(cur)} homes by right, "
                        f"at least the reform's {int(proposed)}."
                    )
                elif int(cur) <= 1:
                    cls = "newly_allowed"
                    c_lo = c_hi = float(proposed) - float(cur)
                    why = (
                        f"Single-family only; the reform newly allows {inc[0]} to {inc[-1]} homes."
                    )
                else:
                    cls = "changed_condition"
                    c_lo = c_hi = float(proposed) - float(cur)
                    why = (
                        f"Already allows {int(cur)} homes by right; "
                        f"only {inc[0]} to {inc[-1]} are new."
                    )
            else:
                why = (
                    "Read, but the by-right unit count in the single-family district was not read."
                )
        elif rule == "parking_min" and is_read:
            sf, mf = (
                _float(rec.get("parking_min_per_unit_sf")),
                _float(rec.get("parking_min_per_unit_mf")),
            )
            known = [v for v in (sf, mf) if v is not None]
            if known and all(v == 0 for v in known):
                cls, why = "already_allowed", "No parking minimum read (zero)."
            elif any(v > 0 for v in known):
                cls, why = (
                    "changed_condition",
                    "A parking minimum above zero is read; the reform removes it.",
                )
            else:
                why = "Read, but the parking minimums were not read."
            c_lo = c_hi = 0.0
        elif rule == "impact_fee" and is_read:
            fee = _text(rec.get("transport_impact_fee_ordinance")).lower()
            if fee in ("1", "1.0", "true", "yes", "0", "0.0", "false", "no"):
                cls, why = "changed_condition", "Fees read here; the reform cuts them."
            else:
                why = "Read, but no reading answers the fee question yet."
            c_lo = c_hi = 0.0
        elif rule == "not_read" and is_read:
            why = "Read, but no reading covers height or floor area near transit."
        if cls == "unresolved" and proposed is None:
            c_lo = c_hi = 0.0
        answers.append(cls)
        whys.append(why)
        lo.append(c_lo)
        hi.append(c_hi)
    out["answer"] = answers
    out["why"] = whys
    out["cap_low"] = lo
    out["cap_high"] = hi
    out["rule_text"] = [_rule_words(r, rule) for r in out.to_dict("records")]
    return out


# ------------------------------------------------------------------ payload


def _answer(shares: Mapping[str, float], order: list[str]) -> str:
    """The county's map answer: the class with the largest share (ties in ``order``)."""
    if not shares or sum(shares.values()) <= 0:
        return OUTSIDE
    best = max(shares.values())
    for c in order:
        if np.isclose(shares.get(c, 0.0), best):
            return c
    return "unresolved"


def _bill_row(tables: Mapping[str, pd.DataFrame], bill: str | None) -> dict[str, Any] | None:
    prov = tables.get("state_law_provisions")
    if not bill or prov is None:
        return None
    hit = prov[prov["provision_id"].astype(str) == bill]
    return None if hit.empty else {k: _text(v) for k, v in hit.iloc[0].items()}


def _floor_law(floor: Mapping[str, Any]) -> dict[str, Any]:
    """The state statute in force, as a "state law today" row (from its timeline record)."""
    r = floor["record"]
    return {
        "provision_id": floor["provision_id"],
        "record_id": r.record_id,
        "citation": r.citation,
        "status": r.status,
        "effective_date": r.start.isoformat() if r.start else None,
        "summary": " ".join(r.scope.split()),
        "exclusions": " ".join(r.exclusions.split()) or None,
        "url": r.sources[0] if r.sources else "",
        "source_id": r.source_id,
        "checked_on": r.verified_on.isoformat() if r.verified_on else "",
    }


def _floor_block(floor: Mapping[str, Any]) -> dict[str, Any]:
    """The statewide ``state_law`` block: the statute, what it answers, the engine entries read."""
    w = floor["words"]
    return {
        **_floor_law(floor),
        "kind": floor["kind"],
        "excluded": list(floor["excluded_names"]),
        "text": " ".join(str(w.get("card_words", "")).split()),
        "assumption_ids": list(floor["assumption_ids"]),
        "source_ids": list(floor["source_ids"]),
    }


def engine_rule(ctx: Any, key: str, result: Any) -> dict[str, Any] | None:
    """The state law the engine applied where it reaches in this run, or ``None``.

    In a state with a rights block (:func:`visionhousing.law.state_rights.application_states`:
    North Carolina, Oregon, Washington, Maine) the engine applies the statute's right per tract
    (:mod:`visionhousing.engine.state_rights`, :mod:`visionhousing.engine.place_rights`), not
    as one statewide share this view could split by county (:func:`state_floor` returns
    ``None`` there). The view then says what the run did, in the run's own words: the first
    part of its state-right note and the law it cites, and for ADUs the share of lots in scope
    already legal (:data:`RIGHT_RECORD`, middle with the likely range). ``None`` when the run
    applied no state right for ``key`` (Michigan and Ohio, or a reform the state law leaves
    alone): the statewide range is then what the engine uses.
    """
    from visionhousing.engine.state_rights import first_sentence
    from visionhousing.law.state_rights import application_states

    if result is None or str(ctx.state).upper() not in application_states():
        return None
    outcome = (getattr(result, "reforms", None) or {}).get(key)
    if outcome is None:
        return None
    note = next(
        (
            str(n)
            for n in getattr(outcome, "notes", ()) or ()
            if str(n).startswith(RIGHT_NOTE_START) and RIGHT_NOTE_MARK in first_sentence(str(n))
        ),
        None,
    )
    if note is None:
        return None
    head, _, rest = note.partition(" The law: ")
    law = first_sentence(rest)[:-1] if rest else ""
    text = (
        "The engine does not use the statewide range alone here: it applies state law where "
        f"that law reaches{f' ({law})' if law else ''}. {' '.join(head.split())}"
    )
    rec = (getattr(outcome, "records", None) or {}).get(RIGHT_RECORD)
    share = None
    ids: list[str] = []
    sources: list[str] = []
    if rec is not None and rec.p50 is not None:
        lo, mid, hi = float(rec.p10), float(rec.p50), float(rec.p90)
        ids = list(rec.assumption_ids)
        sources = list(rec.source_ids)
        share = _range(lo, hi, "share", f"{rec.name}: {rec.formula}", sources, ids)
        share["central"] = mid
        text += (
            f" In this run about {show(mid, 'share', TABLE_SIG)} of the lots in scope already "
            f"allow the benchmark ADU (likely range {show(lo, 'share', TABLE_SIG)} to "
            f"{show(hi, 'share', TABLE_SIG)}); on the rest the reform changes a condition."
        )
    return {
        "law": law or None,
        "text": text,
        "already_legal_share": share,
        "assumption_ids": ids,
        "source_ids": sources,
    }


def _readings_note(
    has_table: bool, floor: Mapping[str, Any] | None, rule: Mapping[str, Any] | None = None
) -> str | None:
    if has_table:
        return None
    if floor is None and rule is not None:
        return (
            "This state's pack has no municipal law table, so no town rules are read. "
            + rule["text"]
            + " The run's note names the places and the entries."
        )
    if floor is None:
        return "This state's pack has no municipal law table: every county is unresolved."
    r = floor["record"]
    out = f"This state's pack has no municipal law table. State law ({r.citation}) answers"
    if floor["excluded_names"]:
        out += (
            f" everywhere it reaches; {', '.join(floor['excluded_names'])} is outside it and "
            "stays unresolved."
        )
    else:
        return out + " for every county it reaches."
    return out


def _resolved_words(settings: Mapping[str, Any], bins: list[float]) -> list[dict[str, Any]]:
    """The map bins of the share resolved, with their words (``resolved`` in the settings)."""
    words = list((settings.get("resolved") or {}).get("words") or [])
    ids = ["resolved_0", *[f"resolved_{i + 1}" for i in range(len(bins) + 1)]]
    return [
        {"id": cid, "word": str(words[i]) if i < len(words) else cid} for i, cid in enumerate(ids)
    ]


def _rules_read(ctx: Any, den_id: str) -> dict[str, Any] | None:
    """The evidence card's "local rules read" share (any verified rule in force), same definition.

    :func:`visionhousing.grades.inputs.law_inputs`: lots (or residents) under a
    verified local reading in force, whichever question it answers. The four
    answers count only readings that answer this reform's question, so the two
    shares can differ; both are named on the screen.
    """
    from visionhousing.grades.inputs import law_inputs

    measure = "lots" if den_id == "sf_lots" else "residents"
    li = law_inputs(ctx, measure)
    if li.get("share") is None:
        return None
    unit = "single-family lots" if measure == "lots" else "residents"
    return {
        "share": _num(
            float(li["share"]),
            "share",
            f"{unit} under a verified local reading in force (any question) / all {unit} "
            "(the evidence card's definition)",
            [LAW_SOURCE],
        ),
        "text": (
            f"Local rules read (any verified rule in force, as on the evidence card): "
            f"{show(float(li['share']), 'share', TABLE_SIG)} of {unit}. The answers above count "
            "only the readings that answer this reform's question."
        ),
    }


def _provision_block(
    ctx: Any,
    key: str,
    spec: Mapping[str, Any],
    tables: Mapping[str, pd.DataFrame],
    floor: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The state law cited: the bill (with its status and effective date) or the benchmark."""
    prov = tables.get("state_law_provisions")
    current = [_floor_law(floor)] if floor is not None else []
    if prov is not None:
        for pid in spec.get("state_provisions") or []:
            hit = prov[prov["provision_id"].astype(str) == pid]
            if not hit.empty:
                r = hit.iloc[0]
                current.append(
                    {
                        "provision_id": pid,
                        "citation": _text(r.get("citation")),
                        "status": _text(r.get("status")),
                        "effective_date": _text(r.get("effective_date")) or None,
                        "summary": _text(r.get("summary_own_words")),
                        "url": _text(r.get("url")),
                        "source_id": _text(r.get("source_id")),
                        "checked_on": _text(r.get("checked_on")),
                    }
                )
    bill = _bill_row(tables, spec.get("bill"))
    scen = getattr(ctx, "scenarios", {}).get(key) if spec.get("bill") else None
    if bill:
        eff = bill.get("effective_date") or None
        status = bill.get("status", "")
        when = (
            f"Effective {eff}."
            if eff
            else (
                f"No effective date: {status or 'not enacted'} (last action "
                f"{bill.get('last_action_date') or 'unknown'}: "
                f"{bill.get('last_action') or 'not recorded'})."
            )
        )
        return {
            "kind": "bill",
            "provision_id": spec.get("bill"),
            "citation": bill.get("citation"),
            "sections": list(getattr(scen, "notes", []) or []),
            "status": status,
            "effective_date": eff,
            "effective_text": when,
            "scope": bill.get("scope"),
            "url": bill.get("url"),
            "source_id": bill.get("source_id"),
            "checked_on": bill.get("checked_on"),
            "current_law": current,
        }
    return {
        "kind": "benchmark",
        "provision_id": None,
        "citation": "Benchmark reform as the Challenge defines it",
        "sections": [],
        "status": "hypothetical",
        "effective_date": None,
        "effective_text": (
            "A benchmark is not a bill: it has no section or effective date. The model applies it "
            "from the start of the five-year window."
        ),
        "scope": "all",
        "url": None,
        "source_id": None,
        "checked_on": None,
        "current_law": current,
    }


def county_answer_coverage(
    rules: pd.DataFrame | None,
    munis: pd.DataFrame | None,
    rule: str,
    hooks: dict[str, Any] | None = None,
    as_of: date | str | None = None,
) -> dict[str, float]:
    """Per county, the residents' share whose rule the engine's hook counts as read.

    The ADU hook counts only rows that answer the ADU question
    (:func:`visionhousing.law.hooks.county_adu_legal_share`, ``coverage``); the
    parking hook counts any verified rule in force
    (:func:`visionhousing.law.coverage.county_coverage`). A county qualifies
    for local values at ``min_coverage`` of residents (``hooks.yaml``).
    """
    if rules is None or munis is None or rule not in ("adu_category", "parking_min"):
        return {}
    from visionhousing.law.coverage import county_coverage
    from visionhousing.law.hooks import county_adu_legal_share

    if rule == "adu_category":
        t = county_adu_legal_share(rules, munis, (0.0, 0.0, 0.0), hooks, as_of=as_of)
        return {str(c): float(v) for c, v in zip(t["county"], t["coverage"], strict=True)}
    t = county_coverage(rules, munis, hooks, as_of=as_of)
    return {str(c): float(v) for c, v in zip(t["county"], t["coverage_residents"], strict=True)}


def _coverage_words(rule: str) -> str:
    return (
        "residents under a verified reading in force that answers the ADU question"
        if rule == "adu_category"
        else "residents under a verified reading in force"
    )


def _engine_use(
    ctx: Any,
    spec: Mapping[str, Any],
    county: str,
    coverage: Mapping[str, float],
    *,
    floor: Mapping[str, Any] | None = None,
    below_bar: tuple[float, float, float] | None = None,
    state_rule: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Whether the engine uses this county's readings for the reform, in words.

    With a state statute (``floor``) the text says how the engine applies it; with a state
    right the engine applies where it reaches (``state_rule``, :func:`engine_rule`) it says that.
    ``below_bar`` is the county's already-legal share if its readings were used
    under the coverage bar (:func:`_with_readings`); it is shown, never used.
    """
    law = getattr(ctx, "local_law", None)
    rule = spec["rule"]
    floor_text = ""
    if floor is not None:
        floor_text = " ".join(str(floor["words"].get("engine_words", "")).split())
        if floor["kind"] == "adu_share":
            floor_text += " " + _fallback_text(ctx, list(floor["assumption_ids"])[:1]) + "."
    elif state_rule is not None:
        floor_text = str(state_rule["text"])
    if law is None or rule not in ("adu_category", "parking_min"):
        return {
            "uses_readings": False,
            "coverage_residents": None,
            "state_law": bool(floor_text),
            "text": floor_text
            or (
                "The engine uses the statewide range here: "
                "it takes no local reading for this reform."
            ),
        }
    share = float(coverage.get(county, 0.0))
    used = county in (law.adu_coefficients() if rule == "adu_category" else law.parking_factors())
    bar = show(float(law.min_coverage), "share", TABLE_SIG)
    pct = show(share, "share", TABLE_SIG)
    out = {
        "uses_readings": bool(used),
        "coverage_residents": _num(
            share,
            "share",
            f"{_coverage_words(rule)} / county residents",
            [LAW_SOURCE, "census_subcounty_pop"],
        ),
        "state_law": bool(floor_text),
        "text": (
            f"The engine uses this county's readings: they cover {pct} of its residents (the "
            f"bar is {bar})."
            if used
            else (
                f"The engine {'leaves out' if state_rule else 'keeps the statewide range here:'} "
                f"{'these readings: they' if state_rule else 'the readings it can use'} cover "
                f"{pct} of residents, below the {bar} bar, so they do not change the estimate."
            )
        )
        + (f" {floor_text}" if floor_text else ""),
        "with_readings": None,
    }
    p = _param(ctx, "adu.already_legal_share")
    if not used and share > 0 and below_bar is not None and rule == "adu_category" and p:
        lo, mid, hi = below_bar
        rng = _range(
            lo,
            hi,
            "share",
            "(residents read as already legal + unread residents x adu.already_legal_share) / "
            "county residents, with the coverage bar set to zero (law.hooks."
            "county_adu_legal_share); shown only, not used by the engine",
            [LAW_SOURCE, "census_subcounty_pop"],
            ["adu.already_legal_share"],
        )
        rng["central"] = float(mid)
        sw = _fallback_text(ctx, ["adu.already_legal_share"])
        out["with_readings"] = rng
        out["text"] += (
            f" If the engine used them, this county's already-legal share would be {rng['text']} "
            f"(central {show(float(mid), 'share', TABLE_SIG)}) instead of {sw}."
        )
    return out


@lru_cache(maxsize=16)
def _dictionary_columns(path: str, mtime_ns: int) -> dict[tuple[str, str], dict[str, Any]]:
    """``(table, column)`` to its entry in a pack's ``data_dictionary.json`` (read once)."""
    del mtime_ns  # in the cache key only: a rebuilt pack is read again
    with open(path, encoding="utf-8") as fh:
        cols = (json.load(fh) or {}).get("columns") or []
    return {(str(c.get("table")), str(c.get("name"))): c for c in cols if isinstance(c, dict)}


def _pack_column(ctx: Any, table: Any, column: Any) -> dict[str, Any] | None:
    """The pack's dictionary entry of one column, or ``None`` (no pack folder or no entry)."""
    from visionhousing.engine.context import PACK_FOLDER_KEY

    folder = getattr(ctx, "derived", {}).get(PACK_FOLDER_KEY)
    if folder is None:
        return None
    path = Path(folder) / "data_dictionary.json"
    try:
        cols = _dictionary_columns(str(path), path.stat().st_mtime_ns)
    except (OSError, ValueError):
        return None
    return cols.get((str(table), str(column)))


def _vintage(description: str) -> str:
    """The vintage words of a column's description: its last bracket, else the whole text."""
    inside = re.findall(r"\(([^()]*)\)", description)
    text = (inside[-1] if inside else description).strip()
    return "" if text.lower() in ("", "residents") else text


def pack_denominator(ctx: Any, den: dict[str, Any], *, municipal: bool) -> dict[str, Any]:
    """A denominator with the state's own sources and vintage, from its pack's dictionary.

    A denominator with ``from_pack`` in the settings takes its ``source_ids`` and the
    vintage in its ``meaning`` from the column the weights are read from: the municipal
    rows' column when the pack has municipal rows, else the census tracts' column. So a
    state never cites another state's sources. With neither column listed, the settings'
    own ``meaning`` and ``source_ids`` stay. ``from_pack`` itself is not in the reply.
    """
    out = dict(den)
    spec = out.pop("from_pack", None) or {}
    if not spec:
        return out
    for basis in ("municipal", "county") if municipal else ("county",):
        s = spec.get(basis) or {}
        entry = _pack_column(ctx, s.get("table"), s.get("column"))
        if entry is None:
            continue
        vintage = _vintage(str(entry.get("description") or ""))
        words = str(s.get("meaning") or out.get("meaning") or "")
        out["meaning"] = (
            words.format(vintage=vintage) if vintage else words.replace(" ({vintage})", "")
        )
        out["source_ids"] = [x.strip() for x in str(entry.get("source") or "").split(",")
                             if x.strip()]  # fmt: skip
        break
    return out


def _county_frame(ctx: Any, tables: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """County ids and names, with tract-level weights (lots, homes, homes near a stop)."""
    t = ctx.tracts.copy()
    t["county"] = t["county"].astype(str)
    zero = pd.Series(0.0, index=t.index)
    agg = {
        "sf_lots": pd.to_numeric(t.get("units_1_detached", zero), errors="coerce"),
        "housing_units": pd.to_numeric(t.get("housing_units", zero), errors="coerce"),
        "residents": pd.to_numeric(t.get("population", zero), errors="coerce"),
    }
    if "transit_units_d07" in t.columns:
        agg["station_homes"] = pd.to_numeric(t["transit_units_d07"], errors="coerce")
    frame = pd.DataFrame({k: v.fillna(0.0) for k, v in agg.items()})
    frame["county"] = t["county"].to_numpy()
    out = frame.groupby("county").sum().reset_index()
    names: dict[str, str] = {}
    counties = tables.get("counties")
    if counties is not None and "name" in counties.columns:
        names = dict(zip(counties["geoid"].astype(str), counties["name"].astype(str), strict=False))
    out["name"] = [names.get(str(c), str(c)) for c in out["county"]]
    return out


# ------------------------------------------------------------------ state floors


def _param_draws(ctx: Any, result: Any, pids: list[str], seed: int, draws: int) -> dict:
    """The run's own draws of some ledger entries (its shared samples), else sampled the same way.

    The engine gives every ledger id its own seeded stream
    (:func:`visionhousing.ledger.sampling.sample`), so drawing an id again with
    the run's seed and number of draws gives exactly the values the run used.
    """
    obj = getattr(result, "draws_obj", None)
    values = dict(getattr(obj, "values", None) or {})
    out = {p: np.asarray(values[p], dtype=float).ravel() for p in pids if p in values}
    missing = [p for p in pids if p not in out]
    if missing:
        from visionhousing.ledger.sampling import sample

        led = getattr(obj, "ledger", None) or ctx.ledger
        out.update(sample(led, n=int(draws), seed=int(seed), ids=missing))
    return out


def state_floor(
    ctx: Any,
    rule: str,
    settings: Mapping[str, Any],
    tables: Mapping[str, pd.DataFrame],
    when: date,
    *,
    result: Any = None,
    law_state: str | None = None,
) -> dict[str, Any] | None:
    """The state statute that answers this reform's question without a local reading, if any.

    Reads the statute objects the engine already uses, never a second copy:
    the operative terms in ``assumptions/law/statutory_rights.yaml``
    (:func:`visionhousing.law.rights.load_rights`), the dated records of the
    state (:func:`visionhousing.law.states.state_records`: its state file and
    ``timeline.yaml``), the in-force test of the law layer
    (:func:`visionhousing.law.timeline.eligibility_status` on the as-of date,
    with the knowledge date :func:`visionhousing.law.inforce.knowledge_date`
    gives, as the engine reads it), and the engine's own
    per-draw values:

    - **ADU** (Massachusetts c. 40A § 3, Vermont § 4412(1)(E)): the engine
      applies the statute through the state's already-legal range
      (``adu.already_legal_share``, from ``already_legal_<st>.yaml``). On the
      lots the statute reaches, the share already allowed is that entry in each
      draw; the rest is "allowed, condition changed" (the statute's right is
      narrower than the benchmark, or practice lags it). A municipality the
      statute excludes (Boston, outside chapter 40A) stays unresolved.
    - **Missing middle** (Vermont § 4412(1)(D)): the engine's dated floor
      (:func:`visionhousing.engine.law_floor.middle_floor_for`). Every reached
      lot already allows a duplex, and up to four homes where water and sewer
      serve, so the reform changes a condition there; the legal increment per
      lot is the reform's top unit count less the floor's (first window year),
      mixed per tract and draw by the engine's served share.

    A state whose statute rights are applied per tract in the no-reform case
    (:mod:`visionhousing.engine.state_rights`: North Carolina's ADU right in covered
    cities) is not read here as a statewide ADU share: that would count every lot of
    the state as reached (``None``). The view says what the engine does there instead,
    from the run itself (:func:`engine_rule`).

    Returns ``None`` when no statute of the state answers ``rule`` on ``when``.
    ``law_state`` reads another state's statutes on this context (tests only).
    """
    from visionhousing.law.inforce import knowledge_date
    from visionhousing.law.rights import load_rights
    from visionhousing.law.states import state_records
    from visionhousing.law.timeline import eligibility_status

    cfg = (settings.get("state_floors") or {}).get(rule)
    if not cfg:
        return None
    code = str(law_state or ctx.state).upper()
    rights = load_rights()
    htype = str(cfg["housing_type"])
    provs = [
        (pid, spec)
        for pid, spec in (rights.get("provisions") or {}).items()
        if str(spec.get("state", "")).upper() == code and spec.get("housing_type") == htype
    ]
    if not provs:
        return None
    if str(cfg.get("kind")) == "adu_share":
        from visionhousing.law.state_rights import application_states

        if code in application_states(rights):
            return None  # applied per tract by the engine (state_rights), not as a share
    records = state_records(code)
    pid, spec = provs[0]
    e = eligibility_status(
        [r for r in records if r.provision_id == pid],
        state=code,
        housing_type=htype,
        on=when,
        as_of=knowledge_date(when),
    )  # the knowledge date the engine reads the floor with (law_floor.middle_floor_for)
    if not e.in_force or e.record_id not in (spec.get("versions") or {}):
        return None
    rec = next(r for r in records if r.record_id == e.record_id)
    seed = int(getattr(result, "seed", settings["read_next"]["seed"]))
    n = int(getattr(result, "draws", settings["read_next"]["draws"]))
    tracts = ctx.tracts
    lots = pd.to_numeric(tracts.get("units_1_detached"), errors="coerce").fillna(0.0)
    lots = lots.to_numpy(dtype=float)
    county = tracts["county"].astype(str).to_numpy()
    out: dict[str, Any] = {
        "provision_id": pid,
        "record": rec,
        "kind": str(cfg["kind"]),
        "words": cfg,
        "tract_lots": lots,
        "tract_county": county,
        "excluded_tract_share": np.zeros(len(tracts)),
        "excluded_names": [],
        "assumption_ids": [],
        "source_ids": sorted({rec.source_id} - {""}),
        "draws": n,
        "seed": seed,
    }
    terms = (spec["versions"][e.record_id] or {}).get("adu") or {}
    if out["kind"] == "adu_share":
        share_pid = str(cfg["share_param"])
        out["share"] = _param_draws(ctx, result, [share_pid], seed, n)[share_pid]
        out["assumption_ids"] = [share_pid]
        sp = _param(ctx, share_pid)  # the statute as the calibration table cites it
        cited = {str(src.id) for src in (getattr(sp, "source", ()) or ()) if getattr(src, "id", "")}
        out["source_ids"] = sorted(set(out["source_ids"]) | cited)
        excluded = [str(m).lower() for m in terms.get("excluded_municipalities") or []]
        app = rights.get("ma_adu_application") or {}
        if "boston" in excluded and app.get("provision") == pid:
            from visionhousing.law.ma_adu import boston_shares

            b = app["boston"]
            shares = boston_shares(
                tracts, tables.get("tract_municipalities"), county=str(b["county"]),
                cousub=str(b["cousub"]),
            )  # fmt: skip
            if shares is None:  # no tract-to-town table: the ledger's share of the county's lots
                fb = str(app["ledger"]["boston_share_without_table"])
                p = _param(ctx, fb)
                frac = float(p.central) if p is not None else 0.0
                shares = np.where(county == str(b["county"]), frac, 0.0)
                out["assumption_ids"].append(fb)
            out["excluded_tract_share"] = np.clip(np.asarray(shares, dtype=float), 0.0, 1.0)
            out["excluded_names"] = ["Boston"]
    elif out["kind"] == "middle_floor":
        from visionhousing.engine.law_floor import middle_floor_for

        fctx = ctx
        if code != str(ctx.state).upper():
            fctx = replace(ctx, state=code)
            fctx.derived.update(getattr(ctx, "derived", {}) or {})
        floor, _notes = middle_floor_for(fctx, ctx.ledger)
        if floor is None:
            return None
        sched = floor.schedule
        m_served = sched.comparator("served")[0]
        m_unserved = sched.comparator("unserved")[0]
        if m_served is None or m_unserved is None:
            return None
        pa, pb = (
            str(sched.service_params[k])
            for k in ("water_share_in_sewer_area", "served_share_no_sewer_record")
        )
        d = _param_draws(ctx, result, [pa, pb], seed, n)
        sewer = np.clip(np.nan_to_num(np.asarray(floor.sewer_share, dtype=float)), 0.0, 1.0)
        out["served"] = np.clip(
            sewer[None, :] * d[pa][:, None] + (1.0 - sewer[None, :]) * d[pb][:, None], 0.0, 1.0
        )  # (draws, tracts)
        out["floor_units"] = {"served": int(m_served), "unserved": int(m_unserved)}
        out["assumption_ids"] = [pa, pb]
        out["source_ids"] = sorted(set(out["source_ids"]) | set(floor.source_ids))
    else:
        raise ValueError(f"state_floors.{rule}.kind must be adu_share or middle_floor")
    return out


def _floor_county(
    floor: Mapping[str, Any], county: str, unresolved: float, full_gain: float, proposed: float
) -> dict[str, Any]:
    """How the state floor splits one county's unresolved weight, per draw.

    ``reached`` lots (unresolved less the excluded municipality's lots) move out
    of "unresolved". ADU: ``already`` = reached x the drawn already-legal share,
    ``changed`` = the rest. Missing middle: every reached lot is "changed". The
    legal increment on reached lots replaces the unresolved high end
    (``capacity`` per draw).
    """
    mask = floor["tract_county"] == county
    lots = floor["tract_lots"][mask]
    total = float(lots.sum())
    excluded = float((lots * floor["excluded_tract_share"][mask]).sum())
    reached = max(0.0, float(unresolved) - min(float(unresolved), excluded))
    n = int(floor["draws"])
    zero = np.zeros(n)
    if reached <= 0 or total <= 0:
        return {"reached": 0.0, "already": zero, "changed": zero, "capacity": zero}
    if floor["kind"] == "adu_share":
        s = np.clip(np.asarray(floor["share"], dtype=float), 0.0, 1.0)
        already, changed = reached * s, reached * (1.0 - s)
        capacity = changed * float(proposed or 0.0)
    else:
        served = floor["served"][:, mask]  # (draws, tracts in county)
        top = float(proposed or 0.0)
        g_s = max(0.0, top - floor["floor_units"]["served"])
        g_u = max(0.0, top - floor["floor_units"]["unserved"])
        per_lot = (served * lots[None, :]).sum(axis=1) * g_s + ((1.0 - served) * lots[None, :]).sum(
            axis=1
        ) * g_u
        capacity = per_lot * (reached / total)
        already, changed = zero, np.full(n, reached)
    return {"reached": reached, "already": already, "changed": changed, "capacity": capacity}


def _share_num(arr: Any, unit: str, formula: str, sources: Any, assumptions: Any = ()) -> Any:
    """A class count or share: one value when it is the same in every draw, else P10/P50/P90."""
    a = np.atleast_1d(np.asarray(arr, dtype=float))
    if a.size == 1 or np.allclose(a, a.flat[0]):
        return _num(float(a.flat[0]), unit, formula, sources, assumptions)
    return _draw_num(a, unit, formula, sources, assumptions)


def _resolved_class(share: float, inside: float, bins: list[float]) -> str:
    """Map bin of the share resolved: ``resolved_0`` (nothing answered) up to the top bin."""
    if inside <= 0:
        return OUTSIDE
    if share <= 0:
        return "resolved_0"
    return f"resolved_{1 + sum(1 for b in bins if share >= float(b))}"


def _with_readings(
    ctx: Any, rule: str, tables: Mapping[str, pd.DataFrame], hooks: Any, when: date
) -> dict[str, Any]:
    """Per county, the already-legal ADU share if the engine used readings under the bar.

    The law layer's own formula (:func:`visionhousing.law.hooks.county_adu_legal_share`)
    with the coverage bar set to zero: ``(residents read as legal + unread
    residents x s) / residents`` for the statewide ``s`` at its low, central
    and high values. It shows what the bar holds back; the engine does not use it.
    """
    rules, munis = tables.get("muni_zoning_rules"), tables.get("municipal_planning")
    p = _param(ctx, "adu.already_legal_share")
    if rule != "adu_category" or rules is None or munis is None or rules.empty or p is None:
        return {}
    from visionhousing.law.hooks import county_adu_legal_share, load_hooks

    h = {**(hooks or load_hooks()), "min_coverage": 0.0}
    sw = (float(p.low), float(p.central), float(p.high))
    t = county_adu_legal_share(rules, munis, sw, h, as_of=when)
    return {str(r.county): (float(r.low), float(r.central), float(r.high)) for r in t.itertuples()}


def build_payload(
    ctx: Any,
    key: str,
    tables: Mapping[str, pd.DataFrame],
    result: Any = None,
    *,
    settings: dict[str, Any] | None = None,
    hooks: dict[str, Any] | None = None,
    as_of: date | str | None = None,
    view: str = "default",
    law_state: str | None = None,
) -> dict[str, Any]:
    """The "what this law changes" payload of one reform for a loaded state.

    Args:
        ctx: The state context (tracts, ledger, local law, scenarios).
        key: Reform or bill key (a key of ``reforms`` in the settings).
        tables: :func:`read_tables` of the state's pack (any may be missing:
            then every county is unresolved, counted from the tract table).
        result: The engine run of the reform alone (for the units authorized);
            ``None`` leaves those values empty.
        settings: ``assumptions/law_changes.yaml`` (read when not given).
        hooks: ``assumptions/law/hooks.yaml`` (the law layer's default when not given).
        as_of: The run's as-of date (default: ``assumptions/outcome.yaml``).
        view: One of :data:`VIEWS`; anything but ``default`` adds the district
            view (:func:`district_view`) and a ``view`` block.
        law_state: Read another state's statutes (:func:`state_floor`; tests only).

    Where a state statute answers the question (:func:`state_floor`), the lots
    it reaches leave "unresolved"; a class share that rests on a drawn ledger
    entry is given as P10 / P50 / P90 of its draws (``value`` is the P50).
    Each county also carries ``resolved`` (the share of its denominator with an
    answer, and the map bin it is shaded in).

    Raises:
        KeyError: ``key`` is not in the settings.
        ValueError: ``view`` is not one of :data:`VIEWS`.
    """
    from visionhousing.law.inforce import resolve_as_of

    if view not in VIEWS:
        raise ValueError(f"law-changes view must be one of {VIEWS}, got {view!r}")

    settings = settings or load_settings()
    spec = settings["reforms"][key]
    when = resolve_as_of(as_of)
    order = list(settings.get("answer_tie_order") or CLASSES)
    den_id = str(spec["denominator"])
    den = dict(settings["denominators"][den_id])
    rule = str(spec["rule"])
    cap_pid = spec.get("capacity_param")
    cap_param = _param(ctx, cap_pid) if cap_pid else None
    proposed = float(cap_param.central) if cap_param is not None else None
    fallback_ids = list(spec.get("fallback_params") or [])
    cond_ids = list(spec.get("condition_params") or [])
    law_ids = fallback_ids + cond_ids + ([cap_pid] if cap_pid else [])
    fallback_words = _fallback_text(ctx, fallback_ids)
    bill = _bill_row(tables, spec.get("bill"))
    outside_mpc: set[str] = set()
    if bill:
        try:
            from visionhousing.law.state import load_provisions

            prov = load_provisions()
            if str(prov.get("state", "")).upper() == str(ctx.state).upper():
                outside_mpc = {str(g) for g in prov.get("outside_mpc", [])}
        except (OSError, ValueError, KeyError):
            outside_mpc = set()
    counties = _county_frame(ctx, tables)
    munis = _munis(tables)
    den = pack_denominator(ctx, den, municipal=munis is not None)
    # Transit density counts homes near a stop per county; its municipal rows are
    # listed with their residents.
    weight_col = "sf_lots" if den_id == "sf_lots" else "residents"
    muni_den = (
        den
        if den_id != "station_homes"
        else pack_denominator(
            ctx, dict(settings["denominators"]["residents"]), municipal=munis is not None
        )
    )
    den_sources = list(den.get("source_ids") or [])
    if den_id == "station_homes" and "station_homes" not in counties.columns:
        den["label"] = "homes (this pack has no transit catchment)"
        den["meaning"] = (
            "Housing units; the pack has no transit catchment column, so every home counts."
        )
        counties["station_homes"] = counties["housing_units"]

    classified = None
    if munis is not None and weight_col is not None:
        classified = classify_munis(
            munis,
            spec,
            proposed=proposed,
            bill=bill,
            outside_mpc=outside_mpc,
            as_of=when,
            hooks=hooks,
        )
        classified["weight"] = pd.to_numeric(classified[weight_col], errors="coerce").fillna(0.0)
    split, view_block = classified, None
    if view != "default":
        split, view_block = district_view(
            classified, tables, rule=rule, proposed=proposed, view=view, weight_col=weight_col,
            den=den,
        )  # fmt: skip
    coverage = county_answer_coverage(
        tables.get("muni_zoning_rules"), tables.get("municipal_planning"), rule, hooks, when
    )
    stage = dict(spec.get("stages") or {})
    floor = (
        state_floor(ctx, rule, settings, tables, when, result=result, law_state=law_state)
        if den_id == "sf_lots" and proposed is not None
        else None
    )
    # A state right the engine applies where it reaches (no statewide share to split here).
    state_rule = engine_rule(ctx, key, result) if floor is None else None
    floor_words = dict((floor or {}).get("words") or {})
    floor_ids = list((floor or {}).get("assumption_ids") or [])
    floor_src = list((floor or {}).get("source_ids") or [])
    n_floor = int(floor["draws"]) if floor else 1
    bins = [float(b) for b in (settings.get("resolved") or {}).get("bins") or [0.25, 0.5, 0.75]]
    below_bar = _with_readings(ctx, rule, tables, hooks, when)
    units_by_county: dict[str, Any] = {}
    draws_by_county: dict[str, np.ndarray] = {}
    state_units = None
    if result is not None and key in getattr(result, "reforms", {}):
        outcome = result.reforms[key]
        units_by_county = {str(c): r for c, r in outcome.counties.items()}
        state_units = _record(outcome.added)
        cd = getattr(outcome, "county_draws", None)
        if cd is not None:
            cd = np.asarray(cd, dtype=float)
            draws_by_county = {str(c): cd[i] for i, c in enumerate(outcome.counties)}

    rows = []
    totals: dict[str, Any] = {k: np.zeros(n_floor) for k in (*CLASSES, OUTSIDE)}
    cap_lo_total = cap_hi_total = 0.0
    cap_floor_total = np.zeros(n_floor)
    floor_reached_total = 0.0
    unres_draws: np.ndarray | None = None
    all_draws: np.ndarray | None = None
    for c in counties.itertuples(index=False):
        county = str(c.county)
        parts = dict.fromkeys((*CLASSES, OUTSIDE), 0.0)
        mrows: list[dict[str, Any]] = []
        cap_lo = cap_hi = 0.0
        g = classified[classified["county"] == county] if classified is not None else None
        if g is not None and len(g) and den_id != "station_homes":
            gs = split[split["county"] == county]  # the classified rows unless a district view
            for cls in (*CLASSES, OUTSIDE):
                parts[cls] = float(gs.loc[gs["answer"] == cls, "weight"].sum())
            cap_lo = float((gs["weight"] * gs["cap_low"]).sum())
            cap_hi = float((gs["weight"] * gs["cap_high"]).sum())
            for r in g[g["method"].fillna("unread").astype(str) != "unread"].to_dict("records"):
                mrows.append(_muni_row(r, rule, stage, muni_den, when))
        else:
            base = float(getattr(c, den_id if den_id in counties.columns else "sf_lots"))
            if den_id == "station_homes":
                parts["unresolved"] = base
                parts[OUTSIDE] = max(0.0, float(c.housing_units) - base)
                if g is not None:
                    for r in g[g["method"].fillna("unread").astype(str) != "unread"].to_dict(
                        "records"
                    ):
                        mrows.append(_muni_row(r, rule, stage, muni_den, when))
            else:
                parts["unresolved"] = base
                cap_hi = base * _full_gain(rule, proposed)
        # Per-draw class weights: constant unless a state floor splits the county by a draw.
        pdraws = {k: np.full(n_floor, float(v)) for k, v in parts.items()}
        cap_draws = np.zeros(n_floor)
        reached = 0.0
        if floor is not None and parts["unresolved"] > 0:
            fc = _floor_county(
                floor, county, parts["unresolved"], _full_gain(rule, proposed), float(proposed)
            )
            reached = fc["reached"]
            if reached > 0:
                pdraws["unresolved"] = pdraws["unresolved"] - reached
                pdraws["already_allowed"] = pdraws["already_allowed"] + fc["already"]
                pdraws["changed_condition"] = pdraws["changed_condition"] + fc["changed"]
                cap_hi -= reached * _full_gain(rule, proposed)
                cap_draws = fc["capacity"]
        floor_reached_total += reached
        inside = sum(parts[k] for k in CLASSES)
        sdraws = {k: (pdraws[k] / inside if inside > 0 else np.zeros(n_floor)) for k in CLASSES}
        shares = {k: float(np.median(v)) for k, v in sdraws.items()}
        answer = _answer(shares, order) if inside > 0 else OUTSIDE
        for k in pdraws:
            totals[k] = totals[k] + pdraws[k]
        cap_lo_total += cap_lo
        cap_hi_total += cap_hi
        cap_floor_total = cap_floor_total + cap_draws
        if reached > 0:
            cap_lo += float(np.percentile(cap_draws, 10))
            cap_hi += float(np.percentile(cap_draws, 90))
        unit_rec = units_by_county.get(county)
        cdraws = draws_by_county.get(county)
        if cdraws is not None:
            all_draws = cdraws.copy() if all_draws is None else all_draws + cdraws
            part = cdraws * shares["unresolved"]
            unres_draws = part if unres_draws is None else unres_draws + part
        share_sources = [*den_sources, LAW_SOURCE] if classified is not None else den_sources
        if reached > 0:
            share_sources = [*share_sources, *floor_src]
        cls_ids = floor_ids if reached > 0 else []
        resolved = 1.0 - shares["unresolved"] if inside > 0 else 0.0
        rows.append(
            {
                "fips": county,
                "name": str(c.name),
                "answer": answer,
                "denominator": _num(
                    inside,
                    den["unit"],
                    f"{den['label']} inside the reform's reach, "
                    "summed over the county's municipalities",
                    share_sources,
                ),
                "outside": _num(
                    parts[OUTSIDE],
                    den["unit"],
                    f"{den['label']} the reform does not reach",
                    share_sources,
                ),
                "classes": {
                    k: {
                        "count": _share_num(
                            pdraws[k],
                            den["unit"],
                            f"{den['label']} whose answer is '{k}'",
                            share_sources,
                            cls_ids,
                        ),
                        "share": None
                        if inside <= 0
                        else _share_num(
                            sdraws[k],
                            "share",
                            f"{den['label']} answered '{k}' / {den['label']} inside the "
                            "reform's reach",
                            share_sources,
                            cls_ids,
                        ),
                    }
                    for k in CLASSES
                },
                "resolved": {
                    "share": _num(
                        resolved if inside > 0 else None,
                        "share",
                        f"1 - the share of {den['label']} answered 'unresolved' (a verified "
                        "local reading in force, or a state statute in force, answers the rest)",
                        share_sources,
                    ),
                    "class": _resolved_class(resolved, inside, bins),
                    "by_state_law": _num(
                        reached / inside if inside > 0 and reached > 0 else None,
                        "share",
                        f"{den['label']} the state statute answers / {den['label']} inside the "
                        "reform's reach",
                        share_sources,
                        cls_ids,
                    ),
                },
                "observed": _observed(
                    shares,
                    inside,
                    fallback_words,
                    fallback_ids,
                    floor=floor_words if reached > 0 else None,
                    floor_share=reached / inside if inside > 0 else 0.0,
                    floor_ids=floor_ids,
                    state_rule=state_rule,
                ),
                "engine": _engine_use(
                    ctx,
                    spec,
                    county,
                    coverage,
                    floor=floor if reached > 0 else None,
                    below_bar=below_bar.get(county),
                    state_rule=state_rule,
                ),
                "stage": {
                    k: (floor_words.get("stages") or {}).get(k) or stage.get(k, "")
                    if reached > 0
                    else stage.get(k, "")
                    for k in CLASSES
                },
                "capacity": None
                if proposed is None
                else _range(
                    cap_lo,
                    cap_hi,
                    "units",
                    "low: lots with a known gain x added units per lot; high: plus every "
                    "unresolved lot "
                    f"at the reform's full gain ({cap_pid} = "
                    f"{show(float(proposed), cap_param.unit, TABLE_SIG)}"
                    f"{', less the one home already there' if rule == 'max_units' else ''})"
                    + (
                        "; lots the state statute reaches: P10 (low) and P90 (high) of the "
                        "drawn legal increment, " + str(floor_words.get("capacity_words", ""))
                        if reached > 0
                        else ""
                    ),
                    share_sources,
                    [cap_pid, *cls_ids],
                ),
                "units": None if unit_rec is None else _record(unit_rec),
                "municipalities": mrows,
            }
        )

    inside_total = float(np.median(sum(totals[k] for k in CLASSES)))
    state_sources = [*den_sources, LAW_SOURCE] if classified is not None else den_sources
    st_ids: list[str] = []
    if floor_reached_total > 0:
        state_sources = [*state_sources, *floor_src]
        st_ids = floor_ids
    state_classes = {
        k: {
            "count": _share_num(
                totals[k],
                den["unit"],
                f"{den['label']} answered '{k}', summed over counties in each draw",
                state_sources,
                st_ids,
            ),
            "share": None
            if inside_total <= 0
            else _share_num(
                totals[k] / inside_total,
                "share",
                f"{den['label']} answered '{k}' / {den['label']} "
                "inside the reform's reach, statewide, in each draw",
                state_sources,
                st_ids,
            ),
        }
        for k in CLASSES
    }
    unres_state = float(np.median(totals["unresolved"])) / inside_total if inside_total > 0 else 0.0
    if floor_reached_total > 0 and proposed is not None:
        cap_lo_total += float(np.percentile(cap_floor_total, 10))
        cap_hi_total += float(np.percentile(cap_floor_total, 90))
    unresolved_result = None
    if all_draws is not None and unres_draws is not None:
        ok = all_draws > 0
        if ok.any():
            unresolved_result = _draw_num(
                unres_draws[ok] / all_draws[ok],
                "share",
                "(the sum over counties of county added homes x the county's unresolved share "
                f"of {den['label']}) / statewide added homes, in each draw with added homes",
                [*state_sources, *(state_units or {}).get("source_ids", [])],
                (state_units or {}).get("assumption_ids", []),
            )
    words = {c["id"]: c for c in settings["classes"]}
    scen = getattr(ctx, "scenarios", {}).get(key)
    out = {
        "state": ctx.state,
        "reform": key,
        "title": getattr(scen, "title", key) if scen is not None else key,
        "as_of": when.isoformat(),
        "rule": rule,
        "classes": [
            {"id": k, "word": words[k]["word"], "meaning": words[k]["meaning"]} for k in CLASSES
        ],
        "outside_class": dict(settings["outside"]),
        "denominator": {"id": den_id, **den},
        "provision": _provision_block(
            ctx, key, spec, tables, floor=floor if floor_reached_total > 0 else None
        ),
        "fallback": {"text": fallback_words, "assumption_ids": fallback_ids},
        "statewide": {
            "denominator": _num(
                inside_total,
                den["unit"],
                f"{den['label']} inside the reform's reach, statewide",
                state_sources,
            ),
            "outside": _num(
                float(np.median(totals[OUTSIDE])),
                den["unit"],
                f"{den['label']} the reform does not reach, statewide",
                state_sources,
            ),
            "classes": state_classes,
            "unresolved_share": state_classes["unresolved"]["share"],
            "resolved_share": _num(
                1.0 - unres_state if inside_total > 0 else None,
                "share",
                f"1 - the statewide share of {den['label']} answered 'unresolved'",
                state_sources,
            ),
            "state_law_share": _num(
                floor_reached_total / inside_total
                if inside_total > 0 and floor_reached_total > 0
                else None,
                "share",
                f"{den['label']} the state statute answers / {den['label']} inside the "
                "reform's reach, statewide",
                state_sources,
                st_ids,
            ),
            "rules_read": _rules_read(ctx, den_id),
            "unresolved_result_share": unresolved_result,
            "capacity": None
            if proposed is None
            else _range(
                cap_lo_total,
                cap_hi_total,
                "units",
                "sum of the counties' legal additional capacity (low and high ends)"
                + (
                    "; on lots the state statute reaches, P10 (low) and P90 (high) of the "
                    "statewide legal increment summed over counties in each draw"
                    if floor_reached_total > 0
                    else ""
                ),
                state_sources,
                [cap_pid, *st_ids],
            ),
            # The settings' own sentence for a reform with no capacity per lot (parking and
            # fees relax a cost; transit density adds floor area, not homes per lot).
            "capacity_note": None
            if proposed is not None
            else (" ".join(str(spec.get("capacity_note") or "").split()) or None),
            "units": state_units,
        },
        "readings": {
            "municipal_rows": int(sum(len(r["municipalities"]) for r in rows)),
            "source_id": LAW_SOURCE if classified is not None else None,
            "note": _readings_note(
                classified is not None, floor if floor_reached_total else None, state_rule
            ),
        },
        "state_law": _floor_block(floor) if floor_reached_total > 0 else None,
        "engine_rule": state_rule,
        "resolved_classes": _resolved_words(settings, bins),
        "law_assumption_ids": law_ids,
        "counties": rows,
    }
    if view_block is not None:
        out["view"] = view_block
    return out


def district_view(
    classified: pd.DataFrame | None,
    tables: Mapping[str, pd.DataFrame],
    *,
    rule: str,
    proposed: float | None,
    view: str,
    weight_col: str,
    den: Mapping[str, Any],
) -> tuple[pd.DataFrame | None, dict[str, Any]]:
    """Replace each sample municipality's answer by its zoning-district mix.

    For a municipality of the pack's ``rule_area_weights`` sample, its row
    (weight ``w``) becomes one row per district class ``k`` with weight
    ``w x share_k``, ``share_k`` its lots (homes, for a residents
    denominator) in class ``k`` over all its lots, from the window's zone rows
    (:func:`visionhousing.engine.zone_scope.jurisdiction_mix`). A class that
    rests on a row the view does not count is unresolved. Capacity per lot:
    known by right and conditions relaxed 0; newly eligible and discretionary
    the reform's full gain; unresolved 0 to the full gain. Places outside the
    bill stay outside; every other municipality keeps its own answer.

    Returns the rows the shares and capacity are counted from, and the
    payload's ``view`` block (which municipalities moved, from which answer, to
    which mix).
    """
    from visionhousing.engine import zone_scope as zs

    settings = zs.load_settings()
    lc = settings["law_changes"]
    review = list(settings["views"][lc["views"][view]]["review_states"])
    words = str(settings["views"][lc["views"][view]]["words"])
    bench = (lc.get("benchmarks") or {}).get(rule)
    raw = tables.get(DISTRICT_TABLE)
    block: dict[str, Any] = {
        "id": view,
        "words": f"Zoning-district view ({words})",
        "table": DISTRICT_TABLE,
        "benchmark": bench,
        "municipalities": [],
        "note": None,
    }
    if classified is None or bench is None or raw is None or raw.empty:
        block["note"] = (
            "No district answers for this reform or pack: every municipality keeps its own answer."
        )
        return classified, block
    table = zs.typed_table(raw)
    mix = zs.jurisdiction_mix(table, str(bench), review, weight=str(lc["weights"][weight_col]))
    full = _full_gain(rule, proposed)
    gain = {
        "known_by_right": (0.0, 0.0),
        "conditions_relaxed": (0.0, 0.0),
        "newly_eligible": (full, full),
        "discretionary": (full, full),
        "unresolved": (0.0, full),
    }
    sources = [*list(den.get("source_ids") or []), LAW_SOURCE, *settings.get("source_ids", [])]
    sample = set(mix["jurisdiction"].astype(str))
    keep, add = [], []
    for row in classified.to_dict("records"):
        gid = str(row["geoid"])
        if gid not in sample or row["answer"] == OUTSIDE:
            keep.append(row)
            continue
        m = mix[mix["jurisdiction"] == gid]
        own = float(row.get("weight") or 0.0)
        parts = []
        for r in m.itertuples(index=False):
            lo, hi = gain[str(r.opportunity_class)]
            add.append(
                {
                    **row,
                    "answer": r.answer,
                    "weight": own * float(r.share),
                    "cap_low": lo,
                    "cap_high": hi,
                    "why": f"District view: {r.why}",
                }
            )
            parts.append(
                {
                    "class": str(r.opportunity_class),
                    "answer": str(r.answer),
                    "share": _num(
                        float(r.share),
                        "share",
                        f"{lc['weights'][weight_col]} of the municipality's zone rows in class "
                        f"'{r.opportunity_class}' / all its zone rows ({DISTRICT_TABLE}, window "
                        "2027-2031)",
                        sources,
                    ),
                    "why": str(r.why),
                }
            )
        block["municipalities"].append(
            {
                "geoid": gid,
                "name": _text(row.get("name")),
                "municipal_answer": row["answer"],
                "denominator": _num(
                    own, den["unit"], f"{den['label']} of this municipality", sources
                ),
                "districts": parts,
            }
        )
    out = pd.DataFrame([*keep, *add], columns=classified.columns)
    return out, block


def _observed(
    shares: Mapping[str, float],
    inside: float,
    fallback: str,
    ids: list[str],
    *,
    floor: Mapping[str, Any] | None = None,
    floor_share: float = 0.0,
    floor_ids: list[str] | None = None,
    state_rule: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Observed (read) share versus fallback, in words.

    With a state statute (``floor``, its settings words) the statute's part is
    named: "answered by state law" is not a local reading, and the split it
    rests on is the engine's ledger range. With a state right the engine applies
    where it reaches (``state_rule``) the unread part is said to use it, not the
    statewide range alone.
    """
    unres = shares.get("unresolved", 0.0)
    read = 1.0 - unres if inside > 0 else 0.0
    if state_rule is not None and unres > 1e-9 and (floor is None or floor_share <= 0):
        pct = show(read, "share", TABLE_SIG)
        lead = (
            "No verified local reading in force."
            if read <= 0
            else f"Verified local readings answer for {pct} of the denominator."
        )
        return {
            "kind": "state_law_engine",
            "read_share": _num(
                read, "share", "1 - the county's unresolved share", [LAW_SOURCE], []
            ),
            "text": f"{lead} {state_rule['text']}",
            "assumption_ids": sorted(set(ids) | set(state_rule.get("assumption_ids") or [])),
        }
    if floor is not None and floor_share > 0:
        local = max(0.0, read - floor_share)
        parts = [
            f"State law answers for {show(floor_share, 'share', TABLE_SIG)} of the denominator: "
            + " ".join(str(floor.get("observed_words", "")).split())
        ]
        if local > 1e-9:
            parts.append(f"Local readings answer for {show(local, 'share', TABLE_SIG)}.")
        if unres > 1e-9:
            parts.append(
                f"The rest ({show(unres, 'share', TABLE_SIG)}) is unresolved and uses "
                f"{fallback or 'the statewide range'}."
            )
        return {
            "kind": "state_law",
            "read_share": _num(
                read, "share", "1 - the county's unresolved share", [LAW_SOURCE], []
            ),
            "text": " ".join(parts),
            "assumption_ids": sorted(set(ids) | set(floor_ids or [])),
        }
    kind = "observed" if unres <= 0 and inside > 0 else ("fallback" if read <= 0 else "mixed")
    pct = show(read, "share", TABLE_SIG)
    text = {
        "observed": (
            f"Observed: every part of the denominator has a verified reading in force ({pct})."
        ),
        "fallback": (
            "Fallback: no verified reading in force; the engine uses "
            f"{fallback or 'its statewide range'}."
        ),
        "mixed": (
            f"Observed for {pct} of the denominator; the rest uses the fallback: "
            f"{fallback or 'the statewide range'}."
        ),
    }[kind]
    return {
        "kind": kind,
        "read_share": _num(read, "share", "1 - the county's unresolved share", [LAW_SOURCE], []),
        "text": text,
        "assumption_ids": ids if kind != "observed" else [],
    }


def _muni_row(
    r: Mapping[str, Any], rule: str, stage: Mapping[str, str], den: Mapping[str, Any], when: date
) -> dict[str, Any]:
    """One municipality with a law row: its answer, the rule read, its section and dates."""
    quote = _text(r.get("evidence_quote"))
    return {
        "geoid": str(r["geoid"]),
        "name": _text(r.get("name")),
        "answer": r["answer"],
        "why": r["why"],
        "rule_text": r["rule_text"],
        "section": _text(r.get("section_cite")) or None,
        "document": _text(r.get("doc_id")) or None,
        "status": _text(r.get("status")),
        "method": _text(r.get("method")),
        "in_force": bool(r.get("read")),
        "dates": {
            "effective_date": _text(r.get("effective_date")) or None,
            "adopted_on": _text(r.get("adopted_on")) or None,
            "in_force_by": _text(r.get("in_force_by")) or None,
            "reviewed_on": _text(r.get("reviewed_on")) or None,
            "as_of": when.isoformat(),
        },
        "denominator": _num(
            float(r.get("weight") or 0.0),
            den["unit"],
            f"{den['label']} of this municipality",
            list(den.get("source_ids") or []),
        ),
        "stage": stage.get(r["answer"], ""),
        "quote": quote[:300] or None,
    }


# ------------------------------------------------------------------ read next


def _treat(
    rules: pd.DataFrame, geoids: set[str], fields: Mapping[str, Any], effective: str
) -> pd.DataFrame:
    """A copy of the rules with the unit's rows set to one bounding reading."""
    out = rules.copy()
    hit = out["geoid"].astype(str).isin(geoids)
    for col, val in {**fields, "status": "verified", "method": "hand", "effective_date": effective,
                     "adopted_on": "", "in_force_by": "", "unlisted_uses": ""}.items():  # fmt: skip
        if col not in out.columns:
            out[col] = ""
        out[col] = out[col].astype(object)
        out.loc[hit, col] = val
    return out


def _unit_geoids(unit: str, munis: pd.DataFrame, read_geoids: set[str]) -> set[str]:
    m = munis.copy()
    m["geoid"] = m["county"].astype(str).str.zfill(5) + m["cousub"].astype(str).str.zfill(5)
    if unit.startswith("county:"):
        c = unit.split(":", 1)[1]
        hit = m[(m["geoid"].str[:5] == c) & (m["zoning_regime"].astype(str) == "county")]
        return set(hit["geoid"]) - read_geoids
    return {unit}


def _run_dict(result: Any, key: str) -> dict[str, Any] | None:
    """The shape :func:`visionhousing.law.priorities.adu_yield_ratio` reads, from a run."""
    if result is None or key not in getattr(result, "reforms", {}):
        return None
    o = result.reforms[key]
    return {
        "reform_results": {
            "adu": {
                "added": {"p50": float(o.added.p50)},
                "counties": {str(c): {"p50": float(r.p50)} for c, r in o.counties.items()},
            }
        }
    }


def read_next(
    ctx: Any,
    key: str,
    tables: Mapping[str, pd.DataFrame],
    run_fn: Callable[[Any, str], Any],
    *,
    settings: dict[str, Any] | None = None,
    hooks: dict[str, Any] | None = None,
    as_of: date | str | None = None,
    top: int | None = None,
) -> dict[str, Any]:
    """Bounding runs for the top unread review units (see the module summary).

    Args:
        ctx: The state context.
        key: The reform shown.
        tables: :func:`read_tables` of the pack.
        run_fn: ``run_fn(context, reform_key)`` returns the engine result of that
            reform alone on that context (same seed and draws every call).
        settings: ``assumptions/law_changes.yaml`` (read when not given).
        hooks: ``assumptions/law/hooks.yaml`` (read when not given).
        as_of: The run's as-of date (default: ``assumptions/outcome.yaml``).
        top: How many units (default ``read_next.top``).
    """
    from visionhousing.law.hooks import load_hooks, local_law_for_engine
    from visionhousing.law.inforce import read_flags, resolve_as_of
    from visionhousing.law.priorities import review_priorities

    settings = settings or load_settings()
    spec = settings["reforms"][key]
    rn = settings["read_next"]
    when = resolve_as_of(as_of)
    hooks = hooks or load_hooks()
    rule = str(spec["rule"])
    other = (rn.get("other_option") or {}).get(key)
    options = [key] + ([other] if other else [])
    bounded = rule in (rn.get("treatments") or {})
    rules, munis = tables.get("muni_zoning_rules"), tables.get("municipal_planning")
    head = {
        "state": ctx.state,
        "reform": key,
        "options": options,
        "decision_unit": "statewide added homes, middle estimate (P50 of the draws)",
        "seed": int(rn.get("seed", 0)),
        "draws": int(rn.get("draws", 2000)),
        "as_of": when.isoformat(),
        "bounded": bounded,
        "units": [],
    }
    if rules is None or munis is None or rules.empty:
        return {
            **head,
            "note": (
                "This state's pack has no municipal law table, so there is nothing to rank yet."
            ),
        }
    current = {o: run_fn(ctx, o) for o in options}
    now = {o: _record(current[o].reforms[o].added) for o in options}
    now_draws = {o: _state_draws(current[o].reforms[o]) for o in options}
    head["current"] = now
    adu_like = key if rule == "adu_category" else None
    ranked = review_priorities(
        rules,
        munis,
        counties=tables.get("counties"),
        typology_tract=tables.get("typology_tract"),
        tract_munis=tables.get("tract_municipalities"),
        adu_run=_run_dict(current[adu_like], adu_like) if adu_like else None,
        hooks=hooks,
        as_of=when,
    )
    ranked = ranked[ranked["score"] > 0].head(int(top or rn.get("top", 5)))
    read, _ = read_flags(rules.reset_index(drop=True), when, hooks)
    read_geoids = set(rules["geoid"].astype(str)[read.to_numpy()])
    if not bounded:
        head["note"] = (
            "The engine takes no local reading for this reform yet, so a reading changes no "
            "number; the list shows the review order and effort only."
        )
    uses_law = {
        k for k, v in settings["reforms"].items() if v["rule"] in (rn.get("treatments") or {})
    }
    pref_now = max(options, key=lambda o: now[o]["p50"])
    labels = rn.get("labels") or {}
    head["preferred_now"] = pref_now
    head["labels"] = {o: str(labels.get(o, o)) for o in options}
    for row in ranked.to_dict("records"):
        unit = str(row["unit_id"])
        item: dict[str, Any] = {
            "rank": int(row["rank"]),
            "unit_id": unit,
            "names": row["names"],
            "county": row["county"],
            "county_name": row["county_name"],
            "municipalities": int(row["municipalities"]),
            "unknown_lots": _num(
                float(row["unknown_lots"]),
                "lots",
                "single-family lots in the unit whose rule is not read",
                ["acs5_api", "census_baf_2020_mcd"],
            ),
            "score": _num(
                float(row["score"]),
                "",
                "unknown lots x sensitivity x representativeness / effort (law.priorities)",
                [LAW_SOURCE],
                [],
            ),
            "effort": {
                "value": row["effort"],
                "basis": str(row["effort_basis"]).replace("_", " "),
                "text": (
                    f"Effort {show(float(row['effort']), '', TABLE_SIG)} "
                    f"({str(row['effort_basis']).replace('_', ' ')}; 1 = "
                    "one own-site PDF with a text layer)."
                ),
            },
            "source_url": row.get("source_url") or None,
            "note": row.get("note") or None,
        }
        if bounded:
            geoids = _unit_geoids(unit, munis, read_geoids)
            bounds: dict[str, Any] = {}
            for side in ("permissive", "restrictive"):
                fields = rn["treatments"][rule][side]
                treated = _treat(rules, geoids, fields, str(rn["treated_effective_date"]))
                law = local_law_for_engine(treated, munis, hooks, as_of=when)
                ctx2 = replace(ctx, local_law=law)
                vals = {}
                side_draws = None
                for o in options:
                    if o in uses_law:
                        out_o = run_fn(ctx2, o).reforms[o]
                        vals[o] = _record(out_o.added)
                        if o == key:
                            side_draws = _state_draws(out_o)
                    else:
                        vals[o] = now[o]
                        if o == key:
                            side_draws = now_draws[o]
                share = county_answer_coverage(treated, munis, rule, hooks, when).get(
                    str(row["county"]), 0.0
                )
                used = law is not None and str(row["county"]) in (
                    law.adu_coefficients() if rule == "adu_category" else law.parking_factors()
                )
                base_draws = now_draws[key]
                if side_draws is None or base_draws is None or side_draws.shape != base_draws.shape:
                    raise ValueError("read-next needs the per-draw statewide results of both runs")
                pref = max(options, key=lambda o, v=vals: v[o]["p50"])
                bounds[side] = {
                    "added": vals,
                    "change": _draw_num(
                        side_draws - base_draws,
                        "units",
                        f"statewide added homes with the unit read as {side} - statewide added "
                        "homes with today's readings, in the same draw (same seed and draws)",
                        vals[key]["source_ids"] + [LAW_SOURCE],
                        vals[key]["assumption_ids"],
                    ),
                    "preferred": pref,
                    "county_coverage": _num(
                        share,
                        "share",
                        f"{_coverage_words(rule)} / county residents, after this reading",
                        [LAW_SOURCE, "census_subcounty_pop"],
                    ),
                    "engine_uses_county": bool(used),
                }
            item["bounds"] = bounds
            switch = any(b["preferred"] != pref_now for b in bounds.values())
            item["switch"] = switch
            lo = min(b["change"]["value"] for b in bounds.values())
            hi = max(b["change"]["value"] for b in bounds.values())
            item["impact"] = _range(
                lo,
                hi,
                "units",
                "the lower and the higher of the two bounds' changes in statewide added homes "
                "(each the P50 of its per-draw change)",
                [LAW_SOURCE],
                [],
            )
            label = {o: str(labels.get(o, o)) for o in options}
            if switch:
                item["switch_text"] = (
                    "Reading this ordinance could switch the preferred option: "
                    + "; ".join(
                        f"read as {s}, {label[b['preferred']]} adds more" for s, b in bounds.items()
                    )
                    + "."
                )
            elif not any(b["engine_uses_county"] for b in bounds.values()):
                item["switch_text"] = (
                    "No change and no switch: even after this reading, the readings the engine "
                    "can use in this county stay below the coverage bar, so it keeps the "
                    "statewide range there."
                )
            else:
                item["switch_text"] = (
                    f"No switch: {label[pref_now]} adds more homes under both readings."
                )
        head["units"].append(item)
    return head


# ------------------------------------------------------------------ "this rule changed here"

CORRECTIONS_PATH = ROOT / "assumptions" / "law_corrections.yaml"
"""Words and form choices of the planner's correction (never read by a run)."""
DRAFT_FIELDS = (
    "geoid", "doc_id", "section_cite", "adu_status", "adu_detached", "adu_owner_occupancy",
    "occupancy_restriction", "unlisted_uses", "unlisted_uses_cite",
    "min_lot_sf_smallest_res_district", "max_units_by_right_sf_district",
    "parking_min_per_unit_sf", "parking_min_per_unit_mf", "permitted_types",
    "transport_impact_fee_ordinance", "evidence_quote", "evidence_offset", "adopted_on",
    "effective_date", "in_force_by", "binding_conditions", "method", "confidence",
    "reviewed_on", "status", "note",
)  # fmt: skip
"""The fields of a rule in ``assumptions/law/municipal_rules.yaml``, in its order."""
FLAG_FIELDS = ("adu_detached", "adu_owner_occupancy", "transport_impact_fee_ordinance")
NUMBER_FIELDS = (
    "min_lot_sf_smallest_res_district", "max_units_by_right_sf_district",
    "parking_min_per_unit_sf", "parking_min_per_unit_mf", "evidence_offset",
)  # fmt: skip
ALWAYS_FIELDS = (
    "geoid", "section_cite", "evidence_quote", "evidence_offset", "effective_date", "method",
    "confidence", "reviewed_on", "status", "note",
)  # fmt: skip
"""Draft fields written even when blank, so the reviewer sees what is left to fill."""


def load_corrections(path: Path = CORRECTIONS_PATH) -> dict[str, Any]:
    """Read ``assumptions/law_corrections.yaml``."""
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _muni_list(tables: Mapping[str, pd.DataFrame], county: str = "") -> list[dict[str, str]]:
    """Every municipality the form can name (``county``: only that county's), by name."""
    munis = tables.get("municipal_planning")
    if munis is None or munis.empty:
        return []
    m = munis.copy()
    m["geoid"] = m["county"].astype(str).str.zfill(5) + m["cousub"].astype(str).str.zfill(5)
    if county:
        m = m[m["geoid"].str[:5] == county]
    m = m.sort_values("name")
    return [{"geoid": g, "name": _text(n)} for g, n in zip(m["geoid"], m["name"], strict=True)]


def correction_form(
    ctx: Any,
    key: str,
    tables: Mapping[str, pd.DataFrame],
    *,
    county: str = "",
    settings: dict[str, Any] | None = None,
    corrections: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """What the "This rule changed here" form asks for one reform (and one county).

    The answer choices are the law table's own values for the reform's question
    (``answers`` in ``assumptions/law_corrections.yaml``); ``municipalities``
    lists the places the form can name (empty when the pack has no municipal
    table: then the form asks for the name in words).
    """
    settings = settings or load_settings()
    corr = corrections or load_corrections()
    rule = str(settings["reforms"][key]["rule"])
    ans = (corr.get("answers") or {}).get(rule)
    munis = _muni_list(tables, county)
    note = None
    if ans is None:
        note = corr["words"]["not_read"]
    elif rule not in (settings["read_next"].get("treatments") or {}):
        note = corr["words"]["no_engine_use"]
    elif tables.get("muni_zoning_rules") is None or not munis:
        note = corr["words"]["no_table"]
    return {
        "state": ctx.state,
        "reform": key,
        "rule": rule,
        "county": county or None,
        "answer": ans,
        "limits": dict(corr["limits"]),
        "sensitivity": dict(corr["sensitivity"]),
        "draft_status": str(corr["draft_status"]),
        "intro": " ".join(str(corr["words"]["intro"]).split()),
        "municipalities": munis,
        "note": note,
    }


def _clean_correction(
    body: Mapping[str, Any], rule: str, corr: Mapping[str, Any], munis: list[dict[str, str]]
) -> dict[str, Any]:
    """The posted correction checked field by field (``ValueError`` names the first problem)."""
    lim = corr["limits"]
    ans = (corr.get("answers") or {}).get(rule)
    if ans is None:
        raise ValueError(" ".join(str(corr["words"]["not_read"]).split()))

    def text(name: str, most: int, *, needed: bool = True) -> str:
        v = body.get(name)
        v = "" if v is None else v
        if not isinstance(v, str):
            raise ValueError(f"{name} must be text")
        v = " ".join(v.split())
        if needed and not v:
            raise ValueError(f"{name} is needed")
        if len(v) > most:
            raise ValueError(f"{name} must be at most {most} characters")
        return v

    citation = text("citation", int(lim["citation_chars"]))
    quote = text("quote", int(lim["quote_chars"]))
    raw_date = text("effective_date", 10)
    try:
        effective = date.fromisoformat(raw_date)
    except ValueError:
        raise ValueError("effective_date must be a date written YYYY-MM-DD") from None
    geoid = text("geoid", 10, needed=False)
    name = text("name", int(lim["name_chars"]), needed=False)
    county = text("county", 5, needed=False)
    if munis:
        hit = next((m for m in munis if m["geoid"] == geoid), None)
        if hit is None:
            raise ValueError("geoid must name a municipality of this state (10 digits)")
        name, county = hit["name"], geoid[:5]
    else:
        if geoid and not (geoid.isdigit() and len(geoid) == 10):
            raise ValueError("geoid must be 10 digits")
        if not name:
            raise ValueError("name is needed: this pack has no municipal table to pick from")
        county = geoid[:5] if geoid else county
    answer = body.get("answer")
    if ans["kind"] == "choice":
        ids = [str(c["id"]) for c in ans["choices"]]
        if str(answer) not in ids:
            raise ValueError(f"answer must be one of {', '.join(ids)}")
        answer = str(answer)
    else:
        try:
            number = float(answer)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ValueError(f"answer must be a number ({ans['unit']})") from None
        if not np.isfinite(number) or not float(ans["min"]) <= number <= float(ans["max"]):
            raise ValueError(f"answer must be between {ans['min']} and {ans['max']} {ans['unit']}")
        answer = number
    extras: dict[str, str] = {}
    flag_ids = {str(c["id"]) for c in ans.get("flag_choices") or []}
    for x in ans.get("extras") or []:
        v = str((body.get("extras") or {}).get(x["id"], "") or "")
        if v not in flag_ids:
            raise ValueError(f"{x['id']} must be one of {', '.join(sorted(flag_ids))}")
        extras[str(x["id"])] = v
    return {
        "geoid": geoid,
        "name": name,
        "county": county,
        "citation": citation,
        "quote": quote,
        "effective_date": effective,
        "answer": answer,
        "extras": extras,
    }


def _number_text(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def correction_fields(rule: str, clean: Mapping[str, Any]) -> dict[str, str]:
    """The ``muni_zoning_rules`` columns a correction sets, as the table writes them."""
    a = clean["answer"]
    if rule == "adu_category":
        return {"adu_status": str(a), **{k: str(v) for k, v in clean["extras"].items()}}
    if rule == "max_units":
        return {"max_units_by_right_sf_district": _number_text(float(a))}
    if rule == "parking_min":
        t = _number_text(float(a))
        return {"parking_min_per_unit_sf": t, "parking_min_per_unit_mf": t}
    if rule == "impact_fee":
        return {"transport_impact_fee_ordinance": str(a)}
    raise ValueError(f"no correction fields for rule {rule!r}")


def _yaml_value(col: str, v: Any) -> Any:
    t = _text(v)
    if col in FLAG_FIELDS:
        w = _flag_word(t)
        return True if w == "yes" else (False if w == "no" else None)
    if col in NUMBER_FIELDS:
        f = _float(t)
        return None if f is None else (int(f) if f.is_integer() else f)
    return t or None


def draft_row(
    current: Mapping[str, Any] | None,
    fields: Mapping[str, str],
    clean: Mapping[str, Any],
    corr: Mapping[str, Any],
    note: str,
) -> dict[str, Any]:
    """The draft rule: today's row with the corrected fields, in the rules file's shape.

    The quote, section and effective date are the planner's; the offset, the
    review date and the document stay empty for the reviewer; the status is the
    draft status (never ``verified``), so the law layer would not count it.
    """
    row = {k: (current or {}).get(k) for k in DRAFT_FIELDS}
    row.update(fields)
    row.update(
        {
            "geoid": clean["geoid"] or None,
            "doc_id": None,  # the cited text is not in documents: yet
            "section_cite": clean["citation"],
            "evidence_quote": clean["quote"],
            "evidence_offset": None,
            "effective_date": clean["effective_date"].isoformat(),
            "adopted_on": None,
            "in_force_by": None,
            "method": str(corr["draft_method"]),
            "confidence": str(corr["draft_confidence"]),
            "reviewed_on": None,
            "status": str(corr["draft_status"]),
            "note": note,
        }
    )
    out: dict[str, Any] = {}
    for k in DRAFT_FIELDS:
        v = _yaml_value(k, row.get(k)) if k not in ("effective_date",) else row[k]
        if v is not None or k in ALWAYS_FIELDS:
            out[k] = v
    return out


def _draft_yaml(row: Mapping[str, Any], head: Mapping[str, Any], corr: Mapping[str, Any]) -> str:
    """The downloadable draft: a comment header, the proposal block and one rule."""
    lines = [
        f"# Proposed correction to assumptions/law/municipal_rules.yaml: {corr['draft_status']}.",
        "# Not applied to any number. " + " ".join(str(corr["words"]["review"]).split()),
        "",
    ]
    doc = {"version": 1, "proposal": dict(head), "rules": [dict(row)]}
    body = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=88)
    return "\n".join(lines) + body


def _one_answer(
    rules: pd.DataFrame,
    munis: pd.DataFrame,
    geoid: str,
    spec: Mapping[str, Any],
    proposed: float | None,
    hooks: Any,
    when: date,
) -> dict[str, str]:
    """The municipality's answer and rule in words under one rules table."""
    m = _munis({"muni_zoning_rules": rules, "municipal_planning": munis})
    if m is None:
        return {}
    one = m[m["geoid"] == geoid]
    if one.empty:
        return {}
    c = classify_munis(one, spec, proposed=proposed, hooks=hooks, as_of=when).iloc[0]
    return {"answer": str(c["answer"]), "rule_text": str(c["rule_text"]), "why": str(c["why"])}


def _has_table(tables: Mapping[str, pd.DataFrame]) -> bool:
    rules, munis = tables.get("muni_zoning_rules"), tables.get("municipal_planning")
    return rules is not None and munis is not None and not rules.empty


def check_correction(
    key: str,
    tables: Mapping[str, pd.DataFrame],
    body: Mapping[str, Any],
    *,
    settings: dict[str, Any] | None = None,
    corrections: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The posted correction checked, before any run (``ValueError`` names the problem)."""
    settings = settings or load_settings()
    corr = corrections or load_corrections()
    rule = str(settings["reforms"][key]["rule"])
    has = _has_table(tables)
    clean = _clean_correction(body, rule, corr, _muni_list(tables) if has else [])
    if has:
        rules = tables["muni_zoning_rules"]
        if not rules["geoid"].astype(str).eq(clean["geoid"]).any():
            raise ValueError("this municipality has no row in the law table")
    return clean


def _engine_counties(law: Any, rule: str) -> set[str]:
    """Counties whose own readings the engine uses for this rule (the coverage bar met)."""
    if law is None:
        return set()
    return {
        str(c)
        for c in (law.adu_coefficients() if rule == "adu_category" else law.parking_factors())
    }


def correction(
    ctx: Any,
    key: str,
    tables: Mapping[str, pd.DataFrame],
    body: Mapping[str, Any],
    run_fn: Callable[[Any, str], Any],
    *,
    settings: dict[str, Any] | None = None,
    corrections: dict[str, Any] | None = None,
    hooks: dict[str, Any] | None = None,
    as_of: date | str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """A planner's "this rule changed here": a draft row and a what-if, never applied.

    Args:
        ctx: The state context.
        key: The reform shown.
        tables: :func:`read_tables` of the pack.
        body: The posted form: ``geoid`` (or ``name`` and ``county`` when the
            pack has no municipal table), ``citation``, ``effective_date``
            (YYYY-MM-DD), ``answer``, ``quote`` and, for ADUs, ``extras``.
        run_fn: As in :func:`read_next` (same seed and draws every call).
        settings: ``assumptions/law_changes.yaml`` (read when not given).
        corrections: ``assumptions/law_corrections.yaml`` (read when not given).
        hooks: ``assumptions/law/hooks.yaml`` (read when not given).
        as_of: The run's as-of date (default: ``assumptions/outcome.yaml``).
        today: The date written on the draft (default: today).

    The draft is today's row with the corrected fields and the status
    ``draft_status`` (``proposed — not verified``), so the law layer never
    counts it as it is. The what-if (the named sensitivity
    ``planner_correction``) runs the engine once more with that one row read as
    verified and in force from the given date, on the same seed and draws as
    the benchmark run; the change in statewide added homes is worked out in
    each draw (what-if minus benchmark) and given as its P10 / P50 / P90 with
    the share of draws above zero. Nothing is kept: no file, no cache on disk.

    Raises:
        ValueError: A field is missing or malformed (the message names it).
    """
    from visionhousing.law.hooks import load_hooks, local_law_for_engine
    from visionhousing.law.inforce import resolve_as_of

    settings = settings or load_settings()
    corr = corrections or load_corrections()
    spec = settings["reforms"][key]
    rule = str(spec["rule"])
    rn = settings["read_next"]
    when = resolve_as_of(as_of)
    hooks = hooks or load_hooks()
    rules, munis = tables.get("muni_zoning_rules"), tables.get("municipal_planning")
    has_table = _has_table(tables)
    clean = check_correction(key, tables, body, settings=settings, corrections=corr)
    fields = correction_fields(rule, clean)
    current = None
    if has_table:
        current = rules[rules["geoid"].astype(str) == clean["geoid"]].iloc[0].to_dict()
    sens = dict(corr["sensitivity"])
    words = corr["words"]
    in_force = clean["effective_date"] <= when
    cap_pid = spec.get("capacity_param")
    cap = _param(ctx, cap_pid) if cap_pid else None
    proposed = float(cap.central) if cap is not None else None
    muni = {
        "geoid": clean["geoid"] or None,
        "name": clean["name"],
        "county": clean["county"] or None,
    }
    before: dict[str, str] = {}
    after: dict[str, str] = {}
    treated = None
    if has_table:
        treated = rules.copy()
        hit = treated["geoid"].astype(str) == clean["geoid"]
        set_to = {
            **fields,
            "status": "verified",
            "method": "hand",
            "effective_date": clean["effective_date"].isoformat(),
            "adopted_on": "",
            "in_force_by": "",
            "reviewed_on": "",  # not held back by the knowledge test: it is a what-if
            "section_cite": clean["citation"],
            "evidence_quote": clean["quote"],
        }
        for col, val in set_to.items():
            if col not in treated.columns:
                treated[col] = ""
            treated[col] = treated[col].astype(object)
            treated.loc[hit, col] = val
        before = _one_answer(rules, munis, clean["geoid"], spec, proposed, hooks, when)
        after = _one_answer(treated, munis, clean["geoid"], spec, proposed, hooks, when)
    what_if: dict[str, Any] = {
        "id": sens["id"],
        "label": sens["label"],
        "words": " ".join(str(sens["words"]).split()),
        "benchmark_changed": False,
        "seed": int(rn["seed"]),
        "draws": int(rn["draws"]),
        "as_of": when.isoformat(),
        "in_force_on_as_of": in_force,
        "ran": False,
    }
    notes: list[str] = []
    if not has_table:
        notes.append(str(words["no_table"]))
    elif rule not in (rn.get("treatments") or {}):
        notes.append(str(words["no_engine_use"]))
    else:
        if not in_force:
            notes.append(str(words["not_in_force"]))
        base = run_fn(ctx, key).reforms[key]
        law = local_law_for_engine(treated, munis, hooks, as_of=when)
        alt = run_fn(replace(ctx, local_law=law), key).reforms[key]
        bd, ad = _state_draws(base), _state_draws(alt)
        if bd is None or ad is None or bd.shape != ad.shape:
            raise ValueError("the correction what-if needs the per-draw statewide results")
        diff = ad - bd
        ids_src = [*alt.added.source_ids, LAW_SOURCE]
        ids_asm = list(alt.added.assumption_ids)
        cov_before = county_answer_coverage(rules, munis, rule, hooks, when)
        cov_after = county_answer_coverage(treated, munis, rule, hooks, when)
        c = str(clean["county"])
        used_after = c in _engine_counties(law, rule)
        used_before = c in _engine_counties(ctx.local_law, rule)
        if not used_after and not used_before:
            notes.append(str(words["below_bar"]))
        above = float(np.mean(diff > 0))
        change = _draw_num(
            diff,
            "units",
            "statewide added homes with the proposed reading - statewide added homes in the "
            "benchmark, in the same draw (same seed and draws)",
            ids_src,
            ids_asm,
        )
        what_if.update(
            {
                "ran": True,
                "draws": int(diff.size),
                "benchmark": _record(base.added),
                "with_correction": _record(alt.added),
                "change": change,
                "share_above_zero": _num(
                    above,
                    "share",
                    "share of the draws in which the change is above zero",
                    [LAW_SOURCE],
                ),
                "county_coverage": {
                    "before": _num(
                        cov_before.get(c, 0.0),
                        "share",
                        f"{_coverage_words(rule)} / county residents, today",
                        [LAW_SOURCE, "census_subcounty_pop"],
                    ),
                    "after": _num(
                        cov_after.get(c, 0.0),
                        "share",
                        f"{_coverage_words(rule)} / county residents, with the proposed reading",
                        [LAW_SOURCE, "census_subcounty_pop"],
                    ),
                },
                "engine_uses_county": {"before": used_before, "after": used_after},
            }
        )
        rng = change["range"] if change else None
        bench = _record(base.added)["shown"]
        stays = f"The benchmark stays {bench['p50']} ({bench['p10']} to {bench['p90']})."
        if rng is None:
            what_if["text"] = f"{sens['label']}: no finite draws."
        elif not np.any(diff):
            what_if["text"] = (
                f"{sens['label']}: statewide added homes do not change in any of the "
                f"{int(diff.size):,} draws. {stays}"
            )
        else:
            what_if["text"] = (
                f"{sens['label']}: statewide added homes change by {rng['p50']} "
                f"({rng['p10']} to {rng['p90']}) against the benchmark, worked out draw by "
                f"draw; the change is above zero in {show(above, 'share', TABLE_SIG)} of "
                f"{int(diff.size):,} draws. {stays}"
            )
    what_if["notes"] = [" ".join(n.split()) for n in notes]
    stamp = (today or date.today()).isoformat()
    head = {
        "state": ctx.state,
        "reform": key,
        "municipality": clean["name"],
        "county": clean["county"] or None,
        "submitted_on": stamp,
        "provision": clean["citation"],
        "effective_date": clean["effective_date"].isoformat(),
        "what_if": what_if.get("text") or " ".join(what_if["notes"]),
        "what_if_run": {
            "seed": what_if["seed"],
            "draws": what_if["draws"],
            "as_of": when.isoformat(),
        },
        "benchmark_changed": False,
    }
    note = (
        f'Proposed on {stamp} through the tool\'s "This rule changed here" form for '
        f"{clean['name']}. Replaces the fields {', '.join(sorted(fields))}"
        + (f" (today: {before['rule_text']})" if before.get("rule_text") else "")
        + ". Not verified: the quote has not been found in the text by a reviewer."
    )
    row = draft_row(current, fields, clean, corr, note)
    slug = clean["geoid"] or "".join(ch for ch in clean["name"].lower() if ch.isalnum())[:40]
    return {
        "state": ctx.state,
        "reform": key,
        "rule": rule,
        "municipality": muni,
        "proposed": {
            "fields": dict(fields),
            "before": before or None,
            "after": after or None,
        },
        "what_if": what_if,
        "draft": {
            "status": str(corr["draft_status"]),
            "file_name": f"correction_{ctx.state}_{slug or 'place'}_{key}.yaml",
            "row": row,
            "yaml": _draft_yaml(row, head, corr),
            "review": " ".join(str(words["review"]).split()),
        },
    }


# ------------------------------------------------------------------ cache, static, command


def read_next_cached(
    ctx: Any, key: str, tables: Mapping[str, pd.DataFrame], run_fn: Any, *, compute: bool = True
) -> Any:
    """:func:`read_next` from the comparisons disk cache, or computed and kept.

    Returns ``None`` when it is not on disk and ``compute`` is false.
    """
    from visionhousing.api.comparison_cache import _clean, default_cache, fingerprint

    rn = load_settings()["read_next"]
    cache = default_cache()
    shared = (
        fingerprint(ctx, seed=int(rn["seed"]), draws=int(rn["draws"])) if cache is not None else ""
    )
    part = f"{PART}_{key}"
    if cache is not None:
        hit = cache.load(ctx.state, shared, part)
        if hit is not None:
            return hit["value"]
    if not compute:
        return None
    value = _clean(read_next(ctx, key, tables, run_fn))
    if cache is not None:
        cache.save(ctx.state, shared, part, {"state": ctx.state, "reform": key}, value)
    return value


def default_run_fn(seed: int = 0, draws: int = 2000) -> Callable[[Any, str], Any]:
    """``run_fn`` for :func:`read_next`: the engine, uncached.

    Uncached because a changed context keeps its hashes.
    """
    from visionhousing.engine.core import run

    def run_fn(ctx: Any, key: str) -> Any:
        return run(ctx.state, [key], seed=seed, draws=draws, context=ctx, use_cache=False)

    return run_fn


def _dumps(value: Any) -> bytes:
    from visionhousing.api.comparison_cache import _clean

    return json.dumps(_clean(value), allow_nan=False, separators=(",", ":")).encode()


def write_static(
    ctx: Any,
    out_dir: Path,
    results: Mapping[str, Any],
    tables: Mapping[str, pd.DataFrame],
    *,
    with_read_next: bool = True,
) -> dict[str, int]:
    """Write ``<out_dir>/<ST>/law_changes/<KEY>.json`` per reform; return the bytes written.

    ``results`` maps a reform key to its default run (the exporter's own runs).
    Read-next results are added only when they are already in the disk cache
    (no engine runs here). The exporter adds ``"law_changes": [keys]`` to the
    state's index.
    """
    settings = load_settings()
    folder = Path(out_dir) / ctx.state / settings["static"]["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for key in settings["reforms"]:
        res = results.get(key)
        if res is None:
            continue
        body = {"changes": build_payload(ctx, key, tables, res, settings=settings)}
        if with_read_next:
            body["read_next"] = read_next_cached(ctx, key, tables, None, compute=False)
        data = _dumps(body)
        (folder / f"{key}.json").write_bytes(data)
        sizes[key] = len(data)
    return sizes


def size_estimate(
    ctx: Any, tables: Mapping[str, pd.DataFrame], results: Mapping[str, Any]
) -> dict[str, Any]:
    """Raw and gzip bytes of each reform's static file (as :func:`write_static`), unwritten."""
    settings = load_settings()
    out: dict[str, Any] = {}
    for key in settings["reforms"]:
        if key not in results:
            continue
        body = {"changes": build_payload(ctx, key, tables, results[key], settings=settings)}
        body["read_next"] = read_next_cached(ctx, key, tables, None, compute=False)
        data = _dumps(body)
        out[key] = {"raw": len(data), "gzip": len(gzip.compress(data, 9))}
    out["total_gzip"] = sum(v["gzip"] for v in out.values() if isinstance(v, dict))
    out["total_raw"] = sum(v["raw"] for v in out.values() if isinstance(v, dict))
    return out


def _keys_for(
    ctx: Any, settings: Mapping[str, Any], tables: Mapping[str, pd.DataFrame]
) -> list[str]:
    """Reforms this state can show: the benchmarks, and a bill only where its row exists."""
    keys = []
    for k, spec in settings["reforms"].items():
        if spec.get("bill") and _bill_row(tables, spec["bill"]) is None:
            continue
        keys.append(k)
    return keys


def register(
    app: Any, *, api: str, error: Any, context: Any, execute: Any, timed: Any, folder: Any
) -> None:
    """Add the ``law-changes`` addresses to ``app`` (view, read next, correction)."""
    from visionhousing.api.models import LIMITS, RunRequest
    from visionhousing.api.runner import Runner

    def checked(st: str, request: Request) -> tuple[Any, str, dict[str, pd.DataFrame]]:
        if len(request.url.query) > LIMITS["query_chars"]:
            raise error(400, "query_too_long", "the address is too long")
        key = str(request.query_params.get("r", "adu"))
        ctx = context(st)
        tables = read_tables(folder(ctx.state))
        if key not in _keys_for(ctx, load_settings(), tables):
            raise error(
                400, "invalid_reform", f"no law-change view for '{key[:40]}' in {ctx.state}"
            )
        return ctx, key, tables

    @app.get(f"{api}/states/{{st}}/law-changes")
    def law_changes(st: str, request: Request) -> Response:
        """What the reform changes in each county and municipality (four answers)."""
        ctx, key, tables = checked(st, request)
        view = str(request.query_params.get("view", "default"))
        if view not in VIEWS:
            raise error(400, "invalid_view", f"no law-change view '{view[:40]}'")
        _rk, result = execute(RunRequest(state=ctx.state, reforms=[key], explain=False))
        parts = ["law_changes", ctx.state, ctx.data_hash, ctx.calibration_hash, ctx.ledger.hash()]
        if view != "default":  # the default key is unchanged
            from visionhousing.engine.zone_scope import table_fingerprint

            parts += [view, table_fingerprint(folder=folder(ctx.state)) or "no-table"]
        rkey = Runner.key(*parts, key)
        body = timed(rkey, lambda: {"changes": build_payload(ctx, key, tables, result, view=view)})
        return Response(_dumps(body), media_type="application/json")

    @app.get(f"{api}/states/{{st}}/law-changes/correction")
    def law_correction_form(st: str, request: Request) -> Response:
        """What the "This rule changed here" form asks (answer choices, municipalities)."""
        ctx, key, tables = checked(st, request)
        county = str(request.query_params.get("county", ""))
        if county and not (county.isdigit() and len(county) == 5):
            raise error(400, "invalid_county", "county must be a five-digit code")
        body = {"form": correction_form(ctx, key, tables, county=county)}
        return Response(_dumps(body), media_type="application/json")

    @app.post(f"{api}/states/{{st}}/law-changes/correction")
    async def law_correction(st: str, request: Request) -> Response:
        """A proposed correction: the draft row and the what-if run (never applied)."""
        ctx, key, tables = checked(st, request)
        raw = await request.body()
        if len(raw) > LIMITS["body_bytes"]:
            raise error(413, "body_too_large", "the correction is too long")
        try:
            posted = json.loads(raw or b"{}")
        except ValueError:
            raise error(400, "invalid_request", "the body must be JSON") from None
        if not isinstance(posted, dict):
            raise error(400, "invalid_request", "the body must be a JSON object")
        rn = load_settings()["read_next"]
        run_fn = default_run_fn(int(rn["seed"]), int(rn["draws"]))
        try:
            check_correction(key, tables, posted)
        except ValueError as exc:
            raise error(400, "invalid_correction", str(exc)) from None
        rkey = Runner.key(
            CORRECTION_PART, ctx.state, ctx.data_hash, ctx.calibration_hash, ctx.ledger.hash(),
            key, posted,
        )  # fmt: skip

        def job() -> dict[str, Any]:
            return {"correction": correction(ctx, key, tables, posted, run_fn)}

        body = timed(rkey, job)
        return Response(_dumps(body), media_type="application/json")

    @app.get(f"{api}/states/{{st}}/law-changes/read-next")
    def law_read_next(st: str, request: Request) -> Response:
        """The bounding runs for the top unread ordinances (slow the first time; cached)."""
        ctx, key, tables = checked(st, request)
        rn = load_settings()["read_next"]
        run_fn = default_run_fn(int(rn["seed"]), int(rn["draws"]))
        rkey = Runner.key(
            PART, ctx.state, ctx.data_hash, ctx.calibration_hash, ctx.ledger.hash(), key
        )
        body = timed(rkey, lambda: {"read_next": read_next_cached(ctx, key, tables, run_fn)})
        return Response(_dumps(body), media_type="application/json")


def main(argv: list[str] | None = None) -> int:
    """The command.

    ``python -m visionhousing.api.law_changes --state PA [--estimate] [--read-next] [--out D]``.
    """
    from visionhousing.engine.context import load_context, pack_dir
    from visionhousing.engine.core import run

    p = argparse.ArgumentParser(
        description="What each reform changes, place by place; read-next bounds"
    )
    p.add_argument("--state", default="PA")
    p.add_argument(
        "--estimate", action="store_true", help="print the static files' sizes (raw, gzip)"
    )
    p.add_argument(
        "--read-next", action="store_true", help="compute and cache the read-next bounds"
    )
    p.add_argument(
        "--out", type=Path, default=None, help="write the static files under this data folder"
    )
    args = p.parse_args(argv)
    try:
        ctx = load_context(args.state.upper())
    except (FileNotFoundError, ValueError) as err:
        print(f"law-changes: {err}", file=sys.stderr)
        return 1
    tables = read_tables(pack_dir(ctx.state))
    settings = load_settings()
    keys = _keys_for(ctx, settings, tables)
    results = {k: run(ctx.state, [k], context=ctx) for k in keys}
    if args.read_next:
        rn = settings["read_next"]
        run_fn = default_run_fn(int(rn["seed"]), int(rn["draws"]))
        for k in keys:
            value = read_next_cached(ctx, k, tables, run_fn)
            print(f"read-next {k}: {len(value.get('units', []))} units bounded")
    if args.estimate:
        print(json.dumps(size_estimate(ctx, tables, results), indent=1))
    if args.out:
        print(json.dumps(write_static(ctx, args.out, results, tables), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
