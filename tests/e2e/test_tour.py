"""End-to-end: the tool guide, mounted in the shell (web/js/ui/tour.js, ui/shell.js).

In a real browser (Chromium through Playwright, headless) on Testland it checks that:

- the guide never starts by itself: a person's first visit gets a small offer just under the
  top bar ("New here? Take a 1-minute tour", Start tour / No thanks / close), and the answer
  is kept, so it is asked once; in an automated browser (navigator.webdriver) the tool opens
  plain, with no guide and no offer, unless the address asks (``tour=offer``); Start tour
  opens the guide; ``tour=1`` in the address starts the guide itself, once (the flag leaves
  the address);
- the left panel's "Take the tour" button and the "?" by the map buttons open it; Enter and
  the arrow keys step through every step (Controls, State, Reforms, Show, the map, Results,
  the drag edge, Story and share); each card stays inside the window and off its spotlight;
  Esc closes it, gives the focus back and sets the seen flag;
- steps act on the tool (a reform switched on, the results opened) and the tool is put back
  exactly as it was when the guide ends (the address, and the empty results);
- the intro page's "Take the tour" opens the tool with the guide running;
- on a phone the guide has no drag-edge step and every step's card fits the screen.

Screenshots go to a git-ignored local folder.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, open_route, shoot, wait_results

# The shell tests' fixtures: one build and one server per module, the same headless browser.
base_url = shell.base_url
browser = shell.browser

STEP_IDS = ["controls", "state", "reforms", "show", "map", "results", "edge", "use"]
STEPS = len(STEP_IDS)
PHONE_IDS = [i for i in STEP_IDS if i != "edge"]
KEY = "vh.tour.seen.v1"
OFFER_KEY = "vh.tour.offer.v1"

BOXES_JS = """() => {
  const box = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
  return { card: box(document.querySelector('.tour-card')),
    hole: box(document.querySelector('.tour-hole')),
    view: { w: innerWidth, h: innerHeight } }; }"""


def apart(a: dict, b: dict) -> bool:
    return (
        a["r"] <= b["l"] + 1 or b["r"] <= a["l"] + 1 or a["b"] <= b["t"] + 1 or b["b"] <= a["t"] + 1
    )


def check_card(page) -> None:
    """The card is inside the window and does not cover the spotlight around its target."""
    page.wait_for_timeout(450)  # the tour measures again 360 ms after each step
    g = page.evaluate(BOXES_JS)
    card, view = g["card"], g["view"]
    assert card["l"] >= -1 and card["t"] >= -1, g
    assert card["r"] <= view["w"] + 1 and card["b"] <= view["h"] + 1, g
    if g["hole"]:
        assert apart(card, g["hole"]), g


def step_through(page) -> list[str]:
    """Walk every step by keyboard (Enter, then the arrows); return the step ids."""
    ids = []
    card = page.locator(".tour-card")
    for k in range(1, STEPS + 1):
        expect(card.locator(".tour-count")).to_have_text(f"Step {k} of {STEPS}")
        ids.append(page.locator(".tour").get_attribute("data-step"))
        check_card(page)
        if k == STEPS:
            break
        if k == 3:
            # Back and forward again with the arrow keys.
            page.keyboard.press("ArrowLeft")
            expect(card.locator(".tour-count")).to_have_text(f"Step {k - 1} of {STEPS}")
            page.keyboard.press("ArrowRight")
            expect(card.locator(".tour-count")).to_have_text(f"Step {k} of {STEPS}")
        page.keyboard.press("Enter" if k % 2 else "ArrowRight")
    expect(card.get_by_role("button", name="Done")).to_be_focused()
    return ids


def test_no_guide_by_itself_in_an_automated_browser(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    page.wait_for_timeout(1500)
    expect(page.locator(".tour")).to_have_count(0)
    expect(page.locator(".tour-offer")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_first_visit_offer_waits_under_the_bar_and_is_asked_once(browser, base_url):
    """The offer, not the guide: under the top bar, off the panels, kept once answered."""
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = shell.Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&tour=offer")
    offer = page.get_by_test_id("tour-offer")
    expect(offer).to_be_visible(timeout=30000)
    assert "tour=offer" not in page.evaluate("location.hash")
    expect(offer).to_contain_text("New here? Take a 1-minute tour")
    expect(offer.get_by_role("button", name="Start tour")).to_be_visible()
    expect(offer.get_by_role("button", name="No thanks")).to_be_visible()
    expect(offer.get_by_role("button", name="Close")).to_be_visible()
    # The guide has not started, and the offer did not take the focus.
    page.wait_for_timeout(1200)
    expect(page.locator(".tour")).to_have_count(0)
    assert page.evaluate("document.activeElement.closest('.tour-offer') === null")
    # Just under the bar, in the window, centred. On the tool the bar is tucked into a small
    # dash, and the offer sits just under the dash's ring; with the bar open, under its pill.
    tucked = page.evaluate(
        "!!document.querySelector('.site-bar.is-tucked:not(.is-open):not(:focus-within)')"
    )
    bar = page.locator(".bar-ring" if tucked else ".site-pill").bounding_box()
    box = offer.bounding_box()
    assert box["y"] >= bar["y"] + bar["height"], (box, bar)
    assert box["y"] < bar["y"] + bar["height"] + 40, (box, bar)
    assert abs(box["x"] + box["width"] / 2 - DESKTOP["width"] / 2) <= 2, box
    shoot(page, "desktop-tour-offer")
    offer.get_by_role("button", name="No thanks").click()
    expect(offer).to_have_count(0)
    expect(page.locator(".tour")).to_have_count(0)
    assert page.evaluate(f"localStorage.getItem('{OFFER_KEY}')") == "no"
    assert watch.problems == []
    # Asked once: a new visit, even with the address asking, gets no offer.
    again = context.new_page()
    again.goto(f"{base_url}#/compare?v=1&s=TL&r=adu&tour=offer")
    expect(again.locator('[data-zone="left"] .tour-btn')).to_be_visible(timeout=30000)
    again.wait_for_timeout(2000)
    expect(again.get_by_test_id("tour-offer")).to_have_count(0)
    # The tour still opens from the left panel.
    again.locator('[data-zone="left"] .tour-btn').click()
    expect(again.locator(".tour-card")).to_be_visible(timeout=15000)
    again.keyboard.press("Escape")
    context.close()


def test_offer_start_opens_the_guide_and_close_remembers(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&tour=offer")
    offer = page.get_by_test_id("tour-offer")
    offer.get_by_role("button", name="Start tour").click(timeout=30000)
    expect(page.locator(".tour-card")).to_be_visible(timeout=15000)
    expect(page.locator(".tour-count")).to_have_text(f"Step 1 of {STEPS}")
    expect(offer).to_have_count(0)
    assert page.evaluate(f"localStorage.getItem('{OFFER_KEY}')") == "start"
    page.keyboard.press("Escape")
    expect(page.locator(".tour")).to_have_count(0)
    context.close()
    # The close button (and Esc inside the offer) is a "no thanks".
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&tour=offer")
    offer = page.get_by_test_id("tour-offer")
    offer.get_by_role("button", name="Close").click(timeout=30000)
    expect(offer).to_have_count(0)
    expect(page.locator(".tour")).to_have_count(0)
    assert page.evaluate(f"localStorage.getItem('{OFFER_KEY}')") == "no"
    context.close()


def test_offer_fits_a_phone(browser, base_url):
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&tour=offer")
    offer = page.get_by_test_id("tour-offer")
    expect(offer).to_be_visible(timeout=30000)
    page.wait_for_timeout(600)
    box = offer.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], box
    for b in offer.get_by_role("button").all():
        bb = b.bounding_box()
        assert bb["width"] >= 43.5 and bb["height"] >= 43.5, bb
    shell.no_sideways_scroll(page, PHONE["width"])
    shoot(page, "phone-tour-offer")
    offer.get_by_role("button", name="Start tour").tap()
    expect(page.locator(".tour-card")).to_be_visible(timeout=15000)
    context.close()


def test_tour_opens_from_the_button_and_steps_by_keyboard(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL")
    button = page.locator('[data-zone="left"] .ctl-foot').get_by_role(
        "button", name="Take the tour"
    )
    expect(button).to_be_visible(timeout=30000)
    before = page.evaluate("location.hash")
    button.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".tour-card[role=dialog]")).to_be_visible()
    ids = step_through(page)
    assert ids == STEP_IDS
    shoot(page, "desktop-tour-last-step")
    # Tab stays inside the card.
    for _ in range(4):
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.closest('.tour-card') !== null")
    page.keyboard.press("Escape")
    expect(page.locator(".tour")).to_have_count(0)
    expect(button).to_be_focused()
    assert page.evaluate(f"localStorage.getItem('{KEY}')") == "1"
    # The guide switched a reform on and opened the results; the tool is back as it was.
    assert page.evaluate("location.hash") == before
    context.close()


def test_every_step_spotlights_its_element(browser, base_url):
    """On the State screen, each step has a spotlight (none falls back to the middle)."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    page.get_by_test_id("guide-button").click()
    for k in range(1, STEPS + 1):
        expect(page.locator(".tour-count")).to_have_text(f"Step {k} of {STEPS}")
        page.wait_for_timeout(450)
        expect(page.locator(".tour-hole")).to_have_count(1)
        page.keyboard.press("ArrowRight")
    # Right on the last step is Done: the guide closes and remembers.
    expect(page.locator(".tour")).to_have_count(0)
    assert page.evaluate(f"localStorage.getItem('{KEY}')") == "1"
    assert watch.problems == []
    context.close()


