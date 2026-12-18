"""The sunny yard is not a map colour (Testland).

"Colour by" in 3 Map offers three colours only; the sunny yard (background facts that never
feed the estimate) has no map layer, not even with a county open on the Answer, where it was
once offered. So: no "Sunny yard" option, no day row, no sunny-yard key or hover card, no
context classes on the map, and the 3D view is never held off for it.
"""

from __future__ import annotations

import test_shell as shell
from colour_picker import colour_button, colour_options, expect_colour
from playwright.sync_api import expect
from test_shell import DESKTOP, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

# A county open on the Answer: the one view that used to offer the sunny yard.
PLACE = "c=99001"


def test_no_sunny_yard_colour_with_a_county_open(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query=f"v=1&s=TL&r=adu&{PLACE}"
    )
    wait_results(page)
    expect_colour(page, "homes")
    colour_button(page).click()
    expect(colour_options(page)).to_have_count(3)
    box = page.locator("[data-testid=map-colour-list]")
    expect(box).not_to_contain_text("Sunny yard")
    expect(page.get_by_test_id("layer-sun")).to_have_count(0)
    page.keyboard.press("Escape")
    section = page.get_by_test_id("map-fold")
    expect(section.get_by_test_id("sun-days")).to_have_count(0)
    expect(section).not_to_contain_text("Sunny yard")
    # No sunny-yard key, hover card or context classes on the map.
    expect(page.get_by_test_id("ctx-key-badge")).to_have_count(0)
    expect(page.locator(".ctx-key, .ctx-hover")).to_have_count(0)
    expect(page.locator(".map-area[data-ctx-day], .map-area[data-ctx-classes]")).to_have_count(0)
    # The 3D view is never held off for a context layer.
    three = page.locator(".camera-stack .cam-view button", has_text="3D")
    expect(three).to_be_enabled()
    expect(three).not_to_have_attribute(
        "title", "The 3D view shows the scenario; switch Sunny yard off first"
    )
    assert watch.problems == []
    context.close()
