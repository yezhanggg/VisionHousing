"""Browser checks for the "Sunny yard" map layer, with a county open on the Answer (Testland).

- "Colour by" in 3 Map offers "Sunny yard" only while a county is open on the Answer;
  elsewhere ("open a county on the Answer"), and in a state whose context reply has no
  sunny-yard records, it stays in place, greyed, with its reason.
- Switched on, the counties take the server's fifth (`bin`) for the day shown; a county with no
  value is hatched ("Unknown"), never a zero. The key names the layer, its unit and level, the
  reply's banner, the fifths, the housing-mix line and the tile count; the day row (only while
  the layer is on) switches the day, and the key and the classes follow.
- The hover card prints the server's text and range for the county and day.
- Pressing the active layer goes back to "Homes added"; 3D is off while the layer is on.
- It works by keyboard alone, and at phone width nothing scrolls sideways and the day buttons
  are at least 44 px.
- On the static site the layer reads ST/context.json, and the hover card equals that file.

The Testland context fixture carries the four sun days (county 99007 has no value on any day:
a gap). The tests read the fixture's own reply; only the "no records" check answers the
context request with a copy of it that has its sun values taken out.

Screenshots go to a git-ignored local folder.
"""

from __future__ import annotations

import copy
import json
import re

import test_shell as shell
from colour_picker import expect_colour, pick_colour
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, Watch, api, no_sideways_scroll, shoot, static_file

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

# A county open on the Answer (the old Place address, #/place/99001?v=1&s=TL, opens the same):
# the only view that offers the sunny yard.
PLACE = "#/state?v=1&s=TL&c=99001"
# The Answer with no county open: the state's own Background drawer is at its end.
STATE = "#/state?v=1&s=TL"
# The county map reply (live: GET /states/TL/map; static: an exported TL/maps/ file). Left and
# Right on the map step through the counties in its order.
MAP_REPLY = re.compile(r"/states/TL/map\?|/TL/maps/[^/?]+\.json$")


def sun_block(reply: dict) -> dict:
    """The reply's sun block (days in season order, basis, words)."""
    return reply.get("sun") or reply["panel"].get("sun") or {}


def sun_ids(reply: dict) -> list[str]:
    """The sun indicators with county values, in the order the layer shows them."""
    have = {i["id"] for i in reply["indicators"] if i.get("group") == "sun"}
    have &= set(reply["values"].get("county", {}))
    days = sun_block(reply).get("days") or []
    group = next((g for g in reply["panel"]["groups"] if g["id"] == "sun"), {})
    order = [d["id"] for d in days] or group.get("indicators") or sorted(have)
    return [i for i in order if i in have]


def four_days(reply: dict) -> dict:
    """The fixture's reply, checked to carry the four sun days and at least one gap."""
    ids = sun_ids(reply)
    assert len(ids) == 4, ids
    assert any(s != "observed" for i in ids for s in reply["values"]["county"][i]["value_state"]), (
        "the fixture should hold one county with no value"
    )
    return reply


def answer(page: Page, pattern: str, reply: dict) -> None:
    page.route(
        re.compile(pattern),
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(reply)
        ),
    )


def open_place(
    chromium, base: str, reply: dict | None, pattern: str, viewport=DESKTOP, route=PLACE, **kw
):
    context = chromium.new_context(viewport=viewport, **kw)
    page = context.new_page()
    watch = Watch(page, base)
    watch.missing = []
    page.on("response", lambda r: r.status == 404 and watch.missing.append(r.url))
    if reply is not None:
        answer(page, pattern, reply)
    # The context reply may be answered at once (`answer`) while the county map reply is still
    # being run by a cold server; the keyboard steps need that one too.
    with page.expect_response(lambda r: r.ok and MAP_REPLY.search(r.url), timeout=60000) as got:
        page.goto(f"{base}{route}")
    got.value.finished()
    expect(page.locator(".map-canvas canvas")).to_have_count(1, timeout=30000)
    page.wait_for_function(
        """() => Object.keys(JSON.parse(
            document.querySelector('.map-canvas').dataset.countyPoints || '{}')).length > 0""",
        timeout=30000,
    )
    return context, page, watch


