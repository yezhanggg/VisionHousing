"""End-to-end: the screens honour the transit status of the TOD run.

The not-measured path (fewer than half of a state's bus stops measured) runs on Testland
with a route override: every ``POST /run`` reply the page gets carries a transit status
built by the server's own functions (``features.transit_status.status_table`` on a small
made-up stop table, ``api.status_view.status_views`` for the view), so the test does not
depend on any real state being not measured. The expected words come from the same
changed reply.

- Reform screen: no statewide TOD range anywhere a range would go (headline, chip,
  decision view, drivers): "Not measured" (the one label), the measured contribution and
  the completeness label, all the server's text; the small status table lists the state
  and every county; Testland has no walkshed table, so the status block, the funnel's
  first "Explain" and the county card show the engine's straight-line note; a county
  card shows the county's ladder with "unknown" and "measured: none" drawn differently;
  the lever, plausibility and dial cards give way to the rule;
- Compare: the TOD row and bar show no range, and the package total carries the package
  note;
- question box: the answer to "how many homes would TOD add" is the status text;
- Pennsylvania (partial but shown, the real pack): the range is shown with the
  partial-footprint label. This one needs the built Pennsylvania pack (``make data
  STATE=PA``).

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import test_shell as shell
import uvicorn
from playwright.sync_api import expect
from test_shell import DESKTOP, SHOTS, api, free_port, open_route, vite_build

from visionhousing.api import create_app
from visionhousing.api.status_view import status_views
from visionhousing.engine.context import PACKS_DIR
from visionhousing.features import transit_status as ts

base_url = shell.base_url
browser = shell.browser
OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
RANGE = re.compile(r"\d[\d,.]*\s*(units|homes)?\s+to\s+\d")
SLOW = 300000

# A made-up register and stop table for Testland's counties: one agency read and usable,
# one only discovered. 1 of 6 bus stops is counted (below the ledger's one half), so the
# statewide range is not measured. 99001: partly measured; 99003: discovered only
# (unknown); 99005: one rail station (measured); 99007: no stop (not reached).
REGISTER = {
    "feeds": [
        {"id": "tl-read", "state": "TL", "ntd_id": "1", "read": True,
         "legal": {"status": "usable"}},
        {"id": "tl-listed", "state": "TL", "ntd_id": "2", "read": False,
         "legal": {"status": "not_reviewed"}},
    ]
}  # fmt: skip
STOPS = pd.DataFrame(
    [
        ("bus", "counted", "99001", 0, "1"),
        ("bus", "unknown", "99001", 0, "1"),
        ("bus", "unknown", "99001", 0, "1"),
        ("bus", "unknown", "99003", 0, "2"),
        ("bus", "unknown", "99003", 0, "2"),
        ("bus", "unknown", "99003", 0, "2"),
        ("rail", "mode_only", "99005", 1, ""),
    ],
    columns=["mode", "frequency", "county", "major", "ntd_id"],
)


def not_measured(reply: dict[str, Any]) -> dict[str, Any]:
    """The run reply with the made-up transit status on its TOD result, and its views again."""
    tod = (reply.get("reform_results") or {}).get("tod")
    if tod is None:
        return reply
    table = ts.status_table(
        STOPS, "TL", [str(c) for c in reply["county_ids"]], min_share=0.5, register=REGISTER
    )
    assert table.statewide_shown is False
    tod["status"] = {
        **table.to_dict(),
        "ledger_ids": [ts.MIN_SHARE_ID],
        "source_ids": ["ntm_stops", "gtfs_agency_feeds"],
    }
    reply["status_views"] = status_views(reply)
    return reply


def with_status(route) -> None:
    """Route handler: the live reply, given the not-measured status."""
    reply = route.fetch()
    route.fulfill(response=reply, body=json.dumps(not_measured(reply.json())))


def open_not_measured(browser, base: str, route: str, query: str):
    """Open a Testland screen whose run replies carry the not-measured status.

    The route is set on the browser context before the first page load, so every run reply
    the page ever gets is the changed one (no reload, no request cut short).
    """
    context = browser.new_context(viewport=DESKTOP)
    context.route("**/api/v1/run", with_status)
    page = context.new_page()
    watch = shell.Watch(page, base)
    page.goto(f"{base}{shell.ROUTES.get(route, route)}?{query}")
    expect(page.locator(".result-tabs")).to_be_visible()
    expect(page.locator("main#main")).to_be_visible()
    if route == "state":
        expect(page.locator(".map-canvas canvas")).to_have_count(1, timeout=15000)
        expect(page.locator(".map-area")).not_to_have_attribute("data-map-status", "loading")
    return context, page, watch


def close(context) -> None:
    """Close a not-measured context; a run reply still being changed is let go quietly."""
    context.unroute_all(behavior="ignoreErrors")
    context.close()


def view_of(base: str, reforms: list[str]) -> dict:
    """The TOD view the page is given: the server's run, changed as the route changes it."""
    body = {"state": "TL", "reforms": reforms, "overrides": {}, "seed": 0, "explain": True}
    run = not_measured(api(base, "run", {**body, "drivers": False}))
    return run["status_views"]["tod"]


