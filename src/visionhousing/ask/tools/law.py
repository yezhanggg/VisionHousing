"""Ask tools for law: what is law, what is a bill, and the cross-state evidence records.

Plain-language summary
----------------------
``get_law_status``
    ``GET /implementation/{st}?r=&geoid=``: one row per provision (state law, bill, county or
    town rule) with its status words, the record's citation, start date, end date, the date
    it was checked and the link it was read from; earlier records of the same provision
    (for example "enacted" before "effective") come with their own dates. A bill is reported
    as a bill. With ``counts: true`` it also reads what the reform changes statewide
    (``GET /states/{st}/law-changes?r=``: the provision, its effective-date words and the
    share of lots in each class).
``get_state_evidence``
    ``GET /evidence/states?state=`` (verified law and study records of one state, and its row
    of the state-by-policy-type matrix) and ``GET /evidence?reform=`` (the evidence library:
    places that made a change and what was measured after). Context only; nothing here enters
    a run.

The status, the dates and the citation always come from the record; the tool never decides
what a legislature or a court did.
"""

from __future__ import annotations

import re
from typing import Any

from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, not_found, source
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.ask.tools.results import _known_reforms

__all__ = ["EXECUTORS", "get_law_status", "get_state_evidence"]

_GEOID = re.compile(r"^(\d{5}|\d{10})$")