def test_address_flag_starts_the_guide_once(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&tour=1")
    expect(page.locator(".tour-card")).to_be_visible(timeout=30000)
    assert "tour=1" not in page.evaluate("location.hash")
    # Coming in with no pick, the results wait; the guide opens them, then puts them back.
    page.keyboard.press("Escape")
    expect(page.locator(".tour")).to_have_count(0)
    page.reload()
    page.wait_for_timeout(1500)
    expect(page.locator(".tour")).to_have_count(0)
    context.close()


def test_guide_puts_the_empty_results_back(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state")
    expect(page.get_by_test_id("results-wait")).to_be_visible(timeout=30000)
    # The address first names the default state and moves to Testland once the state list has
    # come (the only state this build has); note it after that, not in between.
    page.wait_for_function("() => location.hash.includes('s=TL')", timeout=30000)
    before = page.evaluate("location.hash")
    page.get_by_test_id("guide-button").click()
    for _ in range(STEP_IDS.index("results") + 1):
        page.keyboard.press("ArrowRight")
    expect(page.get_by_test_id("results-wait")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("results-wait")).to_be_visible()
    assert page.evaluate("location.hash") == before
    context.close()


def test_intro_take_the_tour_opens_the_tool_with_the_tour(browser, base_url):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    page = context.new_page()
    page.goto(base_url)
    expect(page.locator("main.intro")).to_be_visible()
    page.get_by_role("button", name="Take the tour").click()
    expect(page).to_have_url(re.compile(r"#/state\?"))
    expect(page.locator(".tour-card")).to_be_visible(timeout=15000)
    expect(page.locator(".tour-count")).to_have_text(f"Step 1 of {STEPS}")
    page.keyboard.press("Escape")
    expect(page.locator(".tour")).to_have_count(0)
    context.close()


def test_tour_fits_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", PHONE, is_mobile=True, has_touch=True
    )
    wait_results(page)
    page.evaluate("document.querySelector('[data-zone=\"left\"] .tour-btn').click()")
    n = len(PHONE_IDS)
    for k in range(1, n + 1):
        expect(page.locator(".tour-count")).to_have_text(f"Step {k} of {n}")
        assert page.locator(".tour").get_attribute("data-step") == PHONE_IDS[k - 1]
        check_card(page)
        if k == 4:
            shoot(page, "phone-tour-step-4")
        page.keyboard.press("Enter")
    expect(page.locator(".tour")).to_have_count(0)
    assert watch.problems == []
    context.close()
