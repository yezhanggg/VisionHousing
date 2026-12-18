"""End-to-end: baseline card, headline scope, share links, profile coverage and the hearing brief.

On Testland, live (the back end) and static (the exported files):

- baseline card: the State screen's folded card and the Method screen's card show the rows the
  API sent (``baseline_card.view``), word for word, in two groups ("Data", "Checks"); the
  rule-table row shows its lead and closing sentences with its list of rules as a small table
  from its own records (one row a rule, the shipped rule marked). Testland has no card, so the
  test answers the summary with a real state's card from ``api.baseline_view``; without it the
  screen says plainly that the state has none;
- headline scope: with ADU on, the note says what the headline counts (the server's scope
  words) and each other scope's range from the run's own accounting records;
- share links: a link with the retired ``p`` preset reopens the same scenario, says what was
  left out, and its canonical address round-trips; a link from a newer version says so instead
  of quietly opening the default view; on the static site a custom scenario gets its own
  "not on this site" status (no number) and one press switches to the default assumptions;
- empty profile sections: each is one closed row named by its section, which opens to the
  coverage text the server generated (``web/js/content/coverage.json``) instead of an empty
  block;
- hearing brief: the button opens a page that holds the run id of the same run and its
  headline numbers, live and static; printed, the brief is at most two pages and the appendix
  starts on its own labelled page after it. Every saved Pennsylvania brief (with a law section
  of the size the live brief prints, and the ADU and missing-middle briefs with the sunny-yard
  chart of the saved context file in their appendix) is also printed and counted: at most two
  pages before the appendix.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, SHOTS, api, open_route, run_of, static_file, wait_results

from visionhousing.api.answers import run_id
from visionhousing.api.baseline_view import view_for
from visionhousing.export_static import read_saved
from visionhousing.profile.coverage import coverage_table
from visionhousing.report import hearing

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
ROOT = Path(__file__).resolve().parents[2]
PA_BASELINE = read_saved(ROOT / "web/public/data/PA/runs/baseline.json")["baseline"]
CARD = json.loads(json.dumps(view_for("PA", PA_BASELINE)))
"""A real state's card, answered for Testland (which has none) so the screen can be checked.

