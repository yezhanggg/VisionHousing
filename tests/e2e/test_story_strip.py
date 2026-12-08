"""End-to-end: "5 The story", the strip of small slides at the end of the right panel's Preview.

Runs on the static build with the committed exports (``web/public/data``), Pennsylvania, at
1440 x 900 and 390 x 844, in the right panel's default form (Preview). It checks that:

- the strip sits under its own section title, "5 The story", after "4 How sure", with the
  slide count beside it;
- its slides are the saved run's ``explanation.slides``, in order, each with the engine's
  title and big range, string for string (a reform alone: the top drivers slide is there; all
  five: the package deck, on State and on Compare);
- pressing a slide opens the story inside the right panel at that slide ("Page 3 of 4", the
  same title), and Esc brings the results back with focus on that slide; the header's
  Present still opens the story at page 1;
- the arrows move the strip one slide at a time: the first is off at the start, the last at
  the end, and the bar of the slide in view is lit;
- on a phone the arrows are left out, the page never scrolls sideways, and a tap on a slide
  opens the story at that slide;
- no console error, failed request or off-site request (``Watch``).
"""

from __future__ import annotations

import pytest
import test_present_motion as pm
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch

PREVIEW_PANEL = True
METHOD_FOLDED = True

browser = shell.browser
site_url = pm.site_url

TOUR_SEEN = "try { localStorage.setItem('vh.tour.seen.v1', '1'); } catch (e) {}"

# What each small slide shows: its title and big range (the shared slide face's own text).
SLIDES_JS = """() => [...document.querySelectorAll('[data-testid=story-strip] .ss-item')]
  .map((li) => ({ title: li.querySelector('.slide-title').textContent.trim(),
    big: (li.querySelector('.slide-big-value') || {}).textContent || null,
    label: li.querySelector('[data-testid=story-strip-slide]').getAttribute('aria-label') }))"""

HEADS_JS = """() => [...document.querySelectorAll('[data-zone=right] .rp-head')]
  .filter((h) => h.getClientRects().length)
  .map((h) => h.dataset.answer)"""


def open_preview(browser, url: str, size: dict, route: str):
    phone = size["width"] < 768
    context = browser.new_context(viewport=size, is_mobile=phone, has_touch=phone)
    context.add_init_script(TOUR_SEEN)
    page = context.new_page()
    watch = Watch(page, url)
    page.goto(f"{url}{route}")
    strip = page.get_by_test_id("story-strip")
    expect(strip).to_be_attached(timeout=60000)
    page.wait_for_load_state("networkidle")
    if phone:
        page.locator(".sheet-handle").click()
        page.wait_for_timeout(600)
    strip.scroll_into_view_if_needed()
    return context, page, watch, strip


def want_slides(run: str) -> list[dict]:
    """The saved run's slides: title and big range (as content/slides.js deckOf reads them)."""
    pages = pm.pages_of(pm.reply("PA", run))
    return [{"title": p["title"], "big": p["big"]} for p in pages]


@pytest.mark.parametrize(
    ("route", "run"),
    [
        ("#/state?v=1&s=PA&r=adu", "adu"),
        ("#/state?v=1&s=PA&r=" + ",".join(pm.PACKAGE), "package"),
        ("#/reform/adu?v=1&s=PA&r=adu", "adu"),
        ("#/compare?v=1&s=PA", "package"),
    ],
    ids=["state-adu", "state-all-five", "reform-adu", "compare"],
)
def test_strip_shows_the_engine_deck_under_its_title(browser, site_url, route, run):
    want = want_slides(run)
    context, page, watch, strip = open_preview(browser, site_url, DESKTOP, route)
    heads = page.evaluate(HEADS_JS)
    assert heads[-2:] == ["sure", "story"], heads
    head = page.locator("[data-zone=right] .rp-head[data-answer=story]")
    expect(head.locator(".ctl-n")).to_have_text("5")
    expect(head).to_contain_text("The story")
    expect(page.get_by_test_id("story-strip-count")).to_have_text(f"{len(want)} slides")
    expect(strip.get_by_test_id("story-strip-slide")).to_have_count(len(want))
    got = page.evaluate(SLIDES_JS)
    assert [{"title": g["title"], "big": g["big"]} for g in got] == want
    for i, g in enumerate(got):
        assert g["label"].startswith(f"Present from slide {i + 1} of {len(want)}"), g
        assert g["label"].endswith(want[i]["title"]), g
    if run == "adu":
        assert [w["title"] for w in want][2].startswith("What moves the estimate"), want
    assert watch.problems == []
    context.close()


def test_a_pressed_slide_opens_the_story_there_and_esc_comes_back_to_it(browser, site_url):
    want = want_slides("adu")
    context, page, watch, strip = open_preview(browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu")
    slides = strip.get_by_test_id("story-strip-slide")
    slides.nth(2).click()
    story = page.get_by_test_id("story")
    expect(story).to_be_visible()
    expect(story.get_by_test_id("story-count")).to_have_text(f"Page 3 of {len(want)}")
    expect(story.locator("[data-testid=story-face] .slide-title")).to_have_text(want[2]["title"])
    expect(page.get_by_test_id("story-strip")).to_have_count(0)  # the story takes its place
    page.keyboard.press("ArrowRight")
    expect(story.get_by_test_id("story-count")).to_have_text(f"Page 4 of {len(want)}")
    page.keyboard.press("Escape")
    expect(story).to_have_count(0)
    back = page.locator("[data-story-back]:focus")
    expect(back).to_have_attribute("data-story-back", "ss-drivers-0")
    # The header's Present still starts at page 1.
    page.get_by_test_id("present-button").click()
    expect(page.get_by_test_id("story-count")).to_have_text(f"Page 1 of {len(want)}")
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("present-button")).to_be_focused()
    # The keyboard: a slide in focus, Enter.
    page.get_by_test_id("story-strip-slide").nth(3).focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("story-count")).to_have_text(f"Page 4 of {len(want)}")
    assert watch.problems == []
    context.close()


def test_arrows_move_the_strip_one_slide_at_a_time(browser, site_url):
    total = len(want_slides("adu"))
    context, page, watch, _strip = open_preview(
        browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu"
    )
    back = page.get_by_test_id("story-strip-back")
    on = page.get_by_test_id("story-strip-next")
    lit = (
        "() => [...document.querySelectorAll('.ss-bar')].map((b) => b.classList.contains('is-in'))"
    )
    expect(back).to_be_disabled()
    expect(on).to_be_enabled()
    assert page.evaluate(lit)[0] is True
    for _ in range(total - 1):
        on.click()
        page.wait_for_timeout(700)  # the strip glides to the next stop
    expect(on).to_be_disabled()
    expect(back).to_be_enabled()
    bars = page.evaluate(lit)
    assert bars[-1] is True and bars[0] is False, bars
    assert watch.problems == []
    context.close()


def test_phone_strip_swipes_and_a_tap_opens_the_story_there(browser, site_url):
    want = want_slides("adu")
    context, page, watch, strip = open_preview(browser, site_url, PHONE, "#/state?v=1&s=PA&r=adu")
    expect(page.get_by_test_id("story-strip-next")).to_be_hidden()
    expect(page.get_by_test_id("story-strip-back")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    assert page.get_by_test_id("story-strip-slides").bounding_box()["height"] >= 44
    strip.get_by_test_id("story-strip-slide").nth(1).tap()
    expect(page.get_by_test_id("story-count")).to_have_text(f"Page 2 of {len(want)}")
    expect(page.locator("[data-testid=story-face] .slide-title")).to_have_text(want[1]["title"])
    assert watch.problems == []
    context.close()
