"""Browser checks for the "State context" panel (headless, Testland).

The panel sits in the closed Background drawer, "Background facts (not in the estimate)": at
the end of the Answer while no county is open (the state's values), and in a county's full
profile when one is open on the Answer (an old Place link opens it there).

- With no county open, the panel opens from the drawer: the state's values equal the API's
  printed texts, each beside its place among the states; the groups switch by keyboard; a
  group with nothing built says so (never a zero); "Counties side by side" lists every county.
- On a county open on the Answer the panel is one click away ("Background facts", closed
  until its button is pressed); a
  value the publisher withheld prints "withheld by the publisher", grey, never 0; the (i)
  button opens the period, formula, caveat and source.
- The words the context layer bans never appear in the panel (the cap-rate denial only in a
  caveat); the State, Reform and Compare screens show no context panel until it is asked for.
- A tract link opens its county (no tract view): the panel reads the county's rows, live and
  static, with no "tract values are in the local app" note.
- The static site reads ST/context.json and prints the same texts.
- At phone width nothing scrolls sideways and the panel's targets are at least 44 px.
- Sun and shade: the four days in season order print the API's value and range texts (a
  county with no value prints a gap, never a zero), the tile count, the yardstick and the
  limits; the sun height and shadow table equals the API's trimmed block, live and static.
- A county's top five moves equal the API's; the static site says they are in the local app.

Screenshots go to a git-ignored local folder.
"""

from __future__ import annotations

import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, api, no_sideways_scroll, shoot, static_file

from visionhousing.context.wording import banned_hits

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

PANEL = "[data-testid=context-panel]"


def open_page(chromium, url: str, viewport=DESKTOP, background: bool = False) -> tuple:
    context = chromium.new_context(viewport=viewport)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    missing: list[str] = []
    page.on("response", lambda r: r.status == 404 and missing.append(r.url))

    def console(m):
        # The static exporter does not write the patterns file yet (its wiring is queued);
        # that one 404 is expected, and the Patterns view says "in the local app".
        if m.type != "error":
            return
        if (
            "404" in m.text
            and missing
            and all(u.endswith("/context_patterns.json") for u in missing)
        ):
            return
        errors.append(m.text)

    page.on("console", console)
    page.goto(url)
    if background:
        # The state context sits in the closed Background drawer at the end of the Answer (off
        # the default path): open it, as a reader would.
        open_background(page)
    return context, page, errors


def open_background(page: Page) -> None:
    """Open the Answer's Background drawer, "Background facts (not in the estimate)"."""
    drawer = page.get_by_test_id("background")
    expect(drawer).to_be_attached(timeout=30000)
    expect(drawer.locator("summary")).to_contain_text("Background facts (not in the estimate)")
    if drawer.get_attribute("open") is None:
        drawer.locator("summary").click()
    expect(drawer).to_have_attribute("open", "")


