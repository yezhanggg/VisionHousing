"""End-to-end: the folded legend on a wide screen and the phone sheet's compact results header.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- at 1440 x 900 the legend starts folded into one bar at the foot of the right column (a
  button with ``aria-expanded="false"`` that names the legend's region): "Legend", the lowest
  class word, one swatch per colour class and the highest class word, the same classes and
  words as the open legend; the results panel then reaches down to just above the bar and is
  far taller than with the legend open (the open legend takes exactly its extra height from
  the panel);
- the bar opens on a click and on Enter, the focus goes to the legend's fold button, and the
  fold button folds it back with the focus on the bar; the choice is kept across a reload in
  the same browser tab, and a new tab starts folded again;
- on a phone (390 x 844, 430 x 932, 360 x 740) the legend still shows its compact row; the open
  sheet's results header is two rows: "Results" with the "<State> · <reforms>  Change" button in
  one row, then the four tabs with Story and Share and export at the row's end; the answer
  starts at least 150 px higher than with the old four-row header; every header control is a
  44 px target; the tabs are one Tab stop and the keyboard reaches Story right after them; the
  results peek hides while the sheet is up unless it holds the keyboard focus; the sheet's top
  stays 64 px from the screen's top and its foot on the screen's foot; "Change" opens the
  controls and the Results panel shows its own title again under them.

This module checks the legend's default, so it opts out of the shared "legend open" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import re

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, SMALL_TARGETS_JS, no_sideways_scroll, open_route, wait_results

LEGEND_FOLDED = True

base_url = shell.base_url
browser = shell.browser

RIGHT = '[data-zone="right"]'
GUTTER = 16

# The special classes the bar leaves out (it shows the colour ramp only): ui/map.js GAP_CLASSES
# and "No baseline".
SPECIAL = ("no_base", "nodata", "law_unresolved", "not_measured")

BOX_JS = """(sel) => { const el = [...document.querySelectorAll(sel)]
  .find((e) => e.offsetWidth && e.offsetHeight); if (!el) return null;
  const r = el.getBoundingClientRect();
  return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; }"""

BAR_JS = """() => { const bar = document.querySelector('[data-testid=legend-bar]');
  return { ids: [...bar.querySelectorAll('.lb-ramp i')].map((i) => i.dataset.class),
    words: [...bar.querySelectorAll('.lb-word')].map((w) => w.textContent.trim()),
    lines: Math.round(bar.querySelector('.lb-name').getBoundingClientRect().height) }; }"""

KEY_JS = """(special) => { const steps = [...document.querySelectorAll(
    '.hud-legend .map-legend .key-step')].filter((s) => !special.includes(s.dataset.class));
  return { ids: steps.map((s) => s.dataset.class),
    words: steps.map((s) => (s.querySelector('.key-label strong')
      || s.querySelector('.key-range') || {}).textContent || '').map((w) => w.trim()) }; }"""


def settle(page, sel: str = RIGHT) -> None:
    """Wait until a box stops moving (the panels' entrance and the legend's glide)."""
    page.wait_for_timeout(600)
    last = None
    for _ in range(50):
        now = page.evaluate(BOX_JS, sel)
        if now == last:
            return
        last = now
        page.wait_for_timeout(200)


def open_desktop(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP)
    wait_results(page)
    expect(page.get_by_test_id("legend-bar-key")).to_be_visible(timeout=60000)
    settle(page)
    return context, page, watch


# ---------------------------------------------------------------- wide screen: the legend bar


def test_legend_starts_folded_and_the_results_are_taller(browser, base_url):
    context, page, watch = open_desktop(browser, base_url)
    bar = page.get_by_test_id("legend-bar")
    region = page.locator("#map-legend-panel")
    # A disclosure button, folded, that names the legend's region; the region is hidden.
    expect(bar).to_have_attribute("aria-expanded", "false")
    expect(bar).to_have_attribute("aria-controls", "map-legend-panel")
    expect(region).to_be_hidden()
    expect(page.locator(".hud-legend .map-legend")).to_be_hidden()
    name = bar.evaluate("(b) => b.innerText.replace(/\\s+/g, ' ').trim()")
    assert name.startswith("Legend"), name
    expect(bar).to_contain_text("Show the legend")  # its screen reader words
    # One line: a 44 px bar, its title on one line.
    folded = page.evaluate(BOX_JS, '[data-testid="legend-bar"]')
    got = page.evaluate(BAR_JS)
    assert 43.5 <= folded["h"] <= 48, folded
    assert got["lines"] <= 22, got
    # At the foot of the right column, flush with the right gutter, as wide as the results.
    right = page.evaluate(BOX_JS, RIGHT)
    cam = page.evaluate(BOX_JS, ".hud-camera .camera-stack")
    assert abs(folded["r"] - (DESKTOP["width"] - GUTTER)) <= 1, folded
    assert abs(folded["l"] - right["l"]) <= 1 and abs(folded["w"] - right["w"]) <= 1, (
        folded,
        right,
    )
    assert 0 <= cam["t"] - folded["b"] <= 12, (cam, folded)
    # The results reach down to one gap above the bar: the column's full height.
    assert 4 <= folded["t"] - right["b"] <= 14, (right, folded)
    folded_h = right["h"]
    # Before this change the open legend left the results about 420 px at 1440 x 900.
    assert folded_h >= 600, right
    # Open: the bar's swatches and words are the open legend's own classes and words.
    bar.click()
    expect(region).to_be_visible()
    expect(bar).to_have_count(0)
    expect(page.get_by_test_id("legend-fold")).to_be_focused()
    expect(page.get_by_test_id("legend-fold")).to_have_attribute(
        "aria-controls", "map-legend-panel"
    )
    key = page.evaluate(KEY_JS, list(SPECIAL))
    assert got["ids"] == key["ids"] and len(key["ids"]) >= 2, (got, key)
    assert got["words"] == [key["words"][0], key["words"][-1]], (got, key)
    settle(page)
    opened = page.evaluate(BOX_JS, ".hud-legend .map-legend")
    right_open = page.evaluate(BOX_JS, RIGHT)
    # The open legend takes its extra height from the results, and nothing else changes.
    assert abs((folded_h - right_open["h"]) - (opened["h"] - folded["h"])) <= 3, (
        folded_h,
        right_open,
        opened,
        folded,
    )
    assert folded_h - right_open["h"] >= 100, (folded_h, right_open)
    assert {"left", "right", "chat", "legend", "camera"} <= set(shell.no_overlaps(page))
    assert watch.problems == []
    context.close()


def test_legend_choice_is_kept_for_the_tab(browser, base_url):
    context, page, watch = open_desktop(browser, base_url)
    bar = page.get_by_test_id("legend-bar")
    fold = page.get_by_test_id("legend-fold")
    # Enter on the bar opens the legend; the focus moves to its fold button.
    bar.focus()
    page.keyboard.press("Enter")
    expect(fold).to_be_visible()
    expect(fold).to_be_focused()
    expect(fold).to_have_attribute("aria-expanded", "true")
    # Kept across a reload in the same tab. The screen's later engine requests (the ranking,
    # the report card, the map's worker) may still be in flight; a reload would cut them off
    # and Watch would list them as failed, so the page goes quiet first.
    watch.quiet()
    page.reload()
    expect(page.locator(".hud-legend .map-legend .key-step").first).to_be_visible(timeout=60000)
    expect(page.get_by_test_id("legend-bar")).to_have_count(0)
    # The fold button (Space) folds it back to the bar, with the focus on the bar.
    page.get_by_test_id("legend-fold").focus()
    page.keyboard.press(" ")
    expect(page.get_by_test_id("legend-bar")).to_be_focused()
    expect(page.locator("#map-legend-panel")).to_be_hidden()
    watch.quiet()
    page.reload()
    expect(page.get_by_test_id("legend-bar")).to_be_visible(timeout=60000)
    expect(page.locator("#map-legend-panel")).to_be_hidden()
    # Opened again, then a new tab: a new tab starts folded (the choice lasts for its tab only).
    page.get_by_test_id("legend-bar").click()
    expect(page.locator("#map-legend-panel")).to_be_visible()
    fresh = context.new_page()
    fresh.goto(f"{base_url}#/state?{shell.SCENARIO}")
    expect(fresh.get_by_test_id("legend-bar")).to_be_visible(timeout=60000)
    expect(fresh.locator("#map-legend-panel")).to_be_hidden()
    assert watch.problems == []
    context.close()


def test_wide_screen_results_header_is_unchanged(browser, base_url):
    """The compact header is the phone's only: on a wide screen Story stays in the header."""
    context, page, watch = open_desktop(browser, base_url)
    head = page.locator(f"{RIGHT} .dock-head")
    expect(head.get_by_test_id("present-button")).to_have_text("Story")
    expect(head.get_by_test_id("share-menu-button")).to_be_visible()
    expect(page.locator("#dock-right-title")).to_be_visible()
    expect(page.get_by_test_id("tabs-row")).to_have_count(0)
    expect(page.get_by_test_id("phone-head")).to_have_count(0)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- phone: the sheet's header

