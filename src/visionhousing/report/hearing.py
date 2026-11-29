"""The two-page hearing brief: one state and one reform (or the package), from one run.

Plain-language summary
----------------------
A legislative or agency analyst preparing a hearing memo needs one short,
printable page pair that answers the question and shows how far to trust it.
This module writes that brief from the **same run records the screens read**:
the run reply (``POST /run``: the engine's result plus its explanation), the
state's baseline card (``api.baseline_view``), when they exist the "what this
law changes" payload (``api.law_changes``), the alternatives table and the ADU
budget grid. Nothing in it is worked out here: every number is the engine's own
text (``shown``) or a card or grid row.

The brief (two printed US Letter pages)
  1. **The question**: how many more homes the state would likely authorize by
     building permit over the five projected years with this reform.
  2. **The answer**: the engine's sentence, the likely ranges (baseline, homes
     added, change), and the **scope** of the headline: which work types it
     counts and the Census-comparable figure beside it (outcome accounting).
  3. **What it costs, and who bears it**: for every reform, the public money
     involved and who pays. The fee cut shows fee revenue before and after the
     cut, the change, the net loss per added home, who carries the loss and the
     backfill options; the ADU brief adds the appropriation and net public cost
     of the budget-capped finance program tested on the same draws; reforms
     with no public cost say "No direct public cost".
  4. **What the law changes** (only when that payload exists for the reform).
  5. **Main drivers**, 6. **What is unknown**, 7. **What the model cannot tell you**.
  8. **Reproduce**: the run id, the quick check that works on a fresh copy of the
     repository (``--static web/public/data``, reads the saved export) and the full
     rerun after ``make data``, and the link that reopens the view.

Appendix (its own page, labelled "Appendix", after the two pages)
  A. **The baseline** card in full; B. **Alternatives at a glance** (named
  alternatives with their likely range and paired difference from the
  benchmark; the old uncapped financing variants keep their warning);
  C. **Run fingerprints** (the three hashes, cycle, baseline-card source);
  F. in the ADU and missing-middle briefs only, **homes with a sunny yard**: one small
  chart of the four sunny-yard days (middle mark and range) read from the state's
  context records, with the context badge, the basis and the largest limit. It is
  background only (the context layer never feeds the estimate), so nothing from it
  is on pages one and two. A state without the records gets one gap line.

Missing values print with the same six gap words as the screens (``web/js/ui/gap.js``,
:data:`GAP_WORDS`), each with its mark (the "Unknown" hatch, the dotted "Not in this
build" box ...): a value is never left blank and never shown as a zero.

All reads of cost records go through one small adapter (:data:`COST_ROWS`,
:func:`_cost_blocks`), so a change in the engine's field names is one edit here.

Formats: ``html`` (one self-contained page, no scripts or outside requests,
print rules: the brief on two US Letter pages, the appendix from page three) and ``md``.

Command::

    uv run visionhousing hearing-brief --state PA --reforms adu --static web/public/data
    uv run visionhousing hearing-brief --state PA --reforms adu [--out FILE] [--format html|md]

The first form reads a saved static export (works on a fresh copy after ``make setup``);
the second runs the engine and needs the state's data pack (``make data STATE=PA``).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

__all__ = [
    "API_CSS_HREF",
    "CSS",
    "CSS_FILE",
    "FORMATS",
    "GAP_WORDS",
    "STATIC_CSS_HREF",
    "Gap",
    "add_parser",
    "command",
    "context_folder",
    "context_reply",
    "hearing_doc",
    "hearing_from_result",
    "hearing_reply",
    "law_payload",
    "refresh_static",
    "render",
    "run_key",
    "static_context",
    "sun_block",
    "to_html",
    "to_markdown",
]

FORMATS = ("html", "md")
PACKAGE = ("adu", "missing_middle", "tod", "parking", "fees")
"""The five benchmark reforms (the run key ``package``)."""

MAX_ITEMS = 3
"""Items kept per list (drivers, unknowns, limits per group), so the brief stays two pages."""

STATIC_DATA = "web/public/data"
"""The saved static export in the repository (the quick reproduce check reads it)."""

# ------------------------------------------------------------------ cost records (adapter)
# The one place the brief names the engine's cost record fields. Each row is
# (record field under ``reform_results.<key>.readouts``, words for the row). A field the
# run does not hold is left out; the shown text comes from ``explanation.numbers``.
COST_ROWS: dict[str, tuple[tuple[str, str], ...]] = {
    "fees": (
        ("fiscal_revenue_before", "Fee revenue with no cut, five years"),
        ("fiscal_revenue_after", "Fee revenue with the cut"),
        ("fiscal_revenue_change", "Change in fee revenue, before any backfill"),
        ("fiscal_waived_on_baseline", "Of which waived on homes that would be built anyway"),
        ("fiscal_paid_by_added", "Fees still paid by the added homes (new revenue)"),
        ("fiscal_replacement", "Replacement funding from the state (backfill)"),
        ("fiscal_net_change", "Net change to the places that charge fees"),
        ("revenue_given_up", "Fee revenue given up (the cut on every permitted home)"),
        ("cost_per_added_home", "Public cost per added home (given up / added, each draw)"),
        ("fiscal_net_loss_per_added_home", "Net revenue lost per added home"),
        ("share_to_added_homes", "Share of the revenue given up that reaches added homes"),
    ),
    "parking": (
        ("private_saving_per_home", "Builders' saving per home the reform reaches (private)"),
        ("private_saving_total", "Builders' saving, five years (private, not public money)"),
    ),
}
KEY_COST_FIELDS = (
    "fiscal_revenue_before",
    "fiscal_revenue_after",
    "fiscal_revenue_change",
    "fiscal_replacement",
    "fiscal_net_loss_per_added_home",
    "private_saving_total",
)
"""Rows kept in the brief when several reforms share it (the full tables go to the appendix)."""
FEE_REPLACEMENT = "fiscal_replacement"
FEE_ZERO_GAIN = "fiscal_zero_gain_share"
FEE_RECIPIENT_TEXT = "fiscal_by_recipient"
COST_TEXT = "cost"
BUDGET_REFORM = "adu"
"""The reform whose brief carries the budget-capped finance program (the ADU budget grid)."""
BUDGET_ARM = "both"
"""Grid arm shown: the law change and the program together (what the program variant runs)."""
BUDGET_LEDGER = ("adu.budget_appropriation_illustrative", "adu.budget_award_amount_illustrative")
"""Ledger ids of the illustrative appropriation and award the program variant uses."""
UNCAPPED = ("adu_financing_access", "adu_both")
"""Old financing variants with no appropriation limit (same list as ``web/js/ui/lever.js``)."""
UNCAPPED_TAG = " (old uncapped variant: no appropriation limit)"

DASH = "\u2013"

GAP_WORDS = {
    "none_picked": "Nothing picked",
    "unknown": "Unknown",
    "measured_none": "Measured: none",
    "not_applicable": "Not applicable",
    "not_built": "Not in this build",
    "working": "Working",
}
"""The six words for "there is no number here", the same as ``web/js/ui/gap.js`` (tested)."""


class Gap(str):
    """A cell or line with no number: its kind's word (:data:`GAP_WORDS`), then why.

    It is a string (the Markdown brief and the checks read the words), and it keeps its
    ``kind`` so the HTML brief draws the kind's mark beside it. ``word=False`` leaves the
    word out where the reason already says it (the transit status's "Not measured").
    """

    kind: str

    def __new__(cls, kind: str, reason: str = "", *, word: bool = True) -> Gap:
        """``"<word>: <reason>"``, the word alone, or the reason alone (``word=False``)."""
        lead = GAP_WORDS[kind] if word else ""
        text = f"{lead}: {reason}" if lead and reason else (lead or reason)
        obj = super().__new__(cls, text)
        obj.kind = kind
        return obj


def _gap_cells(rng: str, mid: str, had_range: bool) -> tuple[str, str]:
    """A table's range and middle cells, with gap words where a value is missing."""
    if not rng and not mid:
        return Gap("unknown"), Gap("unknown")
    if not mid:
        # A range with no middle is missing one; a single value has no middle to show.
        return rng, Gap("unknown") if had_range else Gap("not_applicable")
    return rng or Gap("unknown"), mid


CSS_FILE = "hearing.css"
"""The style rules as a file: static ``data/hearing.css``; live ``GET /export/hearing.css``."""
API_CSS_HREF = "hearing.css"
"""From ``/api/v1/export/hearing?...`` this resolves to ``/api/v1/export/hearing.css``."""
STATIC_CSS_HREF = "../../hearing.css"
"""From ``data/ST/exports/<key>.hearing.html`` this resolves to ``data/hearing.css``."""


def run_key(reforms: Sequence[str], overrides: Mapping[str, Any] | None = None) -> str:
    """``baseline``, one reform id, ``package``, ``custom`` or a ``+`` joined mix."""
    from visionhousing.api.answers import run_key as key

    return key(list(reforms), dict(overrides or {}), list(PACKAGE))


def _txt(v: Any) -> str:
    if isinstance(v, Mapping):
        return str(v.get("text", ""))
    return "" if v is None else str(v)


def _shown_range(n: Mapping[str, Any] | None) -> tuple[str, str]:
    """``("P10 to P90", "P50")`` from a number's shown text, or blanks."""
    sh = (n or {}).get("shown") or {}
    if sh.get("p10") is not None and sh.get("p90") is not None:
        return f"{sh['p10']} to {sh['p90']}", str(sh.get("p50", ""))
    if sh.get("value") is not None:
        return str(sh["value"]), ""
    return "", ""


def _scenario_title(run: Mapping[str, Any], key: str) -> str:
    results = run.get("reform_results") or {}
    if key == "baseline":
        return "Today's rules (the baseline only)"
    if key == "package":
        return "All five benchmark reforms together"
    titles = [str((results.get(k) or {}).get("title") or k) for k in run.get("reforms") or []]
    return " + ".join(titles)


def _scope_lines(run: Mapping[str, Any]) -> list[str]:
    """What each reform's headline counts, with the Census-comparable figure beside it."""
    e = run.get("explanation") or {}
    numbers = e.get("numbers") or {}
    out: list[str] = []
    for k in run.get("reforms") or []:
        r = (run.get("reform_results") or {}).get(k) or {}
        title = str(r.get("title") or k)
        acc = r.get("accounting")
        if not acc:
            out.append(
                f"{title}: this run was saved before the outcome-accounting records, so the "
                "headline's scope is not stated here; the local app shows it."
            )
            continue
        head = acc.get("headline") or {}
        # The scope's words (payload contract: `scope` is an id, `scope_label` its words);
        # a run saved before the contract has words in `scope` and no label.
        scope = str(head.get("scope_label") or head.get("scope") or "")
        line = f"{title}: the headline counts {scope}." if scope else f"{title}:"
        records = f"reform_results.{k}.accounting.records."
        if head.get("is_comparable") is False:
            rng, mid = _shown_range(numbers.get(f"{records}comparable"))
            if rng:
                line += (
                    f" Census-comparable (Building Permits Survey definition): {rng}, middle {mid}."
                )
        elif head.get("is_comparable") is True:
            line += " It is the Census-comparable figure."
        # The other scopes beside the headline, never in it (each a record of the run).
        for c in head.get("companions") or []:
            rng, mid = _shown_range(numbers.get(f"{records}{c.get('record', '')}"))
            if rng and c.get("label"):
                line += f" Beside it, {c['label']}: {rng}, middle {mid}."
        out.append(line)
    return out


def _number_row(run: Mapping[str, Any], key: str, field: str, label: str) -> list[str] | None:
    """``[label, "P10 to P90", "P50"]`` of one readout record's shown text, or ``None``."""
    numbers = (run.get("explanation") or {}).get("numbers") or {}
    n = numbers.get(f"reform_results.{key}.readouts.{field}")
    rng, mid = _shown_range(n)
    if not rng and not mid:
        return None
    return [label, *_gap_cells(rng, mid, _has_range(n))]


def _has_range(n: Mapping[str, Any] | None) -> bool:
    sh = (n or {}).get("shown") or {}
    return sh.get("p10") is not None or sh.get("p90") is not None


def _readout(run: Mapping[str, Any], key: str, field: str) -> Mapping[str, Any]:
    r = ((run.get("reform_results") or {}).get(key) or {}).get("readouts") or {}
    return r.get(field) or {}


def _readout_text(run: Mapping[str, Any], key: str, name: str) -> str:
    r = ((run.get("reform_results") or {}).get(key) or {}).get("readout_texts") or {}
    return str(r.get(name) or "")


def _budget_lines(budget: Mapping[str, Any] | None) -> list[str]:
    """The ADU finance program's appropriation and net public cost (one budget-grid cell)."""
    if not budget:
        return []
    from visionhousing.api.budget_view import cell_key
    from visionhousing.ledger import load_ledger

    ledger = load_ledger()
    appropriation, award = (float(ledger[pid].central) for pid in BUDGET_LEDGER)
    want = cell_key({"arm": BUDGET_ARM, "appropriation": appropriation, "award": award})
    cell = next((c for c in budget.get("cells") or [] if c.get("key") == want), None)
    if cell is None or not (cell.get("net_cost") or {}).get("shown"):
        return []

    def rng(name: str) -> str:
        rec = cell.get(name) or {}
        sh = rec.get("shown") or {}
        return f"{sh.get('p50', '')} (likely {rec.get('likely', '')})" if sh else ""

    out = [
        "Paired with a state finance program (the budget-capped grant tested on the same "
        f"draws; an illustrative setting, not a proposal): appropriation "
        f"{cell.get('appropriation_text', '')} in awards of {cell.get('award_text', '')}; "
        f"net public cost {rng('net_cost')}, paid by the state budget."
    ]
    if rng("program_added"):
        out.append(
            f"The program adds {rng('program_added')} ADU authorizations on top of the law"
            + (
                f"; {rng('windfall')} awards go to owners who would have filed anyway."
                if rng("windfall")
                else "."
            )
        )
    return out


def _uncapped_note(alternatives: Mapping[str, Any] | None) -> str:
    """The warning printed under the appendix table when it lists an old uncapped variant."""
    rows = (alternatives or {}).get("rows") or []
    if not any(str(r[0]).endswith(UNCAPPED_TAG) for r in rows):
        return ""
    from visionhousing.api.cards import load_cards

    note = (load_cards().get("budget_target") or {}).get("uncapped_note") or ""
    return " ".join(str(note).split())


def _cost_blocks(
    run: Mapping[str, Any], budget: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """What each reform costs, and who bears it: one block per reform of the run.

    Each block is ``{"title", "lines", "rows"}``; ``rows`` are ``[label, range, middle]``
    of the cost records (:data:`COST_ROWS`); ``lines`` are the engine's cost sentence and
    who pays. A reform with no public cost keeps the engine's "No direct public cost".
    """
    reforms = list(run.get("reforms") or [])
    if not reforms:
        return [
            {
                "title": "Today's rules",
                "lines": ["No reform, so no public cost and no change in fee revenue."],
                "rows": [],
            }
        ]
    out = []
    for k in reforms:
        res = (run.get("reform_results") or {}).get(k) or {}
        kind = "fees" if k == "fees" or _readout(run, k, FEE_REPLACEMENT) else k
        rows = [
            row
            for field, label in COST_ROWS.get(kind, ())
            if (row := _number_row(run, k, field, label)) is not None
        ]
        lines = [x for x in [_readout_text(run, k, COST_TEXT)] if x]
        if kind == "fees" and rows:
            rep = _readout(run, k, FEE_REPLACEMENT)
            none = all(float(rep.get(q) or 0.0) == 0.0 for q in ("p10", "p50", "p90"))
            lines.append(
                "Who pays: no replacement funding is assumed (the backfill row), so the "
                "places that charge the fees carry the whole loss."
                if none
                else "Who pays: the state replaces part of the revenue (the backfill row); "
                "the places that charge the fees carry the rest."
            )
            recip = _readout_text(run, k, FEE_RECIPIENT_TEXT)
            if recip:
                lines.append(recip)
            numbers = (run.get("explanation") or {}).get("numbers") or {}
            zero_rec = numbers.get(f"reform_results.{k}.readouts.{FEE_ZERO_GAIN}") or {}
            zero = (zero_rec.get("shown") or {}).get("value")
            # Said only when some draws add no homes: "In 0% of the draws ..." says nothing.
            if zero and zero_rec.get("value") != 0:
                lines.append(
                    f"In {zero} of the modeled draws the cut adds no homes; the revenue is "
                    "given up in those draws too."
                )
            lines.append(
                "Backfill options, each run as a named alternative on the same draws: a "
                "funded state backfill (the state budget pays instead), a cut that delays "
                "fee-funded water and sewer capacity, and deferring fees to occupancy "
                "instead of cutting them."
            )
        if k == BUDGET_REFORM and len(reforms) == 1:
            lines += _budget_lines(budget)
        key_rows = [
            row
            for field, label in COST_ROWS.get(kind, ())
            if field in KEY_COST_FIELDS and (row := _number_row(run, k, field, label)) is not None
        ]
        out.append(
            {
                "title": str(res.get("title") or k),
                "lines": lines,
                "rows": rows,
                "key_rows": key_rows,
            }
        )
    return out


def _law_block(law: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not law:
        return None
    sw = law.get("statewide") or {}
    den = law.get("denominator") or {}
    rows = []
    for c in law.get("classes") or []:
        rec = (sw.get("classes") or {}).get(c.get("id")) or {}
        share = (rec.get("share") or {}).get("shown")
        count = (rec.get("count") or {}).get("shown")
        if share is None and count is None:
            continue
        rows.append(
            [
                str(c.get("word", c.get("id"))),
                str(share) if share is not None else Gap("unknown"),
                str(count) if count is not None else Gap("unknown"),
            ]
        )
    prov = law.get("provision") or {}
    lines = []
    if prov.get("citation"):
        # The payload's effective text is a whole sentence ("Effective <date>.", or why a
        # benchmark has none), so it follows the citation as its own sentence.
        line = f"Provision: {str(prov['citation']).rstrip('. ')}" + (
            f" ({prov.get('status')})" if prov.get("status") else ""
        )
        text = " ".join(str(prov.get("effective_text") or "").split()).rstrip(". ")
        if text:
            line += f". {text}."
        elif prov.get("effective_date"):
            line += f", effective {prov['effective_date']}."
        else:
            line += "."
        lines.append(line)
    cap = sw.get("capacity")
    if isinstance(cap, Mapping) and cap.get("text"):
        lines.append(f"Legal additional capacity statewide: {cap['text']}.")
    elif sw.get("capacity_note"):
        lines.append(str(sw["capacity_note"]))
    unres = (sw.get("unresolved_result_share") or {}).get("shown")
    if unres:
        lines.append(
            f"Share of the added homes that sits in places with unresolved local rules: {unres}."
        )
    return {
        "denominator": str(den.get("label", "")),
        "rows": rows,
        "lines": lines,
        "unresolved_share": (sw.get("unresolved_share") or {}).get("shown"),
    }


def _drivers(run: Mapping[str, Any], key: str) -> list[str]:
    e = run.get("explanation") or {}
    reforms = list(run.get("reforms") or [])
    if len(reforms) == 1:
        d = (e.get("drivers") or {}).get(reforms[0]) or {}
        items = [_txt(x.get("text")) for x in (d.get("items") or [])[:MAX_ITEMS]]
        if items:
            return items
        nar = (e.get("narrowing") or {}).get(reforms[0]) or {}
        return [_txt(x.get("text")) for x in (nar.get("items") or [])[:MAX_ITEMS]]
    w = e.get("waterfall") or {}
    out = []
    for st in w.get("steps") or []:
        rng, mid = _shown_range(st)
        shown = rng or mid
        out.append(f"{_txt(st.get('label'))}: {shown}" if shown else _txt(st.get("label")))
    return out


def _unknowns(run: Mapping[str, Any], law: Mapping[str, Any] | None) -> list[str]:
    e = run.get("explanation") or {}
    out: list[str] = []
    for k in run.get("reforms") or []:
        nar = (e.get("narrowing") or {}).get(k) or {}
        n = 1 if len(run.get("reforms") or []) > 1 else MAX_ITEMS
        out += [_txt(x.get("text")) for x in (nar.get("items") or [])[:n]]
        acc = ((run.get("reform_results") or {}).get(k) or {}).get("accounting") or {}
        for word in (acc.get("status") or {}).values():
            if word and str(word) not in out:
                out.append(str(word))
    lb = _law_block(law)
    if lb and lb.get("unresolved_share"):
        out.append(
            f"Local rules not yet read (unresolved): {lb['unresolved_share']} of "
            f"{lb['denominator']}; the engine uses its statewide fallback range there."
        )
    return [x for x in out if x]


def _limits(run: Mapping[str, Any]) -> list[str]:
    lim = (run.get("explanation") or {}).get("limits") or {}
    reforms = list(run.get("reforms") or [])
    per = MAX_ITEMS if len(reforms) <= 1 else 1
    out: list[str] = []
    for k in reforms:
        out += [_txt(t) for t in ((lim.get("reforms") or {}).get(k) or {}).get("items", [])[:per]]
    out += [_txt(t) for t in (lim.get("baseline") or {}).get("items", [])[:1]]
    out += [_txt(t) for t in (lim.get("general") or {}).get("items", [])[:2]]
    return [x for x in out if x]


def _query(run: Mapping[str, Any]) -> str:
    from visionhousing.api.answers import scenario_query

    sc = {
        "state": run.get("state"),
        "reforms": list(run.get("reforms") or []),
        "overrides": dict(run.get("overrides") or {}),
    }
    return scenario_query(sc)


def hearing_doc(
    run: Mapping[str, Any],
    card: Mapping[str, Any] | None = None,
    law: Mapping[str, Any] | None = None,
    *,
    run_date: str | None = None,
    alternatives: Mapping[str, Any] | None = None,
    budget: Mapping[str, Any] | None = None,
    context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The hearing brief as data (both formats draw this).

    Args:
        run: A run reply (``POST /run``: the result's ``to_dict()`` plus ``explanation``).
        card: The state's baseline card with its ``view`` (``api.baseline_view.view_for``).
        law: The "what this law changes" payload for the reform, or ``None`` (left out).
        run_date: Date to print, or ``None``.
        alternatives: The appendix rows (``api.alternatives.hearing_rows``), or ``None``.
        budget: The ADU budget grid's text view (``api.budget_view.grid_view``), or ``None``.
        context: The state's context reply (:func:`context_reply`, or the static
            ``ST/context.json``: :func:`static_context`), read only for the sunny-yard
            chart of the ADU and missing-middle appendix; ``None`` prints its gap line.
    """
    from visionhousing.api.answers import run_id

    e = run.get("explanation") or {}
    if not e:
        raise ValueError("the run has no explanation; the hearing brief needs it")
    stamp = e.get("stamp") or {}
    state = str(run.get("state") or stamp.get("state") or "")
    name = str(stamp.get("state_name") or state)
    reforms = list(run.get("reforms") or [])
    key = run_key(reforms, run.get("overrides"))
    title = _scenario_title(run, key)
    span = str(e.get("span") or "the five projected years")
    if key == "baseline":
        question = (
            f"How many homes would {name} likely authorize by building permit over {span} "
            "under today's rules?"
        )
    else:
        question = (
            f"Over {span}, how many more homes would {name} likely authorize by building "
            f"permit with {title[0].lower() + title[1:]}, compared with today's rules?"
        )
    head = e.get("headline") or {}
    # The transit status (api.status_view): a reform whose statewide range is hidden shows
    # its status text and measured contribution, never a range.
    from visionhousing.api.status_view import status_views

    views = run.get("status_views") or status_views(run)
    alone = views.get(reforms[0]) if len(reforms) == 1 else None
    hidden = alone is not None and not alone["shown"]
    rows = []
    for n in head.get("numbers") or []:
        rng, mid = _gap_cells(*_shown_range(n), _has_range(n))
        # The transit status's own words ("Not measured") stand in for a hidden range;
        # they carry the "Unknown" mark (gap.js: not_measured is an unknown).
        if hidden and n.get("key") == "added":
            rng = Gap("unknown", alone["hidden_word"], word=False)
            mid = alone["measured"]["text"]
        elif hidden and n.get("key") == "pct_change":
            rng = Gap("unknown", alone["not_shown"], word=False)
            mid = Gap("unknown", alone["not_shown"], word=False)
        elif alone is not None and alone["partial"] and n.get("key") == "added":
            rng = f"{rng} ({alone['label']})"
        rows.append([_txt(n.get("label")), rng, mid])
    status_lines = [
        v["package_note"] for v in views.values() if v.get("package_note") and len(reforms) > 1
    ] + [
        f"{v['title']}: {v['label']}."
        for v in views.values()
        if v["shown"] and v["partial"] and len(reforms) > 1
    ]
    view = (card or {}).get("view") if card else None
    baseline_rows = [[r["label"], r["text"]] for r in (view or {}).get("rows", [])]
    hashes = run.get("hashes") or {}
    reforms_arg = "package" if key == "package" else (",".join(reforms) or "none")
    cmd = (
        f"uv run visionhousing hearing-brief --state {state} --reforms {reforms_arg} "
        f"--seed {run.get('seed')} --draws {run.get('draws')}"
    )
    if run.get("overrides"):
        cmd += " --overrides " + ",".join(
            f"{k}~{v}" for k, v in sorted(dict(run["overrides"]).items())
        )
    from visionhousing.ledger import DEFAULT_DRAWS

    # The saved export holds the default runs only (no overrides, seed 0, default draws).
    saved = not run.get("overrides") and run.get("seed") == 0 and run.get("draws") == DEFAULT_DRAWS
    quick = (
        f"uv run visionhousing hearing-brief --state {state} --reforms {reforms_arg} "
        f"--static {STATIC_DATA}"
        if saved and not run.get("synthetic")
        else ""
    )
    return {
        "title": f"Hearing brief: {title}, {name}",
        "banner": str(stamp.get("disclaimer") or ""),
        "state": state,
        "key": key,
        "question": question,
        "sentence": alone["text"] if hidden else _txt(head.get("sentence")),
        "frequency": "" if hidden else _txt(head.get("frequency")),
        "answer_rows": rows,
        "scope": _scope_lines(run) + status_lines,
        "baseline_rows": baseline_rows,
        "baseline_note": ""
        if view
        else (
            Gap("not_applicable", "the synthetic test state has no baseline card.")
            if run.get("synthetic")
            else Gap("not_built", "no baseline card was built for this state.")
        ),
        "law": _law_block(law),
        "drivers": [] if hidden else _drivers(run, key),
        "unknowns": _unknowns(run, law),
        "limits": _limits(run),
        "cost": _cost_blocks(run, budget),
        "alternatives": _alt_gaps(alternatives),
        "sun": sun_block(context, key),
        "uncapped_note": _uncapped_note(alternatives),
        "stamp": {
            "run_id": run_id(run, key),
            "code": hashes.get("code", ""),
            "data": hashes.get("data", ""),
            "assumptions": hashes.get("assumptions", ""),
            "seed": run.get("seed"),
            "draws": run.get("draws"),
            "cycle": run.get("cycle") if run.get("cycle") is not None else Gap("unknown"),
            "run_date": run_date,
            "command": cmd,
            "quick": quick,
            "data_step": "make setup"
            if run.get("synthetic")
            else f"make setup && make data STATE={state}",
            "link": f"#/state?{_query(run)}",
            "card_source": (card or {}).get("source", ""),
            "disclaimer": str(stamp.get("disclaimer") or ""),
        },
    }


def _alt_gaps(alternatives: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The appendix table with "Not in this build" where an alternative has no run ("-")."""
    if not alternatives:
        return None
    out = dict(alternatives)
    out["rows"] = [
        [r[0], *(Gap("not_built") if c == "-" else c for c in r[1:-1]), r[-1]]
        for r in alternatives.get("rows") or []
    ]
    return out


# ------------------------------------------------------------------ sunny yards (appendix)

SUN_REFORMS = ("adu", "missing_middle")
"""The briefs whose appendix carries the sunny-yard chart (yards are where ADUs and small
infill go); every other brief leaves it out."""


def _first(col: Any) -> Any:
    """The state row's entry of a value column (the state level holds one row)."""
    if isinstance(col, list):
        return col[0] if col else None
    return col


def _gap_reason(message: str, kind: str) -> str:
    """A message without its leading gap word (the line prints the word itself)."""
    lead = f"{GAP_WORDS[kind]}: "
    return message[len(lead) :] if message.startswith(lead) else message


def sun_block(context: Mapping[str, Any] | None, key: str) -> dict[str, Any] | None:
    """The appendix's sunny-yard chart: the four days of the state's context records.

    Read only from the context reply (``context.store.payload`` or the static
    ``ST/context.json``): the day order, labels, tests, basis sentence and limits from its
    ``sun`` block (:func:`visionhousing.context.panel.sun_view`; worked out from the reply's
    entries when a file saved before that block lacks it), the printed value and range from
    the state row's ``text`` and ``range_text``, and the raw ``value``, ``low`` and ``high``
    only to place the marks. ``None`` for a brief that carries no chart; ``{"gap": ...}``
    when the state has no sunny-yard records.
    """
    if key not in SUN_REFORMS:
        return None
    from visionhousing.context.panel import load_panel, sun_view

    words = load_panel()["sun_view"]
    out: dict[str, Any] = {"title": words["title"]}
    ok = bool(context) and context.get("status") == "ok"
    view = (context or {}).get("sun") if ok else None
    if ok and not view:
        view = sun_view(str(context.get("state")), list(context.get("indicators") or []))
    if not view or view.get("status") != "ok":
        msg = str((view or {}).get("message") or (context or {}).get("message") or "")
        return {**out, "gap": Gap("not_built", _gap_reason(msg or words["not_built"], "not_built"))}
    state = (context.get("values") or {}).get("state") or {}
    defs = {d["id"]: d for d in context.get("indicators") or []}
    rows = []
    for day in view.get("days") or []:
        col = state.get(day["id"]) or {}
        value, low, high = (_first(col.get(f)) for f in ("value", "low", "high"))
        text, rng = str(_first(col.get("text")) or ""), str(_first(col.get("range_text")) or "")
        row = {"id": day["id"], "label": str(day["short"]), "test": str(day.get("test") or "")}
        if value is None:
            row.update(text=Gap("unknown", text), range="", marks=None)
        else:
            lo = low if low is not None else value
            hi = high if high is not None else value
            row.update(text=text, range=rng, marks=(float(lo), float(value), float(hi)))
        rows.append(row)
    if not rows:
        return {**out, "gap": Gap("not_built", _gap_reason(words["not_built"], "not_built"))}
    first = defs.get(rows[0]["id"]) or {}
    basis = str(_first((state.get(rows[0]["id"]) or {}).get("basis")) or first.get("basis") or "")
    # The borrowed yard correction (empty when not borrowed) is printed on its own line;
    # it also leads the limits, so the "largest limit" is the next one.
    correction = " ".join(str(view.get("correction") or "").split())
    limits = [x for x in view.get("limits") or [] if " ".join(str(x).split()) != correction]
    # A state row with no value says why, from its own record (``note_text``).
    reasons = []
    for r in rows:
        if r["marks"] is None:
            why = str(_first((state.get(r["id"]) or {}).get("note_text")) or "").strip()
            if why and why not in reasons:
                reasons.append(why)
    note = f"Not shown: {'; '.join(reasons)}." if reasons else ""
    return {
        **out,
        "correction": correction,
        "note": note,
        "badge": str(context.get("badge") or ""),
        "unit": str(first.get("unit") or ""),
        "basis": f"Basis: {basis}. {view.get('basis', '')}".strip() if basis else view.get("basis"),
        "limit": f"Largest limit: {limits[0]}" if limits else "",
        "heads": (
            words["day"],
            words["test"],
            f"{words['middle_value']} (tick) and {words['range'].lower()} (band)",
            words["middle_value"],
            words["range"],
        ),
        "rows": rows,
    }


def context_reply(state: str) -> dict[str, Any] | None:
    """The state's context reply (state row only), or ``None`` when it cannot be read.

    Optional by design, like the law section: the brief stands without it (the chart's
    gap line says so).
    """
    try:
        from visionhousing.context.store import payload

        return payload(state, levels=("state",))
    except Exception:  # optional appendix part: the brief stands without it
        return None


def static_context(data: Path, state: str) -> dict[str, Any] | None:
    """The context reply saved in a static export (``ST/context.json``), if any."""
    from visionhousing.export_static import read_saved

    path = Path(data) / state.upper() / "context.json"
    return read_saved(path) if path.is_file() else None


# ------------------------------------------------------------------ drawing

CSS = """
:root { --ink: #1d232b; --muted: #55606d; --rule: #d5d9de; --soft: #f3f5f7;
  --accent: #0b6e69; --accent-soft: #d7ecea; --warn: #8a4b00; --warn-soft: #fdf1e1; }
* { box-sizing: border-box; }
html { background: #ffffff; }
body { margin: 0 auto; max-width: 50rem; padding: 1.5rem 1.25rem 2rem; color: var(--ink);
  background: #ffffff; font: 14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto,
  "Helvetica Neue", Arial, sans-serif; font-variant-numeric: tabular-nums; }
h1 { font-size: 1.35rem; line-height: 1.2; margin: 0 0 .5rem; }
h2 { font-size: 1rem; margin: 1rem 0 .3rem; padding-top: .3rem;
  border-top: 2px solid var(--accent); }
h3 { font-size: .95rem; margin: .8rem 0 .25rem; }
p, li { margin: .2rem 0; }
ul { margin: .2rem 0 .4rem; padding-left: 1.2rem; }
.banner { background: var(--warn-soft); color: var(--warn); border-left: 4px solid var(--warn);
  padding: .35rem .6rem; font-weight: 600; margin: 0 0 .6rem; }
.question { font-weight: 600; }
.lead { background: var(--accent-soft); padding: .5rem .7rem; border-radius: 6px; }
table { border-collapse: collapse; width: 100%; margin: .3rem 0 .5rem; font-size: .9em; }
th, td { border-bottom: 1px solid var(--rule); padding: .25rem .4rem; vertical-align: top;
  text-align: left; }
th { background: var(--soft); font-weight: 600; }
td.r, th.r { text-align: right; white-space: nowrap; }
.small { font-size: .85em; color: var(--muted); }
.stamp { margin-top: .6rem; font-size: .85em; color: var(--muted); }
.stamp code { color: var(--ink); background: var(--soft); padding: 0 .2rem;
  overflow-wrap: anywhere; font-size: .95em; }
.appendix h2 { margin-top: 0; }
.gap { color: var(--muted); }
.gap-word { color: var(--ink); font-weight: 600; }
.gap-mark { display: inline-block; width: .85em; height: .85em; margin-right: .3em;
  vertical-align: -.1em; border: 1px solid #8c96a1; border-radius: 2px; background: #ffffff; }
.gap-mark[data-gap="unknown"] {
  background: repeating-linear-gradient(135deg, #8c96a1 0 1.5px, #eceff2 1.5px 4px); }
.gap-mark[data-gap="none_picked"] { border-style: dashed; }
.gap-mark[data-gap="measured_none"] {
  background: linear-gradient(#55606d, #55606d) center / 60% 2px no-repeat, #ffffff; }
.gap-mark[data-gap="not_applicable"] { background: linear-gradient(to top right,
  transparent calc(50% - 1px), #8c96a1 calc(50% - 1px) calc(50% + 1px),
  transparent calc(50% + 1px)), #f3f5f7; }
.gap-mark[data-gap="not_built"] { border: 2px dotted #8c96a1; background: #f3f5f7; }
.gap-mark[data-gap="working"] { border-radius: 50%; background: var(--accent); }
.sun-badge { display: inline-block; font-size: .8em; font-weight: 600; color: var(--muted);
  border: 1px solid var(--rule); border-radius: 3px; padding: 0 .3rem; }
.sun-chart { width: 9rem; height: .8rem; display: block; }
.sun-track { fill: #e6e9ed; }
.sun-range { fill: #9fd0cb; }
.sun-mid { fill: var(--accent); }
@page { size: letter; margin: 0.5in 0.55in 0.55in; }
@media print {
  body { max-width: none; padding: 0; font-size: 9pt; line-height: 1.35; }
  h1 { font-size: 13pt; }
  h2 { font-size: 10pt; margin: .55rem 0 .2rem; padding-top: .2rem; }
  h3 { font-size: 9.5pt; margin: .5rem 0 .15rem; }
  table { margin: .2rem 0 .3rem; }
  th, td { padding: .12rem .35rem; }
  p, li { margin: .1rem 0; }
  .appendix { break-before: page; }
  h2, h3 { break-after: avoid; }
  tr, .lead, .banner { break-inside: avoid; }
  .banner, .lead, th, .gap-mark, .sun-chart {
    print-color-adjust: exact; -webkit-print-color-adjust: exact; }
}
""".strip()


def _gap_html(g: Gap) -> str:
    """A gap's mark, word and reason (the mark is hidden from screen readers)."""
    mark = f'<span class="gap-mark" data-gap="{g.kind}" aria-hidden="true"></span>'
    word = GAP_WORDS[g.kind]
    if str(g).startswith(word):
        rest = str(g)[len(word) :]
        return f'{mark}<span class="gap-word">{escape(word)}</span>{escape(rest)}'
    return mark + escape(str(g))


def _td(c: str, a: str) -> str:
    if isinstance(c, Gap):
        cls = "r gap" if a == "r" else "gap"
        return f'<td class="{cls}" data-gap="{c.kind}">{_gap_html(c)}</td>'
    return f"<td{' class="r"' if a == 'r' else ''}>{escape(c)}</td>"


def _table(head: Sequence[str], rows: Sequence[Sequence[str]], align: str) -> str:
    th = "".join(
        f'<th scope="col"{' class="r"' if a == "r" else ""}>{escape(h)}</th>'
        for h, a in zip(head, align, strict=True)
    )
    body = "".join(
        "<tr>"
        + "".join(
            (f'<th scope="row">{escape(c)}</th>' if i == 0 else _td(c, a))
            for i, (c, a) in enumerate(zip(row, align, strict=True))
        )
        + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def _ul(items: Sequence[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>"


def _sun_svg(row: Mapping[str, Any]) -> str:
    """One day's mark: the range as a band and the middle as a tick, on a 0-to-all track.

    The positions are the record's own value, low and high (shares from 0 to 1) scaled to
    the drawing's width; no number is printed in the drawing.
    """
    lo, mid, hi = row["marks"]
    x = [max(0.0, min(1.0, v)) * 100 for v in (lo, mid, hi)]
    label = f"{row['label']}: {row['text']}" + (f", {row['range']}" if row["range"] else "")
    return (
        f'<svg class="sun-chart" viewBox="0 0 100 10" preserveAspectRatio="none" role="img" '
        f'aria-label="{escape(label)}">'
        '<rect class="sun-track" x="0" y="4" width="100" height="2" fill="#e6e9ed"/>'
        f'<rect class="sun-range" x="{x[0]:.2f}" y="2" width="{x[2] - x[0]:.2f}" height="6" '
        'fill="#9fd0cb"/>'
        f'<rect class="sun-mid" x="{max(0.0, x[1] - 0.8):.2f}" y="0" width="1.6" height="10" '
        'fill="#0b6e69"/></svg>'
    )


def _sun_html(block: Mapping[str, Any]) -> str:
    """The appendix's sunny-yard part: badge, chart table, basis, largest limit."""
    if block.get("gap") is not None:
        g = block["gap"]
        return f'<p class="gap" data-gap="{g.kind}">{_gap_html(g)}</p>'
    day, test, chart, middle, rng = block["heads"]
    body = "".join(
        f'<tr><th scope="row">{escape(r["label"])}</th><td>{escape(r["test"])}</td>'
        + (
            f"<td>{_sun_svg(r)}</td>" + _td(r["text"], "r") + _td(r["range"], "r")
            if r["marks"] is not None
            else "<td></td>" + _td(r["text"], "r") + "<td></td>"
        )
        + "</tr>"
        for r in block["rows"]
    )
    head = "".join(
        f'<th scope="col"{' class="r"' if i > 2 else ""}>{escape(h)}</th>'
        for i, h in enumerate((day, test, chart, middle, rng))
    )
    return (
        f'<p><span class="sun-badge">{escape(block["badge"])}</span> '
        f'<span class="small">{escape(block["unit"])}; the whole state.</span></p>'
        f'<table class="sun"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
        + "".join(
            f'<p class="small">{escape(block[k])}</p>'
            for k in ("note", "correction")
            if block.get(k)
        )
        + f'<p class="small">{escape(block["basis"])}</p>'
        + (f'<p class="small">{escape(block["limit"])}</p>' if block["limit"] else "")
    )


def _sun_md(block: Mapping[str, Any]) -> list[str]:
    if block.get("gap") is not None:
        return [str(block["gap"]), ""]
    day, test, _chart, middle, rng = block["heads"]
    rows = [[r["label"], r["test"], r["text"], r["range"]] for r in block["rows"]]
    out = [f"*{block['badge']}* ({block['unit']}; the whole state)", ""]
    out += [*_md_table((day, test, middle, rng), rows), ""]
    for k in ("note", "correction"):
        if block.get(k):
            out += [block[k], ""]
    out += [block["basis"], ""]
    return out + ([block["limit"], ""] if block["limit"] else [])


ALT_HEAD = ("Alternative", "Added, middle (likely range)", "Change from benchmark", "Status")


def _alternatives_html(alt: Mapping[str, Any] | None) -> str:
    """The appendix part "alternatives at a glance" on its own (the headline line, the rows)."""
    if not alt:
        return ""
    return (
        "<section><h3>B. Named alternatives at a glance</h3>"
        f"<p>{escape(alt['headline'])}</p>"
        + _table(ALT_HEAD, alt["rows"], "lrrl")
        + f'<p class="small">{escape(alt["note"])}</p></section>'
    )


def _stamp_lines(s: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The reproduce block: ``(words, command or id)`` pairs (the second part is code)."""
    lines = [("Run id:", str(s["run_id"]))]
    if s.get("quick"):
        lines.append(
            (
                "Quick check on a fresh copy of the repository (after `make setup`; reads the "
                "saved export in about a second):",
                str(s["quick"]),
            )
        )
    lines.append((f"Full rerun (after `{s['data_step']}`; runs the engine):", str(s["command"])))
    lines.append(
        (
            "Reopen the view: add this to the tool's address (`make app` serves it locally):",
            str(s["link"]),
        )
    )
    return lines


def _fingerprint_lines(s: Mapping[str, Any]) -> list[str]:
    lines = [
        f"Code version: {s['code']}",
        f"Data manifest: {s['data']}",
        f"Assumption set: {s['assumptions']}",
        f"Seed: {s['seed']} \u00b7 Draws: {s['draws']} \u00b7 Cycle: {s['cycle']}"
        + (f" \u00b7 Run date: {s['run_date']}" if s.get("run_date") else ""),
    ]
    if s.get("card_source"):
        lines.append(f"Baseline card: {s['card_source']}")
    return lines


COST_HEAD = ("Money, five years", "Likely range", "Middle")
MAIN_UNKNOWNS = 5
"""Unknowns printed in the brief; the rest go to the appendix (so it stays two pages)."""
MAIN_LIMITS = 6
"""Limits printed in the brief; the rest go to the appendix."""
APPENDIX_TITLE = "Appendix: detail behind the two-page brief"
APPENDIX_NOTE = (
    "This page and any after it are an appendix. The brief itself is the two pages before it."
)


def _parts(doc: Mapping[str, Any], appendix: bool = True) -> list[tuple[str, Any]]:
    """The brief as an ordered list of drawing steps; both formats draw the same list.

    Steps: ``("h1"|"h2"|"h3"|"p"|"lead"|"question"|"strong"|"small"|"banner", text)``,
    ``("ul", items)``, ``("table", (head, rows, align))``, ``("stamp", lines)``,
    ``("appendix", None)`` (the page break before the appendix), ``("section", id)``,
    ``("gap", Gap)`` (a line with no number) and ``("sun", block)`` (the sunny-yard chart).
    """
    o: list[tuple[str, Any]] = [("h1", doc["title"])]
    if doc["banner"]:
        o.append(("banner", doc["banner"]))
    o += [("section", "q"), ("h2", "The question"), ("question", doc["question"])]
    o += [("section", "a"), ("h2", "The answer, as a likely range"), ("lead", doc["sentence"])]
    if doc["answer_rows"]:
        o.append(("table", (("Figure", "Likely range", "Middle"), doc["answer_rows"], "lrr")))
    if doc["frequency"]:
        o.append(("p", doc["frequency"]))
    if doc["scope"]:
        o += [("strong", "What the headline counts"), ("ul", doc["scope"])]
    if appendix:
        o.append(("small", "The baseline card (what the baseline uses) is in Appendix A."))
    o += [("section", "c"), ("h2", "What it costs, and who bears it")]
    many = len(doc["cost"]) > 1
    # Several reforms: the no-cost ones share one list; money tables keep their key rows here
    # and appear in full in the appendix.
    plain = [b for b in doc["cost"] if many and not b["rows"]]
    if plain:
        o.append(("ul", [f"{b['title']}: {' '.join(b['lines'])}" for b in plain]))
    for block in doc["cost"]:
        if block in plain:
            continue
        if many:
            o.append(("strong", block["title"]))
        if block["lines"]:
            o.append(("ul", block["lines"]))
        rows = block["key_rows"] if many else block["rows"]
        if rows:
            o.append(("table", (COST_HEAD, rows, "lrr")))
    law = doc.get("law")
    if law:
        o += [("section", "l"), ("h2", "What the law changes")]
        if law["rows"]:
            head = ("Answer", f"Share of {law['denominator']}", "Count")
            o.append(("table", (head, law["rows"], "lrr")))
        if law["lines"]:
            o.append(("ul", law["lines"]))
    for sid, head, items in (
        ("d", "Main drivers", doc["drivers"]),
        ("u", "What is unknown", doc["unknowns"][:MAIN_UNKNOWNS]),
        ("m", "What the model cannot tell you", doc["limits"][:MAIN_LIMITS]),
    ):
        if items:
            o += [("section", sid), ("h2", head), ("ul", items)]
    more = doc["unknowns"][MAIN_UNKNOWNS:] + doc["limits"][MAIN_LIMITS:]
    if more and appendix:
        o.append(("small", "More unknowns and limits are in Appendix D."))
    o.append(("stamp", _stamp_lines(doc["stamp"])))
    if not appendix:
        return o
    o += [("appendix", None), ("h2", APPENDIX_TITLE), ("small", APPENDIX_NOTE)]
    o.append(("h3", "A. The baseline"))
    if doc["baseline_rows"]:
        o.append(("table", (("Item", "What the baseline uses"), doc["baseline_rows"], "ll")))
    else:
        o.append(("gap", doc["baseline_note"]))
    alt = doc.get("alternatives")
    if alt:
        o += [("h3", "B. Named alternatives at a glance"), ("p", alt["headline"])]
        o += [("table", (ALT_HEAD, alt["rows"], "lrrl")), ("small", alt["note"])]
        if doc.get("uncapped_note"):
            o.append(("p", f"Old uncapped variants: {doc['uncapped_note']}"))
    o += [("h3", "C. Run fingerprints"), ("ul", _fingerprint_lines(doc["stamp"]))]
    if more:
        o += [("h3", "D. More unknowns and limits"), ("ul", more)]
    full = [b for b in doc["cost"] if many and len(b["rows"]) > len(b["key_rows"])]
    for block in full:
        o += [("h3", f"E. {block['title']}: the money in full")]
        o.append(("table", (COST_HEAD, block["rows"], "lrr")))
    # Background only, so it stays in the appendix, after everything about the estimate.
    if doc.get("sun"):
        o += [("h3", f"F. Background: {doc['sun']['title'].lower()}"), ("sun", doc["sun"])]
    return o


def to_html(doc: Mapping[str, Any], css_href: str | None = None, *, appendix: bool = True) -> str:
    """The hearing brief as one print-ready HTML page (two US Letter pages, then the appendix).

    With no ``css_href`` the style rules are inline, so the file is self-contained (the CLI's
    file, opened from disk). A web page under a Content Security Policy that allows styles
    only from its own site (the app and the static site) gets ``css_href`` instead: a link
    to the same rules saved as a file (:data:`CSS_FILE`), never an inline block. With
    ``appendix=False`` the appendix is left out (the page-count check prints the brief alone).
    """
    p: list[str] = []
    open_section = False
    sid = ""
    for kind, value in _parts(doc, appendix):
        if kind in ("section", "appendix", "stamp") and open_section:
            p.append("</section>")
            open_section = False
        if kind == "section":
            sid = str(value)
            p.append(f'<section aria-labelledby="h-{sid}">')
            open_section = True
        elif kind == "appendix":
            sid = "x"
            p.append('<section class="appendix" aria-labelledby="h-x">')
            open_section = True
        elif kind == "h1":
            p.append(f"<h1>{escape(value)}</h1>")
        elif kind == "h2":
            p.append(f'<h2 id="h-{sid}">{escape(value)}</h2>')
        elif kind == "h3":
            p.append(f"<h3>{escape(value)}</h3>")
        elif kind in ("banner", "lead", "question", "small"):
            p.append(f'<p class="{kind}">{escape(value)}</p>')
        elif kind == "p":
            p.append(f"<p>{escape(value)}</p>")
        elif kind == "strong":
            p.append(f"<p><strong>{escape(value)}</strong></p>")
        elif kind == "ul":
            p.append(_ul(value))
        elif kind == "table":
            p.append(_table(*value))
        elif kind == "gap":
            p.append(f'<p class="gap" data-gap="{value.kind}">{_gap_html(value)}</p>')
        elif kind == "sun":
            p.append(_sun_html(value))
        elif kind == "stamp":
            p.append(
                '<footer class="stamp" aria-label="Reproduce this brief">'
                '<h2 id="h-r">Reproduce</h2>'
                + "".join(f"<p>{escape(t)} <code>{escape(c)}</code></p>" for t, c in value)
                + f"<p><strong>{escape(doc['stamp']['disclaimer'])}</strong></p></footer>"
            )
    if open_section:
        p.append("</section>")
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(doc['title'])}</title>\n"
        + (
            f'<link rel="stylesheet" href="{escape(css_href)}">\n'
            if css_href
            else f"<style>\n{CSS}\n</style>\n"
        )
        + "</head>\n<body>\n"
        "<main>\n" + "\n".join(p) + "\n</main>\n</body>\n</html>\n"
    )


def _md_cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _md_table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(_md_cell(c) for c in r) + " |" for r in rows]
    return out


def to_markdown(doc: Mapping[str, Any], *, appendix: bool = True) -> str:
    """The hearing brief as Markdown (same content as the HTML page)."""
    o: list[str] = []
    for kind, value in _parts(doc, appendix):
        if kind == "h1":
            o += [f"# {value}", ""]
        elif kind == "h2":
            o += [f"## {value}", ""]
        elif kind == "h3":
            o += [f"### {value}", ""]
        elif kind == "banner":
            o += [f"> **{value}**", ""]
        elif kind in ("question", "strong"):
            o += [f"**{value}**", ""]
        elif kind in ("lead", "p", "small", "gap"):
            o += [str(value), ""]
        elif kind == "sun":
            o += _sun_md(value)
        elif kind == "ul":
            o += [*[f"- {x}" for x in value], ""]
        elif kind == "table":
            head, rows, _ = value
            o += [*_md_table(head, rows), ""]
        elif kind == "stamp":
            o += ["## Reproduce", "", *[f"{t} `{c}`  " for t, c in value]]
            o += [f"**{doc['stamp']['disclaimer']}**", ""]
        elif kind == "appendix":
            o += ["---", ""]
    return "\n".join(o).rstrip("\n") + "\n"


def render(
    run: Mapping[str, Any],
    fmt: str = "html",
    *,
    card: Mapping[str, Any] | None = None,
    law: Mapping[str, Any] | None = None,
    run_date: str | None = None,
    css_href: str | None = None,
    alternatives: Mapping[str, Any] | None = None,
    budget: Mapping[str, Any] | None = None,
    context: Mapping[str, Any] | None = None,
) -> str:
    """The hearing brief of a run reply as ``html`` or ``md`` text (see :func:`to_html`)."""
    if fmt not in FORMATS:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}")
    doc = hearing_doc(run, card, law, run_date=run_date, alternatives=alternatives,
                      budget=budget, context=context)  # fmt: skip
    return to_html(doc, css_href) if fmt == "html" else to_markdown(doc)


def hearing_from_result(
    result: Any,
    *,
    card: Mapping[str, Any] | None = None,
    law: Mapping[str, Any] | None = None,
    fmt: str = "html",
    run_date: str | None = None,
    css_href: str | None = None,
    alternatives: Mapping[str, Any] | None = None,
    budget: Mapping[str, Any] | None = None,
    context: Mapping[str, Any] | None = None,
) -> str:
    """Render from an engine result: the run reply is built exactly as ``POST /run`` builds it."""
    from visionhousing.api import service

    drivers = len(list(result.reform_ids)) == 1
    payload, status = service.explanation(result, drivers=drivers)
    reply = json.loads(
        service.dumps({**result.to_dict(), "explanation": payload, "explanation_status": status})
    )
    return render(reply, fmt, card=card, law=law, run_date=run_date, css_href=css_href,
                  alternatives=alternatives, budget=budget, context=context)  # fmt: skip


def hearing_reply(ctx: Any, folder: Path, result: Any) -> bytes:
    """The API's ``GET /export/hearing`` body: the brief of a run, with the state's card.

    The baseline card is compared with this run's baseline record; the law section is
    added for one reform when its payload exists; the ADU and missing-middle appendix reads
    the state's context records for its sunny-yard chart.
    """
    from visionhousing.api.baseline_view import view_for

    card = (
        None
        if result.synthetic
        else view_for(result.state, result.baseline.model_dump(mode="json"))
    )
    reforms = list(result.reform_ids)
    law = (
        law_payload(ctx, folder, reforms[0], result)
        if len(reforms) == 1 and not result.synthetic
        else None
    )
    alts = _cached_alternatives(ctx, result) if len(reforms) == 1 else None
    return hearing_from_result(
        result, card=card, law=law, css_href=API_CSS_HREF, alternatives=alts,
        budget=_cached_budget(ctx, result), context=_sun_context(result.state, reforms),
    ).encode("utf-8")  # fmt: skip


def _sun_context(state: str, reforms: Sequence[str]) -> dict[str, Any] | None:
    """The context reply, read only for a brief that carries the sunny-yard chart."""
    return context_reply(state) if run_key(reforms) in SUN_REFORMS else None


def _cached_budget(ctx: Any, result: Any) -> dict[str, Any] | None:
    """The ADU budget grid's text view, from the disk cache only (never a run).

    Only for a default real-state ADU benchmark run (the grid is worked out on its draws).
    """
    from visionhousing.ledger import DEFAULT_DRAWS

    if list(result.reform_ids) != [BUDGET_REFORM] or result.synthetic or result.overrides:
        return None
    if result.seed != 0 or result.draws != DEFAULT_DRAWS:
        return None
    try:
        from visionhousing.api.budget_grid import grid_payload
        from visionhousing.api.budget_view import grid_view

        grid = grid_payload(ctx, seed=result.seed, draws=result.draws, compute=False)
        return json.loads(json.dumps(grid_view(grid), default=str)) if grid else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _cached_alternatives(ctx: Any, result: Any) -> dict[str, Any] | None:
    """The appendix rows of a default benchmark run, from the disk cache only (never a run)."""
    from visionhousing.api import alternatives as alt
    from visionhousing.ledger import DEFAULT_DRAWS

    key = next(iter(result.reform_ids))
    if key not in PACKAGE or result.overrides or result.seed != 0:
        return None
    if result.draws != DEFAULT_DRAWS and not result.synthetic:
        return None
    try:
        body = alt.payload(ctx, seed=result.seed, draws=result.draws, compute=False)
    except (OSError, ValueError, KeyError):
        return None
    return _appendix(alt.reform_view(body, key)) if body else None


def _appendix(view: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The appendix rows of a reform's alternatives view; old uncapped variants say so."""
    from visionhousing.api import alternatives as alt

    if not view:
        return None
    # The variant titles carry the words themselves now; add them only to a title
    # saved before that, so the appendix never says them twice.
    rows = [
        {**r, "title": f"{r['title']}{UNCAPPED_TAG}"}
        if r.get("id") in UNCAPPED and not str(r.get("title", "")).endswith(UNCAPPED_TAG)
        else r
        for r in view.get("rows") or []
    ]
    return alt.hearing_rows({**view, "rows": rows})


def context_folder(ctx: Any) -> Path:
    """The folder a loaded context's data were read from.

    The loader records it in ``derived`` (``PACK_FOLDER_KEY``), so a context read from
    another pack folder (a copy, ``VISIONHOUSING_PACKS``) reads its law tables from that
    same folder. A context built by hand falls back to the state's default pack folder.
    """
    from visionhousing.engine.context import PACK_FOLDER_KEY, pack_dir

    folder = getattr(ctx, "derived", {}).get(PACK_FOLDER_KEY)
    return Path(folder) if folder is not None else pack_dir(ctx.state)


def law_payload(ctx: Any, folder: Path, key: str, result: Any) -> dict[str, Any] | None:
    """The "what this law changes" payload of one reform, or ``None`` when there is none.

    Optional by design: a state or reform without that view (or any failure reading
    it) leaves the section out of the brief rather than stopping it.
    """
    try:
        from visionhousing.api import law_changes as lc

        tables = lc.read_tables(folder)
        if key not in lc.load_settings().get("reforms", {}):
            return None
        return json.loads(json.dumps(lc.build_payload(ctx, key, tables, result), default=str))
    except Exception:  # optional section: the brief stands without it
        return None


# ------------------------------------------------------------------ command


def add_parser(sub: Any) -> None:
    """Add ``hearing-brief`` to the command line."""
    p = sub.add_parser(
        "hearing-brief",
        help="Write the two-page hearing brief of one state and reform (or the package)",
    )
    p.add_argument("--state", required=True)
    p.add_argument("--reforms", default="adu", help="reform ids, 'package' or 'none'")
    p.add_argument("--format", choices=FORMATS, default="html")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--draws", type=int, default=2000)
    p.add_argument("--date", default=None, help="run date to print (YYYY-MM-DD); default none")
    p.add_argument(
        "--overrides",
        default="",
        help="assumption overrides as in a share link: id~l|c|h or id~number, comma-separated",
    )
    p.add_argument(
        "--static",
        type=Path,
        default=None,
        help="read a saved static export (e.g. web/public/data) instead of running the engine",
    )
    p.add_argument(
        "--refresh-static",
        type=Path,
        default=None,
        help="write the baseline card and every saved run's hearing brief into a static "
        "export folder (states comma-separated in --state); no engine run",
    )


def _overrides_arg(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in (text or "").split(","):
        if not item.strip():
            continue
        key, _, value = item.strip().partition("~")
        words = {"l": "low", "c": "central", "h": "high"}
        if value in words.values():
            out[key] = value
        else:
            out[key] = words[value] if value in words else float(value)
    return out


def _reforms_arg(text: str) -> list[str]:
    t = (text or "").strip()
    if t in ("", "none", "baseline"):
        return []
    if t == "package":
        return list(PACKAGE)
    return [x.strip() for x in t.split(",") if x.strip()]


def from_static(data: Path, state: str, reforms: list[str]) -> tuple[dict, dict | None]:
    """The saved run and baseline card of a scenario in a static export folder."""
    from visionhousing.export_static import read_saved

    code = state.upper()
    key = run_key(reforms)
    path = Path(data) / code / "runs" / f"{key}.json"
    if not path.is_file():
        raise FileNotFoundError(f"{path} is not in this export")
    card_path = Path(data) / code / "baseline-card.json"
    card = read_saved(card_path) if card_path.is_file() else None
    if card is None:
        summary = Path(data) / code / "summary.json"
        card = (read_saved(summary) or {}).get("baseline_card") if summary.is_file() else None
    return read_saved(path), card


def refresh_static(data: Path, state: str) -> list[Path]:
    """Bring a saved static export of one state up to the current file layout, lightly.

    Writes ``ST/baseline-card.json`` (``api.baseline_view.write_static``) and one
    ``ST/exports/<key>.hearing.html`` per saved run, from the saved run files (no engine
    run), and records ``schema_version``, ``baseline_card`` and ``hearing_briefs`` in
    ``ST/index.json``. A full ``visionhousing export-static`` writes the same files.
    """
    from visionhousing.api.baseline_view import write_static
    from visionhousing.export_static import STATIC_SCHEMA_VERSION, read_saved

    code = state.upper()
    folder = Path(data) / code
    idx_path = folder / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8"))
    written = write_static(Path(data), [code])
    css = Path(data) / CSS_FILE
    css.write_text(CSS + "\n", encoding="utf-8")
    written.append(css)
    card_path = folder / "baseline-card.json"
    card = read_saved(card_path) if card_path.is_file() else None
    briefs: list[str] = []
    saved_context = static_context(Path(data), code)
    for key in [*(index.get("runs") or []), *(index.get("extra_runs") or [])]:
        run_path = folder / "runs" / f"{key}.json"
        if not run_path.is_file():
            continue
        run = read_saved(run_path)
        if not run.get("explanation"):
            continue
        out = folder / "exports" / f"{key}.hearing.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        appendix, budget = static_extras(Path(data), code, key)
        out.write_text(render(run, "html", card=card, css_href=STATIC_CSS_HREF,
                              alternatives=appendix, budget=budget,
                              context=saved_context), encoding="utf-8")  # fmt: skip
        written.append(out)
        briefs.append(key)
    new = {"schema_version": STATIC_SCHEMA_VERSION}
    new.update({k: v for k, v in index.items() if k != "schema_version"})
    new["hearing_briefs"] = briefs
    new["baseline_card"] = card is not None
    idx_path.write_text(json.dumps(new, indent=1), encoding="utf-8")
    written.append(idx_path)
    return written


def _static_alternatives(body: Mapping[str, Any] | None, key: str) -> dict[str, Any] | None:
    """The appendix rows of a saved run from the export's ``alternatives.json``, if any."""
    if not body or key not in PACKAGE:
        return None
    from visionhousing.api import alternatives as alt

    return _appendix(alt.reform_view(body, key))


def static_extras(data: Path, state: str, key: str) -> tuple[dict | None, dict | None]:
    """The appendix rows and (ADU only) the budget grid view saved in a static export."""
    from visionhousing.api.budget_view import STATIC_FILE
    from visionhousing.export_static import read_saved

    folder = Path(data) / state.upper()
    alt_path = folder / "alternatives.json"
    alts = _static_alternatives(read_saved(alt_path), key) if alt_path.is_file() else None
    grid_path = folder / STATIC_FILE
    budget = None
    if key == BUDGET_REFORM and grid_path.is_file():
        budget = (read_saved(grid_path) or {}).get("view")
    return alts, budget


def _no_pack(state: str, reforms_arg: str, err: Exception) -> int:
    """Say plainly that the state's data pack is missing, and how to proceed (no traceback)."""
    import sys

    print(
        f"{err}\n\nThis copy has no data pack for {state}. Either rebuild the brief from the "
        f"saved export (no data needed):\n  uv run visionhousing hearing-brief --state {state} "
        f"--reforms {reforms_arg} --static {STATIC_DATA}\nor build the pack first "
        f"(downloads public data):\n  make data STATE={state}",
        file=sys.stderr,
    )
    return 2


def command(args: Any) -> int:
    """Write the brief and print where it went."""
    if args.refresh_static is not None:
        for code in args.state.upper().split(","):
            for path in refresh_static(args.refresh_static, code):
                print(path)
        return 0
    reforms = _reforms_arg(args.reforms)
    state = args.state.upper()
    if args.static is not None:
        try:
            run, card = from_static(args.static, state, reforms)
        except FileNotFoundError as err:
            import sys

            print(f"{err}: the saved export holds the default runs only "
                  "(no overrides, seed 0, 2,000 draws).", file=sys.stderr)  # fmt: skip
            return 2
        alts, budget = static_extras(args.static, state, run_key(reforms))
        text = render(run, args.format, card=card, run_date=args.date, alternatives=alts,
                      budget=budget, context=static_context(args.static, state))  # fmt: skip
    else:
        from visionhousing.api.baseline_view import view_for
        from visionhousing.engine import run as engine_run

        overrides = _overrides_arg(args.overrides)
        try:
            result = engine_run(state, reforms, overrides, seed=args.seed, draws=args.draws)
        except FileNotFoundError as err:
            return _no_pack(state, args.reforms, err)
        baseline = result.baseline.model_dump(mode="json")
        card = None if result.synthetic else view_for(state, baseline)
        law = None
        alts = None
        budget = None
        rc = getattr(result, "run_context", None)
        if len(reforms) == 1 and not result.synthetic and rc is not None:
            law = law_payload(rc.state, context_folder(rc.state), reforms[0], result)
        if len(reforms) == 1 and rc is not None:
            alts = _cached_alternatives(rc.state, result)
            budget = _cached_budget(rc.state, result)
        text = hearing_from_result(result, card=card, law=law, fmt=args.format, run_date=args.date,
                                   alternatives=alts, budget=budget,
                                   context=_sun_context(state, reforms))  # fmt: skip
    out = (
        args.out
        or Path("outputs") / "reports" / f"{state}-{run_key(reforms)}-hearing.{args.format}"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out)
    return 0
