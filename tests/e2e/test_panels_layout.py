"""End-to-end: controls on the left, results on the right, the map tools, and the story.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks:
- on State, Reform, Compare and a county open on the Answer, in the right panel's default and
  wide forms (the
  State screen has one form): no text box, list box or slider sits in the right panel, and no
  result card sits in the left panel; the header holds Story and Share & export, and the
  county table opens from the results ("All counties (table)");
- the "Map" section is in the left panel; its radios change what the map shades (the key
  says so) and its "Show as" row only shows while "Homes added" is on;
- the legend sits at the bottom right of the map's free area, just left of the right panel,
  and the camera row sits directly under it; zoom in and out and 2D / 3D work;
- on a wide screen the panels start at the top menu bar's own top edge and the bar sits
  between them, covering neither;
- no screen widens the right panel any more: on a Look closer view (Compare, a county on the
  Answer)
  "Expand" opens the full detail under the short view in the same panel (the panel keeps its
  width and the map does not move), and "Show less" folds it; the choice lasts across a
  reload in the same browser tab;
- "Story" plays the story inside the right panel (the map stays in view): it counts the
  engine's slides, moves forward and back by key and by click, offers the full slides on its
  last page, and Esc brings the results back and gives focus back;
- at 390 px nothing scrolls sideways, the handle pulls the sheet up, and the story plays in
  the pulled-up sheet.

Since the layout review it also checks that:
- the left panel reads, top to bottom: the screen switch, the one county search, the state
  picker and the reform switches, then the "Map" section, folded by default (its title line
  says what the map shows; pressing it opens the list); nothing but the key, the camera row and
  the notes floats over the map, and the Answer with a county open has exactly one search;
- the legend is compact (layer line, one row of classes, "Unknown"); its long sentence and
  the basemap credit open from its small "i";
- in Expanded the panels still start at the bar's top edge (16 px), and the bar covers no word
  of the wide panel's header;
- a picked county stays in the map's free area when the right panel expands (the map fits
  again to the free area);
- a story page never scrolls: its title is at the top, its sources at the bottom, and it
  fits between the pinned top and the pinned foot (one page counter, a one-line footer,
  Back / Next), so no row runs into the next part;
- on a phone the story is readable text (15 px or more) in a full-height sheet with Back /
  Next on screen, and the screen switch is always at the top of the sheet;
- the two web fonts are loaded and used on Home, Tool and Methods & GitHub.

This module checks the default forms (Preview, Map section folded), so it opts out of the
shared "open Expanded" and "Map section open" set-ups in tests/e2e/conftest.py.
"""

from __future__ import annotations

import itertools
import re

import test_shell as shell
from colour_picker import colour_options, expect_colour, pick_colour
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, Watch, api, no_sideways_scroll, run_of, shoot

PREVIEW_PANEL = True
MAP_FOLDED = True
METHOD_FOLDED = True

base_url = shell.base_url
browser = shell.browser

SCREENS = {
    "state": "#/state?v=1&s=TL&r=adu",
    "reform": "#/reform/adu?v=1&s=TL&r=adu",
    "compare": "#/compare?v=1&s=TL&r=adu",
    # A county open on the Answer (the old Place screen; the county's tract list is its own
    # control, in the left panel).
    "county": "#/state?v=1&s=TL&c=99001",
}
CONTROLS = "input:not([type=hidden]), select, textarea, [role=slider]"
RESULTS = (
    ".lead, .pv-card, .headline, .decision, .funnel, .verdicts, .hbars, .rankings, .waterfall,"
    " .place-brief"
)
WIDE_KEY = "visionhousing.panel.wide"


def open_page(browser, base: str, route: str, viewport=DESKTOP, wide=None, on_page=None, **ctx):
    context = browser.new_context(viewport=viewport, **ctx)
    if wide is not None:
        context.add_init_script(f"sessionStorage.setItem('{WIDE_KEY}', '{'1' if wide else '0'}')")
    page = context.new_page()
    if on_page is not None:
        on_page(page)  # before the first request (a request watcher, say)
    watch = Watch(page, base)
    page.goto(f"{base}{route}")
    expect(page.locator("main#main")).to_be_visible()
    expect(page.locator('[data-zone="right"]')).to_be_visible(timeout=30000)
    return context, page, watch


def settle_screen(page: Page, name: str) -> None:
    if name in ("state", "reform", "compare"):
        expect(page.locator('[data-zone="right"] .status-line[role=status]')).to_have_count(
            0, timeout=60000
        )
        expect(
            page.locator(
                '[data-zone="right"] .lead, [data-zone="right"] .pv-card,'
                ' [data-zone="right"] .look-card'
            ).first
        ).to_be_visible(timeout=60000)
    elif name == "county":
        # No reform on: the county's headline and its few key facts (its detail follows).
        expect(page.get_by_test_id("county-answer").get_by_test_id("county-facts")).to_be_visible(
            timeout=60000
        )
    else:
        expect(page.locator('[data-zone="right"] .sentence').first).to_be_visible(timeout=30000)
    page.wait_for_timeout(400)


