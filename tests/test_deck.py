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
    # The old Place screen is the picked county section now (#/state?...&c=<county>).
    modes = {"state", "reform", "method", "compare"}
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
            assert f"{bd.homes(rec[q])} homes" == shown["added"][q], (key, q)
        assert bd.span(rec) in page


def test_reround_restatement_cells():
    assert bd.reround("8,011 (3,481 to 15,671) units") == "8,010 (3,480 to 15,700)"
    assert bd.reround("560.12 (118.52 to 1,886) units") == "560 (119 to 1,890)"
    assert bd.reround("73.94 (0.0815 to 152.1) units") == "74 (under 1 to 152)"  # homes are whole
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
    # The main reasons, not a numbered cause column; the leading pair lives on its own slide.
    slide_html = _slide(page, RESTATED)
    assert "<li>Baseline rule re-selected</li>" in slide_html
    assert "<th>Causes</th>" not in slide_html and "smaller change" not in slide_html
    assert "Reform A adds more homes than reform B" not in page


def test_restatement_slide_names_the_most_cited_causes(site, tmp_path):
    """The slide names the three causes the table cites most, and counts the rest."""
    root, _ = site
    table = tmp_path / "restatement.json"
    data = write_restatement(root / "data", table)
    cites = [["b", "a"], ["a", "c"], ["d"], ["a", "e"], ["c"], [], []]
    for row, causes in zip(data["states"]["TL"]["rows"], cites, strict=True):
        row["causes"] = causes
    table.write_text(json.dumps(data), encoding="utf-8")
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False, restatement=table)
    slide = _slide((tmp_path / bd.HTML_NAME).read_text(encoding="utf-8"), RESTATED)
    assert re.findall(r"<li>(.*?)</li>", slide) == ["A", "C", "B"]  # most cited, then first seen
    assert "And 2 smaller changes" in slide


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
    assert "(A$, W$ per award) adds P-range homes on its own." in note
    assert "the program's own share is OWN-range homes." in note
    # Never the cell's total with the law change on (it counts the law's homes too).
    assert "B-range" not in note and "LAW-range" not in note
    assert {n.shown for n in deck.numbers} == {"A$", "W$", "P-range", "OWN-range"}
    # An older grid without the field: the note still builds, without the own-share line.
    del view["cells"][1]["program_added"]
    older = bd.budget_note(view, bd.Deck(), got)
    assert "adds P-range homes on its own." in older and "own share" not in older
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
    slide = _slide(page, "County ranges caught the real total")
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
    slide = _slide(page, "Where the baseline has missed, we say so by name")
    other = _slide(page, "Checked against other places and a second model")
    val = bd.read_file(root / "data" / "TL" / "validation.json")
    saved = bd.state_range_backtest(val)
    if saved:
        assert bd.esc(saved) in slide
        assert bd.esc(saved) not in other  # one claim, one slide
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


# --------------------------------------------------------------------------- saved real data

REAL = bd.DEFAULT_DATA


@pytest.fixture(scope="module")
def real_deck(tmp_path_factory):
    """The Pennsylvania deck built from the saved static-site files (no server, no PDF)."""
    if not (REAL / "PA" / "runs" / "baseline.json").is_file():
        pytest.skip("saved Pennsylvania files not present")
    out = tmp_path_factory.mktemp("real-deck")
    bd.build(REAL, "PA", out, api=None, pdf=False)
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    ledger = json.loads((out / bd.NUMBERS_NAME).read_text(encoding="utf-8"))
    return page, ledger


def _rows(slide: str) -> dict[str, list[str]]:
    """Table rows of a slide's HTML, by the text of their first cell."""
    out = {}
    for tr in re.findall(r"<tr>(.*?)</tr>", slide, re.S):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td>(.*?)</td>", tr)]
        if cells:
            out[cells[0]] = cells[1:]
    return out


