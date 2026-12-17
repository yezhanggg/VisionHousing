"""End-to-end: the right column, the legend, the results header and the left panel.

The right column holds the results, then the legend, then the camera row; this also checks the
legend's rows, the results header's buttons, and the left panel's screen switch staying still.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- at 1280, 1440, 1920 and 2576 px wide, with the results panel open, folded into its box and
  with a view's full detail open (Compare, "Expand": the panel keeps its width), the legend
  and the camera row sit at the bottom right,
  flush with the right gutter (16 px); the camera row is directly under the legend; the
  results panel (or its box) is in the same column, ends above the legend and never covers
  it; open, the legend has the panel's width; the map's free area ends at the panel's left
  edge;
- the legend reads "Legend", one line of what is shaded, the classes as rows (swatch, word,
  range: the map reply's own labels) and, below a hairline, the special classes ("Unknown";
  "Nothing picked" with no reform on); the long notes open from its "i";
- the results header is one short row of equal-height buttons on every screen: Story first
  (the only primary action), then "Compare with other reforms" (whole, while a reform is on),
  then the Share & export menu; no Expand, no Collapse and no county table (the table opens
  from the results, the full detail from "Expand" in them); under it, while a reform is on,
  one row of tabs (the reform's name, Why), and no row with none on;
- the left panel's glitches stay fixed: a screen switch no longer plays the panels' entrance
  again and the screen switch does not move (the pressed tab keeps the focus); unfolding does
  not slide in on top of its glide; a fold glides from the panel's real size; the folded box
  says "1 reform on".

This module checks the Preview default, so it opts out of the shared "open Expanded" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import json
import re

import pytest
import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, Watch, api, shoot

PREVIEW_PANEL = True

base_url = shell.base_url
browser = shell.browser

GUTTER = 16
WIDTHS = {1280: 800, 1440: 900, 1920: 1080, 2576: 1430}
FORMS = ("open", "folded", "expanded")
STATE = "#/state?v=1&s=TL&r=adu"
# The State screen has one form; the wide form is checked on a screen that still has one.
REFORM = "#/reform/adu?v=1&s=TL&r=adu"
COMPARE = "#/compare?v=1&s=TL&r=adu"
PREFS_KEY = "visionhousing.layout.v1"
WIDE_KEY = "visionhousing.panel.wide"

BOXES_JS = """() => {
  const box = (sel) => {
    const el = [...document.querySelectorAll(sel)].find((e) => e.offsetWidth && e.offsetHeight);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height };
  };
  return { right: box('[data-zone="right"]'), legend: box('.hud-legend .map-legend'),
    camera: box('.hud-camera .camera-stack'), left: box('[data-zone="left"]') };
}"""


def open_form(browser, base: str, width: int, form: str, route: str = STATE):
    context = browser.new_context(viewport={"width": width, "height": WIDTHS[width]})
    script = [f"sessionStorage.setItem('{WIDE_KEY}', '{'1' if form == 'expanded' else '0'}');"]
    if form == "folded":
        script.append(f"localStorage.setItem('{PREFS_KEY}', JSON.stringify({{rightMin: true}}));")
    context.add_init_script("try { " + " ".join(script) + " } catch (e) {}")
    page = context.new_page()
    watch = Watch(page, base)
    page.goto(f"{base}{route}")
    expect(page.locator('[data-zone="right"]').first).to_be_visible(timeout=30000)
    # The key's own classes: while the map reply is still on its way the key holds three blank
    # steps (`.is-pending`, nothing in it to tab to), which must not count as drawn.
    expect(page.locator(".map-legend:not(.is-pending) .key-step").first).to_be_visible(
        timeout=60000
    )
    page.wait_for_timeout(900)  # the panels' entrance and any glide end
    # The key grows from its blank form to its full height with a glide; on a slow runner that
    # glide can still be running here. Wait until the boxes stop moving (two reads alike).
    last = None
    for _ in range(50):
        now = page.evaluate(BOXES_JS)
        if now == last:
            break
        last = now
        page.wait_for_timeout(200)
    return context, page, watch


@pytest.mark.parametrize("width", list(WIDTHS))
def test_legend_and_camera_stick_to_the_bottom_right_under_the_results(browser, base_url, width):
    height = WIDTHS[width]
    for form in FORMS:
        route = COMPARE if form == "expanded" else STATE
        context, page, watch = open_form(browser, base_url, width, form, route)
        b = page.evaluate(BOXES_JS)
        right, legend, cam = b["right"], b["legend"], b["camera"]
        where = (width, form, b)
        # Flush with the right gutter, at the bottom, the camera row directly under the legend.
        assert abs(legend["r"] - (width - GUTTER)) <= 1, where
        assert abs(cam["r"] - (width - GUTTER)) <= 1, where
        assert abs(right["r"] - (width - GUTTER)) <= 1, where
        assert 0 <= cam["t"] - legend["b"] <= 12, where
        assert height - GUTTER - 1 <= cam["b"] <= height - GUTTER + 1, where
        # The results panel (or its box) sits above the legend and never covers it.
        assert right["b"] <= legend["t"] - 4, where
        if form == "open":
            # Open: the legend is in the panel's column, at the panel's width.
            assert abs(legend["l"] - right["l"]) <= 1 and abs(legend["w"] - right["w"]) <= 1, where
            # The panel ends one gap above the legend (it scrolls inside instead).
            assert legend["t"] - right["b"] <= 14, where
        if form == "expanded":
            # The full detail opens in place: the panel keeps the legend's width.
            assert abs(legend["w"] - right["w"]) <= 1, where
            expect(page.get_by_test_id("look-expand")).to_have_attribute("aria-expanded", "true")
        if form == "folded":
            expect(page.locator('[data-zone="right"].is-min')).to_have_count(1)
        # Nothing scrolls sideways.
        assert page.evaluate("document.documentElement.scrollWidth") <= width, where
        shoot(page, f"right-column-{width}-{form}")
        assert watch.problems == [], (where, watch.problems)
        context.close()


def test_the_map_area_follows_the_right_column(browser, base_url):
    """The map's free area ends at the results panel (open) or at its box (folded)."""
    for form in ("open", "folded"):
        context, page, watch = open_form(browser, base_url, 1440, form)
        page.wait_for_function(
            "() => document.querySelector('.map-canvas').dataset.countyPoints", timeout=30000
        )
        b = page.evaluate(BOXES_JS)
        pts = page.locator(".map-canvas").evaluate("el => JSON.parse(el.dataset.countyPoints)")
        xs = [p[0] for p in pts.values()]
        # Every county's middle is between the left panel and the right column's panel or box.
        assert min(xs) > b["left"]["r"] and max(xs) < b["right"]["l"], (form, b, xs)
        assert watch.problems == []
        context.close()


