"""End-to-end: "Score a bill" (ui/bill-score.js), live app on Testland and the static site.

No key, no network, no real model. The fixture server is the real app on Testland with:

- a scripted model (``visionhousing.ask.fake.FakeModel``, put in by ``routes.use_model``) that
  answers with the recorded replies in tests/fixtures/bill_score/ (hand-written stand-ins in
  the model service's reply shape);
- a fetcher with a fake opener (``visionhousing.ask.bill.routes.use_fetcher``) that answers
  every official address with the made-up Testland bill, so no legislature site is asked.

Checked: the section sits in the left panel and the scored bill's card in the right panel;
fetching shows the page; pasting and "Propose levers" list each checked lever with the bill's
own words and an "AI note"; quotes the script could not find are listed apart as "Not checked"
and cannot run; two levers that reach the same lots are named and nothing runs; after
unticking one, the engine runs the confirmed scenario (the address carries it) and the
results show the usual likely range and the county table; without the AI the section says so
and still fetches; the static site says "Live app only" and never asks the server. Widths 1440
and 390: no sideways scroll. Screenshots go to a git-ignored local folder or ``$VH_SHOTS``.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import pytest
import test_shell as shell
import uvicorn
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, Watch, free_port, vite_build

from visionhousing.api import create_app
from visionhousing.ask import routes as ask_routes
from visionhousing.ask.bill.fetch import BillFetcher
from visionhousing.ask.bill.routes import use_fetcher
from visionhousing.ask.bill.settings import load_bill_settings
from visionhousing.ask.bill.text import html_to_text
from visionhousing.ask.client import parse_reply
from visionhousing.ask.fake import FakeModel

browser = shell.browser
static_url = shell.static_url

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "bill_score"
BILL_HTML = (FIX / "testland_bill.html").read_bytes()
BILL_TEXT = html_to_text(BILL_HTML)
QUERY = "v=1&s=TL"
EXAMPLE = "https://www.palegis.us/legislation/bills/text/HTM/2025/0/HB2186/PN3373"


def recorded(name: str):
    return parse_reply(json.loads((FIX / name).read_text(encoding="utf-8")))


class Page:
    def __init__(self, body: bytes):
        self.body = body
        self.headers = {"Content-Type": "text/html; charset=utf-8"}

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Opener:
    """Answers every address with the made-up Testland bill; records what was asked."""

    def __init__(self):
        self.seen: list[str] = []

    def open(self, request, timeout=None):
        self.seen.append(request.full_url)
        return Page(BILL_HTML)


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"bill-score-{name}.png"))


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The live build served by the real app on Testland; yields (base address, app, opener)."""
    dist = vite_build("build", tmp_path_factory.mktemp("dist-bill"))
    app = create_app(web_dir=dist, packs_dir=tmp_path_factory.mktemp("packs"))
    opener = Opener()
    use_fetcher(app.fastapi, BillFetcher(load_bill_settings(), opener=opener, sleep=lambda s: None))
    port = free_port()
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", server_header=False)
    )
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started, "the test server did not start"
    yield f"http://127.0.0.1:{port}/", app.fastapi, opener
    srv.should_exit = True
    thread.join(timeout=10)


def open_more(page):
    """Score a bill sits in the left panel's More fold (closed while no variant is on).

    On a phone the controls fold behind the sheet's "Change" line: it is opened first.
    """
    shell.open_controls(page)
    more = page.get_by_test_id("ctl-more")
    expect(more).to_be_attached(timeout=20000)
    if more.get_attribute("open") is None:
        more.locator("summary").first.click()
    expect(more).to_have_attribute("open", "")


def open_section(page):
    open_more(page)
    section = page.get_by_test_id("bill-score")
    section.locator("summary").click()
    expect(section.get_by_text("A script checks every quoted passage")).to_be_visible(timeout=20000)
    return section


