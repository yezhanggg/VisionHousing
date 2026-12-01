"""Ask tools for "why" and "can we trust it": drivers, limits, confidence.

Plain-language summary
----------------------
``get_drivers``
    The reform's top drivers, the same card the reform screen shows: ``POST /run`` with
    ``drivers: true`` (each input moved alone from its low to its high value; the engine's own
    sentences). If that run is still working, the precomputed three-way switch
    (``GET /switch/{st}?r=``) answers instead. With ``record_id`` it also reads the
    step-by-step waterfall behind that one number (``GET /trace/{st}?r=&id=``).
``get_limits``
    What the estimate cannot tell: the run explanation's limits (general, baseline and the
    reform's own), the reform's notes, a "not measured" mark, and the evidence grade of the
    headline numbers (``GET /grades/{st}?r=``).
``get_confidence``
    ``GET /confidence/{st}``: how the baseline did on past years, and how much outside evidence
    exists for each reform type. Two signals, never merged.

Pinned-input totals from the drivers are not likely ranges; the results say so.
"""

from __future__ import annotations

from typing import Any

from visionhousing.api.answers import not_measured_of
from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, not_found
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.ask.tools.results import _known_reforms
from visionhousing.explain.numbers import DISPLAY_SIG, show

__all__ = ["EXECUTORS", "get_confidence", "get_drivers", "get_limits"]


def _one_reform(args: dict[str, Any], tc: ToolContext) -> tuple[str | None, dict | None]:
    known, failed = _known_reforms(tc)
    if failed is not None:
        return None, failed
    key = c.clean_key(args.get("reform"))
    if key not in known:
        return None, not_found(notes=[c.word("unknown_reform", keys=", ".join(sorted(known)))])
    return key, None


def _switch_facts(tc: ToolContext, state: str, key: str) -> tuple[list[dict], list[str], Any]:
    """The three-way switch's drivers as facts (pinned totals written with the engine's format)."""
    body, failed = c.fetch(tc, f"/switch/{state}", r=key)
    if failed is not None:
        return [], [], failed
    rr = c.obj(c.obj(body.get("reforms")).get(key))
    facts = []
    for d in c.lst(rr.get("drivers")):
        d = c.obj(d)
        s = c.obj(d.get("settings"))
        lo, hi = c.obj(s.get("low")), c.obj(s.get("high"))
        unit = str(d.get("unit") or "")
        try:
            line = c.word(
                "switch_driver",
                low_total=show(float(lo["total"]), "units", DISPLAY_SIG),
                high_total=show(float(hi["total"]), "units", DISPLAY_SIG),
                low_input=show(float(lo["input"]), unit, DISPLAY_SIG),
                high_input=show(float(hi["input"]), unit, DISPLAY_SIG),
            )
        except (KeyError, TypeError, ValueError):
            continue
        facts.append(
            c.text_fact(
                str(d.get("label") or d.get("parameter")),
                line,
                record_id=f"switch.{key}.drivers.{d.get('rank')}",
                assumption_ids=[str(d.get("parameter"))],
            )
        )
    notes = [c.text(body.get("note"))] if c.text(body.get("note")) else []
    return facts, notes, body


def _trace(tc: ToolContext, state: str, key: str, record_id: str) -> tuple[list[dict], list[str]]:
    body, failed = c.fetch(tc, f"/trace/{state}", r=key, id=record_id)
    if failed is not None:
        return [], [c.word("trace_missing", record_id=record_id[:80])]
    facts = []
    for step in c.lst(body.get("steps")):
        step = c.obj(step)
        f = c.fact_from_record(
            step,
            record_id=step.get("record_id") or None,
            label=c.word("step_label", n=step.get("n"), name=step.get("name")),
        )
        if f:  # each step names only the inputs it adds
            f["assumption_ids"] = [str(x) for x in c.lst(step.get("new_assumption_ids"))]
            facts.append(f)
    notes = [c.text(body.get("method"))] if c.text(body.get("method")) else []
    check = c.obj(body.get("check"))
    if check.get("matches") is True:
        notes.append(c.word("trace_matches"))
    return facts, notes


