"""Ask tools for "what if": alternatives, the lever card, the ADU budget grid, the take-up fit.

Plain-language summary
----------------------
``get_alternatives``
    ``GET /states/{st}/alternatives?r=``: the benchmark's headline and each named
    alternative (variant, scope, capacity, market, correlated), each with its own likely range
    and its paired change against the benchmark (worked out draw by draw by the engine), the
    share of draws below and above, and the row's ``basis`` tag and note kept as they are.
``get_lever_card``
    ``GET /lever/{st}?r=&county=``: the funnel stage that loses the most, who acts there, the
    question to ask locally, and each lever's paired effect.
``get_adu_budget``
    ``GET /states/{st}/adu-budget-grid?target=&budget=&award=&accept=``: the tested options of
    the illustrative ADU program grid that meet a target within a budget. The grid never
    interpolates; a value it did not test is said so, in the grid's own words.
``get_takeup_fit``
    The take-up card (``takeup_fit`` in ``GET /validation``) and the fitted ADU row of the
    alternatives. It always carries "upper reference": the benchmark comes first.
"""

from __future__ import annotations

from typing import Any

from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, fact, not_found
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.ask.tools.why import _one_reform

__all__ = ["EXECUTORS", "get_adu_budget", "get_alternatives", "get_lever_card", "get_takeup_fit"]


def _ranged(label: str, block: dict, *, record_id: str, **extra: Any) -> dict | None:
    """A ``{p10, p50, p90, mid, range}`` block of the alternatives table as a fact."""
    if not all(isinstance(block.get(q), int | float) for q in ("p10", "p50", "p90")):
        return None
    shown = None
    if isinstance(block.get("range"), str) and isinstance(block.get("mid"), str):
        shown = c.word("range_mid", range=block["range"], mid=block["mid"])
    return fact(
        label,
        record_id=record_id,
        shown=shown,
        p10=block["p10"],
        p50=block["p50"],
        p90=block["p90"],
        **extra,
    )


def _alt_row(row: dict) -> dict | None:
    """One alternative in one fact: its own range, with the paired change in the words."""
    rid = str(row.get("id"))
    added = _ranged(
        str(row.get("title")),
        c.obj(row.get("added")),
        record_id=f"alternatives.{rid}.added",
        unit="units",
    )
    diff = c.obj(row.get("diff"))
    below, above = c.obj(row.get("below")), c.obj(row.get("above"))
    if added and diff.get("range") and diff.get("mid"):
        added["shown"] = c.word(
            "alt_row_shown",
            added=added["shown"],
            range=diff["range"],
            mid=diff["mid"],
            below=below.get("text") or "",
            above=above.get("text") or "",
        )
    return added


def _alt_facts(row: dict, *, with_ids: bool = True) -> list[dict]:
    rid = str(row.get("id"))
    ids = {
        "assumption_ids": c.lst(row.get("assumption_ids")) if with_ids else [],
        "source_ids": c.lst(row.get("source_ids")),
    }
    out = []
    added = _ranged(
        c.word("alt_added", title=row.get("title")),
        c.obj(row.get("added")),
        record_id=f"alternatives.{rid}.added",
        unit="units",
        **ids,
    )
    if added:
        out.append(added)
    diff = _ranged(
        c.word("alt_diff", title=row.get("title")),
        c.obj(row.get("diff")),
        record_id=f"alternatives.{rid}.diff",
        unit="units",
    )
    if diff:
        below, above = c.obj(row.get("below")), c.obj(row.get("above"))
        if below.get("text") and above.get("text"):
            diff["shown"] = c.word(
                "alt_diff_shown", diff=diff["shown"], below=below["text"], above=above["text"]
            )
        out.append(diff)
    return out


