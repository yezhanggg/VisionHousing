"""End-to-end: the interface's leftover fixes, on the static build with the committed exports.

On the static build (Pennsylvania, Maine and North Carolina), this checks:

- a link to a Pennsylvania bill's Why with another state (``#/reform/pa_sb1346?v=1&s=ME``)
  says so in plain words, "This is a Pennsylvania bill; it is not available in Maine.", with a
  link back to the state's results, shows no server message, and never asks for the bill (no
  run, map, law or funnel file of it); picking Maine while a bill's Why is open says the same
  and asks for nothing of the bill in Maine; a link that switches a bill on with Maine leaves
  the bill out and says so in the link note;
- the Answer's "Current law" line for Pennsylvania's ADU reform carries its tiny map: one
  picture (role "img") whose name says what it shows, then counts the counties by the law
  reply's own answer for each, the same counts the exported reply holds, adding up to the
  counties drawn; North Carolina, where the engine applies state law itself, says the law's
  sentence from the export instead and draws no map;
- the state chooser's squares meet WCAG AA: the state in view (white on the strong accent)
  and every other covered state read at 4.5:1 or more on their square;
- the tool's one heading (h1, hidden from sight, the state's name) sits inside the main
  landmark, and no h1 on the page is outside a landmark;
- Over time, "Added by ADUs" in "% of baseline": the top-county list's heading names the
  ranking the export used, by that ranking's own title in the export (never "ranked by
  homes" alone over a list ranked by % of baseline).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

if __name__ != "__main__":
    import test_design_system as ds
    import test_round6_a11y as r6

    from visionhousing.export_static import read_saved

    browser = ds.browser
    site_url = ds.site_url

DESKTOP = {"width": 1440, "height": 900}
BILLS = ("pa_sb1346", "pa_hb2186")
RIGHT = '[data-zone="right"]'

# ui/tiny-map.js CLASS_WORDS for the law classes (`law_<answer>`); anything else has no value.
LAW_WORDS = {
    "already_allowed": "already allowed",
    "changed_condition": "allowed with a changed condition",
    "newly_allowed": "newly allowed",
    "unresolved": "unknown",
    "outside": "outside the bill",
}
NO_VALUE = "with no value"
ITEM_RE = re.compile(r"^(\d+) (?:county|counties) (.+)$")


def open_static(browser, site_url, route: str, *states: str):
    """A page on the static site, noting every request that names a Pennsylvania bill."""
    ds.need(*states)
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script(ds.TOUR_SEEN)
    page = context.new_page()
    watch = ds.shell.Watch(page, site_url)
    asked: list[str] = []
    page.on("request", lambda r: any(b in r.url for b in BILLS) and asked.append(r.url))
    page.goto(f"{site_url}{route}")
    return context, page, watch, asked


def law_reply(st: str, reform: str = "adu") -> dict:
    return read_saved(ds.DATA / st / "law_changes" / f"{reform}.json")["changes"]


def bring_law_line_near(page) -> None:
    # The line is drawn once it comes near the screen (ui/answer-lines.js `WhenNear`).
    page.get_by_test_id("next-why").scroll_into_view_if_needed(timeout=60000)


# ----------------------------------------------------------------------------- PA bills


def test_pa_bill_link_in_another_state_says_so_and_asks_nothing(browser, site_url):
    context, page, watch, asked = open_static(
        browser, site_url, "#/reform/pa_sb1346?v=1&s=ME", "PA", "ME"
    )
    note = page.get_by_test_id("bill-not-offered")
    expect(note).to_be_visible(timeout=60000)
    expect(note).to_contain_text("PA Senate Bill 1346")
    expect(note).to_contain_text("This is a Pennsylvania bill; it is not available in Maine.")
    back = note.get_by_role("link", name="Back to the results for Maine")
    expect(back).to_have_attribute("href", re.compile(r"^#/state\?v=1&s=ME$"))
    # The left panel says the same and offers Maine's own reforms.
    expect(page.locator("#ctl-own")).to_have_text("Not available in Maine: pick a reform below")
    ds.quiet(page)
    right = page.locator(RIGHT)
    expect(right).not_to_contain_text("reform_not_available")
    expect(right.locator(".status-line.is-error")).to_have_count(0)
    expect(right.get_by_test_id("why-parts")).to_have_count(0)
    assert asked == [], asked
    back.click()
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=ME$"))
    expect(page.get_by_test_id("bill-not-offered")).to_have_count(0)
    ds.quiet(page)
    assert asked == [], asked
    assert watch.problems == []
    context.close()


def test_picking_another_state_on_a_pa_bill_says_so(browser, site_url):
    context, page, watch, asked = open_static(
        browser, site_url, "#/reform/pa_sb1346?v=1&s=PA", "PA", "ME"
    )
    expect(page.get_by_test_id("why-parts")).to_be_visible(timeout=60000)
    ds.quiet(page)
    tiles = page.get_by_test_id("state-tiles")
    expect(tiles).to_be_visible()
    tiles.locator('.sc-tile[data-code="ME"]').click()
    expect(page).to_have_url(re.compile(r"#/reform/pa_sb1346\?v=1&s=ME$"))
    note = page.get_by_test_id("bill-not-offered")
    expect(note).to_contain_text(
        "This is a Pennsylvania bill; it is not available in Maine.", timeout=60000
    )
    ds.quiet(page)
    in_maine = [u for u in asked if "/ME/" in u or "ME%2F" in u or "s=ME" in u]
    assert in_maine == [], in_maine
    assert watch.problems == []
    context.close()


def test_link_with_a_pa_bill_and_another_state_leaves_the_bill_out(browser, site_url):
    context, page, watch, asked = open_static(
        browser, site_url, "#/state?v=1&s=ME&r=pa_hb2186", "ME"
    )
    expect(page.get_by_test_id("link-dropped")).to_contain_text(
        "PA House Bill 2186 (a Pennsylvania bill; not available in Maine)", timeout=60000
    )
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=ME$"))
    ds.quiet(page)
    assert asked == [], asked
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- law line


def test_pa_adu_law_line_has_its_tiny_map_named_from_the_reply(browser, site_url):
    reply = law_reply("PA")
    assert reply["counties"], "the PA ADU law reply holds no counties"
    sw = reply["statewide"]
    context, page, watch, _ = open_static(browser, site_url, "#/state?v=1&s=PA&r=adu", "PA")
    bring_law_line_near(page)
    line = page.get_by_test_id("law-line")
    expect(line).to_be_visible(timeout=60000)
    # The line's figures are the reply's own text.
    unknown = (sw.get("unresolved_share") or {}).get("shown")
    if unknown:
        expect(line).to_contain_text(f"unknown on {unknown}")
    newly = ((sw.get("classes") or {}).get("newly_allowed") or {}).get("share", {}).get("shown")
    if newly:
        expect(line).to_contain_text(f"newly allowed on {newly}")
    r6.wait_tiny(page, "tiny-map-law")
    figure = page.get_by_test_id("tiny-map-law")
    expect(figure).to_have_count(1)
    pic = figure.locator("svg[role=img]")
    expect(pic).to_have_count(1)
    t = next(x for x in page.evaluate(r6.TINY_JS) if x["testid"] == "tiny-map-law")
    r6.check_tiny(t)
    name = t["name"]
    assert name.startswith("Each county by what its rule in force already allows for ADUs"), name
    # The counts in the name are the reply's own answers, county by county.
    by_fips = {c["fips"]: LAW_WORDS.get(c["answer"], NO_VALUE) for c in reply["counties"]}
    want: dict[str, int] = {}
    for word in by_fips.values():
        want[word] = want.get(word, 0) + 1
    if t["paths"] > len(by_fips):
        want[NO_VALUE] = want.get(NO_VALUE, 0) + t["paths"] - len(by_fips)
    items = name.split(". ")[-1].rstrip(".").split(", ")
    got: dict[str, int] = {}
    counts = []
    for item in items:
        m = ITEM_RE.match(item)
        assert m, (item, name)
        got[m.group(2)] = int(m.group(1))
        counts.append(int(m.group(1)))
    assert got == want, (got, want)
    assert counts == sorted(counts, reverse=True), name
    assert watch.problems == []
    context.close()


def test_nc_law_line_says_the_state_law_and_draws_no_map(browser, site_url):
    rule = law_reply("NC").get("engine_rule")
    if not rule:
        pytest.skip("the committed NC ADU law reply has no engine rule (re-export?)")
    context, page, watch, _ = open_static(browser, site_url, "#/state?v=1&s=NC&r=adu", "NC")
    bring_law_line_near(page)
    line = page.get_by_test_id("law-line")
    expect(line).to_be_visible(timeout=60000)
    law = rule.get("law") or "State law"
    sh = rule.get("already_legal_share", {}).get("shown") or {}
    if sh.get("low") and sh.get("high"):
        said = f"{law} already allows the benchmark on {sh['low']} to {sh['high']}"
        said += " of the lots in scope"
    else:
        said = f"{law} applies where it reaches"
    expect(line).to_contain_text(said)
    expect(line).to_contain_text("town rules are not read.")
    ds.quiet(page)
    expect(page.get_by_test_id("tiny-map-law")).to_have_count(0)
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- a11y


def test_state_chooser_squares_meet_aa_contrast(browser, site_url):
    context, page, watch, _ = open_static(browser, site_url, "#/state?v=1&s=PA&r=adu", "PA")
    tiles = page.get_by_test_id("state-tiles")
    expect(tiles).to_be_visible(timeout=60000)
    expect(tiles.locator(".sc-tile.is-now")).to_have_attribute("data-code", "PA")
    ds.quiet(page)
    rows = page.evaluate(r6.CONTRAST_JS, "[data-testid=state-tiles]")
    assert any(r["text"] == "PA" for r in rows), rows
    assert [r for r in rows if r["ratio"] < r["need"]] == []
    assert watch.problems == []
    context.close()


LANDMARKS = "main, [role=main], header, nav, aside, footer, [role=region], [role=dialog]"
OUTSIDE_LANDMARK_JS = """(marks) => [...document.querySelectorAll('h1')]
  .filter((h) => !h.closest('[hidden]') && !h.closest(marks))
  .map((h) => h.textContent.trim())"""


def test_tool_heading_sits_inside_main(browser, site_url):
    context, page, watch, _ = open_static(browser, site_url, "#/state?v=1&s=PA&r=adu", "PA")
    heading = page.locator(".shell:not([hidden]) main h1")
    expect(heading).to_have_count(1, timeout=60000)
    expect(heading).to_have_text("Pennsylvania")
    assert page.evaluate(OUTSIDE_LANDMARK_JS, LANDMARKS) == []
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- over time


def lead_lower(title: str) -> str:
    """The export's title as the heading writes it after "ranked by" (ui/projection.js)."""
    return title[0].lower() + title[1:] if re.match(r"^[A-Z][a-z]", title) else title


