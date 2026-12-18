"""End-to-end: the map and side-panel fixes (legend, panel heights, county search, scope words).

On Testland, in a headless browser, live (the back end) unless named static:

- the Reform map opens on the homes the reform adds (the run's own key with its classes), not
  on the first funnel stage; a stage shades the map only once pressed, and then the funnel's
  key shows;
- on the fee cut and parking Reform screens the legend shows the same classes and measure
  buttons as the State screen (the API's class words);
- with nearly every county in one share-of-baseline class the map opens on another measure and
  the key says why (the map reply is given one class by the test, since Testland's spread
  depends on the draws);
- at 1280 x 720 the left panel runs down to the question box and the legend is capped, on
  State, Reform and Compare; on a phone no screen scrolls sideways;
- "Find a county" opens the first county whose name starts with the text, and says
  "No county matches" otherwise;
- the headline scope line and the Alternatives sheet print the server's scope words
  (`scope_label`), never the scope id;
- a baseline-card row with no sources prints no stray "0";
- the compact Share and export menu is aligned by its CSS class, not an inline style;
- static: a switch whose press would make an unsaved mix is greyed from the start, its reason
  ("Not on this site: ...") its tooltip and description, never a line in the panel.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import (
    DESKTOP,
    PHONE,
    SHOTS,
    api,
    no_sideways_scroll,
    open_route,
    run_of,
    wait_results,
)

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
SMALL = {"width": 1280, "height": 720}
KEY_MAX_SHARE = 0.38  # --key-max in css/shell.css: min(38vh, 340px)
ONE_CLASS_SHARE = 0.9  # ONE_CLASS_SHARE in web/js/ui/map.js


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"a_u7-{name}.png"))


def settle(page) -> None:
    page.wait_for_timeout(500)
    # Bounded: an animation that is paused or never runs (e.g. the map's own loops in a
    # headless page) never settles its `finished` promise, and page.evaluate has no
    # timeout of its own, so an unbounded wait hung the whole run.
    page.evaluate(
        """() => Promise.race([
          Promise.all(document.getAnimations()
            .filter((a) => a.playState === "running"
              && a.effect?.getComputedTiming().iterations !== Infinity)
            .map((a) => a.finished.catch(() => null))),
          new Promise((done) => setTimeout(done, 3000)),
        ])"""
    )


def box(page, selector: str) -> dict:
    return page.evaluate(
        """(s) => { const r = document.querySelector(s).getBoundingClientRect();
          return { l: r.left, t: r.top, r: r.right, b: r.bottom, h: r.height }; }""",
        selector,
    )


# ---------------------------------------------------------------- Reform legend


def test_reform_map_opens_on_homes_added(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    key = page.locator(".map-legend")
    funnel = page.locator(".map-funnel").first
    expect(funnel).to_be_visible(timeout=30000)
    tabs = funnel.get_by_role("tab")
    # The steps in order, the result last and shown first: "N. Homes added".
    expect(tabs.first).to_have_text(re.compile(r"^1\. "))
    expect(tabs.last).to_have_text(re.compile(r"^\d\. Homes added$"))
    expect(tabs.last).to_have_attribute("aria-selected", "true")
    # The usual key: the run's classes in the API's words, no funnel stage.
    expect(key.locator(".funnel-key")).to_have_count(0)
    expect(key.locator(".key-title")).to_have_text(
        "Added homes as a share of each county's baseline (middle estimate)"
    )
    expect(key.locator(".key-range")).to_have_text([c["label"] for c in reply["classes"]])
    shot(page, "reform-adu-opens-on-homes-added")
    # Pressing a stage shades the map by it and the funnel's key takes over.
    tabs.nth(0).click()
    steps = api(base_url, "states/TL/tract-funnel?s=TL&r=adu")["funnel"]["adu"]["steps"]
    expect(key.locator(".funnel-key .key-title")).to_contain_text(f"Stage 1 of {len(steps)}")
    tabs.last.click()
    expect(key.locator(".funnel-key")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_fee_and_parking_maps_have_a_key(browser, base_url):
    for reform in ("fees", "parking"):
        context, page, watch = open_route(
            browser, base_url, f"#/reform/{reform}", DESKTOP, query=f"v=1&s=TL&r={reform}"
        )
        wait_results(page)
        reply = api(base_url, f"states/TL/map?s=TL&r={reform}")
        key = page.locator(".map-legend")
        expect(key.locator(".key-range")).to_have_text(
            [c["label"] for c in reply["classes"]], timeout=30000
        )
        expect(page.get_by_test_id("map-units").get_by_role("radio").first).to_be_visible()
        expect(page.get_by_test_id("county-table-button")).to_be_visible()
        shot(page, f"reform-{reform}-key")
        assert watch.problems == []
        context.close()


def opening(reply: dict) -> str:
    """The measure the map should open on (the same rule as `openingMeasure` in ui/map.js)."""

    def top(measure: str) -> float:
        counts: dict[str, int] = {}
        for c in reply["counties"]:
            cls = c["class"] if measure == "change" else (c.get("measure_class") or {}).get(measure)
            if cls in (None, "nodata", "none"):
                continue
            counts[cls] = counts.get(cls, 0) + 1
        return max(counts.values()) / sum(counts.values()) if counts else 0.0

    if top("change") < ONE_CLASS_SHARE:
        return "change"
    have = {m["id"] for m in reply["measures"]}
    # Only the number of homes is tried: the map has no per-1,000 unit any more.
    return "added" if "added" in have and top("added") < ONE_CLASS_SHARE else "change"


def test_one_colour_map_opens_on_another_measure(browser, base_url):
    reply = api(base_url, "states/TL/map?s=TL&r=adu")
    one = json.loads(json.dumps(reply))
    for c in one["counties"]:
        if c["class"] not in ("nodata", "none"):
            c["class"] = "a_lot"
    want = opening(one)
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")

    def one_class(route):
        r = route.fetch()
        route.fulfill(response=r, body=json.dumps({**r.json(), "counties": one["counties"]}))

    page.route("**/api/v1/states/TL/map*", one_class)
    # The first load's own requests (summary, map) may still be in flight; a reload would
    # cut them off and Watch would list them as failed.
    watch.quiet()
    page.reload()
    wait_results(page)
    key = page.locator(".map-legend")
    units = page.get_by_test_id("map-units")
    expect(units.get_by_role("radio")).to_have_count(2)
    expect(units.get_by_role("radio", name="Per 1,000 homes")).to_have_count(0)
    if want == "change":
        expect(key.get_by_test_id("key-auto-note")).to_have_count(0)
        expect(units.get_by_role("radio", name="% of baseline")).to_be_checked()
    else:
        assert want == "added", want
        expect(units.get_by_role("radio", name="Number of homes")).to_be_checked()
        expect(key.get_by_test_id("key-layer")).to_have_text(
            "Homes added · Number of homes · by county"
        )
        spec = next(m for m in reply["measures"] if m["id"] == want)
        expect(key.locator(".key-title")).to_have_text(spec["title"], timeout=30000)
        # The key is compact: its long words and the note sit behind its small "i".
        expect(key.get_by_test_id("key-auto-note")).to_be_hidden()
        key.get_by_test_id("key-info").click()
        expect(key.get_by_test_id("key-auto-note")).to_be_visible()
        shot(page, "state-one-colour-opens-number")
        # The reader's own pick wins and the note goes.
        page.get_by_test_id("map-units").get_by_role("radio", name="% of baseline").check()
        expect(key.get_by_test_id("key-auto-note")).to_have_count(0)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- panel heights


def test_left_panel_runs_to_the_question_box_at_1280(browser, base_url):
    for route, query, name in (
        ("state", "v=1&s=TL&r=adu,missing_middle,tod,parking,fees", "state-all-five"),
        ("reform", "v=1&s=TL", "reform-adu"),
        ("compare", "v=1&s=TL", "compare"),
    ):
        context, page, watch = open_route(browser, base_url, route, SMALL, query=query)
        wait_results(page)
        expect(page.locator(".map-legend")).to_be_visible(timeout=30000)
        settle(page)
        left = box(page, '[data-zone="left"]')
        chat = box(page, '[data-zone="chat"]')
        key = box(page, ".hud .map-legend")
        right = box(page, '[data-zone="right"]')
        # The left panel ends one grid gap (12 px) above the question box, with no empty cell.
        assert chat["t"] - left["b"] <= 12 * 2 + 2, (name, left, chat)
        assert key["h"] <= SMALL["height"] * KEY_MAX_SHARE + 1, (name, key)
        assert right["h"] >= SMALL["height"] * 0.45, (name, right)
        shot(page, f"1280-{name}")
        # In 3D the key grows (the column patch) but stays capped.
        if route != "reform":
            page.locator(".camera-stack").get_by_role("button", name="3D", exact=True).click()
            settle(page)
            key = box(page, ".hud .map-legend")
            left = box(page, '[data-zone="left"]')
            assert key["h"] <= SMALL["height"] * KEY_MAX_SHARE + 1, (name, "3d", key)
            assert chat["t"] - left["b"] <= 12 * 2 + 2, (name, "3d", left, chat)
            shot(page, f"1280-{name}-3d")
        assert watch.problems == []
        context.close()


def test_phone_has_no_sideways_scroll(browser, base_url):
    for route, query in (
        ("reform", "v=1&s=TL"),
        ("#/reform/fees", "v=1&s=TL"),
        ("state", "v=1&s=TL&r=adu,missing_middle,tod,parking,fees"),
    ):
        context, page, _watch = open_route(browser, base_url, route, PHONE, query=query)
        wait_results(page)
        no_sideways_scroll(page, PHONE["width"])
        if route == "reform":
            shot(page, "phone-reform-adu")
        context.close()


# ---------------------------------------------------------------- county search


def test_find_a_county_opens_the_first_match(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    counties = api(base_url, "states/TL/map?s=TL&r=adu")["counties"]
    name = counties[0]["name"]
    prefix = name.split()[0][:4]
    first = next(c for c in counties if c["name"].lower().startswith(prefix.lower()))
    find = page.locator(".map-find-input")
    find.fill(prefix)
    find.press("Enter")
    # The county opens on the Answer, at the top of its results (the tab stays on Answer).
    expect(page.locator("[data-testid=county-answer] #county-title")).to_have_text(first["name"])
    expect(page).to_have_url(re.compile(rf"&c={first['fips']}$"))
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("county-answer")).to_have_count(0)
    find.fill("zzz no such place")
    find.press("Enter")
    none = page.get_by_test_id("map-find-none")
    expect(none).to_have_text('No county matches "zzz no such place"')
    shot(page, "find-no-match")
    find.fill("z")
    expect(page.get_by_test_id("map-find-none")).to_have_text("")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- scope words, card rows


def test_scope_words_are_the_servers_label(browser, base_url):
    run = run_of(base_url, ["adu"])
    head = run["reform_results"]["adu"]["accounting"]["headline"]
    assert head.get("scope_label"), "the payload contract gives the scope words"
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    note = page.get_by_test_id("scope-note").first
    expect(note.locator(".scope-key")).to_contain_text(head["scope_label"])
    for c in head.get("companions") or []:
        expect(note.locator(f'.scope-comp[data-scope="{c["scope"]}"]')).to_contain_text(c["label"])
    context.close()
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    shell.open_variants(page)
    button = page.get_by_test_id("alternatives-button")
    expect(button).to_be_visible(timeout=30000)
    button.click()
    line = page.get_by_test_id("alt-benchmark")
    expect(line).to_be_visible(timeout=240000)
    alt = api(base_url, "states/TL/alternatives?r=adu")["headline"]
    expect(line.locator(".alt-scope")).to_contain_text(f"counts {alt['scope_label']}")
    assert f"counts {alt['scope']};" not in line.inner_text()
    shot(page, "alternatives-scope-label")
    assert watch.problems == []
    context.close()


ROWS_VIEW = {
    "version": 2,
    "source": "test reply",
    "rows": [
        {"id": "information_cutoff", "kind": "fact", "label": "Information cutoff",
         "text": "Nothing released after the cutoff is used.", "sources": [], "assumption_ids": []},
        {"id": "projected_years", "kind": "fact", "label": "Projected years and gap",
         "text": "2027-2031; 2026 is the gap year.", "sources": []},
    ],
}  # fmt: skip


def test_baseline_card_rows_print_no_stray_zero(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")

    def with_rows(route):
        reply = route.fetch()
        body = reply.json()
        body["baseline_card"] = {"source": "test reply", "view": ROWS_VIEW}
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/v1/states/TL/summary*", with_rows)
    # The first load's own requests (summary, map) may still be in flight; a reload would
    # cut them off and Watch would list them as failed.
    watch.quiet()
    page.reload()
    wait_results(page)
    card = shell.lead_details(page).get_by_test_id("baseline-card")
    expect(card).to_be_visible(timeout=60000)
    card.locator("summary").first.click()
    for row in ROWS_VIEW["rows"]:
        dd = card.locator(f'[data-row="{row["id"]}"] .bc-text')
        expect(dd).to_have_text(row["text"])
    assert watch.problems == []
    context.close()


def test_compact_export_menu_is_aligned_by_css(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    # The header's menus: "Compare with other reforms", then Share and export (checked here).
    menus = page.locator('[data-zone="right"] .menu > button')
    expect(menus).to_have_count(2)
    expect(menus.nth(0)).to_have_attribute("data-testid", "compare-button")
    button = menus.nth(1)
    expect(button).to_have_attribute("data-testid", "share-menu-button")
    button.click()
    panel = page.get_by_test_id("share-menu")
    expect(panel).to_be_visible()
    assert panel.get_attribute("style") in (None, "")
    expect(panel).to_have_class("menu-panel is-compact ")
    # Measure after the opening pop (scale 0.97 from the centre moves the left edge ~4 px).
    settle(page)
    b = button.bounding_box()
    p = panel.bounding_box()
    # The menu button is the last in the header row, so the menu lines up with its right edge.
    assert abs((p["x"] + p["width"]) - (b["x"] + b["width"])) <= 1, (p, b)
    assert p["x"] + p["width"] <= DESKTOP["width"]
    page.keyboard.press("Escape")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- static


def test_static_state_says_what_it_holds_and_greys_unsaved_mixes(browser, static_url):
    context, page, watch = open_route(browser, static_url, "state", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    # The reason is the greyed switches' tooltip and description, not a line in the panel.
    why = "Not on this site: this mix of reforms runs only in the local app."
    expect(page.get_by_test_id("static-mixes")).to_have_text(why)
    expect(page.get_by_test_id("static-mixes")).to_have_class(re.compile(r"\bvisually-hidden\b"))
    shell.open_controls(page)
    left = page.locator('[data-zone="left"]')
    fees = left.locator('.switch[data-reform="fees"]')
    expect(left.locator('[data-unsaved="true"] .switch[data-reform="fees"]')).to_have_count(
        1, timeout=15000
    )
    # The benchmark switches' reason lines (an extra scenario's switch says the same words).
    bench = ", ".join(
        f'.switch[data-reform="{r}"] .switch-why'
        for r in ("adu", "missing_middle", "tod", "parking", "fees")
    )
    # Greyed from the start, before any focus; its reason is its tooltip (described by it).
    expect(left.locator(bench)).to_have_count(0)
    expect(fees).to_have_attribute("aria-disabled", "true")
    expect(fees).to_have_attribute("title", why)
    assert "static-mixes-why" in (fees.get_attribute("aria-describedby") or "").split()
    fees.focus()
    expect(fees).to_have_attribute("aria-disabled", "true")
    adu = left.locator('.switch[data-reform="adu"]')
    expect(adu).not_to_have_attribute("aria-disabled", "true")
    shot(page, "static-state-greys-unsaved")
    # A greyed switch does nothing; the one that is on goes back to the baseline.
    # (force: Playwright will not click an aria-disabled control; the press must be a no-op.)
    fees.click(force=True)
    expect(fees).to_have_attribute("aria-pressed", "false")
    adu.click()
    expect(adu).to_have_attribute("aria-pressed", "false")
    expect(fees).not_to_have_attribute("aria-disabled", "true")
    no_sideways_scroll(page, DESKTOP["width"])
    assert watch.problems == []
    context.close()
    context, page, _watch = open_route(browser, static_url, "state", PHONE, query="v=1&s=TL&r=adu")
    wait_results(page)
    no_sideways_scroll(page, PHONE["width"])
    context.close()


def test_static_unsaved_mix_link_says_so_once(browser, static_url):
    """A shared link to an unsaved mix: the key and the panel say it once.

    The key does not say "no reform on" (two are on), and no dead Hearing brief repeats the
    status line's reason.
    """
    context, page, watch = open_route(
        browser, static_url, "state", DESKTOP, query="v=1&s=TL&r=adu,fees"
    )
    right = page.locator('[data-zone="right"]')
    expect(right.locator(".status-line.is-local").first).to_contain_text(
        "Runs in the local app only", timeout=15000
    )
    expect(right.locator(".lead-number")).to_have_count(0)
    expect(page.get_by_test_id("hearing-brief")).to_have_count(0)
    gaps = page.locator(".map-legend").get_by_test_id("key-gap")
    expect(gaps.filter(has_text="no map for this mix here")).to_have_count(1)
    expect(gaps.filter(has_text="no reform on")).to_have_count(0)
    # Back to one saved reform: the usual key and the brief return.
    page.goto(f"{static_url}#/state?v=1&s=TL&r=adu")
    wait_results(page)
    expect(page.get_by_test_id("hearing-brief")).to_have_attribute(
        "href", re.compile(r"adu\.hearing\.html$")
    )
    expect(gaps.filter(has_text="no map for this mix here")).to_have_count(0)
    assert watch.problems == []
    context.close()
