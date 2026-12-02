"""Ask tools for results: one reform's likely range, a comparison, and the baseline.

Plain-language summary
----------------------
``get_reform_result``
    Runs ``POST /run`` for the reform (or the five-reform ``package``, or ``baseline``) with
    the assumptions and housing cycle on screen, and copies the records the result screen
    shows: homes added and change from the baseline for each reform, the package and the
    baseline, each with its shown text, P10 / P50 / P90, formula, assumption ids and source
    ids; the headline sentence; each reform's effect word and why. With ``county`` it reads
    ``GET /states/{st}/counties/{fips}`` for the same scenario instead.
``compare_reforms``
    ``POST /compare`` for two to six reforms (each alone, and together) and, for the
    benchmarks, the paired win shares of ``GET /states/{st}/comparisons?part=ranking``
    ("A adds more than B in X% of the modeled draws"). It never subtracts two ranges.
``get_baseline``
    ``GET /states/{st}/summary`` (the baseline's likely range, state and counties),
    ``/permit-years`` (homes permitted in the last years) and ``/validation`` (which rule the
    baseline uses and how it did on past years).

Every number is the engine's; these functions copy and label.
"""

from __future__ import annotations

from typing import Any

from visionhousing.api.answers import not_measured_of, scenario_query, scope_of
from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, not_found
from visionhousing.ask.tools.registry import ToolContext

__all__ = ["EXECUTORS", "compare_reforms", "get_baseline", "get_reform_result"]


def _known_reforms(tc: ToolContext) -> tuple[dict[str, str] | None, dict[str, Any] | None]:
    """Reform key -> title, from ``GET /reforms``."""
    body, failed = c.fetch(tc, "/reforms")
    if failed is not None:
        return None, failed
    return {
        r["key"]: str(r.get("title") or r["key"])
        for r in c.lst(body.get("reforms"))
        if isinstance(r, dict) and isinstance(r.get("key"), str)
    }, None


def _reforms_for(arg: Any, known: dict[str, str]) -> list[str] | None:
    """The reform list a ``reform`` input names (``package``, ``baseline`` or one key)."""
    key = c.clean_key(arg)
    if key == "package":
        return list(c.BENCHMARKS)
    if key in ("baseline", "no_reform", "none"):
        return []
    return [key] if key in known else None


def _reform_facts(run: dict[str, Any], keys: list[str], period: str | None) -> list[dict]:
    """The result screen's records: the package (several reforms), each reform, the baseline.

    The first record keeps its formula and ids in full; later ones that repeat the same
    inputs are slimmed (their record ids still name the full records).
    """
    numbers = c.obj(c.obj(run.get("explanation")).get("numbers"))

    def rec(rid: str) -> dict | None:
        return c.fact_from_record(c.obj(numbers.get(rid)), record_id=rid, period=period)

    facts: list[dict | None] = []
    if len(keys) > 1:
        facts += [
            c.slim(rec("package.combined"), formula=True, source_ids=True),
            c.slim(rec("package.pct_change")),
        ]
        facts += [c.slim(rec(f"reform_results.{k}.added")) for k in keys]
    else:
        for k in keys:
            facts += [
                rec(f"reform_results.{k}.added"),
                c.slim(rec(f"reform_results.{k}.pct_change")),
            ]
    facts.append(c.slim(rec("baseline"), assumption_ids=True, source_ids=True))
    return [f for f in facts if f]


