"""Explanation cards: confidence signals, the counterfactual lever and implementation status.

Plain-language summary
----------------------
Three read-only addresses that the browser's small explanation cards read
(``web/js/ui/confidence.js``, ``lever.js``, ``implementation.js``). Each one
only gathers what other modules already work out, adds the text forms the
screens show, and never changes a model number. The words and choices live in
``assumptions/cards.yaml``.

=================================================  =========================================
``GET /confidence/{st}``                            the two confidence signals, side by side
                                                    and never merged: how the baseline's past
                                                    ranges did (hold-out back-test) and how
                                                    much outside evidence each reform type has
                                                    (:func:`visionhousing.validation.donor_pool.
                                                    confidence_signals`, unchanged, plus names)
``GET /lever/{st}?r=adu&county=42003``              the counterfactual lever card for one
                                                    reform: the binding factor and who can act
                                                    (:func:`visionhousing.api.decision.
                                                    binding_constraint`), the effect of each
                                                    named variant as a paired range (variant
                                                    minus benchmark, draw by draw), the
                                                    evidence grade and one next check
``GET /implementation/{st}?r=adu&geoid=42003``      implementation-status rows: for each
                                                    provision that covers the place and the
                                                    reform's housing types, its legal status,
                                                    the local step and the permit step, each
                                                    with its sources and dates
=================================================  =========================================

The lever card runs the benchmark reform and its named variants through the
app's own cached runner (same seed and draws), so a second ask is instant. Its
reply is cached under the runs' keys plus the stamp of the state's files and the
assumption files (:func:`visionhousing.api.runner.stamp`), so an edited
``cards.yaml``, ``plausibility.yaml``, ``variants.yaml`` or ``grades.yaml`` is
never answered from an old reply. Each paired effect carries the variant's
ledger ids (``assumption_ids``) and the two runs' ``source_ids``. Like
the other GET addresses, a real state answers only the default seed (0) and
draws (another is a 400 ``default_sampling_only``); Testland takes any. The
variants are the ones listed for the reform in ``assumptions/cards.yaml``.

A default scenario's card (no overrides, the central preset) is also kept as the
exact bytes sent, in memory and in the comparisons disk cache (:class:`KeptLevers`),
so a later ask, also after a restart, runs nothing. ``python -m
visionhousing.api.cards --state ST`` (part of ``make warm``) keeps the state-level
card of every reform with variants, then the state's plausibility cards
(:mod:`visionhousing.api.intake`).

Static export (for the export job): ``GET /confidence/ST`` as
``ST/confidence.json``, ``GET /implementation/ST`` (no ``r``, no ``geoid``:
every reform and every place) as ``ST/implementation.json``, and
``GET /lever/ST?r=KEY`` as ``ST/lever/KEY.json``. Without them the static site
says the card needs the local app.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import Response
from pydantic import ValidationError

from visionhousing.api import service
from visionhousing.api.models import LIMITS, RunRequest, ScenarioError, scenario_from_query
from visionhousing.api.runner import Runner, require_default_sampling, stamp
from visionhousing.ledger.loader import ROOT

__all__ = [
    "CARDS_PATH",
    "KeptLevers",
    "confidence_payload",
    "data_notes",
    "implementation_rows",
    "lever_payload",
    "load_cards",
    "main",
    "paired_effect",
    "register",
    "warm_levers",
]

CARDS_PATH = ROOT / "assumptions" / "cards.yaml"
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
LEGAL_ORDER = (
    "pending",
    "lapsed",
    "enacted",
    "legally_effective",
    "stayed",
    "locally_implemented",
    "practically_usable",
)
IN_FORCE_STATUSES = ("legally_effective", "locally_implemented", "practically_usable")
"""Timeline statuses under which a rule is law (the row's local and permit steps then count)."""


@lru_cache(maxsize=4)
def _read(path: str, mtime: int) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_cards(path: Path = CARDS_PATH) -> dict[str, Any]:
    """Read ``assumptions/cards.yaml`` (cached until the file changes)."""
    p = Path(path)
    return _read(str(p), p.stat().st_mtime_ns)


# ------------------------------------------------------------------ confidence


def _files_sig(paths: Iterable[Path]) -> tuple:
    return tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in paths if p.is_file())


_CONF_CACHE: dict[str, tuple[tuple, dict[str, Any]]] = {}


