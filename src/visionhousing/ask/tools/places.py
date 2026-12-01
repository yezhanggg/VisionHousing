"""Ask tools for places: a place profile, the context layer, and the county model.

Plain-language summary
----------------------
``get_place_profile``
    Finds a county or tract by name or code (``GET /places/{st}?q=``) and reads its profile
    (``GET /profile/{st}/{geoid}``): each section's one-line summary, or one section's facts
    with their period and source. Two places with the same name: the result lists both and
    tells the assistant to ask which one.
``get_place_context``
    ``GET /states/{st}/context``: background measures of the state or one county (homes per
    resident, rents, migration, jobs at large firms, ...) with period, formula and source.
    Context only: none of it enters an estimate, and the result says so.
``get_county_model``
    ``GET /context/county-model``: the national county model's likely range for the state
    (and its rate for one county), beside the shipped baseline. A check on the baseline,
    never the estimate; every result says so.

These tools read the project's tract, county and state measures only. There is no owner,
parcel or address in any of them.
"""

from __future__ import annotations

import re
from typing import Any

from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, fact, not_found
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.explain.numbers import DISPLAY_SIG, show

__all__ = ["EXECUTORS", "get_county_model", "get_place_context", "get_place_profile"]

_GEOID = re.compile(r"^(\d{5}|\d{11})$")


def _find_place(tc: ToolContext, state: str, name: str) -> tuple[list[dict], dict | None]:
    """Places whose name or code contains ``name`` (counties first, then tracts)."""
    found: list[dict] = []
    for level in ("county", "tract"):
        body, failed = c.fetch(tc, f"/places/{state}", q=name, level=level, limit=10)
        if failed is not None:
            return [], failed
        found = [c.obj(p) for p in c.lst(body.get("places"))]
        exact = [p for p in found if str(p.get("name", "")).lower() == name.lower()]
        if exact or found:
            return exact or found, None
    return found, None


