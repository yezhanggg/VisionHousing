"""The slide-deck builder (``scripts/build_deck.py``), run offline on Testland.

The Challenge allows at most 30 slides, as a PDF. The builder must stay under that, take
every number from the engine's replies (each one listed with its source in numbers.json),
and print one 16:9 page per slide.
"""

from __future__ import annotations

import json
import re

import pytest

import build_deck as bd
from visionhousing.api import create_app
from visionhousing.engine.records import format_number
from visionhousing.explain.numbers import count
from visionhousing.export_static import _Caller, export_static

DRAWS = 100
ROWS = ("baseline", *bd.BENCHMARKS, "package")
RESTATED = "What changed since the first edition"


def _record(run: dict, row: str) -> dict:
    """The record a restatement row names, in a saved run."""
    if row == "baseline":
        return run["baseline"]
    if row == "package":
        return run["package"]["combined"]
    return run["reform_results"][row]["added"]


def _cell(rec: dict, scale: float = 1.0) -> str:
    """A restatement cell as the table writes it (the engine's own full figures)."""
    p10, p50, p90 = (format_number(scale * float(rec[q])) for q in ("p10", "p50", "p90"))
    return f"{p50} ({p10} to {p90}) units"


def write_restatement(data_dir, path, new_scale: float = 1.0) -> dict:
    """A restatement table for Testland, written to ``path``.

    "old" is a made-up earlier edition (1.5 x); "new" is the export's own records (times
    ``new_scale``, to fake a table made from another run).
    """
    rows = []
    for row in ROWS:
        run = bd.read_file(data_dir / "TL" / "runs" / f"{'adu' if row == 'baseline' else row}.json")
        rec = _record(run, row)
        rows.append(
            {
                "row": row,
                "old": _cell(rec, 1.5),
                "new": _cell(rec, new_scale),
                "causes": ["baseline rule re-selected"] if row != "missing_middle" else [],
            }
        )
    table = {
        "published_on": "2026-11-26",
        "states": {
            "TL": {
                "rows": rows,
                "ranking": [{"new": "Reform A adds more homes than reform B in 51% of draws."}],
            }
        },
    }
    path.write_text(json.dumps(table), encoding="utf-8")
    return table


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """Testland exported as the static site saves it, plus an in-memory API."""
    root = tmp_path_factory.mktemp("deck")
    packs = root / "packs"
    export_static("tl", root / "data", packs_dir=packs, draws=DRAWS)
    return root, _Caller(create_app(packs_dir=packs, web_dir=root / ".no-web", workers=1))


@pytest.fixture(scope="module")
def built(site):
    root, api = site
    out = root / "deck"
    table = root / "restatement.json"
    write_restatement(root / "data", table)
    report = bd.build(root / "data", "TL", out, api=api, pdf=False, heavy=True, restatement=table)
    return out, report


def test_at_most_thirty_slides(built):
    out, report = built
    assert 20 <= report["slides"] <= bd.MAX_SLIDES
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    assert page.count('<section class="slide') == report["slides"]


def test_every_number_has_a_source(built):
    out, report = built
    ledger = json.loads((out / bd.NUMBERS_NAME).read_text(encoding="utf-8"))
    assert ledger["state"] == "TL"
    assert len(ledger["slides"]) == report["slides"]
    assert ledger["numbers"], "the deck shows no engine numbers"
    for n in ledger["numbers"]:
        assert n["source"], n
        assert 1 <= n["slide"] <= report["slides"]
    numbered = {n["slide"] for n in ledger["numbers"]}
    for s in ledger["slides"]:
        if s["n"] in numbered:
            assert s["sources"], s


def test_no_broken_values_on_slides(built):
    out, _ = built
    text = re.sub(r"<[^>]+>", " ", (out / bd.HTML_NAME).read_text(encoding="utf-8"))
    for bad in (" None ", " nan ", "NaN", "undefined", "Traceback"):
        assert bad not in text, bad


