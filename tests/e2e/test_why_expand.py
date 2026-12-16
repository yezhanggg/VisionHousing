"""End-to-end: Why is short by default with one Expand; Compare's Expand is one level.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:

- Why (js/screens/reform.js) opens short: Decision (the headline with homes added as its likely
  range, the decision as a few bullets) and Drivers and limits (the top drivers, what the model
  cannot tell you); the steps, the evidence, the five-step decision view and the numbers list
  are not drawn yet;
- the likely range appears once in the short view (no sentence says it again);
- the jump links name every part; the parts in Expand are marked and control Expand's region;
  picking one opens Expand and brings that part into view with the keyboard on its heading;
- "Expand" (ui/preview.js `LookMore`, the same as on Compare and Place) shows the steps, the
  evidence and the full detail in place, the panel keeps its width, the numbers list keeps
  each number's formula and sources; "Show less" puts the short view back and the keyboard on
  Expand;
- Compare's Expand shows everything in one level: no "More detail" fold inside it, one
  "Show less" at its end (the button at its top reads "Show less" too, and both close it).

This module checks the short view, so it opts out of the shared "open Expanded" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, api, open_route, run_of, shoot, wait_results

PREVIEW_PANEL = True

base_url = shell.base_url
browser = shell.browser

RIGHT = '[data-zone="right"]'
SHORT_PARTS = ["Decision", "Drivers and limits"]
EXPAND_PARTS = ["Steps", "Evidence", "Full detail"]
SLOW = 120000


def open_why(browser, base: str):
    """Why for one reform (ADU) on Testland, short view, once the engine's numbers are in."""
    context, page, watch = open_route(browser, base, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    return context, page, watch


def drivers_drawn(page: Page, base: str) -> dict:
    """Wait for the drivers run (the tornado) and return the run with drivers."""
    e = run_of(base, ["adu"], drivers=True)["explanation"]
    expect(page.locator(f"{RIGHT} .tornado-row")).to_have_count(
        len(e["drivers"]["adu"]["items"]), timeout=SLOW
    )
    return e


def test_why_short_view_holds_the_decision_drivers_and_limits(browser, base_url):
    context, page, watch = open_why(browser, base_url)
    right = page.locator(RIGHT)
    e = drivers_drawn(page, base_url)
    head = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    rng = f"{head['added']['p10']} to {head['added']['p90']}"
    # The decision: the range once, its middle as a number button, the verdict as a bullet.
    expect(page.locator("#headline .lead-number")).to_have_text(rng)
    expect(page.locator("#headline .num-btn")).to_have_text([head["added"]["p50"]])
    verdict = e["verdicts"]["adu"]
    points = right.get_by_test_id("why-decision")
    expect(points).to_contain_text(verdict["word"])
    expect(points).to_contain_text(verdict["why"]["text"])
    # The drivers and the limits, in full.
    rows = e["drivers"]["adu"]["items"]
    expect(right.locator(".tornado-row")).to_have_count(len(rows))
    expect(right.locator(".tornado-row .funnel-help")).to_have_count(0)
    labels = right.locator(".tornado-row .tornado-bar").evaluate_all(
        "els => els.map((e) => e.getAttribute('aria-label'))"
    )
    assert labels == [d["text"]["text"] for d in rows], labels
    for t in e["limits"]["reforms"]["adu"]["items"]:
        expect(page.locator("#limits")).to_contain_text(t["text"])
    # Only the short parts are drawn; the rest waits in Expand.
    expect(right.locator(".why-part-head")).to_have_text(SHORT_PARTS)
    for sel in ("#funnel", "#evidence", "#binding", ".reform-numbers"):
        expect(right.locator(sel)).to_have_count(0)
    for testid in ("decision-view", "readouts", "why-numbers", "variants", "narrowing"):
        expect(right.get_by_test_id(testid)).to_have_count(0)
    expand = right.get_by_test_id("look-expand")
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(expand).to_have_attribute("aria-controls", "why-full")
    expect(page.locator("#why-full")).to_be_hidden()
    # The likely range appears once in the short view: no sentence says it again.
    text = right.inner_text()
    assert text.count(rng) == 1, text
    assert f"between {head['added']['p10']} and {head['added']['p90']}" not in text, text
    assert e["headline"]["sentence"]["text"] not in text, text
    shoot(page, "why-short")
    assert watch.problems == []
    context.close()


def test_why_jump_links_mark_the_parts_in_expand_and_open_it(browser, base_url):
    context, page, watch = open_why(browser, base_url)
    right = page.locator(RIGHT)
    jump = right.get_by_test_id("why-jump")
    expect(jump.get_by_role("link")).to_have_text(SHORT_PARTS + EXPAND_PARTS)
    for name in SHORT_PARTS:
        link = jump.get_by_role("link", name=name, exact=True)
        assert link.get_attribute("data-in-expand") is None
    for name in EXPAND_PARTS:
        link = jump.get_by_role("link", name=name, exact=True)
        expect(link).to_have_attribute("data-in-expand", "true")
        expect(link).to_have_attribute("aria-controls", "why-full")
    expand = right.get_by_test_id("look-expand")
    # A visible part: Expand stays closed.
    jump.get_by_role("link", name="Drivers and limits", exact=True).click()
    expect(page.locator("#reform-side-panel-why")).to_be_in_viewport()
    expect(expand).to_have_attribute("aria-expanded", "false")
    # A part in Expand: picking it opens Expand and brings the part into view, keyboard on it.
    jump.get_by_role("link", name="Steps", exact=True).click()
    expect(expand).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#reform-side-panel-funnel")).to_be_in_viewport()
    expect(page.locator("#reform-side-head-funnel")).to_be_focused()
    expect(page.locator("#funnel .funnel-step").first).to_be_visible(timeout=SLOW)
    # Open now: no link is marked any more.
    expect(jump.locator("[data-in-expand]")).to_have_count(0)
    jump.get_by_role("link", name="Evidence", exact=True).click()
    expect(page.locator("#reform-side-panel-evidence")).to_be_in_viewport()
    assert watch.problems == []
    context.close()


def test_why_expand_shows_steps_evidence_and_numbers_with_sources(browser, base_url):
    context, page, watch = open_why(browser, base_url)
    right = page.locator(RIGHT)
    e = run_of(base_url, ["adu"])["explanation"]
    width = right.bounding_box()["width"]
    expand = right.get_by_test_id("look-expand")
    expect(expand).to_contain_text("Expand")
    expand.click()
    expect(expand).to_have_attribute("aria-expanded", "true")
    expect(expand).to_contain_text("Show less")
    region = page.locator("#why-full")
    expect(region).to_be_visible()
    assert region.get_attribute("role") == "region" and region.get_attribute("aria-label")
    expect(right.locator(".why-part-head")).to_have_text(SHORT_PARTS + EXPAND_PARTS)
    # The steps, as the engine wrote them.
    steps = e["funnels"]["adu"]["steps"]
    expect(region.locator("#funnel .funnel-step .funnel-value .num-btn")).to_have_text(
        [f"{s['shown']['p10']} to {s['shown']['p90']}" for s in steps], timeout=SLOW
    )
    # The evidence cards (drawn when they come near).
    evidence = api(base_url, "evidence?reform=adu")["entries"]
    cards = [
        x for x in evidence if "evidence_card" in x["used_for"] or x["entry_type"] == "outcome"
    ]
    page.locator("#reform-side-panel-evidence").scroll_into_view_if_needed()
    expect(region.locator(".ev-card")).to_have_count(len(cards), timeout=SLOW)
    # The full detail: the five-step decision view and the numbers list with its sources.
    expect(region.get_by_test_id("decision-view")).to_be_attached()
    head = {x["key"]: x["shown"] for x in e["headline"]["numbers"]}
    nums = region.get_by_test_id("why-numbers").locator(".num-btn")
    expect(nums).to_have_text(
        [f"{head[k]['p10']} to {head[k]['p90']}" for k in ("added", "pct_change")]
    )
    nums.first.click()
    dialog = page.get_by_role("dialog")
    rec = e["numbers"]["reform_results.adu.added"]
    expect(dialog).to_contain_text(rec["formula"][:40])
    expect(dialog).to_contain_text("Sources")
    page.keyboard.press("Escape")
    # The panel kept its width.
    assert abs(right.bounding_box()["width"] - width) < 1
    shoot(page, "why-expanded")
    # "Show less" at the end puts the short view back and the keyboard on Expand.
    less = right.get_by_test_id("look-less")
    expect(less).to_have_count(1)
    expect(less).to_have_attribute("aria-controls", "why-full")
    less.click()
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(expand).to_be_focused()
    expect(right.locator("#funnel")).to_have_count(0)
    expect(right.get_by_test_id("why-numbers")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_compare_expand_is_one_level(browser, base_url):
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    right = page.locator(RIGHT)
    expand = right.get_by_test_id("look-expand")
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(right.get_by_test_id("pair-detail")).to_have_count(0)
    expand.click()
    expect(expand).to_have_attribute("aria-expanded", "true")
    region = page.locator(f"#{expand.get_attribute('aria-controls')}")
    expect(region).to_be_visible()
    # Everything in one level: no "More detail" fold, nothing to open before reading it.
    expect(right.get_by_test_id("cmp-detail")).to_have_count(0)
    expect(region.locator("details.look-more")).to_have_count(0)
    for testid in ("cmp-sum", "compare-sentence"):
        expect(region.get_by_test_id(testid)).to_be_visible(timeout=SLOW)
    expect(region.locator("#table")).to_be_visible()
    expect(region.get_by_role("button", name="Download CSV")).to_be_visible()
    run = run_of(base_url, ["adu", "missing_middle", "tod", "parking", "fees"])
    expect(region.get_by_test_id("compare-sentence")).to_have_text(
        run["explanation"]["headline"]["sentence"]["text"]
    )
    # The cards worked out only on request keep their own "Computed when opened" header.
    expect(region.get_by_test_id("cmp-more")).to_be_attached()
    expect(region.get_by_test_id("budget-fold")).to_be_attached()
    # One "Show less" at the end; the button at the top reads "Show less" and does the same.
    less = right.get_by_test_id("look-less")
    expect(less).to_have_count(1)
    expect(expand).to_contain_text("Show less")
    expand.click()
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(region).to_be_hidden()
    expand.click()
    expect(expand).to_have_attribute("aria-expanded", "true")
    less.click()
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(expand).to_be_focused()
    shoot(page, "compare-one-level")
    assert watch.problems == []
    context.close()