def test_controls_left_results_right_on_every_screen(browser, base_url):
    for form in (False, True):
        for name, route in SCREENS.items():
            context, page, watch = open_page(browser, base_url, route, wide=form)
            settle_screen(page, name)
            right = page.locator('[data-zone="right"]')
            left = page.locator('[data-zone="left"]')
            expect(right).not_to_have_class(re.compile(r"\bis-wide\b"))
            inputs = right.locator(CONTROLS)
            assert inputs.count() == 0, (
                name,
                form,
                [
                    inputs.nth(i).evaluate("e => e.outerHTML.slice(0, 120)")
                    for i in range(inputs.count())
                ],
            )
            cards = left.locator(RESULTS)
            assert cards.count() == 0, (
                name,
                form,
                [cards.nth(i).evaluate("e => e.className") for i in range(cards.count())],
            )
            # The header holds as few buttons as possible: Story and Share & export; the county
            # table opens from the results, the full detail from "Expand" in them.
            head = right.locator(".dock-head")
            expect(head.get_by_test_id("panel-expand")).to_have_count(0)
            expect(head.get_by_test_id("share-menu-button")).to_be_visible()
            expect(head.get_by_test_id("present-button")).to_have_text("Story")
            expect(head.get_by_test_id("county-table-button")).to_have_count(0)
            if name in ("state", "reform"):
                expect(right.get_by_test_id("county-table-button")).to_contain_text(
                    "All counties (table)"
                )
            # The views are the Results panel's tabs (the reform's name and Why, only while a
            # reform is on: the county here has none, so no row); Compare is the header's
            # "Compare with other reforms"; the tour sits in the left panel's foot.
            if name == "county":
                expect(right.locator(".result-tabs")).to_have_count(0)
                expect(head.get_by_test_id("compare-button")).to_have_count(0)
            else:
                expect(right.locator(".result-tabs .result-tab")).to_have_text(
                    ["Accessory dwelling units", "Why"]
                )
                expect(head.get_by_test_id("compare-button")).to_be_visible()
            expect(left.locator(".ctl-foot .tour-btn")).to_be_attached()
            shoot(page, f"layout-{name}-{'expanded' if form else 'preview'}")
            assert watch.problems == [], (name, form, watch.problems)
            context.close()


def test_left_panel_order_search_first_map_folded(browser, base_url):
    """The same panel on every screen, inputs only.

    Order: 1 State (the chooser, then the search; no tract pick, a county open or not), 2 Reforms,
    3 Map (open). No "4 Why" (the Why tab's own controls head the right panel) and no "Show"
    rows: the views are the Results panel's tabs.
    """
    for name, route in SCREENS.items():
        context, page, watch = open_page(browser, base_url, route)
        settle_screen(page, name)
        left = page.locator('[data-zone="left"]')
        # Exactly one county search on the screen, and it is in the left panel.
        searches = page.locator('input[type="search"]')
        expect(searches).to_have_count(1)
        expect(left.locator('input[type="search"]')).to_have_count(1)
        expect(page.locator(".hud-tools input, .hud-controls")).to_have_count(0)
        tops = left.evaluate(
            """(el) => {
              const y = (sel) => { const n = el.querySelector(sel);
                return n ? Math.round(n.getBoundingClientRect().top) : null; };
              return { nav: y('.map-section'), find: y('input[type=search]'),
                state: y('[data-testid=state-chooser]'),
                switches: y('[data-testid=ctl-reforms] .switch'),
                why: y('[data-testid=ctl-why]'), picker: y('[data-testid=why-picker]'),
                map: y('.map-section') };
            }"""
        )
        # The same "Find a county" in 1 State on every screen, a county open included.
        assert tops["state"] < tops["switches"] < tops["map"], (name, tops)
        expect(left.locator(".result-tabs")).to_have_count(0)
        expect(left.locator('[data-testid="panel-find"] input[type="search"]')).to_have_count(1)
        assert tops["state"] < tops["find"] < tops["switches"], (name, tops)
        # No 4 Why on any screen: its pills and the funnel stages are on the right.
        assert tops["why"] is None and tops["picker"] is None, (name, tops)
        expect(page.locator('[data-zone="right"] [data-testid=why-controls]')).to_have_count(
            1 if name == "reform" else 0
        )
        # 3 Map is open: "Colour by" says what the map shows.
        expect(left.get_by_test_id("map-colour")).to_be_visible()
        expect_colour(left, "homes")
        assert watch.problems == [], (name, watch.problems)
        context.close()


def test_map_section_is_in_the_left_panel(browser, base_url):
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    section = page.locator('[data-zone="left"] .map-section')
    expect(section).to_be_visible()
    # 3 Map: "Colour by" (a button and a list of three colours), then two switches, Districts
    # and Timeline (the year-by-year view, off at first); no line on what the map shows; the
    # floating bar is gone.
    expect(section.get_by_test_id("map-colour")).to_have_attribute("aria-haspopup", "listbox")
    expect(colour_options(section)).to_have_count(3)
    switches = section.locator("input[role=switch]")
    expect(switches).to_have_count(2)
    expect(switches.nth(0)).to_have_attribute("data-testid", "layer-districts")
    expect(switches.nth(1)).to_have_attribute("data-testid", "layer-timeline")
    expect(section.get_by_role("switch", name="Districts")).to_have_count(1)
    expect(section.get_by_role("switch", name="Timeline")).not_to_be_checked()
    expect(section.get_by_test_id("map-now")).to_have_count(0)
    expect(page.locator(".map-shows")).to_have_count(0)
    key = page.locator(".map-legend")
    expect(section.get_by_test_id("map-units")).to_be_visible(timeout=30000)
    pick_colour(section, "coverage")
    expect(key.get_by_test_id("key-layer")).to_have_text("Evidence coverage · by county")
    expect(section.get_by_test_id("map-units")).to_have_count(0)
    pick_colour(section, "homes")
    section.get_by_role("radio", name="Number of homes").check()
    expect(key.get_by_test_id("key-layer")).to_have_text(
        "Homes added · Number of homes · by county"
    )
    # A layer that does not apply here is greyed, with its reason in words.
    law = section.get_by_test_id("law-mode")
    expect(law).to_be_disabled()
    expect(law).to_contain_text("open Why for one reform")
    assert watch.problems == []
    context.close()


