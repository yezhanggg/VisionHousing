"""End-to-end: the tool page does not move while it loads (layout shift).

The no-glitch rule for loading: layout shift without recent input, from navigation to network
idle plus two seconds, sums to at most 0.0047, at 1440, 1024, 768, 390 and 360 wide, on the live
and the static Testland builds, on a first visit (no guide starts in an automated browser) and
the Ask assistant off. Each part that waits for a reply keeps the size it will have:

- the right panel's width is CSS only (Preview, the default; ``css/shell.css``), so the middle
  column, the key and the camera row never jump;
- the left panel's "Map" section holds its "Show as" row, hidden, while the map reply is on its
  way, so the panel under it does not move (``ui/map-shows.js``);
- the legend holds the compact key's frame (its layer line, a greyed "i" and three blank
  classes, ``ui/map.js``), so the key and the camera row under it do not move; "No baseline"
  joins the one row of classes;
- the map's frame is measured from the panels' laid-out boxes, not their entrance animation;
- the right panel's Preview cards wait for both the run and the map reply before they show,
  and the loading line under "Results" ("<state> · five years") is no longer than the period
  that replaces it.

This module measures the default form of the right panel (Preview), so it opts out of the
shared "open Expanded" set-up in tests/e2e/conftest.py. It keeps the shared "Map section open"
set-up, so the held "Show as" row is in view and measured.

The second test holds the map reply back and checks the held sizes against the final ones.
Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import SHOTS, Watch

PREVIEW_PANEL = True
METHOD_FOLDED = True  # the Methods page is measured in its default form (folds closed)

browser = shell.browser
base_url = shell.base_url
static_url = shell.static_url

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
QUERY = "v=1&s=TL&r=adu"
SIZES = {1440: 900, 1024: 768, 768: 1024, 390: 844, 360: 740}
LIMIT = 0.0047
# Every layout shift without recent input, with the boxes that moved (for the failure message).
SHIFT_JS = """
window.__shifts = [];
new PerformanceObserver((list) => { for (const e of list.getEntries()) {
  if (e.hadRecentInput) continue;
  const moved = (e.sources || []).map((s) => {
    const n = s.node && (s.node.nodeType === 1 ? s.node : s.node.parentElement);
    const cls = n ? String(n.className.baseVal ?? n.className).split(' ')[0] : '';
    const name = n ? `${n.tagName.toLowerCase()}.${cls}` : '?';
    const r = (b) => [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)];
    return `${name} ${r(s.previousRect)} -> ${r(s.currentRect)}`;
  });
  window.__shifts.push([e.value, moved]);
}}).observe({type: 'layout-shift', buffered: true});
"""
BOX_JS = """(sel) => { const el = document.querySelector(sel); if (!el) return null;
  const r = el.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }"""


def open_fresh(browser, base: str, width: int):
    """A first visit (no stored tour flag) at one width, with the shift watcher in place."""
    phone = width < 768
    context = browser.new_context(
        viewport={"width": width, "height": SIZES[width]}, is_mobile=phone, has_touch=phone
    )
    context.add_init_script(SHIFT_JS)
    page = context.new_page()
    return context, page, Watch(page, base)


def wait_results(page) -> None:
    """Wait until the Preview shows the engine's numbers (no loading line left)."""
    expect(page.locator('[data-zone="right"] [data-testid=pv-lead]')).to_be_visible(timeout=30000)
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=30000)


def settle_and_sum(page) -> tuple[float, list]:
    """Wait for the numbers, network idle and two more seconds; return the summed shift."""
    wait_results(page)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    shifts = page.evaluate("window.__shifts")
    return sum(v for v, _ in shifts), shifts


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / f"load-shift-{name}.png"))


@pytest.mark.perf_budget
@pytest.mark.parametrize("build", ["live", "static"])
@pytest.mark.parametrize("width", list(SIZES))
def test_tool_page_does_not_move_while_it_loads(browser, base_url, static_url, build, width):
    base = base_url if build == "live" else static_url
    context, page, watch = open_fresh(browser, base, width)
    page.goto(f"{base}#/state?{QUERY}")
    total, shifts = settle_and_sum(page)
    # The first-visit tour offer comes for a person only, never in an automated browser, so
    # nothing floats in over the map while the page loads.
    expect(page.locator(".tour-offer, .tour")).to_have_count(0)
    expect(page.locator(".map-key.is-shaded:not(.is-pending)")).to_have_count(1)
    shot(page, f"{build}-{width}")
    assert total <= LIMIT, f"layout shift {total:.4f} at {width} ({build}): {shifts}"
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("width", [1440, 390])
def test_held_parts_keep_the_size_they_get(browser, base_url, width):
    """With the map reply held back, the unit row and the key already have their final size."""
    context, page, watch = open_fresh(browser, base_url, width)
    held = []
    context.route("**/states/*/map?**", lambda route: held.append(route))
    page.goto(f"{base_url}#/state?{QUERY}")
    expect(page.locator("[data-testid=units-held]")).to_have_count(1, timeout=30000)
    expect(page.locator(".map-key.is-pending")).to_have_count(1)
    # The held row is hidden and out of the accessibility tree; the key names itself loading.
    expect(page.locator("[data-testid=units-held]")).to_be_hidden()
    assert page.locator("[data-testid=units-held]").get_attribute("aria-hidden") == "true"
    expect(page.locator("#map-key-title")).to_contain_text("Legend: loading")
    # No number of the reply is drawn before the reply: the classes are blank (the pending
    # rows keep empty range slots so they have the real rows' size).
    ranges = page.locator(".map-key .key-range").all_inner_texts()
    assert all(not r.strip() for r in ranges), ranges
    # The Preview waits for the map reply too (its top counties read it).
    expect(page.locator("[data-testid=pv-lead]")).to_have_count(0)
    page.wait_for_timeout(1500)
    expect(page.locator("[data-testid=pv-lead]")).to_have_count(0)
    shell.open_controls(page)
    units_before = page.evaluate(BOX_JS, ".map-section .ms-units")
    key_before = page.evaluate(BOX_JS, "section.map-key")
    shot(page, f"held-{width}")
    for route in held:
        route.continue_()
    context.unroute("**/states/*/map?**")
    total, shifts = settle_and_sum(page)
    expect(page.locator("[data-testid=units-held]")).to_have_count(0)
    expect(page.locator(".map-section .ms-units input:checked")).to_have_count(1)
    expect(page.locator("[data-testid=pv-lead]")).to_have_count(1)
    assert page.evaluate(BOX_JS, ".map-section .ms-units") == units_before
    assert page.evaluate(BOX_JS, "section.map-key") == key_before
    assert total <= LIMIT, f"layout shift {total:.4f} at {width} (held map reply): {shifts}"
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("route", ["#/", "#/method?v=1&s=TL"])
def test_home_and_methods_pages_do_not_move_while_they_load(browser, base_url, route, width):
    """The home page (no opening animation now) and the Methods & GitHub cards hold still."""
    context, page, watch = open_fresh(browser, base_url, width)
    page.goto(f"{base_url}{route}")
    if "method" in route:
        expect(page.get_by_test_id("method-lead")).to_be_visible(timeout=30000)
    else:
        expect(page.locator("#intro-title")).to_be_visible(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    shifts = page.evaluate("window.__shifts")
    total = sum(v for v, _ in shifts)
    shot(page, f"{'method' if 'method' in route else 'home'}-{width}")
    assert total <= LIMIT, f"layout shift {total:.4f} at {width} ({route}): {shifts}"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert watch.problems == []
    context.close()
