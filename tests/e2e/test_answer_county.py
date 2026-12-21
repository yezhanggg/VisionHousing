"""End-to-end: one county on the Answer (the old Place tab, folded into the Answer).

On Testland (the live build, the same server as tests/e2e/test_shell.py), this checks that:

- clicking a county on the State map keeps the Results on the Answer tab (there is no Place
  tab) and gives the Answer to the county section, whose figures equal the map reply's
  county record: its middle, its likely range (a number button that opens the formula), its
  rank among the counties, its baseline and the change from it; the state's results are
  hidden (no "<state>, the whole state" part under the county) until it closes; the county is
  in the address (``c=``) and stays selected on the map;
- the county's top is the headline and at most four key facts (with a reform on: the
  baseline, the change and the rank); with no reform on, the headline is the homes permitted
  under current law as a likely range with its middle, then the rank and three profile facts
  (homes, permits, people), and no notes;
- the county's details and full profile (its key figures, districts, section cards and the
  "More detail" fold with its sources) follow at once: there is no Expand button and no
  "Show less";
- "Back to Testland" and the close button take the county off the Answer, give the keyboard
  back and let the address go; a reload with ``c=`` reopens the county, and the reform's tab
  (named by the reform: "Accessory dwelling units"), pressed on Compare, opens it again;
- old Place links (``#/place/<fips>``, ``#/place``) open the Answer, with that county;
  Compare's own county panel links to the county on the Answer;
- by keyboard alone: on the map, Right steps to a county and Enter opens it on the Answer with
  the keyboard on its name; Esc closes it and the keyboard goes back to the map;
- on a phone (390 x 844) the county section fits: nothing scrolls sideways, the floating zones
  do not overlap, and every target in it is 44 px or more;
- the county's detail is formatted: each block has its short heading, the districts are
  one small table per chamber (the first three, then "Show all N districts"), the ranks a
  table, each section's facts aligned label and value rows with the numbers on the right (the
  first eight, then "Show all N facts"), the sections with no data one closed row each, and
  every number column right-aligned with nothing wider than the panel.

Screenshots go to a git-ignored local folder.
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, PHONE, api, no_overlaps, no_sideways_scroll, open_route, shoot

base_url = shell.base_url
browser = shell.browser

# The panel's own default (conftest.py opens Compare's and Why's Expand otherwise; a county has
# no Expand, so its detail shows either way).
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
    # The rank row: what it ranks by on the left, the rank itself on the right.
    rank_row = section.get_by_test_id("county-numbers").locator(
        ":scope > div:has([data-testid=place-result-rank])"
    )
    expect(rank_row.locator("dt")).to_have_text(f"Rank by {rank['label'].lower()}")
    expect(section.get_by_test_id("place-result-rank")).to_have_text(rank["rank"]["rank_text"])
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
    expect(tabs).to_have_text(["Accessory dwelling units", "Why"])
    reply = api(base_url, f"states/TL/map?{QUERY}")
    fips = reply["rankings"][0]["rows"][1]["fips"]
    row, rank = county_of(base_url, fips)
    x, y = map_point(page, fips)
    page.mouse.click(x, y)
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible(timeout=SLOW)
    expect(page).to_have_url(re.compile(rf"#/state\?v=1&s=TL&r=adu&c={fips}$"))
    expect(page.locator(f'{RIGHT} .result-tab[aria-selected="true"]')).to_have_attribute(
        "data-tab", "answer"
    )
    expect(page.locator(".map-area")).to_have_attribute("data-selected", fips)
    expect(section.get_by_test_id("county-numbers")).to_be_visible(timeout=SLOW)
    check_figures(page, row, rank)
    # The state's results are left out while the county is open: no "the whole state" part,
    # and the state's headline, top counties and How sure are hidden (kept, not redrawn).
    expect(page.get_by_test_id("county-then")).to_have_count(0)
    expect(page.get_by_test_id("state-answer")).to_be_hidden()
    for testid in ("pv-lead", "pv-top-counties", "pv-sure", "state-background"):
        expect(page.locator(f"{RIGHT} [data-testid={testid}]")).to_be_hidden()
    # Nor does the panel's sticky line repeat the state's numbers while the county is open.
    expect(page.locator(f"{RIGHT} .rs-sticky")).to_have_count(0)
    # The county's detail follows its facts at once: no Expand button, no "Show less".
    detail = section.get_by_test_id("county-detail")
    expect(detail).to_be_visible(timeout=SLOW)
    for testid in ("look-more", "look-expand", "look-less"):
        expect(section.get_by_test_id(testid)).to_have_count(0)
    expect(section.locator(".key-grid")).to_be_visible(timeout=SLOW)
    expect(section.get_by_test_id("place-districts")).to_be_visible()
    expect(section.locator(".place-card").first).to_be_visible(timeout=SLOW)
    expect(section.get_by_test_id("county-tracts")).to_be_visible(timeout=SLOW)
    # "More detail" stays one closed fold inside it.
    expect(section.get_by_test_id("place-detail")).not_to_have_attribute("open", re.compile(".*"))
    section.get_by_test_id("place-detail").locator("summary").first.click()
    expect(section.locator(".place-sources li").first).to_be_visible()
    shoot(page, "answer-county-detail")
    # A reload reopens the county (the address holds it).
    watch.quiet()
    page.reload()
    expect(page.get_by_test_id("county-answer").locator("#county-title")).to_have_text(
        row["name"], timeout=SLOW
    )
    expect(page.locator(".map-area")).to_have_attribute("data-selected", fips)
    # The reform's tab, pressed on Compare (opened from "Compare with other reforms"), opens
    # the county again.
    watch.quiet()
    page.get_by_test_id("compare-button").click()
    page.get_by_test_id("compare-all").check()
    page.get_by_test_id("compare-go").click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    page.locator(f'{RIGHT} .result-tab[data-tab="answer"]').click()
    expect(page).to_have_url(re.compile(rf"&c={fips}$"))
    expect(page.get_by_test_id("county-answer")).to_be_visible(timeout=SLOW)
    # The close button takes the county off, lets the address go and brings the state's
    # results back.
    page.get_by_test_id("county-close").click()
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    expect(page.locator(".map-area")).not_to_have_attribute("data-selected", re.compile("."))
    expect(page.get_by_test_id("state-answer")).to_be_visible()
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible()
    expect(page.locator(f"{RIGHT} .rs-sticky")).to_have_count(1)
    assert watch.problems == []
    context.close()


def test_old_place_links_open_the_answer(browser, base_url):
    context, page, watch = open_route(browser, base_url, "#/place/99005", DESKTOP, query=QUERY)
    expect(page).to_have_url(re.compile(r"#/state\?v=1&s=TL&r=adu&c=99005$"))
    section = page.get_by_test_id("county-answer")
    expect(section).to_be_visible(timeout=SLOW)
    expect(page.locator(f'{RIGHT} .result-tab[aria-selected="true"]')).to_have_attribute(
        "data-tab", "answer"
    )
    expect(page.locator(f'{RIGHT} .result-tab[data-tab="place"]')).to_have_count(0)
    row, rank = county_of(base_url, "99005")
    expect(section.get_by_test_id("county-numbers")).to_be_visible(timeout=SLOW)
    check_figures(page, row, rank)
    # "Back to Testland" takes it off and shows the state's results again.
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_hidden()
    back = section.get_by_test_id("county-back")
    expect(back).to_have_text(re.compile(r"^Back to Testland"))
    back.click()
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible(timeout=SLOW)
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
    # The detail is there at once (no Expand), the state's results hidden.
    expect(section.get_by_test_id("look-expand")).to_have_count(0)
    expect(page.get_by_test_id("state-answer")).to_be_hidden()
    expect(section.locator(".place-card").first).to_be_visible(timeout=SLOW)
    shoot(page, "phone-answer-county")
    no_sideways_scroll(page, PHONE["width"])
    # Every target in the full profile too, as the reader scrolls to it.
    for el in section.locator(":is(button, summary, select, a[href])").all()[:40]:
        if el.is_visible():
            el.scroll_into_view_if_needed()
            small = page.evaluate(SMALL_JS)
            assert small == [], small
    shoot(page, "phone-answer-county-detail")
    assert watch.problems == []
    context.close()


def test_a_county_with_no_reform_reads_clearly(browser, base_url):
    """No reform on: one headline, at most four facts, then the county's detail at once.

    The headline is the homes permitted under current law, a likely range and its middle. No
    tab row (no reform is on), no line explaining the screen, no Expand button.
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
    # No reform on: no tab row at all.
    expect(page.locator(f"{RIGHT} .result-tab")).to_have_count(0)
    base = row["baseline"]["shown"]
    expect(section.locator("#place-result-title")).to_have_text(
        re.compile(r"^Homes permitted under current law, \d{4}\u2013\d{4}$")
    )
    expect(section.get_by_test_id("place-result-range").locator(".num-btn")).to_have_text(
        f"{base['p10']} to {base['p90']}"
    )
    expect(section.get_by_test_id("place-result-value")).to_have_text(f"middle {base['p50']}")
    # At most four facts: the rank first, then the profile's own facts, each with its source.
    expect(facts.locator("dt").first).to_have_text(
        f"Rank by {reply['rankings'][0]['label'].lower()}"
    )
    expect(section.get_by_test_id("place-result-rank")).to_have_text(rank["rank_text"])
    n = facts.locator(":scope > div").count()
    assert 1 <= n <= 4, n
    for i in range(1, n):
        assert (facts.locator("dd").nth(i).get_attribute("title") or "").startswith("Source: ")
    # The rest follows at once, with no Expand button: the districts, the key figures (the
    # facts above not repeated) and the background button; with no reform on there are no
    # baseline and change rows.
    expect(section.get_by_test_id("look-expand")).to_have_count(0)
    expect(section.get_by_test_id("county-detail")).to_be_visible()
    for testid in ("place-districts", "open-context"):
        expect(section.get_by_test_id(testid)).to_be_visible(timeout=SLOW)
    expect(section.locator(".key-grid")).to_be_visible()
    expect(section.get_by_test_id("county-numbers")).to_have_count(0)
    expect(section.locator(".county-answer-sub")).to_have_count(0)
    expect(page.get_by_test_id("state-answer")).to_be_hidden()
    shoot(page, "answer-county-no-reform")
    assert watch.problems == []
    context.close()