def test_the_engine_numbers_reach_the_slides(site, built):
    root, _ = site
    out, _ = built
    run = bd.read_file(root / "data" / "TL" / "runs" / "adu.json")
    shown = bd.span(run["reform_results"]["adu"]["added"])
    assert shown in (out / bd.HTML_NAME).read_text(encoding="utf-8")


def test_saved_files_only_still_builds(site, tmp_path):
    root, _ = site
    report = bd.build(root / "data", "TL", tmp_path, api=None, pdf=False)
    assert report["slides"] <= bd.MAX_SLIDES
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert "pending-box" in page  # cards the saved files lack say so instead of a number


def test_formatting():
    """The deck writes numbers by the one display rule (``explain.numbers``)."""
    assert bd.homes(141659.9) == "142,000" == count(141659.9)
    assert bd.homes(84.2) == "84"
    assert bd.homes(None) == "-"
    assert bd.homes(float("nan")) == "-"
    assert bd.span({"p10": 2474.6, "p50": 5963.0, "p90": 12024.5}) == "2,470 to 12,000"
    # The near tie of the restated edition: two reforms no longer print the same "4,600".
    assert bd.homes(4573.0) == "4,570" != bd.homes(4636.0) == "4,640"
    assert bd.money(36_400_000) == "$36.4 million"
    assert bd.money(532_719.4) == "$533,000"
    assert bd.pct(4.93) == "4.93%"
    assert bd.pct(0.5997) == "0.6%"
    assert bd.rec_share(0.04712) == "4.71%"
    assert bd.share(0.79) == "79%"  # shares of cases and draws keep whole percents
    assert bd.compress_sources(
        [
            "d/PA/runs/adu.json (saved 2026-11-24)",
            "d/PA/runs/tod.json (saved 2026-11-24)",
            "Makefile",
        ]
    ) == ["Makefile", "d/PA/runs/{adu, tod}.json (saved 2026-11-24)"]


def test_pdf_has_one_page_per_slide(built, tmp_path):
    out, report = built
    try:
        pages = bd.print_pdf(out / bd.HTML_NAME, tmp_path / bd.PDF_NAME)
    except Exception as exc:
        pytest.skip(f"headless Chromium not available: {exc}")
    assert pages == report["slides"] <= bd.MAX_SLIDES


def test_usability_slide_uses_the_tool_pictures(site, tmp_path):
    """The Usability slide shows the six tool pictures, else the text cards.

    With all six pictures in out/screens they appear 2 x 3 by a relative path; with one
    missing the slide falls back to the text cards.
    """
    root, _ = site
    shots = tmp_path / bd.SCREENS_NAME
    shots.mkdir()
    for sc in bd.SCREENS:
        (shots / f"{sc.name}.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    report = bd.build(root / "data", "TL", tmp_path, api=None, pdf=False)
    assert report["slides"] <= bd.MAX_SLIDES
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert page.count('<figure class="shot">') == len(bd.SCREENS) == 6
    for sc in bd.SCREENS:
        assert f'src="screens/{sc.name}.jpg"' in page
    assert str(tmp_path) not in page  # no machine paths in the deck

    (shots / f"{bd.SCREENS[0].name}.jpg").unlink()
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False)
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert '<figure class="shot">' not in page
    assert 'class="grid5"' in page


def test_screen_list():
    names = [sc.name for sc in bd.SCREENS]
    assert len(names) == len(set(names)) == 6
    assert bd.SCREEN_SIZE == {"width": 1920, "height": 1080}
    assert bd.SCREEN_MAX_BYTES == 400_000
    modes = {"state", "reform", "place", "method", "compare"}
    for sc in bd.SCREENS:
        assert sc.route.split("?")[0].split("/")[0] in modes
        assert not re.search(r"\d", sc.caption.replace("3D", ""))  # captions carry no numbers


