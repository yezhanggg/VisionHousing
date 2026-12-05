"""End-to-end: the left panel (ui/controls.js), its state wheel, and the concise Preview.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- the panel reads 1 Reforms, 2 State, 3 Show; the state chooser is the US as small squares
  (the states on the server's list coloured, the rest grey) beside a wheel with every state on
  that list (real states by name, the demo state last), with its "thin data" tag; a state
  added to the list (Oregon here) appears by itself; the wheel is one Tab stop (a listbox),
  the arrows turn it and the pick waits for a pause, so a turn starts one run, not one per row;
  a row or a square picks at once; on a phone the squares are left out and each row is a
  40 px target;
- the reform switches are compact rows (name and one short line, the whole description in the
  row's tooltip) with the reform's middle estimate here (the ranking check's own text), the
  quick buttons sit on the section's title line, and the Pennsylvania bills and the extra
  scenarios wait in the closed More fold;
- at 1440 x 900 the five benchmark switches, the quick buttons and the wheel are in view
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
    # The panel reads top to bottom: 1 Reforms, 2 State (the chooser, then the search), 3 Show.
    order = page.locator(LEFT).evaluate(
        """(el) => ['[data-testid=ctl-reforms] .switch', '[data-testid=state-chooser]',
            'input[type=search]', '[data-testid=show-nav]']
          .map((s) => Math.round(el.querySelector(s).getBoundingClientRect().top))"""
    )
    assert order == sorted(order), order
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
    page.keyboard.press("ArrowUp")
    expect(wheel).not_to_have_attribute("aria-activedescendant", "sc-opt-TL")
    page.keyboard.press("ArrowDown")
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
    chooser.locator('.sc-row[data-code="TL"]').click()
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
    # Each row: the name, one short line on one line, the whole description as its tooltip,
    # and a slot for the reform's middle estimate here (drawn from the start).
    rows = bench.evaluate_all(
        """els => els.map((e) => { const c = e.querySelector('.switch-caption');
          const lh = parseFloat(getComputedStyle(c).lineHeight);
          return { tip: e.title, one: c.getBoundingClientRect().height <= lh + 1,
            h: e.getBoundingClientRect().height, value: !!e.querySelector('.switch-value') }; })"""
    )
    assert all(r["tip"] and r["one"] and r["value"] for r in rows), rows
    assert max(r["h"] for r in rows) <= 48, rows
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


def test_reform_rows_show_each_middle_estimate(browser, base_url):
    """Each benchmark row shows the reform's middle estimate alone here.

    The text is the ranking check's own (the same records as the results' five rows).
    """
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{base_url}#/state?v=1&s=TL")
    ranking = api(base_url, "states/TL/comparisons?part=ranking")["ranking"]["benchmark"]["ranges"]
    values = page.get_by_test_id("ctl-reforms").locator(".switch-value")
    expect(values.first).not_to_have_text("", timeout=90000)
    for rid, r in ranking.items():
        mid = r["shown"]["p50"]
        cell = page.locator(f'[data-testid=ctl-reforms] .switch[data-reform="{rid}"] .switch-value')
        expect(cell).to_have_text("0" if mid in ("0", "0.0") else f"+{mid}")
    context.close()


def test_main_controls_fit_at_1440x900(browser, base_url):
    """The five switches, the quick buttons and the state wheel need no scrolling.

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
          const show = b.querySelector('[data-testid=show-nav]').getBoundingClientRect();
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
    sentence = run_of(base_url, ["adu"])["explanation"]["headline"]["sentence"]["text"]
    # The engine's words, whole, in the page; the first sentence in view, at most three lines.
    expect(why.locator(".pv-text")).to_contain_text(sentence.split(". ")[0])
    lines = why.locator(".pv-text").evaluate(
        "el => el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)"
    )
    assert lines <= 3.2, lines
    toggle = why.locator(".pv-toggle")
    if toggle.count():
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(toggle).to_have_text("Less")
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


def test_show_rows_switch_the_view_and_year_by_year(browser, base_url):
    """The Show rows replace the old screen switch.

    Each row is a link to the same address as before; "Year by year" is the answer with the
    Projection layer on, and "The answer" turns it off again.
    """
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    nav = page.get_by_test_id("show-nav")
    expect(nav).to_be_visible(timeout=30000)
    expect(nav.locator('[aria-current="page"]')).to_have_attribute("data-show", "answer")
    for row, address in [
        ("compare", r"#/compare\?"),
        ("how", r"#/reform/adu\?"),
        ("place", r"#/place"),
    ]:
        nav = page.get_by_test_id("show-nav")
        nav.locator(f'.show-row[data-show="{row}"]').click()
        expect(page).to_have_url(re.compile(address))
        expect(page.get_by_test_id("show-nav").locator('[aria-current="page"]')).to_have_attribute(
            "data-show", row
        )
    page.get_by_test_id("show-nav").locator('.show-row[data-show="years"]').click()
    page.wait_for_function("() => location.hash.startsWith('#/state')")
    expect(page.locator('[data-zone="layers"]')).to_have_attribute("data-layer", "years")
    expect(page.get_by_test_id("show-nav").locator('[aria-current="page"]')).to_have_attribute(
        "data-show", "years"
    )
    page.get_by_test_id("show-nav").locator('.show-row[data-show="answer"]').click()
    expect(page.locator('[data-zone="layers"]')).not_to_have_attribute("data-layer", "years")
    # The screen's own settings appear under their own title on How it works only.
    page.get_by_test_id("show-nav").locator('.show-row[data-show="how"]').click()
    expect(page.get_by_test_id("ctl-own")).to_contain_text("How it works")
    assert watch.problems == []
    context.close()