def chamber_rows(base: str, chamber: str, fips: str) -> list[tuple[dict, dict]]:
    """The districts of one chamber that cover a county, most of its homes first."""
    reply = api(base, f"states/TL/districts?chamber={chamber}&s=TL")
    rows = [
        (d, next((c for c in d.get("counties_touched") or [] if c["fips"] == fips), None))
        for d in reply["districts"]
    ]
    return sorted([x for x in rows if x[1]], key=lambda x: -x[1]["weight"])


ALIGN_JS = """(root) => [...root.querySelectorAll('.fx-table td.num, .fx-table th.num')]
  .filter((el) => el.getClientRects().length)
  .map((el) => getComputedStyle(el).textAlign)"""

PLACE_JS = """(row) => {
  const r = (sel) => row.querySelector(sel).getBoundingClientRect();
  const [label, value, src] = [r('.fact-label'), r('.fact-value'), r('.fact-src')];
  return { under: value.top >= label.bottom - 1, valueLeft: value.left, labelLeft: label.left,
    labelRight: label.right, srcRight: src.right, rowRight: row.getBoundingClientRect().right };
}"""

WIDE_JS = """(root) => [...root.querySelectorAll('.fx-table-wrap, dl.facts, .place-card')]
  .filter((el) => el.getClientRects().length && el.scrollWidth > el.clientWidth + 1)
  .map((el) => el.className)"""