def test_legend_rows_and_special_group(browser, base_url):
    context, page, watch = open_form(browser, base_url, 1440, "open")
    legend = page.locator(".hud-legend .map-legend")
    expect(legend.locator("#map-key-title")).to_have_text("Legend")
    expect(legend.get_by_test_id("key-layer")).to_have_text(
        "Homes added · % of baseline · by county"
    )
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    classes = [c for c in reply["classes"] if c["id"] != "no_base"]
    rows = legend.locator(".key-step:not([data-class=no_base])")
    expect(rows).to_have_count(len(classes))
    for i, c in enumerate(classes):
        row = rows.nth(i)
        expect(row.locator("strong")).to_have_text(c["word"])
        expect(row.locator(".key-range")).to_have_text(c["label"])
    # One row each: swatch, word and range on one line, the range at the row's right.
    geo = rows.evaluate_all(
        """els => els.map((e) => { const s = e.querySelector('.key-swatch').getBoundingClientRect();
          const w = e.querySelector('strong').getBoundingClientRect();
          const r = e.querySelector('.key-range').getBoundingClientRect();
          return { top: Math.round(e.getBoundingClientRect().top), sw: s.right <= w.left,
            wr: w.right <= r.left,
            mid: Math.abs((s.top + s.bottom) / 2 - (r.top + r.bottom) / 2) <= 3 }; })"""
    )
    assert len({g["top"] for g in geo}) == len(classes), geo
    assert all(g["sw"] and g["wr"] and g["mid"] for g in geo), geo
    # The special classes: below a hairline, after the class rows.
    foot = legend.locator(".key-foot")
    expect(foot).to_contain_text("Unknown")
    border = foot.evaluate("el => getComputedStyle(el).borderTopStyle")
    assert border == "solid"
    last = rows.last.bounding_box()
    assert foot.bounding_box()["y"] >= last["y"] + last["height"] - 1
    # The long notes open from the "i".
    title = legend.locator(".key-title")
    expect(title).to_be_hidden()
    legend.get_by_test_id("key-info").click()
    expect(title).to_be_visible()
    legend.get_by_test_id("key-info").click()
    expect(title).to_be_hidden()
    # The old name "Map key" is nowhere on the screen any more.
    expect(page.get_by_text(re.compile("map key", re.I))).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_legend_with_no_reform_says_nothing_picked(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script(f"try {{ sessionStorage.setItem('{WIDE_KEY}', '0'); }} catch (e) {{}}")
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL")
    legend = page.locator(".hud-legend .map-legend")
    expect(legend.locator("#map-key-title")).to_have_text("Legend")
    expect(legend.locator(".key-prompt")).to_contain_text("Switch a reform on")
    expect(legend.locator(".key-foot")).to_contain_text("Nothing picked")
    expect(legend.locator(".key-foot")).to_contain_text("Unknown")
    assert watch.problems == []
    context.close()


HEADER_JS = """() => {
  const row = [...document.querySelectorAll('[data-zone="right"] .dock-actions')]
    .find((e) => e.offsetWidth);
  return [...row.querySelectorAll('button')]
    .filter((b) => b.offsetWidth && !b.closest('.menu-panel')).map((b) => {
    const r = b.getBoundingClientRect();
    const label = b.querySelector('.btn-label');
    return { name: (b.getAttribute('aria-label') || b.innerText).trim(),
      testid: b.dataset.testid || '',
      top: Math.round(r.top), h: Math.round(r.height), primary: b.classList.contains('btn-primary'),
      shown: label ? label.getBoundingClientRect().width > 2 : true };
  });
}"""


@pytest.mark.parametrize(
    "route,has_wide",
    [
        ("#/state?v=1&s=TL&r=adu", False),
        ("#/reform/adu?v=1&s=TL&r=adu", True),
        ("#/compare?v=1&s=TL&r=adu", True),
        ("#/state?v=1&s=TL&c=99001", True),
    ],
)
def test_results_header_is_one_ordered_row(browser, base_url, route, has_wide):
    for wide in (False, True):
        context = browser.new_context(viewport=DESKTOP)
        flag = "1" if wide else "0"
        context.add_init_script(
            f"try {{ sessionStorage.setItem('{WIDE_KEY}', '{flag}'); }} catch (e) {{}}"
        )
        page = context.new_page()
        watch = Watch(page, base_url)
        page.goto(f"{base_url}{route}")
        expect(page.get_by_test_id("present-button")).to_be_visible(timeout=30000)
        page.wait_for_timeout(600)
        buttons = page.evaluate(HEADER_JS)
        ids = [b["testid"] for b in buttons]
        # Story first and the only primary; the menu last; no Expand, no county table.
        assert ids[0] == "present-button" and buttons[0]["primary"], buttons
        assert buttons[0]["name"] == "Story", buttons
        assert ids[-1] == "share-menu-button", buttons
        assert sum(b["primary"] for b in buttons) == 1, buttons
        assert "county-table-button" not in ids, buttons
        # No Expand or Collapse in the header, whatever the full detail's state.
        assert "panel-expand" not in ids, buttons
        # One row, one height (the group's buttons sit inside its pill, 4 px shorter).
        assert len({b["top"] + b["h"] / 2 for b in buttons}) <= 2, buttons
        mids = [b["top"] + b["h"] / 2 for b in buttons]
        assert max(mids) - min(mids) <= 1, buttons
        assert max(b["h"] for b in buttons) <= 32 and min(b["h"] for b in buttons) >= 28, buttons
        assert buttons[0]["shown"], buttons
        expect(page.get_by_role("button", name="Share and export")).to_be_visible()
        # "Compare with other reforms" second, its words whole, only while a reform is on.
        if "r=" in route:
            assert ids[1] == "compare-button", buttons
            assert buttons[1]["name"] == "Compare with other reforms", buttons
            label = page.locator("[data-zone=right] [data-testid=compare-button] .btn-label")
            assert label.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), route
        else:
            assert "compare-button" not in ids, buttons
        # Under the header, the tabs: the reform's name and Why while a reform is on, else none.
        if "r=" in route:
            expect(page.get_by_test_id("results-tabs").locator(".result-tab")).to_have_text(
                ["Accessory dwelling units", "Why"]
            )
        else:
            expect(page.get_by_test_id("results-tabs")).to_have_count(0)
        assert watch.problems == [], (route, wide, watch.problems)
        context.close()


