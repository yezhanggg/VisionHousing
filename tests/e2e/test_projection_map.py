"""End-to-end: the timeline (the map year by year, web/js/ui/projection.js).

The projection files (ST/projection/index.json and the model files) come from the exporter.
These tests serve the synthetic fixture in ``tests/e2e/fixtures/projection/TL/`` and ``TL-lean/``
(exporter shapes with made-up values, written by ``make_fixture.py`` there) through Playwright's
request routing, for the live app and the static site alike, so a value on screen can only have
come from the file. ``PROJ_SOURCE=export`` reads the live server's own files instead (no
routing). One test reads the real static export of Testland, with no server at all.

In a real browser (Chromium through Playwright, headless) it checks:

- the "Timeline" switch in 3 Map is off by default and nothing of the timeline loads until it
  is on; on, one bar shows Play, the year, one column per year (past and model years apart)
  and the slider, with no line of notes; off again, it all goes;
- the slider reaches every year by keyboard (Home, End, arrows), and 2026 is not a stop; the
  counties' classes, the legend and the county card equal the files for a past year and a
  model year;
- the model years follow the scenario on the map: the reform alone, today's pace with no
  reform on, and today's pace (named in the legend) for a mix the export did not save;
- a model year missing from a file is tidy: no column, "no data" counties, no error;
- a lean file (no per-cell words) shows the same values, written from its numbers;
- Play steps through the years and any key stops it; with reduced motion there is no Play;
- another map layer or the 3D view switches the timeline off; a county open on the Answer
  stays open while the years move;
- no POST /api/v1/run fires for the timeline; the static site reads saved files only; on a
  phone the bar fits the screen and overlaps nothing.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import (
    DESKTOP,
    PHONE,
    SHOTS,
    camera,
    no_overlaps,
    no_sideways_scroll,
    open_controls,
    open_route,
    wait_results,
)

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "projection"
FIXTURE = FIXTURES / "TL"
LEAN = FIXTURES / "TL-lean"
USE_FIXTURE = os.environ.get("PROJ_SOURCE", "fixture") != "export"
OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
QUERY = "v=1&s=TL&r=adu"
# The map's palette for the four fixed classes (web/js/ui/map.js MEASURE_COLOURS).
CLASS_IDS = {"q1", "q2", "q3", "q4", "nodata"}


def fixture(name: str, folder: Path = FIXTURE) -> dict:
    return json.loads((folder / name).read_text())


def serve_fixture(context, folder: Path = FIXTURE, change=None) -> None:
    """Answer every projection request (live or static path) from the fixture folder.

    ``change(name, body)`` may edit a file's body before it is served.
    """

    def handle(route):
        name = route.request.url.split("/projection/")[-1].split("?")[0]
        path = folder / name
        if not path.exists():
            route.fulfill(
                status=404, content_type="application/json", body='{"message": "not found"}'
            )
            return
        body = json.loads(path.read_text())
        if change is not None:
            body = change(name, body)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    if USE_FIXTURE or folder != FIXTURE or change is not None:
        context.route(re.compile(r".*/projection/[^/]+$"), handle)


def watch_requests(page) -> dict[str, list[str]]:
    """Every timeline file asked for and every POST /api/v1/run, from now on."""
    seen: dict[str, list[str]] = {"files": [], "runs": []}

    def on(r) -> None:
        if "/projection/" in r.url:
            seen["files"].append(r.url)
        if r.method == "POST" and r.url.split("?")[0].rstrip("/").endswith("/api/v1/run"):
            seen["runs"].append(r.url)

    page.on("request", on)
    return seen


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"timeline-{name}.png"))


def switch(page):
    return page.locator(".map-section").get_by_test_id("layer-timeline")


def turn_on(page) -> None:
    expect(switch(page)).not_to_be_checked()
    switch(page).check()
    expect(switch(page)).to_be_checked()
    expect(page.get_by_test_id("tl-slider")).to_be_visible(timeout=30000)


def bar(page):
    return page.get_by_test_id("tl-bar")


def go_to_year(page, year: int) -> None:
    """Home, then one arrow at a time (each press waits for the bar to move).

    Each key goes to the slider itself (`press` focuses it first): a card that lands late in
    the right panel may take the keyboard for a moment.
    """
    slider = page.get_by_test_id("tl-slider")
    slider.press("Home")
    for _ in range(40):
        now = bar(page).get_attribute("data-year")
        if now == str(year):
            return
        slider.press("ArrowRight")
        expect(bar(page)).not_to_have_attribute("data-year", now)
    raise AssertionError(f"the slider never reached {year}")


def classes(page) -> dict[str, str]:
    return json.loads(bar(page).get_attribute("data-classes") or "{}")


def hover_county(page, base: str) -> dict:
    """Point at Testland's first county (its middle on the map); return its permit-years row.

    The pointer stays there while the slider moves by keyboard, so the card follows the year.
    """
    row = shell.api(base, "states/TL/permit-years")["counties"][0]
    canvas = page.locator(".map-canvas")
    page.wait_for_function(
        "(f) => f in JSON.parse("
        "document.querySelector('.map-canvas').dataset.countyPoints || '{}')",
        arg=row["fips"],
        timeout=30000,
    )
    x, y = canvas.evaluate("(el, f) => JSON.parse(el.dataset.countyPoints)[f]", row["fips"])
    at = canvas.bounding_box()
    page.mouse.move(at["x"] + x, at["y"] + y)
    expect(page.locator(".map-hover .map-hover-name").first).to_have_text(row["name"])
    return row


def test_timeline_is_off_until_switched_on_and_then_one_slim_bar(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    seen = watch_requests(page)
    wait_results(page)
    page.wait_for_timeout(1000)
    # Off by default: no bar, nothing of the timeline asked for.
    expect(switch(page)).not_to_be_checked()
    expect(bar(page)).to_have_count(0)
    assert seen["files"] == []
    seen["runs"].clear()
    turn_on(page)
    # One bar: Play, the year, the columns, the slider; no notes, no step buttons, no chips.
    tl = bar(page)
    expect(tl.get_by_role("button")).to_have_count(1)
    expect(tl.get_by_role("button", name="Play", exact=True)).to_be_visible()
    expect(tl.locator("p, .proj-chips, .proj-bar-note")).to_have_count(0)
    history = shell.api(base_url, "states/TL/permit-years")
    index = fixture("index.json")
    years = history["years"] + index["years"]
    expect(tl.locator(".tl-col")).to_have_count(len(years))
    expect(tl.locator(".tl-col.is-past")).to_have_count(len(history["years"]))
    expect(tl.locator(".tl-col.is-model")).to_have_count(len(index["years"]))
    # It opens on the latest past year; the map, the legend and the slider say so.
    expect(tl).to_have_attribute("data-year", str(history["latest"]))
    expect(page.get_by_test_id("tl-year")).to_have_text(str(history["latest"]))
    expect(page.get_by_test_id("key-layer")).to_have_text(
        f"Homes permitted · {history['latest']} · per 1,000 homes · by county"
    )
    # The files: the index and the scenario's model file, once each.
    names = sorted(u.split("/projection/")[-1] for u in seen["files"])
    assert names == ["adu.json", "index.json"], names
    # The 3D view is not on with it, and Show as (homes added) is not offered.
    expect(camera(page).get_by_role("button", name="3D", exact=True)).to_have_attribute(
        "aria-pressed", "false"
    )
    expect(page.get_by_test_id("map-units")).to_have_count(0)
    shot(page, "on")
    switch(page).uncheck()
    expect(bar(page)).to_have_count(0)
    expect(page.get_by_test_id("map-units")).to_be_visible()
    assert seen["runs"] == []
    assert watch.problems == []
    context.close()


def test_every_year_is_reachable_and_equals_the_files(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    seen = watch_requests(page)
    wait_results(page)
    seen["runs"].clear()
    turn_on(page)
    index = fixture("index.json")
    adu = fixture("adu.json")
    history = shell.api(base_url, "states/TL/permit-years")
    slider = page.get_by_test_id("tl-slider")
    slider.press("End")
    last = index["years"][-1]
    expect(bar(page)).to_have_attribute("data-year", str(last))
    # The model in short words, as on the left panel's pills.
    expect(slider).to_have_attribute("aria-valuetext", f"{last}, with ADUs, middle estimate")
    slider.press("Home")
    expect(bar(page)).to_have_attribute("data-year", str(history["years"][0]))
    # 2026 is not a stop (carried at today's pace, not counted): 2025 is followed by 2027.
    go_to_year(page, 2025)
    slider.press("ArrowRight")
    expect(bar(page)).to_have_attribute("data-year", "2027")
    # A past year: every county's class is the permit-years reply's.
    go_to_year(page, 2010)
    i = history["years"].index(2010)
    assert classes(page) == {c["fips"]: c["class"][i] for c in history["counties"]}
    expect(bar(page)).to_have_attribute("data-kind", "past")
    expect(page.get_by_test_id("tl-year")).not_to_have_class(re.compile(r"\bis-model\b"))
    row = hover_county(page, base_url)
    card = page.locator(".map-hover").first
    expect(card.locator(".hr-big")).to_have_attribute(
        "aria-label", row["shown"]["units"][i].split(" ")[0]
    )
    expect(page.get_by_test_id("tl-hover-line")).to_have_text(
        re.compile(r"^homes permitted in 2010( \(estimated\))?$")
    )
    # Each model year: the classes, the legend and the county card are the file's (ADUs).
    view = adu["series"]["total"]["year"]
    k = adu["counties"].index(row["fips"])
    for h, year in enumerate(index["years"]):
        go_to_year(page, year)
        expect(bar(page)).to_have_attribute("data-kind", "model")
        expect(bar(page)).to_have_attribute("data-model", "adu")
        assert classes(page) == {f: view["class"][n][h] for n, f in enumerate(adu["counties"])}
        assert set(classes(page).values()) <= CLASS_IDS
        expect(page.get_by_test_id("key-layer")).to_have_text(
            f"Homes permitted · {year} · with ADUs · per 1,000 homes · by county"
        )
    mid, lo, hi = re.match(r"^(\S+) \((.+) to (.+)\)$", view["shown"]["units"][k][-1]).groups()
    expect(card.locator(".hr-big")).to_have_attribute("aria-label", mid)
    expect(page.get_by_test_id("tl-hover-line")).to_have_text(
        f"homes permitted in {last}, likely {lo} to {hi}"
    )
    # The legend's classes are the export's (the same breaks before and after 2027).
    expect(page.locator(".map-legend .key-range")).to_have_text(
        [c["label"] for c in index["classes"]["per_1000"]]
    )
    shot(page, "last-year")
    assert seen["runs"] == []
    assert watch.problems == []
    context.close()


def test_model_years_follow_the_scenario_on_the_map(browser, base_url):
    """No reform: today's pace. A mix the export did not save: today's pace, named as such."""
    for query, model, words in (
        ("v=1&s=TL", "baseline", "today's pace"),
        ("v=1&s=TL&r=adu,fees", "baseline", "today's pace"),
        ("v=1&s=TL&r=fees", "fees", "with Fees"),
    ):
        context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=query)
        serve_fixture(context)
        wait_results(page)
        turn_on(page)
        go_to_year(page, 2028)
        expect(bar(page)).to_have_attribute("data-model", model)
        expect(page.get_by_test_id("key-layer")).to_contain_text(f"· 2028 · {words} ·")
        body = fixture(f"{model}.json")
        series = body["series"]["baseline" if model == "baseline" else "total"]["year"]
        assert classes(page) == {f: series["class"][n][1] for n, f in enumerate(body["counties"])}
        assert watch.problems == []
        context.close()


def test_a_missing_model_year_is_tidy(browser, base_url):
    """A model file without 2029 (its grids and its state row): no column, counties "no data"."""

    def drop_2029(name: str, body: dict) -> dict:
        if name != "adu.json":
            return body
        h = body["years"].index(2029)
        body["years"] = [y for y in body["years"] if y != 2029]
        for blk in body["series"].values():
            for part in ("year", "cumulative"):
                for key in ("p10", "p50", "p90", "per_1000", "class", "class_units"):
                    blk[part][key] = [r[:h] + r[h + 1 :] for r in blk[part][key]]
                blk[part].pop("shown", None)
            for part in ("year", "cumulative"):
                blk["state"][part] = [r for r in blk["state"][part] if r["year"] != 2029]
        return body

    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context, change=drop_2029)
    wait_results(page)
    turn_on(page)
    go_to_year(page, 2029)
    expect(bar(page).locator('.tl-col[data-year="2029"]')).to_have_class(re.compile(r"\bis-gap\b"))
    expect(bar(page).locator(".tl-col.is-gap")).to_have_count(1)
    assert set(classes(page).values()) == {"nodata"}
    hover_county(page, base_url)
    expect(page.locator(".map-hover .hr-big").first).to_have_text("No estimate")
    # The years either side still read their own values.
    go_to_year(page, 2030)
    assert set(classes(page).values()) <= CLASS_IDS - {"nodata"}
    assert watch.problems == []
    context.close()


def test_lean_files_show_the_same_values_as_words(browser, base_url):
    """A lean export (no per-cell words, as for NC): the card writes the file's numbers."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context, folder=LEAN)
    wait_results(page)
    turn_on(page)
    go_to_year(page, 2029)
    adu = fixture("adu.json", LEAN)
    view = adu["series"]["total"]["year"]
    assert "shown" not in view
    assert classes(page) == {f: view["class"][n][2] for n, f in enumerate(adu["counties"])}
    row = hover_county(page, base_url)
    k = adu["counties"].index(row["fips"])
    mid = view["p50"][k][2]
    # As the page writes a count (3 figures from 100 up, whole numbers below).
    want = f"{float(f'{mid:.3g}'):,.10g}" if mid >= 100 or mid < 1 else f"{mid:,.0f}"
    expect(page.locator(".map-hover .hr-big").first).to_have_attribute("aria-label", want)
    expect(page.get_by_test_id("tl-hover-line")).to_have_text(
        re.compile(r"^homes permitted in 2029, likely [\d,.]+ to [\d,.]+$")
    )
    assert watch.problems == []
    context.close()


