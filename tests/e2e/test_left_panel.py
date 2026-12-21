"""End-to-end: the left panel (ui/controls.js), its state wheel, and the concise Preview.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- the panel reads 1 State, 2 Reforms, 3 Map (no "4 Why": the Why tab's controls sit at the
  top of that tab, in the right panel), each in its own rounded card with a light border; the
  state
  chooser is the US as small squares (the states on the server's list coloured, the rest grey)
  beside a turning wheel with every state on that list (real states by name, the demo state
  last), with its "thin data" tag; a state added to the list (Oregon here) appears by itself;
  the wheel is one Tab stop (a listbox), the arrows turn it and the pick waits for a pause, so
  a turn starts one run, not one per row; a row or a square picks at once; on a phone the
  squares are left out and each row is a 40 px target;
- the reform switches are one-line rows (the name, the reform's middle estimate here, the
  ranking check's own text, and the switch) under a small column header; the short
  description is the switch's description, out of view until keyboard focus, and the whole
  description is the row's tooltip; the quick buttons sit on the section's title line, and
  the Pennsylvania bills and the extra scenarios wait in the closed More fold;
- at 1440 x 900 the five benchmark switches, the quick buttons and the state list are in view
  without scrolling the panel, and the Show section starts in view;
- the Preview's "Why" shows the engine's first sentence held to three lines, the rest one
  press ("More") away; every card is a label, one number line and at most one short line.

This module checks the Preview default, so it opts out of the shared "open Expanded" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import json
import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch, api, no_sideways_scroll, run_of, shoot

PREVIEW_PANEL = True

base_url = shell.base_url
browser = shell.browser

LEFT = '[data-zone="left"]'
RIGHT = '[data-zone="right"]'


def with_states(page, states: list[dict]) -> None:
    page.route(
        "**/api/v1/states",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps({"states": states})
        ),
    )


def served_plus(base: str) -> list[dict]:
    """The server's own list plus three made-up entries (no data is read for them)."""
    served = api(base, "states")["states"]
    extra = [
        {
            "code": "PA",
            "name": "Pennsylvania",
            "synthetic": False,
            "pack_hash": None,
            "thin": False,
        },
        {"code": "OH", "name": "Ohio", "synthetic": False, "pack_hash": None, "thin": True},
        {"code": "OR", "name": "Oregon", "synthetic": False, "pack_hash": None, "thin": False},
    ]
    return served + extra


def test_state_chooser_lists_every_state_on_the_list(browser, base_url):
    states = served_plus(base_url)
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    with_states(page, states)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    chooser = page.locator(f"{LEFT} [data-testid=state-chooser]")
    expect(chooser).to_be_visible(timeout=30000)
    # The panel reads top to bottom: 1 State (the chooser, then the search), 2 Reforms, 3 Map,
    # and the section numbers say so; a reform on adds no "4 Why" here (it is on the right).
    order = page.locator(LEFT).evaluate(
        """(el) => ['[data-testid=state-chooser]', 'input[type=search]',
            '[data-testid=ctl-reforms] .switch', '[data-testid=map-fold]']
          .map((s) => Math.round(el.querySelector(s).getBoundingClientRect().top))"""
    )
    assert order == sorted(order), order
    heads = page.locator(f"{LEFT} .ctl-sec > .ctl-head .ctl-title").evaluate_all(
        "els => els.map((e) => e.textContent.trim())"
    )
    assert heads[:3] == ["1State", "2Reforms", "3Map"], heads
    assert "4Why" not in heads, heads
    expect(page.locator(f"{LEFT} [data-testid=ctl-why]")).to_have_count(0)
    # Each of the three sits in its own rounded card with a light border.
    cards = page.locator(f"{LEFT} .controls > .ctl-card").evaluate_all(
        """els => els.map((e) => { const s = getComputedStyle(e);
          return [e.querySelector('.ctl-title').textContent.trim(),
            parseFloat(s.borderTopLeftRadius), s.borderTopWidth, s.borderTopStyle]; })"""
    )
    assert [c[0] for c in cards] == ["1State", "2Reforms", "3Map"], cards
    assert all(c[1] >= 12 and c[2] == "1px" and c[3] == "solid" for c in cards), cards
    rows = chooser.locator(".sc-row")
    expect(rows).to_have_count(len(states))
    # The real states by name, then the demo state, named as such.
    names = rows.evaluate_all("els => els.map((e) => e.dataset.code)")
    assert names[-1] == "TL", names
    expect(chooser.locator('.sc-row[data-code="TL"] .sc-row-name')).to_have_text("Testland (demo)")
    # The covered squares are exactly the listed states that have a square; the rest are grey.
    covered = chooser.locator(".sc-tile.is-covered")
    codes = sorted(covered.evaluate_all("els => els.map((e) => e.dataset.code)"))
    assert codes == ["OH", "OR", "PA"], codes
    expect(chooser.locator(".sc-tile")).to_have_count(51)
    # Tags: thin data on Ohio; the state in view is the selected option, in the band.
    expect(chooser.locator('.sc-row[data-code="OH"] .sc-row-tag')).to_have_text("thin data")
    expect(chooser.locator('.sc-row[data-code="TL"]')).to_have_attribute("aria-selected", "true")
    expect(chooser.locator('.sc-row[data-code="OR"]')).to_have_attribute("aria-selected", "false")
    wheel = page.get_by_role("listbox", name="Pick a state")
    expect(wheel).to_be_visible()
    expect(chooser.locator(".sc-row.is-band")).to_have_attribute("data-code", "TL")
    # One Tab stop (the list); the arrows turn the wheel; a turn back before the pause
    # picks nothing.
    expect(wheel).to_have_attribute("tabindex", "0")
    assert chooser.locator(".sc-row[tabindex]").count() == 0
    wheel.focus()
    # The two presses go in one browser task, two frames apart, well inside the pause: a slow
    # test machine's gap between two separate presses could let the pause run out between them.
    between = wheel.evaluate(
        """async (el) => {
          const key = (k) =>
            el.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }));
          const raf = () => new Promise((r) => requestAnimationFrame(r));
          const frame = async () => { await raf(); await raf(); };
          key('ArrowUp');
          await frame();
          const mid = el.getAttribute('aria-activedescendant');
          key('ArrowDown');
          return mid;
        }"""
    )
    assert between != "sc-opt-TL", between
    expect(wheel).to_have_attribute("aria-activedescendant", "sc-opt-TL")
    page.wait_for_timeout(900)
    assert "s=TL" in page.evaluate("location.hash")
    # Testland is not thin: no thin-data line.
    expect(page.get_by_test_id("thin-note")).to_have_count(0)
    shoot(page, "state-chooser")
    assert watch.problems == []
    context.close()