def test_county_detail_is_formatted(browser, base_url):
    """The county's detail: short headings, small tables, aligned rows, long lists cut short."""
    fips = "99001"
    profile = api(base_url, f"profile/TL/{fips}")
    context, page, watch = open_route(
        browser, base_url, "#/state", DESKTOP, query=f"v=1&s=TL&c={fips}"
    )
    section = page.get_by_test_id("county-answer")
    expect(section.get_by_test_id("county-facts")).to_be_visible(timeout=SLOW)
    expect(section.locator(".place-card").first).to_be_visible(timeout=SLOW)
    # Each block of the detail has its short heading.
    titles = section.locator(".fx-title, .place-card .card-title")
    for title in ("State districts", "Key figures", "How it ranks among the state's counties"):
        expect(titles.filter(has_text=re.compile(f"^{re.escape(title)}$"))).to_have_count(1)
    # The districts: a table per chamber, its first rows the districts with most of the
    # county's homes, their share and the homes permitted there (the reply's own text).
    block = section.get_by_test_id("place-districts")
    for chamber, word in (("lower", "House"), ("upper", "Senate")):
        rows = chamber_rows(base_url, chamber, fips)
        table = block.locator(f"[data-chamber={chamber}]")
        if not rows:
            expect(table).to_have_count(0)
            continue
        expect(table.locator("caption")).to_have_text(f"State {word} {len(rows)}")
        body = table.locator("tbody tr")
        expect(body).to_have_count(3 if len(rows) > 5 else len(rows))
        d, c = rows[0]
        first = body.first
        expect(first.locator("th")).to_have_text(re.sub(rf"^.*?\b{word}\s+", "", d["name"]))
        expect(first.locator("td").nth(0)).to_have_text(c["shown"].split(" ")[0])
        expect(first.locator("td").nth(1)).to_have_text(d["baseline"]["shown"]["p50"])
        more = table.get_by_test_id(f"districts-all-{chamber}")
        if len(rows) > 5:
            expect(more).to_have_text(f"Show all {len(rows)} districts")
            more.click()
            expect(body).to_have_count(len(rows))
            expect(more).to_have_text("Show fewer")
        else:
            expect(more).to_have_count(0)
    # The ranks: one row per measure, its value over its rank.
    ranks = section.locator(".place-ranks tbody tr")
    expect(ranks).to_have_count(len(profile["ranks"]))
    r0 = profile["ranks"][0]
    expect(ranks.first.locator("th")).to_have_text(r0["label"])
    expect(ranks.first.locator(".rk-value")).to_have_text(r0["text"])
    expect(ranks.first.locator(".rk-rank")).to_contain_text(r0["text_rank"])
    # What is not measured here: one closed row each, named by its section.
    empty = [
        s for s in profile["sections"] if s["status"] != "ok" or not (s["facts"] or s["charts"])
    ]
    folds = section.get_by_test_id("not-measured").locator("details.coverage-fold")
    expect(folds).to_have_count(len(empty))
    expect(folds.locator("summary")).to_have_text([s["title"] for s in empty])
    expect(section.get_by_test_id("not-measured").locator("details[open]")).to_have_count(0)
    # More detail: each section's facts as rows, the first eight, then "Show all N facts".
    section.get_by_test_id("place-detail").locator("summary").first.click()
    long = None
    for sec in profile["sections"]:
        facts = sec.get("facts") or []
        if sec["status"] != "ok" or not facts:
            continue
        group = section.locator(f"#facts-{sec['key']}")
        shown = 8 if len(facts) > 10 else len(facts)
        expect(group.locator("dl.facts > .fact")).to_have_count(shown)
        expect(group.locator(".fx-meta")).to_have_text(str(len(facts)))
        if len(facts) > 10:
            long = (sec, group)
    assert long, "Testland should have a section with more than ten facts"
    sec, group = long
    group.get_by_test_id(f"facts-all-{sec['key']}").click()
    rows = group.locator("dl.facts > .fact")
    expect(rows).to_have_count(len(sec["facts"]))
    expect(rows.locator(".fact-label")).to_have_text([f["label"] for f in sec["facts"]])
    expect(rows.locator(".fact-value")).to_have_text([f["text"] for f in sec["facts"]])
    # A number sits on the right of its row; a value in words takes the row under its label.
    for i, f in enumerate(sec["facts"]):
        at = rows.nth(i).evaluate(PLACE_JS)
        if len(f["text"]) > 22:
            assert at["under"] and abs(at["valueLeft"] - at["labelLeft"]) <= 1, (f, at)
        else:
            assert not at["under"] and at["valueLeft"] > at["labelRight"], (f, at)
            assert at["rowRight"] - at["srcRight"] <= 1, (f, at)
    # Every number column is right-aligned, and nothing is wider than the panel.
    aligns = section.evaluate(ALIGN_JS)
    assert aligns and set(aligns) == {"right"}, aligns
    assert section.evaluate(WIDE_JS) == []
    shoot(page, "answer-county-formatted")
    assert watch.problems == []
    context.close()


