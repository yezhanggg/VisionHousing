"""End-to-end: what a first reader meets on the five-minute path (Testland, live and static).

- static, State, all five on: every switch is greyed from the start, with no line under a row
  and no line above the list; the reason ("Not on this site: ...") is each greyed switch's
  tooltip and description, and a press changes nothing;
- live, State, all five on: one scope note (the reform with a headline-scope setting, ADUs),
  not one per reform;
- live, Reform, ADU: the lever card names the old financing variants "uncapped" exactly once,
  whether or not the server's title already says it;
- live: the question box opens by keyboard with focus in its text box, and Escape closes it
  and gives focus back to its toggle;
- live: the decision view calls the long brief "Full brief" (it prints on several pages);
- the introduction says "Live from the engine" only on the live build; the static build says
  its figures are saved runs;
- the introduction is plain: a hero of words only (the title and the two buttons, shown at
  once; no opening animation, no card, no other drawing), the engine's figures, how it works
  as three open steps and the trust line, and the closing button; no county map and no
  Method & data tiles (both are on the Methods & GitHub screen), no separate questions or
  trust sections; no sideways scroll from 360 to 1440 pixels; headings
  in order; the old "#method" address opens the Methods & GitHub screen;
- with motion allowed on a wide window, the first screen shows only the hero's words, every
  wheel step moves the page by its full amount (nothing holds the scroll), and a section fades
  in as it reaches the screen;
- live, following the old "#method" address logs no console error and gets no 4xx answer;
- live, the county card of "What this law changes" writes its denominator once
  ("... single-family lots", never "lots single-family lots");
- static, "This rule changed here": the button says why the form needs the local app (the
  server writes the form and the draft from the law table) and names the commands that start it.
- live, Method: the report card's Coverage column never prints a share strictly between 0 and 1
  as 0% or 100% (the report card's own rule: 0.9988 is "99.9%").

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, SHOTS, api, open_route, wait_results

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
ALL_FIVE = f"v=1&s=TL&r={','.join(BENCHMARKS)}"
NOT_SAVED = "this mix of reforms runs only in the local app"  # the greyed switches' reason
# The benchmark switches' reason lines (an extra scenario's switch says the same words).
BENCH_WHY = ", ".join(f'.switch[data-reform="{r}"] .switch-why' for r in BENCHMARKS)
UNCAPPED = ("adu_financing_access", "adu_both")
SUFFIX = " (old uncapped variant: no appropriation limit)"


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"first-read-{name}.png"))


# ---------------------------------------------------------------- State switches (static)


def test_static_all_five_greys_the_switches_from_the_start_with_one_plain_reason(
    browser, static_url
):
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query=ALL_FIVE)
    wait_results(page)
    left = page.locator('[data-zone="left"]')
    # The reason is kept out of sight: the greyed switches' tooltip and description.
    note = left.get_by_test_id("static-mixes")
    expect(note).to_contain_text("Not on this site")
    expect(note).to_contain_text(NOT_SAVED)
    expect(note).to_have_class(re.compile(r"\bvisually-hidden\b"))
    note_id = note.get_attribute("id")
    # The saved-mix check has run: each benchmark switch knows its press leaves the saved set.
    fees = left.locator('.switch[data-reform="fees"]')
    expect(left.locator('[data-unsaved="true"] .switch[data-reform="fees"]')).to_have_count(
        1, timeout=15000
    )
    expect(left.locator('[data-unsaved="true"]')).to_have_count(
        left.locator("[data-unsaved]").count()
    )
    # Greyed from the start (not only once focused), each one still on, and its reason is its
    # tooltip and description: no line is added under a row, so nothing moves.
    for r in BENCHMARKS:
        sw = left.locator(f'.switch[data-reform="{r}"]')
        expect(sw).to_have_class(re.compile("is-blocked"))
        expect(sw).to_have_attribute("aria-disabled", "true")
        expect(sw).to_have_attribute("aria-pressed", "true")
        expect(sw).to_have_attribute("title", re.compile(NOT_SAVED))
        assert note_id in (sw.get_attribute("aria-describedby") or "").split()
    expect(left.locator(BENCH_WHY)).to_have_count(0)
    shot(page, "static-all-five-greyed")
    # Pressed: nothing changes (all five stay on).
    fees.click(force=True)
    expect(fees).to_have_attribute("aria-pressed", "true")
    expect(left.locator('.switch[aria-pressed="true"]')).to_have_count(5)
    # Focus changes nothing either.
    fees.focus()
    expect(fees).to_have_attribute("aria-disabled", "true")
    expect(left.locator(BENCH_WHY)).to_have_count(0)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- scope notes (live)


def test_all_five_show_one_scope_note(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=ALL_FIVE)
    wait_results(page)
    expect(page.get_by_test_id("pv-why")).to_be_visible(timeout=60000)
    notes = page.get_by_test_id("scope-note")
    expect(notes).to_have_count(1)
    expect(notes).to_have_attribute("data-reform", "adu")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- lever card (live)


def _lever_with_titles(route) -> None:
    """The real lever reply, with one uncapped title already saying it and one not.

    The fetch waits as long as the test does (240 s): the lever card runs every variant, which
    takes longer than Playwright's default 30 s on GitHub's runner.
    """
    reply = route.fetch(timeout=240000)
    body = reply.json()
    effects = body.get("effects") or []
    assert effects, "the lever reply has effects"
    by = {e["variant"]: e for e in effects}
    for v in UNCAPPED:
        if v not in by:
            by[v] = {**effects[0], "variant": v, "title": v}
            effects.append(by[v])
    # One title already carries the words (as the server's variant titles now do), one does not.
    first = by[UNCAPPED[0]]
    if "uncapped" not in first["title"].lower():
        first["title"] = f"{first['title']}{SUFFIX}"
    second = by[UNCAPPED[1]]
    second["title"] = second["title"].split(" (old uncapped")[0].replace("uncapped", "").strip()
    body["effects"] = effects
    route.fulfill(response=reply, body=json.dumps(body))


def test_lever_says_uncapped_once_with_either_title(browser, base_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.route("**/api/v1/lever/TL?r=adu*", _lever_with_titles)
    page.goto(f"{base_url}#/reform/adu?v=1&s=TL&r=adu")
    card = page.get_by_test_id("lever")
    expect(card.locator(".ec-eff-list")).to_be_visible(timeout=240000)
    for v in UNCAPPED:
        title = card.locator(f'.ec-eff[data-variant="{v}"] .ec-eff-title')
        expect(title).to_have_count(1)
        assert title.inner_text().lower().count("uncapped") == 1, title.inner_text()
    shot(page, "lever-uncapped")
    context.close()


# ---------------------------------------------------------------- question box (live)


def test_question_box_takes_focus_and_closes_on_escape(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    toggle = page.locator(".ask .chat-toggle")
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#chat-input")).to_be_focused()
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#chat-input")).to_be_hidden()
    expect(toggle).to_be_focused()
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- brief name (live)


def test_decision_view_calls_the_long_brief_full_brief(browser, base_url):
    # The decision view is the first part of the Why tab (the How it works screen).
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    use = page.get_by_test_id("decision-view").locator("[data-step=use]")
    expect(use.get_by_role("button", name="Full brief")).to_be_visible(timeout=60000)
    expect(page.get_by_text("One-page brief")).to_have_count(0)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- introduction


def test_intro_says_live_only_on_the_live_build(browser, base_url, static_url):
    for url, live in ((base_url, True), (static_url, False)):
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        page.goto(url)
        lede = page.get_by_test_id("figures-lede")
        expect(lede).to_be_attached(timeout=30000)
        if live:
            expect(lede).to_contain_text("Live from the engine")
        else:
            expect(lede).not_to_contain_text("Live from the engine")
            expect(lede).to_contain_text("saved runs")
        context.close()


INTRO_WIDTHS = (360, 390, 768, 1200, 1440)


def test_intro_is_plain_sections_at_every_width(browser, base_url):
    for width in INTRO_WIDTHS:
        context = browser.new_context(
            viewport={"width": width, "height": 900}, reduced_motion="reduce"
        )
        page = context.new_page()
        page.goto(base_url)
        intro = page.locator("main.intro")
        expect(intro).to_be_visible()
        expect(intro.locator("h1")).to_have_count(1)
        # The hero is words only: the title and the buttons; no card, no drawing, no opening word.
        drawing = intro.locator(".intro-hero svg:not(.intro-arrow), .intro-hero-card")
        expect(drawing).to_have_count(0)
        expect(intro.locator(".intro-mark, .wr-svg")).to_have_count(0)
        # Title, the one purpose sentence, the buttons: no other line on the first screen.
        expect(page.get_by_test_id("intro-promise")).to_have_count(0)
        expect(intro.get_by_test_id("intro-purpose")).to_have_count(1)
        expect(intro.locator(".intro-hero p:not(.intro-purpose)")).to_have_count(0)
        expect(page.get_by_role("link", name="Open the tool")).to_have_count(2)
        expect(page.get_by_role("button", name="Take the tour")).to_be_visible()
        expect(intro.locator(".intro-board .intro-figs")).to_be_visible(timeout=30000)
        # Short fixed labels; the engine's numbers stay, its full labels are the tooltips.
        expect(intro.locator(".intro-fig-label").first).to_have_text(
            "Baseline: homes under current law"
        )
        expect(intro.locator(".intro-how .intro-step")).to_have_count(3)
        expect(intro.locator(".intro-how details")).to_have_count(0)
        expect(page.get_by_test_id("intro-trust")).to_contain_text("No AI in the estimate")
        # Method & data and the county map are not on the home page (both are on the Methods
        # & GitHub screen).
        expect(intro.locator(".intro-tile, #method")).to_have_count(0)
        expect(intro.get_by_test_id("county-atlas")).to_have_count(0)
        # The old questions and trust sections are gone.
        expect(intro.locator(".intro-q, .intro-trust-list")).to_have_count(0)
        levels = intro.locator("h1, h2").evaluate_all("els => els.map(e => e.tagName)")
        assert levels[0] == "H1" and set(levels[1:]) == {"H2"}, levels
        assert page.evaluate("document.documentElement.scrollWidth") <= width, width
        context.close()


def test_intro_first_screen_is_words_and_the_scroll_reveals(browser, base_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.goto(base_url)
    expect(page.locator("#intro-title")).to_be_visible()
    # No opening animation: the title and the buttons are fully shown at once.
    expect(page.locator("#intro-title")).to_have_css("opacity", "1", timeout=500)
    expect(page.locator(".intro-actions")).to_have_css("opacity", "1", timeout=500)
    page.wait_for_timeout(500)
    # The first screen holds the hero alone: the next section starts below the window.
    hero = page.locator(".intro-hero").bounding_box()
    assert hero["height"] >= 900, hero
    assert page.locator(".intro-figures").bounding_box()["y"] >= 900
    expect(page.locator("#intro-title")).to_have_css("opacity", "1")
    how = page.locator(".intro-how .intro-step").first
    expect(how).not_to_have_class(re.compile(r"\bis-in\b"))
    page.mouse.move(700, 450)
    for _ in range(9):
        page.mouse.wheel(0, 100)
        page.wait_for_timeout(100)
    y = 0
    for _ in range(30):
        y = page.evaluate("scrollY")
        if y >= 900:
            break
        page.wait_for_timeout(100)
    assert y == 900, y  # nine wheel steps of 100 px move the page 900 px: none is held back
    how.scroll_into_view_if_needed()
    expect(how).to_have_class(re.compile(r"\bis-in\b"))
    context.close()


def test_old_method_anchor_opens_the_methods_screen(browser, base_url):
    """The home page's old "#method" address opens the Methods & GitHub screen."""
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    page = context.new_page()
    watch = shell.Watch(page, base_url)
    missing: list[str] = []
    page.on("response", lambda r: r.status >= 400 and missing.append(f"{r.status} {r.url}"))
    page.goto(f"{base_url}#method")
    expect(page).to_have_url(re.compile(r"#/method\?"))
    expect(page.locator("main.intro")).to_have_count(0)
    expect(page.get_by_test_id("code-card")).to_be_visible(timeout=30000)
    page.get_by_role("button", name="Sources", exact=True).click()
    expect(page.locator("#provenance")).to_be_attached(timeout=30000)
    page.wait_for_timeout(1000)
    # The old address has no scenario, so the screen opens on the default state (Pennsylvania),
    # which this Testland server has no pack for: those answers are the only misses.
    # The strip at the top of Methods asks for the default state's run too (POST /run).
    left = [m for m in missing if "PA" not in m and not m.endswith("/api/v1/run")]
    assert left == [], missing
    assert [p for p in watch.problems if "404" not in p] == [], watch.problems
    context.close()