def test_legend_and_camera_at_the_bottom_right(browser, base_url):
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    page.wait_for_timeout(800)
    left = page.locator('[data-zone="left"]').bounding_box()
    key = page.locator(".hud-legend .map-legend").bounding_box()
    cam = page.locator(".camera-stack").bounding_box()
    right = page.locator('[data-zone="right"]').bounding_box()
    # In the right column, under the results panel, at the panel's width, flush with the
    # right gutter (tests/e2e/test_right_column.py checks every width and panel form).
    assert abs((key["x"] + key["width"]) - (DESKTOP["width"] - 16)) <= 1, key
    assert key["y"] >= right["y"] + right["height"], (key, right)
    assert abs(key["width"] - right["width"]) <= 1, (key, right)
    assert key["x"] > left["x"] + left["width"]
    # The camera row is directly under the key, lined up with its right edge.
    assert 0 <= cam["y"] - (key["y"] + key["height"]) <= 14, (cam, key)
    assert abs((cam["x"] + cam["width"]) - (key["x"] + key["width"])) <= 2, (cam, key)
    # The search is not over the map: it is in the left panel.
    find = page.locator(".map-find").bounding_box()
    assert find["x"] + find["width"] <= left["x"] + left["width"], (find, left)
    # The legend: "Legend", its layer line, the classes as rows and "Unknown". Its long
    # sentence and the basemap credit open from the small "i".
    legend = page.locator(".hud-legend .map-legend")
    expect(legend).to_have_class(re.compile(r"\bis-compact\b"))
    expect(legend.locator("#map-key-title")).to_have_text("Legend")
    assert key["height"] <= 230, key
    steps = legend.locator(".key-step")
    rows = steps.evaluate_all(
        "els => [...new Set(els.map((e) => Math.round(e.getBoundingClientRect().top)))]"
    )
    assert len(rows) == steps.count(), rows
    title = legend.locator(".key-title")
    expect(title).to_be_hidden()
    legend.get_by_test_id("key-info").click()
    expect(title).to_be_visible()
    expect(title).to_contain_text("baseline")
    legend.get_by_test_id("key-info").click()
    expect(title).to_be_hidden()
    # The bar sits in the panels' row, between them, at their top edge.
    bar = page.locator(".site-pill").bounding_box()
    assert abs(bar["y"] - left["y"]) <= 2 and abs(bar["y"] - right["y"]) <= 2, (bar, left, right)
    assert left["x"] + left["width"] < bar["x"] and bar["x"] + bar["width"] < right["x"]
    assert cam["y"] + cam["height"] <= DESKTOP["height"]
    # One row: every button at the same height.
    tops = page.locator(".camera-stack .cam-btn").evaluate_all(
        "els => els.map((e) => Math.round(e.getBoundingClientRect().top))"
    )
    assert len(set(tops)) == 1, tops
    # Zoom in spreads the counties apart; zoom out brings them back.
    canvas = page.locator(".map-canvas")

    def spread() -> float:
        pts = canvas.evaluate("el => JSON.parse(el.dataset.countyPoints || '{}')")
        xs = [p[0] for p in pts.values()]
        return max(xs) - min(xs)

    page.wait_for_function("() => document.querySelector('.map-canvas').dataset.countyPoints")
    before = spread()
    page.locator(".camera-stack").get_by_role("button", name="Zoom in").click()
    page.wait_for_timeout(900)
    assert spread() > before * 1.3
    page.locator(".camera-stack").get_by_role("button", name="Zoom out").click()
    page.wait_for_timeout(900)
    assert abs(spread() - before) < before * 0.2
    three = page.locator(".camera-stack").get_by_role("button", name="3D", exact=True)
    three.click()
    expect(three).to_have_attribute("aria-pressed", "true")
    flat = page.locator(".camera-stack").get_by_role("button", name="2D", exact=True)
    flat.click()
    expect(flat).to_have_attribute("aria-pressed", "true")
    shoot(page, "layout-legend-camera")
    assert watch.problems == []
    context.close()