def test_reform_cell_prints_not_measured_never_zero():
    """A reform the run does not show prints the record's own word, not ``0 to 0``."""
    rec = {"p10": 0.0, "p50": 0.0, "p90": 0.0}
    hidden = {
        "reform_results": {"tod": {"shown": False, "added": rec}},
        "status_views": {"tod": {"not_shown": "Not measured"}},
    }
    measured = {"reform_results": {"tod": {"shown": True, "added": rec}}}
    assert bd.reform_cell(hidden, "tod") == "Not measured"
    assert bd.reform_cell(measured, "tod") == "0 (measured)"
    assert bd.reform_cell({}, "tod") == "-"
    # Not shown wins over any zero in the record; a record with no flag is not called measured.
    assert bd.reform_cell({"reform_results": {"tod": {"added": rec}}}, "tod") == "0 to 0"


def test_maine_not_measured_and_vermont_wyoming_measured_zero(real_deck):
    """Not measured and measured zero are never confused on the thin-data slide.

    Maine's transit (not shown) prints its word; Vermont and Wyoming (measured as zero) print
    "0 (measured)". Each cell follows its saved run's ``shown`` flag, never a state named here.
    """
    page, _ = real_deck
    slide = _slide(page, "The same code runs where data is thin")
    rows = {k.rstrip(" *"): v for k, v in _rows(slide).items()}
    seen = 0
    for st, name in (("ME", "Maine"), ("VT", "Vermont"), ("WY", "Wyoming")):
        path = REAL / st / "runs" / "package.json"
        if not path.is_file() or name not in rows:
            continue
        run = bd.read_file(path)
        rr = run["reform_results"]["tod"]
        cell = rows[name][-1]
        seen += 1
        if rr.get("shown") is False:
            assert cell == bd.not_measured_word(run, "tod") == "Not measured", (name, cell)
        elif bd.measured_zero(rr):
            assert cell == bd.MEASURED_ZERO, (name, cell)
        else:
            assert cell == bd.span(rr["added"]), (name, cell)
        assert cell != "0 to 0", (name, cell)
    if not seen:
        pytest.skip("no saved Maine, Vermont or Wyoming files")


def test_variants_note_of_a_not_measured_table_names_no_swing(tmp_path):
    """A not-measured alternatives table gives the deck's Variants note no figure.

    Built while the reform was not measured (``headline.hidden``): the count of rows and no
    swing, never "middle 0" or the swing's middle.
    """
    folder = tmp_path / "TL"
    folder.mkdir()
    table = {
        "reforms": {
            "tod": {
                "headline": {"hidden": True, "mid": "0", "range": "not shown"},
                "summary": {
                    "headline": "Measured contribution only: middle 0",
                    "count_text": "5 built, 3 not built",
                    "widest_text": "Widest swing among the judgement rows: a row, +5 at the middle",
                },
            }
        }
    }
    (folder / "alternatives.json").write_text(json.dumps(table), encoding="utf-8")
    data = bd.Data(tmp_path, "TL")
    saved = data.either(["TL/alternatives.json"], "/x")
    rec = {"p10": 1.0, "p50": 2.0, "p90": 3.0}
    run = bd.Got({"reform_results": {"tod": {"title": "TOD", "added": rec}}}, "run tod")
    deck = bd.Deck()
    bd._reform_slide(data, deck, "tod", run, "2026-2030", saved)
    body = deck.slides[-1].body + deck.slides[-1].detail  # the variants sit in the notes
    assert (
        "<b>Variants:</b> 5 built, 3 not built. Not measured statewide, so no swing is named."
        in body
    )
    assert "middle 0" not in body and "+5" not in body
    # A measured zero (shown: true, 0 to 0) is the big number "0 (measured)", no middle line.
    zero = {"p10": 0.0, "p50": 0.0, "p90": 0.0}
    run0 = bd.Got(
        {"reform_results": {"tod": {"title": "TOD", "shown": True, "added": zero}}}, "run"
    )
    deck0 = bd.Deck()
    bd._reform_slide(data, deck0, "tod", run0, "2026-2030", None)
    assert '<p class="big">0 (measured)</p>' in deck0.slides[-1].body
    assert "0 to 0" not in deck0.slides[-1].body