def test_state_chooser_picks_by_row_square_and_wheel(browser, base_url):
    """A press on a row or a coloured square switches the state at once.

    Turning the wheel switches it once, after the turn stops, never once per row passed.
    """
    states = served_plus(base_url)
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    with_states(page, states)
    page.goto(f"{base_url}#/state?v=1&s=TL")
    chooser = page.locator(f"{LEFT} [data-testid=state-chooser]")
    expect(chooser.locator(".sc-tile.is-covered")).to_have_count(3, timeout=30000)
    chooser.locator('.sc-tile[data-code="OR"]').click()
    page.wait_for_function("() => location.hash.includes('s=OR')")
    expect(chooser.locator('.sc-row[data-code="OR"]')).to_have_attribute("aria-selected", "true")
    expect(chooser.locator(".sc-row.is-band")).to_have_attribute("data-code", "OR", timeout=5000)
    # With a real state in view, Testland is not offered: only the real states are rows.
    expect(chooser.locator('.sc-row[data-code="TL"]')).to_have_count(0)
    expect(chooser.locator(".sc-row")).to_have_count(len(states) - 1)
    chooser.locator('.sc-row[data-code="PA"]').click()
    page.wait_for_function("() => location.hash.includes('s=PA')")
    expect(chooser.locator('.sc-row[data-code="PA"]')).to_have_attribute("aria-selected", "true")
    # A link can still name Testland; then it is listed again, as the state in view.
    page.evaluate("location.hash = location.hash.replace('s=PA', 's=TL')")
    page.wait_for_function("() => location.hash.includes('s=TL')")
    expect(chooser.locator('.sc-row[data-code="TL"]')).to_have_attribute("aria-selected", "true")
    # Turn the wheel up two rows in ticks: the address changes once, to the row in the band.
    hashes = []
    page.expose_function("noteHash", lambda h: hashes.append(h))
    page.evaluate("window.addEventListener('hashchange', () => window.noteHash(location.hash))")
    box = page.get_by_test_id("state-wheel").bounding_box()
    page.mouse.move(box["x"] + 30, box["y"] + box["height"] / 2)
    for _ in range(4):
        page.mouse.wheel(0, -14)
        page.wait_for_timeout(60)
    page.wait_for_timeout(1500)
    # The pick follows a pause after the wheel stops (ui/state-chooser.js SETTLE_MS); a busy
    # runner can hold those timers back past the fixed wait, so wait for the address to name
    # the row in the band (or fail after 15 s), then check it changed only once.
    page.wait_for_function(
        """(sel) => {
          const b = document.querySelector(sel);
          return Boolean(b) && location.hash.includes(`s=${b.dataset.code}`);
        }""",
        arg=f"{LEFT} [data-testid=state-chooser] .sc-row.is-band",
        timeout=15000,
    )
    band = chooser.locator(".sc-row.is-band").get_attribute("data-code")
    assert len(hashes) <= 1, hashes
    assert f"s={band}" in page.evaluate("location.hash"), (band, hashes)
    context.close()