def test_overview_uncertainty_words_come_from_the_paired_sentence():
    """The overview slide reads the server's paired lead, never typed words."""
    run = {
        "explanation": {
            "readouts": {"adu": {"paired": {"text": "Lead words here. Widths 1.5 wide."}}}
        }
    }
    assert bd._paired_lead(run, "adu") == "Lead words here."
    assert bd._paired_lead({}, "adu") == ""
    same = bd._leads_html([("A", "One."), ("B", "One.")])
    assert same == " One."
    assert "A: One." in bd._leads_html([("A", "One."), ("B", "Two.")])


def test_one_rounding_per_record(site, built):
    """Each reform's range on the slides is the screens' own headline text."""
    root, _ = site
    out, _ = built
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    for key in bd.BENCHMARKS:
        run = bd.read_file(root / "data" / "TL" / "runs" / f"{key}.json")
        shown = {x["key"]: x["shown"] for x in run["explanation"]["headline"]["numbers"]}
        rec = run["reform_results"][key]["added"]
        for q in ("p10", "p90"):
            assert f"{bd.homes(rec[q])} units" == shown["added"][q], (key, q)
        assert bd.span(rec) in page


def test_reround_restatement_cells():
    assert bd.reround("8,011 (3,481 to 15,671) units") == "8,010 (3,480 to 15,700)"
    assert bd.reround("560.12 (118.52 to 1,886) units") == "560 (119 to 1,890)"
    assert bd.reround("73.94 (0.0815 to 152.1) units") == "74 (0.0815 to 152)"
    assert bd.reround("4.18 (1.69 to 10.41) % of baseline") == "4.18 (1.69 to 10.4)"
    assert bd.reround("not published") == "not published"
    rec = {"p10": 3480.6, "p50": 8010.9, "p90": 15671.2}
    assert bd.printed_matches("8,011 (3,481 to 15,671) units", rec)
    assert not bd.printed_matches("8,013 (3,481 to 15,671) units", rec)
    assert not bd.printed_matches("not published", rec)
    assert bd.cell(rec) == "8,010 (3,480 to 15,700)"


def test_restatement_slide_reads_old_and_new(site, built):
    root, _ = site
    out, _ = built
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    ledger = json.loads((out / bd.NUMBERS_NAME).read_text(encoding="utf-8"))
    slide = next(
        s for s in ledger["slides"] if s["title"] == "What changed since the first edition"
    )
    assert any("restatement.json (published 2026-11-26)" in x for x in slide["sources"])
    assert not slide["pending_export"]
    table = json.loads((root / "restatement.json").read_text(encoding="utf-8"))
    for r in table["states"]["TL"]["rows"]:
        run = bd.read_file(
            root / "data" / "TL" / "runs" / f"{'adu' if r['row'] == 'baseline' else r['row']}.json"
        )
        assert bd.reround(r["old"]) in page  # no record of the old edition: printed figure
        assert bd.cell(_record(run, r["row"])) in page  # new: the export's own record
    assert "Causes:</b> (1) baseline rule re-selected." in page
    assert "51% of draws" in page


def test_restatement_slide_flags_a_table_from_another_run(site, tmp_path):
    root, _ = site
    table = tmp_path / "restatement.json"
    write_restatement(root / "data", table, new_scale=1.2)
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False, restatement=table)
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert "This export differs from the table" in page
    ledger = json.loads((tmp_path / bd.NUMBERS_NAME).read_text(encoding="utf-8"))
    slide = next(
        s for s in ledger["slides"] if s["title"] == "What changed since the first edition"
    )
    assert slide["pending_export"]
    # A state the table does not hold says so.
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False, restatement=tmp_path / "none")
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert "The restatement table has no rows for this state." in page