def sun_item(page: Page):
    """The "Sunny yard" option of "Colour by" in the left panel's "3 Map"."""
    return page.get_by_test_id("layer-sun")


def pick_sun(page: Page) -> None:
    """Colour the map by the sunny yard (the "Colour by" list)."""
    pick_colour(page, "sun")


def expected_classes(reply: dict, ident: str) -> dict[str, str]:
    """The server's fifth per county; one colour ("ctx_value") when too few have a value."""
    cols = reply["values"]["county"][ident]
    ok = {"observed", "true_zero", "imputed"}
    has = [
        cols["value_state"][i] in ok and cols["bin"][i] is not None
        for i in range(len(cols["geoid"]))
    ]
    fifths = sum(has) >= int(sun_block(reply).get("fifths_min") or 5)
    return {
        g: (f"ctx_{cols['bin'][i]}" if fifths else "ctx_value") if has[i] else "nodata"
        for i, g in enumerate(cols["geoid"])
    }


def with_fifths(reply: dict) -> dict:
    """A copy whose sun block lets Testland's three counties with a value take fifths."""
    out = copy.deepcopy(reply)
    out["sun"]["fifths_min"] = 1
    return out


def shown_classes(page: Page) -> dict[str, str]:
    return json.loads(page.locator(".map-area:not(.is-compact)").get_attribute("data-ctx-classes"))


def check_day(page: Page, reply: dict, ident: str, label: str) -> None:
    """Key, classes and hatch for one day equal the reply."""
    ind = next(i for i in reply["indicators"] if i["id"] == ident)
    key = page.get_by_test_id("ctx-key")
    expect(key).to_have_attribute("data-day", ident)
    expect(key.locator(".key-title")).to_have_text(ind["title"])
    expect(page.get_by_test_id("sun-days").get_by_role("radio", name=label)).to_be_checked()
    area = page.locator(".map-area:not(.is-compact)")
    expect(area).to_have_attribute("data-ctx-day", ident)
    want = expected_classes(reply, ident)
    got = shown_classes(page)
    for g, cls in want.items():
        assert got[g] == cls, (ident, g, got[g], cls)
    gaps = sorted(g for g, c in got.items() if c == "nodata")
    expect(page.locator(".map-canvas")).to_have_attribute("data-gap-counties", str(len(gaps)))


def hover_equals(page: Page, reply: dict, ident: str) -> str:
    """The hover card (keyboard: the map steps to a county) prints the reply's text and range."""
    card = page.get_by_test_id("ctx-hover")
    expect(card).to_have_class(re.compile(r"\bis-on\b"))
    fips = card.get_attribute("data-fips")
    cols = reply["values"]["county"][ident]
    i = cols["geoid"].index(fips)
    if cols["value_state"][i] in ("observed", "true_zero", "imputed"):
        expect(card.get_by_test_id("ctx-hover-text")).to_have_text(cols["text"][i])
        if cols["range_text"][i]:
            expect(card.get_by_test_id("ctx-hover-range")).to_have_text(cols["range_text"][i])
    else:
        expect(card.locator(".gap")).to_contain_text(cols["text"][i])
    # The homes card is hidden while the layer's own card shows.
    expect(page.locator(".map-hover:not(.ctx-hover)")).to_be_hidden()
    return fips