def test_state_chooser_on_a_phone_is_the_wheel(browser, base_url):
    states = served_plus(base_url)
    states = [dict(s, thin=True) if s["code"] == "TL" else s for s in states]
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    page = context.new_page()
    watch = Watch(page, base_url)
    with_states(page, states)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    page.get_by_role("button", name="Open the controls and results").click()
    shell.open_controls(page)
    chooser = page.locator("[data-testid=state-chooser]")
    expect(chooser).to_be_visible(timeout=30000)
    expect(chooser.locator(".sc-tiles")).to_be_hidden()
    heights = chooser.locator(".sc-row").evaluate_all(
        "els => els.map((e) => e.getBoundingClientRect().height)"
    )
    assert heights and min(heights) >= 40, heights
    note = page.get_by_test_id("thin-note")
    expect(note).to_be_visible()
    expect(note).to_contain_text("hold-out study")
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "state-chooser-phone")
    assert watch.problems == []
    context.close()


def test_switches_are_compact_and_more_holds_the_variants(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    left = page.locator(LEFT)
    bench = left.get_by_test_id("ctl-reforms").locator(".switch")
    expect(bench).to_have_count(5, timeout=30000)
    # Each row is one line: the name and the switch, all rows one height, with no figure (the
    # homes a reform adds are results). The short description is not drawn in the
    # row: it is the switch's description (out of view until keyboard focus) and the whole
    # description is the row's tooltip.
    rows = bench.evaluate_all(
        """els => els.map((e) => { const l = e.querySelector('.switch-label');
          const c = e.querySelector('.switch-caption');
          const lh = parseFloat(getComputedStyle(l).lineHeight);
          return { tip: e.title, one: l.getBoundingClientRect().height <= lh + 1,
            hidden: getComputedStyle(c).opacity === '0'
              && getComputedStyle(c).position === 'absolute',
            described: (e.getAttribute('aria-describedby') || '').split(' ').includes(c.id),
            caption: c.textContent.trim(),
            h: Math.round(e.getBoundingClientRect().height),
            value: !!e.querySelector('.switch-value') }; })"""
    )
    assert all(r["tip"] and r["one"] and not r["value"] for r in rows), rows
    assert all(r["hidden"] and r["described"] and r["caption"] for r in rows), rows
    assert len({r["h"] for r in rows}) == 1 and rows[0]["h"] <= 40, rows
    # No figures, so no column header for them; each row has its "i".
    expect(left.get_by_test_id("ctl-cols")).to_have_count(0)
    expect(left.get_by_test_id("ctl-reforms").get_by_test_id("reform-info-button")).to_have_count(5)
    # Keyboard focus shows the short description as a tip under the row.
    bench.nth(1).focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    tip = bench.nth(1).locator(".switch-caption")
    expect(tip).to_have_css("opacity", "1")
    page.keyboard.press("Tab")
    expect(tip).to_have_css("opacity", "0")
    # The quick buttons sit on the section's title line.
    head = left.get_by_test_id("ctl-reforms").locator(".ctl-head")
    expect(head.get_by_role("button", name="All five reforms")).to_be_visible()
    expect(head.get_by_role("button", name="Back to baseline")).to_be_visible()
    # Bills and extras: inside the closed More fold, in their own closed fold.
    more_all = left.get_by_test_id("ctl-more")
    expect(more_all).not_to_have_attribute("open", "")
    more_all.locator("summary").first.click()
    more = left.get_by_test_id("extra-scenarios")
    expect(more.locator("summary")).to_contain_text("More scenarios")
    expect(more).not_to_have_attribute("open", "")
    expect(more.locator('.switch[data-reform="pa_hb2186"]')).to_be_hidden()
    more.locator("summary").click()
    expect(more.locator('.switch[data-reform="pa_hb2186"]')).to_be_visible()
    expect(more.locator(".extra-switches .switch").first).to_be_visible()
    more.locator('.switch[data-reform="pa_hb2186"]').click()
    page.wait_for_function("() => location.hash.includes('pa_hb2186')")
    assert watch.problems == []
    # A link with a bill on opens with both folds open (a scenario never hides what is on).
    other = context.new_page()
    other.goto(f"{base_url}#/state?v=1&s=TL&r=pa_hb2186")
    expect(other.locator(LEFT).get_by_test_id("ctl-more")).to_have_attribute(
        "open", "", timeout=30000
    )
    expect(other.locator(LEFT).get_by_test_id("extra-scenarios")).to_have_attribute("open", "")
    context.close()


def test_reform_info_opens_a_card_and_controls_show_no_figures(browser, base_url):
    """Controls carry no homes figures; each reform's "i" opens its short card.

    The card is a modal dialog with the reform's own words (its one line and the engine's
    definition); Esc or a press outside closes it and the focus goes back to the "i". The
    headline figure is at the top of the Results panel.
    """
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    reforms = page.get_by_test_id("ctl-reforms")
    expect(reforms.locator(".switch")).to_have_count(5, timeout=30000)
    page.wait_for_timeout(1500)
    assert not re.search(r"\d", reforms.locator(".switches").inner_text()), reforms.inner_text()
    lead = page.locator('[data-zone="right"] .dock-body').get_by_test_id("pv-lead")
    expect(lead).to_be_visible(timeout=30000)
    detail = api(base_url, "reforms/adu")
    button = reforms.get_by_role("button", name="What is Accessory dwelling units?")
    button.click()
    card = page.get_by_role("dialog", name="Accessory dwelling units")
    expect(card).to_be_visible()
    expect(card).to_have_attribute("aria-modal", "true")
    words = detail.get("definition") or {}
    if words.get("description"):
        expect(card).to_contain_text(words["description"][:40])
    # Focus stays in the card; Esc closes it and the focus is back on the "i".
    for _ in range(3):
        page.keyboard.press("Tab")
        assert page.evaluate("!!document.activeElement.closest('[data-testid=reform-info]')")
    page.keyboard.press("Escape")
    expect(card).to_have_count(0)
    expect(button).to_be_focused()
    # A press outside closes it too.
    button.click()
    expect(card).to_be_visible()
    page.mouse.click(5, 5)
    expect(card).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_main_controls_fit_at_1440x900(browser, base_url):
    """The five switches, the quick buttons and the state list need no scrolling.

    The Show section starts in view.
    """
    states = served_plus(base_url)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    with_states(page, states)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    body = page.locator(f"{LEFT} .dock-body")
    expect(page.locator(f"{LEFT} .switch").nth(4)).to_be_visible(timeout=30000)
    page.wait_for_timeout(800)
    fit = body.evaluate(
        """(b) => { const box = b.getBoundingClientRect();
          const last = b.querySelector('[data-testid=ctl-reforms] .switches').lastElementChild
            .getBoundingClientRect();
          const wheel = b.querySelector('[data-testid=state-wheel]').getBoundingClientRect();
          const show = b.querySelector('[data-testid=map-fold]').getBoundingClientRect();
          return { scroll: b.scrollTop, bottom: box.bottom, last: last.bottom,
            wheel: wheel.bottom, show: show.top }; }"""
    )
    assert fit["scroll"] == 0 and fit["last"] <= fit["bottom"], fit
    assert fit["wheel"] <= fit["bottom"] and fit["show"] < fit["bottom"], fit
    shoot(page, "left-panel-1440")
    context.close()


def test_preview_is_concise(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    why = page.get_by_test_id("pv-why")
    expect(why).to_be_visible(timeout=60000)
    verdict = run_of(base_url, ["adu"])["explanation"]["verdicts"]["adu"]
    # "Why" is one short bullet per reform: the engine's verdict word and its reason, in the
    # engine's words, at most three lines.
    bullets = why.locator("li")
    expect(bullets).to_have_count(1)
    expect(bullets.first).to_have_text(f"{verdict['word']}. {verdict['why']['text']}")
    lines = bullets.first.evaluate(
        "el => el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)"
    )
    assert lines <= 3.2, lines
    # Every card: a label, one number line, at most one short line.
    cards = page.locator('[data-zone="right"] .pv-card').evaluate_all(
        """els => els.map((e) => ({ subs: e.querySelectorAll('.pv-sub').length,
          vals: e.querySelectorAll('.pv-value').length,
          valLines: e.querySelector('.pv-value')
            ? Math.round(e.querySelector('.pv-value').getBoundingClientRect().height
            / parseFloat(getComputedStyle(e.querySelector('.pv-value')).lineHeight)) : 0 }))"""
    )
    assert all(c["subs"] <= 1 and c["vals"] <= 1 and c["valLines"] <= 1 for c in cards), cards
    assert watch.problems == []
    context.close()


def test_result_tabs_name_the_reform_and_why_controls_sit_on_the_right(browser, base_url):
    """The Results panel's tabs: the reform's own name, then Why (no Answer or Compare tab).

    Each tab is a link to the same address as before. "3 Map" has the Timeline switch, off at
    first, and no time bar until it is on. The left panel has no "4 Why": on the Why tab its
    controls (the reforms on as pills, each opening Why on that reform; the funnel stages) head
    the right panel, and the assumptions wait in the left panel's closed Advanced fold. With no
    reform on there is no tab row at all, and the first section's heading is plain
    ("1 Statewide").
    """
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    nav = page.get_by_test_id("results-tabs")
    expect(nav).to_be_visible(timeout=30000)
    expect(page.locator(f"{LEFT} [data-testid=results-tabs]")).to_have_count(0)
    expect(nav.locator('[aria-current="page"]')).to_have_attribute("data-tab", "answer")
    expect(nav.locator(".result-tab")).to_have_text(["Accessory dwelling units", "Why"])
    expect(nav.locator('.result-tab[data-tab="compare"]')).to_have_count(0)
    titles = nav.locator(".result-tab").evaluate_all("els => els.map((e) => e.title)")
    assert all(titles), titles
    for tab, address in [("why", r"#/reform/adu\?"), ("answer", r"#/state\?")]:
        page.get_by_test_id("results-tabs").locator(f'.result-tab[data-tab="{tab}"]').click()
        expect(page).to_have_url(re.compile(address))
        expect(
            page.get_by_test_id("results-tabs").locator('[aria-current="page"]')
        ).to_have_attribute("data-tab", tab)
    # The year-by-year map is the Timeline switch, off at first: no time bar (the old Over time
    # switch is gone; tests/e2e/test_projection_map.py checks the timeline itself).
    expect(page.get_by_test_id("layer-years")).to_have_count(0)
    expect(page.get_by_test_id("layer-timeline")).not_to_be_checked()
    expect(page.locator('[data-zone="timebar"]')).to_have_count(0)
    # The numbered steps: 1 State, 2 Reforms, 3 Map; no 4 Why in the left panel.
    nums = page.locator(f"{LEFT} .controls > .ctl-card .ctl-n")
    expect(nums).to_have_text(["1", "2", "3"])
    expect(page.get_by_test_id("ctl-why")).to_have_count(0)
    expect(page.locator(f"{LEFT} [data-testid=why-picker]")).to_have_count(0)
    expect(page.get_by_test_id("why-controls")).to_have_count(0)
    # On Why, its controls head the right panel: the pills, then the funnel stages for the map.
    nav.locator('.result-tab[data-tab="why"]').click()
    expect(page).to_have_url(re.compile(r"#/reform/adu\?"))
    own = page.locator(f"{RIGHT} [data-testid=why-controls]")
    expect(own).to_be_visible(timeout=30000)
    expect(own.get_by_test_id("why-picker").locator(".pill")).to_have_text(["ADUs"])
    expect(own.get_by_test_id("why-picker").locator(".pill").first).to_have_attribute(
        "aria-current", "page"
    )
    expect(own.locator(".map-funnel")).to_be_visible()
    expect(page.locator(f"{LEFT} .map-funnel")).to_have_count(0)
    first = page.locator(f"{RIGHT} .dock-body > *:not(.rs-sticky)").first
    expect(first).to_have_attribute("data-testid", "why-controls")
    advanced = page.get_by_test_id("ctl-advanced")
    expect(advanced).not_to_have_attribute("open", "")
    expect(advanced.locator("#assumptions")).to_be_attached()
    expect(page.locator(f"{LEFT} #assumptions")).not_to_be_visible()
    # The last reform switched off: no tab row, no Why controls, and the results show under a
    # plain first heading.
    page.locator(f'{LEFT} .switch[data-reform="adu"]').click()
    page.wait_for_function("() => location.hash.startsWith('#/state')")
    expect(page.get_by_test_id("why-controls")).to_have_count(0)
    expect(page.get_by_test_id("ctl-advanced")).to_have_count(0)
    expect(page.get_by_test_id("results-tabs")).to_have_count(0)
    expect(page.locator(".result-tab")).to_have_count(0)
    expect(page.locator(f"{RIGHT} [role=tabpanel]")).to_have_count(0)
    expect(page.locator(f'{RIGHT} .rp-head[data-answer="answer"]')).to_have_text("1Statewide")
    expect(nums).to_have_text(["1", "2", "3"])
    assert watch.problems == []
    context.close()
