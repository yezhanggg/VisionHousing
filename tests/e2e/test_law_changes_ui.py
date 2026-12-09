"""End-to-end: "What this law changes" on the Reform screen (Testland).

- the map mode switch: "What this law changes" turns the legend into the four answers, with
  the statewide share of each, exactly the API's text (GET /states/TL/law-changes?r=adu);
- the value switch: legal additional capacity and additional units authorized, both the
  server's text;
- clicking a county on the map opens its card (answer, proposal, effective date,
  denominator, observed or fallback share, model stage), the API's values;
- the table twin lists every county with the same answer and shares, and a county name in it
  opens the same card; keyboard only;
- "Read next" asks for the bounding runs and shows the reply (Testland has no law table:
  its note);
- the static site without the exported file says it needs the local app.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, SHOTS, api, open_route, wait_results

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
ORDER = ["already_allowed", "changed_condition", "newly_allowed", "unresolved"]


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / f"u13-{name}.png"))


def changes(base: str) -> dict:
    return api(base, "states/TL/law-changes?r=adu")["changes"]


def turn_on(page) -> None:
    colour = page.get_by_test_id("map-colour")
    expect(colour).not_to_have_value("law")
    colour.select_option("law")
    expect(colour).to_have_value("law")
    expect(page.get_by_test_id("law-key")).to_be_visible(timeout=60000)


def test_mode_switch_key_and_values(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    d = changes(base_url)
    key = page.get_by_test_id("law-key")
    for cid in ORDER:
        row = key.locator(f".law-key-row[data-answer={cid}]")
        word = next(c["word"] for c in d["classes"] if c["id"] == cid)
        expect(row).to_contain_text(word)
        expect(row.locator(".law-key-share")).to_have_text(
            d["statewide"]["classes"][cid]["share"]["shown"]
        )
    units = d["statewide"]["units"]["shown"]
    total = page.get_by_test_id("law-total")
    expect(total).to_contain_text(f"{units['p10']} to {units['p90']}")
    key.get_by_role("button", name="Legal capacity").click()
    expect(total).to_contain_text(d["statewide"]["capacity"]["text"])
    shot(page, "key-capacity")
    key.get_by_role("button", name="Units authorized").click()
    expect(total).to_contain_text(units["p10"])
    # Off again (back to Homes added): the usual key comes back.
    page.get_by_test_id("map-colour").select_option("homes")
    expect(page.get_by_test_id("law-key")).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_map_click_opens_the_card(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    d = changes(base_url)
    page.wait_for_timeout(1200)  # the camera settles on the state
    # Find a point over a county in the free map area (the hover card lights up), then click.
    left = page.locator("[data-zone=left]").bounding_box()
    right = page.locator("[data-zone=right]").bounding_box()
    x0, x1 = left["x"] + left["width"] + 20, right["x"] - 20
    hover = page.locator(".map-hover")
    spot = None
    for fy in (0.5, 0.4, 0.6, 0.3, 0.7):
        for fx in (0.5, 0.4, 0.6, 0.3, 0.7):
            x, y = x0 + fx * (x1 - x0), DESKTOP["height"] * fy
            page.mouse.move(x, y)
            page.wait_for_timeout(150)
            if "is-on" in (hover.get_attribute("class") or ""):
                spot = (x, y)
                break
        if spot:
            break
    assert spot, "no county under the pointer in the free map area"
    page.mouse.click(*spot)
    card = page.get_by_test_id("law-card")
    expect(card).to_be_visible(timeout=30000)
    fips = card.get_attribute("data-fips")
    c = next(c for c in d["counties"] if c["fips"] == fips)
    expect(card.locator("#law-card-title")).to_have_text(c["name"])
    word = next(k["word"] for k in d["classes"] if k["id"] == c["answer"])
    expect(card.locator(".law-answer")).to_contain_text(word)
    expect(card).to_contain_text(d["provision"]["effective_text"])
    unit = c["denominator"]["unit"]
    expect(card).to_contain_text(c["denominator"]["shown"].removesuffix(f" {unit}"))
    expect(card).to_contain_text(c["observed"]["text"])
    for cid in ORDER:
        r = card.locator(f".law-shares tr[data-answer={cid}]")
        expect(r.locator("td.num")).to_have_text(c["classes"][cid]["share"]["shown"])
        expect(r.locator(".law-stage")).to_have_text(c["stage"][cid])
    shot(page, "card")
    page.keyboard.press("Escape")
    expect(card).to_have_count(0)
    assert watch.problems == []
    context.close()


def test_table_twin_by_keyboard(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    d = changes(base_url)
    page.get_by_role("button", name="All counties (table)").click()
    table = page.get_by_test_id("law-table")
    expect(table).to_be_visible(timeout=30000)
    rows = table.locator("tbody tr")
    expect(rows).to_have_count(len(d["counties"]))
    for c in d["counties"]:
        row = table.locator(f"tbody tr[data-fips='{c['fips']}']")
        word = next(k["word"] for k in d["classes"] if k["id"] == c["answer"])
        expect(row.locator(".class-chip")).to_have_text(word)
        cells = row.locator("td.num")
        for i, cid in enumerate(ORDER):
            expect(cells.nth(i)).to_have_text(c["classes"][cid]["share"]["shown"])
    shot(page, "table")
    first = d["counties"][0]
    link = table.get_by_role("button", name=first["name"])
    link.focus()
    page.keyboard.press("Enter")
    card = page.get_by_test_id("law-card")
    expect(card).to_be_visible()
    expect(card.locator("#law-card-title")).to_have_text(first["name"])
    assert watch.problems == []
    context.close()


def test_read_next_list(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    box = page.get_by_test_id("read-next")
    box.get_by_test_id("read-next-run").click()
    rn = api(base_url, "states/TL/law-changes/read-next?r=adu")["read_next"]
    expect(box).to_contain_text(rn["note"], timeout=60000)
    shot(page, "read-next")
    assert watch.problems == []
    context.close()


def test_static_needs_local_app(browser, static_url):
    context, page, _watch = open_route(
        browser, static_url, "reform", DESKTOP, query="v=1&s=TL&r=adu"
    )
    expect(page.get_by_test_id("law-mode")).to_be_enabled(timeout=30000)
    page.get_by_test_id("map-colour").select_option("law")
    expect(page.get_by_test_id("law-key")).to_contain_text(
        "Runs in the local app only", timeout=30000
    )
    context.close()


def test_state_law_answers_and_shading(browser, base_url):
    """A state statute answers the question: the key names it and shades by share answered.

    Vermont's § 4412(1)(E) is read on Testland's lots; drawn shares show their range.
    """
    import json

    from visionhousing.api import law_changes as lc
    from visionhousing.api.comparison_cache import _clean
    from visionhousing.engine.context import load_context

    d = lc.build_payload(load_context("TL"), "adu", {}, None, law_state="VT")
    body = json.dumps(_clean({"changes": d}))
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    page.route(
        "**/api/v1/states/TL/law-changes?r=adu",
        lambda route: route.fulfill(status=200, content_type="application/json", body=body),
    )
    wait_results(page)
    turn_on(page)
    key = page.get_by_test_id("law-key")
    law = key.get_by_test_id("law-state-law")
    expect(law).to_contain_text(d["state_law"]["citation"])
    expect(law).to_contain_text(d["statewide"]["state_law_share"]["shown"])
    bins = key.get_by_test_id("law-resolved-key")
    expect(bins).to_contain_text(d["statewide"]["resolved_share"]["shown"])
    top = sum(1 for c in d["counties"] if c["resolved"]["class"] == "resolved_4")
    expect(bins.locator("li[data-bin=resolved_4] .law-key-share")).to_have_text(f"{top} counties")
    share = d["statewide"]["classes"]["already_allowed"]["share"]
    expect(key.locator(".law-key-row[data-answer=already_allowed] .law-key-share")).to_have_text(
        f"{share['shown']} ({share['range']['p10']} to {share['range']['p90']})"
    )
    expect(key.locator(".law-key-row[data-answer=unresolved] .law-key-share")).to_have_text(
        d["statewide"]["classes"]["unresolved"]["share"]["shown"]
    )
    page.get_by_role("button", name="All counties (table)").click()
    first = d["counties"][0]
    page.get_by_test_id("law-table").get_by_role("button", name=first["name"]).click()
    card = page.get_by_test_id("law-card")
    expect(card).to_contain_text(first["observed"]["text"])
    expect(card).to_contain_text(first["engine"]["text"])
    expect(card).to_contain_text(d["provision"]["current_law"][0]["citation"])
    shot(page, "state-law")
    assert watch.problems == []
    context.close()


# ------------------------------------------------------------------ "This rule changed here"


def _open_county_card(page, name: str):
    page.get_by_role("button", name="All counties (table)").click()
    page.get_by_test_id("law-table").get_by_role("button", name=name).click()
    card = page.get_by_test_id("law-card")
    expect(card).to_be_visible(timeout=30000)
    return card


def _fill(form, *, name: str | None = None) -> None:
    if name is not None:
        form.get_by_test_id("rule-changed-name").fill(name)
    form.get_by_test_id("rule-changed-citation").fill("Zoning Ordinance § 402.3")
    form.get_by_test_id("rule-changed-date").fill("2026-03-01")
    form.get_by_test_id("rule-changed-answer").select_option("by_right")
    form.get_by_test_id("rule-changed-adu_detached").select_option("1")
    form.get_by_test_id("rule-changed-adu_owner_occupancy").select_option("0")
    form.get_by_test_id("rule-changed-quote").fill("One ADU is permitted by right on any lot.")


def test_rule_changed_form_writes_a_draft(browser, base_url):
    """Testland has no municipal table: the server writes the draft and says no what-if ran."""
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    turn_on(page)
    d = changes(base_url)
    first = d["counties"][0]
    card = _open_county_card(page, first["name"])
    card.locator(".rule-changed-open").get_by_test_id("rule-changed").click()
    form = card.get_by_test_id("rule-changed-form")
    expect(form.get_by_test_id("rule-changed-note")).to_contain_text("no municipal law table")
    _fill(form, name="Harbor city")
    form.get_by_test_id("rule-changed-submit").click()
    reply = form.get_by_test_id("rule-changed-reply")
    expect(reply).to_contain_text("proposed — not verified", timeout=60000)
    expect(reply).to_contain_text("the benchmark is unchanged")
    expect(reply).to_contain_text("no municipal law table")
    link = reply.get_by_test_id("rule-changed-draft")
    expect(link).to_have_attribute("download", "correction_TL_harborcity_adu.yaml")
    with page.expect_download() as dl:
        link.click()
    saved = Path(dl.value.path()).read_text(encoding="utf-8")
    assert "status: proposed — not verified" in saved and "§ 402.3" in saved
    shot(page, "rule-changed-draft")
    assert watch.problems == []
    context.close()


def test_rule_changed_shows_the_what_if(browser, base_url):
    """With municipal rows (the unit tests' Testland rules), the reply is the server's what-if."""
    import json

    from tests.test_law_changes import AS_OF, HOOKS, RULES, TABLES, replace_law

    from visionhousing.api import law_changes as lc
    from visionhousing.api.comparison_cache import _clean
    from visionhousing.engine.context import load_context

    ctx = replace_law(load_context("TL"), RULES)
    d = lc.build_payload(ctx, "adu", TABLES, None, hooks=HOOKS, as_of=AS_OF)
    form = lc.correction_form(ctx, "adu", TABLES, county="99001")
    harbor = next(c for c in d["counties"] if c["fips"] == "99001")
    posted: list[dict] = []

    def answer(route):
        if route.request.method == "POST":
            body = json.loads(route.request.post_data or "{}")
            posted.append(body)
            out = lc.correction(
                ctx, "adu", TABLES, body, lc.default_run_fn(0, 200), hooks=HOOKS, as_of=AS_OF
            )
            reply = {"correction": out}
            posted.append(out)
        else:
            reply = {"form": form}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(_clean(reply)))

    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    page.route(
        "**/api/v1/states/TL/law-changes?r=adu",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(_clean({"changes": d}))
        ),
    )
    page.route("**/api/v1/states/TL/law-changes/correction?r=adu*", answer)
    wait_results(page)
    turn_on(page)
    card = _open_county_card(page, harbor["name"])
    card.locator(".law-munis summary").click()
    card.get_by_role("button", name="This rule changed in Sand township").click()
    box = card.get_by_test_id("rule-changed-form")
    expect(box.get_by_test_id("rule-changed-muni")).to_have_value("9900100600")
    _fill(box)
    box.get_by_test_id("rule-changed-submit").click()
    effect = box.get_by_test_id("rule-changed-effect")
    expect(effect).to_be_visible(timeout=60000)
    assert posted[0]["geoid"] == "9900100600" and posted[0]["effective_date"] == "2026-03-01"
    w = posted[1]["what_if"]
    expect(effect).to_have_text(w["text"])
    reply = box.get_by_test_id("rule-changed-reply")
    expect(reply).to_contain_text(w["county_coverage"]["after"]["shown"])
    expect(reply).to_contain_text(posted[1]["proposed"]["after"]["rule_text"])
    shot(page, "rule-changed-what-if")
    assert watch.problems == []
    context.close()


def test_rule_changed_on_the_static_site_needs_the_local_app(browser, static_url):
    import json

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
    expect(page.get_by_test_id("law-mode")).to_be_enabled(timeout=30000)
    turn_on(page)
    card = _open_county_card(page, d["counties"][0]["name"])
    opener = card.locator(".rule-changed-open")
    opener.get_by_test_id("rule-changed").click()
    expect(opener.get_by_test_id("rule-changed-static")).to_contain_text(
        "Runs in the local app only"
    )
    expect(card.get_by_test_id("rule-changed-form")).to_have_count(0)
    context.close()
