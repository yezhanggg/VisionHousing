"""End-to-end: the tool page does not move while it loads (layout shift).

The no-glitch rule for loading: layout shift without recent input, from navigation to network
idle plus two seconds, sums to at most 0.01, at 1440, 1024, 768, 390 and 360 wide, on the live
and the static Testland builds, with the guided-tour offer showing (a first visit) and the Ask
assistant off. Each part that waits for a reply keeps the size it will have:

- the right panel's width is set before the first paint (``ui/dock.js``), so the middle
  column, the camera and the key never jump from the style sheet's default width;
- "Map shows" holds its unit row, hidden, while the map reply is on its way, so the tour offer
  and the map's frame under it do not move (``ui/map-shows.js``);
- the map key holds the shaded key's frame with three blank classes (``ui/map.js``), and the
  map controls are only as tall as their own contents, so the key, the camera and the controls
  do not move; on a phone the "No baseline" class sits beside "County table";
- the map's frame is measured from the panels' laid-out boxes, not their entrance animation;
- the results wait for both the run and the map reply before they show, the Results tab bar is
  never squeezed while the panel glides to its height, and the loading line under "Results"
  ("<state> · five years") is no longer than the period that replaces it.

The second test holds the map reply back and checks the held sizes against the final ones.
Screenshots go to ``nopush/logs/shots/`` (git-ignored), or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import SHOTS, Watch, wait_results

browser = shell.browser
base_url = shell.base_url
static_url = shell.static_url

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
QUERY = "v=1&s=TL&r=adu"
SIZES = {1440: 900, 1024: 768, 768: 1024, 390: 844, 360: 740}
LIMIT = 0.01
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


@pytest.mark.parametrize("build", ["live", "static"])
@pytest.mark.parametrize("width", list(SIZES))
def test_tool_page_does_not_move_while_it_loads(browser, base_url, static_url, build, width):
    base = base_url if build == "live" else static_url
    context, page, watch = open_fresh(browser, base, width)
    page.goto(f"{base}#/state?{QUERY}")
    total, shifts = settle_and_sum(page)
    expect(page.locator(".tour-offer")).to_be_visible()
    expect(page.locator(".map-key.is-shaded:not(.is-pending)")).to_have_count(1)
    shot(page, f"{build}-{width}")
    assert total <= LIMIT, f"layout shift {total:.4f} at {width} ({build}): {shifts}"
    assert watch.problems == []
    context.close()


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
    expect(page.locator("#map-key-title")).to_contain_text("Map key: loading")
    # No number of the reply is drawn before the reply: the classes are blank.
    assert page.locator(".map-key .key-range").count() == 0
    # The results wait for the map reply too (the decision view reads both).
    expect(page.locator("[data-testid=decision-view]")).to_have_count(0)
    page.wait_for_timeout(1500)
    expect(page.locator("[data-testid=decision-view]")).to_have_count(0)
    units_before = page.evaluate(BOX_JS, ".map-shows-units")
    key_before = page.evaluate(BOX_JS, "section.map-key")
    shot(page, f"held-{width}")
    for route in held:
        route.continue_()
    context.unroute("**/states/*/map?**")
    total, shifts = settle_and_sum(page)
    expect(page.locator("[data-testid=units-held]")).to_have_count(0)
    expect(page.locator(".map-shows-units button[aria-pressed=true]")).to_have_count(1)
    expect(page.locator("[data-testid=decision-view]")).to_have_count(1)
    assert page.evaluate(BOX_JS, ".map-shows-units") == units_before
    assert page.evaluate(BOX_JS, "section.map-key") == key_before
    assert total <= LIMIT, f"layout shift {total:.4f} at {width} (held map reply): {shifts}"
    assert watch.problems == []
    context.close()