def test_expand_and_collapse_move_the_map_area(browser, base_url):
    """Expand opens the full detail in place: the panel keeps its width, the map stays still."""
    # The State screen has no Expand.
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    expect(page.get_by_test_id("panel-expand")).to_have_count(0)
    expect(page.get_by_test_id("look-expand")).to_have_count(0)
    context.close()
    # A Look closer view (Compare) opens its full detail under the short view.
    # Requests in flight, from the first one (the reload below must not cut one off).
    flying: set = set()

    def track(p):
        p.on("request", lambda r: flying.add(r))
        p.on("requestfinished", lambda r: flying.discard(r))
        p.on("requestfailed", lambda r: flying.discard(r))

    context, page, watch = open_page(browser, base_url, SCREENS["compare"], on_page=track)
    settle_screen(page, "compare")
    right = page.locator('[data-zone="right"]')
    narrow = right.bounding_box()["width"]
    # The map's centre once it has settled: written, and the same two reads apart.
    canvas = page.locator(".map-canvas")
    expect(canvas).to_have_attribute("data-center", re.compile(r"\d"), timeout=30000)
    centre = None
    for _ in range(40):
        page.wait_for_timeout(300)
        now = canvas.get_attribute("data-center")
        if now == centre:
            break
        centre = now
    toggle = right.get_by_test_id("look-expand")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_contain_text("Expand")
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_contain_text("Show less")
    expect(right.get_by_test_id("cmp-sum")).to_be_visible(timeout=30000)
    page.wait_for_timeout(800)
    assert abs(right.bounding_box()["width"] - narrow) < 1, (narrow, right.bounding_box())
    assert page.locator(".map-canvas").get_attribute("data-center") == centre
    assert shell.no_overlaps(page)
    # The choice lasts for this browser tab; "Show less" at the end folds it again. The
    # reload waits for the requests in flight (the tiny maps load one after another, each
    # once the one before is in), so none of them is cut off by it. (A wait for "networkidle"
    # returns at once when the page was idle before the tiny maps began.)
    for _ in range(240):
        if not flying:
            page.wait_for_timeout(500)
            if not flying:
                break
        page.wait_for_timeout(500)
    assert not flying, [r.url for r in flying]
    page.reload()
    toggle = right.get_by_test_id("look-expand")
    expect(toggle).to_have_attribute("aria-expanded", "true", timeout=30000)
    right.get_by_test_id("look-less").click()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    expect(right.get_by_test_id("cmp-sum")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_story_opens_moves_and_closes(browser, base_url):
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    run = run_of(base_url, ["adu"], drivers=True)
    total = len(run["explanation"]["slides"])
    assert total >= 3
    button = page.get_by_test_id("present-button")
    button.click()
    right = page.locator('[data-zone="right"]')
    story = right.get_by_test_id("story")
    expect(story).to_be_visible()
    # It plays inside the right panel, in place of the results; the map stays in view.
    expect(right.locator(".pv-card")).to_have_count(0)
    sb = story.bounding_box()
    rb = right.bounding_box()
    assert rb["x"] - 1 <= sb["x"] and sb["x"] + sb["width"] <= rb["x"] + rb["width"] + 1, (sb, rb)
    expect(page.locator(".map-canvas canvas")).to_be_visible()
    count = story.get_by_test_id("story-count")
    expect(count).to_have_text(f"Page 1 of {total}", timeout=60000)
    expect(story.locator(".story-bar")).to_have_count(total)
    # The page is the engine's own slide: its title and big range.
    first = run["explanation"]["slides"][0]
    expect(story.locator(".slide-title")).to_have_text(first["title"]["text"])
    shoot(page, "story-page-1")
    page.keyboard.press("ArrowRight")
    expect(count).to_have_text(f"Page 2 of {total}")
    page.keyboard.press("Space")
    expect(count).to_have_text(f"Page 3 of {total}")
    shoot(page, "story-page-3")
    page.keyboard.press("ArrowLeft")
    expect(count).to_have_text(f"Page 2 of {total}")
    # One page counter: the slide's own footer counter is not drawn; one footer line is
    # pinned under the page.
    expect(story.locator(".slide-foot")).to_have_count(0)
    foot = story.get_by_test_id("story-foot")
    expect(foot).to_be_visible()
    assert foot.evaluate("el => el.getBoundingClientRect().height") <= 24
    # The page never scrolls: it fits above the pinned foot, its title at the top and its
    # sources at the bottom, and nothing in it runs into the next row.
    pg = story.locator(".story-page")
    assert pg.evaluate("el => el.scrollHeight <= el.clientHeight + 1"), "the page scrolls"
    assert pg.evaluate("el => getComputedStyle(el).overflowY") == "hidden"
    split = story.locator(".slide-split")
    assert split.evaluate("el => el.scrollHeight <= el.clientHeight + 1"), "the page overflows"
    title = story.locator(".slide-title").bounding_box()
    assert title["y"] < pg.bounding_box()["y"] + 80, (title, pg.bounding_box())
    last = story.locator(".story-face > .slide > *").last.bounding_box()
    fb = foot.bounding_box()
    assert last["y"] + last["height"] <= fb["y"] + 1, (last, fb)
    # Rows the page let go to fit (`.is-out`: kept for screen readers only, with a "+ N more"
    # line) are not on screen; the rows on screen never run into each other.
    rows = story.locator(".slide-chart-row:not(.is-out)").evaluate_all(
        "els => els.map((e) => { const r = e.getBoundingClientRect(); return [r.top, r.bottom]; })"
    )
    for (_, b0), (t1, _) in itertools.pairwise(rows):
        assert b0 <= t1 + 0.5, rows
    sources = story.locator(".slide-sources")
    if sources.count() and rows:
        assert rows[-1][1] <= sources.bounding_box()["y"] + 0.5, (rows, sources.bounding_box())
    # A click on the right half goes on, on the left half goes back.
    box = story.locator(".story-page").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.85, box["y"] + box["height"] / 2)
    expect(count).to_have_text(f"Page 3 of {total}")
    page.mouse.click(box["x"] + box["width"] * 0.1, box["y"] + box["height"] / 2)
    expect(count).to_have_text(f"Page 2 of {total}")
    # It never moves on by itself.
    page.wait_for_timeout(2500)
    expect(count).to_have_text(f"Page 2 of {total}")
    for _ in range(total):
        page.keyboard.press("ArrowRight")
    expect(count).to_have_text(f"Page {total} of {total}")
    end = story.get_by_test_id("story-end")
    expect(end.get_by_role("link", name="Open the full slides")).to_have_attribute(
        "href", re.compile(r"^#/slides\?")
    )
    expect(end.get_by_role("button", name="Download the brief")).to_be_visible()
    shoot(page, "story-last-page")
    page.keyboard.press("Escape")
    expect(story).to_have_count(0)
    expect(right.locator(".pv-card").first).to_be_visible()
    expect(button).to_be_focused()
    assert watch.problems == []
    context.close()