def panel_text_outside_caveats(page: Page) -> str:
    return page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel).cloneNode(true);
          el.querySelectorAll('[data-caveat]').forEach((n) => n.remove());
          el.querySelectorAll('[data-testid=ctx-patterns]').forEach((n) => n.remove());
          return el.innerText;
        }""",
        PANEL,
    )


def check_words(page: Page) -> None:
    assert banned_hits(panel_text_outside_caveats(page)) == []
    full = page.locator(PANEL).evaluate(
        "(el) => { const c = el.cloneNode(true);"
        " c.querySelectorAll('[data-testid=ctx-patterns]').forEach((n) => n.remove());"
        " return c.innerText; }"
    )
    assert banned_hits(full, caveat=True) == []


def rows_equal(page: Page, reply: dict, level: str, geoid: str | None) -> int:
    """Every shown row's value text equals the reply's text for that place; returns the count."""
    rows = page.locator(f"{PANEL} .ctx-table:not(.ctx-wide) tbody tr[data-indicator]")
    n = rows.count()
    for i in range(n):
        row = rows.nth(i)
        ident = row.get_attribute("data-indicator")
        cols = reply["values"][level].get(ident)
        if cols is None:
            continue
        idx = 0 if geoid is None else cols["geoid"].index(geoid)
        cell = row.locator("td").first
        expect(cell).to_contain_text(cols["text"][idx])
    return n


def test_state_view_values_equal_the_api(browser, base_url):
    reply = api(base_url, "states/TL/context")
    context, page, errors = open_page(browser, f"{base_url}#/state?v=1&s=TL", background=True)
    panel = page.locator(PANEL)
    expect(panel).to_be_visible(timeout=30000)
    expect(panel).to_have_attribute("data-level", "state")
    # The panel shows before its reply lands; under a full suite's load that can take a while.
    expect(panel.locator(".ctx-badge")).to_have_text(reply["badge"], timeout=30000)
    expect(panel).to_contain_text(reply["banner"])
    titles = [g["title"] for g in reply["panel"]["groups"]]
    tabs = panel.get_by_role("tab")
    expect(tabs).to_have_count(len(titles))
    assert tabs.all_inner_texts() == titles
    # Migration (first tab) at state level: Testland's state row.
    assert rows_equal(page, reply, "state", None) >= 1
    us = reply["values"]["state"]["tl_net_migration_per_1000"]
    expect(panel.locator("tr[data-indicator=tl_net_migration_per_1000]")).to_contain_text(
        f"{us['us_rank'][0]} of {us['us_of']}"
    )
    # Keyboard: arrow to the next tab (jobs at large firms: published by county only).
    tabs.first.focus()
    page.keyboard.press("ArrowRight")
    expect(tabs.nth(1)).to_have_attribute("aria-selected", "true")
    expect(tabs.nth(1)).to_be_focused()
    expect(panel.locator("[data-testid=ctx-gap][data-kind=no_level]")).to_contain_text(
        reply["panel"]["words"]["county_only"]
    )
    # Growth rank: nothing built for Testland, said in words (never a zero).
    panel.get_by_role("tab", name="Growth rank").click()
    expect(panel.locator("[data-testid=ctx-gap][data-kind=not_built]")).to_contain_text(
        reply["panel"]["words"]["empty_group"]
    )
    # Counties side by side: every county, a withheld cell printed as withheld.
    table = panel.get_by_test_id("ctx-county-table")
    expect(table).to_be_visible()
    counties = {g for c in reply["values"]["county"].values() for g in c["geoid"]}
    expect(table.locator("tbody tr")).to_have_count(len(counties))
    check_words(page)
    expect(panel.get_by_test_id("ctx-patterns")).to_be_visible()
    shoot(page, "context-state")
    assert errors == []
    context.close()


def test_county_view_is_one_click_away_and_shows_withheld(browser, base_url):
    reply = api(base_url, "states/TL/context")
    jobs = reply["values"]["county"]["tl_large_firm_jobs_created"]
    geoid = jobs["geoid"][jobs["value_state"].index("suppressed")]
    context, page, errors = open_page(browser, f"{base_url}#/place/{geoid}?v=1&s=TL")
    # An old Place link opens the county on the Answer. Its context sits in the closed
    # Background drawer of its full profile: "Background facts" opens it, one click away.
    button = page.get_by_test_id("open-context")
    expect(button).to_be_visible(timeout=30000)
    # Closed until asked for (the county's detail shows at once, so the drawer is drawn, shut).
    for drawer in page.get_by_test_id("background").all():
        assert drawer.get_attribute("open") is None
    expect(page.locator(PANEL)).to_have_count(0)
    button.click()
    expect(page.get_by_test_id("background")).to_have_attribute("open", "")
    panel = page.locator(PANEL)
    expect(panel).to_be_visible(timeout=30000)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=15000)
    expect(panel).to_have_attribute("data-level", "county")
    rows_equal(page, reply, "county", geoid)
    panel.get_by_role("tab", name="Jobs at large firms").click()
    row = panel.locator("tr[data-indicator=tl_large_firm_jobs_created]")
    gap = row.locator("td").first.get_by_test_id("ctx-gap")
    expect(gap).to_have_attribute("data-kind", "withheld")
    # The app-wide gap: its word ("Unknown", hatched) and the panel's own reason.
    expect(gap).to_have_attribute("data-gap", "unknown")
    expect(gap.locator(".gap-text")).to_have_text("withheld by the publisher")
    assert "0" not in row.locator("td").first.inner_text()
    expect(row.locator(".ctx-swatch")).to_have_attribute("data-bin", "none")
    # (i): period, formula, caveat and source.
    info = row.locator(".ctx-info")
    info.click()
    expect(info).to_have_attribute("aria-expanded", "true")
    details = panel.get_by_test_id("ctx-details")
    defs = {d["id"]: d for d in reply["indicators"]}
    d = defs["tl_large_firm_jobs_created"]
    expect(details).to_contain_text(d["formula"])
    expect(details).to_contain_text(d["sources"][0]["name"])
    if d["caveat"]:
        expect(details.locator("[data-caveat]")).to_contain_text(d["caveat"])
    # Housing costs: the rent-yield stand-in carries its label tag.
    panel.get_by_role("tab", name="Housing costs").click()
    yield_row = panel.locator("tr[data-indicator=tl_gross_rent_yield]")
    expect(yield_row.locator(".ctx-tag").first).to_have_text(reply["panel"]["label_tags"]["proxy"])
    check_words(page)
    shoot(page, "context-county")
    assert errors == []
    context.close()


def test_tract_link_reads_its_county_rows(browser, base_url):
    """A tract link opens its county: the panel shows the county's rows, not the tract's."""
    tracts = api(base_url, "states/TL/context?level=tract&county=99001")
    cols = tracts["values"]["tract"]["tl_investment_loan_share"]
    tract = cols["geoid"][cols["value_state"].index("suppressed")]
    reply = api(base_url, "states/TL/context")
    county = reply["values"]["county"]["tl_investment_loan_share"]
    text = county["text"][county["geoid"].index("99001")]
    assert text != "withheld by the publisher"  # the tract's withheld value is not the county's
    context, page, errors = open_page(browser, f"{base_url}#/place/{tract}?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    panel = page.locator(PANEL)
    expect(panel).to_have_attribute("data-level", "county", timeout=30000)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=15000)
    assert rows_equal(page, reply, "county", "99001") >= 1
    panel.get_by_role("tab", name="Buyers").click()
    row = panel.locator("tr[data-indicator=tl_investment_loan_share]")
    expect(row.locator("td").first).to_contain_text(text)
    expect(row.locator("td").first).not_to_contain_text("withheld by the publisher")
    expect(panel.locator("[data-testid=ctx-gap][data-kind=local]")).to_have_count(0)
    assert errors == []
    context.close()


def test_decision_screens_hold_no_context(browser, base_url):
    context, page, _ = open_page(browser, f"{base_url}#/state?v=1&s=TL")
    for route in ("#/state", "#/reform/adu", "#/compare"):
        page.goto(f"{base_url}{route}?v=1&s=TL")
        page.wait_for_timeout(1500)
        expect(page.locator(PANEL)).to_have_count(0)
    context.close()


def test_static_site_prints_the_same_texts(browser, static_url):
    index = static_file(static_url, "TL/index.json")
    assert index.get("context") is True
    saved = static_file(static_url, "TL/context.json")
    context, page, errors = open_page(browser, f"{static_url}#/state?v=1&s=TL", background=True)
    panel = page.locator(PANEL)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=30000)
    rows_equal(page, saved, "state", None)
    expect(panel.get_by_test_id("ctx-county-table")).to_be_visible()
    check_words(page)
    # A tract link opens its county: the county's saved rows, no local-app note.
    tract = static_file(static_url, "TL/places/tracts-99001.json")["places"][0]["geoid"]
    page.goto(f"{static_url}#/place/{tract}?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    expect(panel).to_have_attribute("data-level", "county", timeout=15000)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=15000)
    expect(panel.locator("[data-testid=ctx-gap][data-kind=local]")).to_have_count(0)
    expect(panel).not_to_contain_text(saved["panel"]["words"]["local_only"])
    assert rows_equal(page, saved, "county", "99001") >= 1
    shoot(page, "static-context-tract")
    assert errors == []
    context.close()


def test_phone_width(browser, base_url):
    context, page, errors = open_page(
        browser, f"{base_url}#/state?v=1&s=TL", viewport=PHONE, background=True
    )
    expect(page.locator(f"{PANEL} .ctx-tab").first).to_be_attached(timeout=30000)
    no_sideways_scroll(page, PHONE["width"])
    heights = page.eval_on_selector_all(
        f"{PANEL} .ctx-tab, {PANEL} .ctx-info",
        "(els) => els.map((e) => parseFloat(getComputedStyle(e).minHeight))",
    )
    assert heights and min(heights) >= 44
    shoot(page, "phone-context")
    assert errors == []
    context.close()


def sun_rows_equal(page: Page, reply: dict, level: str, geoid: str | None) -> None:
    """The four sun rows are in season order and print the reply's own texts."""
    sun = reply["sun"]
    rows = page.locator(f"{PANEL} [data-testid=ctx-sun-days] tbody tr")
    expect(rows).to_have_count(len(sun["days"]))
    for i, d in enumerate(sun["days"]):
        row = rows.nth(i)
        expect(row).to_have_attribute("data-day", d["day"])
        expect(row.locator("th")).to_contain_text(d["label"])
        expect(row.get_by_test_id("ctx-sun-test")).to_have_text(d["test"])
        cols = reply["values"][level][d["id"]]
        idx = 0 if geoid is None else cols["geoid"].index(geoid)
        expect(row.get_by_test_id("ctx-sun-value")).to_contain_text(cols["text"][idx])
        if cols["value_state"][idx] == "observed":
            expect(row.get_by_test_id("ctx-sun-range")).to_contain_text(cols["range_text"][idx])
        else:  # a gap: its word and reason, never a zero
            expect(row.get_by_test_id("ctx-sun-value").get_by_test_id("ctx-gap")).to_be_visible()
            assert "0" not in row.get_by_test_id("ctx-sun-value").inner_text()


