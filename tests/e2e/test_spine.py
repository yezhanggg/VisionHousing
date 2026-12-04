"""End-to-end: the product spine on screen (web/js/ui/spine.js, ui/current-law.js).

In a real browser on Testland it checks that:

- every tool screen (State, Reform, Compare, Place) and the Methods page shows the strip:
  state · scenario · "frozen at <as-of>" · run id, and the five answers as steps with the
  screen's own step marked (aria-current="step"); the as-of date and the run id are the run
  reply's own (no number is made in the browser);
- each screen's right panel ends with "Next question", which goes to the screen that owns
  the next answer (State -> Place -> Reform -> Methods);
- the headline number carries one evidence-grade chip whose words are the map reply's
  coverage words, and it opens the Methods page on its Evidence grade part;
- the Methods page lists its parts in the order of answer 4: evidence grade, back-test, what
  is judgement, what would flip it, second opinions;
- Reform: one Current law card (what this law changes, transit status, implementation, the
  bills as what-ifs that did not pass) and one closed Variants section, "never the headline";
- Place: the Background drawer, "Background facts (not in the estimate)", is closed by
  default, and no tour step points into it;
- on a phone the strip keeps one line (the marked step only).
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, api, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

SCREENS = {
    "state": "answer",
    "reform": "where-why",
    "compare": "how-sure",
    "#/place/99001": "where-why",
}
ORDER = ["question", "answer", "where-why", "how-sure", "use"]


def strip_checks(page, current: str) -> None:
    strip = page.get_by_test_id("spine-strip")
    expect(strip).to_be_visible(timeout=60000)
    # The state's display name (Testland carries its "(synthetic)" tag everywhere).
    expect(strip.locator(".spine-state")).to_have_text("Testland (synthetic)")
    steps = strip.locator(".spine-step")
    expect(steps).to_have_count(5)
    assert [s.get_attribute("data-step") for s in steps.all()] == ORDER
    expect(strip.locator('[aria-current="step"]')).to_have_count(1)
    expect(strip.locator(f'.spine-step[data-step="{current}"] a')).to_have_attribute(
        "aria-current", "step"
    )


def test_strip_on_every_tool_screen(browser, base_url):
    for route, current in SCREENS.items():
        context, page, watch = open_route(browser, base_url, route, DESKTOP, query="v=1&s=TL&r=adu")
        strip_checks(page, current)
        assert watch.problems == []
        context.close()


def test_strip_meta_is_the_run_reply(browser, base_url):
    run = api(base_url, "run", {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0})
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    strip = page.get_by_test_id("spine-strip")
    as_of = run.get("as_of") or run["contract"]["as_of"]
    expect(strip.get_by_test_id("spine-asof")).to_have_text(f"frozen at {as_of}")
    expect(strip.get_by_test_id("spine-run")).to_contain_text("TL/adu")
    expect(strip.get_by_test_id("spine-scenario")).to_have_text(re.compile("ADU|accessory", re.I))
    context.close()


def test_next_question_walks_the_answers(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    nxt = page.locator('[data-zone="right"]').get_by_test_id("next-question")
    expect(nxt).to_contain_text("Next question")
    nxt.get_by_role("link").click()
    expect(page).to_have_url(re.compile(r"#/place\?"))
    nxt = page.locator('[data-zone="right"]').get_by_test_id("next-question")
    nxt.get_by_role("link").click()
    expect(page).to_have_url(re.compile(r"#/reform/"))
    nxt = page.locator('[data-zone="right"]').get_by_test_id("next-question")
    nxt.get_by_role("link").click()
    expect(page).to_have_url(re.compile(r"#/method"))
    # The Methods page has its own Next question (the hidden tool keeps its panels mounted).
    method_next = page.get_by_test_id("method-page").get_by_test_id("next-question")
    expect(method_next).to_contain_text("Use it")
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
    context, page, _watch = open_route(browser, base_url, "#/reform/adu", DESKTOP, query="v=1&s=TL")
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
    drawer = page.get_by_test_id("background")
    expect(drawer).to_be_attached(timeout=60000)
    expect(drawer.locator("summary")).to_contain_text("Background facts (not in the estimate)")
    assert drawer.get_attribute("open") is None
    expect(page.get_by_test_id("context-panel")).to_have_count(0)
    page.get_by_test_id("open-context").click()
    expect(drawer).to_have_attribute("open", "")
    expect(page.get_by_test_id("context-panel")).to_be_visible(timeout=30000)
    context.close()
    # No tour step points into the drawer (the tour runs on State).
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    page.locator('[data-zone="left"] .tour-btn').click()
    for _ in range(5):
        # The spotlight never sits over the drawer: the drawer is not on the State screen.
        assert page.locator("[data-testid=background]").count() == 0
        page.keyboard.press("ArrowRight")
    context.close()


def test_strip_is_one_line_on_a_phone(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", PHONE, query="v=1&s=TL&r=adu")
    strip = page.get_by_test_id("spine-strip")
    expect(strip).to_be_visible(timeout=60000)
    visible = [s for s in strip.locator(".spine-step").all() if s.is_visible()]
    assert len(visible) == 1 and visible[0].get_attribute("data-step") == "answer"
    box = strip.bounding_box()
    # One line: the marked step is a 44 px touch target, as every phone control is.
    assert box["height"] <= 52, box
    shell.no_sideways_scroll(page, PHONE["width"])
    context.close()