def test_layer_on_day_switched_key_colours_and_hover(browser, base_url):
    # Testland has three counties with a value, too few for fifths by the server's rule; this
    # test lowers the server's minimum so the fifths, the day switch and the classes are seen.
    reply = with_fifths(four_days(api(base_url, "states/TL/context")))
    context, page, watch = open_place(browser, base_url, reply, r"/api/v1/states/TL/context$")
    item = sun_item(page)
    expect(item).to_be_enabled(timeout=30000)
    pick_sun(page)
    shows = page.locator(".map-section")
    expect(shows).to_have_attribute("data-layer", "sun")
    expect_colour(page, "sun")
    ids = sun_ids(reply)
    labels = page.get_by_test_id("sun-days").locator(".ms-chip")
    expect(labels).to_have_count(len(ids))
    sun = sun_block(reply)
    if sun.get("days"):
        expect(labels).to_have_text([d.get("short") or d["label"] for d in sun["days"]])
    unit = next(i for i in reply["indicators"] if i["id"] == ids[0])["unit"]
    key = page.get_by_test_id("ctx-key")
    expect(key.get_by_test_id("key-layer")).to_have_text(f"Sunny yard · {unit} · county")
    expect(key.get_by_test_id("ctx-key-badge")).to_have_text(reply["banner"])
    if sun.get("map_note"):
        expect(key.get_by_test_id("ctx-key-note")).to_have_text(sun["map_note"])
    if sun.get("basis"):
        expect(key.get_by_test_id("ctx-key-basis")).to_contain_text(sun["basis"])
    expect(key.locator(".key-step")).to_have_text(reply["panel"]["bin_words"])
    expect(key.get_by_test_id("key-gap")).to_contain_text(reply["panel"]["words"]["empty_value"])
    first = labels.nth(0).inner_text()
    check_day(page, reply, ids[0], first)
    before = shown_classes(page)
    # 3D shows homes, so it is off while the layer is on.
    expect(
        page.get_by_role("group", name="Map camera").get_by_role("button", name="3D", exact=True)
    ).to_be_disabled()
    # Hover card: the map steps to a county by key; the card prints the reply's texts.
    page.locator(".map-canvas canvas").focus()
    page.keyboard.press("ArrowRight")
    fips = hover_equals(page, reply, ids[0])
    shoot(page, "sun-layer-day-1")
    # Another day: the key, the classes and the card follow.
    labels.nth(1).click()
    check_day(page, reply, ids[1], labels.nth(1).inner_text())
    assert shown_classes(page) != before
    page.locator(".map-canvas canvas").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowLeft")
    expect(page.get_by_test_id("ctx-hover")).to_have_attribute("data-fips", fips)
    hover_equals(page, reply, ids[1])
    # A real pointer on a county shows the same card.
    canvas = page.locator(".map-canvas")
    pts = canvas.evaluate("(el) => JSON.parse(el.dataset.countyPoints || '{}')")
    at = canvas.bounding_box()
    x, y = pts[fips]
    page.mouse.move(at["x"] + x, at["y"] + y)
    expect(page.get_by_test_id("ctx-hover")).to_have_attribute("data-fips", fips)
    hover_equals(page, reply, ids[1])
    shoot(page, "sun-layer-day-2")
    # Picking "Homes added" switches the layer off.
    pick_colour(page, "homes")
    expect_colour(page, "homes")
    expect(page.get_by_test_id("ctx-key")).to_have_count(0)
    expect(page.get_by_test_id("sun-days")).to_have_count(0)
    expect(page.locator(".map-area:not(.is-compact)")).not_to_have_attribute(
        "data-ctx-classes", re.compile(".")
    )
    assert watch.problems == []
    context.close()


def test_greyed_off_place_and_without_records(browser, base_url):
    context, page, watch = open_place(browser, base_url, None, "")
    page.goto(f"{base_url}#/state?v=1&s=TL")
    item = sun_item(page)
    expect(item).to_be_disabled()
    # The option says why it is greyed, in its own words, as its second line (no brackets).
    expect(item.locator(".ms-option-name")).to_have_text("Sunny yard")
    expect(item.locator(".ms-why")).to_have_text("open a county on the Answer")
    expect(item).not_to_contain_text("(")
    context.close()
    # A state whose reply has no sun records: greyed with its reason.
    reply = copy.deepcopy(api(base_url, "states/TL/context"))
    for ident in sun_ids(reply):
        reply["values"]["county"].pop(ident, None)
    context, page, watch = open_place(browser, base_url, reply, r"/api/v1/states/TL/context$")
    item = sun_item(page)
    expect(item).to_be_disabled(timeout=30000)
    expect(item).to_contain_text("No sunny-yard records for this state")
    # Picked anyway (a click forced on the greyed option, as a script could): nothing
    # switches on.
    item.dispatch_event("click")
    expect(page.get_by_test_id("ctx-key")).to_have_count(0)
    expect_colour(page, "homes")
    assert watch.problems == []
    context.close()


