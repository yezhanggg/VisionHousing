"""Drive the Map section's "Colour by" picker in browser tests (web/js/ui/map-shows.js).

"Colour by" is a button (``data-testid="map-colour"``) that opens a list box of the five
colours (homes, law, coverage, funnel, sun). The button's ``data-value`` is the colour shown;
each option has the layer's own test id and ``data-value``. A greyed option has
``aria-disabled="true"`` and cannot be picked.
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
    button = colour_button(scope)
    expect(button).to_have_attribute("aria-expanded", "false")
    button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    box = scope.locator("[data-testid=map-colour-list]")
    expect(box).to_be_visible()
    colour_option(scope, layer).click()
    expect(box).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    expect_colour(scope, layer)
