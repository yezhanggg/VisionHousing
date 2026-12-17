"""A picked county's census tracts on the map (ui/tract-layer.js), on the static site.

These checks read the committed export and tract outlines in web/public/data (no engine):

- nothing about tracts is read until a county is picked; picking one draws its tracts, and
  closing it takes them away again;
- with no reform on, the baseline has no tract values (it is projected by county), so each
  tract is shaded by its homes today per square km from the outline file (Census survey);
  the key's counts equal the file's classes and the old "current law is by county" line is gone;
- with a reform on, every tract is shaded by its class in the saved tract file of that
  scenario, and the key's counts equal the file's;
- pointing at a tract shows its name and value in the map's one hover card;
- a phone shows the key too, with nothing wider than the screen.

Every page is checked for console errors and failed requests, and for any request to the
engine (the static site has none).
"""

from __future__ import annotations

import json
import re
from collections import Counter

import pytest

if __name__ != "__main__":
    import test_evidence_labels as ev
    from playwright.sync_api import expect

    browser = ev.browser
    site_url = ev.site_url

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}


def outline_geoids(st: str, county: str) -> list[str]:
    path = ev.DATA / "tract-outlines" / st / f"{county}.json"
    if not path.is_file():
        pytest.skip(
            f"no committed tract outlines for {st} {county} (scripts/gen_tract_outlines.py)"
        )
    return json.loads(path.read_text(encoding="utf-8"))["tracts"]["geoid"]


def saved_classes(st: str, key: str, geoids: list[str]) -> Counter:
    """Each outlined tract's class in the saved tract file (no value: "nodata")."""
    path = ev.DATA / st / "tracts" / f"{key}.json"
    if not path.is_file():
        pytest.skip(f"no committed tract file {st}/tracts/{key}.json")
    reply = ev.read_saved(path)
    assert reply["added"], "this scenario has tract values"
    ids = [c["id"] for c in reply["classes"]]
    at = {g: i for i, g in enumerate(reply["geoids"])}
    out: Counter = Counter()
    for g in geoids:
        i = at.get(g)
        p50 = reply["added"]["p50"][i] if i is not None else None
        out["nodata" if p50 is None else ids[reply["class"][i]]] += 1
    return out


def open_tool(browser, url, size, route):
    context, page, watch = ev.open_page(browser, url, size, route, go=False)
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto(f"{url}{route}")
    return context, page, watch, asked


def key_of(page):
    key = page.get_by_test_id("tract-key")
    expect(key).to_be_visible(timeout=60000)
    return key


def test_tracts_load_only_when_a_county_is_picked_and_go_when_it_closes(browser, site_url):
    geoids = outline_geoids("PA", "42101")
    context, page, watch, asked = open_tool(browser, site_url, DESKTOP, "#/state?v=1&s=PA")
    ev.quiet(page)
    assert not [u for u in asked if "tract" in u], [u for u in asked if "tract" in u]
    expect(page.get_by_test_id("tract-key")).to_have_count(0)
    search = page.get_by_role("combobox", name=re.compile("^Find a county"))
    search.fill("Philadelphia")
    search.press("Enter")
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=42101$"))
    key = key_of(page)
    expect(key).to_have_attribute("data-county", "42101")
    expect(key).to_have_attribute("data-tracts", str(len(geoids)))
    # No reform on: each tract by its homes today per square km (the file's own classes).
    doc = json.loads((ev.DATA / "tract-outlines" / "PA" / "42101.json").read_text(encoding="utf-8"))
    want = Counter("nodata" if c is None else f"h{c}" for c in doc["tracts"]["homes"]["class"])
    expect(key).to_have_attribute("data-split", "yes")
    assert Counter(json.loads(key.get_attribute("data-classes"))) == want
    expect(key.locator(".tk-name")).to_have_text("Homes per km² today (Census survey)")
    expect(key.locator(".tk-word").first).to_have_text("<50")
    expect(key).not_to_contain_text("current law is by county")
    tract_files = sorted({u.split("/data/")[1] for u in asked if "tract" in u})
    assert tract_files == [
        "tract-outlines/PA/42101.json",
        "tract-outlines/PA/index.json",
    ]
    page.get_by_test_id("county-close").click()
    expect(page.get_by_test_id("tract-key")).to_have_count(0)
    assert not [u for u in asked if "/api/" in u]
    assert watch.problems == []
    context.close()


def test_a_reform_shades_each_tract_by_its_saved_class_and_hover_names_it(browser, site_url):
    geoids = outline_geoids("PA", "42003")
    want = saved_classes("PA", "adu", geoids)
    context, page, watch, asked = open_tool(
        browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu&c=42003"
    )
    key = key_of(page)
    expect(key).to_have_attribute("data-split", "yes")
    expect(key).to_have_attribute("data-tracts", str(len(geoids)))
    assert Counter(json.loads(key.get_attribute("data-classes"))) == want
    # The classes, lightest first, with the short words of the saved breaks (1, 5, 25 homes).
    expect(key.locator(".tk-item")).to_have_count(5)
    expect(key.locator(".tk-word")).to_have_text(["0", "<1", "1\u20135", "5\u201325", "25+"])
    ev.quiet(page)
    # Point across the county until the card names a tract (the map is fitted to it).
    card = page.locator(".map-hover.is-on")
    for x, y in [(740, 450), (700, 420), (780, 480), (720, 500), (760, 400)]:
        page.mouse.move(x, y)
        page.wait_for_timeout(500)
        if card.count() and "Census Tract" in card.first.inner_text():
            break
    expect(card.first).to_contain_text(re.compile(r"Census Tract \S+"))
    expect(card.first).to_contain_text("Allegheny County")
    expect(page.get_by_test_id("tract-hover-line")).to_have_text(
        re.compile("^(homes added, likely \\S+\u2013\\S+|no added homes|no value for this tract)$")
    )
    # A press on a tract keeps its county open (a tract has no panel of its own).
    page.mouse.click(x, y)
    page.wait_for_timeout(600)
    expect(page).to_have_url(re.compile(r"#/state\?.*&c=42003$"))
    expect(page.get_by_test_id("county-answer")).to_have_attribute("data-geoid", "42003")
    expect(key).to_have_attribute("data-county", "42003")
    assert not [u for u in asked if "/api/" in u]
    assert watch.problems == []
    context.close()


def test_phone_shows_the_tract_key_without_sideways_scroll(browser, site_url):
    outline_geoids("ME", "23005")
    context, page, watch, _ = open_tool(browser, site_url, PHONE, "#/state?v=1&s=ME&c=23005")
    key = key_of(page)
    expect(key).to_have_attribute("data-county", "23005")
    expect(key.locator(".tk-name")).to_have_text("Homes per km² today (Census survey)")
    box = key.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"] + 0.5, box
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    assert watch.problems == []
    context.close()
