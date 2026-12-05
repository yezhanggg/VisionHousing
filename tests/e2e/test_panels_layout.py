"""End-to-end: controls on the left, results on the right, the map tools, and the story.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks:
- on State, Reform, Compare and Place, in the right panel's Preview and Expanded
  forms: no text box, list box or slider sits in the right panel, and no result card sits in
  the left panel;
- the "Map" section is in the left panel; its radios change what the map shades (the key
  says so) and its "Show as" row only shows while "Homes added" is on;
- the legend sits at the bottom right of the map's free area, just left of the right panel,
  and the camera row sits directly under it; zoom in and out and 2D / 3D work;
- on a wide screen the panels start at the top menu bar's own top edge and the bar sits
  between them, covering neither;
- Expand widens the right panel and moves the map's free area; Collapse restores both; the
  choice lasts across a reload in the same browser tab;
- "Present" plays the story inside the right panel (the map stays in view): it counts the
  engine's slides, moves forward and back by key and by click, offers the full slides on its
  last page, and Esc brings the results back and gives focus back;
- at 390 px nothing scrolls sideways, Expand pulls the sheet up, and the story plays in the
  pulled-up sheet.

Since the layout review it also checks that:
- the left panel reads, top to bottom: the screen switch, the one county search, the state
  picker and the reform switches, then the "Map" section, folded by default (its title line
  says what the map shows; pressing it opens the list); nothing but the key, the camera row and
  the notes floats over the map, and Place has exactly one search;
- the legend is compact (layer line, one row of classes, "Unknown"); its long sentence and
  the basemap credit open from its small "i";
- in Expanded the panels still start at the bar's top edge (16 px), and the bar covers no word
  of the wide panel's header;
- a picked county stays in the map's free area when the right panel expands (the map fits
  again to the free area);
- a story page scrolls between the pinned top and the pinned foot (one page counter, a
  one-line footer, Back / Next), so no row runs into the next part;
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
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, Watch, api, no_sideways_scroll, run_of, shoot

PREVIEW_PANEL = True
MAP_FOLDED = True
METHOD_FOLDED = True

base_url = shell.base_url
browser = shell.browser

SCREENS = {
    "state": "#/state?v=1&s=TL&r=adu",
    "reform": "#/reform/adu?v=1&s=TL",
    "compare": "#/compare?v=1&s=TL",
    "place": "#/place/99001?v=1&s=TL",
}
CONTROLS = "input:not([type=hidden]), select, textarea, [role=slider]"
RESULTS = (
    ".lead, .pv-card, .headline, .decision, .funnel, .verdicts, .hbars, .rankings, .waterfall,"
    " .place-brief"
)
WIDE_KEY = "visionhousing.panel.wide"


def open_page(browser, base: str, route: str, viewport=DESKTOP, wide=None, **ctx):
    context = browser.new_context(viewport=viewport, **ctx)
    if wide is not None:
        context.add_init_script(f"sessionStorage.setItem('{WIDE_KEY}', '{'1' if wide else '0'}')")
    page = context.new_page()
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
            page.locator('[data-zone="right"] .lead, [data-zone="right"] .pv-card').first
        ).to_be_visible(timeout=60000)
    elif name == "place":
        expect(page.locator("#ctl-own")).not_to_have_text(
            "One place: people, homes, permits and transit", timeout=30000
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
            expect(right).to_have_attribute("data-form", "expanded" if form else "preview")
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
            # The header holds the buttons that act on the results.
            head = right.locator(".dock-head")
            expect(head.get_by_test_id("panel-expand")).to_be_visible()
            expect(head.get_by_test_id("share-menu-button")).to_be_visible()
            if name in ("state", "reform", "compare", "place"):
                expect(head.get_by_test_id("present-button")).to_be_visible()
            if name in ("state", "reform"):
                expect(head.get_by_test_id("county-table-button")).to_be_visible()
            # The screens are the left panel's Show rows; the tour sits in its foot.
            expect(left.locator(".show-nav .show-label")).to_have_text(
                ["The answer", "Compare reforms", "How it works", "One place", "Year by year"]
            )
            expect(left.locator(".ctl-foot .tour-btn")).to_be_attached()
            shoot(page, f"layout-{name}-{'expanded' if form else 'preview'}")
            assert watch.problems == [], (name, form, watch.problems)
            context.close()


def test_left_panel_order_search_first_map_folded(browser, base_url):
    """The same panel on every screen.

    Order: 1 Reforms, 2 State (the chooser, then the search), 3 Show, the screen's own
    settings, then the folded Map section.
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
              return { nav: y('.show-nav'), find: y('input[type=search]'),
                state: y('[data-testid=state-chooser]'),
                switches: y('[data-testid=ctl-reforms] .switch'),
                own: y('[data-testid=ctl-own]'), map: y('.map-section') };
            }"""
        )
        # On One place the search is the place search, in that view's own settings.
        find_at = "own" if name == "place" else "nav"
        assert tops["switches"] < tops["state"] < tops["nav"] < tops["map"], (name, tops)
        assert (
            (tops["find"] < tops["nav"]) if find_at == "nav" else (tops["own"] <= tops["find"])
        ), (
            name,
            tops,
        )
        if tops["own"] is not None:
            assert tops["nav"] < tops["own"] < tops["map"], (name, tops)
        # The Map section is folded: its title line says what the map shows.
        fold = left.get_by_test_id("map-fold")
        expect(fold).not_to_have_attribute("open", "")
        expect(left.locator("input[name=map-layer]").first).to_be_hidden()
        expect(left.locator(".ms-summary-now")).to_contain_text("Homes added")
        assert watch.problems == [], (name, watch.problems)
        context.close()


def test_map_section_is_in_the_left_panel(browser, base_url):
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    section = page.locator('[data-zone="left"] .map-section')
    expect(section).to_be_visible()
    # Folded by default; its title opens it, and it stays open for the browser tab.
    section.locator(".ms-summary").click()
    expect(section.get_by_test_id("map-fold")).to_have_attribute("open", "")
    # Every layer is listed openly (none behind a menu); the floating bar is gone.
    expect(section.locator("input[name=map-layer]")).to_have_count(7)
    expect(page.locator(".map-shows")).to_have_count(0)
    key = page.locator(".map-legend")
    expect(section.get_by_test_id("map-units")).to_be_visible(timeout=30000)
    section.get_by_role("radio", name="Evidence coverage").check()
    expect(key.get_by_test_id("key-layer")).to_have_text("Evidence coverage · by county")
    expect(section.get_by_test_id("map-units")).to_have_count(0)
    expect(section.get_by_test_id("map-now")).to_contain_text("evidence coverage")
    section.get_by_role("radio", name="Homes added").check()
    section.get_by_role("radio", name="Number of homes").check()
    expect(key.get_by_test_id("key-layer")).to_have_text(
        "Homes added · Number of homes · by county"
    )
    # A layer that does not apply here is greyed, with its reason in words.
    law = section.get_by_test_id("law-mode")
    expect(law).to_be_disabled()
    expect(section.locator("#ms-why-law")).to_contain_text("Reform screen")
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
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    right = page.locator('[data-zone="right"]')
    narrow = right.bounding_box()["width"]
    page.wait_for_timeout(600)
    centre = page.locator(".map-canvas").get_attribute("data-center")
    expect(right.locator(".pv-card").first).to_be_visible()
    page.get_by_test_id("panel-expand").click()
    expect(right).to_have_attribute("data-form", "expanded")
    page.wait_for_timeout(1500)
    wide = right.bounding_box()["width"]
    assert wide > narrow + 150, (narrow, wide)
    expect(right.get_by_role("tab", name="Why and limits")).to_be_visible()
    # The map's free area shrank, so the state was fitted again: its middle moved.
    assert page.locator(".map-canvas").get_attribute("data-center") != centre
    assert shell.no_overlaps(page)
    # The choice lasts for this browser tab.
    page.reload()
    expect(right).to_have_attribute("data-form", "expanded", timeout=30000)
    page.get_by_test_id("panel-expand").click()
    expect(right).to_have_attribute("data-form", "preview")
    page.wait_for_timeout(1500)
    assert abs(right.bounding_box()["width"] - narrow) < 4
    assert page.locator(".map-canvas").get_attribute("data-center") == centre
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
    # The page scrolls on its own above the pinned foot: scrolled to its end, its last row
    # ends above the foot and nothing in it runs into the next row.
    pg = story.locator(".story-page")
    pg.evaluate("el => { el.scrollTop = el.scrollHeight; }")
    page.wait_for_timeout(200)
    last = story.locator(".story-face > .slide > *").last.bounding_box()
    fb = foot.bounding_box()
    assert last["y"] + last["height"] <= fb["y"] + 1, (last, fb)
    rows = story.locator(".slide-chart-row").evaluate_all(
        "els => els.map((e) => { const r = e.getBoundingClientRect(); return [r.top, r.bottom]; })"
    )
    for (_, b0), (t1, _) in itertools.pairwise(rows):
        assert b0 <= t1 + 0.5, rows
    sources = story.locator(".slide-sources")
    if sources.count() and rows:
        assert rows[-1][1] <= sources.bounding_box()["y"] + 0.5, (rows, sources.bounding_box())
    pg.evaluate("el => { el.scrollTop = 0; }")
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
    # In the wide panel the story uses the wide panel.
    page.get_by_test_id("panel-expand").click()
    button.click()
    wide = right.get_by_test_id("story")
    expect(wide).to_be_visible()
    page.wait_for_timeout(600)
    assert wide.bounding_box()["width"] > sb["width"] + 150
    shoot(page, "story-expanded")
    page.keyboard.press("Escape")
    expect(wide).to_have_count(0)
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
    page.get_by_test_id("panel-expand").click()
    expect(handle).to_have_attribute("aria-expanded", "true")
    expect(page.locator('[data-zone="right"]')).to_have_attribute("data-form", "expanded")
    no_sideways_scroll(page, PHONE["width"])
    page.get_by_test_id("panel-expand").click()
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
    """The Preview cards print the engine's own text for the same scenario."""
    context, page, watch = open_page(browser, base_url, SCREENS["state"])
    settle_screen(page, "state")
    run = run_of(base_url, ["adu"])
    nums = {x["key"]: x["shown"] for x in run["explanation"]["headline"]["numbers"]}
    lead = page.get_by_test_id("pv-lead")
    expect(lead.locator(".pv-value")).to_have_text(
        f"{nums['added']['p10']} to {nums['added']['p90']}"
    )
    change = page.get_by_test_id("pv-change")
    expect(change.locator(".pv-value")).to_have_text(
        f"{nums['pct_change']['p10']} to {nums['pct_change']['p90']}"
    )
    expect(page.get_by_test_id("pv-why")).to_contain_text(
        run["explanation"]["headline"]["sentence"]["text"]
    )
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    top = max(reply["counties"], key=lambda c: c["added"]["p50"])
    first = page.get_by_test_id("pv-top-counties").locator(".pv-row").first
    expect(first).to_contain_text(top["name"])
    expect(first).to_contain_text(
        f"{top['added']['shown']['p10']} to {top['added']['shown']['p90']}"
    )
    assert watch.problems == []
    context.close()


