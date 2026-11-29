"""The baseline card rows, the two-page hearing brief and the static file layout version.

- ``api.baseline_view``: the card's rows in order; the reconciliation says "matched" only when
  the rule's state total equals the baseline middle value (PA, MA, WY), VT is an outside
  control; the PA window row is labelled a disclosed sensitivity, never subtracted; every
  number in a row is in the card record; the committed static ``baseline-card.json`` files
  equal what the server would write.
- ``report.hearing``: the brief of a Testland run holds its run id and the reproduce command;
  every number in it is a number of the run reply or the card (none typed by hand); the answer
  table equals the headline's shown text; the ADU headline scope and the Census-comparable
  range are the accounting records'; the law section shows only when its payload is given,
  and its provision line reads as sentences; HTML is self-contained with print rules (the
  brief, then the appendix on its own page); ``GET /export/hearing`` equals the CLI.
- "What it costs, and who bears it": every brief has it; the fee cut shows fee revenue
  before and after, the change, the net loss per added home and who pays, from the fiscal
  records; reforms with no public cost say so; the ADU brief carries the finance program's
  appropriation and net public cost from the saved budget grid; the old uncapped financing
  variants keep their warning in the appendix. Checked on Testland and on every saved
  Pennsylvania run, where every number is a number of the run, card, table or grid.
- The quick reproduce command printed in the brief runs as printed (it reads the saved
  export, so it works on a fresh copy); the full rerun with no data pack ends in a plain
  message that names the quick command, not a traceback.
- Gap words: a missing value prints with the six words of ``web/js/ui/gap.js`` (the two
  lists are equal) and its mark, never as a blank or a zero.
- Sunny yards (appendix of the ADU and missing-middle briefs only): the chart's values and
  ranges are the state's context records, with the badge, basis and largest limit; no
  records gives one gap line; nothing from the context layer is on pages one and two; each
  brief grows under 4 KB.
- The static index is versioned: the exporter writes ``schema_version`` and the browser's
  ``STATIC_SCHEMA`` matches it; the committed exports list hearing briefs that exist.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app
from visionhousing.api.answers import run_id
from visionhousing.api.baseline_view import card_view, view_for, write_static
from visionhousing.baseline.card import card_for
from visionhousing.explain.numbers import numbers_in
from visionhousing.export_static import STATIC_SCHEMA_VERSION, read_saved
from visionhousing.report import hearing

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
SHIPPED = {"PA": 126398, "MA": 66715, "WY": 10090, "VT": 12340}
ORDER = [
    "historical_years",
    "unit_fields",
    "data_release",
    "information_cutoff",
    "forecast_window",
    "baseline_bridge_nowcast_2026",
]


def _all_numbers(*docs) -> set[str]:
    out: set[str] = set()
    for d in docs:
        text = json.dumps(d, ensure_ascii=False)
        out.update(numbers_in(text))
        # Raw values as the server stores them (151882, 0.1442 -> 14.4 is in the formula).
        for m in re.finditer(r"-?\d+(?:\.\d+)?", text):
            out.update(numbers_in(m.group(0).lstrip("-")))
    return out


# ------------------------------------------------------------------ baseline card rows


@pytest.mark.parametrize("state", sorted(SHIPPED))
def test_reconciled_states_match_the_shipped_middle_value(state):
    view = card_view(card_for(state), {"p50": float(SHIPPED[state])})
    ids = [r["id"] for r in view["rows"]]
    assert ids[: len(ORDER)] == ORDER
    assert ids[-1] == "reconciliation"
    assert view["reconciliation"] == {
        "role": "reconciled",
        "state_component": SHIPPED[state],
        "baseline_p50": float(SHIPPED[state]),
        "matched": True,
    }
    assert f"{SHIPPED[state]:,}" in view["rows"][-1]["text"]


def test_a_different_baseline_is_not_matched_and_no_baseline_is_not_compared():
    card = card_for("PA")
    off = card_view(card, {"p50": 140000.0})
    assert off["reconciliation"]["matched"] is False
    assert "does NOT match" in off["rows"][-1]["text"]
    none = card_view(card, None)
    assert none["reconciliation"]["matched"] is None
    assert none["rows"][-1]["status"] == "not compared"


def test_an_outside_control_is_not_reconciled_and_testland_has_no_card():
    vt = dict(card_for("VT"), role="control", state_component=None, note="County shrinkage.")
    view = card_view(vt, {"p50": 12000.0})
    assert view["reconciliation"]["role"] == "control"
    assert view["reconciliation"]["matched"] is None
    assert card_view(None) is None
    assert view_for("TL") is None


def test_pa_window_row_is_a_disclosed_sensitivity_never_subtracted():
    view = card_view(card_for("PA"), {"p50": float(SHIPPED["PA"])})
    row = next(r for r in view["rows"] if r["id"] == "baseline_pa_window_2022_2025")
    assert row["kind"] == "sensitivity"
    assert "never subtracted" in row["label"]
    assert "never subtracted" in row["text"]
    assert "129,985" in row["text"]
    assert "baseline_pa_window_2022_2025" in row["assumption_ids"]
    assert all(r["id"] != "baseline_pa_window_2022_2025" for r in card_view(card_for("MA"))["rows"])


@pytest.mark.parametrize("state", ["PA", "MA", "VT", "WY"])
def test_every_number_in_a_row_is_in_the_card_record(state):
    card = card_for(state)
    allowed = _all_numbers(card) | {"5", "100"}
    for row in card_view(card, {"p50": float(SHIPPED.get(state, 1))})["rows"]:
        if row["id"] == "reconciliation":
            continue
        for n in numbers_in(row["text"]):
            assert n in allowed, f"{state} {row['id']}: {n} is not in the card record"


@pytest.mark.parametrize("state", ["PA", "MA", "VT", "WY"])
def test_committed_static_card_equals_the_server_view(state):
    path = DATA / state / "baseline-card.json"
    if not path.is_file():
        pytest.skip(f"no static export of {state}")
    summary = read_saved(DATA / state / "summary.json")
    saved = read_saved(path)
    val = DATA / state / "validation.json"
    contest = (read_saved(val) if val.is_file() else {}).get("contest") or {}
    if "range_scoring" not in contest:
        # An export made before the shipped-shape scoring (2026-11-27) carries the
        # card of its own day; it must at least agree with its own summary. The
        # restatement export rewrites it from the current card.
        assert saved["view"]["reconciliation"]["baseline_p50"] == summary["baseline"]["p50"]
        assert saved["view"]["reconciliation"]["matched"] in (True, None)
        return
    assert saved == json.loads(json.dumps(view_for(state, summary["baseline"])))


def test_write_static_reads_the_saved_summary(tmp_path):
    (tmp_path / "PA").mkdir()
    (tmp_path / "PA" / "summary.json").write_text(
        json.dumps({"baseline": {"p50": float(SHIPPED["PA"])}})
    )
    (tmp_path / "TL").mkdir()
    (tmp_path / "TL" / "summary.json").write_text(json.dumps({"baseline": {"p50": 1.0}}))
    written = write_static(tmp_path)
    assert written == [tmp_path / "PA" / "baseline-card.json"]
    out = json.loads(written[0].read_text())
    assert out["view"]["reconciliation"]["matched"] is True


# ------------------------------------------------------------------ hearing brief


@pytest.fixture(scope="module")
def client():
    return AsgiClient(create_app())


@pytest.fixture(scope="module")
def adu_run(client):
    body = {"state": "TL", "reforms": ["adu"], "seed": 0, "explain": True, "drivers": True}
    r = client.post("/api/v1/run", json_body=body)
    assert r.status == 200
    return r.json()


def _text_of(html: str) -> str:
    class Text(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts: list[str] = []
            self.skip = False

        def handle_starttag(self, tag, attrs):
            self.skip = tag in ("style", "title")

        def handle_endtag(self, tag):
            self.skip = False

        def handle_data(self, data):
            if not self.skip:
                self.parts.append(data)

    p = Text()
    p.feed(html)
    return " ".join(p.parts)


def test_brief_holds_the_run_id_and_reproduce_command(adu_run):
    doc = hearing.hearing_doc(adu_run)
    rid = run_id(adu_run, "adu")
    assert doc["stamp"]["run_id"] == rid
    html = hearing.to_html(doc)
    assert rid in html
    assert (
        "uv run visionhousing hearing-brief --state TL --reforms adu --seed 0 --draws 2000" in html
    )
    # Testland is not in the saved export, so no quick command is offered for it.
    assert doc["stamp"]["quick"] == ""
    assert "#/state?v=1&amp;s=TL&amp;r=adu" in html


def test_every_number_in_the_brief_comes_from_the_run(adu_run):
    doc = hearing.hearing_doc(adu_run)
    allowed = _all_numbers(adu_run)
    text = _text_of(hearing.to_html(doc))
    for n in numbers_in(text):
        assert n in allowed, f"{n} in the hearing brief is not a number of the run"
    md = hearing.to_markdown(doc)
    assert sorted(numbers_in(md)) == sorted(numbers_in(text))


def test_answer_rows_and_scope_are_the_records_text(adu_run):
    doc = hearing.hearing_doc(adu_run)
    head = adu_run["explanation"]["headline"]["numbers"]
    assert [r[1] for r in doc["answer_rows"]] == [
        f"{n['shown']['p10']} to {n['shown']['p90']}" for n in head
    ]
    assert [r[2] for r in doc["answer_rows"]] == [n["shown"]["p50"] for n in head]
    acc = adu_run["reform_results"]["adu"]["accounting"]
    numbers = adu_run["explanation"]["numbers"]
    records = "reform_results.adu.accounting.records."
    (line,) = doc["scope"]
    # The scope's words (`scope_label`), never its id; on the comparable headline the other
    # scopes stand beside it as their own records, on another headline the comparable one.
    head = acc["headline"]
    assert f"headline counts {head['scope_label']}" in line
    beside = [c["record"] for c in head["companions"]]
    if not head["is_comparable"]:
        beside.append("comparable")
    assert beside
    for rec in beside:
        shown = numbers[records + rec]["shown"]
        assert f"{shown['p10']} to {shown['p90']}" in line
    if head["scope"] != "all_work_types":
        assert "all work types" not in line
    assert doc["drivers"] == [
        x["text"]["text"] for x in adu_run["explanation"]["drivers"]["adu"]["items"][:3]
    ]
    assert doc["law"] is None and "What the law changes" not in hearing.to_html(doc)


def test_law_section_shows_only_with_its_payload(adu_run):
    law = {
        "classes": [{"id": "newly_allowed", "word": "newly allowed"}],
        "denominator": {"label": "single-family lots"},
        "statewide": {
            "classes": {"newly_allowed": {"share": {"shown": "40%"}, "count": {"shown": "1,200"}}},
            "unresolved_share": {"shown": "35%"},
        },
        "provision": {"citation": "Benchmark reform", "status": "hypothetical"},
    }
    html = hearing.render(adu_run, "html", law=law)
    assert "What the law changes" in html and "newly allowed" in html and "1,200" in html
    assert "Local rules not yet read (unresolved): 35%" in html


def test_html_is_self_contained_with_two_page_print_rules(adu_run):
    html = hearing.render(adu_run, "html", run_date="2026-11-25")
    for banned in ("<script", "<link", "<img", "@import", "http://", "https://"):
        assert banned not in html
    assert "@page { size: letter" in html and ".appendix { break-before: page; }" in html
    assert '<section class="appendix"' in html and hearing.APPENDIX_TITLE in html
    assert '<section class="appendix"' not in hearing.to_html(hearing.hearing_doc(adu_run),
                                                              appendix=False)  # fmt: skip
    assert "Run date: 2026-11-25" in html
    assert html.count("<h1>") == 1 and html.count("<table>") == html.count("</table>")


def test_package_brief_lists_the_waterfall(client):
    body = {"state": "TL", "reforms": list(hearing.PACKAGE), "seed": 0, "explain": True}
    run = client.post("/api/v1/run", json_body=body).json()
    doc = hearing.hearing_doc(run)
    assert doc["key"] == "package"
    assert doc["title"].startswith("Hearing brief: All five benchmark reforms together")
    assert len(doc["drivers"]) == len(run["explanation"]["waterfall"]["steps"])
    assert len(doc["scope"]) == len(hearing.PACKAGE)


def test_api_hearing_export_equals_the_run_reply(client, adu_run):
    r = client.get("/api/v1/export/hearing?s=TL&r=adu")
    assert r.status == 200
    assert r.headers["content-type"].startswith("text/html")
    # Served under the app's style policy: the page links its rules, it has no inline style.
    assert r.text == hearing.render(
        adu_run, "html", css_href=hearing.API_CSS_HREF, context=hearing.context_reply("TL")
    )
    assert "<style>" not in r.text and '<link rel="stylesheet" href="hearing.css">' in r.text
    css = client.get("/api/v1/export/hearing.css")
    assert css.status == 200 and css.headers["content-type"].startswith("text/css")
    assert css.text == hearing.CSS + "\n"
    assert client.get("/api/v1/export/pdf?s=TL&r=adu").status == 400


def test_cli_writes_the_brief_from_a_static_export(tmp_path, capsys):
    from visionhousing import cli

    if not (DATA / "PA" / "runs" / "adu.json").is_file():
        pytest.skip("no PA static export")
    out = tmp_path / "pa-adu.md"
    assert cli.main(["hearing-brief", "--state", "PA", "--reforms", "adu", "--static", str(DATA),
                     "--format", "md", "--out", str(out)]) == 0  # fmt: skip
    text = out.read_text()
    run = read_saved(DATA / "PA" / "runs" / "adu.json")
    assert run_id(run, "adu") in text
    # The card reconciles against the published baseline (the saved run), not a typed number.
    base = read_saved(DATA / "PA" / "runs" / "baseline.json")["baseline"]
    assert f"matches the baseline middle value {round(base['p50']):,}" in text


def test_cli_runs_the_engine_for_testland(tmp_path):
    from visionhousing import cli

    out = tmp_path / "tl.html"
    assert cli.main(["hearing-brief", "--state", "TL", "--reforms", "package", "--draws", "200",
                     "--out", str(out)]) == 0  # fmt: skip
    text = out.read_text()
    assert "TL/package/" in text and "--draws 200" in text
    assert '<p class="gap" data-gap="not_applicable">' in text
    assert "Not applicable: the synthetic test state has no baseline card." in _text_of(
        text
    ).replace(" : ", ": ")


# ------------------------------------------------------------------ static index version


def test_static_schema_version_matches_the_browser():
    api_js = (ROOT / "web" / "js" / "lib" / "api.js").read_text()
    m = re.search(r"export const STATIC_SCHEMA = (\d+);", api_js)
    assert m and int(m.group(1)) == STATIC_SCHEMA_VERSION


@pytest.mark.parametrize("state", ["PA", "MA", "VT", "WY"])
def test_committed_exports_list_hearing_briefs_that_exist(state):
    idx_path = DATA / state / "index.json"
    if not idx_path.is_file():
        pytest.skip(f"no static export of {state}")
    idx = json.loads(idx_path.read_text())
    if idx.get("schema_version", 1) < 2:
        pytest.skip("export predates schema 2")
    assert idx["baseline_card"] is True
    for key in idx["hearing_briefs"]:
        path = DATA / state / "exports" / f"{key}.hearing.html"
        assert path.is_file()
        run = read_saved(DATA / state / "runs" / f"{key}.json")
        text = path.read_text()
        assert run_id(run, key) in text
        assert '<link rel="stylesheet" href="../../hearing.css">' in text
    assert (DATA / "hearing.css").read_text() == hearing.CSS + "\n"


def test_cli_law_section_reads_the_loaded_contexts_pack_folder(tmp_path):
    """The brief's law tables come from the folder the context was read from, not pack_dir."""
    from types import SimpleNamespace

    from visionhousing.engine.context import PACK_FOLDER_KEY, pack_dir

    copy = tmp_path / "packs" / "PA"
    ctx = SimpleNamespace(state="PA", derived={PACK_FOLDER_KEY: copy})
    assert hearing.context_folder(ctx) == copy
    bare = SimpleNamespace(state="PA", derived={})
    assert hearing.context_folder(bare) == pack_dir("PA")