def get_alternatives(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """A benchmark's named alternatives with their paired changes."""
    state = args["state"]
    key = c.clean_key(args.get("reform"))
    if key not in c.BENCHMARKS:
        return not_found(notes=[c.word("benchmark_only", keys=", ".join(c.BENCHMARKS))])
    body, failed = c.fetch(tc, f"/states/{state}/alternatives", r=key)
    if failed is not None:
        return failed
    head = c.obj(body.get("headline"))
    facts = []
    f = _ranged(
        c.word("benchmark_label", title=body.get("title") or key),
        head,
        record_id=str(head.get("ref") or f"reform_results.{key}.added"),
        unit="units",
        source_ids=c.lst(head.get("source_ids")),
    )
    if f:
        facts.append(f)
    wanted = c.clean_key(args.get("row"))
    notes, how = [], [c.word("alternatives_rule")]
    statuses = c.obj(body.get("statuses"))
    for row in c.lst(body.get("rows")):
        row = c.obj(row)
        if wanted and row.get("id") != wanted:
            continue
        if row.get("status") != "built":
            facts.append(
                c.text_fact(
                    str(row.get("title")),
                    str(statuses.get(row.get("status")) or row.get("status")),
                    record_id=f"alternatives.{row.get('id')}.status",
                )
            )
            continue
        if wanted:
            facts += _alt_facts(row)
        else:
            f = _alt_row(row)
            if f:
                facts.append(f)
        tag = row.get("basis_text")
        if tag and row.get("basis") != "judgement":
            notes.append(
                c.word(
                    "basis_tag", title=row.get("title"), tag=tag, note=row.get("basis_note") or ""
                )
            )
        if row.get("basis") == "fitted":
            how.append(c.word("fitted_rule"))
    if wanted and len(facts) <= 1:
        ids = ", ".join(str(c.obj(r).get("id")) for r in c.lst(body.get("rows")))
        return not_found(notes=[c.word("unknown_row", ids=ids)])
    summary = c.obj(body.get("summary"))
    if summary.get("widest_text"):
        notes.append(str(summary["widest_text"]))
    if body.get("formula"):
        notes.append(c.word("paired_formula", formula=body["formula"]))
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(body, key),
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=how,
    )


def get_lever_card(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The counterfactual lever card: where the reform loses the most, and each lever's effect."""
    state = args["state"]
    key, failed = _one_reform(args, tc)
    if failed is not None:
        return failed
    county, failed = c.county_code(tc, state, args.get("county"))
    if failed is not None:
        return failed
    body, failed = c.fetch(tc, f"/lever/{state}", r=key, county=county or None)
    if failed is not None:
        return failed
    facts = []
    f = c.fact_from_record(
        c.obj(body.get("added")), record_id=f"lever.{key}.added", with_formula=False
    )
    if f:
        facts.append(c.slim(f, source_ids=True))
    b = c.obj(body.get("binding"))
    if b.get("name"):
        facts.append(
            c.text_fact(
                c.word("binding_label"),
                str(b["name"]),
                record_id=str(b.get("id") or "lever.binding"),
            )
        )
        if b.get("lost_text"):
            facts.append(
                c.text_fact(
                    c.word("lost_label", stage=b["name"]),
                    c.word("lost_shown", lost=b["lost_text"], range=b.get("lost_range_text") or ""),
                    record_id=f"{b.get('id') or 'lever.binding'}.lost",
                    formula=b.get("formula"),
                )
            )
    for e in c.lst(body.get("effects")):
        e = c.obj(e)
        f = c.fact_from_record(
            c.obj(e.get("effect")),
            record_id=f"lever.effects.{e.get('variant')}",
            label=c.word("lever_effect", title=e.get("title")),
            with_formula=False,
        )
        if f:
            facts.append(c.slim(f, assumption_ids=True))
    notes = [x for x in (c.text(b.get("sentence")), c.text(b.get("why"))) if x]
    if b.get("question"):
        notes.append(c.word("ask_locally", question=b["question"]))
    if c.text(body.get("verify")):
        notes.append(c.word("verify", text=c.text(body.get("verify"))))
    grade = c.obj(body.get("grade"))
    if c.text(grade.get("sentence")):
        notes.append(c.text(grade.get("sentence")))
    return envelope(
        "ok",
        facts=facts,
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=[c.word("range_rule"), c.word("lever_rule")],
    )


def _number(args: dict[str, Any], name: str) -> float | None:
    v = args.get(name)
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "").replace("$", ""))
    except ValueError:
        return None