def test_phone_layout_sheet_and_story(browser, base_url):
    context, page, watch = open_page(
        browser, base_url, SCREENS["state"], viewport=PHONE, is_mobile=True, has_touch=True
    )
    expect(page.locator(".pv-card").first).to_be_visible(timeout=60000)
    no_sideways_scroll(page, PHONE["width"])
    handle = page.locator(".sheet-handle")
    expect(handle).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_test_id("panel-expand")).to_have_count(0)
    handle.click()
    expect(handle).to_have_attribute("aria-expanded", "true")
    no_sideways_scroll(page, PHONE["width"])
    handle.click()
    expect(handle).to_have_attribute("aria-expanded", "false")
    # The Map section is in the sheet with the other controls.
    expect(page.locator(".hud-sheet .map-section")).to_be_attached()
    page.get_by_test_id("present-button").click()
    card = page.locator('[data-zone="right"] .story-card')
    expect(page.get_by_test_id("story-count")).to_have_text(
        re.compile(r"^Page 1 of \d+$"), timeout=60000
    )
    # The story is a full-height sheet: the whole width, from under the bar to the bottom,
    # with Back and Next on screen, and readable text (15 px or more).
    expect(handle).to_have_attribute("aria-expanded", "true")
    box = card.evaluate("el => ({w: el.offsetWidth, h: el.offsetHeight})")
    assert box["w"] >= PHONE["width"] - 2 and box["h"] >= PHONE["height"] - 120, box
    for b in ("story-back", "story-next"):
        bb = page.get_by_test_id(b).bounding_box()
        assert bb["y"] + bb["height"] <= PHONE["height"] and bb["height"] >= 43.5, (b, bb)
    sizes = page.locator(".story .slide-text, .story .slide-stat-label").evaluate_all(
        "els => els.map((e) => parseFloat(getComputedStyle(e).fontSize))"
    )
    assert sizes and min(sizes) >= 15, sizes
    page.get_by_test_id("story-next").click()
    expect(page.get_by_test_id("story-count")).to_have_text(re.compile(r"^Page 2 of"))
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "phone-story")
    page.get_by_role("button", name="Close the story").click()
    expect(page.get_by_test_id("story")).to_have_count(0)
    shoot(page, "phone-layout-preview")
    assert watch.problems == []
    context.close()


def test_preview_numbers_are_the_engine_text(browser, base_url):
    """The State results print the engine's own text for the same scenario."""
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    run = run_of(base_url, ["adu"])
    nums = {x["key"]: x["shown"] for x in run["explanation"]["headline"]["numbers"]}
    lead = page.get_by_test_id("pv-lead")
    expect(lead.locator(".pv-value")).to_have_text(
        f"{nums['added']['p10']} to {nums['added']['p90']}"
    )
    expect(lead.get_by_test_id("headline-middle")).to_have_text(f"middle {nums['added']['p50']}")
    # The facts under it: the change from the baseline (middle) and the years.
    facts = page.get_by_test_id("pv-facts")
    expect(facts).to_contain_text(nums["pct_change"]["p50"])
    expect(facts).to_contain_text(run["explanation"]["span"])
    # Why: the verdict and its reason, as a bullet.
    verdict = run["explanation"]["verdicts"]["adu"]
    expect(page.get_by_test_id("pv-why")).to_contain_text(verdict["word"])
    expect(page.get_by_test_id("pv-why")).to_contain_text(verdict["why"]["text"])
    # The top counties: the map reply's first ranking, all in view, with their values.
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    ranked = reply["rankings"][0]["rows"]
    rows = page.get_by_test_id("pv-top-counties").locator(".pv-rank-row")
    expect(rows).to_have_count(min(5, len(ranked)))
    first = rows.first
    expect(first).to_be_visible()
    expect(first).to_contain_text(ranked[0]["name"])
    expect(first).to_contain_text(ranked[0]["value"]["shown"]["p50"])
    expect(first).to_contain_text(
        f"likely {ranked[0]['value']['shown']['p10']} to {ranked[0]['value']['shown']['p90']}"
    )
    assert watch.problems == []
    context.close()


