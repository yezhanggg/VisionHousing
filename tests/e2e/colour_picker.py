"""Drive the panel's list boxes in browser tests (web/js/ui/list-box.js).

"Colour by" in the Map section (web/js/ui/map-shows.js) is a button
(``data-testid="map-colour"``) that opens a list box of the five colours (homes, law,
coverage, funnel, sun). The button's ``data-value`` is the colour shown; each option has the
layer's own test id and ``data-value``. A greyed option has ``aria-disabled="true"`` and cannot
be picked.

The Over time reform pickers (web/js/ui/projection.js, ``proj-a`` and ``proj-b``) are the same
list box: ``list_value`` and ``pick_from`` drive any of them by the button's test id (the list's
test id is the button's plus ``-list``, except "Colour by", whose list is ``map-colour-list``).
"""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect

COLOURS = ["homes", "law", "coverage", "funnel", "sun"]


def colour_button(scope: Page | Locator) -> Locator:
    """The closed "Colour by" button (it shows the colour on)."""
    return scope.get_by_test_id("map-colour")


def colour_options(scope: Page | Locator) -> Locator:
    """Every option of the list (in the page while the list is closed too, hidden)."""
    return scope.locator("[data-testid=map-colour-list] [role=option]")


def colour_option(scope: Page | Locator, layer: str) -> Locator:
    """One option by its colour id."""
    return scope.locator(f'[data-testid=map-colour-list] [role=option][data-value="{layer}"]')


def expect_colour(scope: Page | Locator, layer: str, **kw) -> None:
    """The button shows ``layer`` (as the native select's value did)."""
    expect(colour_button(scope)).to_have_attribute("data-value", layer, **kw)


def pick_colour(scope: Page | Locator, layer: str) -> None:
    """Open "Colour by", click the option ``layer``; the list closes and the button shows it.

    As strict as a select's ``select_option``: a greyed option is never clickable, so picking
    one fails.
    """
    pick_from(scope, "map-colour", layer, list_testid="map-colour-list")


def list_of(scope: Page | Locator, testid: str, list_testid: str = "") -> Locator:
    """The list box opened by the button ``testid``."""
    return scope.locator(f"[data-testid={list_testid or testid + '-list'}]")


def list_options(scope: Page | Locator, testid: str, list_testid: str = "") -> Locator:
    """Every option of the list box opened by the button ``testid``."""
    return list_of(scope, testid, list_testid).locator("[role=option]")


def list_option(scope: Page | Locator, testid: str, value: str, list_testid: str = "") -> Locator:
    """One option of that list box, by its value."""
    return list_of(scope, testid, list_testid).locator(f'[role=option][data-value="{value}"]')


def expect_list_value(scope: Page | Locator, testid: str, value: str, **kw) -> None:
    """The button ``testid`` names ``value`` (as a native select's value did)."""
    expect(scope.get_by_test_id(testid)).to_have_attribute("data-value", value, **kw)


def pick_from(scope: Page | Locator, testid: str, value: str, list_testid: str = "") -> None:
    """Open the list box of the button ``testid`` and click ``value``; the list closes.

    As strict as ``select_option``: a greyed option is never clickable, so picking one fails.
    """
    button = scope.get_by_test_id(testid)
    expect(button).to_have_attribute("aria-expanded", "false")
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    box = list_of(scope, testid, list_testid)
    expect(box).to_be_visible()
    list_option(scope, testid, value, list_testid).click()
    expect(box).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    expect_list_value(scope, testid, value)
