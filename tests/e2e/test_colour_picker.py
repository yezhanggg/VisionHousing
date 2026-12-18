"""The Map section's "Colour by" picker: its list, its keys and its greyed options.

"Colour by" (web/js/ui/map-shows.js ColourPicker) is a button and a list box drawn in the
panel's own look. Each option is a row: the layer's legend swatch, its name and one plain
line; the colour shown has a check; a colour that does not apply here is greyed, cannot be
picked, and its line gives the reason (no brackets).
"""

from __future__ import annotations

import re

import test_shell as shell
from colour_picker import colour_button, colour_option, colour_options, expect_colour, pick_colour
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, open_controls, open_route, wait_results

base_url = shell.base_url
browser = shell.browser


def test_list_rows_and_aria(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    button = colour_button(page)
    expect(button).to_have_attribute("aria-haspopup", "listbox")
    expect(button).to_have_attribute("aria-expanded", "false")
    # No line under the section repeats what the map shows: the button names it.
    expect(button).not_to_have_attribute("aria-describedby", re.compile(r"."))
    expect(page.get_by_test_id("map-now")).to_have_count(0)
    expect(button).to_have_accessible_name("Colour by Homes added")
    expect_colour(page, "homes")
    # Closed: the list is in the page but hidden.
    box = page.locator("[data-testid=map-colour-list]")
    expect(box).to_be_hidden()
    button.click()
    expect(box).to_be_visible()
    expect(box).to_have_attribute("role", "listbox")
    expect(box).to_be_focused()
    opts = colour_options(page)
    expect(opts).to_have_count(3)
    # Exactly three colours, each a row: a swatch, the name and its plain line; the shown
    # colour has the check. No funnel stage and no sunny yard in the list.
    expect(opts.locator(".ms-option-name")).to_have_text(
        ["Homes added", "What the law changes", "Evidence coverage"]
    )
    expect(opts.locator(".mc-swatch")).to_have_count(3)
    expect(box.locator('[data-value="funnel"], [data-value="sun"]')).to_have_count(0)
    expect(page.get_by_test_id("layer-funnel")).to_have_count(0)
    expect(page.get_by_test_id("layer-sun")).to_have_count(0)
    expect(box).not_to_contain_text("Funnel stage")
    expect(box).not_to_contain_text("Sunny yard")
    homes = colour_option(page, "homes")
    expect(homes).to_have_attribute("aria-selected", "true")
    expect(homes.locator(".ms-why")).to_have_text("Homes each county adds with the reforms on")
    expect(homes.locator(".mc-check svg")).to_have_count(1)
    expect(box.locator("[role=option][aria-selected=true]")).to_have_count(1)
    # Greyed here (the State screen): the law map, with its reason.
    row = colour_option(page, "law")
    expect(row).to_have_attribute("aria-disabled", "true")
    expect(row).to_be_disabled()
    expect(row.locator(".ms-why")).to_have_text("open Why for one reform")
    assert "(" not in row.inner_text(), row.inner_text()
    # A greyed option: a click does nothing and the list stays open.
    row.click(force=True)
    expect(box).to_be_visible()
    expect_colour(page, "homes")
    # The list stays in the screen and in the left panel.
    at = box.bounding_box()
    panel = page.locator('[data-zone="left"]').bounding_box()
    assert at["y"] >= 0 and at["y"] + at["height"] <= DESKTOP["height"], at
    assert at["x"] >= panel["x"] - 1 and at["x"] + at["width"] <= panel["x"] + panel["width"] + 1
    # A press outside closes it.
    page.mouse.click(720, 700)
    expect(box).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    assert watch.problems == []
    context.close()


def on(page, layer: str) -> None:
    """The list's active row (aria-activedescendant) is ``layer``'s option."""
    box = page.locator("[data-testid=map-colour-list]")
    expect(box).to_have_attribute(
        "aria-activedescendant", colour_option(page, layer).get_attribute("id")
    )


def test_keys_and_greyed_options(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    expect(page.get_by_test_id("law-mode")).not_to_have_attribute(
        "aria-disabled", "true", timeout=30000
    )
    button = colour_button(page)
    box = page.locator("[data-testid=map-colour-list]")
    button.focus()
    # Arrow down opens the list on the colour shown.
    page.keyboard.press("ArrowDown")
    expect(box).to_be_visible()
    expect(box).to_be_focused()
    active = lambda: box.get_attribute("aria-activedescendant")  # noqa: E731
    on(page, "homes")
    page.keyboard.press("ArrowDown")
    on(page, "law")
    # End goes to the last colour, Evidence coverage; there is nothing after it.
    page.keyboard.press("End")
    on(page, "coverage")
    last = active()
    page.keyboard.press("ArrowDown")
    assert active() == last
    page.keyboard.press("Home")
    on(page, "homes")
    # Escape closes and gives focus back; nothing changed.
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    expect(button).to_be_focused()
    expect_colour(page, "homes")
    # Enter opens; type-ahead "e" jumps to Evidence coverage; Enter picks it.
    page.keyboard.press("Enter")
    expect(box).to_be_visible()
    page.keyboard.press("e")
    on(page, "coverage")
    page.keyboard.press("Enter")
    expect(box).to_be_hidden()
    expect(button).to_be_focused()
    expect_colour(page, "coverage")
    expect(button).to_have_accessible_name("Colour by Evidence coverage")
    expect(colour_option(page, "coverage")).to_have_attribute("aria-selected", "true")
    # Space opens and picks too: back to Homes added.
    page.keyboard.press("Space")
    expect(box).to_be_visible()
    page.keyboard.press("Home")
    page.keyboard.press("Space")
    expect_colour(page, "homes")
    # By the shared helper (the same path the other tests take).
    pick_colour(page, "law")
    expect(page.get_by_test_id("law-key")).to_be_visible(timeout=60000)
    assert watch.problems == []
    context.close()


def test_phone_list_fits(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "reform", PHONE, query="v=1&s=TL&r=adu", is_mobile=True, has_touch=True
    )
    wait_results(page)
    open_controls(page)
    button = colour_button(page)
    button.scroll_into_view_if_needed()
    button.click()
    box = page.locator("[data-testid=map-colour-list]")
    expect(box).to_be_visible()
    page.wait_for_timeout(300)
    at = box.bounding_box()
    assert at["x"] >= 0 and at["x"] + at["width"] <= PHONE["width"], at
    assert at["y"] >= 0 and at["y"] + at["height"] <= PHONE["height"], at
    for i in range(colour_options(page).count()):
        row = colour_options(page).nth(i).bounding_box()
        assert row["height"] >= 44, row
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pick_colour_row = colour_option(page, "coverage")
    pick_colour_row.click()
    expect(box).to_be_hidden()
    expect_colour(page, "coverage")
    assert watch.problems == []
    context.close()
