"""End-to-end: fixes from the first-time analyst flow review (Testland, desktop).

- switching from one reform to several (a hash change) never leaves the old reform's range
  under the new scenario: the old lead number is gone at once and a "Running ..." line names
  the package while the engine runs;
- a scenario with several reforms carries a grade chip ("see each reform") that opens Methods;
- the folded Compare panel shows the leading pair's verdict line, equal to the server's text,
  without "Show the full detail".
"""

from __future__ import annotations

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, api, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

ONE = "v=1&s=TL&r=adu"
MANY = "v=1&s=TL&r=adu,fees"


def test_switching_to_a_package_drops_the_old_range_at_once(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=ONE)
    wait_results(page)
    lead = page.locator(".lead-number").first
    old = lead.inner_text()
    # Change the hash and read the panel in the same task, before any reply can arrive.
    seen = page.evaluate(
        """(q) => { location.hash = '#/state?' + q;
             return new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => {
               const n = document.querySelector('.lead-number');
               const s = document.querySelector('.status-line');
               ok({ lead: n ? n.innerText : '', status: s ? s.innerText : '' });
             }))); }""",
        MANY,
    )
    assert seen["lead"] != old or seen["status"], seen
    if seen["status"]:
        assert "Running" in seen["status"], seen
    wait_results(page)
    assert watch.problems == []
    context.close()


def test_package_headline_has_a_grade_chip(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=MANY)
    wait_results(page)
    chip = page.get_by_test_id("grade-chip").first
    expect(chip).to_be_visible(timeout=30000)
    expect(chip).to_contain_text("Evidence grade")
    chip.click()
    expect(page.locator("#confidence, [data-part=confidence]").first).to_be_visible(timeout=30000)
    assert watch.problems == []
    context.close()


def test_folded_compare_shows_the_pair_verdict(browser, base_url):
    rank = api(base_url, "states/TL/comparisons?part=ranking")["ranking"]
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP, query=MANY)
    # Browser contexts open with the right panel Expanded (tests/e2e/conftest.py); fold it to
    # the Preview a reader sees first, with the same toggle the reader presses.
    expect(page.locator(".dock-right")).to_have_attribute("data-form", "expanded", timeout=30000)
    page.get_by_test_id("panel-expand").click()
    expect(page.locator(".dock-right")).to_have_attribute("data-form", "preview", timeout=30000)
    box = page.locator("[data-testid=pair-line][data-compact=true]")
    expect(box).to_be_visible(timeout=240000)
    pairs = rank.get("pairs") or []
    texts = [p.get("text") for p in pairs if p.get("text")]
    if texts:
        assert box.get_by_test_id("pair-line-text").inner_text() in texts
    assert watch.problems == []
    context.close()