def no_sideways_scroll(page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def paste_and_propose(page, section):
    section.get_by_label("Or paste the bill text").fill(BILL_TEXT)
    section.get_by_test_id("bill-propose").click()
    expect(section.get_by_test_id("bill-proposals")).to_be_visible(timeout=30000)


# ------------------------------------------------------------------ live, scripted model


def test_paste_propose_confirm_and_run(browser, server):
    base, app, _ = server
    model = FakeModel([recorded("reply_good.json")])
    ask_routes.use_model(app, model)
    try:
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base)
        page.goto(f"{base}#/state?{QUERY}")
        expect(page.locator("main#main")).to_be_visible()
        section = open_section(page)
        # The section is a control: it sits in the left panel.
        assert (
            page.locator(
                ".dock-left [data-testid=bill-score], .hud-sheet [data-testid=bill-score]"
            ).count()
            == 1
        )
        expect(section.get_by_test_id("bill-footer")).to_contain_text("Not legal advice")
        paste_and_propose(page, section)
        levers = section.locator(".bill-lever")
        expect(levers).to_have_count(6)
        first = section.locator(".bill-lever[data-lever=adu_by_right]")
        expect(first.locator(".bill-quote")).to_have_text(
            "One accessory dwelling unit shall be a permitted use by right on every lot with a "
            "single\u2011family home"
        )
        expect(first.locator(".bill-checked")).to_have_text("Quote checked word for word")
        expect(first.locator(".bill-ai-note")).to_contain_text("AI note")
        expect(
            section.locator(".bill-lever[data-lever=units_per_lot] .bill-value")
        ).to_contain_text("4 homes per lot")
        # The model saw the bill text between the markers and had to use the reply form.
        request = model.requests[0]
        assert request["tool_choice"]["name"] == "propose_levers"
        assert "<<<BILL TEXT>>>" in request["messages"][0]["content"]
        shot(page, "proposals-1440")
        no_sideways_scroll(page)
        # All ticked: the lot-size lever reaches the same lots as ADUs and missing middle.
        before = page.url
        section.get_by_test_id("bill-run").click()
        expect(section.locator(".bill-error").first).to_contain_text("Untick one")
        assert page.url == before
        section.locator(".bill-lever[data-lever=lot_size] input[type=checkbox]").uncheck()
        section.get_by_test_id("bill-run").click()
        page.wait_for_url(re.compile(r"r=[^&]*adu"), timeout=20000)
        assert "fees.fee_cut_share~0.4" in page.url and "missing_middle.max_units~4" in page.url
        assert "starter_home_lots" not in page.url
        card = page.get_by_test_id("bill-card")
        expect(card).to_be_visible(timeout=20000)
        expect(card).to_contain_text("The AI made no number")
        # The results are the engine's usual likely range, and the county table works.
        results = page.locator(".dock-right")
        expect(results).to_contain_text(re.compile(r"\d+ (?:units |homes )?to \d+"), timeout=60000)
        page.get_by_role("button", name="All counties (table)").click()
        expect(page.locator(".dock-right table tbody tr").first).to_be_visible(timeout=30000)
        shot(page, "result-1440")
        assert watch.problems == []
        context.close()
    finally:
        ask_routes.use_model(app, None)


def test_quotes_not_found_are_set_apart(browser, server):
    base, app, _ = server
    ask_routes.use_model(app, FakeModel([recorded("reply_adversarial.json")]))
    try:
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base)
        page.goto(f"{base}#/state?{QUERY}")
        section = open_section(page)
        paste_and_propose(page, section)
        expect(section.locator(".bill-lever")).to_have_count(2)
        aside = section.get_by_test_id("bill-not-checked")
        expect(aside.locator("summary")).to_have_text("Not checked (8)")
        aside.locator("summary").click()
        expect(aside).to_contain_text("the quoted words are not in the bill text")
        expect(aside.locator("input")).to_have_count(0)  # cannot be run
        lot = section.locator(".bill-lever[data-lever=lot_size] .bill-value")
        expect(lot).to_contain_text("No number from the quote is used")
        shot(page, "not-checked-1440")
        assert watch.problems == []
        context.close()
    finally:
        ask_routes.use_model(app, None)


def test_without_the_ai_it_says_so_and_still_fetches(browser, server):
    base, app, opener = server
    ask_routes.use_model(app, None)
    context = browser.new_context(viewport=PHONE)
    page = context.new_page()
    watch = Watch(page, base)
    page.goto(f"{base}#/state?{QUERY}")
    handle = page.locator(".sheet-handle")
    if handle.count():
        handle.click()
    section = open_section(page)
    expect(section.get_by_test_id("bill-ai-off")).to_contain_text("off on this server")
    expect(section.get_by_test_id("bill-propose")).to_be_disabled()
    section.get_by_label("An example bill").select_option(EXAMPLE)
    section.get_by_role("button", name="Get the text").click()
    expect(section.get_by_test_id("bill-page")).to_contain_text(
        "Testland House Bill 101", timeout=20000
    )
    assert opener.seen[-1] == EXAMPLE
    no_sideways_scroll(page)
    shot(page, "ai-off-390")
    assert watch.problems == []
    context.close()


# ------------------------------------------------------------------ static site


def test_static_site_says_live_app_only(browser, static_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, static_url)
    asked: list[str] = []
    page.on("request", lambda r: "/bill/" in r.url and asked.append(r.url))
    page.goto(f"{static_url}#/state?{QUERY}")
    expect(page.locator("main#main")).to_be_visible()
    section = page.get_by_test_id("bill-score")
    expect(section.locator("summary")).to_contain_text("Live app only")
    open_more(page)
    section.locator("summary").click()
    expect(page.get_by_test_id("bill-live-only")).to_contain_text("Live app only")
    page.wait_for_timeout(300)
    assert asked == []
    shot(page, "static-1440")
    assert watch.problems == []
    context.close()
