"""Browser checks for the Place screen's "State context" panel (headless, Testland).

- With no place picked, the panel is open: the state's values equal the API's printed texts,
  each beside its place among the states; the groups switch by keyboard; a group with nothing
  built says so (never a zero); "Counties side by side" lists every county.
- On a county's profile the panel is one click away (closed until its button is pressed); a
  value the publisher withheld prints "withheld by the publisher", grey, never 0; the (i)
  button opens the period, formula, caveat and source.
- The words the context layer bans never appear in the panel (the cap-rate denial only in a
  caveat); the State, Reform and Compare screens hold no context panel.
- The static site reads ST/context.json and prints the same texts; a tract page says its
  tract values are in the local app.
- At phone width nothing scrolls sideways and the panel's targets are at least 44 px.

Screenshots go to ``nopush/logs/shots/``.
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


def open_page(chromium, url: str, viewport=DESKTOP) -> tuple:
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
    return context, page, errors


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
    context, page, errors = open_page(browser, f"{base_url}#/place?v=1&s=TL")
    panel = page.locator(PANEL)
    expect(panel).to_be_visible(timeout=30000)
    expect(panel).to_have_attribute("data-level", "state")
    expect(panel.locator(".ctx-badge")).to_have_text(reply["badge"])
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
    panel = page.locator(PANEL)
    expect(panel).to_be_visible(timeout=30000)
    expect(panel.locator(".ctx-table")).to_have_count(0)  # closed: one click away
    page.get_by_test_id("open-context").click()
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


def test_tract_view_reads_tract_rows(browser, base_url):
    reply = api(base_url, "states/TL/context?level=tract&county=99001")
    cols = reply["values"]["tract"]["tl_investment_loan_share"]
    tract = cols["geoid"][cols["value_state"].index("suppressed")]
    context, page, errors = open_page(browser, f"{base_url}#/place/{tract}?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    panel = page.locator(PANEL)
    expect(panel).to_have_attribute("data-level", "tract", timeout=30000)
    panel.get_by_role("tab", name="Buyers").click()
    row = panel.locator("tr[data-indicator=tl_investment_loan_share]")
    expect(row.locator("td").first).to_contain_text("withheld by the publisher")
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
    context, page, errors = open_page(browser, f"{static_url}#/place?v=1&s=TL")
    panel = page.locator(PANEL)
    expect(panel.locator(".ctx-table").first).to_be_visible(timeout=30000)
    rows_equal(page, saved, "state", None)
    expect(panel.get_by_test_id("ctx-county-table")).to_be_visible()
    check_words(page)
    # A tract page: the static site has no tract values, and says so.
    tract = static_file(static_url, "TL/places/tracts-99001.json")["places"][0]["geoid"]
    page.goto(f"{static_url}#/place/{tract}?v=1&s=TL")
    page.get_by_test_id("open-context").click()
    expect(panel).to_have_attribute("data-level", "county", timeout=15000)
    expect(panel.locator("[data-testid=ctx-gap][data-kind=local]")).to_contain_text(
        saved["panel"]["words"]["local_only"]
    )
    rows_equal(page, saved, "county", "99001")
    shoot(page, "static-context-tract")
    assert errors == []
    context.close()


def test_phone_width(browser, base_url):
    context, page, errors = open_page(browser, f"{base_url}#/place?v=1&s=TL", viewport=PHONE)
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