def get_place_profile(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """A county or tract profile: section summaries, or one section's facts."""
    state = args["state"]
    place = str(args.get("place") or "").strip()
    if not place:
        return not_found(notes=[c.word("place_needed")])
    if _GEOID.match(place):
        geoid = place
    else:
        found, failed = _find_place(tc, state, place[:60])
        if failed is not None:
            return failed
        if not found:
            return not_found(notes=[c.word("no_place", place=place[:60], state=state)])
        if len(found) > 1:
            facts = [
                c.text_fact(
                    c.word("candidate"),
                    f"{p.get('name')} ({p.get('geoid')})",
                    record_id=f"places.{p.get('geoid')}",
                )
                for p in found[:8]
            ]
            return envelope("ok", facts=facts, how_to_answer=[c.word("ask_which")])
        geoid = str(found[0].get("geoid"))
    body, failed = c.fetch(tc, f"/profile/{state}/{geoid}")
    if failed is not None:
        return failed
    wanted = c.clean_key(args.get("section"))
    facts, notes = [], [c.word("profile_of", name=body.get("name"), geoid=geoid)]
    sections = [c.obj(s) for s in c.lst(body.get("sections"))]
    for s in sections:
        key = str(s.get("key") or "")
        if wanted and key != wanted:
            continue
        if not wanted:
            if c.text(s.get("summary")):
                facts.append(
                    c.text_fact(
                        str(s.get("title") or key),
                        c.text(s.get("summary")),
                        record_id=f"profile.{geoid}.{key}",
                    )
                )
            continue
        for f in c.lst(s.get("facts")):
            f = c.obj(f)
            if f.get("text") in (None, ""):
                continue
            row = c.text_fact(
                str(f.get("label") or f.get("id")),
                str(f["text"]),
                record_id=f"profile.{geoid}.{f.get('id')}",
                unit=f.get("unit") if isinstance(f.get("unit"), str) else None,
                period=str(f.get("year")) if f.get("year") else None,
                source_ids=[f["source"]] if f.get("source") else [],
            )
            if f.get("range_text"):
                row["shown"] = f"{f['text']} ({f['range_text']})"
            facts.append(row)
    if wanted and not facts:
        keys = ", ".join(str(s.get("key")) for s in sections)
        return not_found(notes=[c.word("unknown_section", keys=keys)])
    srcs = c.obj(body.get("sources"))
    sources = [
        {
            "id": sid,
            "title": f"{c.obj(v).get('name')} ({c.obj(v).get('publisher')})",
            "url": c.obj(v).get("url"),
            "date": None,
        }
        for sid, v in srcs.items()
        if sid in c.fact_source_ids(facts)
    ]
    how = [c.word("profile_rule")]
    if body.get("synthetic"):
        how.append(c.word("synthetic"))
    return envelope("ok", facts=facts, sources=sources, notes=notes, how_to_answer=how)


def get_place_context(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Background measures of a state or one county (never in the estimate)."""
    state = args["state"]
    county, failed = c.county_code(tc, state, args.get("county"))
    if failed is not None:
        return failed
    body, failed = c.fetch(tc, f"/states/{state}/context")
    if failed is not None:
        return failed
    if body.get("status") != "ok":
        return not_found(notes=[c.text(body.get("message")) or c.word("context_not_built")])
    level = "county" if county else "state"
    values = c.obj(c.obj(body.get("values")).get(level))
    facts, sources = [], {}
    for ind in c.lst(body.get("indicators")):
        ind = c.obj(ind)
        iid = str(ind.get("id"))
        col = c.obj(values.get(iid))
        geoids = c.lst(col.get("geoid"))
        at = geoids.index(county) if county and county in geoids else (0 if not county else None)
        if at is None or at >= len(c.lst(col.get("text"))):
            continue
        shown = c.lst(col.get("text"))[at]
        if shown in (None, ""):
            continue
        rng = c.lst(col.get("range_text"))
        ids = [
            s for s in (c.lst(col.get("source_ids"))[at : at + 1] or [[]])[0] if isinstance(s, str)
        ]
        facts.append(
            c.text_fact(
                str(ind.get("title") or iid),
                str(shown),
                record_id=f"context.{level}.{county or state}.{iid}",
                unit=ind.get("unit"),
                period=(c.lst(col.get("period"))[at : at + 1] or [None])[0],
                formula=ind.get("formula"),
                source_ids=ids,
            )
        )
        if rng and at < len(rng) and rng[at]:
            facts[-1]["shown"] = f"{shown} ({rng[at]})"
        for s in c.lst(ind.get("sources")):
            s = c.obj(s)
            if s.get("id"):
                sources[s["id"]] = {
                    "id": s["id"],
                    "title": f"{s.get('name')} ({s.get('publisher')})",
                    "url": s.get("url"),
                    "date": None,
                }
    if not facts:
        return not_found(notes=[c.word("no_context", where=county or state)])
    notes = [x for x in (c.text(body.get("banner")),) if x]
    return envelope(
        "ok",
        facts=facts,
        sources=list(sources.values()),
        notes=notes,
        how_to_answer=[c.word("context_rule")],
    )


def _period(body: dict) -> str | None:
    """The county model's target years as the payload states them ("2027-2031")."""
    years = c.lst(c.obj(body.get("edition")).get("target_years"))
    return f"{years[0]}-{years[-1]}" if len(years) == 2 else None


def _rate_text(v: float) -> str:
    """A county-model rate as the county atlas writes it: the payload's own decimals.

    The payload rounds every rate to ``payload.rate_decimals`` of
    ``assumptions/context/county_model.yaml``, and the atlas shows exactly that many decimals
    ("2.10", not "2.1"); the tool reads the same setting, so its digits follow the screen.
    """
    from visionhousing.context.county_model.settings import load_settings as cm_settings

    digits = int(cm_settings()["payload"]["rate_decimals"])
    return f"{v:,.{digits}f}"


def _homes_unit() -> str | None:
    """The engine's outcome unit (``measure.unit`` of ``assumptions/outcome.yaml``).

    The county model's state range counts the same homes as the shipped baseline, whose
    records carry this unit; reading it keeps the tool's text in step with the screens.
    """
    from visionhousing.engine.outcome import load_rules

    unit = c.obj(load_rules().get("measure")).get("unit")
    return unit if isinstance(unit, str) and unit else None


def _col(table: dict, name: str, i: int) -> Any:
    col = c.lst(table.get(name))
    return col[i] if i < len(col) else None


def get_county_model(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The county model's range for a state (and one county), beside the shipped baseline."""
    state = str(args.get("state") or "").upper()
    county, failed = c.county_code(tc, state, args.get("county"))
    if failed is not None:
        return failed
    how = [c.word("county_model_rule")]
    body, failed = c.fetch(tc, "/context/county-model", county=county or None)
    if failed is not None:
        failed["how_to_answer"] = how
        return failed
    if body.get("status") != "ok":
        return {
            **not_found(notes=[c.text(body.get("message")) or c.word("county_model_off")]),
            "how_to_answer": how,
        }
    if c.text(body.get("first_line")):
        how.append(c.text(body.get("first_line")))
    unit = str(body.get("unit") or "")  # the payload's rate unit, in its own words
    what = c.text(body.get("target_label")) or unit
    period = _period(body)
    facts, notes = [], []
    states = c.obj(body.get("states"))
    codes = c.lst(states.get("code"))
    if state and state in codes:
        i = codes.index(state)
        rec = {q: _col(states, q, i) for q in ("p10", "p50", "p90")}
        homes = _homes_unit()
        if all(isinstance(rec[q], int | float) for q in rec):
            facts.append(
                c.fact_from_record(
                    {**rec, "unit": homes} if homes else rec,
                    record_id=f"county_model.states.{state}",
                    label=c.word("cm_state_label", name=_col(states, "name", i)),
                    period=period,
                )
            )
        rate = {q: _col(states, f"rate_{q}", i) for q in ("p10", "p50", "p90")}
        if all(isinstance(rate[q], int | float) for q in rate):
            shown = {q: _rate_text(rate[q]) for q in rate}
            facts.append(
                fact(
                    c.word("cm_rate_label", name=_col(states, "name", i), what=what),
                    record_id=f"county_model.states.{state}.rate",
                    shown=c.range_text(shown),
                    unit=unit,
                    period=period,
                    **rate,
                )
            )
        for b in c.lst(body.get("beside")):
            b = c.obj(b)
            if b.get("state") == state:
                shipped = c.obj(b.get("shipped"))
                f = c.fact_from_record(
                    {**shipped, "unit": homes} if homes else shipped,
                    record_id=f"county_model.beside.{state}.shipped",
                    label=c.word("cm_shipped_label"),
                    period=period,
                )
                if f:
                    facts.append(f)
                notes += [str(s) for s in c.lst(b.get("sentences"))]
                notes.append(c.word("cm_run", run_id=b.get("run_id")))
    elif state and not county:
        return {**not_found(notes=[c.word("cm_no_state", state=state)]), "how_to_answer": how}
    if county:
        counties = c.obj(body.get("counties"))
        fips = c.lst(counties.get("fips"))
        if county not in fips:
            return {
                **not_found(notes=[c.word("cm_no_county", county=county)]),
                "how_to_answer": how,
            }
        i = fips.index(county)
        rate = {q: _col(counties, q, i) for q in ("p10", "p50", "p90")}
        name = _col(counties, "name", i)
        if all(isinstance(rate[q], int | float) for q in rate):
            shown = {q: _rate_text(rate[q]) for q in rate}
            facts.append(
                fact(
                    c.word("cm_rate_label", name=name, what=what),
                    record_id=f"county_model.counties.{county}",
                    shown=c.range_text(shown),
                    unit=unit,
                    period=period,
                    **rate,
                )
            )
        for name_col, label in (
            ("shipped_rule", "cm_shipped_rate"),
            ("past_error", "cm_past_error"),
        ):
            v = _col(counties, name_col, i)
            if isinstance(v, int | float):
                facts.append(
                    fact(
                        c.word(label, name=name),
                        value=v,
                        record_id=f"county_model.counties.{county}.{name_col}",
                        shown=show(v, "share", DISPLAY_SIG)
                        if name_col == "past_error"
                        else f"{_rate_text(v)} {c.text(body.get('unit_short'))}".strip(),
                        unit=None if name_col == "past_error" else unit,
                    )
                )
        if _col(counties, "thin", i):
            notes.append(c.text(c.obj(body.get("counties_meta")).get("thin_text")))
    named = c.text(body.get("named_model_text"))
    if named:
        notes.append(named)
    notes += [str(x) for x in c.lst(c.obj(body.get("scores")).get("sentences"))[:2]]
    sources = [
        {
            "id": s.get("id"),
            "title": f"{s.get('name')} ({s.get('publisher')})",
            "url": None,
            "date": None,
        }
        for s in (c.obj(x) for x in c.lst(body.get("sources")))
        if s.get("id")
    ]
    for f in facts:
        f["source_ids"] = [s["id"] for s in sources]
    if not facts:
        return {**not_found(notes=[c.word("cm_no_state", state=state or "")]), "how_to_answer": how}
    how += [str(x) for x in c.lst(body.get("limits"))[:1]]
    return envelope("ok", facts=facts, sources=sources, notes=notes, how_to_answer=how)


EXECUTORS = {
    "get_place_profile": c.tool(get_place_profile),
    "get_place_context": c.tool(get_place_context),
    "get_county_model": c.tool(get_county_model),
}