def test_methods_page_is_a_plain_document(browser, base_url):
    """Methods & GitHub: a plain page, edge to edge: what we do on top, the full detail below.

    No map, no panels, no run strip or steps bar; the title, one line and a "View the code on
    GitHub" button; four short parts (Data we use, Methods, Baseline, Model and techniques),
    each a few bullets and one link to its document on GitHub. Then the full detail: a pill row
    of contents and cards in 3 / 2 / 1 columns with their detail behind closed "Details" folds;
    a pill opens its part.
    """
    for viewport, cols in ((DESKTOP, 3), ({"width": 900, "height": 1000}, 2), (PHONE, 1)):
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}#/method?v=1&s=TL")
        doc = page.get_by_test_id("method-page")
        expect(doc).to_be_visible(timeout=30000)
        expect(page.locator(".hud, .map-canvas, .dock")).to_have_count(0)
        expect(page.get_by_test_id("spine-strip")).to_have_count(0)
        expect(doc.locator("h1")).to_have_text("Methods & GitHub")
        gh = doc.get_by_test_id("code-card").get_by_role(
            "link", name=re.compile("View the code on GitHub")
        )
        expect(gh).to_have_attribute("href", "https://github.com/yezhanggg/VisionHousing")
        expect(gh).to_have_attribute("target", "_blank")
        # What we do, in four short parts, each with one link to its full document.
        about = doc.get_by_test_id("mp-about")
        expect(about.locator("h2")).to_have_text(
            ["Data we use", "Methods", "Baseline", "Model and techniques"]
        )
        for card in about.locator(".mp-about-card").all():
            assert 3 <= card.locator("li").count() <= 6
            expect(card.get_by_test_id("mp-doc")).to_have_count(1)
        docs = about.get_by_test_id("mp-doc")
        expect(docs.first).to_have_attribute("href", re.compile(r"/DATA_PROVENANCE\.md$"))
        expect(docs.nth(1)).to_have_attribute("href", re.compile(r"MODEL_AND_ASSUMPTIONS\.md$"))
        expect(docs.first).to_have_attribute("target", "_blank")
        # Body text of at least 14 px.
        size = about.locator("li").first.evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
        assert size >= 14, size
        # The full detail starts with how the numbers are made.
        first = doc.locator(".mp-grid > *").first
        expect(first).to_have_attribute("id", "method-brief")
        for part in ("validation", "provenance", "report-card", "ledger", "glossary", "downloads"):
            expect(doc.locator(f"#{part}")).to_be_attached(timeout=30000)
        # Edge to edge with the tool's gutter (16 px on a phone, 40 px on a wide screen).
        box = doc.locator(".mp-grid").bounding_box()
        gutter = 40 if viewport["width"] >= 1280 else 24 if viewport["width"] >= 768 else 16
        assert abs(box["x"] - gutter) <= 1, (box, gutter)
        assert abs(viewport["width"] - (box["x"] + box["width"]) - gutter) <= 1, (box, gutter)
        # The grid's columns.
        n = doc.locator(".mp-grid").evaluate(
            "el => getComputedStyle(el).gridTemplateColumns.split(' ').length"
        )
        assert n == cols, (viewport, n)
        # Short cards: one line; the few bullets (at most three) and the detail folded away.
        for card in doc.locator(".mp-card[data-part]").all():
            assert card.locator(".mp-points li").count() <= 3
            assert card.locator(".mp-points").count() == card.locator(".mp-more .mp-points").count()
            expect(card.locator(".mp-points")).to_be_hidden()
        folds = doc.locator("details.mp-more")
        assert folds.count() >= 13
        assert doc.locator("details.mp-more[open]").count() == 0
        expect(doc.locator("#report-card tbody tr").first).to_be_hidden()
        # The contents are a row of pills; a pill opens its part and scrolls to it.
        toc = doc.locator(".mp-toc")
        toc.get_by_role("button", name="Data report card").click()
        expect(doc.locator("#report-card tbody tr").first).to_be_visible(timeout=30000)
        toc.get_by_role("button", name="Glossary").click()
        page.wait_for_function(
            "() => document.getElementById('glossary').getBoundingClientRect().top < 400",
            timeout=10000,
        )
        # An open card spans the whole row.
        wide = doc.locator("#mp-glossary").bounding_box()
        assert abs(wide["width"] - box["width"]) <= 1, (wide, box)
        no_sideways_scroll(page, viewport["width"])
        # "Open all details" opens every fold (and closes them again).
        page.evaluate("window.scrollTo(0, 0)")
        toc.get_by_test_id("mp-open-all").click()
        assert doc.locator("details.mp-more:not([open])").count() == 0
        no_sideways_scroll(page, viewport["width"])
        toc.get_by_test_id("mp-open-all").click()
        assert doc.locator("details.mp-more[open]").count() == 0
        page.evaluate("window.scrollTo(0, 0)")
        shoot(page, f"methods-page-{viewport['width']}")
        assert watch.problems == []
        context.close()


def boxes_meet(a: dict, b: dict) -> bool:
    return not (
        a["x"] + a["width"] <= b["x"]
        or b["x"] + b["width"] <= a["x"]
        or a["y"] + a["height"] <= b["y"]
        or b["y"] + b["height"] <= a["y"]
    )


def test_expanded_panels_keep_the_bar_row(browser, base_url):
    """Expanded: both panels still start at 16 px, and the bar covers no word of a header."""
    for name in ("state", "reform", "compare", "county"):
        context, page, watch = open_page(browser, base_url, SCREENS[name], wide=True)
        settle_screen(page, name)
        page.wait_for_timeout(800)
        bar = page.locator(".site-pill").bounding_box()
        for side in ("left", "right"):
            dock = page.locator(f'[data-zone="{side}"]').bounding_box()
            assert abs(dock["y"] - 16) <= 1, (name, side, dock)
            assert abs(dock["y"] - bar["y"]) <= 1, (name, side, dock, bar)
        words = page.locator(
            '[data-zone="right"] .dock-head :is(.dock-icon, .dock-title, .dock-sub, .btn)'
        ).all()
        assert words
        for w in words:
            assert not boxes_meet(w.bounding_box(), bar), (name, w.bounding_box(), bar)
        assert watch.problems == [], (name, watch.problems)
        context.close()


def test_county_detail_keeps_the_picked_place(browser, base_url):
    """With a county open on the Answer, its detail opening in place does not move the county.

    The county has no Expand: its detail is there at once, and its "More detail" fold opens in
    place. The county stays in the middle of the map's free area; the panel keeps its width.
    """
    context, page, watch = open_page(browser, base_url, SCREENS["county"], wide=False)
    settle_screen(page, "county")

    def county_x() -> float:
        page.wait_for_function(
            "() => (JSON.parse(document.querySelector('.map-canvas').dataset.countyPoints"
            " || '{}'))['99001']"
        )
        return page.locator(".map-canvas").evaluate(
            "el => JSON.parse(el.dataset.countyPoints)['99001'][0]"
        )

    page.wait_for_timeout(1500)
    before = county_x()
    section = page.get_by_test_id("county-answer")
    expect(section.get_by_test_id("look-expand")).to_have_count(0)
    width = page.locator('[data-zone="right"]').bounding_box()["width"]
    section.get_by_test_id("place-detail").locator("summary").first.click()
    page.wait_for_timeout(2000)
    assert abs(page.locator('[data-zone="right"]').bounding_box()["width"] - width) <= 1
    left = page.locator('[data-zone="left"]').bounding_box()
    right = page.locator('[data-zone="right"]').bounding_box()
    x = county_x()
    assert abs(x - before) <= 2, (x, before)
    assert left["x"] + left["width"] < x < right["x"], (x, left, right)
    # Middle of the free area, give or take a little.
    mid = (left["x"] + left["width"] + right["x"]) / 2
    assert abs(x - mid) <= 40, (x, mid)
    shoot(page, "place-detail-refit")
    assert watch.problems == []
    context.close()