def get_drivers(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The inputs that move a reform's result most (and, optionally, one number's steps)."""
    state = args["state"]
    key, failed = _one_reform(args, tc)
    if failed is not None:
        return failed
    sc = c.scenario(tc, state, [key])
    run, failed = c.fetch(tc, "/run", c.run_body(sc, drivers=True))
    facts, notes, run_block, sources = [], c.scenario_notes(sc), None, []
    block = c.obj(c.obj(c.obj(run).get("explanation")).get("drivers")).get(key)
    if failed is None and isinstance(block, dict):
        lead = c.text(block.get("lead"))
        if lead:
            notes.append(lead)
        for item in c.lst(block.get("items")):
            item = c.obj(item)
            line = c.text(item.get("text"))
            if line:
                facts.append(
                    c.text_fact(
                        str(item.get("label") or item.get("parameter")),
                        line,
                        record_id=str(item.get("ref") or "") or None,
                        assumption_ids=[str(item.get("parameter"))],
                    )
                )
        run_block = c.run_info(run, c.scenario_key(sc))
        rec = c.obj(c.obj(run["explanation"].get("numbers")).get(f"reform_results.{key}.added"))
        head = c.slim(c.fact_from_record(rec, record_id=f"reform_results.{key}.added"))
        if head:
            facts.insert(0, head)
    else:
        facts, more, sw = _switch_facts(tc, state, key)
        notes += more
        if isinstance(sw, dict) and not facts:
            return sw if sw.get("status") else not_found(notes=[c.word("no_drivers")])
        if failed is not None:
            notes.append(c.word("drivers_from_switch"))
    if args.get("record_id"):
        more_facts, more = _trace(tc, state, key, str(args["record_id"])[:120])
        facts += more_facts
        notes += more
    if not facts:
        return not_found(notes=[c.word("no_drivers")])
    return envelope(
        "ok",
        facts=facts,
        run=run_block,
        sources=sources,
        notes=notes,
        how_to_answer=[c.word("drivers_rule")],
    )


def _limit_facts(block_key: str, block: Any) -> list[dict[str, Any]]:
    """One block of the explanation's limits as text facts."""
    block = c.obj(block)
    return [
        c.text_fact(
            str(block.get("title") or block_key),
            c.text(item),
            record_id=f"explanation.limits.{block_key}.items.{i}",
        )
        for i, item in enumerate(c.lst(block.get("items")))
        if c.text(item)
    ]


def get_limits(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """What the estimate cannot tell, the reform's notes and the evidence grades."""
    state = args["state"]
    key, failed = _one_reform(args, tc)
    if failed is not None:
        return failed
    sc = c.scenario(tc, state, [key])
    run, failed = c.fetch(tc, "/run", c.run_body(sc))
    if failed is not None:
        return failed
    expl = c.obj(run.get("explanation"))
    facts, how = [], [c.word("limits_rule")]
    blocks = c.obj(expl.get("limits"))
    own = c.obj(c.obj(blocks.get("reforms")).get(key))
    facts += _limit_facts(f"reforms.{key}", own)  # the reform's own limits first
    mark = not_measured_of(run, key)
    if mark:
        how.append(
            c.word(
                "not_measured",
                title=mark.get("title") or key,
                text=mark.get("text") or mark.get("reason") or "",
            )
        )
    grades, _ = c.fetch(tc, f"/grades/{state}", r=key)
    for gk, g in c.obj(c.obj(grades).get("grades")).items():
        g = c.obj(g)
        if g.get("grade"):
            facts.append(
                c.text_fact(
                    c.word("grade_label", what=gk), str(g["grade"]), record_id=f"grades.{gk}.grade"
                )
            )
            if c.text(g.get("sentence")):
                facts[-1]["shown"] = c.text(g.get("sentence"))
    for i, item in enumerate(c.lst(c.obj(expl.get("reform_notes")).get(key))):
        line = c.text(item)
        if line:
            facts.append(
                c.text_fact(
                    c.word("reform_note_label"),
                    line,
                    record_id=f"explanation.reform_notes.{key}.{i}",
                )
            )
    for block_key, block in blocks.items():
        if block_key != "reforms" and isinstance(block, dict) and "items" in block:
            facts += _limit_facts(block_key, block)
    notes = c.scenario_notes(sc)
    if c.text(c.obj(grades).get("note")):
        notes.append(c.text(c.obj(grades).get("note")))
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(run, c.scenario_key(sc)),
        notes=notes,
        how_to_answer=how,
    )


def get_confidence(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Baseline performance and reform evidence, side by side, never merged."""
    state = args["state"]
    body, failed = c.fetch(tc, f"/confidence/{state}")
    if failed is not None:
        return failed
    base = c.obj(body.get("baseline_performance"))
    facts = [
        c.text_fact(
            c.word("baseline_performance_label"),
            str(base.get("grade") or ""),
            record_id="confidence.baseline_performance.grade",
        )
    ]
    if c.text(base.get("sentence")):
        facts[0]["shown"] = c.text(base.get("sentence"))
    labels = c.obj(body.get("type_labels"))
    wanted = c.clean_key(args.get("reform"))
    for t, e in c.obj(c.obj(body.get("reform_evidence")).get("by_reform_type")).items():
        if wanted and t != wanted:
            continue
        e = c.obj(e)
        facts.append(
            c.text_fact(
                c.word("evidence_label", type=labels.get(t) or t),
                str(e.get("grade") or ""),
                record_id=f"confidence.reform_evidence.{t}",
                source_ids=[],
            )
        )
        facts[-1]["shown"] = c.word(
            "evidence_counts",
            grade=e.get("grade"),
            records=e.get("records"),
            verified=e.get("verified"),
            observed=e.get("with_observed_result"),
            in_state=e.get("in_state"),
        )
    notes = [c.text(body.get("note"))] if c.text(body.get("note")) else []
    return envelope("ok", facts=facts, notes=notes, how_to_answer=[c.word("confidence_rule")])


EXECUTORS = {
    "get_drivers": c.tool(get_drivers),
    "get_limits": c.tool(get_limits),
    "get_confidence": c.tool(get_confidence),
}