def needs(*states: str) -> None:
    missing = [s for s in states if not (PACKS_DIR / s).is_dir()]
    if missing:
        pytest.skip(f"state pack not built: {', '.join(missing)}")


@pytest.fixture(scope="module")
def real_url(tmp_path_factory) -> Iterator[str]:
    """The live build, served by the FastAPI app on the built state packs."""
    needs("PA")
    dist = vite_build("build", tmp_path_factory.mktemp("dist"))
    app = create_app(web_dir=dist)
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", server_header=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "the test server did not start"
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / f"u17-{name}.png"), full_page=False)


def wait_view(page) -> None:
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=SLOW)


def test_the_fixture_is_not_measured_and_has_an_unknown_county(base_url):
    v = view_of(base_url, ["tod"])
    assert v["shown"] is False and v["partial"] is True
    assert v["measured"]["text"].startswith("Measured part only (")  # plain words, no bare figure
    kinds = {g: {c["kind"] for c in r["cells"]} for g, r in v["counties"].items()}
    assert "unknown" in kinds["99003"]
    assert "not_reached" in kinds["99007"]


def test_not_measured_reform_screen_shows_no_statewide_range(browser, base_url):
    v = view_of(base_url, ["tod"])
    context, page, watch = open_not_measured(browser, base_url, "#/reform/tod", "v=1&s=TL&r=tod")
    head = page.locator("#headline")
    expect(head.get_by_test_id("tod-hidden")).to_be_visible(timeout=SLOW)
    wait_view(page)
    expect(head.get_by_test_id("tod-label")).to_contain_text(v["label"])
    expect(head.get_by_test_id("tod-measured")).to_have_text(v["measured"]["text"])
    expect(head.get_by_test_id("tod-status-text")).to_have_text(v["text"])
    assert not RANGE.search(head.inner_text()), head.inner_text()
    chip = page.locator("#dock-left .dock-chip, #dock-left [class*=chip]").first
    if chip.count():
        assert not RANGE.search(chip.inner_text())
    # The decision view: the measured contribution, no range bar, no "how sure" readouts.
    decision = page.get_by_test_id("decision-view")
    expect(decision.get_by_test_id("tod-hidden-decision")).to_be_visible()
    assert not RANGE.search(decision.locator("[data-step=answer]").inner_text())
    expect(page.get_by_test_id("readouts")).to_have_count(0)
    expect(page.get_by_test_id("tod-hidden-cards-note")).to_contain_text(v["rule"])
    # The status table: the state row and every county, the server's words.
    table = page.get_by_test_id("tod-status-table")
    expect(table).to_be_visible()
    state_row = table.locator("[data-testid=tod-ladder][data-geoid=TL]")
    expect(state_row.locator(".tod-completeness")).to_have_text(v["state"]["completeness"])
    for cell in v["state"]["cells"]:
        step = state_row.locator(f".tod-step[data-stage={cell['stage']}]")
        expect(step).to_have_attribute("data-kind", cell["kind"])
        expect(step.locator(".tod-chip")).to_have_text(re.compile(re.escape(cell["word"])))
    table.locator("details.tod-counties summary").click()
    expect(table.locator("details.tod-counties tbody tr")).to_have_count(len(v["counties"]))
    # Testland's pack has no walkshed table: the engine's straight-line note, word for word,
    # on the status block and in the funnel's first "Explain".
    assert v["walk_note"] and "straight line" in v["walk_note"]
    expect(table.get_by_test_id("tod-walk-note")).to_have_text(v["walk_note"])
    page.locator("[data-zone=right] .why-jump").get_by_role(
        "link", name="Steps", exact=True
    ).click()
    first = page.locator("#funnel .funnel-step").first
    first.locator(".explain-btn").click()
    expect(page.get_by_test_id("explain-walk-note")).to_contain_text(v["walk_note"])
    page.keyboard.press("Escape")
    shot(page, "nm-reform-tod")
    assert watch.problems == []
    close(context)


