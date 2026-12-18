"""End-to-end: the simplified screens and the five-minute path.

One layer control, fewer tabs, one gap component:

- The left panel's "Map" section is the only control that picks what the map shades: one
  list of three colours (Homes added, What the law changes, Evidence coverage) and the
  Districts and Timeline switches, its layers exclusive; a funnel stage comes from Why; the legend
  only explains (no buttons but its classes); the camera (zoom, fit, 2D / 3D) is one row
  under the key and the search is alone at the bottom.
- The Reform screen (Why) is short by default with one row of jump links (Decision, Drivers
  and limits, then Steps, Evidence and Full detail, which sit in Expand; the assumptions are
  controls, in the left panel's closed Advanced fold); the State screen's results are one
  column with no tabs (the drivers and the full limits are in Why).
- With nothing switched on, State shows the baseline, its facts and the state's basics; the
  reform switches stay in the left panel (they are controls).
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
from colour_picker import colour_options, expect_colour, pick_colour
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
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    shows = page.locator('[data-zone="left"] .map-section')
    expect(shows).to_have_count(1)
    # "Colour by" (a list of three colours: no funnel stage, no sunny yard), the Districts
    # switch and the Timeline switch (off at first; the old Over time switch is gone) and no
    # line that says what the section or the map shows.
    expect(colour_options(shows)).to_have_count(3)
    expect(shows.locator("input[role=switch]")).to_have_count(2)
    expect(shows.get_by_test_id("layer-districts")).to_have_count(1)
    expect(shows.get_by_test_id("layer-timeline")).not_to_be_checked()
    expect(shows.get_by_test_id("layer-years")).to_have_count(0)
    expect(shows.get_by_test_id("map-now")).to_have_count(0)
    expect(shows.locator(".ctl-note")).to_have_count(0)
    expect(shows).not_to_contain_text("What the map shows")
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
    # The key only explains: its buttons are its classes, the small "i" that shows its long
    # words and its own fold (into a small chip); the county table's button is in the results.
    expect(key.locator("button:not(.key-chip):not(.key-info-btn):not(.key-min-btn)")).to_have_count(
        0
    )
    expect(key.get_by_test_id("legend-fold")).to_have_count(1)
    right = page.locator('[data-zone="right"]')
    expect(right.locator(".dock-head").get_by_test_id("county-table-button")).to_have_count(0)
    # On Why it sits under the headline ("What it adds, alone"), one button.
    expect(right.locator(".pv-table-foot").get_by_test_id("county-table-button")).to_have_text(
        "All counties (table)"
    )
    expect(right.get_by_test_id("county-table-button")).to_have_count(1)
    expect(key.get_by_test_id("key-layer")).to_have_text("Homes added · % of baseline · by county")
    # The camera is one row; the search is in the left panel (not over the map).
    cam = page.get_by_role("group", name="Map camera")
    for name in ("Zoom in", "Zoom out", "Fit view", "2D", "3D"):
        expect(cam.get_by_role("button", name=name, exact=True)).to_have_count(1)
    expect(page.locator(".hud-controls")).to_have_count(0)
    expect(page.locator('[data-zone="left"] .panel-find input[type=search]')).to_have_count(1)
    # Layers are exclusive ("Colour by" is one list): the law map, then coverage, which
    # switches the law map off.
    shell.map_layer(page, "What the law changes")
    expect_colour(shows, "law")
    expect(page.get_by_test_id("law-key")).to_be_visible(timeout=60000)
    shell.map_layer(page, "Evidence coverage")
    expect_colour(shows, "coverage")
    expect(page.get_by_test_id("law-key")).to_have_count(0)
    expect(key.get_by_test_id("key-layer")).to_have_text("Evidence coverage · by county")
    # The funnel stage is not a colour: it comes from Why's stage tabs, which still colour the
    # map; picking a colour takes the stage off.
    page.get_by_test_id("map-colour").click()
    expect(page.locator("[data-testid=map-colour-list] [role=option]")).to_have_count(3)
    expect(page.locator("[data-testid=map-colour-list]")).not_to_contain_text("Funnel stage")
    page.keyboard.press("Escape")
    stage = page.locator(".map-funnel").get_by_role("tab").nth(1)
    stage.click()
    expect(stage).to_have_attribute("aria-selected", "true")
    expect(page.get_by_test_id("map-fold")).to_have_attribute("data-layer", "funnel")
    expect(key.get_by_test_id("key-layer")).to_have_text("Funnel stage · by county")
    shell.map_layer(page, "Homes added")
    expect_colour(shows, "homes")
    expect(page.get_by_test_id("map-fold")).to_have_attribute("data-layer", "homes")
    shoot(page, "part-c-map-shows")
    # On State the law map is offered but greyed, with its reason.
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    wait_results(page)
    law = page.get_by_test_id("law-mode")
    expect(law).to_be_disabled()
    expect(law.locator(".ms-option-name")).to_have_text("What the law changes")
    expect(law.locator(".ms-why")).to_have_text("open Why for one reform")
    assert no_overlaps(page)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- tabs


def test_reform_has_four_tabs_and_state_none(browser, base_url):
    """Why is short by default, with one row of jump links (no tabs); Expand holds the rest."""
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    right = page.locator('[data-zone="right"]')
    jump = right.locator(".why-jump")
    expect(jump.get_by_role("link")).to_have_text(
        ["Decision", "Drivers and limits", "Steps", "Evidence", "Full detail"]
    )
    # The only tabs are the Results panel's two views (the reform's name, Why) and, in the Why
    # tab's own controls at its top, the funnel stages for the map; Why's parts are not
    # behind tabs.
    expect(right.locator(".result-tabs").get_by_role("tab")).to_have_text(
        ["Accessory dwelling units", "Why"]
    )
    assert (
        right.get_by_role("tab").evaluate_all(
            "(els) => els.filter((e) => !e.closest('.result-tabs')"
            " && !e.closest('[data-testid=why-controls] .map-funnel')).length"
        )
        == 0
    )
    expect(
        right.locator("[data-testid=why-controls] .map-funnel").get_by_role("tab")
    ).not_to_have_count(0)
    # The assumptions are hidden in the left panel's closed Advanced fold.
    expect(page.locator('[data-zone="left"] [data-testid=ctl-advanced]')).not_to_have_attribute(
        "open", ""
    )
    expect(page.locator('[data-zone="left"] #assumptions')).not_to_be_visible()
    # Nothing was dropped: the drivers and the limits in the short view's second part ...
    run = shell.run_of(base_url, ["adu"])
    jump.get_by_role("link", name="Drivers and limits").click()
    why = page.locator("#reform-side-panel-why")
    expect(why.locator("#drivers")).to_be_visible()
    expect(why.locator("#limits")).to_be_visible()
    for t in run["explanation"]["limits"]["reforms"]["adu"]["items"]:
        expect(why.locator("#limits")).to_contain_text(t["text"])
    # ... and, in Expand's full detail (open for this module), the brief preview under the
    # decision's step 5, drawn when opened.
    jump.get_by_role("link", name="Full detail").click()
    expect(right.get_by_test_id("look-expand")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#reform-side-panel-detail")).to_be_in_viewport()
    use = page.get_by_test_id("decision-view").locator("[data-step=use]")
    fold = use.get_by_test_id("brief-fold")
    expect(fold.locator(".brief-card")).to_have_count(0)
    fold.locator("summary").click()
    expect(fold.locator(".brief-card").first).to_be_visible(timeout=60000)
    # Step 3's link brings the Drivers and limits part into view.
    page.get_by_test_id("decision-view").get_by_role("button", name="Drivers and limits").click()
    expect(page.locator("#reform-side-panel-why")).to_be_in_viewport()
    # The State results are one column with no tabs: the drivers and the full limits live in
    # How it works (above); the answer keeps its first limit as a bullet.
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    wait_results(page)
    expect(right.get_by_test_id("pv-lead")).to_be_visible(timeout=60000)
    assert (
        right.get_by_role("tab").evaluate_all(
            "(els) => els.filter((e) => !e.closest('.result-tabs')).length"
        )
        == 0
    )
    first_limit = run["explanation"]["limits"]["reforms"]["adu"]["items"][0]["text"]
    expect(right.get_by_test_id("pv-limits")).to_contain_text(first_limit)
    # The headline holds the range once: no "Range: in eight of ten runs" bullet repeats it.
    freq = run["explanation"]["readouts"]["adu"]["frequency"]["text"]
    expect(right.get_by_test_id("pv-limits")).not_to_contain_text(freq)
    expect(right.get_by_test_id("pv-limits").locator("li")).to_have_count(1)
    # "4 How sure" in groups under sub-headings: Chances (one reform), Evidence, Not counted.
    # The chances are the run's own rows, one aligned row each ("At least N homes"), and the
    # headline card holds none; the first limit is the Not counted group's bullet. The checks
    # (the back-test, the plausibility strip, the baseline card) sit in the headline's Details.
    sure = right.get_by_test_id("pv-sure")
    chances = run["explanation"]["readouts"]["adu"].get("chances") or []
    heads = (["Chances"] if chances else []) + ["Evidence", "Not counted"]
    expect(sure.locator(".sure-sub")).to_have_text(heads)
    for testid in ("backtest-line", "baseline-card", "plausibility-line", "sure-checks"):
        expect(sure.get_by_test_id(testid)).to_have_count(0)
    lead = right.get_by_test_id("pv-lead")
    for testid in ("unit-line", "grade-chip", "lead-checks"):
        expect(lead.get_by_test_id(testid)).to_have_count(0)
    checks = shell.lead_details(page).get_by_test_id("lead-checks")
    rel = api(base_url, "validation?state=TL").get("reliability") or {}
    if any((rel.get(k) or {}).get("sentence") for k in ("state_range", "county_ranges")):
        expect(checks.get_by_test_id("backtest-line")).to_be_visible()
    expect(checks.get_by_test_id("baseline-card")).to_be_visible()
    expect(lead.get_by_test_id("unit-line")).to_be_visible()
    expect(lead.get_by_test_id("grade-chip")).to_be_visible()
    expect(right.get_by_test_id("pv-lead").get_by_test_id("pv-chances")).to_have_count(0)
    if chances:
        rows = sure.get_by_test_id("sure-chances").locator(".al-chance")
        expect(rows).to_have_count(len(chances))
        for dt in rows.locator("dt").all():
            expect(dt).to_have_text(re.compile(r"^At least [\d,]+ homes$"))
    expect(sure.get_by_test_id("sure-limits").get_by_test_id("pv-limits")).to_contain_text(
        first_limit
    )
    expect(sure.get_by_test_id("sure-evidence").get_by_test_id("data-line")).to_contain_text(
        re.compile(r"^Inputs\s*\d+ used · \d+ assumed · \d+ missing")
    )
    shoot(page, "part-c-state-one-column")
    assert watch.problems == []
    context.close()


def test_state_with_nothing_on_shows_the_baseline_and_basics(browser, base_url):
    """Nothing on: the baseline, its facts and the state's basics; no reform list (a control)."""
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    right = page.locator('[data-zone="right"]')
    lead = right.get_by_test_id("pv-lead")
    expect(lead).to_be_visible(timeout=30000)
    run = shell.run_of(base_url, [])
    base = next(x for x in run["explanation"]["headline"]["numbers"] if x["key"] == "baseline")
    expect(lead.locator(".lead-number")).to_have_text(base["shown"]["p50"])
    expect(lead.get_by_test_id("headline-middle")).to_have_text(
        f"range {base['shown']['p10']} to {base['shown']['p90']}"  # a baseline is never "likely"
    )
    expect(lead.get_by_test_id("pv-facts")).to_contain_text(run["explanation"]["span"])
    # The back-test: one short line, the STATE range's record (the county ranges' record is
    # never quoted as the state's); the export's sentences wait behind "How", county labelled.
    rel = api(base_url, "validation?state=TL").get("reliability") or {}
    state_r = rel.get("state_range") or {}
    county = rel.get("county_ranges") or {}
    said, who = (state_r, "state range") if state_r.get("sentence") else (county, "county ranges")
    # The card shows its label, number, range, bar and key rows only: the back-test and the
    # baseline card (with its tags) wait in its Details, closed by default.
    for testid in ("backtest-line", "baseline-card", "bc-fold-warning", "unit-line"):
        expect(lead.get_by_test_id(testid)).to_have_count(0)
    toggle = lead.get_by_test_id("xp-toggle")
    expect(toggle).to_have_count(1)
    expect(toggle).to_have_text(re.compile(r"Details$"))
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(lead).not_to_contain_text("How we got this")
    details = shell.lead_details(page)
    expect(details.get_by_test_id("baseline-card")).to_be_visible()
    if said.get("sentence") and said.get("cases"):
        line = details.get_by_test_id("backtest-line")
        expect(line).not_to_have_attribute("open", re.compile(".*"))
        expect(line.locator("summary")).to_have_text(
            f"Checked against the past: {who} caught {said['covered']:,} of {said['cases']:,}"
            " past cases. How"
        )
        expect(line.locator(".al-fold-body")).to_be_hidden()
        line.locator("summary").click()
        expect(line.locator(".al-fold-body")).to_contain_text(said["sentence"])
        if who == "state range" and county.get("sentence"):
            expect(line.get_by_test_id("backtest-county")).to_have_text(
                f"County ranges: {county['sentence']}"
            )
    # The reform switches are controls: they stay in the left panel only.
    expect(right.get_by_test_id("five-chooser")).to_have_count(0)
    expect(right).not_to_contain_text("Pick a reform to see")
    expect(right).not_to_contain_text("Each alone, against the baseline")
    # The state's basics: background only, never read by the estimate.
    basics = right.get_by_test_id("state-basics")
    expect(basics).to_be_visible()
    expect(basics.locator(".pv-label").first).to_contain_text("(not in the estimate)")
    expect(basics.locator(".sb-foot")).to_have_count(0)  # no note on how to read the dots
    shoot(page, "part-c-state-baseline")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- one gap component