# ------------------------------------------------------------------ cost, who pays, provision


def _cost_text(doc) -> str:
    return json.dumps(doc["cost"], ensure_ascii=False)


@pytest.fixture(scope="module")
def fees_run(client):
    body = {"state": "TL", "reforms": ["fees"], "seed": 0, "explain": True, "drivers": True}
    r = client.post("/api/v1/run", json_body=body)
    assert r.status == 200
    return r.json()


def test_fee_brief_states_the_money_and_who_pays(fees_run):
    doc = hearing.hearing_doc(fees_run)
    (block,) = doc["cost"]
    numbers = fees_run["explanation"]["numbers"]
    want = []
    for field, label in hearing.COST_ROWS["fees"]:
        sh = numbers[f"reform_results.fees.readouts.{field}"]["shown"]
        want.append([label, f"{sh['p10']} to {sh['p90']}", sh["p50"]])
    assert block["rows"] == want
    fields = [f for f, _ in hearing.COST_ROWS["fees"]]
    for needed in ("fiscal_revenue_before", "fiscal_revenue_after", "fiscal_revenue_change",
                   "fiscal_net_loss_per_added_home", "fiscal_replacement"):  # fmt: skip
        assert needed in fields
    text = " ".join(block["lines"])
    assert "Who pays: no replacement funding is assumed" in text
    assert "Backfill options" in text
    assert fees_run["reform_results"]["fees"]["readout_texts"]["fiscal_by_recipient"] in text
    html = hearing.to_html(doc)
    assert "What it costs, and who bears it" in html
    allowed = _all_numbers(fees_run)
    for n in numbers_in(_text_of(html)):
        assert n in allowed, f"{n} in the fee brief is not a number of the run"


