"""End-to-end: one county on the Answer (the old Place tab, folded into the Answer).

On Testland (the live build, the same server as tests/e2e/test_shell.py), this checks that:

- clicking a county on the State map keeps the Results on the Answer tab (there is no Place
  tab) and heads the Answer with the county section, whose figures equal the map reply's
  county record: its middle, its likely range (a number button that opens the formula), its
  rank among the counties, its baseline and the change from it; the state's results follow
  under it; the county is in the address (``c=``) and stays selected on the map;
- the short view is the headline and at most four key facts (with a reform on: the baseline,
  the change and the rank); with no reform on, the headline is the homes permitted under
  current law as a likely range with its middle, then the rank and three profile facts
  (homes, permits, people), and no notes;
- Expand shows the county's details and full profile (its key figures, districts, section
  cards and the "More detail" fold with its sources), the same Expand as on Compare and Why;
- "Back to Testland" and the close button take the county off the Answer, give the keyboard
  back and let the address go; a reload with ``c=`` reopens the county, and the Answer tab,
  pressed on Compare, opens it again;
- old Place links (``#/place/<fips>``, ``#/place``) open the Answer, with that county;
  Compare's own county panel links to the county on the Answer;
- by keyboard alone: on the map, Right steps to a county and Enter opens it on the Answer with
  the keyboard on its name; Esc closes it and the keyboard goes back to the map;
- on a phone (390 x 844) the county section fits: nothing scrolls sideways, the floating zones
  do not overlap, and every target in it is 44 px or more.

Screenshots go to a git-ignored local folder.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, api, no_overlaps, no_sideways_scroll, open_route, shoot

base_url = shell.base_url
browser = shell.browser

# The county's short view is the default here (conftest.py opens every Expand otherwise).
PREVIEW_PANEL = True

QUERY = "v=1&s=TL&r=adu"
SLOW = 60000
RIGHT = '[data-zone="right"]'

# Targets under 44 px inside the county section (the same rules as test_shell's phone check:
# inline number buttons and words in a sentence keep their line height).
SMALL_JS = """() => [...document.querySelectorAll(
    '[data-testid=county-answer] :is(a[href], button, select, input, [role=tab], summary)')]
  .filter((el) => {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.disabled) return false;
    if (el.closest('[hidden], .visually-hidden')) return false;
    if (r.bottom <= 0 || r.top >= innerHeight) return false;
    if (r.right <= 0 || r.left >= innerWidth) return false;
    if (el.matches('.term, .num-btn, .link-btn, .fact-src, .about-sum')) return false;
    if (el.closest('p, li > span')) return false;
    return r.width < 43.5 || r.height < 43.5;
  })
  .map((el) => { const r = el.getBoundingClientRect(); const w = el.innerText.trim().slice(0, 30);
    return `${el.className} "${w}" ${r.width | 0}x${r.height | 0}`; })"""


def county_of(base: str, fips: str) -> tuple[dict, dict]:
    """The map reply's record for one county, and its row in the reply's first ranking."""
    reply = api(base, f"states/TL/map?{QUERY}")
    row = next(c for c in reply["counties"] if c["fips"] == fips)
    rank = next(r for r in reply["rankings"][0]["rows"] if r["fips"] == fips)
    return row, {"rank": rank, "label": reply["rankings"][0]["label"]}


def check_figures(page: Page, row: dict, rank: dict) -> None:
    """The county section's figures are the map reply's own text."""
    section = page.get_by_test_id("county-answer")
    added = row["added"]["shown"]
    expect(section.locator("#county-title")).to_have_text(row["name"])
    expect(section.get_by_test_id("place-result-value")).to_contain_text(added["p50"])
    span = section.get_by_test_id("place-result-range").locator(".num-btn")
    expect(span).to_have_text(f"{added['p10']} to {added['p90']}")
    expect(section.get_by_test_id("place-result-rank")).to_have_text(
        f"{rank['rank']['rank_text']} by {rank['label'].lower()}"
    )
    numbers = section.get_by_test_id("county-numbers").locator(".num-btn")
    base, change = row["baseline"]["shown"], row["change"]["shown"]
    expect(numbers).to_have_text(
        [f"{base['p10']} to {base['p90']}", f"{change['p10']} to {change['p90']}"]
    )
    # The range opens its formula (the explain panel), as every number does.
    span.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Formula")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)


def map_point(page: Page, fips: str) -> tuple[float, float]:
    page.wait_for_function(
        "(f) => (JSON.parse(document.querySelector('.map-canvas').dataset.countyPoints"
        " || '{}'))[f]",
        arg=fips,
    )
    x, y = page.locator(".map-canvas").evaluate(
        f"el => JSON.parse(el.dataset.countyPoints)['{fips}']"
    )
    return x, y


def test_a_county_clicked_on_the_map_opens_on_the_answer(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    shell.wait_results(page)
    tabs = page.locator(f"{RIGHT} .result-tab")
    expect(tabs).to_have_text(["Answer", "Compare", "Why"])
    reply = api(base_url, f"states/TL/map?{QUERY}")
    fips = reply["rankings"][0]["rows"][1]["fips"]
    row, rank = county_of(base_url, fips)
    x, y = map_point(page, fips)
    page.mouse.click(x, y)
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible(timeout=SLOW)
    expect(page).to_have_url(re.compile(rf"#/state\?v=1&s=TL&r=adu&c={fips}$"))
    expect(page.locator(f'{RIGHT} .result-tab[aria-selected="true"]')).to_have_text("Answer")
    expect(page.locator(".map-area")).to_have_attribute("data-selected", fips)
    expect(section.get_by_test_id("county-numbers")).to_be_visible(timeout=SLOW)
    # The short view is the headline and its few facts: the key figures, the districts and
    # the rest wait under Expand.
    expect(section.locator(".key-grid")).to_have_count(0)
    expect(section.get_by_test_id("place-districts")).to_have_count(0)
    check_figures(page, row, rank)
    # The state's results follow under the county, as before.
    expect(page.get_by_test_id("county-then")).to_have_text("Testland (synthetic), the whole state")
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_attached()
    # The short view stops at Expand; Expand shows the full profile under it.
    expect(section.locator(".place-card")).to_have_count(0)
    shoot(page, "answer-county-short")
    section.get_by_test_id("look-expand").click()
    expect(section.locator(".place-card").first).to_be_visible(timeout=SLOW)
    expect(section.get_by_test_id("county-tracts")).to_be_visible(timeout=SLOW)
    section.get_by_test_id("place-detail").locator("summary").first.click()
    expect(section.locator(".place-sources li").first).to_be_visible()
    shoot(page, "answer-county-expanded")
    section.get_by_test_id("look-less").click()
    expect(section.locator(".place-card")).to_have_count(0)
    # A reload reopens the county (the address holds it).
    watch.quiet()
    page.reload()
    expect(page.get_by_test_id("county-answer").locator("#county-title")).to_have_text(
        row["name"], timeout=SLOW
    )
    expect(page.locator(".map-area")).to_have_attribute("data-selected", fips)
    # The Answer tab, pressed on Compare, opens the county again.
    watch.quiet()
    page.locator(f'{RIGHT} .result-tab[data-tab="compare"]').click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    page.locator(f'{RIGHT} .result-tab[data-tab="answer"]').click()
    expect(page).to_have_url(re.compile(rf"&c={fips}$"))
    expect(page.get_by_test_id("county-answer")).to_be_visible(timeout=SLOW)
    # The close button takes the county off and lets the address go.
    page.get_by_test_id("county-close").click()
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    expect(page.locator(".map-area")).not_to_have_attribute("data-selected", re.compile("."))
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible()
    assert watch.problems == []
    context.close()


def test_old_place_links_open_the_answer(browser, base_url):
    context, page, watch = open_route(browser, base_url, "#/place/99005", DESKTOP, query=QUERY)
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=TL&r=adu&c=99005$"))
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible(timeout=SLOW)
    expect(page.locator(f'{RIGHT} .result-tab[aria-selected="true"]')).to_have_text("Answer")
    expect(page.locator(f'{RIGHT} .result-tab[data-tab="place"]')).to_have_count(0)
    row, rank = county_of(base_url, "99005")
    expect(section.get_by_test_id("county-numbers")).to_be_visible(timeout=SLOW)
    check_figures(page, row, rank)
    # "Back to Testland" takes it off.
    back = section.get_by_test_id("county-back")
    expect(back).to_have_text(re.compile(r"^Back to Testland"))
    back.click()
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    # The bare old address opens the Answer with no county.
    watch.quiet()
    page.goto(f"{base_url}#/place?{QUERY}")
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=TL&r=adu$"))
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible(timeout=SLOW)
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    # Compare keeps its own county panel (all five together); its last line opens the county
    # on the Answer, with the reader's scenario.
    watch.quiet()
    page.goto(f"{base_url}#/compare?{QUERY}")
    shell.wait_results(page)
    watch.quiet()
    page.wait_for_timeout(1500)  # the map settles on the state again
    x, y = map_point(page, "99001")
    page.mouse.click(x, y)
    panel = page.locator(".county-panel")
    expect(panel).to_be_visible(timeout=SLOW)
    panel.get_by_test_id("county-on-answer").click()
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=TL&r=adu&c=99001$"))
    expect(page.get_by_test_id("county-answer")).to_be_visible(timeout=SLOW)
    assert watch.problems == []
    context.close()


def test_keyboard_opens_and_closes_a_county(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=QUERY)
    shell.wait_results(page)
    reply = api(base_url, f"states/TL/map?{QUERY}")
    top = max(reply["counties"], key=lambda c: c["added"]["p50"])
    canvas = page.locator(".map-canvas canvas")
    canvas.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    section = page.get_by_test_id("county-answer")
    expect(section.locator("#county-title")).to_have_text(top["name"], timeout=SLOW)
    expect(page).to_have_url(re.compile(rf"&c={top['fips']}$"))
    # The keyboard is on the county's name; Tab goes on inside the section.
    expect(section.locator("#county-title")).to_be_focused()
    page.keyboard.press("Tab")
    assert page.evaluate(
        "!!document.activeElement.closest('[data-testid=county-answer], .pop-panel')"
    )
    # Esc closes it and the keyboard goes back to the map.
    section.locator("#county-title").focus()
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(canvas).to_be_focused()
    # Opened from the top counties' list and closed with "Back", the keyboard goes back to
    # that row.
    row = page.locator("[data-testid=pv-top-counties] .pv-rank-row").first
    row.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("county-answer")).to_be_visible(timeout=SLOW)
    expect(page.locator("#county-title")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_test_id("county-back")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(row).to_be_focused()
    assert watch.problems == []
    context.close()


def test_county_section_fits_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "#/state", PHONE, query=f"{QUERY}&c=99001", is_mobile=True,
        has_touch=True, device_scale_factor=2,
    )  # fmt: skip
    expect(page.get_by_test_id("county-answer").get_by_test_id("county-numbers")).to_be_attached(
        timeout=SLOW
    )
    # Opened from the address, the sheet stays down: the map and its tools are clear.
    assert {"chat", "legend", "camera"} <= set(no_overlaps(page, skip=("left", "right")))
    page.get_by_role("button", name="Open the controls and results").click()
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible()
    no_sideways_scroll(page, PHONE["width"])
    page.wait_for_timeout(600)
    assert page.evaluate(SMALL_JS) == []
    shoot(page, "phone-answer-county-short")
    section.get_by_test_id("look-expand").click()
    expect(section.locator(".place-card").first).to_be_visible(timeout=SLOW)
    no_sideways_scroll(page, PHONE["width"])
    # Every target in the full profile too, as the reader scrolls to it.
    for el in section.locator(":is(button, summary, select, a[href])").all()[:40]:
        if el.is_visible():
            el.scroll_into_view_if_needed()
            small = page.evaluate(SMALL_JS)
            assert small == [], small
    shoot(page, "phone-answer-county-expanded")
    assert watch.problems == []
    context.close()


def test_a_county_with_no_reform_reads_clearly(browser, base_url):
    """No reform on: one headline, at most four facts, then Expand (closed).

    The headline is the homes permitted under current law, a likely range and its middle. No
    Compare or Why tab, no line explaining the screen.
    """
    context, page, watch = open_route(
        browser, base_url, "#/state", DESKTOP, query="v=1&s=TL&c=99001"
    )
    reply = api(base_url, "states/TL/map?s=TL")
    row = next(c for c in reply["counties"] if c["fips"] == "99001")
    rank = next(r for r in reply["rankings"][0]["rows"] if r["fips"] == "99001")
    section = page.get_by_test_id("county-answer")
    facts = section.get_by_test_id("county-facts")
    expect(facts).to_be_visible(timeout=SLOW)
    expect(page.locator(f"{RIGHT} .result-tab")).to_have_text(["Answer"])
    base = row["baseline"]["shown"]
    expect(section.locator("#place-result-title")).to_have_text(
        re.compile(r"^Homes permitted under current law, \d{4}\u2013\d{4}$")
    )
    expect(section.get_by_test_id("place-result-range").locator(".num-btn")).to_have_text(
        f"{base['p10']} to {base['p90']}"
    )
    expect(section.get_by_test_id("place-result-value")).to_have_text(f"middle {base['p50']}")
    # At most four facts: the rank first, then the profile's own facts, each with its source.
    expect(facts.locator("dt").first).to_have_text("Rank")
    expect(section.get_by_test_id("place-result-rank")).to_contain_text(rank["rank_text"])
    n = facts.locator(":scope > div").count()
    assert 1 <= n <= 4, n
    for i in range(1, n):
        assert (facts.locator("dd").nth(i).get_attribute("title") or "").startswith("Source: ")
    # The rest is under Expand, closed: no districts, key figures or background button.
    expand = section.get_by_test_id("look-expand")
    expect(expand).to_have_attribute("aria-expanded", "false")
    for testid in ("place-districts", "open-context", "county-numbers"):
        expect(section.get_by_test_id(testid)).to_have_count(0)
    expect(section.locator(".key-grid, .county-answer-sub")).to_have_count(0)
    shoot(page, "answer-county-no-reform")
    assert watch.problems == []
    context.close()


def test_link_to_a_county_not_in_the_state_closes_with_a_note(browser, base_url):
    """A shared link whose county code is not one of the state's: no empty county page.

    The Answer shows the state, the address loses the code, and a short note says why. (The
    county's own requests fail on the way, so the page's request log is not checked here.)
    """
    context, page, _watch = open_route(
        browser, base_url, "state", DESKTOP, query="v=1&s=TL&c=99999"
    )
    expect(page.locator(".toast")).to_contain_text("No county 99999 in", timeout=30000)
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    expect(page.get_by_test_id("pv-lead")).to_be_visible(timeout=30000)
    context.close()