def test_methods_page_is_a_plain_document(browser, base_url):
    """Methods & GitHub: a plain page, edge to edge, with short cards in a grid.

    No map, no panels; a pill row of contents, the GitHub card first, cards in 3 / 2 / 1
    columns with their detail behind closed "Details" folds; a pill opens its part.
    """
    for viewport, cols in ((DESKTOP, 3), ({"width": 900, "height": 1000}, 2), (PHONE, 1)):
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}#/method?v=1&s=TL")
        doc = page.get_by_test_id("method-page")
        expect(doc).to_be_visible(timeout=30000)
        expect(page.locator(".hud, .map-canvas, .dock")).to_have_count(0)
        expect(doc.locator("h1")).to_have_text("Methods & GitHub")
        gh = doc.get_by_test_id("code-card").get_by_role(
            "link", name=re.compile("Open the repository")
        )
        expect(gh).to_have_attribute("href", "https://github.com/yezhanggg/VisionHousing")
        expect(gh).to_have_attribute("target", "_blank")
        docs = doc.get_by_test_id("mp-docs").get_by_role("link")
        expect(docs.first).to_have_attribute("href", re.compile(r"MODEL_AND_ASSUMPTIONS\.md$"))
        # The GitHub card is the first card of the grid.
        first = doc.locator(".mp-grid > *").first
        expect(first).to_have_attribute("data-testid", "code-card")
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
        # Short cards: one line, at most three bullets, the detail folded away.
        for card in doc.locator(".mp-card[data-part]").all():
            assert card.locator(".mp-points li").count() <= 3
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
    for name in ("state", "reform", "compare", "place"):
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