It reconciles against Pennsylvania's published baseline (the saved static run), so the
check follows the export instead of a typed number."""


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / f"u16-{name}.png"))


def answer_with_card(page, card=CARD) -> None:
    def handle(route):
        reply = route.fetch()
        body = reply.json()
        route.fulfill(response=reply, json={**body, "baseline_card": card})

    page.route(re.compile(r".*/api/v1/states/TL/summary$"), handle)


def fetch_text(url: str) -> str:
    with urllib.request.urlopen(url, timeout=120) as reply:  # noqa: S310 (local test server)
        return reply.read().decode("utf-8")


RULE_LIST = " State middle value (P10 to P90) and past county totals caught, by rule: "


def shown_text(row: dict) -> str:
    """A row's words on screen: the whole text, or the rule-table row's lead sentence."""
    return row["text"].split(RULE_LIST)[0] if row.get("table") else row["text"]


def test_baseline_card_rows_equal_the_api(browser, base_url):
    assert api(base_url, "states/TL/summary")["baseline_card"] is None
    rows = CARD["view"]["rows"]
    # On screen the facts come first ("Data"), then the checks.
    order = [r for r in rows if r["kind"] == "fact"] + [r for r in rows if r["kind"] != "fact"]
    want = [shown_text(r) for r in order]
    rule = next(r for r in rows if r.get("table"))
    assert RULE_LIST in rule["text"]
    # The card is answered from the first load (no reload: the left panel's own engine
    # requests, the ranking among them, can take longer than a load-state wait on a cold
    # server, and a reload would cut them off).
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu", before=answer_with_card
    )
    wait_results(page)
    # The folded card sits in the headline's Details.
    card = shell.lead_details(page).get_by_test_id("baseline-card")
    expect(card).to_be_visible(timeout=30000)
    head = card.locator(":scope > summary")
    expect(head).to_contain_text("Reconciliation: matched")
    head.click()
    expect(card.get_by_test_id("bc-text")).to_have_text(want)
    expect(card.locator(".bc-group-title")).to_have_text(["Data", "Checks"])
    expect(card.locator("[data-group=data] .bc-row")).to_have_count(
        sum(r["kind"] == "fact" for r in rows)
    )
    expect(card.locator("[data-row=baseline_pa_window_2022_2025] .bc-tag")).to_have_text(
        "disclosed sensitivity; record only"
    )
    # The rules as a table: one row a rule, in the record's order, the shipped one marked; the
    # row's closing sentence follows the table.
    table = card.locator(f"[data-row={rule['id']}]").get_by_test_id("bc-rule-table")
    body = table.locator("tbody tr")
    expect(body).to_have_count(len(rule["table"]))
    expect(body.locator("th")).to_have_text(
        [re.compile(rf"^{re.escape(r['name'])}\b") for r in rule["table"]]
    )
    chosen = [i for i, r in enumerate(rule["table"]) if r["chosen"]]
    expect(table.locator("tr.is-shipped")).to_have_count(len(chosen))
    first = rule["table"][0]
    expect(body.first.locator(".bc-mid")).to_have_text(f"{round(first['state']['p50']):,}")
    expect(body.first.locator(".bc-range")).to_have_text(
        f"{round(first['state']['p10']):,} to {round(first['state']['p90']):,}"
    )
    expect(body.first.locator("td").last).to_have_text(
        f"{first['covered_cases']:,} of {first['coverage_cases']:,}"
    )
    for r in rule["table"]:
        assert f"{round(r['state']['p50']):,} ({round(r['state']['p10']):,} to " in rule["text"]
    expect(card.locator(f"[data-row={rule['id']}] .bc-tail")).to_have_text(
        rule["text"].split(RULE_LIST)[1].split(". ")[-1]
    )
    card.locator("[data-row=reconciliation]").scroll_into_view_if_needed()
    shot(page, "state-baseline-card")

    page.goto(f"{base_url}#/method?v=1&s=TL")
    method = page.locator("#baseline-card")
    expect(method.get_by_test_id("bc-text")).to_have_text(want, timeout=30000)
    method.locator("[data-row=baseline_bridge_nowcast_2026] summary").click()
    expect(method.locator("[data-row=baseline_bridge_nowcast_2026] .bc-formula")).to_have_text(
        CARD["view"]["rows"][5]["formula"]
    )
    method.scroll_into_view_if_needed()
    shot(page, "method-baseline-card")
    assert watch.problems == []
    context.close()


def test_state_without_a_card_says_so(browser, base_url):
    context, page, watch = open_route(browser, base_url, "method", DESKTOP, query="v=1&s=TL")
    expect(page.locator("#baseline-card")).to_contain_text(
        "No baseline card for this state", timeout=30000
    )
    assert watch.problems == []
    context.close()


def test_scope_note_shows_the_scope_words_and_the_other_scopes(browser, base_url):
    run = run_of(base_url, ["adu"])
    head = run["reform_results"]["adu"]["accounting"]["headline"]
    numbers = run["explanation"]["numbers"]
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    note = page.get_by_test_id("scope-note")
    # The server's words for the scope, never its id.
    title = run["reform_results"]["adu"].get("title") or "adu"
    words = f"{title}: headline counts {head['scope_label']}"
    expect(note.locator(".scope-key")).to_have_text(words)
    for c in head["companions"]:
        shown = numbers[f"reform_results.adu.accounting.records.{c['record']}"]["shown"]
        expect(note.locator(f'.scope-comp[data-scope="{c["scope"]}"]')).to_have_text(
            f"{c['label']}: {shown['p10']} to {shown['p90']} (middle {shown['p50']})"
        )
    # One line in view; the other counts' ranges wait behind "Other counts" (a closed fold).
    if head["companions"]:
        expect(note.locator(".scope-comps")).to_be_hidden()
        note.locator("summary").click()
        expect(note.locator(".scope-comp").first).to_be_visible()
    assert watch.problems == []
    context.close()


def test_share_link_round_trips_and_says_what_it_dropped(browser, base_url):
    old = "v=1&s=TL&r=adu&a=adu.takeup_feasible_annual~h&p=policymaker"
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query=old,
        permissions=["clipboard-read", "clipboard-write"],
    )  # fmt: skip
    wait_results(page)
    note = page.get_by_test_id("link-dropped")
    expect(note).to_contain_text("view preset (no longer used")
    expect(page).to_have_url(re.compile(r"\?v=1&s=TL&r=adu&a=adu\.takeup_feasible_annual~h$"))
    shot(page, "link-dropped")
    page.get_by_role("group", name="Share and export").get_by_role(
        "button", name="Share and export"
    ).click()
    page.get_by_role("menuitem", name="Share link").click()
    shared = page.evaluate("navigator.clipboard.readText()")
    assert shared == page.url and "p=" not in shared

    again = context.new_page()
    again.goto(shared)
    wait_results(again)
    expect(again).to_have_url(shared)
    expect(again.get_by_test_id("link-dropped")).to_have_count(0)
    expect(again.locator('.switch[aria-pressed="true"]')).to_have_count(1)

    again.goto(f"{base_url}#/state?v=9&s=TL&r=adu")
    expect(again.get_by_test_id("link-dropped")).to_contain_text("unknown link version 9")
    assert watch.problems == []
    context.close()


def test_static_custom_scenario_has_its_own_status(browser, static_url):
    query = "v=1&s=TL&r=adu&a=adu.takeup_feasible_annual~h"
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query=query)
    custom = page.get_by_test_id("link-custom")
    expect(custom).to_contain_text("Custom scenario, not on this site")
    expect(custom).to_contain_text("adu.takeup_feasible_annual")
    expect(page.locator(".dock-right .status-line.is-local").first).to_be_visible(timeout=15000)
    expect(page.locator(".lead-number")).to_have_count(0)
    # The status line says why; a brief that cannot open is not shown under it (no repeat).
    expect(page.locator(".dock-right .status-line.is-local").first).to_contain_text(
        "Runs in the local app only"
    )
    brief = page.get_by_test_id("hearing-brief")
    expect(brief).to_have_count(0)
    expect(page.locator("#hearing-why")).to_have_count(0)
    shot(page, "static-custom")

    custom.get_by_role("button", name="Use the default assumptions instead").click()
    expect(custom).to_have_count(0)
    expect(page).to_have_url(re.compile(r"\?v=1&s=TL&r=adu$"))
    wait_results(page)
    expect(brief).to_have_attribute("href", re.compile(r"data/TL/exports/adu\.hearing\.html$"))
    idx = static_file(static_url, "TL/index.json")
    assert idx["schema_version"] == 2 and "adu" in idx["hearing_briefs"]
    text = fetch_text(f"{static_url}data/TL/exports/adu.hearing.html")
    doc = context.new_page()
    doc_watch = shell.Watch(doc, static_url)
    doc.goto(f"{static_url}data/TL/exports/adu.hearing.html")
    assert doc.evaluate("getComputedStyle(document.querySelector('h2')).borderTopStyle") == "solid"
    assert doc_watch.problems == []
    run = static_file(static_url, "TL/runs/adu.json")
    assert run_id(run, "adu") in text
    for n in run["explanation"]["headline"]["numbers"]:
        assert f"{n['shown']['p10']} to {n['shown']['p90']}" in text
    assert watch.problems == []
    context.close()


def test_live_hearing_brief_matches_the_api_and_prints_on_two_pages(browser, base_url):
    for reforms in (["adu"], ["adu", "missing_middle", "tod", "parking", "fees"]):
        context, page, watch = open_route(
            browser, base_url, "state", DESKTOP, query=f"v=1&s=TL&r={','.join(reforms)}"
        )
        wait_results(page)
        brief = page.get_by_test_id("hearing-brief")
        expect(brief).to_have_attribute("href", re.compile(r"/api/v1/export/hearing\?s=TL&r="))
        url = brief.get_attribute("href")
        url = url if url.startswith("http") else f"{base_url.rstrip('/')}{url}"
        run = run_of(base_url, reforms, drivers=len(reforms) == 1)
        key = "adu" if len(reforms) == 1 else "package"
        text = fetch_text(url)
        assert run_id(run, key) in text
        for n in run["explanation"]["headline"]["numbers"]:
            assert f"{n['shown']['p10']} to {n['shown']['p90']}" in text
            assert n["shown"]["p50"] in text
        doc = context.new_page()
        doc_watch = shell.Watch(doc, base_url)
        doc.goto(url)
        expect(doc.locator("h1")).to_contain_text("Hearing brief")
        # Its style rules load under the app's policy (a linked file, no inline style).
        assert (
            doc.evaluate("getComputedStyle(document.querySelector('h2')).borderTopStyle") == "solid"
        )
        assert doc_watch.problems == []
        doc.screenshot(path=str(OUT / f"u16-hearing-{key}.png"), full_page=True)
        expect(doc.locator(".appendix h2")).to_have_text(hearing.APPENDIX_TITLE)
        OUT.mkdir(parents=True, exist_ok=True)
        full = doc.pdf(format="Letter", print_background=True)
        (OUT / f"u16-hearing-{key}.pdf").write_bytes(full)
        doc.evaluate("document.querySelector('.appendix').remove()")  # the brief alone
        brief_pages = pdf_pages(doc.pdf(format="Letter", print_background=True))
        assert brief_pages <= 2, f"{key}: the hearing brief printed on {brief_pages} pages"
        assert pdf_pages(full) > brief_pages, f"{key}: the appendix is not on its own page"
        assert watch.problems == []
        context.close()


def pdf_pages(pdf: bytes) -> int:
    """Pages in a PDF Chromium printed (its page objects)."""
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


LAW = {
    "classes": [{"id": f"c{i}", "word": f"Answer class {w}"} for i, w in enumerate("ABCD")],
    "denominator": {"label": "single-family lots"},
    "statewide": {
        "classes": {
            f"c{i}": {"share": {"shown": "89.8%"}, "count": {"shown": "2,950,000 lots"}}
            for i in range(4)
        },
        "unresolved_share": {"shown": "89.8%"},
        "capacity": {"text": "184,000 units to 3,140,000 units"},
        "unresolved_result_share": {"shown": "90.1%"},
    },
    "provision": {
        "citation": "Benchmark reform as the Challenge defines it",
        "status": "hypothetical",
        "effective_text": "A benchmark is not a bill: it has no section or effective date. The "
        "model applies it from the start of the five-year window.",
    },
}
"""A law section as long as the live Pennsylvania briefs print (four classes, three lines);
the saved export does not hold that payload, so the page count adds one of the same size."""


def test_saved_pa_briefs_print_on_two_pages_then_the_appendix(browser, tmp_path):
    data = Path(hearing.STATIC_DATA)
    data = data if data.is_absolute() else Path(__file__).resolve().parents[2] / data
    idx = json.loads((data / "PA" / "index.json").read_text())
    keys = [k for k in idx["runs"] if (data / "PA" / "runs" / f"{k}.json").is_file()]
    assert {"adu", "fees", "package"} <= set(keys)
    context = browser.new_context()
    page = context.new_page()
    counts = {}
    saved_context = hearing.static_context(data, "PA")
    for key in keys:
        reforms = hearing._reforms_arg("none" if key == "baseline" else key)
        run, card = hearing.from_static(data, "PA", reforms)
        alts, budget = hearing.static_extras(data, "PA", key)
        law = LAW if len(reforms) == 1 else None
        doc = hearing.hearing_doc(
            run, card, law, alternatives=alts, budget=budget, context=saved_context
        )
        if key in hearing.SUN_REFORMS:
            # The sunny-yard chart is in the appendix only, never on pages one and two.
            assert doc["sun"] and doc["sun"].get("rows"), f"PA {key}: no sunny-yard chart"
            assert '<svg class="sun-chart"' not in hearing.to_html(doc, appendix=False)
        for name, html in (
            ("brief", hearing.to_html(doc, appendix=False)),
            ("full", hearing.to_html(doc)),
        ):
            path = tmp_path / f"{key}.{name}.html"
            path.write_text(html, encoding="utf-8")
            page.goto(path.as_uri())
            counts[key, name] = pdf_pages(page.pdf(format="Letter", print_background=True))
        assert counts[key, "brief"] <= 2, f"PA {key}: brief printed on {counts[key, 'brief']}"
        assert counts[key, "full"] > counts[key, "brief"], f"PA {key}: no appendix page"
    context.close()


def test_empty_profile_sections_show_coverage_text(browser, base_url):
    profile = api(base_url, "profile/TL/99001")
    empty = [
        s["key"]
        for s in profile["sections"]
        if s["status"] != "ok" or not (s["facts"] or s["charts"])
    ]
    assert empty, "Testland should have sections with no data"
    table = coverage_table()["sections"]
    context, page, watch = open_route(browser, base_url, "#/place/99001", DESKTOP, query="v=1&s=TL")
    # An old Place link opens the county on the Answer; "Not measured here" is in its full
    # profile, shown at once.
    shell.county_detail(page)
    block = page.get_by_test_id("not-measured")
    expect(block).to_be_visible(timeout=30000)
    items = block.locator(".coverage-item")
    expect(items).to_have_count(len(empty))
    for i, key in enumerate(empty):
        item = items.nth(i)
        expect(item).to_have_attribute("data-section", key)
        fold = item.locator("details.coverage-fold")
        expect(fold).not_to_have_attribute("open", re.compile(".*"))
        title = next(s["title"] for s in profile["sections"] if s["key"] == key)
        expect(fold.locator("summary")).to_have_text(title)
        fold.locator("summary").click()
        expect(item.get_by_test_id("coverage-text")).to_be_visible()
        expect(item.get_by_test_id("coverage-text")).to_have_text(table[key]["text"])
    block.scroll_into_view_if_needed()
    shot(page, "place-coverage")
    assert watch.problems == []
    context.close()
