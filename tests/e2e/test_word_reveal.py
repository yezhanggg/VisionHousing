"""End-to-end: the home page's opening word ("VisionHousing" through a pane of glass).

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- the word plays once on load and ends crisp, in its place above the title; the title and the
  buttons come in under it, and the buttons can be pressed from the start;
- its box is there from the first paint: the page does not move while it plays (layout shift
  at most 0.0047), at 1440 and 390 wide, and nothing scrolls sideways on a phone;
- a click on the word plays the glass again, in place;
- it waits while it is off screen and goes on when it is back;
- with reduced motion asked for, or where the browser lacks the SVG filter it needs, the plain
  word shows at once, and the title and buttons are there with no wait;
- the top menu bar stays where it is the whole time.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch, no_sideways_scroll, shoot

browser = shell.browser
base_url = shell.base_url

LIMIT = 0.0047
SHIFT_JS = """
window.__shift = 0;
new PerformanceObserver((list) => { for (const e of list.getEntries()) {
  if (!e.hadRecentInput) window.__shift += e.value;
}}).observe({type: 'layout-shift', buffered: true});
"""
BOX_JS = """() => { const el = document.querySelector('[data-testid=intro-mark]');
  return el ? [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight] : null; }"""
BAR_JS = """() => { const r = document.querySelector('.site-pill').getBoundingClientRect();
  return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; }"""


def open_home(browser, base: str, viewport=DESKTOP, script: str = "", **ctx):
    context = browser.new_context(viewport=viewport, **ctx)
    context.add_init_script(SHIFT_JS + script)
    page = context.new_page()
    watch = Watch(page, base)
    page.goto(base)
    return context, page, watch


def test_word_plays_once_and_settles(browser, base_url):
    for viewport in (DESKTOP, PHONE):
        phone = viewport is PHONE
        context, page, watch = open_home(
            browser, base_url, viewport, is_mobile=phone, has_touch=phone
        )
        mark = page.get_by_test_id("intro-mark")
        expect(mark).to_have_attribute("data-reveal", "playing", timeout=10000)
        box = page.evaluate(BOX_JS)
        bar = page.evaluate(BAR_JS)
        assert box and box[2] > 0 and box[3] > 0, box
        # The word starts lower than its place, in the middle of the first screen (a move by
        # transform only, so nothing else on the page moves).
        dy = mark.evaluate("el => new DOMMatrix(getComputedStyle(el).transform).m42")
        assert dy > 0, dy
        r = mark.bounding_box()
        assert abs(r["y"] + r["height"] / 2 - viewport["height"] / 2) <= 40, (r, viewport)
        # The buttons can be pressed while it plays.
        expect(page.locator(".intro-hero .intro-pill").first).to_be_enabled()
        shoot(page, f"reveal-mid-{viewport['width']}")
        expect(mark).to_have_attribute("data-reveal", "done", timeout=15000)
        page.wait_for_timeout(1800)
        # It ends crisp, in its place: the same box it had from the first paint, above the title.
        assert page.evaluate(BOX_JS) == box
        assert page.evaluate(BAR_JS) == bar
        crisp = mark.locator(".wr-crisp")
        assert float(crisp.get_attribute("opacity")) == 1
        assert float(mark.locator(".wr-tile").get_attribute("opacity")) == 0
        title = page.locator("#intro-title").bounding_box()
        assert mark.bounding_box()["y"] + mark.bounding_box()["height"] <= title["y"] + 1
        opacity = page.locator(".intro-actions").evaluate("el => getComputedStyle(el).opacity")
        assert float(opacity) == 1
        # Screen readers get the name once (the drawing is hidden from them).
        expect(mark.locator(".visually-hidden")).to_have_text("VisionHousing")
        expect(mark.locator("svg")).to_have_attribute("aria-hidden", "true")
        shift = page.evaluate("window.__shift")
        assert shift <= LIMIT, (viewport, shift)
        if phone:
            no_sideways_scroll(page, PHONE["width"])
            assert box[2] <= PHONE["width"] - 32, box
        shoot(page, f"reveal-after-{viewport['width']}")
        assert watch.problems == []
        context.close()


def test_buttons_work_at_once(browser, base_url):
    context, page, watch = open_home(browser, base_url)
    expect(page.get_by_test_id("intro-mark")).to_have_attribute("data-reveal", "playing")
    page.locator(".intro-hero .intro-pill").first.click()
    expect(page.locator(".shell")).to_be_visible(timeout=30000)
    assert watch.problems == []
    context.close()


def test_click_replays_in_place(browser, base_url):
    context, page, watch = open_home(browser, base_url)
    mark = page.get_by_test_id("intro-mark")
    expect(mark).to_have_attribute("data-reveal", "done", timeout=15000)
    box = page.evaluate(BOX_JS)
    before = mark.bounding_box()
    mark.click()
    expect(mark).to_have_attribute("data-reveal", "playing")
    page.wait_for_timeout(500)
    # In place: it does not drop to the middle again.
    assert abs(mark.bounding_box()["y"] - before["y"]) <= 1
    expect(mark).to_have_attribute("data-reveal", "done", timeout=15000)
    assert page.evaluate(BOX_JS) == box
    assert watch.problems == []
    context.close()


def test_waits_while_off_screen(browser, base_url):
    context, page, watch = open_home(browser, base_url)
    mark = page.get_by_test_id("intro-mark")
    expect(mark).to_have_attribute("data-reveal", "playing")
    # Scroll the word out of view at once: the loop waits.
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_function("() => window.scrollY > 900")
    page.wait_for_timeout(4500)
    expect(mark).to_have_attribute("data-reveal", "playing")
    page.evaluate("window.scrollTo(0, 0)")
    expect(mark).to_have_attribute("data-reveal", "done", timeout=15000)
    assert watch.problems == []
    context.close()


def test_plain_word_with_reduced_motion_or_no_filter(browser, base_url):
    for how in ("reduced", "nofilter"):
        extra = {"reduced_motion": "reduce"} if how == "reduced" else {}
        script = "delete window.SVGFEDisplacementMapElement;" if how == "nofilter" else ""
        context, page, watch = open_home(browser, base_url, script=script, **extra)
        mark = page.get_by_test_id("intro-mark")
        expect(mark).to_have_attribute("data-reveal", "still", timeout=10000)
        # The plain word at once: no glass, no filter, nothing waiting.
        expect(mark.locator(".wr-tile")).to_have_count(0)
        expect(mark.locator("filter")).to_have_count(0)
        assert float(mark.locator(".wr-crisp").get_attribute("opacity")) == 1
        expect(page.locator(".intro-hero")).not_to_have_class(re.compile(r"\bhas-reveal\b"))
        if how == "reduced":
            opacity = page.locator(".intro-actions").evaluate("el => getComputedStyle(el).opacity")
            assert float(opacity) == 1
        expect(page.locator("#intro-title")).to_be_visible()
        assert page.evaluate("window.__shift") <= LIMIT
        shoot(page, f"reveal-still-{how}")
        assert watch.problems == []
        context.close()