def test_maine_transit_cell_follows_the_saved_run(real_deck):
    """Maine's transit cell is the saved run's: its range when measured, else "Not measured"."""
    page, _ = real_deck
    if not (REAL / "ME" / "runs" / "package.json").is_file():
        pytest.skip("saved Maine files not present")
    slide = _slide(page, "The same code runs where data is thin")
    rows = {k.rstrip(" *"): v for k, v in _rows(slide).items()}
    me = bd.read_file(REAL / "ME" / "runs" / "package.json")
    if me["reform_results"]["tod"].get("shown") is False:
        assert rows["Maine"][-1] == "Not measured"
    else:
        # The table's own cell rule: a range, or "0 (measured)" for a measured zero.
        assert rows["Maine"][-1] == bd.reform_cell(me, "tod")
        assert rows["Maine"][-1] != "0 to 0"


def test_next_slide_holds_the_twelve_steps(real_deck):
    """The slide shows one line per group; its notes hold the twelve steps."""
    page, _ = real_deck
    slide = _slide(page, "Where the tool goes from here")
    shown, notes = slide.split('<aside class="notes">')
    items = re.findall(r"<li>(.*?)</li>", notes)
    assert len(items) == 12 == sum(len(v) for v in bd.NEXT_STEPS.values())
    assert len(bd.NEXT_STEPS) == 6 and all(len(v) == 2 for v in bd.NEXT_STEPS.values())
    assert set(bd.NEXT_SHORT) == set(bd.NEXT_STEPS)
    for heading in bd.NEXT_STEPS:
        assert f"<h3>{heading}</h3>" in shown and f"<h3>{heading}</h3>" in notes
        assert bd.esc(bd.NEXT_SHORT[heading]) in shown
    for text in [*bd.NEXT_SHORT.values(), *(t for v in bd.NEXT_STEPS.values() for t in v)]:
        assert not re.search(r"\d", text), text


def test_states_with_applied_law_are_never_called_national_defaults(real_deck):
    """Oregon, Washington and Maine have state law read and applied; no line says otherwise."""
    page, _ = real_deck
    text = re.sub(r"<[^>]+>", "\n", page)
    applied = bd.applied_law(bd.ROOT)
    assert {"OR", "WA", "ME"} <= set(applied)
    for line in text.splitlines():
        if "national default ranges" in line:
            for name in ("Oregon", "Washington", "Maine"):
                assert name not in line, line
    slide = _slide(page, "The same code runs where data is thin")
    assert "enacted state law is read and applied" in slide


def test_missing_middle_slide_shows_authorized_and_net(real_deck):
    page, _ = real_deck
    run = bd.read_file(REAL / "PA" / "runs" / "missing_middle.json")
    gn = run["reform_results"]["missing_middle"]["gross_net"]
    slide = _slide(page, f"(reform {bd.BENCHMARKS.index('missing_middle') + 1} of 5)")
    assert bd.span(gn["authorized"]) in slide and bd.span(gn["net_stock"]) in slide
    assert "net of homes removed" in slide


def test_reform_slides_carry_the_frozen_date_and_hashes(real_deck):
    _, ledger = real_deck
    run = bd.read_file(REAL / "PA" / "runs" / "adu.json")
    reform = [s for s in ledger["slides"] if s["stamp"]]
    assert len(reform) == len(bd.BENCHMARKS)
    for s in reform:
        assert f"Law and data frozen {run['as_of']}" in s["stamp"]
        for k in ("code", "data", "assumptions"):
            assert f"{k} {run['hashes'][k][:8]}" in s["stamp"]