def test_phone_sheet_reads_like_the_wide_panel(browser, base_url):
    """On a phone the sheet opens on the results.

    Order: one row, "Results" and the "<State> · <reforms>  Change" button (the controls
    folded behind it), then the results with their tabs (the reform's short name and Why,
    while a reform is on) and, at the end of that row, Story, Compare (its icon) and Share and
    export; one row of tabs on the page (none with no reform on); "Change" opens the controls.
    """
    for name in ("state", "reform", "compare", "county"):
        context, page, watch = open_page(
            browser, base_url, SCREENS[name], viewport=PHONE, is_mobile=True, has_touch=True
        )
        row = page.get_by_test_id("tabs-row")
        expect(row).to_be_attached(timeout=30000)
        if name == "county":
            expect(page.locator(".result-tabs")).to_have_count(0)
            expect(row.get_by_test_id("compare-button")).to_have_count(0)
        else:
            nav = page.locator(".hud-sheet .result-tabs")
            expect(nav.locator(".result-tab")).to_have_text(["ADUs", "Why"])
            expect(page.locator(".result-tabs")).to_have_count(1)
            cmp = row.get_by_test_id("compare-button")
            expect(cmp).to_have_attribute("title", re.compile("Compare"))
            # Measure after the sheet's entrance (it grows from 98 %): a loaded machine is
            # still running it when the row appears.
            shell.settle(page)
            box = cmp.bounding_box()
            assert box and box["height"] >= 44 and box["width"] >= 44, (name, box)
        # The Results title shares the Change line's row; Story and Share sit at the tabs' end.
        change = page.get_by_test_id("phone-change")
        expect(page.get_by_test_id("phone-head").locator(".ph-title")).to_have_text("Results")
        expect(row.get_by_test_id("present-button")).to_be_attached()
        expect(row.get_by_test_id("share-menu-button")).to_be_attached()
        expect(page.locator('[data-zone="right"] > .dock-head .dock-actions')).to_have_count(0)
        # The controls are folded behind the Change line; it opens them (the reforms first).
        expect(change).to_have_attribute("aria-expanded", "false")
        expect(page.locator('.hud-sheet [data-testid="ctl-reforms"]')).to_be_hidden()
        change.click()
        expect(change).to_have_attribute("aria-expanded", "true")
        expect(page.locator('.hud-sheet [data-testid="ctl-reforms"]')).to_be_visible()
        left = page.locator('[data-zone="left"]').bounding_box()
        right = page.locator('[data-zone="right"]').bounding_box()
        if left and right:
            assert left["y"] < right["y"], (name, left, right)
        no_sideways_scroll(page, PHONE["width"])
        assert watch.problems == [], (name, watch.problems)
        context.close()


FONTS_JS = """async (head) => {
  await document.fonts.ready;
  const faces = [...document.fonts];
  const loaded = (fam) => faces.some(
    (f) => f.family.replace(/"/g, '') === fam && f.status === 'loaded');
  const first = (sel) => { const el = document.querySelector(sel);
    return el ? getComputedStyle(el).fontFamily.split(',')[0].replace(/"/g, '').trim() : ''; };
  return { sans: loaded('DM Sans'),
           others: [...new Set(faces.map((f) => f.family.replace(/"/g, '')))]
             .filter((f) => !f.startsWith('DM Sans')),
           body: first('body'), head: first(head) };
}"""

# Each page's title: the home, tool and Methods titles are all in the one face (every
# word in the tool shares one font).
FONT_HEADS = {
    "#/": ".intro-title",
    "tool": ".dock-title",
    "#/method?v=1&s=TL": ".mp-title",
}


def test_fonts_load_on_every_page(browser, base_url):
    """The one web font loads on Home, Tool and Methods & GitHub; each title is in it."""
    for route in ("#/", SCREENS["state"], "#/method?v=1&s=TL"):
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}{route}")
        expect(page.locator(".site-pill")).to_be_visible(timeout=30000)
        page.wait_for_timeout(1500)
        sel = FONT_HEADS.get(route, FONT_HEADS["tool"])
        got = page.evaluate(FONTS_JS, sel)
        assert got["sans"], (route, got)
        # No second web font is declared at all.
        assert got["others"] == [], (route, got)
        assert got["body"] == "DM Sans", (route, got)
        assert got["head"] == "DM Sans", (route, got)
        # It starts loading with the page (preloaded), so it is ready for the first paint.
        assert page.locator('link[rel="preload"][as="font"]').count() == 1
        assert watch.problems == [], (route, watch.problems)
        context.close()


# Every word drawn on the page: each text node's element, each form control and each SVG text,
# with the first family of its computed font. Hidden parts are skipped (they draw nothing).
FAMILIES_JS = """() => {
  const fam = (el) => getComputedStyle(el).fontFamily.split(',')[0].replace(/["']/g, '').trim();
  const shown = (el) => { const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; };
  const out = {};
  const add = (el, what) => { if (!shown(el)) return; const f = fam(el);
    const name = `${el.tagName.toLowerCase()}.${[...el.classList].join('.')}`;
    if ((out[f] ||= []).length < 5) out[f].push(`${name}: ${what}`);
    out[f].n = (out[f].n || 0) + 1; };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const t = n.textContent.trim();
    const el = n.parentElement;
    if (t && el && !el.closest('script, style, noscript')) add(el, t.slice(0, 40));
  }
  document.querySelectorAll('input, select, textarea, button, text')
    .forEach((el) => add(el, '(control)'));
  return Object.fromEntries(Object.entries(out).map(([k, v]) => [k, { n: v.n, eg: [...v] }]));
}"""

