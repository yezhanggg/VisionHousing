"""End-to-end: the product spine on screen (web/js/ui/spine.js, ui/current-law.js).

In a real browser on Testland it checks that:

- no tool screen (State, Reform, Compare, a county on the Answer) has a strip over the map:
  the left panel
  names the state and the scenario (its line), marks the screen in view under "Show", and its
  foot carries "frozen at <as-of>" and the run id; the as-of date and the run id are the run
  reply's own (no number is made in the browser); the Methods page has no strip either (it is
  read, not worked: no run line and no steps bar);
- the results hold results only: no "Next question" in the right panel (which view comes
  next is a control, in the left panel's Show section); the Methods page has none either (its
  contents list at the top is the way around);
- the headline number carries one evidence-grade chip whose words are the map reply's
  coverage words, and it opens the Methods page on its Evidence grade part;
- the Methods page lists its parts in the order of answer 4: evidence grade, back-test, what
  is judgement, what would flip it, second opinions;
- Reform: one Current law card (what this law changes, transit status, implementation, the
  bills as what-ifs that did not pass) and one closed Variants section, "never the headline";
- a county on the Answer (an old Place link opens it there): the Background drawer,
  "Background facts (not in the estimate)", is closed by default, and no tour step points
  into it;
- on a phone there is no strip either; the sheet's panel carries the same foot.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, api, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

# Each tool screen and the left panel's Show row it marks.
SCREENS = {
    "state": "answer",
    "#/reform/adu": "how",
    "compare": "compare",
    "#/place/99001": "answer",  # an old Place link: the Answer with the county open
}


def panel_checks(page, current: str) -> None:
    left = page.locator('[data-zone="left"]')
    tabs = page.locator('[data-zone="right"]').get_by_test_id("results-tabs")
    expect(tabs).to_be_visible(timeout=60000)
    expect(page.get_by_test_id("spine-strip")).to_have_count(0)
    # The panel's line: the state's display name and the scenario.
    expect(left.locator(".dock-sub")).to_have_text(re.compile(r"^Testland \(synthetic\) · "))
    if current == "compare":
        # Compare is no tab: the header's "Compare with other reforms" is marked instead.
        expect(tabs.locator('.result-tab[aria-current="page"]')).to_have_count(0)
        expect(page.get_by_test_id("compare-button")).to_have_class(re.compile(r"\bis-on\b"))
        return
    expect(tabs.locator('.result-tab[aria-current="page"]')).to_have_count(1)
    expect(tabs.locator('.result-tab[aria-current="page"]')).to_have_attribute("data-show", current)


def test_no_strip_the_panel_names_the_view(browser, base_url):
    for route, current in SCREENS.items():
        context, page, watch = open_route(browser, base_url, route, DESKTOP, query="v=1&s=TL&r=adu")
        panel_checks(page, current)
        assert watch.problems == []
        context.close()


def test_panel_foot_is_the_run_reply(browser, base_url):
    run = api(base_url, "run", {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0})
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    foot = page.locator('[data-zone="left"]').get_by_test_id("provenance")
    as_of = run.get("as_of") or run["contract"]["as_of"]
    expect(foot.get_by_test_id("spine-asof")).to_have_text(f"frozen at {as_of}")
    expect(foot.get_by_test_id("spine-run")).to_contain_text("TL/adu")
    expect(page.locator('[data-zone="left"] .dock-sub')).to_have_text(
        re.compile("ADU|accessory", re.I)
    )
    context.close()


def test_results_hold_no_next_question(browser, base_url):
    """The results hold results only: the way on (which view next) is a control, on the left."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    right = page.locator('[data-zone="right"]')
    expect(right.get_by_test_id("pv-lead")).to_be_visible(timeout=60000)
    expect(right.get_by_test_id("next-question")).to_have_count(0)
    expect(right).not_to_contain_text("Next question")
    for route in ("#/place", "#/reform/adu"):
        page.goto(f"{base_url}{route}?v=1&s=TL&r=adu")
        page.wait_for_timeout(1500)
        expect(right.get_by_test_id("next-question")).to_have_count(0)
    # The Methods page has no "Next question" pill either: it ends with its own parts.
    page.goto(f"{base_url}#/method?v=1&s=TL&r=adu")
    method = page.get_by_test_id("method-page")
    expect(method.get_by_test_id("how-sure-card")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("next-question")).to_have_count(0)
    expect(method).not_to_contain_text("Next question")
    assert watch.problems == []
    context.close()


