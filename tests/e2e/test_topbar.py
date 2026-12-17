"""End-to-end: the site's top menu bar, on every page.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks:
- the bar is on the home page, the four screens of the tool, Methods & GitHub and the slides,
  with the same three entries (Home, Tool, Methods & GitHub);
- the page in view is marked (aria-current, a dark chip, not a link) and every other entry is
  a link to its page; "Methods & GitHub" is one page (#/method) that holds the link to the
  project's code on GitHub (new tab); the slides have no entry and are reached from the
  results;
- the bar is the same pixel box on Home, Tool and Methods & GitHub (desktop and phone), with no
  animation when the page changes, the labels always shown, and no movement on hover;
- on the tool the bar is tucked into a dash: pointing at it opens it smoothly after a short
  pause (the ring grows into the pill, the links fade in one after another) with nothing under
  it moving; passing by does not open it; with reduced motion it opens at once;
- the tool's screen switch (the reform's name, Why) sits at the top of the Results panel,
  "Compare with other reforms" in its header, and the tour button in the left panel's foot
  opens the tour;
- on a phone the bar shows short labels (Home, Tool, Methods), each a 44 px target, and
  nothing scrolls sideways;
- Tab goes from the skip link to the bar, then to the left panel's screen switch.
"""

from __future__ import annotations

import re

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch, no_sideways_scroll, shoot

base_url = shell.base_url
browser = shell.browser

ENTRIES = ["Home", "Tool", "Methods & GitHub"]
PAGES = {
    "#/": "home",
    "#/state?v=1&s=TL&r=adu": "tool",
    "#/reform/adu?v=1&s=TL&r=adu": "tool",
    "#/compare?v=1&s=TL&r=adu": "tool",
    "#/state?v=1&s=TL&c=99001": "tool",  # a county open on the Answer
    "#/method?v=1&s=TL": "method",
    "#/slides?v=1&s=TL&r=adu": "slides",
}