def geometry_equal(page: Page, g: dict) -> None:
    """The sun height and shadow table prints the server's trimmed block cell by cell."""
    box = page.locator(f"{PANEL} [data-testid=ctx-sun-geometry]")
    expect(box).to_contain_text(g["title"])
    expect(box.get_by_test_id("ctx-sun-where")).to_contain_text(g["where"])
    noon = box.locator("[data-testid=ctx-sun-noon] tbody tr")
    expect(noon).to_have_count(len(g["noon"]))
    for i, row in enumerate(g["noon"]):
        cells = noon.nth(i).locator("td")
        for j, cell in enumerate(row[1:]):
            expect(cells.nth(j)).to_contain_text(cell[0])
            if len(cell) > 1:
                expect(cells.nth(j)).to_contain_text(cell[1])
    lost = box.locator("[data-testid=ctx-sun-lost] tbody tr")
    expect(lost).to_have_count(len(g["lost"]))
    first = lost.first.locator("td")
    for j, cell in enumerate(g["lost"][0][2]):
        expect(first.nth(j + 1)).to_contain_text(cell[0])


def test_sun_view_equals_the_api(browser, base_url):
    reply = api(base_url, "states/TL/context")
    assert api(base_url, "states/TL/context/sun-geometry") == reply["sun"]["geometry"]
    context, page, errors = open_page(browser, f"{base_url}#/state?v=1&s=TL", background=True)
    panel = page.locator(PANEL)
    expect(panel).to_be_visible(timeout=30000)
    panel.get_by_role("tab", name="Sun and shade").click()
    sun = panel.get_by_test_id("ctx-sun")
    expect(sun).to_contain_text(reply["sun"]["title"])
    sun_rows_equal(page, reply, "state", None)
    expect(sun.get_by_test_id("ctx-sun-basis")).to_have_text(reply["sun"]["basis"])
    expect(sun.get_by_test_id("ctx-sun-yardstick")).to_have_text(reply["sun"]["yardstick"])
    limits = sun.get_by_test_id("ctx-sun-limits")
    limits.locator("summary").click()
    expect(limits.locator("li")).to_have_count(len(reply["sun"]["limits"]))
    expect(limits.locator("li").first).to_have_text(reply["sun"]["limits"][0])
    geometry_equal(page, reply["sun"]["geometry"])
    check_words(page)
    shoot(page, "context-sun-state")
    assert errors == []
    context.close()