def test_expand_refits_the_picked_place(browser, base_url):
    """On Place, the picked county stays in the map's free area when the panel expands."""
    context, page, watch = open_page(browser, base_url, SCREENS["place"], wide=False)
    settle_screen(page, "place")

    def county_x() -> float:
        page.wait_for_function(
            "() => (JSON.parse(document.querySelector('.map-canvas').dataset.countyPoints"
            " || '{}'))['99001']"
        )
        return page.locator(".map-canvas").evaluate(
            "el => JSON.parse(el.dataset.countyPoints)['99001'][0]"
        )

    page.wait_for_timeout(1500)
    page.get_by_test_id("panel-expand").click()
    expect(page.locator('[data-zone="right"]')).to_have_attribute("data-form", "expanded")
    page.wait_for_timeout(2000)
    left = page.locator('[data-zone="left"]').bounding_box()
    right = page.locator('[data-zone="right"]').bounding_box()
    x = county_x()
    assert left["x"] + left["width"] < x < right["x"], (x, left, right)
    # Middle of the free area, give or take a little.
    mid = (left["x"] + left["width"] + right["x"]) / 2
    assert abs(x - mid) <= 40, (x, mid)
    shoot(page, "place-expanded-refit")
    assert watch.problems == []
    context.close()


def test_phone_sheet_reads_like_the_wide_panel(browser, base_url):
    """On a phone the sheet holds the same panel, in the same order.

    Order: 1 Reforms, 2 State, 3 Show, above the results, with one Show nav on the page.
    """
    for name in ("state", "reform", "compare", "place"):
        context, page, watch = open_page(
            browser, base_url, SCREENS[name], viewport=PHONE, is_mobile=True, has_touch=True
        )
        nav = page.locator(".hud-sheet .show-nav")
        expect(nav).to_be_attached(timeout=30000)
        expect(nav.locator(".show-label")).to_have_text(
            ["The answer", "Compare reforms", "How it works", "One place", "Year by year"]
        )
        expect(page.locator(".show-nav")).to_have_count(1)
        # The reforms are the first thing in the sheet; the controls come before the results.
        reforms = page.locator('.hud-sheet [data-testid="ctl-reforms"]').bounding_box()
        assert reforms and reforms["y"] < PHONE["height"], (name, reforms)
        left = page.locator('[data-zone="left"]').bounding_box()
        right = page.locator('[data-zone="right"]').bounding_box()
        if left and right:
            assert left["y"] < right["y"], (name, left, right)
        no_sideways_scroll(page, PHONE["width"])
        assert watch.problems == [], (name, watch.problems)
        context.close()