def test_back_test_lines_name_state_and_county_ranges():
    view = {
        "reliability": {
            "state_range": {"sentence": "Caught 8 of 8."},
            "county_ranges": {"sentence": "Caught 614 of 996."},
        }
    }
    assert bd.reliability_lines(view) == [
        "State range: Caught 8 of 8.",
        "County ranges: Caught 614 of 996.",
    ]
    assert bd.reliability_lines({}) == []
    row = {"covered_cases": 614, "coverage_cases": 996, "coverage_80": 0.6165}
    assert bd._caught(row) == "614 of 996 (62%)"
    assert bd._caught({"coverage_80": 0.6}) == "60%"


# --------------------------------------------------------------------------- added slides


def test_real_deck_has_thirty_slides_with_the_added_ones(real_deck):
    _, ledger = real_deck
    titles = [s["title"] for s in ledger["slides"]]
    assert len(titles) == bd.MAX_SLIDES
    assert any(t.startswith("Two reviewers confirmed ") for t in titles)
    assert any(t.startswith("A registered model comparison") for t in titles)
    assert "What this means for a state" in titles


def test_register_slide_counts_come_from_the_register(real_deck):
    """Every count on the evidence slide is the register's own row count."""
    import csv

    if not bd.REGISTER.is_file():
        pytest.skip("evidence register not present")
    page, ledger = real_deck
    rows = list(csv.DictReader(bd.REGISTER.open(encoding="utf-8")))
    slide = _slide(page, "Two reviewers confirmed ")
    conf = [r for r in rows if r["table"] == "confirmed"]
    twice = sum(r["checked_twice"] == "yes" for r in conf)
    assert f"Two reviewers confirmed {twice:,} of {len(rows):,} facts in their source" in slide
    assert f"{twice:,} of {len(rows):,}" in re.sub(r"<[^>]+>", "", slide)
    for table in ("not yet confirmed", "unavailable"):
        n = sum(r["table"] == table for r in rows)
        assert f"{n:,}" in slide, table
    shown = {n["what"]: n["shown"] for n in ledger["numbers"] if n["what"].startswith("register")}
    assert shown["register: rows"] == f"{len(rows):,}"
    kinds = {r["instrument"] for r in conf}
    assert all(f"register: confirmed, {k}" in shown for k in kinds)  # never merged


def test_register_slide_without_the_register_says_so(site, tmp_path):
    root, _ = site
    data = bd.Data(root / "data", "TL")
    data.register = tmp_path / "none.csv"
    deck = bd.Deck()
    bd._register_slide(data, deck)
    assert "pending-box" in deck.slides[0].body and not deck.numbers


STUDY_TEXT = """# Study

## The second study: counties in every state

Each candidate had to hold all nine parts against both
comparators (18 parts). **No candidate passed.** Parts held: A 11, B 0. The
results were recomputed twice by separate code; both runs reproduced every figure.

**Results, main test, origins 2017-2019 (permit years 2019-2025, one
independent five-year period).**

Counties, all states (n = 8,943 county-origins):

| Candidate | Error | Bias | Interval score (units) | Coverage | R² log | R² units |
|---|---|---|---|---|---|---|
| Rule A | 0.392 | -0.256 | 4,204 | 0.714 | 0.882 | 0.901 |

States (n = 150 state-origins):

R² says nothing about whether likely ranges are calibrated. Coverage here comes from one
independent period, so no claim of 80% calibration is made.
So the honest result is that the tool keeps its shipped rule.

## Next
"""