def test_grade_chip_words_are_the_map_reply(browser, base_url):
    context, page, _watch = open_route(
        browser, base_url, "#/reform/adu", DESKTOP, query="v=1&s=TL&r=adu"
    )
    wait_results(page)
    chip = page.locator('[data-zone="right"]').get_by_test_id("grade-chip").first
    expect(chip).to_be_visible(timeout=60000)
    reply = api(base_url, "states/TL/map?r=adu")
    cov = reply["decision"]["coverage"]
    grade = cov.get("grade")
    if grade:
        # The server's one grade word, as the chip prints it.
        word = grade["word"] if isinstance(grade, dict) else grade
        expect(chip).to_contain_text(f"Evidence grade: {word}")
    else:
        for c in cov["counts"]:
            expect(chip).to_contain_text(f"{c['word']} {c['count']}")
    chip.click()
    expect(page).to_have_url(re.compile(r"#/method"))
    expect(page.locator("#mp-confidence")).to_be_in_viewport(timeout=15000)
    context.close()


def test_methods_parts_follow_how_sure(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "method", DESKTOP)
    groups = page.locator(".mp-card[data-part] .mp-group")
    expect(groups.first).to_be_visible(timeout=30000)
    # No run strip and no steps bar on top of the Methods page.
    expect(page.get_by_test_id("spine-strip")).to_have_count(0)
    expect(page.locator(".method-page .spine")).to_have_count(0)
    seen = []
    for g in groups.all_text_contents():
        if not seen or seen[-1] != g:
            seen.append(g)
    assert seen[:5] == [
        "Evidence grade",
        "Back-test",
        "What is judgement",
        "What would flip it",
        "Second opinions",
    ]
    context.close()


def test_reform_current_law_and_variants(browser, base_url):
    context, page, _watch = open_route(
        browser, base_url, "#/reform/adu", DESKTOP, query="v=1&s=TL&r=adu"
    )
    wait_results(page)
    law = page.get_by_test_id("current-law")
    expect(law).to_be_visible(timeout=60000)
    expect(law.get_by_test_id("law-bills")).to_contain_text(
        "did not pass (session ended 30 Nov 2026)"
    )
    variants = page.get_by_test_id("variants")
    expect(variants.locator(":scope > summary")).to_contain_text("never the headline")
    assert variants.get_attribute("open") is None
    expect(page.get_by_test_id("alternatives-button")).to_be_hidden()
    shell.open_variants(page)
    expect(page.get_by_test_id("alternatives-button")).to_be_visible()
    expect(variants.get_by_test_id("how-much")).to_be_attached()
    context.close()


def test_place_background_drawer_is_closed_and_off_the_tour(browser, base_url):
    context, page, _watch = open_route(
        browser, base_url, "#/place/99001", DESKTOP, query="v=1&s=TL"
    )
    # The county's drawer is at the end of its full profile, shown at once.
    shell.county_detail(page)
    drawer = page.get_by_test_id("background")
    expect(drawer).to_be_attached(timeout=60000)
    expect(drawer.locator("summary")).to_contain_text("Background facts (not in the estimate)")
    assert drawer.get_attribute("open") is None
    expect(page.get_by_test_id("context-panel")).to_have_count(0)
    page.get_by_test_id("open-context").click()
    expect(drawer).to_have_attribute("open", "")
    expect(page.get_by_test_id("context-panel")).to_be_visible(timeout=30000)
    context.close()
    # No tour step points into the drawer (the tour runs on State, where the state's own
    # drawer ends the Answer, closed).
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    page.locator('[data-zone="left"] .tour-btn').click()
    for _ in range(5):
        # The spotlight never sits over the drawer, and the guide never opens it.
        step = page.locator(".tour[data-step]").get_attribute("data-step")
        assert step != "background", step
        for d in page.locator("[data-testid=background]").all():
            assert d.get_attribute("open") is None
        page.keyboard.press("ArrowRight")
    context.close()


def test_no_strip_on_a_phone(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", PHONE, query="v=1&s=TL&r=adu")
    expect(page.locator(".hud-sheet").get_by_test_id("provenance")).to_be_attached(timeout=60000)
    expect(page.get_by_test_id("spine-strip")).to_have_count(0)
    shell.no_sideways_scroll(page, PHONE["width"])
    context.close()