FONTS_JS = """async () => {
  await document.fonts.ready;
  const faces = [...document.fonts];
  const loaded = (fam) => faces.some(
    (f) => f.family.replace(/"/g, '') === fam && f.status === 'loaded');
  const first = (sel) => { const el = document.querySelector(sel);
    return el ? getComputedStyle(el).fontFamily.split(',')[0].replace(/"/g, '').trim() : ''; };
  return { sans: loaded('DM Sans'), serif: loaded('Newsreader'),
           body: first('body'), head: first('.intro-title, .dock-title, .mp-title') };
}"""


def test_fonts_load_on_every_page(browser, base_url):
    """The same two web fonts are loaded and used on Home, Tool and Methods & GitHub."""
    for route in ("#/", SCREENS["state"], "#/method?v=1&s=TL"):
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}{route}")
        expect(page.locator(".site-pill")).to_be_visible(timeout=30000)
        page.wait_for_timeout(1500)
        got = page.evaluate(FONTS_JS)
        assert got["sans"] and got["serif"], (route, got)
        assert got["body"] == "DM Sans", (route, got)
        assert got["head"] == "Newsreader", (route, got)
        # Both start loading with the page (preloaded), so they are ready for the first paint.
        assert page.locator('link[rel="preload"][as="font"]').count() == 2
        assert watch.problems == [], (route, watch.problems)
        context.close()