def test_every_reform_brief_says_what_it_costs(client, adu_run):
    doc = hearing.hearing_doc(adu_run)
    assert doc["cost"][0]["lines"][0].startswith("No direct public cost")
    body = {"state": "TL", "reforms": list(hearing.PACKAGE), "seed": 0, "explain": True}
    run = client.post("/api/v1/run", json_body=body).json()
    pkg = hearing.hearing_doc(run)
    assert [b["title"] for b in pkg["cost"]] == [
        run["reform_results"][k]["title"] for k in hearing.PACKAGE
    ]
    for b in pkg["cost"]:
        assert b["lines"], f"{b['title']}: no cost sentence"
    fees = next(b for b in pkg["cost"] if b["rows"])
    assert fees["key_rows"] and len(fees["key_rows"]) < len(fees["rows"])
    html = hearing.to_html(pkg)
    assert "the money in full" in html  # the full table moves to the appendix
    base = client.post("/api/v1/run", json_body={"state": "TL", "reforms": [], "seed": 0,
                                                 "explain": True}).json()  # fmt: skip
    assert "no public cost" in hearing.hearing_doc(base)["cost"][0]["lines"][0]


@pytest.mark.parametrize(
    ("provision", "want"),
    [
        (
            {"citation": "Benchmark reform", "status": "hypothetical", "effective_date": None,
             "effective_text": "A benchmark is not a bill: it has no effective date. The model "
                               "applies it from the start of the window."},
            "Provision: Benchmark reform (hypothetical). A benchmark is not a bill: it has no "
            "effective date. The model applies it from the start of the window.",
        ),
        (
            {"citation": "Act 1 of 2026", "status": "enacted", "effective_date": "2026-07-01",
             "effective_text": "Effective 2026-07-01."},
            "Provision: Act 1 of 2026 (enacted). Effective 2026-07-01.",
        ),
        (
            {"citation": "Act 2", "effective_date": "2026-07-01"},
            "Provision: Act 2, effective 2026-07-01.",
        ),
    ],
)  # fmt: skip
def test_provision_line_reads_as_sentences(provision, want):
    block = hearing._law_block({"provision": provision})
    assert block["lines"][0] == want
    assert ".." not in want and "effective A" not in want