def _squash(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _row_matches(row: dict[str, Any], wanted: str) -> bool:
    """True when a row's provision id or citation names the bill or law asked for."""
    if not wanted:
        return True
    return wanted in _squash(row.get("provision_id")) or wanted in _squash(row.get("citation"))


def _record_facts(row: dict[str, Any], rec: dict[str, Any], rid: str) -> list[dict[str, Any]]:
    """Status, start and end dates and check date of one timeline record."""
    out = []
    cite = str(rec.get("citation") or row.get("citation") or rid)
    status = str(rec.get("status") or "")
    out.append(
        c.text_fact(
            c.word("law_status_label", cite=cite), status, record_id=f"implementation.{rid}.status"
        )
    )
    for part in ("start", "end", "verified_on"):
        if rec.get(part):
            out.append(
                c.text_fact(
                    c.word(f"law_{part}_label", cite=cite),
                    str(rec[part]),
                    record_id=f"implementation.{rid}.{part}",
                )
            )
    return out


def get_law_status(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Law and bill rows for a reform (or a named bill) and a place, with dates and links."""
    state = args["state"]
    known, failed = _known_reforms(tc)
    if failed is not None:
        return failed
    raw = str(args.get("reform") or "").strip()
    key = c.clean_key(raw)
    family, wanted = None, ""
    if key in c.BENCHMARKS:
        family = key
    elif key in known:  # a bill scenario such as pa_hb2186: its own provision
        body, _ = c.fetch(tc, f"/reforms/{key}")
        family = c.clean_key(c.obj(body).get("family")) or None
        wanted = _squash(key)
    elif raw:
        wanted = _squash(raw)  # bill words, "HB 2186", "S.L. 2026-59"
    geoid = str(args.get("geoid") or "").strip()
    if geoid and not _GEOID.match(geoid):
        return not_found(notes=[c.word("bad_geoid")])
    body, failed = c.fetch(tc, f"/implementation/{state}", r=family, geoid=geoid or None)
    if failed is not None:
        return failed
    rows = [c.obj(r) for r in c.lst(body.get("rows"))]
    hits = [r for r in rows if _row_matches(r, wanted)]
    if wanted and not hits and key in known:
        hits = rows  # the bill scenario's family rows, when no row names it
    if not hits:
        notes = [c.text(body.get("none_text"))] if c.text(body.get("none_text")) else []
        return not_found(notes=notes)
    facts, sources, notes = [], [], []
    for row in hits:
        pid = str(row.get("provision_id") or "row")
        legal = c.obj(row.get("legal"))
        kind = (
            c.word("kind_lapsed")
            if row.get("lapsed")
            else c.word("kind_bill")
            if row.get("pending")
            else c.word("kind_law")
        )
        facts.append(
            c.text_fact(
                c.word("law_row_label", cite=row.get("citation"), kind=kind),
                str(row.get("line") or legal.get("text") or ""),
                record_id=f"implementation.{pid}",
            )
        )
        rec = c.obj(legal.get("record"))
        facts += _record_facts(row, rec, pid)
        for i, old in enumerate(c.lst(row.get("history"))):
            facts += _record_facts(row, c.obj(old), f"{pid}.history.{i}")
        links = [u for u in c.lst(rec.get("sources")) if isinstance(u, str)]
        sources.append(
            source(
                pid,
                str(row.get("citation") or pid),
                links[0] if links else None,
                rec.get("verified_on") or row.get("checked_on"),
            )
        )
        if c.text(rec.get("note")):
            notes.append(c.word("law_note", cite=row.get("citation"), note=c.text(rec["note"])))
    if c.text(body.get("pending_note")) and any(r.get("pending") for r in hits):
        notes.append(c.text(body.get("pending_note")))
    if args.get("counts") and family:
        lc, lc_failed = c.fetch(tc, f"/states/{state}/law-changes", r=key or family)
        ch = c.obj(c.obj(lc).get("changes"))
        prov = c.obj(ch.get("provision"))
        if prov.get("citation"):
            facts.append(
                c.text_fact(
                    c.word("provision_label"),
                    str(prov["citation"]),
                    record_id="law_changes.provision",
                )
            )
        if c.text(prov.get("effective_text")):
            notes.append(c.text(prov.get("effective_text")))
        classes = {
            x.get("id"): x.get("word") for x in c.lst(ch.get("classes")) if isinstance(x, dict)
        }
        for cid, cl in c.obj(c.obj(ch.get("statewide")).get("classes")).items():
            share = c.obj(c.obj(cl).get("share"))
            if share.get("shown"):
                facts.append(
                    c.text_fact(
                        c.word("class_share", word=classes.get(cid) or cid),
                        share["shown"],
                        record_id=f"law_changes.statewide.{cid}.share",
                        formula=share.get("formula"),
                        source_ids=c.lst(share.get("source_ids")),
                    )
                )
        if lc_failed is not None:
            notes.append(c.word("law_changes_missing"))
    return envelope(
        "ok",
        facts=facts,
        sources=sources,
        notes=notes,
        how_to_answer=[c.word("law_rule"), c.word("not_legal_advice")],
    )


def get_state_evidence(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Cross-state law and study records, and the evidence library, for one state or type."""
    state = str(args.get("state") or "").upper()
    if state and not re.fullmatch(r"[A-Z]{2}", state):
        return not_found(notes=[c.word("bad_state")])
    ptype = c.clean_key(args.get("policy_type"))
    facts, sources, notes = [], [], []
    body, failed = c.fetch(tc, "/evidence/states", state=state or None)
    if failed is not None and failed.get("status") != "unavailable":
        return failed
    if failed is not None:
        notes.append(c.word("no_state_records", state=state))
    matrix = c.obj(c.obj(body).get("matrix"))
    types = [t for t in c.lst(matrix.get("types")) if isinstance(t, str)]
    key = c.obj(matrix.get("key"))
    row = c.obj(matrix.get("rows")).get(state) if state else None
    if isinstance(row, str) and len(row) == len(types):
        for t, mark in zip(types, row, strict=True):
            if not ptype or t == ptype:
                facts.append(
                    c.text_fact(
                        c.word("matrix_label", state=state, type=t),
                        str(key.get(mark) or mark),
                        record_id=f"evidence.matrix.{state}.{t}",
                    )
                )
    for rec in c.lst(c.obj(body).get("records")):
        rec = c.obj(rec)
        if ptype and ptype not in c.lst(rec.get("policy_types")):
            continue
        rid = str(rec.get("id"))
        facts.append(
            c.text_fact(
                str(rec.get("title") or rid),
                str(rec.get("implementation_status") or ""),
                record_id=f"evidence.{rid}",
                source_ids=[rid],
            )
        )
        if rec.get("enacted_date"):
            facts.append(
                c.text_fact(
                    c.word("enacted_label", title=rec.get("title")),
                    str(rec["enacted_date"]),
                    record_id=f"evidence.{rid}.enacted_date",
                )
            )
        sources.append(
            source(
                rid,
                str(rec.get("citation") or rec.get("title") or rid),
                rec.get("url") or None,
                rec.get("retrieved") or None,
            )
        )
    if ptype:
        lib, _ = c.fetch(tc, "/evidence", reform=ptype)
        for e in c.lst(c.obj(lib).get("entries")):
            e = c.obj(e)
            eid = str(e.get("id"))
            facts.append(
                c.text_fact(
                    c.word("library_label", place=e.get("place")),
                    c.text(e.get("what_changed")),
                    record_id=eid,
                    source_ids=[eid],
                )
            )
    if not facts:
        return not_found(notes=notes or [c.word("no_evidence")])
    if c.text(c.obj(body).get("note")):
        notes.append(c.text(c.obj(body).get("note")))
    return envelope(
        "ok",
        facts=facts,
        sources=sources,
        notes=notes,
        how_to_answer=[c.word("evidence_rule"), c.word("not_legal_advice")],
    )


EXECUTORS = {
    "get_law_status": c.tool(get_law_status),
    "get_state_evidence": c.tool(get_state_evidence),
}