def test_bar_on_every_page_marks_the_page_in_view(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    for route, here in PAGES.items():
        page.goto(f"{base_url}{route}")
        bar = page.locator(".site-bar nav[aria-label=Pages]")
        expect(bar).to_be_visible(timeout=30000)
        expect(bar.locator(".site-link")).to_have_count(len(ENTRIES))
        expect(bar.locator(".site-label")).to_have_text(
            [re.compile(f"^{re.escape(e)}") for e in ENTRIES]
        )
        now = bar.locator('[aria-current="page"]')
        if here == "slides":
            # The slides are not in the bar: no entry is marked there.
            expect(now).to_have_count(0)
        else:
            expect(now).to_have_count(1)
            expect(now).to_have_attribute("data-page", here)
            assert now.evaluate("el => el.tagName") == "SPAN"
        # The pill: 54 px tall, 16 px from the top, centred (its laid-out box: on the home page
        # it fades in near the end of the opening).
        box = page.locator(".site-pill").evaluate(
            "el => { const r = el.parentElement.getBoundingClientRect();"
            " return {y: r.top, h: el.offsetHeight, x: el.offsetLeft, w: el.offsetWidth}; }"
        )
        assert abs(box["h"] - 54) <= 1 and abs(box["y"] - 16) <= 1, box
        assert abs(box["x"] + box["w"] / 2 - DESKTOP["width"] / 2) <= 2, box
        if "&c=" in route:
            # A county open on the Answer adds its print stylesheet; a link removed mid-load
            # cancels its request. Let it finish loading before the next page, so a failed
            # request still means a real failure.
            page.wait_for_function(
                "() => { const l = document.querySelector('link[data-screen=\"place\"]');"
                " return !!(l && l.sheet); }"
            )
    # The links go where they say.
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    bar = page.locator(".site-bar")
    expect(bar.locator('[data-page="home"]')).to_have_attribute("href", "#/")
    expect(bar.locator('[data-page="slides"], [data-page="github"]')).to_have_count(0)
    expect(bar.locator('[data-page="method"]')).to_have_attribute(
        "href", re.compile(r"^#/method\?")
    )
    bar.locator('[data-page="method"]').click()
    expect(page).to_have_url(re.compile(r"#/method\?"))
    # One page: the method and the code. Its GitHub button opens in a new tab.
    gh = page.get_by_test_id("code-card").get_by_role(
        "link", name=re.compile("View the code on GitHub")
    )
    expect(gh).to_have_attribute("href", "https://github.com/yezhanggg/VisionHousing")
    expect(gh).to_have_attribute("target", "_blank")
    expect(gh).to_have_attribute("rel", re.compile("noopener"))
    # The slides are one press away from the results. (Opened as a fresh visit: a session that
    # began on the home page shows results only once the reader picks something.)
    # A new tab, so no request of this page (the engine runs the pages above started; they can
    # take longer than a wait for the network to be idle) is cut off by a reload.
    fresh = context.new_page()
    fresh_watch = Watch(fresh, base_url)
    fresh.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    fresh.get_by_test_id("share-menu-button").click()
    expect(fresh.get_by_role("menuitem", name=re.compile("Open slides"))).to_have_attribute(
        "href", re.compile(r"^#/slides\?")
    )
    fresh.keyboard.press("Escape")
    assert fresh_watch.problems == []
    # "Tool" goes back to the screen last in view.
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    bar.locator('[data-page="method"]').click()
    bar.locator('[data-page="tool"]').click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    bar.locator('[data-page="home"]').click()
    expect(page.locator("main.intro")).to_be_visible()
    shoot(page, "topbar-home")
    assert watch.problems == []
    context.close()


BOX_JS = """() => { const r = document.querySelector('.site-pill').getBoundingClientRect();
  return [r.x, r.y, r.width, r.height].map((v) => Math.round(v * 2) / 2); }"""


@pytest.mark.parametrize("viewport", [DESKTOP, PHONE])
def test_bar_is_the_same_box_on_the_three_pages(browser, base_url, viewport):
    """Home, Tool and Methods & GitHub: the bar never moves, resizes or animates."""
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    boxes = {}
    for route in ["#/", "#/state?v=1&s=TL&r=adu", "#/method?v=1&s=TL", "#/"]:
        if route == "#/" and boxes:
            page.locator('.site-link[data-page="home"]').click()
        elif route.startswith("#/method"):
            page.locator('.site-link[data-page="method"]').click()
        else:
            page.goto(f"{base_url}{route}")
        expect(page.locator(".site-pill")).to_be_visible(timeout=30000)
        page.wait_for_timeout(300)
        # No animation runs on the bar, ever.
        running = page.evaluate(
            "document.querySelector('.site-bar').getAnimations({subtree: true}).length"
        )
        assert running == 0, route
        boxes.setdefault(route, []).append(page.evaluate(BOX_JS))
        if viewport is DESKTOP:
            # The labels are always shown.
            for label in page.locator(".site-label").all():
                assert label.evaluate("el => el.getBoundingClientRect().width") > 10
    flat = [b for v in boxes.values() for b in v]
    assert all(b == flat[0] for b in flat), boxes
    if viewport is DESKTOP:
        assert flat[0][1] == 16 and flat[0][3] == 54, flat[0]
        # Pointing at a link changes its colour only: its box stays.
        link = page.locator('.site-link[data-page="method"]')
        before = link.bounding_box()
        link.hover()
        page.wait_for_timeout(400)
        assert link.bounding_box() == before
    context.close()


PANELS_JS = """() => ['left', 'right'].map((z) => {
  const r = document.querySelector(`[data-zone="${z}"]`).getBoundingClientRect();
  return [r.x, r.y, r.width, r.height]; })"""


# Notes every transition in the bar as it starts: its property and its delay.
BAR_MOVES_JS = """() => {
  window.__barMoves = [];
  document.querySelector('.site-bar').addEventListener('transitionrun', (e) => {
    const a = e.target.getAnimations()
      .find((x) => x.transitionProperty === e.propertyName);
    window.__barMoves.push([e.propertyName, a ? a.effect.getComputedTiming().delay : null]);
  });
}"""


def _tucked_tool(browser, base_url, motion="no-preference"):
    context = browser.new_context(viewport=DESKTOP, reduced_motion=motion)
    context.add_init_script("localStorage.setItem('vh.tour.seen.v1', '1')")  # no tour offer
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    expect(page.locator(".site-bar")).to_have_class(re.compile(r"\bis-armed\b"), timeout=30000)
    expect(page.locator(".result-tabs")).to_be_visible(timeout=30000)
    page.mouse.move(5, 500)
    page.wait_for_timeout(600)
    return context, page


def test_tucked_bar_opens_smoothly_without_moving_the_page(browser, base_url):
    context, page = _tucked_tool(browser, base_url)
    pill = page.locator(".site-pill")
    ring = page.locator(".bar-ring")
    box = pill.bounding_box()
    small = ring.bounding_box()
    assert small["width"] < 80 and small["height"] < 40, small
    panels = page.evaluate(PANELS_JS)
    # Passing by quickly does not open it (a short pause comes first).
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(5, 500)
    page.wait_for_timeout(700)
    assert ring.bounding_box()["width"] < 80
    expect(pill).to_have_css("opacity", "0")
    # Pointing at it: the ring grows and the links fade in, one after another. Each move is
    # noted as it starts (a busy machine can finish the short ones before a later look).
    page.evaluate(BAR_MOVES_JS)
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(160)
    moving = page.evaluate("window.__barMoves")
    props = {p for p, _ in moving}
    assert {"width", "height", "opacity", "transform"} <= props, moving
    delays = sorted({d for p, d in moving if p == "transform"})
    assert len(delays) >= 3, moving  # the links' own stagger
    page.wait_for_timeout(900)
    big = ring.bounding_box()
    for k in ("x", "y", "width", "height"):
        assert abs(big[k] - box[k]) <= 1.5, (big, box)
    expect(pill).to_have_css("opacity", "1")
    expect(page.locator(".site-links > li").last).to_have_css("opacity", "1")
    # Nothing under the bar moved, and the pill kept its box.
    assert page.evaluate(PANELS_JS) == panels
    assert pill.bounding_box() == box
    shoot(page, "topbar-tool-open")
    # Leaving: it closes after a short pause, back to the dash.
    page.mouse.move(5, 500)
    expect(pill).to_have_css("opacity", "0")
    page.wait_for_timeout(900)
    assert ring.bounding_box()["width"] < 80
    left = page.evaluate(
        "document.querySelector('.site-bar').getAnimations({subtree: true}).length"
    )
    assert left == 0, left
    context.close()


def test_tucked_bar_opens_at_once_with_reduced_motion(browser, base_url):
    context, page = _tucked_tool(browser, base_url, motion="reduce")
    pill = page.locator(".site-pill")
    box = pill.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    running = page.evaluate(
        "document.querySelector('.site-bar').getAnimations({subtree: true}).length"
    )
    assert running == 0
    expect(pill).to_have_css("opacity", "1")
    big = page.locator(".bar-ring").bounding_box()
    assert abs(big["width"] - box["width"]) <= 1.5, (big, box)
    context.close()


def test_screen_switch_and_tour_sit_in_the_left_panel(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    nav = page.locator('[data-zone="right"] .result-tabs')
    expect(nav.locator(".result-tab")).to_have_text(["Accessory dwelling units", "Why"])
    expect(nav.locator('[aria-current="page"]')).to_have_attribute("data-show", "how")
    # The bar does not list the screens, and nothing sits over the top of the map (no strip).
    expect(page.locator(".site-bar").get_by_role("link", name="Compare reforms")).to_have_count(0)
    expect(page.get_by_test_id("spine-strip")).to_have_count(0)
    # Compare is the header's "Compare with other reforms", not a tab.
    expect(nav.get_by_role("tab", name="Compare", exact=True)).to_have_count(0)
    page.get_by_test_id("compare-button").click()
    page.get_by_test_id("compare-all").check()
    page.get_by_test_id("compare-go").click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    # The guide starts on the screen in view (it no longer jumps to State).
    page.locator('[data-zone="left"] .tour-btn').click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    expect(page.locator(".tour-card")).to_be_visible(timeout=30000)
    page.keyboard.press("Escape")
    expect(page.locator(".tour-card")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_phone_bar_shows_short_labels_with_44px_targets(browser, base_url):
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    page = context.new_page()
    for route in ["#/", "#/state?v=1&s=TL&r=adu", "#/slides?v=1&s=TL&r=adu"]:
        page.goto(f"{base_url}{route}")
        bar = page.locator(".site-pill")
        expect(bar).to_be_visible(timeout=30000)
        page.wait_for_timeout(2600)  # the home page's opening
        box = bar.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], box
        for link in bar.locator(".site-link").all():
            b = link.bounding_box()
            assert b["width"] >= 43.5 and b["height"] >= 43.5, b
        # Labels always shown: short words on a phone (Home, Tool, Methods), each in view
        # and whole; the full name stays the link's name for screen readers.
        shown = bar.locator(".site-link").evaluate_all(
            """els => els.map((e) => [...e.querySelectorAll('.site-label, .site-label *')]
              .filter((n) => !n.children.length && n.getBoundingClientRect().width > 1)
              .map((n) => n.textContent.trim()).join(''))"""
        )
        assert shown == ["Home", "Tool", "Methods"], shown
        for label in bar.locator(".site-label").all():
            assert label.evaluate("el => el.getBoundingClientRect().width") > 20
        expect(bar.get_by_role("link", name="Methods & GitHub")).to_have_count(1)
        no_sideways_scroll(page, PHONE["width"])
        shoot(page, f"topbar-phone-{route.strip('#/').split('?')[0] or 'home'}")
    context.close()


def test_tab_goes_from_skip_link_to_the_bar_then_the_screens(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script("localStorage.setItem('vh.tour.seen.v1', '1')")  # no tour offer
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    expect(page.locator(".result-tabs")).to_be_visible(timeout=30000)
    page.locator(".skip-link").focus()
    seen = []
    # The bar, then the left panel (1 State, 2 Reforms, 3 Map), then the Results panel's row
    # of two tabs: one Tab stop, on the tab in view (a tablist; the arrows move along it).
    for _ in range(160):
        page.keyboard.press("Tab")
        seen.append(
            page.evaluate(
                "document.activeElement.dataset.page || document.activeElement.dataset.show || ''"
            )
        )
    assert seen[:2] == ["home", "method"], seen
    # Then, after the left panel's controls, the row of result tabs, entered on the one in view.
    tabs = [x for x in seen[2:] if x in ("answer", "compare", "how")]
    assert tabs and set(tabs) == {"answer"}, seen
    # Right moves along the row in order (round the end); the tab in view stays in view.
    page.locator(".result-tab[data-tab=answer]").focus()
    order = []
    for _ in range(2):
        page.keyboard.press("ArrowRight")
        order.append(page.evaluate("document.activeElement.dataset.show || ''"))
    assert order == ["how", "answer"], order
    expect(page).to_have_url(re.compile(r"#/state\?"))
    context.close()
