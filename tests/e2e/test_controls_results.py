"""End-to-end: "Controls" on the left, "Results" on the right (ui/dock.js, ui/controls.js).

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- the two panels' titles are "Controls" and "Results", in one type style, words only (no icon
  beside an open panel's title);
- the map's hover circle shows the place's name, one number and one plain line saying what it
  is (current law with no reform on, the homes the reform adds with one on, the step at a
  funnel stage), all its text 14 px or more, and no other lines;
- an address that names no scenario opens with the results empty (one line, no numbers, no
  loading marks, no header buttons) until the reader picks something on the left; a press on
  the state already in view opens them; a link that names a scenario opens its results at once;
- the right panel's left edge is a separator the reader can drag or move with the keys: it
  says its width, stays within its limits, keeps the map's free area at 360 px or more, keeps
  its width on the State screen (which has one form: no Expand button), lasts for the browser
  tab and resets on a double-click;
- the assumptions in the left panel open short (the run's top drivers, each a name and a
  low-central-high range), with every assumption one "All assumptions (n)" fold away, grouped
  (drawn across a range, fixed values), one row each, at a readable size, nothing cut off;
- the legend folds into a chip and back (kept for the tab), with the focus following;
- on the tool the top bar is tucked into a dash and opens on pointing or keyboard focus; on the
  home page it stays open.

This module checks the Preview default, so it opts out of the shared "open Expanded" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch, api

PREVIEW_PANEL = True

base_url = shell.base_url
browser = shell.browser

RIGHT = '[data-zone="right"]'
LEFT = '[data-zone="left"]'
WAIT = "Pick a state on the left to see results"


def test_titles_are_controls_and_results_in_one_style(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    expect(page.locator("#dock-left-title")).to_have_text("Controls", timeout=30000)
    expect(page.locator("#dock-right-title")).to_have_text("Results")
    styles = page.evaluate(
        """() => ['#dock-left-title', '#dock-right-title'].map((s) => {
          const c = getComputedStyle(document.querySelector(s));
          return [c.fontFamily, c.fontSize, c.fontWeight, c.letterSpacing, c.color]; })"""
    )
    assert styles[0] == styles[1], styles
    # Words only: no icon beside the title of an open panel.
    expect(page.locator(".dock:not(.is-min) > .dock-head .dock-icon")).to_have_count(0)
    assert watch.problems == []
    context.close()


# The engine's text split as ui/hover-ring.js `splitNum` does ("2,030 units" -> "2,030").
NUM = re.compile(r"^([\u2212+-]?\d[\d,]*(?:\.\d+)?%?)(?:\s+.*)?$")
# A span of years as the circle writes it ("2027-2031" with an en dash).
YEARS = r"\d{4}\u2013\d{4}"
CIRCLE_JS = """(el) => ({
  name: el.querySelector('.map-hover-name')?.textContent.trim(),
  big: el.querySelector('.hr-big')?.getAttribute('aria-label')
    || el.querySelector('.hr-big')?.textContent.trim(),
  line: el.querySelector('.hr-line')?.textContent.trim(),
  extra: el.querySelectorAll(
    '.map-hover-value, .map-hover-class, .hr-unit, .hr-cap, .hr-stages').length,
  smallest: Math.min(...[...el.querySelectorAll('.hr-in *')]
    .filter((n) => [...n.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim()))
    .map((n) => parseFloat(getComputedStyle(n).fontSize))),
  width: el.getBoundingClientRect().width })"""


def circle_on_first_county(page):
    """Step to the first county with the map's keys; the hover circle's parts."""
    page.wait_for_function(
        """() => Object.keys(JSON.parse(
            document.querySelector('.map-canvas').dataset.countyPoints || '{}')).length > 0""",
        timeout=30000,
    )
    page.locator(".map-canvas canvas").focus()
    page.keyboard.press("ArrowRight")
    card = page.locator(".map-hover.is-on").first
    expect(card).to_be_visible()
    expect(card.locator(".hr-line")).to_be_visible()
    return card.evaluate(CIRCLE_JS)


def test_hover_circle_shows_one_number_and_one_plain_line(browser, base_url):
    # No reform on: the homes expected under current law, the first county by baseline.
    reply = api(base_url, "states/TL/map?s=TL")
    top = max(reply["counties"], key=lambda c: (c.get("baseline") or {}).get("p50") or -1)
    context, page, watch = shell.open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL", reduced_motion="reduce"
    )
    got = circle_on_first_county(page)
    assert got["name"] == top["name"], got
    assert got["big"] == NUM.match(top["baseline"]["shown"]["p50"]).group(1), got
    assert re.fullmatch(rf"homes expected( in {YEARS})? under current law", got["line"]), got
    assert got["extra"] == 0 and got["smallest"] >= 14 and got["width"] >= 240, got
    shell.shoot(page, "hover-circle-no-reform")
    context.close()
    # One reform on: the homes it adds there.
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    top = max(reply["counties"], key=lambda c: c["added"]["p50"])
    context, page, watch = shell.open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu", reduced_motion="reduce"
    )
    got = circle_on_first_county(page)
    assert got["name"] == top["name"], got
    assert got["big"] == NUM.match(top["added"]["shown"]["p50"]).group(1), got
    assert re.fullmatch(rf"homes added by this reform( in {YEARS})?", got["line"]), got
    assert got["extra"] == 0 and got["smallest"] >= 14, got
    shell.shoot(page, "hover-circle-adu")
    assert watch.problems == []
    context.close()
    # A funnel stage on the map: the place's value at that stage and which step it is.
    steps = api(base_url, "states/TL/tract-funnel?s=TL&r=adu")["funnel"]["adu"]["steps"]
    context, page, watch = shell.open_route(
        browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu", reduced_motion="reduce"
    )
    tabs = page.locator(f"{LEFT} .map-funnel").get_by_role("tab")
    expect(tabs.nth(2)).to_be_visible(timeout=30000)
    tabs.nth(2).click()
    got = circle_on_first_county(page)
    assert got["line"].endswith(f"(step 2 of {len(steps)})"), got
    assert got["extra"] == 0 and got["smallest"] >= 14, got
    assert watch.problems == []
    context.close()


def test_results_wait_until_the_reader_picks(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    # The bare address opens the default state (Pennsylvania); this server has no pack for it,
    # so the tool opens Testland instead (as in test_first_run). Its first requests for the
    # missing state answer 404: recorded here, and the only problems allowed.
    missing: list[str] = []
    page.on(
        "response",
        lambda r: r.status == 404 and missing.append(f"{r.url} {r.request.post_data or ''}"),
    )
    page.goto(f"{base_url}#/state")
    wait = page.get_by_test_id("results-wait")
    expect(wait).to_have_text(WAIT, timeout=30000)
    right = page.locator(RIGHT)
    # No numbers, no loading marks, no header buttons while it waits.
    assert not any(ch.isdigit() for ch in right.inner_text()), right.inner_text()
    expect(right.locator(".status-line, .skeleton, .load-bar.is-on, .dock-actions")).to_have_count(
        0
    )
    # A press on the state already in view is a pick: the results open.
    page.locator(f'{LEFT} .sc-row[aria-selected="true"]').click()
    expect(wait).to_have_count(0)
    expect(right.locator(".pv")).to_be_visible(timeout=30000)
    expect(right.locator(".dock-actions")).to_be_visible()
    expect(page).to_have_url(re.compile(r"s=TL"))
    for hit in missing:
        assert "/api/v1/states/PA/" in hit or ("/api/v1/run" in hit and '"PA"' in hit), hit
    lines = [p for p in watch.problems if p.endswith("status of 404 (Not Found)")]
    assert len(lines) <= len(missing), (lines, missing)
    real = [p for p in watch.problems if p not in lines]
    assert real == [], real
    context.close()


def test_a_link_with_a_scenario_opens_its_results(browser, base_url):
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("results-wait")).to_have_count(0)
    context.close()


def test_the_right_panel_edge_resizes_it(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    grip = page.get_by_role("separator", name="Resize the results panel")
    expect(grip).to_be_visible(timeout=30000)
    expect(grip).to_have_attribute("aria-orientation", "vertical")
    assert grip.evaluate("(g) => getComputedStyle(g).cursor") == "col-resize"
    width = lambda: page.locator(RIGHT).evaluate("(r) => r.offsetWidth")  # noqa: E731
    free = lambda: page.evaluate(  # noqa: E731
        """() => document.querySelector('[data-zone=right]').getBoundingClientRect().left
          - document.querySelector('[data-zone=left]').getBoundingClientRect().right"""
    )
    start = width()
    expect(grip).to_have_attribute("aria-valuenow", str(start))
    # Keys: Left widens (the grip sits on the panel's left edge), Right narrows.
    grip.focus()
    page.keyboard.press("ArrowLeft")
    expect(grip).to_have_attribute("aria-valuenow", str(start + 16))
    assert width() == start + 16
    # End: the widest it may be; the map keeps at least 360 px between the panels (the grid's
    # two 12 px gaps included).
    page.keyboard.press("End")
    expect(grip).to_have_attribute("aria-valuenow", grip.get_attribute("aria-valuemax"))
    assert free() >= 360 + 2 * 12 - 1, free()
    # A drag to the far left is capped the same way.
    box = grip.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(5, box["y"] + box["height"] / 2, steps=6)
    page.mouse.up()
    assert free() >= 360 + 2 * 12 - 1, free()
    wide_preview = width()
    # The panel has one form: no Expand button in its header, and the width stays.
    expect(page.get_by_test_id("panel-expand")).to_have_count(0)
    expect(page.locator(RIGHT)).not_to_have_attribute("data-form", "expanded")
    page.wait_for_timeout(500)
    assert width() == wide_preview
    # It lasts for the browser tab. (The page's own requests, the ranking and the map's
    # worker, finish first: a reload would cut them off and Watch would list them as failed.)
    page.wait_for_load_state("networkidle")
    page.reload()
    expect(page.get_by_role("separator", name="Resize the results panel")).to_be_visible(
        timeout=30000
    )
    page.wait_for_timeout(500)
    assert width() == wide_preview
    # A double-click gives the form its own width back.
    page.get_by_role("separator", name="Resize the results panel").dblclick()
    page.wait_for_timeout(500)
    assert width() == start, (width(), start)
    assert watch.problems == []
    context.close()


def test_assumptions_are_grouped_and_readable(browser, base_url):
    detail = api(base_url, "reforms/adu")
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    box = page.locator(f"{LEFT} #assumptions")
    expect(box.locator(".as-row")).to_have_count(len(detail["parameters"]), timeout=30000)
    # Short first: the run's own top drivers, in its order; everything else one fold away.
    run = api(
        base_url,
        "run",
        {"state": "TL", "reforms": ["adu"], "seed": 0, "explain": True, "drivers": True},
    )
    drivers = [x["parameter"] for x in run["explanation"]["drivers"]["adu"]["items"]]
    labels = {p["id"]: p["label"] for p in detail["parameters"]}
    top = box.get_by_test_id("assumptions-top")
    expect(top.locator(".as-top-name")).to_have_text(
        [f"{i + 1}{labels[d]}" for i, d in enumerate(drivers) if d in labels], timeout=120000
    )
    fold = box.get_by_test_id("assumptions-all")
    expect(fold).not_to_have_attribute("open", "")
    # The fold's own summary (the groups inside it have theirs).
    head = fold.locator(":scope > summary")
    expect(head).to_contain_text(f"All assumptions ({len(detail['parameters'])})")
    head.click()
    ranged = [p for p in detail["parameters"] if p["low"] != p["high"]]
    expect(box.locator('.as-group[data-group="ranged"] .as-row')).to_have_count(len(ranged))
    expect(box.locator('.as-group[data-group="ranged"]')).to_have_attribute("open", "")
    expect(box.get_by_role("table").first).to_be_visible()
    row = box.locator('.as-group[data-group="ranged"] .as-row').first
    row.scroll_into_view_if_needed()
    got = row.evaluate(
        """(r) => { const name = r.querySelector('.param-label');
          return { size: parseFloat(getComputedStyle(name).fontSize),
            over: r.scrollWidth - r.clientWidth,
            labels: [...r.querySelectorAll('.as-val')].map((c) => c.dataset.label) }; }"""
    )
    assert got["size"] >= 13 and got["over"] <= 1, got
    assert got["labels"] == ["Low", "Central", "High"], got
    context.close()


def test_legend_folds_into_a_chip(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    fold = page.get_by_test_id("legend-fold")
    expect(fold).to_be_visible(timeout=30000)
    fold.click()
    chip = page.get_by_test_id("legend-chip")
    expect(chip).to_be_visible()
    expect(chip).to_be_focused()
    expect(page.locator(".map-legend")).to_have_count(0)
    page.reload()
    expect(page.get_by_test_id("legend-chip")).to_be_visible(timeout=30000)
    page.get_by_test_id("legend-chip").click()
    expect(page.locator(".map-legend")).to_be_visible()
    expect(page.get_by_test_id("legend-fold")).to_be_focused()
    context.close()


def test_top_bar_tucks_on_the_tool_only(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    bar = page.locator(".site-bar")
    expect(bar).to_have_class(re.compile(r"\bis-tucked\b"), timeout=30000)
    pill = page.locator(".site-pill")
    page.mouse.move(5, 500)
    expect(pill).to_have_css("opacity", "0")
    # Keyboard focus on a link opens it.
    page.locator('.site-link[data-page="home"]').focus()
    expect(pill).to_have_css("opacity", "1")
    page.locator('.site-link[data-page="home"]').blur()
    expect(pill).to_have_css("opacity", "0")
    # Pointing at it opens it.
    box = pill.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(pill).to_have_css("opacity", "1")
    # The home page keeps it open.
    page.locator('.site-link[data-page="home"]').click()
    expect(page.locator("main.intro")).to_be_visible()
    expect(bar).not_to_have_class(re.compile(r"\bis-tucked\b"))
    context.close()