SAMPLE_JS = """([sel, ms]) => new Promise((done) => {
  const out = []; const t0 = performance.now();
  const step = () => {
    const el = document.querySelector(sel);
    if (el) {
      const r = el.getBoundingClientRect();
      out.push({ x: r.x, y: r.y, w: r.width, h: r.height, o: +getComputedStyle(el).opacity,
        anims: el.getAnimations().map((a) => a.animationName || 'glide') });
    }
    if (performance.now() - t0 < ms) requestAnimationFrame(step); else done(out);
  };
  requestAnimationFrame(step);
})"""


def start_sampling(page: Page, sel: str, ms: int = 700) -> None:
    page.evaluate(f"(a) => {{ window.__samples = ({SAMPLE_JS})(a); }}", [sel, ms])


def samples(page: Page) -> list[dict]:
    return page.evaluate("() => window.__samples")


def test_left_panel_glitches_stay_fixed(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script(f"try {{ sessionStorage.setItem('{WIDE_KEY}', '0'); }} catch (e) {{}}")
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}{STATE}")
    expect(page.locator(".map-legend .key-step").first).to_be_visible(timeout=60000)
    expect(page.locator(".hud[data-entered]")).to_have_count(1, timeout=5000)
    left = '[data-zone="left"]'
    tabs = '[data-zone="right"]'
    nav = page.locator(f"{tabs} .result-tabs")
    before = nav.bounding_box()
    # 1. A screen switch keeps the panels still: no entrance replay, no fade, the switch stays.
    start_sampling(page, left)
    page.locator(f'{tabs} .result-tab[data-show="how"]').click()
    got = samples(page)
    assert got and all(s["o"] == 1 for s in got), got
    assert all("slide-from-left" not in s["anims"] for s in got), got
    assert all(abs(s["x"] - 16) <= 1 for s in got), got
    expect(page.locator(f'{tabs} .result-tab[aria-current="page"]')).to_have_text("Why")
    after = nav.bounding_box()
    assert abs(after["y"] - before["y"]) <= 1 and abs(after["x"] - before["x"]) <= 1, (
        before,
        after,
    )
    # The pressed tab keeps the focus (the new panel's tab).
    focused = page.evaluate("document.activeElement && document.activeElement.dataset.show")
    assert focused == "how", focused
    # The panel's one-line header keeps one height on both screens.
    page.locator(f'{tabs} .result-tab[data-show="answer"]').click()
    expect(page.locator(f'{tabs} .result-tab[aria-current="page"]')).to_have_text(
        "Accessory dwelling units"
    )
    assert abs(nav.bounding_box()["y"] - before["y"]) <= 1
    # 2. Fold: the glide starts from the panel's real size (no jump at the start).
    full = page.locator(left).evaluate("el => [el.offsetWidth, el.offsetHeight]")
    page.evaluate(
        """(sel) => { const el = document.querySelector(sel); const go = el.animate.bind(el);
          el.animate = (k, o) => { window.__frames = k; return go(k, o); }; }""",
        left,
    )
    page.locator(f"{left} .dock-fold").click()
    frames = page.evaluate("() => window.__frames")
    assert (
        frames and frames[0]["height"] == f"{full[1]}px" and frames[0]["width"] == f"{full[0]}px"
    ), (
        frames,
        full,
    )
    chip = page.locator(f"{left} .dock-chip")
    expect(chip).to_be_visible()
    expect(chip).to_contain_text("1 reform on")
    page.wait_for_timeout(600)
    # 3. Unfold: only the glide, never the entrance slide on top of it.
    start_sampling(page, left)
    chip.click()
    got = samples(page)
    assert all("slide-from-left" not in s["anims"] for s in got), got
    assert all(abs(s["x"] - 16) <= 1 and s["o"] == 1 for s in got), got
    expect(page.locator(f"{left} .dock-fold")).to_be_visible()
    assert watch.problems == []
    context.close()


def test_right_column_tab_order(browser, base_url):
    """Tab reads the right panel, then the legend, then the camera row (their order on screen)."""
    context, page, watch = open_form(browser, base_url, 1440, "open")
    page.locator('[data-zone="right"] [data-testid="share-menu-button"]').focus()
    seen = []
    for _ in range(60):
        page.keyboard.press("Tab")
        zone = page.evaluate(
            """() => { const el = document.activeElement;
              return el.closest('[data-zone=right]') ? 'right'
                : el.closest('.hud-legend') ? 'legend'
                : el.closest('.hud-camera') ? 'camera'
                : el.closest('.hud-chat') ? 'chat' : 'other'; }"""
        )
        if not seen or seen[-1] != zone:
            seen.append(zone)
        if zone == "chat":
            break
    assert seen[-3:] == ["legend", "camera", "chat"], json.dumps(seen)
    assert watch.problems == []
    context.close()