def test_over_time_top_list_names_the_pct_of_baseline_ranking(browser, site_url):
    ranks = read_saved(ds.DATA / "PA" / "projection" / "adu.json")["ranks"]["added"]
    titles = {ranks[c]["pct_baseline"]["title"] for c in ("year", "cumulative")}
    context, page, watch, _ = open_static(browser, site_url, "#/state?v=1&s=PA&r=adu", "PA")
    switch = page.get_by_test_id("layer-years")
    expect(switch).to_be_attached(timeout=60000)
    ds.quiet(page)
    switch.check()
    expect(page.get_by_test_id("proj-slider")).to_be_visible(timeout=60000)
    page.get_by_test_id("proj-show-added").check()
    unit = page.get_by_test_id("proj-unit").locator("input[value=pct_baseline]")
    expect(unit).to_be_enabled()
    unit.check()
    # The last year is a projected one: the card lists the top counties.
    page.get_by_test_id("proj-slider").focus()
    page.keyboard.press("End")
    heading = page.get_by_test_id("proj-top-basis")
    expect(heading).to_have_attribute("data-basis", "pct_baseline", timeout=30000)
    text = heading.inner_text().strip()
    assert text in {f"Top counties, ranked by {lead_lower(t)}; figure: homes" for t in titles}, (
        text,
        titles,
    )
    assert text != "Top counties, ranked by homes", text
    assert watch.problems == []
    context.close()