# ---------------------------------------------------------------- law card (live)


def test_law_card_writes_the_denominator_once(browser, base_url):
    from test_law_changes_ui import _open_county_card, turn_on

    d = api(base_url, "states/TL/law-changes?r=adu")["changes"]
    c = d["counties"][0]
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    card = _open_county_card(page, c["name"])
    den = card.get_by_test_id("law-denominator")
    expect(den).to_contain_text(d["denominator"]["label"])
    number = c["denominator"]["shown"].removesuffix(f" {c['denominator']['unit']}")
    expect(den).to_contain_text(number)
    assert f"{c['denominator']['unit']} {d['denominator']['label']}" not in den.inner_text()
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- rule changed (static)


def test_static_rule_changed_says_why_and_how(browser, static_url):
    from tests.test_law_changes import AS_OF, HOOKS, RULES, TABLES, replace_law

    from visionhousing.api import law_changes as lc
    from visionhousing.api.comparison_cache import _clean
    from visionhousing.engine.context import load_context

    ctx = replace_law(load_context("TL"), RULES)
    d = lc.build_payload(ctx, "adu", TABLES, None, hooks=HOOKS, as_of=AS_OF)
    body = json.dumps(_clean({"changes": d, "read_next": None}))
    context, page, _watch = open_route(
        browser, static_url, "reform", DESKTOP, query="v=1&s=TL&r=adu"
    )
    page.route(
        "**/data/TL/law_changes/adu.json",
        lambda route: route.fulfill(status=200, content_type="application/json", body=body),
    )
    from test_law_changes_ui import _open_county_card, turn_on

    expect(page.get_by_test_id("law-mode")).to_be_enabled(timeout=30000)
    turn_on(page)
    card = _open_county_card(page, d["counties"][0]["name"])
    opener = card.locator(".rule-changed-open")
    opener.get_by_test_id("rule-changed").click()
    said = opener.get_by_test_id("rule-changed-static")
    expect(said).to_contain_text("Runs in the local app only")
    # One line for anything the static site cannot run (it names the command to start the app).
    expect(said).to_contain_text("make app")
    shot(page, "static-rule-changed")
    context.close()


# ---------------------------------------------------------------- report card shares (live)

SHARES = [(0.9988, "99.9%"), (0.0004, "0.1%"), (0.85, "85%"), (1.0, "100%"), (0.0, "0%")]


def test_report_card_coverage_never_rounds_a_part_to_all_or_none(browser, base_url):
    """The Coverage column follows the report card's own share rule (data/report_card.py)."""
    from visionhousing.data.report_card import share_text

    assert [share_text(v) for v, _ in SHARES] == [t for _, t in SHARES]
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()

    def with_shares(route):
        reply = route.fetch()
        body = reply.json()
        inputs = body["inputs"]
        assert len(inputs) >= len(SHARES)
        for i, (v, _) in enumerate(SHARES):
            inputs[i]["coverage"] = v
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/v1/report-card*", with_shares)
    page.goto(f"{base_url}#/method?v=1&s=TL")
    rows = page.locator("#report-card tbody tr")
    expect(rows.first).to_be_visible(timeout=30000)
    for i, (_, text) in enumerate(SHARES):
        expect(rows.nth(i).locator('td[data-label="Coverage"]')).to_have_text(text)
    context.close()