def test_not_measured_county_card_shows_the_ladder(browser, base_url):
    v = view_of(base_url, ["tod"])
    unknown = next(
        g for g, r in v["counties"].items() if any(c["kind"] == "unknown" for c in r["cells"])
    )
    context, page, watch = open_not_measured(browser, base_url, "#/reform/tod", "v=1&s=TL&r=tod")
    expect(page.locator("#headline").get_by_test_id("tod-hidden")).to_be_visible(timeout=SLOW)
    # Open the county from the county table (the map's text twin).
    page.get_by_role("button", name="All counties (table)").click()
    page.locator(f'.county-table tr[data-fips="{unknown}"] .link-btn').click()
    ladder = page.locator(f".county-panel [data-testid=tod-ladder][data-geoid='{unknown}']")
    expect(ladder).to_be_visible(timeout=120000)
    row = v["counties"][unknown]
    expect(ladder.locator(".tod-completeness")).to_have_text(row["completeness"])
    expect(ladder.get_by_test_id("tod-walk-note")).to_have_text(v["walk_note"])
    for cell in row["cells"]:
        step = ladder.locator(f".tod-step[data-stage={cell['stage']}]")
        expect(step).to_have_attribute("data-kind", cell["kind"])
        expect(step.locator(".tod-chip")).to_contain_text(cell["word"])
    # "Unknown" and "measured: none" never look the same.
    styles = page.evaluate(
        """() => {
          const make = (k) => {
            const s = document.createElement('span');
            s.className = 'tod-chip is-' + k;
            document.body.append(s);
            const c = getComputedStyle(s);
            const out = [c.borderStyle, c.borderWidth, c.backgroundImage, c.color].join('|');
            s.remove();
            return out;
          };
          return [make('unknown'), make('measured_zero')];
        }"""
    )
    assert styles[0] != styles[1]
    shot(page, "nm-county-ladder")
    assert watch.problems == []
    close(context)


def test_not_measured_compare_hides_the_tod_range(browser, base_url):
    bench = ["adu", "missing_middle", "tod", "parking", "fees"]
    v = view_of(base_url, bench)
    assert v["package_note"]
    context, page, watch = open_not_measured(browser, base_url, "compare", "v=1&s=TL&r=adu")
    expect(page.get_by_test_id("tod-package-note")).to_have_text(v["package_note"], timeout=SLOW)
    wait_view(page)
    bar = page.locator(".bar-row[data-key=tod]")
    expect(bar).to_have_attribute("data-hidden", "true")
    expect(bar.locator(".range")).to_have_count(0)
    # Not measured is never a figure: no measured contribution beside the label either.
    expect(bar).to_contain_text(v["hidden_word"])
    expect(bar).not_to_contain_text(v["measured"]["text"])
    row = page.locator("tr[data-key=tod]")
    expect(row).to_contain_text(v["not_shown"])
    expect(row).to_contain_text(v["label"])
    assert not RANGE.search(row.inner_text())
    expect(row).not_to_contain_text(v["measured"]["text"])
    shot(page, "nm-compare")
    assert watch.problems == []
    close(context)


def test_not_measured_question_box_gives_the_status_text(browser, base_url):
    v = view_of(base_url, ["tod"])
    context, page, watch = open_not_measured(browser, base_url, "state", "v=1&s=TL&r=tod")
    toggle = page.locator(".ask .chat-toggle")
    toggle.focus()
    page.keyboard.press("Enter")
    box = page.locator("#chat-input")
    box.fill("How many homes would transit-oriented density add?")
    box.press("Enter")
    card = page.get_by_test_id("ask-answer")
    expect(card).to_be_visible(timeout=SLOW)
    lines = card.get_by_test_id("ask-answer-text").locator("p").all_inner_texts()
    assert lines == [v["text"]]
    shot(page, "nm-question-box")
    assert watch.problems == []
    close(context)


@pytest.mark.realdata  # serves the built PA pack; deselected by make test
def test_pennsylvania_shows_the_range_with_the_partial_label(browser, real_url):
    body = {"state": "PA", "reforms": ["tod"], "overrides": {}, "seed": 0, "explain": True}
    v = api(real_url, "run", {**body, "drivers": False})["status_views"]["tod"]
    assert v["shown"] is True and v["partial"] is True
    context, page, watch = open_route(
        browser, real_url, "#/reform/tod", DESKTOP, query="v=1&s=PA&r=tod"
    )
    head = page.locator("#headline")
    expect(head.locator(".lead-number")).to_be_visible(timeout=SLOW)
    wait_view(page)
    expect(head.get_by_test_id("tod-hidden")).to_have_count(0)
    assert RANGE.search(head.locator(".lead-number").inner_text())
    expect(head.get_by_test_id("tod-partial-label")).to_contain_text(v["label"])
    expect(page.get_by_test_id("tod-status-table")).to_be_visible()
    shot(page, "pa-reform-tod")
    assert watch.problems == []
    context.close()