# ------------------------------------------------------------------ the saved Pennsylvania runs


def _pa_keys() -> list[str]:
    idx = json.loads((DATA / "PA" / "index.json").read_text())
    return [k for k in [*idx["runs"], *(idx.get("extra_runs") or [])]
            if (DATA / "PA" / "runs" / f"{k}.json").is_file()]  # fmt: skip


@pytest.mark.parametrize("key", _pa_keys())
def test_saved_pa_briefs_carry_cost_from_the_records(key):
    reforms = hearing._reforms_arg("none" if key == "baseline" else key)
    run, card = hearing.from_static(DATA, "PA", reforms)
    if not run.get("explanation"):
        pytest.skip(f"{key}: saved without an explanation")
    alts, budget = hearing.static_extras(DATA, "PA", key)
    doc = hearing.hearing_doc(run, card, alternatives=alts, budget=budget)
    assert doc["cost"] and all(b["lines"] for b in doc["cost"])
    html = hearing.to_html(doc)
    assert "What it costs, and who bears it" in html
    allowed = _all_numbers(run, card, alts, budget)
    for n in numbers_in(_text_of(html)):
        assert n in allowed, f"PA {key}: {n} is not a number of the run, card, table or grid"
    if "fees" in reforms:
        labels = dict(hearing.COST_ROWS["fees"])
        fees = next(b for b in doc["cost"] if b["rows"] and b["rows"][0][0] in labels.values())
        numbers = run["explanation"]["numbers"]
        for field in (
            "fiscal_revenue_before",
            "fiscal_revenue_after",
            "fiscal_revenue_change",
            "fiscal_net_loss_per_added_home",
        ):
            sh = numbers[f"reform_results.fees.readouts.{field}"]["shown"]
            row = next(r for r in fees["rows"] if r[0] == labels[field])
            assert row[1:] == [f"{sh['p10']} to {sh['p90']}", sh["p50"]]
        assert any("Who pays" in x for x in fees["lines"])
    if key == "adu":
        text = " ".join(doc["cost"][0]["lines"])
        assert text.startswith("No direct public cost")
        cell = next(c for c in budget["cells"] if c["key"] == "both|20000000|25000")
        assert f"appropriation {cell['appropriation_text']}" in text
        assert f"net public cost {cell['net_cost']['shown']['p50']}" in text
        tagged = [r[0] for r in doc["alternatives"]["rows"] if r[0].endswith(hearing.UNCAPPED_TAG)]
        assert len(tagged) == len(hearing.UNCAPPED)
        assert doc["uncapped_note"] and doc["uncapped_note"] in html