def test_one_gap_component_everywhere(browser, base_url, static_url):
    # Legend with nothing on: "Unknown" for no data and "Nothing picked" for no reform.
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    expect(page.get_by_test_id("pv-lead")).to_be_visible(timeout=30000)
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
    # A card: the Reform screen with no reform it knows (nothing picked). The Why tab needs a
    # reform on, so the link switches one on.
    page.goto(f"{base_url}#/reform/nosuchreform?v=1&s=TL&r=adu")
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
    shell.map_layer(page, "What the law changes")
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
    expect(page.locator('[data-zone="right"]')).to_be_visible()
    # No reform on yet: no row of tabs.
    expect(page.locator(".result-tabs")).to_have_count(0)
    expect(page).to_have_url(re.compile(r"s=TL"))  # the only state this export holds
    # The address names the state, so the results open on its baseline (never "Pick a
    # state"): the lead number is the exported baseline's middle.
    run = static_file(switch_url, "TL/runs/adu.json")
    head = {x["key"]: x["shown"] for x in run["explanation"]["headline"]["numbers"]}
    expect(page.get_by_test_id("results-wait")).to_have_count(0, timeout=30000)
    expect(page.locator('[data-zone="right"] .lead-number')).to_have_text(
        head["baseline"]["p50"], timeout=30000
    )
    # 2. The five proposals, in the left panel: press the first.
    switches = page.locator('[data-zone="left"] [data-testid=ctl-reforms] .switch')
    expect(switches).to_have_count(5, timeout=30000)
    click(page.locator('[data-zone="left"] .switch[data-reform="adu"]'))
    # Task 1: the statewide outcome and its baseline, as exported.
    lead = page.locator('[data-zone="right"] .lead-number')
    expect(lead).to_have_text(f"{head['added']['p10']} to {head['added']['p90']}", timeout=30000)
    facts = page.locator('[data-zone="right"] [data-testid=pv-facts]')
    expect(facts).to_contain_text(head["baseline"]["p50"])
    expect(page.locator('[data-zone="right"]').get_by_test_id("pv-why")).to_be_visible()
    expect(page.locator(".result-tabs .result-tab")).to_have_text(
        ["Accessory dwelling units", "Why"]
    )
    # 3. The Reform screen (the decision of this reform alone) and 4. its law map.
    click(page.locator(".result-tabs").get_by_role("tab", name="Why", exact=True))
    # The five-step decision view sits in Why's Expand (kept open for this tab, as here).
    expand = page.locator('[data-zone="right"]').get_by_test_id("look-expand")
    expect(expand).to_have_attribute("aria-expanded", "true", timeout=30000)
    expect(page.get_by_test_id("decision-view")).to_be_visible(timeout=30000)
    # One pick in the left panel's "Colour by": open its list, press the law map (two clicks).
    pick_colour(page, "law")
    click.n += 2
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
    shell.open_controls(page)
    for sel in (
        ".map-section .ms-option",
        ".map-section .ms-switch",
        ".map-section .mc-button",
        ".map-section .ms-chip span",
        ".camera-stack .cam-btn",
    ):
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
