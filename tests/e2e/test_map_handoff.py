"""End-to-end: the first map takes over from the still drawing without a visible swap.

While the map library loads, a still drawing of the state's counties stands in (``ui/map.js``,
``MapSilhouette``; ``css/map-motion.css``). When the map has drawn:

- the map area's ground (its background colour) is the same before and after, also when the
  basemap is wanted and still on its way (the ground is the basemap's from the start);
- the map shows at once under the drawing (its canvas is fully opaque on the first frame it is
  drawn) and the drawing, which sits over it, fades out: a CSS transition of its opacity of
  at least 250 ms runs from the first drawn frame, the drawing stays at least that long, and
  its opacity only falls, from 1 to near 0, before it is removed; all at the fill level the
  map's light-up starts from;
- with reduced motion the drawing is not shown at all and the map appears at once;
- when the map library is in before the county outlines (the drawing is made from them), there
  is no drawing: the map shows at once on the same ground, and no drawing shows up late.

A small frame loop (an init script) records the ground, the drawing and the canvas on every
frame from the first paint, so the short hand-off cannot be missed between two polls. The fade
itself is read from the drawing's running transition (the Web Animations API), not only from
the sampled opacities: with software WebGL the map's first frames can hold the page's main
thread for a few hundred milliseconds, so a frame loop may see no value between 1 and near 0
although the transition ran its full length.
"""

from __future__ import annotations

import itertools

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch

PREVIEW_PANEL = True
METHOD_FOLDED = True

browser = shell.browser
base_url = shell.base_url

QUERY = "v=1&s=TL&r=adu"
BASE_GROUND = "rgb(244, 243, 239)"  # css/app.css: the basemap look's ground
RECORD_JS = """
window.__handoff = { ground: null, before: null, fill: null, z: null, display: null, drawn: null,
  canvas: null, samples: [], gone: false, fade: null, t_drawn: null, t_gone: null, late: [] };
const tick = () => {
  const h = window.__handoff;
  const a = document.querySelector('.map-area:not(.is-compact)');
  const s = a && a.querySelector('.map-silhouette');
  if (a) {
    const bg = getComputedStyle(a).backgroundColor;
    if (a.dataset.drawn !== 'true') {
      h.ground = bg;
      if (s) {
        const cs = getComputedStyle(s);
        const p = s.querySelector('path');
        h.before = bg;
        h.fill = p ? Number(getComputedStyle(p).fillOpacity) : null;
        h.z = cs.zIndex;
        h.display = cs.display;
      }
    } else {
      if (h.drawn === null) {
        h.drawn = bg;
        const c = a.querySelector('.map-canvas');
        h.canvas = c ? Number(getComputedStyle(c).opacity) : null;
        h.t_drawn = performance.now();
        h.fade = s ? s.getAnimations()
          .filter((x) => x.transitionProperty === 'opacity')
          .map((x) => ({ ms: x.effect.getTiming().duration, state: x.playState })) : null;
      }
      if (!h.gone) {
        if (!s) { h.gone = true; h.t_gone = performance.now(); }
        else h.samples.push(Number(getComputedStyle(s).opacity));
      } else if (s) {
        // A drawing that shows up after the map has drawn (it must never be seen).
        h.late.push(Number(getComputedStyle(s).opacity));
      }
      // Watched for a while after the map has drawn, then the loop stops.
      if (performance.now() - h.t_drawn > 4000) return;
    }
  }
  requestAnimationFrame(tick);
};
requestAnimationFrame(tick);
"""


def open_page(browser, base: str, size: dict, **extra):
    phone = size["width"] < 768
    context = browser.new_context(viewport=size, is_mobile=phone, has_touch=phone, **extra)
    context.add_init_script(RECORD_JS)
    page = context.new_page()
    return context, page, Watch(page, base)


def wait_handoff(page) -> dict:
    area = page.locator(".map-area:not(.is-compact)")
    expect(area).to_have_attribute("data-drawn", "true", timeout=30000)
    # A function, not a bare expression: the app's CSP (script-src 'self') blocks the eval a
    # bare expression string needs.
    page.wait_for_function("() => window.__handoff.gone", timeout=10000)
    return page.evaluate("window.__handoff")