def test_uncapped_list_matches_the_lever_card():
    js = (ROOT / "web" / "js" / "ui" / "lever.js").read_text()
    m = re.search(r"const UNCAPPED = \[([^\]]*)\]", js)
    assert m and tuple(re.findall(r'"([^"]+)"', m.group(1))) == hearing.UNCAPPED
    assert hearing.UNCAPPED_TAG.strip(" ()") in js


# ------------------------------------------------------------------ the reproduce commands


@pytest.mark.parametrize("key", ["adu", "fees", "package"])
def test_quick_reproduce_command_runs_as_printed(key, tmp_path, monkeypatch):
    """The quick command in the brief reads only the committed export (a fresh copy has it)."""
    import shlex

    from visionhousing import cli

    run, card = hearing.from_static(DATA, "PA", hearing._reforms_arg(key))
    alts, budget = hearing.static_extras(DATA, "PA", key)
    saved = hearing.static_context(DATA, "PA")
    doc = hearing.hearing_doc(run, card, alternatives=alts, budget=budget, context=saved)
    quick = doc["stamp"]["quick"]
    assert quick and quick in hearing.to_html(doc) and quick in hearing.to_markdown(doc)
    args = shlex.split(quick)
    assert args[:3] == ["uv", "run", "visionhousing"]
    assert args[args.index("--static") + 1] == hearing.STATIC_DATA
    monkeypatch.chdir(ROOT)  # the command is printed for the repository root
    out = tmp_path / f"{key}.html"
    assert cli.main([*args[3:], "--out", str(out)]) == 0
    assert out.read_text() == hearing.to_html(doc)


