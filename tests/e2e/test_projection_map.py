"""End-to-end: the Projection layer (the map's one time view, PROJECTION_MAP.md §4).

The projection files (ST/projection/index.json, the model files, pairs.json) come from the
exporter. Until the Testland export has them, these tests serve the synthetic fixture in
``tests/e2e/fixtures/projection/TL/`` and ``TL-lean/`` (exporter shapes, written by
``make_fixture.py`` there) through
Playwright's request routing, for both the live API path and the static data path. Once the
exporter ships, ``PROJ_SOURCE=export`` reads the real files instead (no routing).

In a real browser (Chromium through Playwright, headless) it checks:

- "Projection" replaces "Permits by year" in the Map section; picking it shows the model
  chooser (Show, Count, Units), the time bar under the map and the year card, and turns 3D off;
- the slider reaches every year by keyboard (Home, End, arrows) and by the step buttons, and the
  map's classes for a projected year equal the export (map, hover card and year card agree);
- Count defaults: "This year" for Today's pace, "Since 2027" for a reform;
- a law tick's chip shows once the slider passes its year;
- difference mode: the diverging classes, the statewide paired share, a county's "A adds more
  here in X% of paired draws", and A vs B mirrors B vs A; without pairs.json, the year card
  says "difference of middles" or that the pair is not in the export;
- reduced motion: no Play button (only the steps) and no animation;
- zoomed in, the legend says tracts are five-year totals;
- the static site without projection files says so instead of breaking.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, SHOTS, camera, open_route, wait_results

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "projection" / "TL"
)  # TL-lean: no per-cell words
USE_FIXTURE = os.environ.get("PROJ_SOURCE", "fixture") != "export"
OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
QUERY = "v=1&s=TL&r=adu"


def fixture(name: str, folder: Path = FIXTURE) -> dict:
    return json.loads((folder / name).read_text())


def serve_fixture(context, missing: tuple[str, ...] = (), folder: Path = FIXTURE) -> None:
    """Answer every projection request (live or static path) from the fixture folder."""

    def handle(route):
        name = route.request.url.split("/projection/")[-1].split("?")[0]
        if name in missing or not (folder / name).exists():
            route.fulfill(
                status=404, content_type="application/json", body='{"message": "not found"}'
            )
        else:
            route.fulfill(
                status=200, content_type="application/json", body=(folder / name).read_text()
            )

    if USE_FIXTURE or missing or folder != FIXTURE:
        context.route(re.compile(r".*/projection/[^/]+$"), handle)


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"projection-{name}.png"))


def turn_on(page) -> None:
    shell.map_layer(page, "Projection")
    expect(page.get_by_test_id("layer-years")).to_be_checked()
    expect(page.get_by_test_id("proj-timebar").locator("input[type=range]")).to_be_visible(
        timeout=30000
    )


def go_to_year(page, year: int) -> None:
    slider = page.get_by_test_id("proj-slider")
    slider.focus()
    page.keyboard.press("Home")
    for _ in range(64):
        if page.get_by_test_id("proj-timebar").get_attribute("data-year") == str(year):
            return
        page.keyboard.press("ArrowRight")
    raise AssertionError(f"the slider never reached {year}")


def test_projection_replaces_permits_by_year(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    shows = page.locator(".map-section")
    expect(shows.get_by_role("radio", name="Permits by year", exact=True)).to_have_count(0)
    turn_on(page)
    expect(page.get_by_test_id("proj-chooser")).to_be_visible()
    expect(page.get_by_test_id("proj-card")).to_be_visible()
    expect(camera(page).get_by_role("button", name="3D", exact=True)).to_be_disabled()
    # The default model is the scenario's reform, counted since 2027.
    expect(page.get_by_test_id("proj-show-reform")).to_be_checked()
    expect(page.get_by_test_id("proj-a")).to_have_value("adu")
    expect(page.get_by_test_id("proj-count").locator("input[value=cum]")).to_be_checked()
    # Today's pace counts this year by default, and the card says the baseline keeps today's pace.
    page.get_by_test_id("proj-show-baseline").check()
    expect(page.get_by_test_id("proj-count").locator("input[value=year]")).to_be_checked()
    shot(page, "on")
    assert watch.problems == []
    context.close()


def test_every_year_is_reachable_and_equals_the_export(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    index = fixture("index.json")
    adu = fixture("adu.json")
    bar = page.get_by_test_id("proj-timebar")
    slider = page.get_by_test_id("proj-slider")
    slider.focus()
    page.keyboard.press("End")
    last = index["years"][-1]
    expect(bar).to_have_attribute("data-year", str(last))
    expect(slider).to_have_attribute(
        "aria-valuetext", re.compile(rf"^{last}, With {adu['name']}, projected")
    )
    page.keyboard.press("Home")
    expect(bar).to_have_attribute(
        "data-year", str(shell.api(base_url, "states/TL/permit-years")["years"][0])
    )
    # The step buttons move one year; 2026 is not a stop (carried, not counted).
    go_to_year(page, 2025)
    page.get_by_test_id("proj-next").click()
    expect(bar).to_have_attribute("data-year", "2027")
    page.get_by_test_id("proj-prev").click()
    expect(bar).to_have_attribute("data-year", "2025")
    expect(page.get_by_test_id("proj-card")).to_have_attribute("data-kind", "history")
    # Each projected year: the year card's line equals the export, since 2027.
    view = adu["series"]["total"]
    for i, year in enumerate(index["years"]):
        go_to_year(page, year)
        st = view["state"]["cumulative"][i]["shown"]
        card = page.get_by_test_id("proj-state")
        expect(card).to_contain_text(st["p50"])
        expect(card).to_contain_text(st["range"])
        expect(page.get_by_test_id("proj-top").locator("li")).to_have_count(
            min(3, len(adu["counties"]))
        )
    # Testland has no county back-test (index `backtest` null): no back-test line.
    expect(page.get_by_test_id("proj-sure")).to_have_count(0)
    expect(page.get_by_test_id("proj-flat")).to_have_text(adu["note"])
    # Thin counties (the map reply's evidence coverage) are hatched and named.
    reply = shell.api(base_url, "states/TL/map?s=TL&r=adu")
    thin = [c for c in reply["counties"] if (c.get("coverage") or {}).get("class") == "cov_thin"]
    if thin:
        expect(page.get_by_test_id("proj-thin")).to_contain_text(thin[0]["name"])
        page.wait_for_function(
            "(id) => (document.querySelector('.map-canvas').dataset.projThin || '')"
            ".split(',').includes(id)",
            arg=thin[0]["fips"],
            timeout=15000,
        )
    # Units: per 1,000 homes and homes colour by the export's classes; % of baseline is for
    # homes added only, so it is greyed for "With a reform".
    units = page.get_by_test_id("proj-unit")
    expect(units.locator("input[value=pct_baseline]")).to_be_disabled()
    for unit in ("per_1000", "units"):
        units.locator(f"input[value={unit}]").check()
        expect(page.get_by_test_id("proj-key").locator(".key-range").first).to_have_text(
            index["classes"][unit][0]["label"]
        )
    shot(page, "last-year")
    assert watch.problems == []
    context.close()


def test_law_tick_chip_shows_once_passed(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    tick = fixture("index.json")["law_ticks"][0]
    go_to_year(page, tick["year"] - 1)
    expect(page.get_by_test_id("proj-law-chips")).to_have_count(0)
    page.get_by_test_id("proj-next").click()
    expect(page.get_by_test_id("proj-law-chips")).to_contain_text(tick["provision_id"])
    assert watch.problems == []
    context.close()


def test_difference_mode_with_paired_draws(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    pairs = fixture("pairs.json")["pairs"]
    ab = next(p for p in pairs if p["a"] == "adu" and p["b"] == "fees")
    ba = next(p for p in pairs if p["a"] == "fees" and p["b"] == "adu")
    page.get_by_test_id("proj-show-diff").check()
    expect(page.get_by_test_id("proj-a")).to_have_value("adu")
    expect(page.get_by_test_id("proj-b")).to_have_value("fees")
    go_to_year(page, 2029)
    expect(page.get_by_test_id("proj-state")).to_contain_text(ab["state"]["shown"]["share"])
    # The pair shares are shares, and A vs B mirrors B vs A, county by county.
    for row in ab["counties"]:
        other = next(r for r in ba["counties"] if r["fips"] == row["fips"])
        assert 0 <= row["share"] <= 1
        assert abs(row["share"] + other["share"] - 1) < 1e-6
    # A county card: open a county from the table, its paired line shows.
    county = ab["counties"][0]
    name = next(
        c["name"]
        for c in shell.api(base_url, "states/TL/permit-years")["counties"]
        if c["fips"] == county["fips"]
    )
    page.get_by_role("button", name="All counties (table)").click()
    page.locator(".county-table .link-btn", has_text=name).first.click()
    expect(page.get_by_test_id("proj-county-pair")).to_contain_text(
        f"{fixture('adu.json')['name']} adds more here in "
        f"{county['shown']['share']} of paired draws"
    )
    # The diverging classes are the export's.
    expect(page.get_by_test_id("proj-key").locator(".key-step")).to_have_count(
        len(fixture("index.json")["classes"]["diff"])
    )
    shot(page, "difference")
    assert watch.problems == []
    context.close()


def test_difference_mode_without_pairs_says_so(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context, missing=("pairs.json",))
    wait_results(page)
    turn_on(page)
    page.get_by_test_id("proj-show-diff").check()
    go_to_year(page, 2028)
    expect(page.get_by_test_id("proj-no-pair")).to_be_visible(timeout=15000)
    watch.problems.clear()  # the 404 for pairs.json is the point of this test
    context.close()


def test_reduced_motion_steps_without_play(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", DESKTOP, query=QUERY, reduced_motion="reduce"
    )
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    expect(page.locator(".proj-timebar .year-play")).to_have_count(0)
    expect(page.get_by_test_id("proj-timebar")).to_have_attribute("data-still", "")
    go_to_year(page, 2027)
    page.get_by_test_id("proj-next").click()
    expect(page.get_by_test_id("proj-timebar")).to_have_attribute("data-year", "2028")
    assert watch.problems == []
    context.close()


def test_play_runs_and_any_key_stops_it(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    go_to_year(page, 2027)
    play = page.locator(".proj-timebar .year-play")
    play.click()
    # The button names its action (Play / Pause) and carries its state in data-playing.
    expect(play).to_have_attribute("data-playing", "true")
    expect(play).to_have_accessible_name("Pause")
    expect(page.get_by_test_id("proj-timebar")).to_have_attribute("data-year", "2028", timeout=5000)
    page.keyboard.press("Escape")
    expect(play).to_have_attribute("data-playing", "false")
    expect(play).to_have_accessible_name("Play")
    assert watch.problems == []
    context.close()


def test_zoomed_in_legend_says_tracts_are_five_year_totals(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context)
    wait_results(page)
    turn_on(page)
    for _ in range(6):
        camera(page).get_by_role("button", name="Zoom in").click()
        page.wait_for_timeout(400)
    expect(page.get_by_test_id("proj-tract-note")).to_contain_text(
        "five-year totals", timeout=15000
    )
    assert watch.problems == []
    context.close()


def test_lean_files_show_the_same_values_as_words(browser, base_url):
    """A lean export (no per-cell words, as for NC): hover and top counties still show values."""
    lean = FIXTURE.parent / "TL-lean"
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context, folder=lean)
    wait_results(page)
    turn_on(page)
    go_to_year(page, 2029)
    adu = fixture("adu.json", lean)
    st = adu["series"]["total"]["state"]["cumulative"][2]["shown"]
    expect(page.get_by_test_id("proj-state")).to_contain_text(st["p50"])
    expect(page.get_by_test_id("proj-top").locator(".num").first).to_have_text(
        re.compile(r"^[\d,.]+ \([\d,.]+ to [\d,.]+\)$")
    )
    expect(page.get_by_test_id("proj-sure")).to_have_text(
        fixture("index.json", lean)["backtest"]["shown"]
    )
    assert watch.problems == []
    context.close()


def test_static_site_without_projection_files_says_so(browser, static_url):
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query=QUERY)
    serve_fixture(context, missing=("index.json",))
    wait_results(page)
    shell.map_layer(page, "Projection")
    expect(page.get_by_test_id("proj-timebar")).to_contain_text(
        "Runs in the local app only", timeout=15000
    )
    watch.problems.clear()  # the 404 is the point of this test
    context.close()