def test_sun_county_view_and_gap(browser, base_url):
    reply = api(base_url, "states/TL/context")
    mar = reply["values"]["county"]["tl_sun_yard_mar20"]
    gap = mar["geoid"][mar["value_state"].index("missing")]
    seen = mar["geoid"][mar["value_state"].index("observed")]
    for geoid in (seen, gap):
        context, page, errors = open_page(browser, f"{base_url}#/place/{geoid}?v=1&s=TL")
        page.get_by_test_id("open-context").click()
        panel = page.locator(PANEL)
        expect(panel).to_have_attribute("data-level", "county", timeout=30000)
        panel.get_by_role("tab", name="Sun and shade").click()
        sun_rows_equal(page, reply, "county", geoid)
        assert errors == []
        context.close()


def test_county_view_lists_the_top_five_moves(browser, base_url):
    flows = api(base_url, "states/TL/context/flows?county=99001")
    assert flows["status"] == "ok" and flows["in"]
    context, page, errors = open_page(browser, f"{base_url}#/place/99001?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    panel = page.locator(PANEL)
    expect(panel).to_have_attribute("data-level", "county", timeout=30000)
    box = panel.get_by_test_id("ctx-flows")  # the Migration tab is the first
    expect(box).to_contain_text(flows["title"])
    for key in ("in", "out"):
        for row in flows[key]:
            expect(
                box.locator(f"[data-list={key}] li[data-geoid='{row['geoid']}']")
            ).to_contain_text(row["text"])
    expect(box.locator("li")).to_have_count(len(flows["in"]) + len(flows["out"]))
    check_words(page)
    assert errors == []
    context.close()


def test_static_site_sun_view_and_flows_note(browser, static_url):
    saved = static_file(static_url, "TL/context.json")
    assert saved["sun"]["status"] == "ok" and saved["sun"]["geometry"]["status"] == "ok"
    context, page, errors = open_page(browser, f"{static_url}#/state?v=1&s=TL", background=True)
    panel = page.locator(PANEL)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=30000)
    panel.get_by_role("tab", name="Sun and shade").click()
    sun_rows_equal(page, saved, "state", None)
    geometry_equal(page, saved["sun"]["geometry"])
    page.goto(f"{static_url}#/place/99001?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    expect(panel).to_have_attribute("data-level", "county", timeout=15000)
    box = panel.get_by_test_id("ctx-flows")
    expect(box.locator("[data-testid=ctx-gap]")).to_contain_text(
        saved["panel"]["flows"]["local_only"]
    )
    expect(box.locator("li")).to_have_count(0)
    assert errors == []
    context.close()


def test_phone_width_sun_tab(browser, base_url):
    context, page, errors = open_page(
        browser, f"{base_url}#/state?v=1&s=TL", viewport=PHONE, background=True
    )
    panel = page.locator(PANEL)
    expect(panel.locator(".ctx-tab").first).to_be_attached(timeout=30000)
    panel.get_by_role("tab", name="Sun and shade").click()
    expect(panel.get_by_test_id("ctx-sun-geometry")).to_be_visible()
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "phone-context-sun")
    assert errors == []
    context.close()