def test_full_rerun_without_a_pack_says_what_to_do(tmp_path, capsys, monkeypatch):
    import visionhousing.engine as engine
    from visionhousing import cli

    def no_pack(*_a, **_k):
        raise FileNotFoundError("no state pack for PA at data/packs/PA")

    monkeypatch.setattr(engine, "run", no_pack)
    code = cli.main(["hearing-brief", "--state", "PA", "--reforms", "adu",
                     "--out", str(tmp_path / "x.html")])  # fmt: skip
    err = capsys.readouterr().err
    assert code == 2 and not (tmp_path / "x.html").exists()
    assert "no state pack for PA" in err
    assert (
        "uv run visionhousing hearing-brief --state PA --reforms adu --static web/public/data"
        in err
    )
    assert "make data STATE=PA" in err and "Traceback" not in err


# ------------------------------------------------------------------ nowcast warning rows


@pytest.mark.parametrize("state", ["PA", "MA", "VT", "WY"])
def test_nowcast_warning_row_follows_the_written_rule(state):
    card = card_for(state)
    st = card["bridge"]["nowcast"]["state"]
    view = card_view(card, {"p50": float(SHIPPED[state])})
    ids = [r["id"] for r in view["rows"]]
    outside = st["carried_annual"] > st["high"] or st["carried_annual"] < st["low"]
    assert ("baseline_nowcast_check_2026" in ids) == outside
    assert ("baseline_at_nowcast_level_2026" in ids) == outside
    if outside:
        warn = view["rows"][ids.index("baseline_nowcast_check_2026")]
        # The year runs below the carried level when the carried level is above the nowcast
        # range, and above it when the carried level is below the range.
        pace = "running below" if st["carried_annual"] > st["high"] else "running above"
        assert warn["kind"] == "warning" and pace in warn["text"]
        sens = view["rows"][ids.index("baseline_at_nowcast_level_2026")]
        assert sens["kind"] == "sensitivity" and "never the headline" in sens["text"]
        assert (
            ids.index("baseline_at_nowcast_level_2026")
            == ids.index("baseline_nowcast_check_2026") + 1
        )


def test_vermont_and_wyoming_show_the_warning_today():
    for state in ("VT", "WY"):
        rows = card_view(card_for(state), {"p50": float(SHIPPED[state])})["rows"]
        assert any(r["kind"] == "warning" for r in rows), state


# ------------------------------------------------------------------ gap words


def test_gap_words_equal_the_screens():
    js = (ROOT / "web" / "js" / "ui" / "gap.js").read_text()
    block = re.search(r"export const GAP_WORDS = \{([^}]*)\}", js)
    assert block
    words = dict(re.findall(r'(\w+):\s*"([^"]+)"', block.group(1)))
    assert words == hearing.GAP_WORDS


def _blank_run(adu_run):
    run = json.loads(json.dumps(adu_run))
    for n in run["explanation"]["headline"]["numbers"]:
        n["shown"] = {}
    return run


def test_missing_values_print_gap_words_with_their_mark(adu_run):
    doc = hearing.hearing_doc(_blank_run(adu_run))
    for row in doc["answer_rows"]:
        assert row[1:] == ["Unknown", "Unknown"] and all(
            isinstance(c, hearing.Gap) for c in row[1:]
        )
    html = hearing.to_html(doc)
    assert html.count('<td class="r gap" data-gap="unknown">') == 2 * len(doc["answer_rows"])
    assert '<span class="gap-mark" data-gap="unknown" aria-hidden="true"></span>' in html
    assert (
        '.gap-mark[data-gap="unknown"]' in hearing.CSS
        and "repeating-linear-gradient" in hearing.CSS
    )
    md = hearing.to_markdown(doc)
    assert "| Unknown | Unknown |" in md
    # No baseline card: one gap line with its kind, never an empty block.
    assert doc["baseline_note"] == "Not applicable: the synthetic test state has no baseline card."
    assert '<p class="gap" data-gap="not_applicable">' in html