# The key screens, with the parts that draw ids, formulas and headings in place: Home,
# Answer, a county, Compare, Why (expanded: steps, evidence, assumption ids), Methods (open
# details: formulas, ids), Slides and the slide text view.
ONE_FONT_ROUTES = (
    "#/",
    SCREENS["state"],
    SCREENS["county"],
    SCREENS["compare"],
    SCREENS["reform"],
    "#/method?v=1&s=TL",
    "#/slides?v=1&s=TL&r=adu",
)


def families_on(page: Page) -> dict:
    page.wait_for_timeout(800)
    return page.evaluate(FAMILIES_JS)


# The colour of each result figure on screen, beside the --figure token's own colour.
FIGURES_JS = """(sels) => {
  const probe = document.createElement('span');
  probe.style.color = 'var(--figure)';
  document.body.append(probe);
  const figure = getComputedStyle(probe).color;
  probe.remove();
  const out = {};
  for (const sel of sels) {
    const els = [...document.querySelectorAll(sel)].filter((e) => e.getClientRects().length);
    out[sel] = els.map((e) => getComputedStyle(e).color);
  }
  return { figure, out };
}"""

# Result figures (drawn in the tool's purple): each must be drawn in
# the figure colour; the ones marked False must be on screen there.
FIGURE_PARTS = {
    SCREENS["state"]: {
        "[data-testid=pv-lead] .lead-number": True,
        "[data-testid=headline-middle] .tick": True,
        '.pv-fact:is([data-fact="change"], [data-fact="baseline"]) .pv-fact-value': True,
        ".al-chance dd": False,
        ".year-value": False,
    },
    SCREENS["compare"]: {".num-btn": True},
    # A county with no reform on: its likely range (a number button) and its middle.
    SCREENS["county"]: {
        "[data-testid=place-result-range] .num-btn": True,
        "[data-testid=place-result-value] .fig": True,
    },
    SCREENS["reform"]: {".num-btn": True, "[data-testid=why-middle] .num-btn": False},
    "#/slides?v=1&s=TL&r=adu": {
        ".slide-frame:not(.is-off) .slide-big-value": True,
        ".slide-frame:not(.is-off) .slide-mid .fig": True,
        ".slide-frame:not(.is-off) .slide-chart-value": True,
    },
}


def test_result_numbers_share_the_figure_colour(browser, base_url):
    """Every result figure (ranges, middles, number buttons, slide numbers) is in --figure.

    The years counted stay in the text colour.
    """
    for route, parts in FIGURE_PARTS.items():
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}{route}")
        if route.startswith("#/slides"):
            expect(page.locator(".slide-frame:not(.is-off) .slide-big-value")).to_be_visible(
                timeout=60000
            )
        else:
            shell.wait_results(page)
            if route == SCREENS["county"]:
                expect(page.get_by_test_id("place-result-value")).to_be_visible(timeout=60000)
        got = page.evaluate(FIGURES_JS, list(parts))
        for sel, needed in parts.items():
            colours = got["out"][sel]
            if needed:
                assert colours, (route, sel, "not on screen")
            assert all(c == got["figure"] for c in colours), (route, sel, colours, got["figure"])
        if route == SCREENS["state"]:
            years = page.evaluate(
                """() => [...document.querySelectorAll('.pv-fact[data-fact="span"] .pv-fact-value')]
                  .map((e) => getComputedStyle(e).color)"""
            )
            assert all(c != got["figure"] for c in years), years
        assert watch.problems == [], (route, watch.problems)
        context.close()


def test_every_word_is_in_one_font_family(browser, base_url):
    """Every word on every key screen is in the tool's one family (DM Sans).

    That covers headings, ids, formulas, keys, chart and map labels, controls, the Ask box and
    the printed slides. It fails as soon as any second family (a serif, a monospace, the map
    library's own face) draws a word, and names the parts that use it.
    """
    for route in ONE_FONT_ROUTES:
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}{route}")
        expect(page.locator(".site-pill")).to_be_visible(timeout=30000)
        if route.startswith("#/slides"):
            expect(page.locator(".slide-frame").first).to_be_attached(timeout=60000)
        elif route == "#/":
            expect(page.locator(".intro-title")).to_be_visible(timeout=30000)
        elif route.startswith("#/method"):
            expect(page.locator(".mp-title")).to_be_visible(timeout=30000)
        else:
            shell.wait_results(page)
            if route == SCREENS["reform"]:
                shell.open_expand(page)
        got = families_on(page)
        assert set(got) == {"DM Sans"}, (route, got)
        if route.startswith("#/slides"):
            # The text view, and every slide as printed.
            page.get_by_role("button", name="Read as page").click()
            expect(page.locator(".slides-text-item").first).to_be_visible()
            got = families_on(page)
            assert set(got) == {"DM Sans"}, (route, "read as page", got)
            page.get_by_role("button", name="Read as page").click()
            page.emulate_media(media="print")
            got = families_on(page)
            assert set(got) == {"DM Sans"}, (route, "print", got)
            page.emulate_media(media="screen")
        elif route == SCREENS["state"]:
            # The Ask box, opened: its input, chips and answer words.
            ask = page.get_by_role("button", name=re.compile(r"^Ask about this run"))
            if ask.count():
                ask.first.click()
                page.wait_for_timeout(600)
                got = families_on(page)
                assert set(got) == {"DM Sans"}, (route, "ask", got)
        assert watch.problems == [], (route, watch.problems)
        context.close()