def get_reform_result(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The likely range of homes a reform adds (state, or one county with ``county``)."""
    state = args["state"]
    known, failed = _known_reforms(tc)
    if failed is not None:
        return failed
    keys = _reforms_for(args.get("reform"), known)
    if keys is None:
        return not_found(notes=[c.word("unknown_reform", keys=", ".join(sorted(known)))])
    sc = c.scenario(tc, state, keys)
    run_key = c.scenario_key(sc)
    county, failed = c.county_code(tc, state, args.get("county"))
    if failed is not None:
        return failed
    if county:
        return _county_result(tc, sc, county, run_key)
    run, failed = c.fetch(tc, "/run", c.run_body(sc))
    if failed is not None:
        return failed
    expl = c.obj(run.get("explanation"))
    period = c.text(expl.get("span")) or c.period()
    facts = _reform_facts(run, keys, period)
    head = c.text(c.obj(expl.get("headline")).get("sentence"))
    if head:
        facts.insert(
            0,
            c.text_fact(c.word("headline_label"), head, record_id="explanation.headline.sentence"),
        )
    how = [c.word("range_rule")]
    notes = c.scenario_notes(sc)
    for k in keys:
        verdict = c.obj(c.obj(expl.get("verdicts")).get(k))
        if verdict.get("word"):
            facts.append(
                c.text_fact(
                    c.word("verdict_label", title=verdict.get("title") or k),
                    verdict["word"],
                    record_id=f"explanation.verdicts.{k}.word",
                )
            )
            why = c.text(verdict.get("why"))
            if why:
                notes.append(why)
        mark = not_measured_of(run, k)
        if mark:
            how.append(
                c.word(
                    "not_measured",
                    title=mark.get("title") or k,
                    text=mark.get("text") or mark.get("reason") or "",
                )
            )
        scope = scope_of(run, k)
        if scope.get("text"):
            notes.append(scope["text"])
    if not keys:
        how.append(c.word("baseline_only"))
    ids = c.fact_source_ids(facts)
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(run, run_key),
        sources=c.run_sources(run, ids),
        notes=notes,
        how_to_answer=how,
    )


def _county_result(tc: ToolContext, sc: dict, county: str, run_key: str) -> dict[str, Any]:
    """One county's baseline, each reform and the package, from the county address."""
    path = f"/states/{sc['state']}/counties/{county}?{scenario_query(sc)}"
    body, failed = c.fetch(tc, path)
    if failed is not None:
        return failed
    name = str(body.get("name") or county)
    span = c.period()
    facts = []
    for k, rr in c.obj(body.get("reforms")).items():
        f = c.fact_from_record(
            c.obj(c.obj(rr).get("added")),
            record_id=f"counties.{county}.reforms.{k}.added",
            period=span,
        )
        if f:
            facts.append(f)
    if len(sc["reforms"]) > 1:
        f = c.fact_from_record(
            c.obj(body.get("package")), record_id=f"counties.{county}.package", period=span
        )
        if f:
            facts.append(f)
    base = c.fact_from_record(
        c.obj(body.get("baseline")), record_id=f"counties.{county}.baseline", period=span
    )
    if base:
        facts.append(base)
    notes = [c.word("county_named", name=name, county=county), *c.scenario_notes(sc)]
    notes += [v for v in c.obj(body.get("notes")).values() if isinstance(v, str) and v]
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(body, run_key),
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=[c.word("range_rule"), c.word("county_level")],
    )