def test_gap_cells_follow_the_kinds():
    assert hearing._gap_cells("", "", True) == ("Unknown", "Unknown")
    assert hearing._gap_cells("5 to 9", "", True) == ("5 to 9", "Unknown")
    # A single value has no middle to show.
    rng, mid = hearing._gap_cells("12%", "", False)
    assert rng == "12%" and mid == "Not applicable" and mid.kind == "not_applicable"
    alt = hearing._alt_gaps({"headline": "h", "note": "n", "rows": [["A", "-", "-", "Not built"]]})
    assert alt["rows"][0][1:3] == ["Not in this build"] * 2
    assert alt["rows"][0][1].kind == "not_built" and alt["rows"][0][3] == "Not built"
    hidden = hearing.Gap("unknown", "Not measured", word=False)
    assert hidden == "Not measured" and hidden.kind == "unknown"


# ------------------------------------------------------------------ sunny yards (appendix)


@pytest.fixture(scope="module")
def tl_context():
    ctx = hearing.context_reply("TL")
    assert ctx and ctx["status"] == "ok" and ctx["sun"]["status"] == "ok"
    return ctx


def _main_pages(html: str) -> str:
    return html.split('<section class="appendix"')[0]


def test_sun_chart_values_equal_the_context_records(adu_run, tl_context):
    doc = hearing.hearing_doc(adu_run, context=tl_context)
    sun = doc["sun"]
    days = tl_context["sun"]["days"]
    assert [r["id"] for r in sun["rows"]] == [d["id"] for d in days]
    state = tl_context["values"]["state"]
    for r in sun["rows"]:
        col = state[r["id"]]
        assert r["text"] == col["text"][0] and r["range"] == col["range_text"][0]
        assert r["marks"] == (col["low"][0], col["value"][0], col["high"][0])
    assert sun["badge"] == tl_context["badge"]
    assert tl_context["sun"]["basis"] in sun["basis"]
    assert sun["limit"].endswith(tl_context["sun"]["limits"][0])
    html = hearing.to_html(doc)
    appendix = html.split('<section class="appendix"')[1]
    for r in sun["rows"]:
        assert f'<td class="r">{r["text"]}</td>' in appendix and r["range"] in appendix
    assert appendix.count('<svg class="sun-chart"') == len(days)
    # Nothing from the context layer on pages one and two.
    main = _main_pages(html)
    assert '<svg class="sun-chart"' not in main and tl_context["badge"] not in main
    for r in sun["rows"]:
        assert r["range"] not in main
    md = hearing.to_markdown(doc)
    for r in sun["rows"]:
        assert f"| {r['label']} | {r['test']} | {r['text']} | {r['range']} |" in md


def test_sun_chart_only_in_adu_and_missing_middle_briefs(client, adu_run, tl_context):
    assert hearing.hearing_doc(adu_run, context=tl_context)["sun"]
    fees = client.post(
        "/api/v1/run", json_body={"state": "TL", "reforms": ["fees"], "seed": 0, "explain": True}
    ).json()
    doc = hearing.hearing_doc(fees, context=tl_context)
    assert doc["sun"] is None and "<svg" not in hearing.to_html(doc)
    mm = client.post(
        "/api/v1/run",
        json_body={"state": "TL", "reforms": ["missing_middle"], "seed": 0, "explain": True},
    ).json()
    assert hearing.hearing_doc(mm, context=tl_context)["sun"]["rows"]


def test_no_sun_records_gives_one_gap_line(adu_run):
    for ctx in (None, {"status": "not_built", "message": "Context not built"}):
        sun = hearing.hearing_doc(adu_run, context=ctx)["sun"]
        assert sun["gap"].kind == "not_built" and sun["gap"].startswith("Not in this build: ")
    html = hearing.to_html(hearing.hearing_doc(adu_run))
    appendix = html.split('<section class="appendix"')[1]
    assert appendix.count('data-gap="not_built"') >= 1 and "<svg" not in html


def test_one_missing_day_prints_unknown(adu_run, tl_context):
    ctx = json.loads(json.dumps(tl_context))
    day = ctx["sun"]["days"][0]["id"]
    ctx["values"]["state"][day]["value"] = [None]
    row = hearing.hearing_doc(adu_run, context=ctx)["sun"]["rows"][0]
    assert row["marks"] is None and row["text"].kind == "unknown"
    assert '<td class="r gap" data-gap="unknown">' in hearing.to_html(
        hearing.hearing_doc(adu_run, context=ctx)
    )


def test_sun_chart_adds_under_4_kb(adu_run, tl_context):
    for fmt in ("html", "md"):
        with_chart = hearing.render(adu_run, fmt, css_href=hearing.API_CSS_HREF, context=tl_context)
        gap_only = hearing.render(adu_run, fmt, css_href=hearing.API_CSS_HREF)
        assert len(with_chart.encode()) - len(gap_only.encode()) < 4096