PHONES = {
    "390": {"width": 390, "height": 844},
    "430": {"width": 430, "height": 932},
    "360": {"width": 360, "height": 740},
}

# The old open sheet (four rows before the answer), from the reference build's CSS: the sheet's
# top at 64 px, the 44 px handle, the "Change" line (8 + 48 + 4 px), the 12 px gap between the
# panels, the Results panel's top line (1 px), its header (16 px padding, the 23 px title and
# the 20 px line under it, an 8 px gap, the 44 px Story row, 12 px padding, a 1 px line), the
# 52 px tabs row and the panel's 16 px top padding: 64 + 44 + 60 + 12 + 1 + 124 + 52 + 16.
OLD_ANSWER_TOP = 373
GAIN = 150

ANSWER_TOP_JS = """() => { const body = document.querySelector('#dock-right-body');
  const kids = [...body.children]
    .flatMap((el) => (el.matches('.state-answer') ? [...el.children] : [el]))
    .filter((el) => !el.matches('.rs-sticky') && el.getBoundingClientRect().height > 0);
  return kids.length ? kids[0].getBoundingClientRect().top : null; }"""


def open_sheet(browser, base_url, size):
    context, page, watch = open_route(
        browser, base_url, "state", size, is_mobile=True, has_touch=True
    )
    wait_results(page)
    page.get_by_role("button", name="Open the controls and results").click()
    expect(page.locator("main.hud")).to_have_class(re.compile(r"\bsheet-up\b"))
    page.wait_for_timeout(800)
    page.locator(".hud-mode").evaluate("(el) => el.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    return context, page, watch


@pytest.mark.parametrize("size", list(PHONES))
def test_phone_results_header_is_compact(browser, base_url, size):
    vp = PHONES[size]
    context, page, watch = open_sheet(browser, base_url, vp)
    # The sheet: its top 64 px from the screen's top, its foot on the screen's foot.
    sheet = page.evaluate(BOX_JS, ".hud-sheet")
    assert abs(sheet["t"] - 64) <= 1 and abs(sheet["b"] - vp["height"]) <= 1, sheet
    # Row 1: "Results" and the Change button side by side (the controls folded behind it).
    head = page.get_by_test_id("phone-head")
    title = head.locator(".ph-title")
    change = page.get_by_test_id("phone-change")
    expect(title).to_have_text("Results")
    expect(change).to_have_attribute("aria-expanded", "false")
    expect(change).to_contain_text("Change")
    t = title.bounding_box()
    c = change.bounding_box()
    assert abs((t["y"] + t["height"] / 2) - (c["y"] + c["height"] / 2)) <= 2, (t, c)
    assert t["x"] + t["width"] <= c["x"], (t, c)
    # The Results panel's own heading stays for screen readers, and takes no room.
    expect(page.locator("#dock-right-title")).to_have_text("Results")
    expect(page.locator(f"{RIGHT}")).to_have_attribute("aria-labelledby", "dock-right-title")
    assert page.evaluate(BOX_JS, f"{RIGHT} > .dock-head") is None
    # Row 2: the tabs (the reforms on, by short name, and Why), then Story, then "Compare with
    # other reforms" (its icon), then Share and export, in one row.
    row = page.get_by_test_id("tabs-row")
    tabs = row.get_by_role("tablist")
    expect(tabs.get_by_role("tab")).to_have_text(shell.TABS)
    present = row.get_by_test_id("present-button")
    compare = row.get_by_test_id("compare-button")
    share = row.get_by_test_id("share-menu-button")
    expect(compare).to_have_accessible_name("Compare with other reforms")
    expect(present).to_be_visible()
    expect(present).to_have_accessible_name("Story")
    expect(share).to_have_accessible_name("Share and export")
    tb, pb, sb = tabs.bounding_box(), present.bounding_box(), share.bounding_box()
    cb = compare.bounding_box()
    mid = tb["y"] + tb["height"] / 2
    for b in (pb, cb, sb):
        assert abs(b["y"] + b["height"] / 2 - mid) <= 2, (tb, b)
    assert tb["x"] + tb["width"] <= pb["x"] + 1 and pb["x"] + pb["width"] <= cb["x"] + 1, (
        tb,
        pb,
        cb,
    )
    assert cb["x"] + cb["width"] <= sb["x"] + 1, (cb, sb)
    assert sb["x"] + sb["width"] <= vp["width"], sb
    # One Tab stop in the tabs; every tab shows its whole word inside the row.
    assert tabs.locator('[role=tab][tabindex="0"]').count() == 1
    assert page.evaluate(shell.SWITCHER_FITS_JS) == []
    # Two rows, not four: the answer starts at least 150 px higher than it used to.
    top = page.evaluate(ANSWER_TOP_JS)
    assert top is not None and top <= OLD_ANSWER_TOP - GAIN, top
    # Every header control is a 44 px target (and no other control on screen is smaller).
    for el in (change, present, compare, share, *tabs.get_by_role("tab").all()):
        b = el.bounding_box()
        assert b["width"] >= 43.5 and b["height"] >= 43.5, b
    assert page.evaluate(SMALL_TARGETS_JS) == []
    # The peek hides while the sheet is up.
    expect(page.get_by_test_id("results-peek")).to_be_hidden()
    no_sideways_scroll(page, vp["width"])
    shell.shoot(page, f"phone-head-{size}")
    # "Change" opens the controls; the Results panel then shows its own title again below them.
    change.click()
    expect(change).to_have_attribute("aria-expanded", "true")
    expect(title).to_have_count(0)
    expect(page.locator('.hud-sheet [data-testid="ctl-reforms"]')).to_be_visible()
    expect(page.locator("#dock-right-title")).to_be_visible()
    no_sideways_scroll(page, vp["width"])
    assert watch.problems == []
    context.close()


def test_phone_keyboard_reaches_story_after_one_tab_stop(browser, base_url):
    """Story is reachable by keyboard right after the tabs.

    Tab from the handle: the peek (kept while it holds the focus), Change, the tab in view (one
    stop for the tabs), then Story, then "Compare with other reforms", then Share and export.
    """
    context, page, watch = open_route(
        browser, base_url, "state", PHONES["390"], is_mobile=True, has_touch=True
    )
    wait_results(page)
    handle = page.locator(".sheet-handle")
    handle.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(handle).to_be_focused()
    page.keyboard.press("Tab")
    peek = page.get_by_test_id("results-peek")
    expect(peek).to_be_focused()
    expect(page.locator("main.hud")).to_have_class(re.compile(r"\bsheet-up\b"))
    # The sheet is up, but the peek holds the focus: it stays on screen.
    expect(peek).to_be_visible()
    page.keyboard.press("Tab")
    expect(page.get_by_test_id("phone-change")).to_be_focused()
    expect(peek).to_be_hidden()
    page.keyboard.press("Tab")
    focused = page.evaluate(
        "() => [document.activeElement.getAttribute('role'),"
        " document.activeElement.getAttribute('aria-selected')]"
    )
    assert focused == ["tab", "true"], focused
    page.keyboard.press("Tab")
    expect(page.get_by_test_id("present-button")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_test_id("compare-button")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_test_id("share-menu-button")).to_be_focused()
    # Story opens from the tabs row; Esc gives the focus back to it.
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_test_id("compare-button")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_test_id("present-button")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("story")).to_be_visible(timeout=30000)
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("story")).to_have_count(0)
    expect(page.get_by_test_id("present-button")).to_be_focused()
    assert watch.problems == []
    context.close()


def test_phone_shows_the_legend_row(browser, base_url):
    """A phone keeps the legend's compact row (folded only when the reader folds it)."""
    context, page, watch = open_route(
        browser, base_url, "state", PHONES["390"], is_mobile=True, has_touch=True
    )
    wait_results(page)
    expect(page.locator(".hud-legend .map-legend .key-step").first).to_be_visible(timeout=60000)
    expect(page.get_by_test_id("legend-bar")).to_have_count(0)
    fold = page.get_by_test_id("legend-fold")
    fold.click()
    bar = page.get_by_test_id("legend-bar")
    expect(bar).to_be_focused()
    b = bar.bounding_box()
    assert b["height"] >= 43.5, b
    sheet = page.evaluate(BOX_JS, ".hud-sheet")
    assert b["y"] + b["height"] <= sheet["t"] + 1, (b, sheet)
    no_sideways_scroll(page, PHONES["390"]["width"])
    assert watch.problems == []
    context.close()
