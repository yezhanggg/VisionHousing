"""End-to-end: under reduced motion the switches, the tabs and the bars do not animate at all.

On the static build with the committed exports (Pennsylvania), Reform screen, at 1440 x 900 and
390 x 844, right panel Expanded, reduced motion on:

- the left panel's reform switch: its knob has no transition, and turning the switch on and off
  starts none (the knob jumps to its place);
- the tabs: a hover or a click on a tab starts no transition and no animation (pill, hover
  halo, the panel coming in);
- the Funnel tab's Binding constraint bars and the Why and limits bars: drawn at their final
  width, with no animation started, also after a scenario change.

Every event is recorded as it starts (``transitionrun``, ``animationstart`` and any script
``Element.animate``), so even a 0.01 ms animation is caught.
"""

from __future__ import annotations

import functools
from collections.abc import Iterator

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_motion import serve
from test_shell import DESKTOP, PHONE, QuietHandler, Watch, vite_build

browser = shell.browser

DATA = shell.WEB / "public" / "data"
WIDE_KEY = "visionhousing.panel.wide"
PACKAGE = "adu,missing_middle,tod,parking,fees"
RECORD_JS = """
window.__moved = [];
const cls = (t) => { const c = t.className;
  return String(c && c.baseVal !== undefined ? c.baseVal : c).slice(0, 60); };
for (const k of ['transitionrun', 'animationstart'])
  document.addEventListener(k, (e) => window.__moved.push(
    [k, cls(e.target), e.propertyName || e.animationName]), true);
const plainAnimate = Element.prototype.animate;
Element.prototype.animate = function (k, o) {
  window.__moved.push(['script', cls(this), '']); return plainAnimate.call(this, k, o); };
"""
# The parts this file checks; other cards have their own reduced-motion tests.
PARTS = ("switch", "seg-", "tabs-", "tab-panel", "hbar", "stack-part")


@pytest.fixture(scope="module")
def site_url(tmp_path_factory) -> Iterator[str]:
    if not (DATA / "PA" / "runs" / "adu.json").is_file():
        pytest.skip("no committed export for PA in web/public/data")
    dist = vite_build("build:static", tmp_path_factory.mktemp("dist-reduced"))
    server, url = serve(functools.partial(QuietHandler, directory=str(dist)))
    yield url
    server.shutdown()
    server.server_close()


def moved(page) -> list[list[str]]:
    """What started since the last call, in the checked parts only (and clears the record)."""
    got = page.evaluate("() => { const m = window.__moved; window.__moved = []; return m; }")
    return [m for m in got if any(p in m[1] for p in PARTS)]


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["desktop", "phone"])
def test_switch_tabs_and_bars_do_not_animate(browser, site_url, size):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion="reduce"
    )
    context.add_init_script(f"try {{ sessionStorage.setItem('{WIDE_KEY}', '1'); }} catch (e) {{}}")
    context.add_init_script(RECORD_JS)
    page = context.new_page()
    watch = Watch(page, site_url)
    page.goto(f"{site_url}#/reform/adu?v=1&s=PA&r=adu")
    expect(page.locator(".lead-number").first).to_be_visible(timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    moved(page)

    # The switch: no transition declared, and on / off starts nothing.
    shell.open_controls(page)
    switch = page.get_by_test_id("ctl-reforms").locator(".switch").nth(1)
    knob = switch.locator(".switch-knob")
    assert knob.evaluate("(e) => getComputedStyle(e).transitionProperty") == "none"
    for _ in range(2):
        switch.evaluate("(e) => e.classList.toggle('is-on')")
        page.wait_for_timeout(50)
    assert moved(page) == []

    # The jump links and the Binding constraint bars.
    funnel = page.locator(".why-jump").get_by_role("link", name="Steps", exact=True)
    funnel.hover()
    funnel.click()
    expect(page.locator("#binding .hbar-fill").first).to_be_visible()
    page.wait_for_timeout(100)
    assert moved(page) == []
    page.locator(".why-jump").get_by_role("link", name="Drivers and limits", exact=True).click()
    page.wait_for_timeout(100)
    assert moved(page) == []

    # A scenario change, then back to the Funnel tab: still nothing starts.
    page.evaluate(f"location.hash = '#/reform/adu?v=1&s=PA&r={PACKAGE}'")
    page.wait_for_load_state("networkidle")
    funnel.click()
    expect(page.locator("#binding .hbar-fill").first).to_be_visible()
    page.wait_for_timeout(100)
    assert moved(page) == []
    running = page.evaluate(
        """() => document.getAnimations().filter((a) => a.playState === 'running')
          .map((a) => a.effect?.target?.className)
          .map((c) => String(c && c.baseVal !== undefined ? c.baseVal : c))"""
    )
    assert [r for r in running if any(p in r for p in PARTS)] == []
    # The bars are drawn at their final width (the engine's share as --w).
    widths = page.locator("#binding .hbar-fill").evaluate_all(
        """(els) => els.map((e) => [Number(getComputedStyle(e).getPropertyValue('--w')),
          new DOMMatrix(getComputedStyle(e).transform).a])"""
    )
    assert widths and all(abs(w - a) < 1e-3 for w, a in widths), widths
    assert watch.problems == []
    context.close()
