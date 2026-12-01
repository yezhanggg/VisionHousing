"""Ask tools for the catalogue: states and reforms, the Assumption Ledger, data sources.

Plain-language summary
----------------------
``list_states_and_reforms``
    ``GET /states`` (each state the build holds, and whether it is a thin-data state) and
    ``GET /scenarios`` (the five benchmarks, the bills and the extra scenarios, with their
    kind and what they do).
``get_assumption``
    ``GET /ledger?state=&q=``: one ledger entry by its id, or the entries whose words match:
    low, central and high value, unit, kind (sourced, calibrated, benchmark, judgement),
    source, rationale and status. Low / central / high are the input's range, not a likely
    range of results.
``get_data_sources``
    ``GET /provenance`` (where each dataset comes from: publisher, version, read date, licence,
    limits), ``GET /report-card?state=`` (which inputs the state has, assumes or misses) and,
    for one record id, ``GET /reproduce?id=`` (the exact command and request that rebuild it).
"""

from __future__ import annotations

import re
from typing import Any

from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, fact, not_found, source
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.explain.numbers import DISPLAY_SIG, show

__all__ = ["EXECUTORS", "get_assumption", "get_data_sources", "list_states_and_reforms"]

_ID = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")


def list_states_and_reforms(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Every state in the build and every scenario the tool can run (ids, names, kinds)."""
    body, failed = c.fetch(tc, "/states")
    if failed is not None:
        return failed
    parts = []
    for row in c.lst(body.get("states")):
        row = c.obj(row)
        tags = [c.word("tag_thin")] if row.get("thin") else []
        tags += [c.word("tag_synthetic")] if row.get("synthetic") else []
        parts.append(
            c.word(
                "state_value",
                code=row.get("code"),
                name=row.get("name"),
                tags=", ".join(tags) or c.word("tag_full"),
            )
        )
    facts = [
        c.text_fact(c.word("states_label"), "; ".join(parts), record_id="states"),
        c.text_fact(c.word("period_label"), c.period(), record_id="period"),
    ]
    scen, failed = c.fetch(tc, "/scenarios")
    if failed is not None:
        return failed
    sources: dict[str, dict] = {}
    by_kind: dict[str, list[str]] = {}
    for s in c.lst(scen.get("scenarios")):
        s = c.obj(s)
        by_kind.setdefault(str(s.get("kind")), []).append(
            c.word("scenario_value", id=s.get("id"), title=s.get("title") or s.get("id"))
        )
        for src in c.lst(s.get("sources")):
            src = c.obj(src)
            if src.get("id") and src["id"] not in sources:
                sources[src["id"]] = source(
                    src["id"],
                    c.short(c.text(src.get("citation")) or src["id"]),
                    src.get("url") or None,
                )
    for kind, items in by_kind.items():
        facts.append(
            c.text_fact(
                c.word("scenarios_label", kind=kind),
                "; ".join(items),
                record_id=f"scenarios.{kind}",
            )
        )
    return envelope(
        "ok", facts=facts, sources=list(sources.values()), how_to_answer=[c.word("catalogue_rule")]
    )


def _ledger_fact(p: dict[str, Any]) -> dict[str, Any]:
    unit = str(p.get("unit") or "")
    lo, mid, hi = p.get("low"), p.get("central"), p.get("high")
    nums = all(isinstance(x, int | float) and not isinstance(x, bool) for x in (lo, mid, hi))
    shown = (
        c.word(
            "ledger_shown",
            low=show(float(lo), unit, DISPLAY_SIG),
            central=show(float(mid), unit, DISPLAY_SIG),
            high=show(float(hi), unit, DISPLAY_SIG),
        )
        if nums
        else None
    )
    return fact(
        str(p.get("label") or p.get("id")),
        record_id=f"ledger.{p.get('id')}",
        shown=shown,
        value=mid,
        unit=unit or None,
        assumption_ids=[str(p.get("id"))],
        source_ids=c.ids_of(c.lst(p.get("source"))),
    )


def get_assumption(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """One Assumption Ledger entry by id, or the entries matching some words."""
    state = args["state"]
    wanted = str(args.get("id") or args.get("words") or "").strip()
    if not wanted:
        return not_found(notes=[c.word("assumption_needed")])
    body, failed = c.fetch(tc, "/ledger", state=state, q=wanted[:80])
    if failed is not None:
        return failed
    params = [c.obj(p) for p in c.lst(body.get("parameters"))]
    exact = [p for p in params if p.get("id") == wanted]
    if not exact and _ID.match(wanted):  # an id the search did not find by its words
        whole, _ = c.fetch(tc, "/ledger", state=state)
        exact = [
            c.obj(p) for p in c.lst(c.obj(whole).get("parameters")) if c.obj(p).get("id") == wanted
        ]
    hits = exact or params[:8]
    if not hits:
        return not_found(notes=[c.word("no_assumption", words=wanted[:80])])
    facts, notes = [], []
    for p in hits:
        facts.append(_ledger_fact(p))
        notes.append(
            c.word(
                "ledger_note",
                id=p.get("id"),
                kind=p.get("kind"),
                shape=p.get("shape"),
                status=p.get("status"),
                rationale=str(p.get("rationale") or "")[:400],
            )
        )
    if not exact and len(params) > len(hits):
        notes.append(c.word("more_matches", n=len(params) - len(hits)))
    return envelope(
        "ok",
        facts=facts,
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=[c.word("ledger_rule")],
    )


def get_data_sources(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Where the data come from, what the state has, and how to rebuild one record."""
    state = args["state"]
    words = str(args.get("words") or "").strip().lower()[:80]
    facts, sources, notes = [], [], []
    prov, failed = c.fetch(tc, "/provenance")
    if failed is not None:
        return failed
    for r in c.lst(prov.get("sources")):
        r = c.obj(r)
        hay = " ".join(str(r.get(k) or "") for k in ("id", "source", "publisher")).lower()
        if words and not all(w in hay for w in words.split()):
            continue
        sid = str(r.get("id"))
        sources.append(
            source(
                sid,
                str(r.get("source") or sid),
                r.get("terms") or None,
                r.get("access_date") or None,
            )
        )
        if words:
            for part in ("version", "licence", "limits"):
                if r.get(part):
                    facts.append(
                        c.text_fact(
                            c.word(f"source_{part}", source=r.get("source")),
                            str(r[part]),
                            record_id=f"provenance.{sid}.{part}",
                            source_ids=[sid],
                        )
                    )
    card, _ = c.fetch(tc, "/report-card", state=state)
    counts = c.obj(c.obj(card).get("counts"))
    for k, v in counts.items():
        facts.append(
            c.text_fact(
                c.word("card_count", state=state, kind=k),
                v,
                record_id=f"report_card.{state}.counts.{k}",
            )
        )
    for row in c.lst(c.obj(card).get("inputs")):
        row = c.obj(row)
        hay = f"{row.get('id')} {row.get('label')}".lower()
        if words and not all(w in hay for w in words.split()):
            continue
        facts.append(
            c.text_fact(
                str(row.get("label") or row.get("id")),
                str(row.get("status")),
                record_id=f"report_card.{state}.{row.get('id')}",
                source_ids=[s for s in c.lst(row.get("sources")) if isinstance(s, str)],
            )
        )
    rid = str(args.get("record_id") or "").strip()
    if rid:
        key = c.clean_key(args.get("run") or "baseline") or "baseline"
        rep, failed = c.fetch(tc, "/reproduce", id=f"{state}:{key}:{rid}"[:200])
        if failed is None:
            if rep.get("command"):
                facts.append(
                    c.text_fact(
                        c.word("reproduce_command"),
                        str(rep["command"]),
                        record_id=f"reproduce.{rep.get('id')}",
                    )
                )
            notes += [x for x in (c.text(rep.get("command_note")), c.text(rep.get("note"))) if x]
        else:
            notes.append(c.word("reproduce_missing", record_id=rid[:80]))
    if not facts and not sources:
        return not_found(notes=[c.word("no_source", words=words)])
    if not words and len(sources) > 30:
        notes.append(c.word("more_sources", n=len(sources) - 30))
        sources = sources[:30]
    return envelope(
        "ok", facts=facts, sources=sources, notes=notes, how_to_answer=[c.word("sources_rule")]
    )


EXECUTORS = {
    "list_states_and_reforms": c.tool(list_states_and_reforms),
    "get_assumption": c.tool(get_assumption),
    "get_data_sources": c.tool(get_data_sources),
}