def test_keyboard_and_phone(browser, base_url):
    reply = four_days(api(base_url, "states/TL/context"))
    context, page, watch = open_place(browser, base_url, None, "")
    expect(page.locator(".map-section")).to_be_visible()
    item = sun_item(page)
    expect(item).to_be_enabled(timeout=30000)
    # "Colour by" is a list: picked by keys (open, End to the last colour, Enter), it switches
    # the layer on and gives focus back to its button.
    colour = page.get_by_test_id("map-colour")
    colour.focus()
    page.keyboard.press("ArrowDown")
    expect(colour).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    expect(colour).to_be_focused()
    expect_colour(page, "sun")
    expect(page.get_by_test_id("ctx-key")).to_be_visible()
    # Tab reaches the day row next (one stop, the day on); an arrow picks the next day.
    days = page.get_by_test_id("sun-days").locator(".ms-chip")
    page.keyboard.press("Tab")
    expect(days.nth(0).locator("input")).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(days.nth(1).locator("input")).to_be_checked()
    check_day(page, reply, sun_ids(reply)[1], days.nth(1).inner_text())
    assert watch.problems == []
    context.close()
    # Phone: no sideways scroll; the day buttons are 44 px or more.
    context, page, watch = open_place(
        browser, base_url, None, "", viewport=PHONE, is_mobile=True, has_touch=True
    )
    # On a phone the controls fold into the sheet's "Change" line.
    page.get_by_test_id("phone-change").click()
    item = sun_item(page)
    expect(item).to_be_enabled(timeout=30000)
    pick_sun(page)
    expect(page.get_by_test_id("ctx-key")).to_be_attached()
    days = page.get_by_test_id("sun-days").locator(".ms-chip")
    expect(days).to_have_count(len(sun_ids(reply)))
    heights = days.evaluate_all("(els) => els.map((e) => e.getBoundingClientRect().height)")
    assert min(heights) >= 44, heights
    days.nth(2).click()
    expect(days.nth(2).locator("input")).to_be_checked()
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "sun-layer-phone")
    assert watch.problems == []
    context.close()


def test_static_site_hover_equals_context_json(browser, static_url):
    index = static_file(static_url, "TL/index.json")
    assert index.get("context") is True
    saved = four_days(static_file(static_url, "TL/context.json"))
    context, page, watch = open_place(browser, static_url, None, "")
    item = sun_item(page)
    expect(item).to_be_enabled(timeout=30000)
    pick_sun(page)
    ids = sun_ids(saved)
    days = page.get_by_test_id("sun-days").locator(".ms-chip")
    check_day(page, saved, ids[0], days.nth(0).inner_text())
    page.locator(".map-canvas canvas").focus()
    page.keyboard.press("ArrowRight")
    hover_equals(page, saved, ids[0])
    days.nth(len(ids) - 1).click()
    check_day(page, saved, ids[-1], days.nth(len(ids) - 1).inner_text())
    hover_equals(page, saved, ids[-1])
    shoot(page, "static-sun-layer")
    # The static exporter writes no patterns file yet (the context panel says "in the local
    # app"); that one 404 is expected, as in test_context_ui.
    missing = watch.missing
    assert all(u.endswith("/context_patterns.json") for u in missing), missing
    assert [p for p in watch.problems if not (missing and "404" in p)] == []
    context.close()