def test_play_runs_and_any_key_stops_it(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    go_to_year(page, 2027)
    play = page.get_by_test_id("tl-play")
    play.click()
    # The button names its action (Play / Pause) and carries its state in data-playing.
    expect(play).to_have_attribute("data-playing", "true")
    expect(play).to_have_accessible_name("Pause")
    expect(bar(page)).to_have_attribute("data-year", "2028", timeout=5000)
    page.keyboard.press("Escape")
    expect(play).to_have_attribute("data-playing", "false")
    expect(play).to_have_accessible_name("Play")
    # From the last year, Play starts again at the first.
    page.get_by_test_id("tl-slider").press("End")
    play.click()
    expect(bar(page)).to_have_attribute("data-year", "2000")
    page.mouse.click(5, 450)
    expect(play).to_have_attribute("data-playing", "false")
    assert watch.problems == []
    context.close()


def test_reduced_motion_has_no_play_and_the_slider_still_works(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query=QUERY, reduced_motion="reduce"
    )
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    expect(page.get_by_test_id("tl-play")).to_have_count(0)
    expect(bar(page)).to_have_attribute("data-still", "")
    go_to_year(page, 2027)
    page.get_by_test_id("tl-slider").press("ArrowRight")
    expect(bar(page)).to_have_attribute("data-year", "2028")
    assert watch.problems == []
    context.close()


def test_other_layers_and_3d_switch_it_off_and_a_picked_county_stays(browser, base_url):
    fips = shell.api(base_url, "states/TL/permit-years")["counties"][0]["fips"]
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query=f"{QUERY}&c={fips}"
    )
    serve_fixture(context)
    wait_results(page)
    county = page.get_by_test_id("county-answer")
    expect(county).to_be_visible(timeout=30000)
    tracts = page.get_by_test_id("tract-key")
    page.wait_for_timeout(1500)
    had = tracts.count()
    turn_on(page)
    go_to_year(page, 2028)
    # The county stays open (and outlined on the map) while the years move; its tracts
    # (ui/tract-layer.js) leave the map and the legend while the timeline is on.
    expect(county).to_be_visible()
    assert f"c={fips}" in page.url
    expect(tracts).to_have_count(0)
    switch(page).uncheck()
    expect(tracts).to_have_count(had)
    turn_on(page)
    # The 3D view switches the timeline off.
    camera(page).get_by_role("button", name="3D", exact=True).click()
    expect(bar(page)).to_have_count(0)
    expect(switch(page)).not_to_be_checked()
    camera(page).get_by_role("button", name="2D", exact=True).click()
    # Another layer (the Districts switch, where the state has districts) does too; switching
    # the timeline on switches that layer off.
    turn_on(page)
    districts = page.locator(".map-section").get_by_test_id("layer-districts")
    if districts.is_enabled():
        districts.check()
        expect(bar(page)).to_have_count(0)
        expect(switch(page)).not_to_be_checked()
        turn_on(page)
        expect(districts).not_to_be_checked()
    assert watch.problems == []
    context.close()