def compare_reforms(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Two to six reforms side by side, and the paired win shares of the benchmarks."""
    state = args["state"]
    known, failed = _known_reforms(tc)
    if failed is not None:
        return failed
    raw = args.get("reforms")
    raw = raw if isinstance(raw, list) else str(raw or "").split(",")
    keys = list(dict.fromkeys(c.clean_key(r) for r in raw if c.clean_key(r)))
    unknown = [k for k in keys if k not in known]
    if unknown or not 2 <= len(keys) <= 6:
        return not_found(notes=[c.word("compare_input", keys=", ".join(sorted(known)))])
    sc = c.scenario(tc, state, keys)
    body, failed = c.fetch(tc, "/compare", c.run_body(sc))
    if failed is not None:
        return failed
    col = c.obj(c.lst(body.get("columns"))[0] if c.lst(body.get("columns")) else {})
    span = c.period()
    facts = []
    for k in keys:
        rr = c.obj(c.obj(col.get("reform_results")).get(k))
        f = c.fact_from_record(
            c.obj(rr.get("added")),
            record_id=f"compare.{k}.added",
            label=c.word("alone_label", title=rr.get("title") or k),
            period=span,
        )
        if f:
            facts.append(c.slim(f, source_ids=True))
    pkg = c.fact_from_record(
        c.obj(c.obj(col.get("package")).get("combined")),
        record_id="compare.package.combined",
        label=c.word("together_label"),
        period=span,
    )
    if pkg:
        facts.append(c.slim(pkg, formula=True))
    notes = c.scenario_notes(sc)
    benchmarks = [k for k in keys if k in c.BENCHMARKS]
    if len(benchmarks) >= 2:
        rk, failed = c.fetch(tc, f"/states/{state}/comparisons", part="ranking")
        ranking = c.obj(c.obj(rk).get("ranking"))
        for i, pair in enumerate(c.lst(ranking.get("pairs"))):
            pair = c.obj(pair)
            if pair.get("higher") in benchmarks and pair.get("lower") in benchmarks:
                facts.append(
                    c.text_fact(
                        c.word("pair_label", higher=pair["higher"], lower=pair["lower"]),
                        c.text(pair.get("text")),
                        record_id=f"comparisons.ranking.pairs.{i}",
                        # The paired share is read at the benchmark: it rests on the ranking
                        # card's own id, not on the inputs its cases pin (which grew with
                        # ranking.always and would crowd pairs out of the size limit).
                        assumption_ids=[
                            a
                            for a in c.lst(ranking.get("assumption_ids"))
                            if str(a).startswith("comparisons.")
                        ],
                    )
                )
        if failed is not None:
            notes.append(c.word("ranking_missing"))
    if sc["overrides"] or sc["preset"] != "central":
        notes.append(c.word("ranking_central_only"))
    run = c.run_info(
        {**col, "state": body.get("state"), "seed": body.get("seed"), "draws": body.get("draws")},
        "+".join(keys),
    )
    return envelope(
        "ok",
        facts=facts,
        run=run,
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=[c.word("range_rule"), c.word("compare_rule")],
    )


def get_baseline(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The no-change baseline: its likely range, recent permits and how it did on past years."""
    state = args["state"]
    row, failed = c.state_row(tc, state)
    if failed is not None:
        return failed
    county, failed = c.county_code(tc, state, args.get("county"))
    if failed is not None:
        return failed
    body, failed = c.fetch(tc, f"/states/{state}/summary")
    if failed is not None:
        return failed
    facts, notes = [], []
    if county:
        hit = next((x for x in c.lst(body.get("counties")) if c.obj(x).get("fips") == county), None)
        if hit is None:
            return not_found(notes=[c.word("county_not_in_state", county=county, state=state)])
        f = c.fact_from_record(
            c.obj(hit.get("baseline")), record_id=f"baseline_counties.{county}", period=c.period()
        )
        if f:
            facts.append(f)
        notes.append(c.word("county_named", name=hit.get("name"), county=county))
    f = c.fact_from_record(c.obj(body.get("baseline")), record_id="baseline", period=c.period())
    if f:
        facts.append(f)
    card = c.obj(body.get("baseline_card"))
    for k in ("sentence", "summary", "text"):
        if c.text(card.get(k)):
            notes.append(c.text(card.get(k)))
            break
    years, _ = c.fetch(tc, f"/states/{state}/permit-years")
    past = [c.obj(x) for x in c.lst(c.obj(years).get("state_past"))][-3:]
    for x in past:
        if x.get("shown"):
            facts.append(
                c.text_fact(
                    c.word("permits_year", year=x.get("year")),
                    x["shown"],
                    record_id=f"permit_years.state_past.{x.get('year')}",
                    source_ids=c.lst(c.obj(years).get("source_ids")),
                )
            )
    val, _ = c.fetch(tc, "/validation", state=state)
    view = c.obj(c.obj(val).get("contest_view"))
    if view.get("used_name"):
        facts.append(
            c.text_fact(
                c.word("rule_label"), view["used_name"], record_id="validation.contest_view.used"
            )
        )
    if view.get("used_text"):
        facts.append(
            c.text_fact(
                c.word("miss_label", measure=view.get("measure") or ""),
                view["used_text"],
                record_id="validation.contest_view.used_text",
            )
        )
    if c.text(view.get("note")):
        notes.append(c.text(view.get("note")))
    if county:
        cb, _ = c.fetch(tc, f"/states/{state}/counties/{county}")
        back = c.obj(c.obj(cb).get("notes")).get("backtest")
        if isinstance(back, str) and back:
            notes.append(back)
    how = [c.word("range_rule"), c.word("permits_not_completions"), *c.thin_line(row)]
    how += c.synthetic_line(row)
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(body, "baseline"),
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=how,
    )


EXECUTORS = {
    "get_reform_result": c.tool(get_reform_result),
    "compare_reforms": c.tool(compare_reforms),
    "get_baseline": c.tool(get_baseline),
}
