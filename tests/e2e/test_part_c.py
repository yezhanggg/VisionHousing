"""End-to-end: the simplified screens and the five-minute path.

One layer control, fewer tabs, one gap component:

- The left panel's "Map" section is the only control that picks what the map shades: one
  radio group with every layer in view (Homes added, What the law changes, Evidence coverage,
  Projection, Funnel stage, Districts, Sunny yard), its layers exclusive; the legend
  only explains (no buttons but its classes); the camera (zoom, fit, 2D / 3D) is one row
  under the key and the search is alone at the bottom.
- The Reform screen's full detail has four tabs (Decision, Funnel, Why and limits, Evidence;
  the assumptions are controls, in the left panel) and the State screen three (Results,
  Counties, Why and limits); everything the old tabs held is still there.
- With nothing switched on, State lists the five benchmarks as rows, each one press away.
- "No number here" is one component everywhere: six kinds, each with one word and one mark,
  on the legend, in the county table, on a card and in the static law view; counties with no
  data carry the same hatch on the map.
- The five-minute path on the static site: intro, the five proposals, the decision (range and
  baseline), the law map, one driver changed, a source, the hearing brief: at most 12 clicks,
  every number on the way equal to the exported files.
- On a phone the layer control and the camera keep 44 px targets and nothing scrolls sideways.
"""

from __future__ import annotations

import re
import time

import test_exports_follow_screen as efs
import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import (
    DESKTOP,
    PHONE,
    api,
    no_overlaps,
    no_sideways_scroll,
    open_route,
    shoot,
    static_file,
    wait_results,
)

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser
switch_url = efs.switch_url

GAP_WORDS = {
    "none_picked": "Nothing picked",
    "unknown": "Unknown",
    "measured_none": "Measured: none",
    "not_applicable": "Not applicable",
    "not_built": "Not in this build",
    "working": "Working",
}
MAX_CLICKS = 12


def check_gaps(page: Page) -> int:
    """Every gap on the page is one of the six kinds and says that kind's word.

    Kind, word and mark are read in one snapshot: a "Working" gap can turn into its answer
    between two separate reads under load, which once failed a clean-clone run.
    """
    page.wait_for_timeout(300)
    gaps = page.evaluate(GAPS_JS)
    for g in gaps:
        kind = g["kind"]
        assert kind in GAP_WORDS, kind
        if g["word"] is not None:
            assert " ".join(g["word"].split()) == GAP_WORDS[kind], g
        assert g["mark"] == kind, g
    return len(gaps)


GAPS_JS = """() => [...document.querySelectorAll('.gap[data-gap]')].map((g) => ({
  kind: g.dataset.gap,
  word: g.querySelector('.gap-word')?.textContent ?? null,
  mark: g.querySelector('.gap-mark')?.dataset.gap ?? null,
}))"""


# ---------------------------------------------------------------- one layer control