@pytest.mark.parametrize("key", ["adu", "missing_middle"])
def test_saved_pa_brief_chart_reads_the_saved_context(key):
    saved = hearing.static_context(DATA, "PA")
    assert saved is not None, "the committed export holds PA/context.json"
    run, card = hearing.from_static(DATA, "PA", [key])
    doc = hearing.hearing_doc(run, card, context=saved)
    sun = doc["sun"]
    assert len(sun["rows"]) == 4
    for r in sun["rows"]:
        assert r["text"] == saved["values"]["state"][r["id"]]["text"][0]
    before = (DATA / "PA" / "exports" / f"{key}.hearing.html").read_text()
    after = hearing.render(run, "html", card=card, css_href=hearing.STATIC_CSS_HREF,
                           alternatives=hearing.static_extras(DATA, "PA", key)[0],
                           budget=hearing.static_extras(DATA, "PA", key)[1],
                           context=saved)  # fmt: skip
    assert len(after.encode()) - len(before.encode()) < 4096


# ------------------------------------------------------------------ words checked in review


def test_other_reform_briefs_never_say_they_count_adus(fees_run):
    doc = hearing.hearing_doc(fees_run)
    (line,) = doc["scope"]
    assert "ADU" not in line and "counts counted" not in line
    assert line.startswith("Development fee reduction: the headline counts new homes")


def test_fee_brief_drops_the_zero_draws_sentence_only_when_the_share_is_zero(fees_run):
    rec = f"reform_results.fees.readouts.{hearing.FEE_ZERO_GAIN}"
    assert fees_run["explanation"]["numbers"][rec]["value"] == 0.0  # Testland: every draw adds
    text = " ".join(hearing.hearing_doc(fees_run)["cost"][0]["lines"])
    assert "of the modeled draws the cut adds no homes" not in text
    run = json.loads(json.dumps(fees_run))
    run["explanation"]["numbers"][rec].update(value=0.12, shown={"value": "12%"})
    text = " ".join(hearing.hearing_doc(run)["cost"][0]["lines"])
    assert "In 12% of the modeled draws the cut adds no homes" in text


def test_sun_appendix_prints_the_borrowed_correction(adu_run, tl_context):
    ctx = json.loads(json.dumps(tl_context))
    words = "Borrowed correction: every yard here is moved by a correction measured elsewhere."
    ctx["sun"]["correction"] = words
    ctx["sun"]["limits"] = [words, *ctx["sun"]["limits"]]
    doc = hearing.hearing_doc(adu_run, context=ctx)
    assert doc["sun"]["correction"] == words
    assert doc["sun"]["limit"] == f"Largest limit: {tl_context['sun']['limits'][0]}"
    html = hearing.to_html(doc)
    appendix = html.split('<section class="appendix"')[1]
    assert appendix.count(words) == 1 and words not in _main_pages(html)
    assert hearing.to_markdown(doc).count(words) == 1
    # Not borrowed (empty or absent): nothing extra is printed.
    assert hearing.hearing_doc(adu_run, context=tl_context)["sun"]["correction"] == ""


def test_sun_appendix_says_why_a_missing_state_row_is_not_shown(adu_run, tl_context):
    ctx = json.loads(json.dumps(tl_context))
    for day in ctx["sun"]["days"]:
        col = ctx["values"]["state"][day["id"]]
        col.update(value=[None], low=[None], high=[None], text=["no data"])
        col["note_text"] = ["covers 27% of the place"]
    doc = hearing.hearing_doc(adu_run, context=ctx)
    assert doc["sun"]["note"] == "Not shown: covers 27% of the place."
    html = hearing.to_html(doc)
    assert "Not shown: covers 27% of the place." in html.split('<section class="appendix"')[1]
    assert "Not shown:" not in _main_pages(html)
    assert hearing.hearing_doc(adu_run, context=tl_context)["sun"]["note"] == ""


def test_uncapped_words_are_said_once_whether_or_not_the_title_has_them():
    row = {"status": "built", "added": {"mid": "1", "range": "0 to 2"},
           "diff": {"mid": "1", "range": "0 to 2"}}  # fmt: skip
    view = {"headline": {"what": "x"}, "summary": {"headline": "y"}, "rows": [
        {**row, "id": hearing.UNCAPPED[0], "title": f"A{hearing.UNCAPPED_TAG}"},
        {**row, "id": hearing.UNCAPPED[1], "title": "B"}]}  # fmt: skip
    titles = [r[0] for r in hearing._appendix(view)["rows"]]
    assert titles == [f"A{hearing.UNCAPPED_TAG}", f"B{hearing.UNCAPPED_TAG}"]