# Every text a `.toast` shows, from the page's first script on (the toast leaves by itself).
TOAST_LOG_JS = """
window.__toasts = [];
new MutationObserver(() => {
  for (const t of document.querySelectorAll('.toast')) {
    const text = t.textContent;
    if (text && !window.__toasts.includes(text)) window.__toasts.push(text);
  }
}).observe(document, { subtree: true, childList: true, characterData: true });
"""


def test_link_to_a_county_not_in_the_state_closes_with_a_note(browser, base_url):
    """A shared link whose county code is not one of the state's: no empty county page.

    The Answer shows the state, the address loses the code, and a short note says why. (The
    county's own requests fail on the way, so the page's request log is not checked here.)
    """
    # The note is a toast that leaves after 3.6 s, and `open_route` waits for the map (up to a
    # minute on a busy runner) before it returns: note every toast from the first paint.
    context, page, _watch = open_route(
        browser,
        base_url,
        "state",
        DESKTOP,
        query="v=1&s=TL&c=99999",
        before=lambda p: p.add_init_script(TOAST_LOG_JS),
    )
    page.wait_for_function(
        "(want) => window.__toasts.some((t) => t.includes(want))",
        arg="No county 99999 in",
        timeout=30000,
    )
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    expect(page.get_by_test_id("pv-lead")).to_be_visible(timeout=30000)
    context.close()