def test_study_slide_reads_n_test_and_period_from_the_page(tmp_path):
    page = tmp_path / "study.md"
    page.write_text(STUDY_TEXT, encoding="utf-8")
    data = bd.Data(tmp_path, "TL")
    data.study = page
    deck = bd.Deck()
    bd._study_slide(data, deck)
    s = deck.slides[0]
    assert s.title == "A registered model comparison: no candidate passed"
    assert "No candidate passed." in re.sub(r"<[^>]+>", "", s.body)  # the verdict on the slide
    text = re.sub(r"<[^>]+>", "", s.body + s.detail)  # the rest in the notes
    for part in (
        "nine-part",
        "18 parts",
        "2017-2019",
        "2019-2025",
        "one independent",
        "8,943 county cases",
        "150 state cases",
        "No candidate passed. So the honest result is that the tool keeps its shipped rule.",
        "0.392",
        "71%",  # the coverage share, as a whole percent
    ):
        assert part in text, part
    assert "0.882" not in text and "0.901" not in text  # R² is never shown as a result
    assert "says nothing about whether likely ranges are calibrated" in text
    # The plain version: no interval score, no parts tally, no raw coverage fraction.
    for gone in ("4,204", "Interval score", "Parts held", "0.714"):
        assert gone not in text, gone
    assert all(n.source for n in deck.numbers)
    # Without the section the slide says it is pending.
    page.write_text("# Study\n", encoding="utf-8")
    deck = bd.Deck()
    bd._study_slide(data, deck)
    assert "pending-box" in deck.slides[0].body


def test_real_study_slide_has_no_missing_parts(real_deck):
    """Every sentence the slide quotes is found on the published page; R² is never shown."""
    if not (bd.STUDY.is_file() and bd.study_section(bd.STUDY.read_text(encoding="utf-8"))):
        pytest.skip("second study not published")
    page, _ = real_deck
    slide = re.sub(r"<[^>]+>", "", _slide(page, "A registered model comparison"))
    assert " - " not in slide.replace(" - log(", "")  # every sentence was found on the page
    assert "R² log" not in slide


def test_interface_slide_shows_both_pictures_else_falls_back(site, tmp_path):
    root, _ = site
    shots = tmp_path / bd.SCREENS_NAME
    shots.mkdir()
    for name, _cap in bd.INTERFACE:
        (shots / f"{name}.png").write_bytes(b"\x89PNG")
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False)
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    slide = _slide(page, "Question on the left, answer on the right")
    for name, _cap in bd.INTERFACE:
        assert f'src="screens/{name}.png"' in slide
    assert not any(re.search(r"\d", cap) for _n, cap in bd.INTERFACE)
    (shots / f"{bd.INTERFACE[1][0]}.png").unlink()
    bd.build(root / "data", "TL", tmp_path, api=None, pdf=False)
    page = (tmp_path / bd.HTML_NAME).read_text(encoding="utf-8")
    assert "Question on the left" not in page
    assert "Share and export: one run, five outputs" in page


def test_adu_fees_line_carries_the_speaker_note(real_deck):
    page, ledger = real_deck
    tie = [s for s in ledger["slides"] if s["title"].startswith("ADUs or fees first")]
    if not tie or "pending-box" in _slide(page, "ADUs or fees first"):
        pytest.skip("saved ranking not present")
    assert tie[0]["notes"] == bd.ADU_FEES_NOTE
    assert not re.search(r"\d", bd.ADU_FEES_NOTE)
    assert '<aside class="notes">' in page


def test_reforms_slide_states_the_challenge_numbers_from_the_ledger(site, built):
    """Slide 5 prints the Challenge's own definitions, read from the ledger's benchmark entries."""
    root, _ = site
    out, _ = built
    page = (out / bd.HTML_NAME).read_text(encoding="utf-8")
    slide = _slide(page, "Five reforms, exactly as the Challenge defines them")
    ledger = json.loads((out / bd.NUMBERS_NAME).read_text(encoding="utf-8"))
    params = {p["id"]: p for p in bd.read_file(root / "data" / "ledger.json")["parameters"]}
    c = {pid: p["central"] for pid, p in params.items()}
    want = {
        "adu.min_size_sqft": f"at least {bd.num(c['adu.min_size_sqft'])} sq ft",
        "missing_middle.max_storeys": f"up to {bd.num(c['missing_middle.max_storeys'])} storeys",
        "fees.fee_total_per_unit": f"${bd.num(c['fees.fee_total_per_unit'])} per home",
        "fees.fee_cut_share": f"A {bd.show(c['fees.fee_cut_share'], 'share')} cut",
    }
    for pid, words in want.items():
        assert params[pid]["kind"] == "benchmark", pid
        assert words in slide, (pid, words)
        assert any(n["what"] == f"benchmark {pid}" and n["source"] for n in ledger["numbers"]), pid
    lo, hi = (bd.num(c[f"missing_middle.{k}_units"]) for k in ("min", "max"))
    assert f"{lo} to {hi} homes" in slide
    assert "600 sq ft" in slide and "$50,000" in slide and "50%" in slide  # the Handbook's