def check_skipped_drawing(h: dict) -> None:
    """The map was ready before the county outlines: no still drawing, and none shows late.

    The drawing is made from the outlines, so with the map library in first there is nothing
    to stand in; the map shows at once on the same ground and the counties come in on it.
    """
    assert h["before"] is None and h["display"] is None, h
    assert h["ground"] == h["drawn"], h
    assert h["canvas"] == 1, h["canvas"]
    assert h["samples"] == [], h
    assert all(o < 0.05 for o in h["late"]), h["late"]


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["desktop", "phone"])
def test_the_map_takes_over_from_the_still_drawing_by_a_fade(browser, base_url, size):
    context, page, watch = open_page(browser, base_url, size)
    page.goto(f"{base_url}#/state?{QUERY}")
    h = wait_handoff(page)
    # The ground does not change colour when the map takes over, nor after it settles.
    assert h["ground"] is not None and h["ground"] == h["drawn"], h
    page.wait_for_timeout(2000)
    after = page.evaluate(
        "getComputedStyle(document.querySelector('.map-area:not(.is-compact)')).backgroundColor"
    )
    assert after == h["ground"], (h["ground"], after)
    if h["before"] is None:
        # A fast map (seen on GitHub's runner): the library was in before the outlines, so
        # there was no drawing to fade (test_no_still_drawing_when_the_map_is_in_first holds
        # this case on purpose).
        check_skipped_drawing(h)
        assert watch.problems == []
        context.close()
        return
    assert h["before"] == h["drawn"], h
    # The drawing is faint (the light-up's starting level) and sits over the map canvas.
    assert h["display"] != "none"
    assert h["fill"] is not None and abs(h["fill"] - 0.16) < 0.005, h["fill"]
    assert h["z"] not in ("auto", "0") and int(h["z"]) > 0, h["z"]
    # The map shows at once under the drawing, and the drawing fades out over it.
    assert h["canvas"] == 1, h["canvas"]
    samples = h["samples"]
    assert samples and samples[0] > 0.5, samples
    # A real fade, not a swap: an opacity transition of at least 250 ms is running on the
    # first drawn frame, and the drawing is not removed before it has had that time.
    assert h["fade"] and any(f["ms"] >= 250 and f["state"] == "running" for f in h["fade"]), h
    assert h["t_gone"] - h["t_drawn"] >= 250, h
    assert min(samples) < 0.05, samples
    assert all(b <= a + 1e-6 for a, b in itertools.pairwise(samples)), samples
    # Once gone, it does not come back.
    assert h["late"] == [], h["late"]
    assert watch.problems == []
    context.close()


def test_no_still_drawing_when_the_map_is_in_first(browser, base_url):
    """The county outlines held until the map has drawn: the fast-map case, made certain."""
    context, page, watch = open_page(browser, base_url, PHONE)
    held = []
    page.route("**/api/v1/states/TL/outlines*", lambda route: held.append(route))
    page.goto(f"{base_url}#/state?{QUERY}")
    area = page.locator(".map-area:not(.is-compact)")
    expect(area).to_have_attribute("data-drawn", "true", timeout=30000)
    page.wait_for_timeout(100)
    assert held, "the outlines were never asked for"
    for route in held:
        route.continue_()
    # The counties come in on the map that is already there.
    expect(area).to_have_attribute("data-map-status", "ready", timeout=30000)
    page.wait_for_function("() => performance.now() - window.__handoff.t_drawn > 4000")
    h = page.evaluate("window.__handoff")
    check_skipped_drawing(h)
    after = page.evaluate(
        "getComputedStyle(document.querySelector('.map-area:not(.is-compact)')).backgroundColor"
    )
    assert after == h["ground"], (h["ground"], after)
    assert watch.problems == []
    context.close()


def test_with_reduced_motion_the_map_appears_at_once(browser, base_url):
    context, page, watch = open_page(browser, base_url, DESKTOP, reduced_motion="reduce")
    page.goto(f"{base_url}#/state?{QUERY}")
    h = wait_handoff(page)
    # No still drawing to fade: it is not displayed, and the map is fully there at once.
    assert h["display"] in (None, "none"), h["display"]
    assert h["canvas"] == 1, h["canvas"]
    if h["before"] is not None:
        assert h["before"] == h["drawn"], h
    assert watch.problems == []
    context.close()


def test_the_ground_is_the_basemaps_from_the_start_when_the_basemap_is_wanted(browser, base_url):
    """The basemap wanted and its host held: the ground is already the basemap's before the map."""
    context, page, _ = open_page(browser, base_url, DESKTOP)
    context.add_init_script("localStorage.setItem('visionhousing.basemap', 'on')")
    held = []
    context.route("https://tiles.openfreemap.org/**", lambda route: held.append(route))
    page.goto(f"{base_url}#/state?{QUERY}")
    h = wait_handoff(page)
    assert h["before"] == BASE_GROUND, h
    assert h["drawn"] == BASE_GROUND, h
    context.close()