def confidence_payload(state: str, cfg: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The two confidence signals for ``state``, unchanged, plus names for the reform types.

    Returns:
        :func:`~visionhousing.validation.donor_pool.confidence_signals` as it
        is, with ``type_labels`` (policy type to name), ``benchmark_types``
        (the five benchmark reforms, in order) and ``coverage_text`` (the
        back-test's caught share as text, or ``None``).
    """
    from visionhousing.evidence.records import PANEL_DIR
    from visionhousing.explain import show
    from visionhousing.validation.donor_pool import OUT_PATH, confidence_signals

    cfg = cfg or load_cards()
    sig = _files_sig([OUT_PATH, CARDS_PATH, *sorted(Path(PANEL_DIR).glob("*.yaml"))])
    held = _CONF_CACHE.get(state)
    if held is not None and held[0] == sig:
        return held[1]
    body = dict(confidence_signals(state))
    bp = dict(body.get("baseline_performance") or {})
    cov = bp.get("held_out_coverage")
    bp["coverage_text"] = None if cov is None else show(float(cov), "share")
    body["baseline_performance"] = bp
    body["type_labels"] = dict(cfg.get("type_labels") or {})
    body["benchmark_types"] = list(cfg.get("benchmark_types") or BENCHMARKS)
    _CONF_CACHE[state] = (sig, body)
    return body


# ------------------------------------------------------------------ lever


def _text3(p10: float, p50: float, p90: float, unit: str) -> dict[str, str]:
    from visionhousing.explain import show
    from visionhousing.explain.numbers import TABLE_SIG

    return {k: show(v, unit, TABLE_SIG) for k, v in (("p10", p10), ("p50", p50), ("p90", p90))}


def paired_effect(
    variant_draws: Sequence[float] | np.ndarray,
    bench_draws: Sequence[float] | np.ndarray,
    *,
    name: str,
    unit: str = "units",
    assumption_ids: Iterable[str] = (),
    source_ids: Iterable[str] = (),
) -> dict[str, Any]:
    """The P10 / P50 / P90 of (variant minus benchmark), draw by draw, with text and formula.

    Both runs use the same seed and draws, so draw *i* of each shares its
    random inputs except the ones the variant swaps; the difference is then the
    variant's own effect, not noise between two separate runs.

    ``assumption_ids`` are the ledger ids the variant swaps (each target and
    the source it takes its range from); ``source_ids`` are the two runs'
    sources. Both are kept sorted, once each, so the number is traceable.
    """
    v = np.asarray(variant_draws, dtype=float)
    b = np.asarray(bench_draws, dtype=float)
    if v.shape != b.shape or v.ndim != 1 or v.size == 0:
        raise ValueError("variant and benchmark draws must be paired one-dimensional arrays")
    diff = v - b
    p10, p50, p90 = (float(q) for q in np.percentile(diff, [10, 50, 90]))
    shown = _text3(p10, p50, p90, unit)
    return {
        "name": name,
        "unit": unit,
        "p10": p10,
        "p50": p50,
        "p90": p90,
        "shown": shown,
        "direction": "more" if p50 > 0 else ("fewer" if p50 < 0 else "same"),
        "assumption_ids": sorted(set(assumption_ids)),
        "source_ids": sorted(set(source_ids)),
        "formula": (
            f"P10, P50, P90 of {diff.size:,} paired draws of (variant added units minus "
            f"benchmark added units), same seed = {shown['p10']}, {shown['p50']}, {shown['p90']}"
        ),
    }


def _record(r: Any) -> dict[str, Any]:
    """An engine range record as the screens read it."""
    return {
        "name": r.name,
        "unit": r.unit,
        "p10": r.p10,
        "p50": r.p50,
        "p90": r.p90,
        "shown": _text3(r.p10, r.p50, r.p90, r.unit) if r.p50 is not None else {},
        "formula": r.formula,
        "assumption_ids": list(getattr(r, "assumption_ids", ()) or ()),
        "source_ids": list(getattr(r, "source_ids", ()) or ()),
    }


def _draws_record(draws: np.ndarray, name: str) -> dict[str, Any]:
    p10, p50, p90 = (float(q) for q in np.percentile(draws, [10, 50, 90]))
    return {"name": name, "unit": "units", "p10": p10, "p50": p50, "p90": p90,
            "shown": _text3(p10, p50, p90, "units"),
            "formula": f"P10, P50, P90 of {draws.size:,} seeded draws"}  # fmt: skip


def lever_payload(
    key: str,
    bench: Any,
    variants: Mapping[str, Any],
    *,
    grade: Mapping[str, Any] | None = None,
    county: str | None = None,
    county_name: str | None = None,
    cfg: Mapping[str, Any] | None = None,
    notes: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The lever card for one reform.

    Args:
        key: Reform key.
        bench: The benchmark run of this reform alone (an engine ``Result``).
        variants: Variant name to its run (same seed, draws and overrides).
        grade: The evidence grade record of this reform (``grade_run``'s entry).
        county: A county id, for the county's added units and paired effect.
        county_name: The county's name, for the heading.
        cfg: The cards file (default ``assumptions/cards.yaml``).
        notes: The reform's data notes (:func:`data_notes`), shown under "Check next".

    Returns:
        ``{"reform", "title", "binding", "who", "effects", "added", "grade",
        "verify", "notes", "rule", "rule_id", "county"}``.
    """
    from visionhousing.api.decision import binding_constraint
    from visionhousing.engine.registry import get_reform
    from visionhousing.engine.variants import load_variants

    cfg = cfg or load_cards()
    lever = cfg["lever"]
    spec = get_reform(key)
    o = bench.reforms[key]
    bc = binding_constraint(o, spec.family)
    known = load_variants()
    ci = None
    if county is not None:
        ci = list(bench.county_ids).index(county)
    effects = []
    for name, res in variants.items():
        vo = res.reforms[key]
        v = known.get(name)
        ids = [*v.overrides.keys(), *v.overrides.values()] if v is not None else []
        sources = [*(vo.added.source_ids or ()), *(o.added.source_ids or ())]
        item: dict[str, Any] = {
            "variant": name,
            "title": v.title if v else name,
            "question": v.question if v else "",
            "added": _record(vo.added),
            "effect": paired_effect(
                vo.state_draws,
                o.state_draws,
                name=f"change in added units, {name}, state",
                assumption_ids=ids,
                source_ids=sources,
            ),
        }
        if ci is not None:
            item["county_effect"] = paired_effect(
                np.asarray(vo.county_draws)[ci], np.asarray(o.county_draws)[ci],
                name=f"change in added units, {name}, county {county}",
                assumption_ids=ids, source_ids=sources,
            )  # fmt: skip
        from visionhousing.scenarios.adu_levers import card_fields

        item.update(card_fields(vo, county))  # ADU two-lever case: moved vs newly feasible, binding
        effects.append(item)
    binding = bc["binding"] if bc else None
    verify = (lever["reforms"].get(spec.family) or {}).get("verify") or (
        binding.get("question") if binding else ""
    )
    added = _record(o.added)
    county_added = None
    if ci is not None:
        county_added = _draws_record(
            np.asarray(o.county_draws)[ci], f"added units, {spec.title}, county {county}"
        )
    return {
        "reform": key,
        "title": spec.title,
        "family": spec.family,
        "rule": " ".join(str(lever["rule"]).split()),
        "rule_id": lever["id"],
        "binding": binding,
        "by_actor": bc["by_actor"] if bc else [],
        "kind": bc["kind"] if bc else None,
        "who": (
            {"actor": binding["actor"], "word": binding["actor_word"], "who": binding["who"]}
            if binding
            else None
        ),
        "added": added,
        "county": (
            {"geoid": county, "name": county_name, "added": county_added}
            if county is not None
            else None
        ),
        "effects": effects,
        "grade": (
            {
                "grade": grade.get("grade"),
                "sentence": grade.get("sentence"),
                "rule_id": grade.get("rule_id"),
            }
            if grade
            else None
        ),
        "verify": " ".join(str(verify).split()),
        "notes": [dict(n) for n in notes],
        "scenario": {"seed": bench.seed, "draws": bench.draws},
    }


# ------------------------------------------------------------------ data notes


def _pct(x: float) -> str:
    """A share as a percent with one decimal (``60.1%``), so 99.9% never reads as 100%."""
    return f"{100 * x:.1f}%"


def _words(cfg: Mapping[str, Any]) -> Mapping[str, Any]:
    return cfg.get("data_notes") or {}


def _pack_column(folder: Path | None, table: str, columns: Sequence[str]) -> Any:
    """``columns`` of a pack table (``<table>.csv`` or ``.csv.gz``), or ``None``."""
    import pandas as pd

    if folder is None:
        return None
    for name in (f"{table}.csv", f"{table}.csv.gz"):
        path = Path(folder) / name
        if path.is_file():
            head = pd.read_csv(path, nrows=0).columns
            if not set(columns) <= set(head):
                return None
            return pd.read_csv(path, usecols=list(columns))
    return None


def _join(names: Sequence[str]) -> str:
    return "; ".join(names)


def transit_coverage_note(
    feeds: Any, register: Mapping[str, Any], state: str, words: Mapping[str, Any]
) -> dict[str, Any] | None:
    """The transit and parking cards' coverage sentence.

    Args:
        feeds: The pack's ``transit_feeds`` (``bus_stops``, ``bus_stops_counted``).
        register: The feed register (``assumptions/transit_feeds.yaml`` as read).
        state: Two-letter state code (names the register's feeds and agencies).
        words: ``data_notes.transit_coverage`` of the cards file.

    Returns:
        ``{"id", "text", "share", "counted", "total", "not_read", "not_found",
        "formula", "source"}``, or ``None`` when the pack has no bus stop.
    """
    import pandas as pd

    if feeds is None or len(feeds) == 0:
        return None
    total = int(pd.to_numeric(feeds["bus_stops"], errors="coerce").fillna(0).sum())
    counted = int(pd.to_numeric(feeds["bus_stops_counted"], errors="coerce").fillna(0).sum())
    if total <= 0:
        return None
    share = counted / total
    reasons = words.get("reason_words") or {}
    st = state.upper()
    not_read = []
    for f in register.get("feeds", []) or []:
        if str(f.get("state", "")).upper() != st or f.get("read"):
            continue
        legal = f.get("legal") or {}
        status = str(legal.get("status") or "")
        why = "address_failed" if status == "usable" and legal.get("address_note") else status
        not_read.append(
            f"{f.get('agency') or f.get('id')} ({reasons.get(why, reasons.get('other', why))})"
        )
    not_found = []
    for a in register.get("not_found", []) or []:
        if str(a.get("state", "")).upper() != st:
            continue
        status = str(a.get("status") or "")
        why = reasons.get(status, reasons.get("other", status))
        not_found.append(f"{a.get('agency')} ({int(a.get('bus_stops') or 0):,} bus stops; {why})")
    text = str(words["text"]).format(share=_pct(share), counted=f"{counted:,}", total=f"{total:,}")
    parts = [" ".join(text.split())]
    if not_read:
        parts.append(str(words["not_read"]).format(agencies=_join(not_read)))
    if not_found:
        parts.append(str(words["not_found"]).format(agencies=_join(not_found)))
    return {
        "id": "transit_coverage",
        "text": " ".join(parts),
        "share": share,
        "counted": counted,
        "total": total,
        "not_read": not_read,
        "not_found": not_found,
        "formula": f"{words.get('formula', '')} = {counted:,} / {total:,} = {_pct(share)}",
        "source": "pack transit_feeds; assumptions/transit_feeds.yaml (feeds, not_found)",
    }


def rent_fill_note(methods: Any, words: Mapping[str, Any]) -> dict[str, Any] | None:
    """The ADU card's sentence on how often the one-bedroom rent is a county-ratio fill.

    Args:
        methods: The pack tracts' ``median_rent_b1_method`` (tract, county_ratio, missing).
        words: ``data_notes.rent_fill`` of the cards file.
    """
    if methods is None or len(methods) == 0:
        return None
    m = methods.astype(str)
    total = len(m)
    filled = int((m == "county_ratio").sum())
    missing = int((m == "missing").sum())
    share = filled / total
    text = str(words["text"]).format(
        share=_pct(share), filled=f"{filled:,}", total=f"{total:,}", missing=f"{missing:,}"
    )
    return {
        "id": "rent_fill",
        "text": " ".join(text.split()),
        "share": share,
        "filled": filled,
        "missing": missing,
        "total": total,
        "formula": f"{words.get('formula', '')} = {filled:,} / {total:,} = {_pct(share)}",
        "source": "pack tracts (median_rent_b1_method)",
    }


def fit_measurement_note(fit: Mapping[str, Any], words: Mapping[str, Any]) -> dict[str, Any] | None:
    """The ADU card's label: the lot-fit table is an outside measurement, with its accuracy check.

    Args:
        fit: ``assumptions/calibration/adu_fit.yaml`` as read.
        words: ``data_notes.fit_measurement`` of the cards file.
    """
    prov = fit.get("provenance") or {}
    meas = prov.get("measurement") or {}
    if meas.get("kind") != "outside_measurement":
        return None
    samples = prov.get("samples") or []
    lots = sum(int(x.get("lots") or 0) for x in samples)
    places = _join([str(x.get("place")) for x in samples if x.get("place")])
    check = meas.get("accuracy_check") or {}
    drawn = int(check.get("lots_drawn") or 0)
    labelled = int(check.get("lots_labelled") or 0)
    text = str(words["text"]).format(
        measured_on=str(prov.get("measured_on", "")), lots=f"{lots:,}", places=places
    )
    parts = [" ".join(text.split())]
    if drawn:
        key = "accuracy_done" if labelled >= drawn else "accuracy_open"
        parts.append(
            " ".join(str(words[key]).format(drawn=f"{drawn:,}", labelled=f"{labelled:,}").split())
        )
    return {
        "id": "fit_measurement",
        "text": " ".join(parts),
        "label": str(meas.get("label", "")),
        "rebuilt_by_make_data": bool(meas.get("rebuilt_by_make_data", False)),
        "accuracy_check": {
            "status": check.get("status"),
            "lots_drawn": drawn,
            "lots_labelled": labelled,
        },
        "formula": str(words.get("formula", "")),
        "source": "assumptions/calibration/adu_fit.yaml",
    }


def data_notes(
    family: str,
    folder: Path | None,
    *,
    state: str,
    cfg: Mapping[str, Any] | None = None,
    register: Mapping[str, Any] | None = None,
    fit: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The plain notes the lever card adds for a reform: how thin an input is.

    Transit and parking: the share of bus stops whose schedules were counted (from the
    pack's ``transit_feeds``) and the agencies whose feeds were not read or not found
    (the feed register). ADU: the share of tracts whose one-bedroom rent is a county-ratio
    fill (the pack's ``tracts``) and the fit table's own label as an outside measurement
    with its accuracy check. Words from ``assumptions/cards.yaml`` (``data_notes``); no
    model number changes. A note whose input is missing is left out.
    """
    words = _words(cfg or load_cards())
    out: list[dict[str, Any]] = []
    tc = words.get("transit_coverage") or {}
    if family in (tc.get("reforms") or ()):
        from visionhousing.data.sources import transit as transit_src

        feeds = _pack_column(folder, "transit_feeds", ["bus_stops", "bus_stops_counted"])
        reg = register if register is not None else transit_src.load_feed_register()
        note = transit_coverage_note(feeds, reg, state, tc)
        if note:
            out.append(note)
    rf = words.get("rent_fill") or {}
    if family in (rf.get("reforms") or ()):
        tracts = _pack_column(folder, "tracts", ["median_rent_b1_method"])
        note = rent_fill_note(None if tracts is None else tracts["median_rent_b1_method"], rf)
        if note:
            out.append(note)
    fm = words.get("fit_measurement") or {}
    if family in (fm.get("reforms") or ()):
        from visionhousing.scenarios.adu import FIT_PATH

        data = fit if fit is not None else yaml.safe_load(FIT_PATH.read_text(encoding="utf-8"))
        note = fit_measurement_note(data or {}, fm)
        if note:
            out.append(note)
    return out


# ------------------------------------------------------------------ implementation


def _covers_place(jurisdiction: str, state: str, geoid: str) -> bool:
    """True when a record's jurisdiction is the state, or holds or lies inside ``geoid``."""
    if jurisdiction.isalpha():
        return jurisdiction == state
    if not geoid:
        return True  # state view: every local record of the state's pack
    return geoid.startswith(jurisdiction) or jurisdiction.startswith(geoid)


def _level(r: Any) -> str:
    if r.area_id:
        return "area"
    return {10: "municipality", 5: "county"}.get(len(r.jurisdiction), "state")


def _when(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _begin(r: Any) -> date | None:
    """First day a timeline record applies (``verified_on`` when its start is unknown)."""
    return getattr(r, "in_force_from", r.start)


def _step(r: Any) -> dict[str, Any]:
    return {
        "record_id": r.record_id,
        "status": r.status,
        "citation": r.citation,
        "start": _when(r.start),
        "start_unknown": bool(getattr(r, "start_unknown", False)),
        "end": _when(r.end),
        "verified_on": _when(r.verified_on),
        "sources": list(r.sources),
        "agency": r.agency,
        "note": " ".join(r.note.split()) if r.note else "",
        "court_status": r.court_status,
        "implementation_evidence": r.implementation_evidence,
    }


def _checked(group: Sequence[Any]) -> str | None:
    """The latest day any record of one provision was checked against its source.

    ``last_checked_on`` (a re-reading) where the record has one, else ``verified_on``.
    The card prints it beside the row, so a reader sees when the rule was read,
    not only the day the view was made.
    """
    days = [d for r in group if (d := getattr(r, "last_checked_on", None) or r.verified_on)]
    return _when(max(days)) if days else None


def _in_force_later(group: Sequence[Any], on: date) -> str | None:
    """The first day after ``on`` that a record of the provision puts it in force, if any.

    An enacted law that takes effect later carries its in-force record in the timeline
    (for example a session law and the code section it adds); the row names that day.
    """
    days = [
        d
        for r in group
        if r.status in IN_FORCE_STATUSES and (d := _begin(r)) is not None and d > on
    ]
    return _when(min(days)) if days else None


def implementation_rows(
    records: Iterable[Any],
    *,
    state: str,
    reforms: Sequence[str],
    geoid: str = "",
    on: date | None = None,
    state_fips: str = "",
    cfg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Implementation-status rows for a place: one row per provision and reform.

    Args:
        records: Law timeline records (:func:`visionhousing.law.timeline.load_timeline`).
            Only ``review: verified`` records count; a record verified after
            ``on`` is ignored.
        state: Two-letter state code.
        reforms: Reform keys (benchmark families).
        geoid: County (5) or municipality (10 digits); empty = the state and
            every local record in it.
        on: The date the row describes (default today).
        state_fips: The state's two-digit code (records written that way).
        cfg: The cards file.

    Returns:
        ``{"state", "geoid", "on", "rows", "none_text", "pending_note", "search_scope"}``
        (``search_scope``: how far the state-law search reached, for a state whose whole
        code could not be searched, else ``None``). Each
        row: ``provision_id``, ``reform``, ``housing_type``, ``jurisdiction``,
        ``level``, ``citation``, ``legal`` / ``local`` / ``permits`` (each
        ``{"state": done|missing|not_yet|..., "text", "record"}``), ``line``
        (the three texts joined with " · "), ``pending``, ``ended`` (no record
        of the provision is in force on ``on``: the card folds it under "Earlier
        rules"), ``checked_on`` (latest check of any of its records) and
        ``history`` (earlier records of the same provision, with their end
        dates). Rows are ordered by reform, then state before local, in force
        before pending.
    """
    cfg = (cfg or load_cards())["implementation"]
    on = on or date.today()
    types = cfg["housing_types"]
    words_legal, words_local, words_permit = (
        cfg["legal_words"], cfg["local_words"], cfg["permit_words"]
    )  # fmt: skip
    rows: list[dict[str, Any]] = []
    recs = [
        r
        for r in records
        if r.review == "verified" and (r.verified_on is None or r.verified_on <= on)
    ]
    for key in reforms:
        wanted = set(types.get(key, [key, "all"]))
        mine = [
            r
            for r in recs
            if r.housing_type in wanted
            and _covers_place(r.jurisdiction, state, geoid)
            and (r.jurisdiction.isalpha() or (state_fips and r.jurisdiction.startswith(state_fips)))
        ]
        groups: dict[str, list[Any]] = {}
        for r in mine:
            groups.setdefault(r.provision_id or r.record_id, []).append(r)
        for pid, group in sorted(groups.items()):
            group.sort(key=lambda r: (_begin(r) or date.min, LEGAL_ORDER.index(r.status)))
            live = [
                r
                for r in group
                if (_begin(r) is None or _begin(r) <= on) and (r.end is None or on < r.end)
            ]
            current = live[-1] if live else group[-1]
            ended = not live
            status = "ended" if ended else current.status
            if current.court_status == "stayed" and not ended:
                status = "stayed"
            is_law = status in IN_FORCE_STATUSES
            local = next(
                (r for r in reversed(group)
                 if r.status in ("locally_implemented", "practically_usable")),
                None,
            )  # fmt: skip
            permit = next((r for r in reversed(group) if r.status == "practically_usable"), None)
            local_has = local is not None or bool(current.implementation_evidence)
            if not is_law:
                lstate, pstate = "not_yet", "not_yet"
            else:
                lstate = "done" if local_has else "missing"
                pstate = "done" if permit is not None else "missing"
            legal_text = words_legal[status]
            if status == "enacted" and (starts := _in_force_later(group, on)):
                legal_text = cfg["enacted_from"].format(date=starts)
            legal = {"state": status, "text": legal_text, "record": _step(current)}
            local_step = {"state": lstate, "text": words_local[lstate],
                          "record": _step(local) if local is not None else None}  # fmt: skip
            permit_step = {"state": pstate, "text": words_permit[pstate],
                           "record": _step(permit) if permit is not None else None}  # fmt: skip
            line = (
                legal["text"]
                if not is_law
                else f"{legal['text']} · {local_step['text']} · {permit_step['text']}"
            )
            rows.append(
                {
                    "provision_id": pid,
                    "reform": key,
                    "housing_type": current.housing_type,
                    "jurisdiction": current.jurisdiction,
                    "level": _level(current),
                    "citation": current.citation,
                    "scope": current.scope,
                    "pending": status == "pending",
                    "lapsed": status == "lapsed",
                    "ended": ended,
                    "checked_on": _checked(group),
                    "legal": legal,
                    "local": local_step,
                    "permits": permit_step,
                    "line": line,
                    "history": [_step(r) for r in group if r is not current],
                }
            )
    rank = {"state": 0, "area": 1, "county": 2, "municipality": 3}
    rows.sort(
        key=lambda r: (
            list(reforms).index(r["reform"]),
            rank.get(r["level"], 4),
            r["pending"],
            r["citation"],
        )
    )
    return {
        "state": state,
        "geoid": geoid or None,
        "on": on.isoformat(),
        "reforms": list(reforms),
        "rows": rows,
        "none_text": cfg["none_text"],
        "pending_note": cfg["pending_note"],
        "search_scope": (cfg.get("search_scope") or {}).get(state),
        "source": _records_source(state),
    }


def _records_source(state: str) -> str:
    """The record files the rows come from: the state's own law file when it has one."""
    from visionhousing.law.states import STATES_DIR

    own = STATES_DIR / f"{state.lower()}.yaml"
    files = ["assumptions/law/timeline.yaml"]
    if state.isalpha() and own.is_file():
        files.insert(0, f"assumptions/law/states/{state.lower()}.yaml")
    return ", ".join(files)


# ------------------------------------------------------------------ endpoints

_GEOID = re.compile(r"^(\d{5}|\d{10})$")


LEVER_PART = "lever"
"""Name the default lever cards are kept under in the comparisons disk cache."""

LEVER_MEMORY_ITEMS = 64
"""Default lever cards also kept in the server's memory (each a few kilobytes)."""


class KeptLevers:
    """Rendered lever cards of default scenarios, in memory and in the comparisons disk cache.

    A default scenario is one with no assumption overrides and the central preset. The
    card is kept as the exact bytes the route sent, under the comparisons fingerprint
    (pack, calibration, ledger, code, engine and words assumption files, seed, draws;
    :func:`visionhousing.api.comparison_cache.fingerprint`) joined with the card's own
    stamp (the state folder's files and the settings files) and the variant list, one
    file per reform and per county-or-state:
    ``data/cache/comparisons/<ST>/<key>/lever_<reform>[_<county>].json.gz``. A changed
    input changes the key, so an old card is never read. With the disk cache off, the
    memory copy still spares a second ask. Anything else (overrides, another preset) is
    computed as before and never kept.
    """

    def __init__(self) -> None:
        from collections import OrderedDict

        self.memory: OrderedDict[tuple[str, str, str], bytes] = OrderedDict()

    @staticmethod
    def place(
        ctx: Any, req: Any, key: str, county: str | None, names: Sequence[str], files: str
    ) -> tuple[str, str, str] | None:
        """``(state, key, part)`` of a default scenario's card; ``None`` for any other."""
        import hashlib
        import json

        from visionhousing.api.comparison_cache import fingerprint

        if req.overrides or req.preset != "central":
            return None
        shared = fingerprint(ctx, seed=req.seed, draws=req.draws, words=True)
        raw = json.dumps({"shared": shared, "card": files, "variants": list(names)},
                         sort_keys=True, separators=(",", ":"))  # fmt: skip
        part = f"{LEVER_PART}_{key}" + (f"_{county}" if county is not None else "")
        return str(ctx.state), hashlib.sha256(raw.encode()).hexdigest()[:32], part

    def load(self, where: tuple[str, str, str] | None) -> bytes | None:
        """The kept bytes, from memory, else from disk (then also kept in memory)."""
        from visionhousing.api.comparison_cache import default_cache

        if where is None:
            return None
        if where in self.memory:
            self.memory.move_to_end(where)
            return self.memory[where]
        cache = default_cache()
        hit = cache.load(*where) if cache is not None else None
        if hit is None or not isinstance(hit.get("value"), str):
            return None
        body = hit["value"].encode("utf-8")
        self._remember(where, body)
        return body

    def save(self, where: tuple[str, str, str] | None, body: bytes) -> None:
        """Keep a freshly rendered card (memory always, disk when the cache is on)."""
        from visionhousing.api.comparison_cache import default_cache

        if where is None:
            return
        self._remember(where, body)
        cache = default_cache()
        if cache is not None:
            state, _shared, part = where
            cache.save(*where, {"state": state, "part": part}, body.decode("utf-8"))

    def _remember(self, where: tuple[str, str, str], body: bytes) -> None:
        self.memory[where] = body
        self.memory.move_to_end(where)
        while len(self.memory) > LEVER_MEMORY_ITEMS:
            self.memory.popitem(last=False)


def register(
    app: FastAPI,
    *,
    api: str,
    error: Callable[[int, str, str], Exception],
    context: Callable[[str], Any],
    execute: Callable[[Any], tuple[str, Any]],
    timed: Callable[[str, Any], Any],
    folder: Callable[[str], Path] | None = None,
) -> None:
    """Add the three card endpoints to ``app`` (before its catch-all ``/api/v1/...`` route).

    Args:
        app: The FastAPI app.
        api: The address prefix (``/api/v1``).
        error: Makes the app's JSON error: ``error(status, code, message)``.
        context: State code to its loaded context (raises the app's errors).
        execute: Scenario request to ``(cache key, Result)`` (cached).
        timed: Runs a job on the pool within the time limit.
        folder: State code to its data folder (for county names).
    """

    def reply(body: Any) -> Response:
        return Response(body if isinstance(body, bytes) else service.dumps(body),
                        media_type="application/json")  # fmt: skip

    kept_levers = KeptLevers()

    def code(st: str) -> str:
        c = st.upper()
        if len(c) != 2 or not c.isalpha():
            raise error(400, "invalid_state", "state must be a two-letter code")
        return c

    def check_query(request: Request) -> dict[str, str]:
        if len(request.url.query) > LIMITS["query_chars"]:
            raise error(400, "query_too_long", "the address is too long")
        return dict(request.query_params)

    @app.get(f"{api}/confidence/{{st}}")
    def confidence(st: str) -> Response:
        """Baseline performance and reform evidence, side by side (never merged)."""
        return reply(confidence_payload(code(st)))

    @app.get(f"{api}/lever/{{st}}")
    def lever(st: str, request: Request) -> Response:
        """The counterfactual lever card for one reform (state, or one county)."""
        from visionhousing.engine.registry import get_reform
        from visionhousing.grades import grade_run

        params = check_query(request)
        county = params.pop("county", None)
        if "reforms" in params:
            params["r"] = params.pop("reforms")
        keys = [k for k in params.get("r", "").split(",") if k]
        if len(keys) != 1:
            raise error(400, "invalid_query", "name exactly one reform in r")
        try:
            req = scenario_from_query(params, st)
        except ScenarioError as exc:
            raise error(400, "invalid_query", str(exc)) from None
        except ValidationError as exc:
            message = "; ".join(str(e["msg"]) for e in exc.errors())
            raise error(400, "invalid_query", message) from None
        refused = require_default_sampling(req)
        if refused:
            raise error(400, "default_sampling_only", refused)
        key = keys[0]
        try:
            family = get_reform(key).family
        except KeyError:
            raise error(404, "reform_not_found", f"no reform {key[:32]!r}") from None
        if county is not None and not re.match(r"^\d{5}$", county):
            raise error(400, "invalid_county", "county must be a 5-digit code")
        ctx = context(req.state)
        names = (load_cards()["lever"]["reforms"].get(family) or {}).get("variants") or []
        # The reply also depends on files the engine run does not read (the cards, plausibility,
        # variants and grades settings, and the state's grade inputs), so their stamp is in
        # the key: an edited file is never answered from an old reply.
        files = stamp(folder(ctx.state)) if folder is not None else stamp(ROOT / "assumptions")
        kept = kept_levers.place(ctx, req, key, county, names, files)
        hit = kept_levers.load(kept)
        if hit is not None:  # a default scenario's card, kept: nothing runs
            return reply(hit)
        base = {"overrides": req.overrides, "preset": req.preset, "seed": req.seed,
                "draws": req.draws, "explain": False}  # fmt: skip
        bkey, bench = execute(RunRequest(state=req.state, reforms=[key], **base))
        if county is not None and county not in bench.county_ids:
            raise error(404, "county_not_found", f"no county {county} in {ctx.state}")
        runs = {}
        for name in names:
            _vk, runs[name] = execute(
                RunRequest(state=req.state, reforms={key: {"variant": name}}, **base)
            )

        def render() -> bytes:
            level = "county" if county is not None else "state"
            graded = grade_run(ctx, bench, level, keys=[key],
                               counties=None if county is None else [county])  # fmt: skip
            g = (graded.get("grades") if county is None
                 else (graded.get("counties") or {}).get(county)) or {}  # fmt: skip
            cname = None
            if county is not None and folder is not None:
                cname = service._county_facts(folder(ctx.state)).get(county, {}).get("name")
            notes = data_notes(family, folder(ctx.state) if folder is not None else None,
                               state=ctx.state)  # fmt: skip
            body = lever_payload(key, bench, runs, grade=g.get(key), county=county,
                                 county_name=cname, notes=notes)  # fmt: skip
            body["state"] = ctx.state
            return service.dumps(body)

        body = timed(Runner.key("lever", bkey, tuple(names), county, files), render)
        kept_levers.save(kept, body)
        return reply(body)

    @app.get(f"{api}/implementation/{{st}}")
    def implementation(st: str, request: Request) -> Response:
        """Implementation-status rows for a place and reform, with sources and dates."""
        from visionhousing.law.states import state_records

        params = check_query(request)
        unknown = sorted(set(params) - {"r", "geoid", "on"})
        if unknown:
            raise error(400, "invalid_query", f"unknown query fields {unknown[:5]}")
        state = code(st)
        geoid = params.get("geoid", "")
        if geoid and not _GEOID.match(geoid):
            raise error(400, "invalid_place", "geoid must be a 5-digit county or 10-digit place")
        keys = [k for k in params.get("r", "").split(",") if k] or list(BENCHMARKS)
        bad = [k for k in keys if k not in BENCHMARKS]
        if bad:
            raise error(400, "invalid_reform", f"r must be benchmark reforms; got {bad[:3]}")
        on = None
        if params.get("on"):
            try:
                on = date.fromisoformat(params["on"])
            except ValueError:
                raise error(400, "invalid_date", "on must be a date (YYYY-MM-DD)") from None
        fips = _state_fips(state)
        if geoid and fips and not geoid.startswith(fips):
            raise error(404, "place_not_found", f"{geoid} is not in {state}")
        return reply(
            # The state's own law file (assumptions/law/states/<st>.yaml) and timeline.yaml.
            implementation_rows(state_records(state, fips), state=state, reforms=keys,
                                geoid=geoid, on=on, state_fips=fips)
        )  # fmt: skip


def _state_fips(state: str) -> str:
    """The state's two-digit code (empty for Testland or an unknown state)."""
    from visionhousing.data.sources import STATE_FIPS

    return STATE_FIPS.get(state, "")


# ------------------------------------------------------------------ command line


def warm_levers(
    state: str,
    *,
    seed: int = 0,
    draws: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, str]:
    """Ask for the state-level lever card of every reform with variants, so each is kept.

    The cards go through the app's own route in memory, so the kept bytes are exactly
    what a later call is answered with. Returns reform key to ``"kept"`` or the error.

    Raises:
        RuntimeError: The comparisons disk cache is off or its folder is not there.
    """
    from urllib.parse import urlencode

    from visionhousing.api import create_app
    from visionhousing.api.answers import app_caller
    from visionhousing.api.comparison_cache import default_cache
    from visionhousing.engine.registry import get_reform
    from visionhousing.ledger import DEFAULT_DRAWS

    store = default_cache()
    if store is None or not store.available():
        raise RuntimeError(
            "the comparisons disk cache is off or its folder is not there "
            "(check VISIONHOUSING_COMPARISONS_DIR and that data/cache's drive is mounted)"
        )
    say = progress or (lambda _m: None)
    code = state.upper()
    reforms = load_cards()["lever"]["reforms"]
    keys = [k for k in BENCHMARKS if (reforms.get(get_reform(k).family) or {}).get("variants")]
    app = create_app(workers=1, any_sampling=True)
    call = app_caller(app)
    status: dict[str, str] = {}
    try:
        for key in keys:
            query = urlencode({"r": key, "seed": seed, "draws": draws or DEFAULT_DRAWS})
            code_, raw = call("GET", f"/api/v1/lever/{code}?{query}", None)
            status[key] = "kept" if code_ == 200 else f"error {code_}: {raw[:200].decode()}"
            say(f"lever {code} {key}: {status[key]}")
    finally:
        getattr(app, "fastapi", app).state.runner.shutdown()
    return status


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m visionhousing.api.cards --state ST``: keep the state's lever cards.

    It then keeps the state's plausibility cards too
    (:func:`visionhousing.api.intake.warm_plausibility`), so ``make warm``, whose last
    step this is, leaves every slow card of the default scenario on disk.
    """
    import argparse
    import sys

    from visionhousing.api.intake import warm_plausibility

    p = argparse.ArgumentParser(description="Keep a state's default lever cards on disk.")
    p.add_argument("--state", default="PA", help="state code (default PA)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--draws", type=int, default=None)
    args = p.parse_args(list(argv) if argv is not None else None)
    try:
        status = warm_levers(args.state, seed=args.seed, draws=args.draws, progress=print)
    except (RuntimeError, FileNotFoundError, KeyError, ValueError) as err:
        print(f"lever cards: {err}", file=sys.stderr)
        return 1
    ok = all(v == "kept" for v in status.values())
    if args.seed == 0 and args.draws is None:  # the plausibility card has the default only
        try:
            kept = warm_plausibility(args.state, progress=print)
        except (RuntimeError, FileNotFoundError, KeyError, ValueError) as err:
            print(f"plausibility cards: {err}", file=sys.stderr)
            return 1
        ok = ok and all(v == "kept" for v in kept.values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