# --------------------------------------------------------------------------- plain headlines


def test_headlines_state_the_finding_from_the_records(site, built):
    """The answer slides' headlines carry the run's own range, never a typed number."""
    root, _ = site
    out, _ = built
    titles = [s["title"] for s in json.loads((out / bd.NUMBERS_NAME).read_text())["slides"]]
    runs = {k: bd.read_file(root / "data" / "TL" / "runs" / f"{k}.json") for k in ROWS[1:]}
    base = bd.read_file(root / "data" / "TL" / "runs" / "baseline.json")["baseline"]
    said = [t for t in titles if t.startswith("With no reform, ")]
    assert len(said) == 1 and said[0].endswith(f" would permit {bd.span(base)} homes"), said
    together = bd.span(runs["package"]["package"]["combined"])
    assert f"All five reforms together would add {together} homes" in titles
    for k in bd.BENCHMARKS:
        rr = runs[k]["reform_results"][k]
        if rr.get("shown") is False:
            want = f"{rr['title']}: {bd.not_measured_word(runs[k], k)}"
        elif bd.measured_zero(rr):
            want = f"{rr['title']}: measured, adds none"
        else:
            want = f"{rr['title']}: {bd.span(rr['added'])} more homes"
        assert want in titles, (k, want)


def test_no_slide_says_an_ai_tool_helped_build_it(built):
    """The deck describes the tool as it is; the build tools are listed in DISCLOSURES.md only."""
    out, _ = built
    text = re.sub(r"<[^>]+>", " ", (out / bd.HTML_NAME).read_text(encoding="utf-8"))
    for said in ("AI tools", "DISCLOSURES", "used to build it"):
        assert said not in text, said
    assert "The estimate calls no AI model." in text


def test_policy_slide_reads_the_records_shown_earlier(real_deck):
    """Each line of "What this means for a state" is a record from the slides before it."""
    page, ledger = real_deck
    html_ = re.sub(r'<aside class="notes">.*?</aside>', "", _slide(page, "What this means"))
    slide = re.sub(r"<[^>]+>", "", html_.split('<div class="foot">')[0])
    runs = {
        k: bd.read_file(REAL / "PA" / "runs" / f"{k}.json") for k in (*bd.BENCHMARKS, "package")
    }
    shown = {
        k: runs[k]["reform_results"][k]
        for k in bd.BENCHMARKS
        if runs[k]["reform_results"][k].get("shown") is not False
    }
    k, rr = max(shown.items(), key=lambda kv: kv[1]["added"]["p50"])
    assert f"Largest single reform: {rr['title']}, {bd.span(rr['added'])} more homes" in slide
    assert f"All five together: {bd.span(runs['package']['package']['combined'])}" in slide
    assert slide.rstrip().endswith("not the middle estimate alone.")
    policy = next(s for s in ledger["slides"] if s["title"] == "What this means for a state")
    assert policy["notes"] == (bd.ADU_FEES_NOTE if k in ("adu", "fees") else "")
    # Before the next steps and the closing slide with the links.
    assert policy["n"] == len(ledger["slides"]) - 2
