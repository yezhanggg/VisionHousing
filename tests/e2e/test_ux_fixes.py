"""End-to-end: fixes from the interface review (Testland, live, headless).

- Compare: a failed comparison run says so and offers "Retry the comparison", which asks
  again and draws the results; a reform's tiny map that fails to load says "Did not load"
  with its own Retry, never a blank map with no word; the tiny maps all load when a state
  bill's row (its own run) arrives after the first map is already in;
- the map: while the county outlines are on their way it says "Loading the map…", never
  "No county outlines for this state"; that line comes only once the outlines have failed;
- the story: nothing on a page is scaled down to fit (no zoom); a page too tall for the panel
  drops its chart's last rows (kept for screen readers, with a "+ N more in the full slides"
  line) and its sources line carries the whole list as its tooltip;
- the home page's "Open the tool" opens with the results of the state it names (the left
  panel names that state, so the right panel never says "Pick a state");
- the hover circle of a county found with the search box lets go when the reader changes tab;
- the pinned summary line keeps the state's name readable; on Why the jump row sits flush
  under the tabs (no strip where text shows through);
- a county's figures each stay on one line;
- a county found with the left panel's "Find a county" opens on the Answer (no Place tab),
  the only county search there; the Answer tab, pressed on Compare, opens the county last
  opened on the Answer again (closing the county lets it go);
- an open county's "Print / save PDF" is an item of the Share & export menu, not a third
  header button;
- Year by year: the legend shows all its lines (nothing cut, no inner scroll) at 1440 x 900,
  the "With a reform" picker is the panel's list box (as "Colour by"), and the top-county
  heading names the export's own rate unit, the one the map's "Per 1,000 homes" shades;
- Compare's legend says "all five reforms together" only while the map reply in view covers
  the five; a reply from the screen before is named as what it is, a failed one never as five;
- while the five-reform run waits out the back end's time limit (504), Compare says
  "Still running — retrying (n of 6)", then draws the results.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

import test_projection_map as proj
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, api, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

SLOW = 120000
RIGHT = '[data-zone="right"]'


def test_compare_failed_run_says_so_and_retries(browser, base_url):
    failed = {"n": 0}

    def fail_package(route):
        body = route.request.post_data or ""
        if route.request.method == "POST" and all(
            k in body for k in ("adu", "missing_middle", "tod", "parking", "fees")
        ):
            failed["n"] += 1
            route.fulfill(
                status=500, content_type="application/json", body='{"message": "test failure"}'
            )
        else:
            route.continue_()

    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.route("**/api/v1/run", fail_package)
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    retry = page.get_by_test_id("compare-retry")
    expect(retry).to_be_visible(timeout=SLOW)
    expect(page.locator(f"{RIGHT} .status-line.is-error")).to_contain_text("did not load")
    expect(page.get_by_test_id("cmp-each")).to_have_count(0)
    assert failed["n"] >= 1
    page.unroute("**/api/v1/run")
    retry.click()
    expect(page.get_by_test_id("cmp-each")).to_be_visible(timeout=SLOW)
    expect(page.get_by_test_id("compare-retry")).to_have_count(0)
    context.close()


def test_compare_tiny_map_failure_says_so(browser, base_url):
    def fail_one(route):
        # Only the map of Transit-oriented density alone (GET /states/TL/map?...&r=tod).
        query = parse_qs(urlparse(route.request.url).query)
        if query.get("r") == ["tod"]:
            route.fulfill(
                status=500, content_type="application/json", body='{"message": "test failure"}'
            )
        else:
            route.continue_()

    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.route(re.compile(r".*/api/v1/states/TL/map\?.*"), fail_one)
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    where = page.get_by_test_id("cmp-where")
    expect(page.get_by_test_id("cmp-each")).to_be_visible(timeout=SLOW)
    # The tiny maps are drawn when their place comes near: bring it into view.
    page.get_by_test_id("cmp-total").scroll_into_view_if_needed()
    page.locator(".cmp-total + .al-near").scroll_into_view_if_needed()
    expect(where).to_be_attached()
    where.scroll_into_view_if_needed()
    item = where.locator('.cmp-tiny-item[data-key="tod"]')
    if item.count() == 0:
        # Testland does not measure this reform: nothing to fail here.
        context.close()
        return
    # The maps are asked for one after another: each one before it loads first (each an
    # engine run of its own), then this one fails and says so.
    keys = where.locator(".cmp-tiny-item").evaluate_all("(els) => els.map((e) => e.dataset.key)")
    for k in keys[: keys.index("tod")]:
        expect(where.locator(f'.cmp-tiny-item[data-key="{k}"]')).to_have_attribute(
            "data-state", "ready", timeout=SLOW
        )
    expect(item).to_have_attribute("data-state", "failed", timeout=SLOW)
    expect(item.get_by_test_id("tiny-map-failed")).to_contain_text("Did not load")
    # The other tiny maps still load, one after another.
    expect(where.locator('.cmp-tiny-item[data-state="ready"]').first).to_be_attached(timeout=SLOW)
    page.unroute(re.compile(r".*/api/v1/states/TL/map\?.*"))
    item.get_by_role("button", name=re.compile("Load the .* map again")).click()
    expect(item).to_have_attribute("data-state", "ready", timeout=SLOW)
    expect(item.get_by_test_id("tiny-map-failed")).to_have_count(0)
    context.close()


def test_compare_tiny_maps_load_when_bill_rows_come_late(browser, base_url):
    # Each state bill is a run of its own, asked after the five-reform run; its row (and its
    # tiny map) joins the list when that run answers. Hold those runs until the first tiny
    # map is in: the list then grows, and every map, the ones already asked for included,
    # must still load (none left "waiting" for ever).
    held = []

    def hold_bills(route):
        if "pa_" in (route.request.post_data or ""):
            held.append(route)
        else:
            route.continue_()

    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.route(re.compile(r".*/api/v1/run$"), hold_bills)
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    where = page.get_by_test_id("cmp-where")
    expect(page.get_by_test_id("cmp-each")).to_be_visible(timeout=SLOW)
    page.get_by_test_id("cmp-total").scroll_into_view_if_needed()
    page.locator(".cmp-total + .al-near").scroll_into_view_if_needed()
    expect(where).to_be_attached()
    where.scroll_into_view_if_needed()
    first = where.locator(".cmp-tiny-item").first
    expect(first).to_have_attribute("data-state", "ready", timeout=SLOW)
    before = where.locator(".cmp-tiny-item").count()
    # Testland offers both PA bills (web/js/content/reforms.js BILL_STATES): two held runs.
    for _ in range(300):
        if len(held) >= 2:
            break
        page.wait_for_timeout(100)
    assert len(held) >= 2, held
    for route in held:
        route.continue_()
    page.unroute(re.compile(r".*/api/v1/run$"))
    # The bills' rows join the list; then every tiny map loads, one after another.
    expect(where.locator(".cmp-tiny-item")).not_to_have_count(before, timeout=SLOW)
    for k in where.locator(".cmp-tiny-item").evaluate_all("(els) => els.map((e) => e.dataset.key)"):
        expect(where.locator(f'.cmp-tiny-item[data-key="{k}"]')).to_have_attribute(
            "data-state", "ready", timeout=SLOW
        )
    context.close()


def test_map_says_loading_until_the_outlines_fail(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    held = []
    page.route("**/outlines*", lambda route: held.append(route))
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    area = page.locator(".map-area")
    expect(area).to_be_attached(timeout=30000)
    # The map library is ready long before the held outlines: still "Loading the map…".
    page.wait_for_timeout(4000)
    expect(area).to_have_attribute("data-map-status", "loading")
    expect(page.locator(".map-empty")).not_to_contain_text("No county outlines")
    for route in held:
        route.fulfill(
            status=500, content_type="application/json", body='{"message": "test failure"}'
        )
    expect(area).to_have_attribute("data-map-status", "noshapes", timeout=30000)
    expect(page.locator(".map-empty")).to_contain_text("No county outlines")
    context.close()


def test_story_drops_rows_and_never_scales(browser, base_url):
    # A short window: the story's pages have little room.
    context, page, _watch = open_route(
        browser, base_url, "state", {"width": 1280, "height": 640}, query="v=1&s=TL&r=adu"
    )
    wait_results(page)
    page.get_by_test_id("present-button").click()
    face = page.get_by_test_id("story-face")
    expect(face).to_be_visible(timeout=SLOW)
    for _ in range(6):
        expect(face.locator(".slide--story")).to_have_attribute("data-fit", re.compile(r"\d"))
        info = page.evaluate(
            """() => {
              const s = document.querySelector('.slide--story');
              const zoomed = [...s.querySelectorAll('*')]
                .filter((e) => e.style.zoom && e.style.zoom !== '1');
              const rows = [...s.querySelectorAll('.slide-chart-row')];
              const shown = rows.filter((r) => !r.classList.contains('is-out'));
              const small = shown.filter((r) => parseFloat(getComputedStyle(r).fontSize) < 11);
              const chart = s.querySelector('.slide-chart');
              const src = s.querySelector('.slide-sources');
              return { zoomed: zoomed.length, rows: rows.length, shown: shown.length,
                       small: small.length, more: chart ? chart.dataset.more || '' : '',
                       srcTitle: src ? src.title : null, srcText: src ? src.textContent : null };
            }"""
        )
        assert info["zoomed"] == 0, info
        assert info["small"] == 0, info
        if info["rows"]:
            assert info["shown"] >= 1, info
            hidden = info["rows"] - info["shown"]
            assert info["more"] == (str(hidden) if hidden else ""), info
        if info["srcText"] is not None:
            assert info["srcTitle"] == info["srcText"], info
        nxt = page.get_by_test_id("story-next")
        if nxt.is_disabled():
            break
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(500)
    context.close()


def test_open_the_tool_shows_the_state_it_names(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(base_url)
    link = page.get_by_role("link", name="Open the tool").first
    expect(link).to_be_visible()
    href = link.get_attribute("href") or ""
    link.click()
    expect(page.locator(".result-tabs")).to_be_visible()
    if re.search(r"[?&](s|r|a)=", href):
        # The address names a state: the results show, never "Pick a state on the left".
        expect(page.get_by_test_id("results-wait")).to_have_count(0, timeout=30000)
    context.close()


def test_found_county_lets_go_on_tab_change(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    name = api(base_url, "states/TL/map?s=TL&r=adu")["counties"][0]["name"]
    find = page.locator(".map-find-input")
    find.fill(name)
    find.press("Enter")
    ring = page.locator(".hover-ring.is-on")
    expect(ring).to_have_count(1, timeout=30000)
    page.locator(RIGHT).get_by_role("tab", name="Compare").click()
    expect(ring).to_have_count(0, timeout=10000)
    context.close()


def test_pinned_line_and_why_jump_row(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    body = page.locator(f"{RIGHT} .dock-body")
    body.evaluate("(e) => { e.scrollTop = e.scrollHeight; }")
    expect(page.locator(".rs-sticky.is-stuck")).to_have_count(1, timeout=10000)
    where = page.locator(".rs-sticky .rs-where")
    # The state's name ("Testland") is readable, not cut to its first letter.
    assert where.evaluate("(e) => e.clientWidth") >= 60
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    jump = page.locator(".why-jump")
    expect(jump).to_be_visible(timeout=SLOW)
    for y in (400, 2000):
        body.evaluate(f"(e) => {{ e.scrollTop = {y}; }}")
        page.wait_for_timeout(300)
        gap = page.evaluate(
            """() => {
              const top = (q) => document.querySelector(q).getBoundingClientRect().top;
              return top('.why-jump') - top('[data-zone=right] .dock-body');
            }"""
        )
        assert abs(gap) < 0.5, gap
    context.close()


def test_county_figures_stay_on_one_line(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    name = api(base_url, "states/TL/map?s=TL&r=adu")["counties"][0]["name"]
    find = page.locator(".map-find-input")
    find.fill(name)
    find.press("Enter")
    figs = page.locator(".county-numbers dd .num-btn")
    expect(figs.first).to_be_visible(timeout=SLOW)
    for i in range(figs.count()):
        lines = figs.nth(i).evaluate(
            """(el) => {
              const r = document.createRange();
              r.selectNodeContents(el);
              const rects = [...r.getClientRects()].filter((x) => x.width > 0);
              return new Set(rects.map((x) => Math.round(x.top))).size;
            }"""
        )
        assert lines == 1, (i, figs.nth(i).inner_text())
    context.close()


FIVE = ("adu", "missing_middle", "tod", "parking", "fees")


def _left_county_search(page):
    return page.locator('[data-zone="left"] [data-testid="panel-find"] .map-find-input')


def test_answer_keeps_the_county_and_its_search(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    counties = api(base_url, "states/TL/map?s=TL&r=adu")["counties"]
    first, second = counties[0], counties[1]
    answer = page.locator(f'{RIGHT} [role=tab][data-tab="answer"]')
    find = _left_county_search(page)
    find.fill(first["name"])
    find.press("Enter")
    # The county opens on the Answer (no Place tab): the tab stays on Answer.
    expect(page.locator(f"{RIGHT} .dock-sub")).to_contain_text(first["name"], timeout=SLOW)
    expect(page).to_have_url(re.compile(rf"#/state\?.*&c={first['fips']}$"))
    expect(answer).to_have_attribute("aria-selected", "true")
    expect(page.locator(f'{RIGHT} [role=tab][data-tab="place"]')).to_have_count(0)
    expect(page.get_by_test_id("look-head")).to_have_text(first["name"], timeout=SLOW)
    # The left panel's county search is still there, and it is the only one.
    expect(_left_county_search(page)).to_be_visible()
    expect(page.locator('[data-zone="left"] input[type=search]')).to_have_count(1)
    # It opens the county found, on the Answer, in place of the first.
    _left_county_search(page).fill(second["name"])
    _left_county_search(page).press("Enter")
    expect(page).to_have_url(re.compile(rf"#/state\?.*&c={second['fips']}$"), timeout=SLOW)
    expect(page.get_by_test_id("look-head")).to_have_text(second["name"], timeout=SLOW)
    expect(page.get_by_test_id("county-answer")).to_have_count(1)
    # On Compare, the Answer tab opens the county last opened on the Answer again.
    page.locator(f'{RIGHT} [role=tab][data-tab="compare"]').click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    expect(answer).to_have_attribute("href", re.compile(rf"&c={second['fips']}$"))
    answer.click()
    expect(page.get_by_test_id("look-head")).to_have_text(second["name"], timeout=SLOW)
    # A county closed on the Answer lets go: the Answer tab no longer carries it.
    page.locator(f"{RIGHT} .county-back").click()
    expect(page.locator(f"{RIGHT} .dock-sub")).not_to_contain_text(second["name"], timeout=10000)
    expect(page).not_to_have_url(re.compile(r"[?&]c="))
    page.locator(f'{RIGHT} [role=tab][data-tab="compare"]').click()
    expect(page).to_have_url(re.compile(r"#/compare\?"))
    expect(answer).not_to_have_attribute("href", re.compile(r"[?&]c="))
    assert watch.problems == []
    context.close()


def test_place_print_sits_in_the_share_menu(browser, base_url):
    fips = api(base_url, "states/TL/map?s=TL&r=adu")["counties"][0]["fips"]
    context = browser.new_context(viewport=DESKTOP)
    context.add_init_script(
        "window.print = () => { window.__printed = (window.__printed || 0) + 1; };"
    )
    page = context.new_page()
    page.goto(f"{base_url}#/place/{fips}?v=1&s=TL&r=adu")
    expect(page.get_by_test_id("look-head")).to_be_visible(timeout=SLOW)
    head = page.locator(f"{RIGHT} .dock-head")
    # The header keeps two buttons: Story and Share & export; no print button beside them.
    expect(head.get_by_role("button", name=re.compile("Print"))).to_have_count(0)
    expect(head.locator(".ra-group")).to_have_count(0)
    page.locator(RIGHT).get_by_test_id("share-menu-button").click()
    item = page.get_by_test_id("share-menu").get_by_test_id("menu-print-place")
    expect(item).to_have_attribute("role", "menuitem")
    expect(item).to_contain_text("Print / save PDF")
    item.click()
    expect(page.get_by_test_id("share-menu")).to_have_count(0)
    page.wait_for_function("() => window.__printed === 1", timeout=10000)
    context.close()


def test_year_by_year_legend_select_and_unit(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=proj.QUERY)
    proj.serve_fixture(context)
    wait_results(page)
    proj.turn_on(page)
    proj.go_to_year(page, 2028)
    expect(page.get_by_test_id("proj-key")).to_be_visible()
    page.wait_for_timeout(600)
    # The legend shows every line: nothing hidden under its edge, no inner scroll.
    fit = page.evaluate(
        """() => {
          const k = document.querySelector('.hud .map-legend');
          const box = k.getBoundingClientRect();
          const last = [...k.querySelectorAll('.proj-key > *')].pop().getBoundingClientRect();
          return { scroll: k.scrollHeight, client: k.clientHeight,
                   bottom: last.bottom, edge: box.bottom };
        }"""
    )
    assert fit["scroll"] <= fit["client"] + 1, fit
    assert fit["bottom"] <= fit["edge"], fit
    # The reform picker is the panel's list box (ui/list-box.js, the same as "Colour by"): a
    # button with its own chevron, the panel's corner radius, full height, as wide as the room
    # in its row of "Show" (the row on carries it), and no native select anywhere in the chooser.
    pick = page.get_by_test_id("proj-a")
    looks = pick.evaluate(
        """(el) => {
          const c = getComputedStyle(el);
          const probe = document.createElement('div');
          probe.style.borderRadius = 'var(--radius-sm)';
          document.body.appendChild(probe);
          const radius = getComputedStyle(probe).borderTopLeftRadius;
          probe.remove();
          const slot = el.closest('.proj-seg-pick');
          const pad = parseFloat(getComputedStyle(slot).paddingLeft)
            + parseFloat(getComputedStyle(slot).paddingRight);
          return { cls: el.className, tag: el.tagName, radius: c.borderTopLeftRadius,
                   want: radius, height: el.offsetHeight, width: el.offsetWidth,
                   room: slot.clientWidth - pad,
                   inRow: Boolean(el.closest('.proj-seg-row.is-on')),
                   chevron: Boolean(el.querySelector('svg')),
                   selects: document.querySelectorAll('.proj-chooser select').length };
        }"""
    )
    assert looks["cls"] == "mc-button" and looks["tag"] == "BUTTON", looks
    assert looks["chevron"] and looks["inRow"] and looks["selects"] == 0, looks
    assert looks["radius"] == looks["want"] and looks["height"] >= 40, looks
    assert looks["width"] >= looks["room"] - 1, looks
    # One unit: the heading names the export's rate unit, the unit the map shades.
    unit = proj.fixture("adu.json")["rate_unit"]
    heading = page.get_by_test_id("proj-top-basis")
    if heading.count():
        text = heading.inner_text()
        assert "residents" not in text, text
        if heading.get_attribute("data-basis") == "per_1000":
            assert unit in text, text
    expect(page.locator(".map-section")).to_contain_text("Per 1,000 homes")
    assert unit.lower() == "per 1,000 homes"
    assert watch.problems == []
    context.close()


def _five_on_map(route) -> bool:
    query = parse_qs(urlparse(route.request.url).query)
    asked = ",".join(query.get("r", []) + query.get("reforms", []))
    return all(k in asked for k in FIVE)


def test_compare_key_says_five_only_for_the_five(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    layer = page.get_by_test_id("key-layer")
    expect(layer).to_be_visible(timeout=SLOW)
    held = []
    map_url = re.compile(r".*/api/v1/states/TL/map\?.*")
    page.route(
        map_url, lambda route: held.append(route) if _five_on_map(route) else route.continue_()
    )
    page.locator(f'{RIGHT} [role=tab][data-tab="compare"]').click()
    page.wait_for_function("() => location.hash.startsWith('#/compare')")
    page.wait_for_timeout(1500)
    assert held, "the five-reform map was not asked for"
    # The ADU map is still in view while the five's map is on its way: it is named as ADU.
    expect(layer).not_to_contain_text("all five")
    expect(layer).to_contain_text("Accessory dwelling units only")
    for route in held:
        route.fulfill(
            status=500, content_type="application/json", body='{"message": "test failure"}'
        )
    page.wait_for_timeout(1500)
    expect(page.locator(".map-legend")).not_to_contain_text("all five")
    page.unroute(map_url)
    # A new ask (a fresh page) that gets the five's map says so.
    page.reload()
    expect(layer).to_contain_text("all five reforms together", timeout=SLOW)
    context.close()


def test_compare_says_which_retry_it_is_on(browser, base_url):
    seen = {"n": 0}

    def slow_once(route):
        body = route.request.post_data or ""
        if route.request.method == "POST" and all(k in body for k in FIVE) and seen["n"] == 0:
            seen["n"] += 1
            route.fulfill(
                status=504, content_type="application/json", body='{"message": "time limit"}'
            )
        else:
            route.continue_()

    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.route("**/api/v1/run", slow_once)
    page.goto(f"{base_url}#/compare?v=1&s=TL&r=adu")
    slow = page.get_by_test_id("compare-slow")
    expect(slow).to_contain_text("Still running — retrying (1 of 6)", timeout=SLOW)
    expect(page.locator(f"{RIGHT} .status-line.is-error")).to_have_count(0)
    # The retry 15 s later gets the run: the results draw and the line goes.
    expect(page.get_by_test_id("cmp-each")).to_be_visible(timeout=SLOW)
    expect(slow).to_have_count(0)
    assert seen["n"] == 1
    context.close()