def test_budget_note_names_the_programs_own_homes():
    """With the law change on, the note gives the program's own addition, not the law's."""

    def rng(likely):
        return {"likely": likely}

    cell = {"appropriation": 2.0, "award": 1.0, "appropriation_text": "A$", "award_text": "W$"}
    view = {
        "cells": [
            {**cell, "arm": "finance_only", "added": rng("P-range")},
            {
                **cell,
                "arm": "both",
                "added": rng("B-range"),
                "program_added": rng("OWN-range"),
                "law_added": rng("LAW-range"),
            },
            {**cell, "arm": "law_only", "added": rng("LAW-range")},
        ],
        "uncapped_note": "Uncapped note.",
    }
    deck = bd.Deck()
    got = bd.Got(None, "TL/adu-budget-grid.json (saved 2026-11-28)")
    note = bd.budget_note(view, deck, got)
    assert "the program alone adds P-range" in note
    assert "together add B-range" in note
    assert "the program's own addition is OWN-range" in note
    assert "the law change's homes (LAW-range alone)" in note
    assert {n.shown for n in deck.numbers} >= {"P-range", "B-range", "OWN-range", "LAW-range"}
    # An older grid without the field: the note still builds, without the own-addition line.
    del view["cells"][1]["program_added"]
    assert "own addition" not in bd.budget_note(view, bd.Deck(), got)
    assert bd.budget_note({"cells": []}, bd.Deck(), got) == ""


def _slide(page: str, title: str) -> str:
    """The HTML of the first slide whose text holds ``title``."""
    for part in page.split('<section class="slide')[1:]:
        if title in part:
            return part
    raise AssertionError(f"no slide holds {title!r}")


def test_baseline_slide_names_rules_and_writes_counts_with_commas(site, built):
    """The contest table shows the rules' plain names (as the screens do), never their ids.

    The case counts are data totals: exact, with thousands commas.
    """
    root, _ = site
    out, _ = built
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    slide = _slide(page, "Range caught the real total")
    val = bd.read_file(root / "data" / "TL" / "validation.json")
    names = {r["rule"]: r["name"] for r in val["contest_view"]["rules"]}
    for row in val["rows"]:
        assert f"<code>{row['rule']}</code>" not in slide, row["rule"]
    chosen = next(r for r in val["rows"] if r.get("chosen"))
    assert names[chosen["rule"]] in slide
    assert f">{chosen['cases']:,}<" in slide


def test_validation_slide_uses_the_screens_back_test_record(site, built):
    """The validation slide quotes the state range's back-test record the screens print.

    Not the separate held-out state check, so one claim has one record.
    """
    sentence = "In past years, ranges like this caught the real total in 8 of 8 cases."
    view = {"reliability": {"state_range": {"sentence": sentence, "covered": 8, "cases": 8}}}
    assert bd.state_range_backtest(view) == sentence
    assert bd.state_range_backtest({}) is None and bd.state_range_backtest(None) is None
    root, _ = site
    out, _ = built
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    slide = _slide(page, "Checked against the past, other places, and a second model")
    val = bd.read_file(root / "data" / "TL" / "validation.json")
    saved = bd.state_range_backtest(val)
    if saved:
        assert saved in slide
    conf = bd.read_file(root / "data" / "TL" / "confidence.json") or {}
    held = (conf.get("baseline_performance") or {}).get("sentence")
    if held:
        assert held not in slide


def test_thin_data_slide_names_states_by_the_documents_rule(tmp_path):
    """A saved state on national default ranges is named on the thin-data slide; others are not.

    The rule is the documents' own (``gen_docs_tables``), read from the law files, so the
    slide and the documents always name the same states.
    """
    import json

    import gen_docs_tables as gdt

    rows = [{"code": c, "name": c, "synthetic": False} for c in ("PA", "VT", "MA", "OH", "MI")]
    (tmp_path / "states.json").write_text(json.dumps({"states": rows}))
    data = bd.Data(tmp_path, "PA")
    thin = dict(bd._thin_states(data, ("PA", "VT")))
    assert "PA" not in thin and "VT" not in thin
    assert "MA" not in thin  # its state law is read into the already-legal share
    for code in ("OH", "MI"):
        words = gdt._law_words(bd.ROOT, code, None)
        assert (thin.get(code) == "defaults") == (
            "national default ranges" in words and gdt._local_words(bd.ROOT, code) == "none read"
        ), code