def test_one_map_layer_control(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL")
    wait_results(page)
    shows = page.locator('[data-zone="left"] .map-section')
    expect(shows).to_have_count(1)
    expect(shows.locator("input[name=map-layer]")).to_have_count(7)
    # The old switches are gone from everywhere else.
    for old in (
        ".year-toggle",
        ".district-btn",
        ".key-measures",
        ".key-measure-select",
        ".key-view",
    ):
        expect(page.locator(old)).to_have_count(0)
    expect(page.locator('[data-zone="right"]').get_by_test_id("law-mode")).to_have_count(0)
    key = page.locator(".map-legend")
    # The key only explains: its buttons are its classes and the small "i" that shows its long
    # words (the county table's button is in the right panel's header).
    expect(key.locator("button:not(.key-chip):not(.key-info-btn)")).to_have_count(0)
    expect(
        page.locator('[data-zone="right"] .dock-head').get_by_test_id("county-table-button")
    ).to_be_visible()
    expect(key.get_by_test_id("key-layer")).to_have_text("Homes added · % of baseline · by county")
    # The camera is one row; the search is in the left panel (not over the map).
    cam = page.get_by_role("group", name="Map camera")
    for name in ("Zoom in", "Zoom out", "Fit view", "2D", "3D"):
        expect(cam.get_by_role("button", name=name, exact=True)).to_have_count(1)
    expect(page.locator(".hud-controls")).to_have_count(0)
    expect(page.locator('[data-zone="left"] .panel-find input[type=search]')).to_have_count(1)
    # Layers are exclusive: the law map, then coverage switches the law map off.
    law = page.get_by_test_id("law-mode")
    law.check()
    expect(law).to_be_checked()
    expect(page.get_by_test_id("law-key")).to_be_visible(timeout=60000)
    shell.map_layer(page, "Evidence coverage")
    expect(law).not_to_be_checked()
    expect(page.get_by_test_id("law-key")).to_have_count(0)
    expect(key.get_by_test_id("key-layer")).to_have_text("Evidence coverage · by county")
    # Projection (it replaced Permits by year), then back to Homes added.
    from test_projection_map import serve_fixture  # the projection files (fixture until exported)

    serve_fixture(page.context)
    shell.map_layer(page, "Projection")
    expect(page.get_by_test_id("layer-years")).to_be_checked()
    expect(shows.get_by_role("radio", name="Evidence coverage")).not_to_be_checked()
    shell.map_layer(page, "Homes added")
    expect(shows.get_by_role("radio", name="Homes added")).to_be_checked()
    # The funnel stage is a layer too; the left panel's stage tabs follow it.
    shell.map_layer(page, "Funnel stage")
    expect(page.locator(".map-funnel").get_by_role("tab").nth(1)).to_have_attribute(
        "aria-selected", "true"
    )
    shoot(page, "part-c-map-shows")
    # On State the law map is offered but greyed, with its reason.
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    wait_results(page)
    law = page.get_by_test_id("law-mode")
    expect(law).to_be_disabled()
    expect(page.locator("#ms-why-law")).to_have_text(
        "Open one reform (Reform screen) to see what its law changes"
    )
    assert no_overlaps(page)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- tabs


def test_reform_has_four_tabs_and_state_three(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL")
    wait_results(page)
    right = page.locator('[data-zone="right"]')
    expect(right.get_by_role("tab")).to_have_text(
        ["Decision", "Funnel", "Why and limits", "Evidence"]
    )
    expect(page.locator('[data-zone="left"] #assumptions')).to_be_visible()
    # Nothing was dropped: drivers, what would narrow the range and the limits in one tab ...
    run = shell.run_of(base_url, ["adu"])
    right.get_by_role("tab", name="Why and limits").click()
    why = page.locator("#reform-side-panel-why")
    expect(why.locator("#drivers")).to_be_visible()
    expect(why.locator("#limits")).to_be_visible()
    for t in run["explanation"]["limits"]["reforms"]["adu"]["items"]:
        expect(why.locator("#limits")).to_contain_text(t["text"])
    # ... the brief preview under the decision's step 5, drawn when opened.
    right.get_by_role("tab", name="Decision").click()
    use = page.get_by_test_id("decision-view").locator("[data-step=use]")
    fold = use.get_by_test_id("brief-fold")
    expect(fold.locator(".brief-card")).to_have_count(0)
    fold.locator("summary").click()
    expect(fold.locator(".brief-card").first).to_be_visible(timeout=60000)
    # Step 3's link opens the merged tab.
    page.get_by_test_id("decision-view").get_by_role("button", name="Drivers and limits").click()
    expect(right.get_by_role("tab", name="Why and limits")).to_have_attribute(
        "aria-selected", "true"
    )
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    wait_results(page)
    expect(right.get_by_role("tab")).to_have_text(["Results", "Counties", "Why and limits"])
    right.get_by_role("tab", name="Why and limits").click()
    panel = page.locator("#results-panel-why")
    expect(panel.locator(".driver-list")).to_be_visible(timeout=60000)
    expect(panel.locator(".limit-group").first).to_be_visible()
    shoot(page, "part-c-state-tabs")
    assert watch.problems == []
    context.close()


def test_state_with_nothing_on_lists_the_five(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    expect(page.locator(".num-btn").first).to_be_visible(timeout=30000)
    chooser = page.get_by_test_id("five-chooser")
    rows = chooser.locator(".five-row")
    expect(rows).to_have_count(5)
    ranking = api(base_url, "states/TL/comparisons?part=ranking")["ranking"]
    ranges = ranking["benchmark"]["ranges"]
    for key, rec in ranges.items():
        row = chooser.locator(f'.five-row[data-reform="{key}"]')
        expect(row.locator(".five-range")).to_have_text(
            f"{rec['likely']}, middle {rec['shown']['p50']}", timeout=120000
        )
    rows.first.click()
    expect(page).to_have_url(re.compile(r"r=adu"))
    shoot(page, "part-c-five-chooser")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- one gap component


def test_one_gap_component_everywhere(browser, base_url, static_url):
    # Legend with nothing on: "Unknown" for no data and "Nothing picked" for no reform.
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    expect(page.locator(".num-btn").first).to_be_visible(timeout=30000)
    key = page.locator(".map-legend")
    expect(key.locator("[data-testid=key-gap][data-gap=unknown] .gap-word")).to_have_text("Unknown")
    expect(key.locator("[data-testid=key-gap][data-gap=none_picked] .gap-word")).to_have_text(
        "Nothing picked"
    )
    assert check_gaps(page) >= 2
    # The county table's twin cells use the same component.
    page.get_by_test_id("county-table-button").click()
    table_gaps = page.locator(".county-table [data-testid=table-gap]")
    expect(table_gaps.first).to_be_visible()
    expect(table_gaps.first.locator(".gap-word")).to_have_text("Nothing picked")
    # Every county the map shades as "no data" carries the hatch; the map says how many.
    reply = api(base_url, "states/TL/map?s=TL")
    nodata = sum(1 for c in reply["counties"] if c.get("class") == "nodata")
    expect(page.locator(".map-canvas")).to_have_attribute("data-gap-counties", str(nodata))
    # A card: the Place screen with nothing picked.
    page.goto(f"{base_url}#/place?v=1&s=TL")
    blocks = page.locator(".gap-block[data-gap=none_picked]")
    expect(blocks.first).to_be_visible(timeout=30000)
    expect(blocks.first.locator(".gap-word")).to_have_text("Nothing picked")
    assert check_gaps(page) >= 1
    assert watch.problems == []
    context.close()
    # The static law view: "Not in this build".
    context, page, watch = open_route(
        browser, static_url, "reform", DESKTOP, query="v=1&s=TL&r=adu"
    )
    page.get_by_test_id("law-mode").check()
    gap = page.get_by_test_id("law-key").locator(".gap[data-gap=not_built]")
    expect(gap.locator(".gap-word")).to_have_text("Not in this build", timeout=30000)
    expect(gap).to_contain_text("Runs in the local app only")
    check_gaps(page)
    shoot(page, "part-c-gap-static-law")
    context.close()


# ---------------------------------------------------------------- the five-minute path


class Clicks:
    """Counts the reader's clicks on the path."""

    def __init__(self) -> None:
        self.n = 0

    def __call__(self, locator) -> None:
        locator.click()
        self.n += 1


def test_five_minute_path_in_twelve_clicks(browser, switch_url):
    """Intro, five proposals, decision, law map, one driver, a source, the hearing brief."""
    t0 = time.monotonic()
    click = Clicks()
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script("localStorage.setItem('vh.tour.seen.v1', '1')")
    page = context.new_page()
    watch = shell.Watch(page, switch_url)
    missing: list[str] = []
    page.on("response", lambda r: r.status == 404 and missing.append(r.url))
    page.goto(switch_url)
    expect(page.locator("main.intro")).to_be_visible()
    # 1. Open the tool.
    click(page.get_by_role("link", name="Open the tool").first)
    expect(page.locator(".show-nav")).to_be_visible()
    expect(page).to_have_url(re.compile(r"s=TL"))  # the only state this export holds
    # 2. The five proposals: press the first.
    chooser = page.get_by_test_id("five-chooser")
    expect(chooser.locator(".five-row")).to_have_count(5, timeout=30000)
    click(chooser.locator('.five-row[data-reform="adu"]'))
    # Task 1: the statewide outcome and its baseline, as exported.
    run = static_file(switch_url, "TL/runs/adu.json")
    head = {x["key"]: x["shown"] for x in run["explanation"]["headline"]["numbers"]}
    lead = page.locator('[data-zone="right"] .lead-number')
    expect(lead).to_have_text(f"{head['added']['p10']} to {head['added']['p90']}", timeout=30000)
    base = page.locator('[data-zone="right"] .headline-row[data-key=baseline] .headline-value')
    expect(base).to_contain_text(head["baseline"]["p50"])
    expect(page.get_by_test_id("decision-view")).to_be_visible()
    # 3. The Reform screen (the decision of this reform alone) and 4. its law map.
    click(page.locator(".show-nav").get_by_role("link", name="How it works"))
    expect(page.get_by_test_id("decision-view")).to_be_visible(timeout=30000)
    click(page.get_by_test_id("law-mode"))
    expect(page.get_by_test_id("law-key")).to_be_visible(timeout=30000)
    # 5. Task 2: one uncertainty that could change the decision, moved to its high value.
    saved = static_file(switch_url, "TL/switch-ranges/adu.json")
    driver = saved["drivers"][0]
    change = page.get_by_test_id("decision-view").locator("[data-step=change]")
    row = change.locator(f'.switch-row[data-parameter="{driver["parameter"]}"]')
    click(row.locator('button[data-setting="high"]'))
    want = efs.range_text(driver["settings"]["high"]["state"])
    expect(change.get_by_test_id("switch-state")).to_have_text(f"{want['p10']} to {want['p90']}")
    # 6. Task 3: the source of the headline number.
    click(page.locator("#headline .num-btn").first)
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    rec = run["explanation"]["numbers"]["reform_results.adu.added"]
    expect(dialog).to_contain_text(rec["formula"][:40])
    expect(dialog).to_contain_text("Sources")
    page.keyboard.press("Escape")
    # 7-8. The hearing brief for this reform.
    click(
        page.locator('[data-zone="right"] .dock-actions').get_by_role(
            "button", name="Share and export"
        )
    )
    with context.expect_page() as pop:
        click(page.get_by_role("menuitem", name="Hearing brief (PDF)"))
    brief = pop.value
    brief.wait_for_load_state()
    assert "adu.hearing.html" in brief.url
    expect(brief.locator("h1")).to_contain_text("Hearing brief")
    assert click.n <= MAX_CLICKS, click.n
    assert time.monotonic() - t0 < 300
    print(f"five-minute path: {click.n} clicks, {time.monotonic() - t0:.0f} s")
    shoot(page, "part-c-path-end")
    # This export holds Testland only, without its law map: the intro's first look for
    # Pennsylvania and the law file are the only misses (the screen says "Not in this build").
    allowed = ("/data/PA/", "/data/TL/law_changes/")
    assert [u for u in missing if not any(a in u for a in allowed)] == [], missing
    assert [p for p in watch.problems if "status of 404" not in p] == [], watch.problems
    context.close()


# ---------------------------------------------------------------- phone


def test_phone_layer_control_and_camera_keep_44px(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", PHONE, query="v=1&s=TL&r=adu")
    wait_results(page)
    page.get_by_role("button", name="Open the controls and results").click()
    for sel in (".map-section .ms-option", ".map-section .ms-chip span", ".camera-stack .cam-btn"):
        boxes = page.locator(sel).evaluate_all(
            "(els) => els.filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect())"
            ".map((r) => [r.width, r.height])"
        )
        assert boxes, sel
        for w, h in boxes:
            assert w >= 43.5 and h >= 43.5, (sel, w, h)
    no_sideways_scroll(page, PHONE["width"])
    page.get_by_role("button", name="Back to the map").click()
    # The panels scroll inside the bottom sheet; the zones over the map stay clear.
    assert {"camera", "legend"} <= set(no_overlaps(page, skip=("left", "right")))
    shoot(page, "part-c-phone")
    assert watch.problems == []
    context.close()