def test_assumed_tag_gap_reason_borrowed_words_and_few_counties(browser, base_url):
    """Assumed values, a value left out with its reason, a borrowed correction, few counties.

    A state like Wyoming (values built on an assumed setting, correction borrowed) and one
    like Vermont (a value left out for thin cover; one county with a value): the panel says so
    and the key draws no fifths. The reply is the fixture's, with those fields set.
    """
    reply = copy.deepcopy(four_days(api(base_url, "states/TL/context")))
    ids = sun_ids(reply)
    ok = {"observed", "true_zero", "imputed"}
    # Day 1: the state value is built on an assumed setting.
    first = reply["values"]["state"][ids[0]]
    first["label"] = ["assumed"] * len(first["geoid"])
    assert first["value_state"][0] in ok
    # Day 2: the state has no value; the row's own note says why.
    second = reply["values"]["state"][ids[1]]
    second["value_state"][0], second["value"][0] = "missing", None
    second["text"][0] = reply["panel"]["words"]["empty_value"]
    second["note_text"] = ["covers 27% of the place"]
    sun = reply["sun"]
    sun["thin_rule"] = "A place where too few homes are covered gets no value."
    sun["correction"] = "Borrowed correction: measured elsewhere, not tested here."
    sun["limits"] = [sun["correction"], *sun["limits"]]
    # Day 1 on the map: one county keeps its value, every other one is a gap.
    cols = reply["values"]["county"][ids[0]]
    keep = next(i for i, s in enumerate(cols["value_state"]) if s in ok)
    for i in range(len(cols["geoid"])):
        if i != keep:
            cols["value_state"][i], cols["value"][i], cols["bin"][i] = "missing", None, None
            cols["text"][i] = reply["panel"]["words"]["empty_value"]
    # The state's own context is in the Answer's closed Background drawer while no county is
    # open (a county open on the Answer shows its own context, under Expand > More detail).
    context, page, watch = open_place(
        browser, base_url, reply, r"/api/v1/states/TL/context$", route=STATE
    )
    drawer = page.get_by_test_id("state-background").get_by_test_id("background")
    expect(drawer).to_be_attached(timeout=60000)
    if drawer.get_attribute("open") is None:
        drawer.locator("summary").click()
    panel = page.get_by_test_id("context-panel")
    sun_title = next(g["title"] for g in reply["panel"]["groups"] if g["id"] == "sun")
    panel.get_by_role("tab", name=sun_title).click()
    table = panel.get_by_test_id("ctx-sun-days")
    tag = reply["panel"]["label_tags"]["assumed"]
    expect(
        table.locator(f"tr[data-indicator='{ids[0]}']").get_by_test_id("ctx-sun-tag")
    ).to_have_text(tag)
    row2 = table.locator(f"tr[data-indicator='{ids[1]}']")
    expect(row2.get_by_test_id("ctx-sun-value").get_by_test_id("ctx-gap")).to_be_visible()
    expect(row2.get_by_test_id("ctx-sun-note")).to_have_text("covers 27% of the place")
    expect(panel.get_by_test_id("ctx-sun-thin")).to_have_text(sun["thin_rule"])
    expect(panel.get_by_test_id("ctx-sun-correction")).to_have_text(sun["correction"])
    shoot(page, "sun-tab-assumed-thin")
    # The legend: one county with a value is too few for fifths; it says so, once. The sunny
    # yard is offered with a county open on the Answer.
    page.goto(f"{base_url}{PLACE}")
    item = sun_item(page)
    expect(item).to_be_enabled(timeout=30000)
    pick_sun(page)
    key = page.get_by_test_id("ctx-key")
    expect(key).to_have_attribute("data-day", ids[0])
    expect(key.locator(".key-step")).to_have_count(0)
    n = len(cols["geoid"])
    want = sun["few_counties"].replace("{n}", "1").replace("{of}", str(n))
    expect(key.get_by_test_id("ctx-key-few")).to_have_text(want)
    expect(key.get_by_test_id("ctx-key-basis")).to_have_text(sun["basis"])
    assert key.get_by_test_id("ctx-key-basis").inner_text().count("tiles") <= 1
    got = shown_classes(page)
    assert got[cols["geoid"][keep]] == "ctx_value"
    assert sum(c == "nodata" for c in got.values()) == n - 1
    # Another day keeps Testland's three counties: still too few for fifths (the server's rule).
    page.get_by_test_id("sun-days").locator(".ms-chip").nth(1).click()
    expect(key).to_have_attribute("data-day", ids[1])
    expect(key.locator(".key-step")).to_have_count(0)
    expect(key.get_by_test_id("ctx-key-few")).to_contain_text("3 of 4")
    shoot(page, "sun-layer-few-counties")
    assert watch.problems == []
    context.close()
