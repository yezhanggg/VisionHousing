"""End-to-end: the left panel's state chooser and its concise controls, and the concise Preview.

On the built front end (the same Testland server as tests/e2e/test_shell.py), this checks that:
- the state chooser sits at the top of the left panel (after the screen switch): the US as
  small squares (the states on the server's list coloured, the rest grey) and every state on
  that list as a pill with its tag ("thin data", "synthetic"); a state added to the list
  (Oregon here) appears by itself; the pills are one Tab stop, arrows move between them,
  Enter picks, and the state in view is pressed; on a phone the squares are left out and each
  pill is a 44 px target;
- the reform switches are compact rows (name and one short line, the whole description in the
  row's tooltip), the quick buttons sit on the group's title line, and the Pennsylvania bills
  and the extra scenarios wait in one closed "More scenarios" fold;
- at 1440 x 900 the state chooser, the five benchmark switches and the quick buttons are in
  view without scrolling the panel;
- the Preview's "Why" shows the engine's first sentence held to three lines, the rest one
  press ("More") away; every card is a label, one number line and at most one short line.

This module checks the Preview default, so it opts out of the shared "open Expanded" set-up in
tests/e2e/conftest.py.
"""

from __future__ import annotations

import json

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
    # At the top of the panel: right after the screen switch, before the search and switches.
    order = page.locator(LEFT).evaluate(
        """(el) => ['.tool-nav', '[data-testid=state-chooser]', 'input[type=search]', '.switch']
          .map((s) => Math.round(el.querySelector(s).getBoundingClientRect().top))"""
    )
    assert order == sorted(order), order
    pills = chooser.locator(".sc-pill")
    expect(pills).to_have_count(len(states))
    # The covered squares are exactly the listed states that have a square; the rest are grey.
    covered = chooser.locator(".sc-tile.is-covered")
    codes = sorted(covered.evaluate_all("els => els.map((e) => e.dataset.code)"))
    assert codes == ["OH", "OR", "PA"], codes
    expect(chooser.locator(".sc-tile")).to_have_count(51)
    # Tags: thin data on Ohio, synthetic on Testland; the state in view is pressed.
    expect(chooser.locator('.sc-pill[data-code="OH"] .sc-pill-tag')).to_have_text("thin data")
    expect(chooser.locator('.sc-pill[data-code="TL"]')).to_have_attribute("aria-pressed", "true")
    expect(chooser.locator('.sc-pill[data-code="OR"]')).to_have_attribute("aria-pressed", "false")
    expect(page.get_by_role("group", name="Pick a state")).to_be_visible()
    # One Tab stop; arrows move the focus without picking.
    tl = chooser.locator('.sc-pill[data-code="TL"]')
    expect(tl).to_have_attribute("tabindex", "0")
    assert chooser.locator('.sc-pill[tabindex="0"]').count() == 1
    tl.focus()
    page.keyboard.press("Home")
    first = page.evaluate("document.activeElement.dataset.code")
    assert first == sorted(states, key=lambda s: s["name"].split(" (")[0])[0]["code"], first
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.dataset.code") != first
    expect(tl).to_have_attribute("aria-pressed", "true")  # moving is not picking
    # Testland is not thin: no thin-data line.
    expect(page.get_by_test_id("thin-note")).to_have_count(0)
    shoot(page, "state-chooser")
    assert watch.problems == []
    context.close()


def test_state_chooser_picks_by_pill_and_square(browser, base_url):
    """A press on a pill or a coloured square switches the scenario's state (the address)."""
    states = served_plus(base_url)
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    with_states(page, states)
    page.goto(f"{base_url}#/state?v=1&s=TL")
    chooser = page.locator(f"{LEFT} [data-testid=state-chooser]")
    expect(chooser.locator(".sc-tile.is-covered")).to_have_count(3, timeout=30000)
    chooser.locator('.sc-tile[data-code="OR"]').click()
    page.wait_for_function("() => location.hash.includes('s=OR')")
    expect(chooser.locator('.sc-pill[data-code="OR"]')).to_have_attribute("aria-pressed", "true")
    chooser.locator('.sc-pill[data-code="TL"]').focus()
    page.keyboard.press("Enter")
    page.wait_for_function("() => location.hash.includes('s=TL')")
    expect(chooser.locator('.sc-pill[data-code="TL"]')).to_have_attribute("aria-pressed", "true")
    context.close()


def test_state_chooser_on_a_phone_is_the_pill_list(browser, base_url):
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
    heights = chooser.locator(".sc-pill").evaluate_all(
        "els => els.map((e) => e.getBoundingClientRect().height)"
    )
    assert heights and min(heights) >= 44, heights
    note = page.get_by_test_id("thin-note")
    expect(note).to_be_visible()
    expect(note).to_contain_text("hold-out study")
    no_sideways_scroll(page, PHONE["width"])
    shoot(page, "state-chooser-phone")
    assert watch.problems == []
    context.close()


def test_switches_are_compact_and_more_scenarios_is_one_closed_fold(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base_url)
    page.goto(f"{base_url}#/state?v=1&s=TL&r=adu")
    left = page.locator(LEFT)
    bench = left.locator(".switches.is-compact").first.locator(".switch")
    expect(bench).to_have_count(5, timeout=30000)
    # Each row: the name, one short line on one line, the whole description as its tooltip.
    rows = bench.evaluate_all(
        """els => els.map((e) => { const c = e.querySelector('.switch-caption');
          const lh = parseFloat(getComputedStyle(c).lineHeight);
          return { tip: e.title, one: c.getBoundingClientRect().height <= lh + 1,
            h: e.getBoundingClientRect().height }; })"""
    )
    assert all(r["tip"] and r["one"] for r in rows), rows
    assert max(r["h"] for r in rows) <= 48, rows
    # The quick buttons sit on the group's title line.
    head = left.locator(".group-head")
    expect(head.get_by_role("button", name="All five reforms")).to_be_visible()
    expect(head.get_by_role("button", name="Back to baseline")).to_be_visible()
    # Bills and extras: one closed fold, opened on demand; it holds both groups.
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
    # A link with a bill on opens with the fold open (a scenario never hides what is on).
    other = context.new_page()
    other.goto(f"{base_url}#/state?v=1&s=TL&r=pa_hb2186")
    expect(other.locator(LEFT).get_by_test_id("extra-scenarios")).to_have_attribute(
        "open", "", timeout=30000
    )
    context.close()


def test_main_controls_fit_at_1440x900(browser, base_url):
    """The state chooser, the five switches and the quick buttons need no scrolling."""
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
          const last = [...b.querySelectorAll('.switches.is-compact')][0]
            .lastElementChild.getBoundingClientRect();
          const head = b.querySelector('.group-head').getBoundingClientRect();
          return { scroll: b.scrollTop, bottom: box.bottom, last: last.bottom,
            head: head.bottom }; }"""
    )
    assert fit["scroll"] == 0 and fit["last"] <= fit["bottom"], fit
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