def test_static_site_reads_the_saved_files_only(browser, static_url):
    """The real static export of Testland, no server: saved files only, no engine."""
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query=QUERY)
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url))
    wait_results(page)
    asked.clear()
    turn_on(page)
    index = shell.static_file(static_url, "TL/projection/index.json")
    expect(bar(page).locator(".tl-col")).to_have_count(26 + len(index["years"]))
    go_to_year(page, index["years"][0])
    expect(bar(page)).to_have_attribute("data-model", "adu")
    assert set(classes(page).values()) <= CLASS_IDS
    assert not [u for u in asked if "/api/" in u], asked
    files = sorted({u.split("/data/TL/")[-1] for u in asked if "/data/TL/" in u})
    assert set(files) <= {"projection/index.json", "projection/adu.json", "permit-years.json"}
    assert "projection/index.json" in files and "projection/adu.json" in files
    assert watch.problems == []
    context.close()


def test_phone_bar_fits_and_overlaps_nothing(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", PHONE, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    handle = page.locator(".sheet-handle")
    handle.click()
    open_controls(page)
    switch(page).scroll_into_view_if_needed()
    switch(page).check()
    # The bar waits, hidden, under the sheet pulled up, and shows over the sheet at rest.
    expect(bar(page)).to_be_hidden()
    handle.click()
    expect(handle).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_test_id("tl-slider")).to_be_visible(timeout=30000)
    go_to_year(page, 2029)
    # Once the sheet has settled: the bar, the legend, the camera row and the chat box overlap
    # nothing (the panels scroll inside the sheet, as in the other phone checks), and the bar
    # sits above the sheet.
    seen = no_overlaps(page, skip=("left", "right"))
    assert {"timebar", "legend", "camera", "chat"} <= set(seen)
    box = bar(page).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"]
    assert box["y"] + box["height"] <= page.locator(".hud-sheet").bounding_box()["y"] + 1
    no_sideways_scroll(page, PHONE["width"])
    shot(page, "phone")
    assert watch.problems == []
    context.close()