def _plain(v: float) -> str:
    """A number as the grid's keys and the address spell it (``1000``, ``0.8``)."""
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def get_adu_budget(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The ADU budget-and-target grid: tested options for a target within a budget."""
    state = args["state"]
    query = {k: _number(args, k) for k in ("target", "budget", "award", "accept")}
    for k in query:
        if args.get(k) not in (None, "") and query[k] is None:
            return not_found(notes=[c.word("bad_number", name=k)])
    q = {k: _plain(v) if v is not None else None for k, v in query.items()}
    body, failed = c.fetch(tc, f"/states/{state}/adu-budget-grid", **q)
    if failed is not None:
        return failed
    view, answer = c.obj(body.get("view")), c.obj(body.get("query"))
    cells = {str(x.get("key")): x for x in c.lst(view.get("cells")) if isinstance(x, dict)}
    facts = []
    for name, rec in c.obj(view.get("reference")).items():
        f = c.fact_from_record(
            c.obj(rec), record_id=f"adu_budget_grid.reference.{name}", with_formula=False
        )
        if f:
            facts.append(f)
    target = answer.get("target")
    tkey = _plain(float(target)) if isinstance(target, int | float) else None
    options = [c.obj(o) for o in c.lst(answer.get("options"))]
    best = [o for o in options if o.get("pareto")] or options
    rows = c.limit("budget_rows")
    if len(best) > rows:
        notes_more = [c.word("more_options", n=len(best) - rows)]
        best = best[:rows]
    else:
        notes_more = []
    for opt in best:
        ckey = f"{opt.get('arm')}|{opt.get('appropriation', 0):.0f}|{opt.get('award', 0):.0f}"
        cell = c.obj(cells.get(ckey))
        if not cell:
            continue
        f = c.fact_from_record(
            c.obj(cell.get("added")), record_id=f"adu_budget_grid.{ckey}.added", with_formula=False
        )
        if f:
            facts.append(f)
        hit = c.obj(c.obj(cell.get("targets")).get(tkey)) if tkey else {}
        if hit.get("text"):
            facts.append(
                c.text_fact(
                    c.word("meets_target", label=cell.get("label"), target=tkey),
                    hit["text"],
                    record_id=f"adu_budget_grid.{ckey}.targets.{tkey}",
                )
            )
        cost = c.fact_from_record(
            c.obj(cell.get("net_cost")),
            with_formula=False,
            record_id=f"adu_budget_grid.{ckey}.net_cost",
        )
        if cost and opt.get("arm") != "law_only":
            facts.append(cost)
    flag_words = c.obj(view.get("flags"))
    notes = [str(flag_words.get(f) or f) for f in c.lst(answer.get("flags"))]
    if c.text(answer.get("text")):
        notes.append(c.text(answer.get("text")))
    if not answer.get("options") and target is None:
        opts = c.obj(view.get("options"))
        for name in ("targets", "budgets", "awards"):
            tested = ", ".join(str(c.obj(o).get("text")) for o in c.lst(opts.get(name)))
            if tested:
                notes.append(c.word("tested_values", name=name, values=tested))
    notes += notes_more
    notes += [n for n in c.lst(view.get("notes"))[:2] if isinstance(n, str)]
    how = [c.word("range_rule"), c.word("budget_rule")]
    return envelope("ok", facts=facts, notes=notes, how_to_answer=how)


def get_takeup_fit(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The take-up fit card and the fitted ADU row, always as an upper reference."""
    state = args["state"]
    val, failed = c.fetch(tc, "/validation", state=state)
    if failed is not None:
        return failed
    card = c.obj(val.get("takeup_fit"))
    if not card:
        return not_found(notes=[c.word("no_takeup_card")])
    facts = []
    alt, _ = c.fetch(tc, f"/states/{state}/alternatives", r="adu")
    head = c.obj(c.obj(alt).get("headline"))
    f = _ranged(
        c.word("benchmark_label", title=c.obj(alt).get("title") or "adu"),
        head,
        record_id=str(head.get("ref") or "reform_results.adu.added"),
        unit="units",
    )
    if f:
        facts.append(f)  # the benchmark comes first
    for row in c.lst(c.obj(alt).get("rows")):
        row = c.obj(row)
        if row.get("basis") == "fitted" and row.get("status") == "built":
            facts += _alt_facts(row)
    for row in c.lst(card.get("rows")):
        row = c.obj(row)
        for part in ("measured", "bounded", "result", "use"):
            if c.text(row.get(part)):
                facts.append(
                    c.text_fact(
                        c.word("takeup_part", name=row.get("name"), part=part),
                        c.text(row.get(part)),
                        record_id=f"validation.takeup_fit.{row.get('id')}.{part}",
                    )
                )
    for f in facts:
        if f["record_id"].startswith("validation.takeup_fit."):
            f["assumption_ids"] = [str(x) for x in c.lst(card.get("assumption_ids"))]
            f["source_ids"] = [str(x) for x in c.lst(card.get("source_ids"))]
            break
    notes = [x for x in (c.text(card.get("lead")), c.text(card.get("outcome"))) if x]
    notes += [str(x) for x in c.lst(card.get("reasons"))[:3]]
    how = [c.word("takeup_rule", tag=card.get("tag") or ""), c.word("fitted_rule")]
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(c.obj(alt), "adu") if alt else None,
        sources=c.registry_sources(tc, c.lst(card.get("source_ids"))),
        notes=notes,
        how_to_answer=how,
    )


EXECUTORS = {
    "get_alternatives": c.tool(get_alternatives),
    "get_lever_card": c.tool(get_lever_card),
    "get_adu_budget": c.tool(get_adu_budget),
    "get_takeup_fit": c.tool(get_takeup_fit),
}
