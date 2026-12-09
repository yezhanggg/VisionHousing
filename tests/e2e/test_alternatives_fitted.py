"""Browser checks for take-up fitted to real places, and the state picker's thin-data tag.

On Testland, in a headless browser, live (the back end) unless named static:

- the ADU Alternatives sheet lists the fitted row first with the server's tag "upper reference,
  fitted to California"; every other built row says "team judgement"; the fitted kind's note is
  printed once, just above the table; the table's "widest swing" says it is among the
  team-judgement rows and never names the fitted row; the numbers in the fitted row are the
  server's text; on a phone the table fits its region (no hidden sideways scroll);
- the Method & data card "Take-up: judgement beside the record" prints the server's rows (what
  was measured, what was bounded, the result), the reasons and the outcome line, word for word,
  with the ADU block tagged; the home page's Validation part shows the same card; the static
  site shows it from the exported validation file;
- at 360, 390 and 1440 pixels nothing scrolls sideways; with reduced motion nothing in the
  card or the sheet animates; no console error; "forecast" never appears;
- the State screen's picker tags a state the server flags ``thin`` with "thin data" (the states
  reply is the server's own function on a packs folder with PA and the three new states), and
  under the picker one visible line says what the tag means when the picked state is thin.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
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
    settle,
    static_file,
)

from visionhousing.api import service

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
NARROW = {"width": 360, "height": 740}
FIT = "upper reference, fitted to California"
JUDGEMENT = "team judgement"


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(250)
    page.screenshot(path=str(OUT / f"w6_bui-{name}.png"), full_page=False)


def open_sheet(page):
    shell.open_variants(page)
    button = page.get_by_test_id("alternatives-button")
    expect(button).to_be_visible(timeout=30000)
    button.click()
    expect(page.get_by_test_id("alt-table")).to_be_visible(timeout=240000)
    return page.locator("dialog.alt-sheet")


def still(page, selector: str) -> int:
    """Running animations inside ``selector`` (0 when reduced motion is on)."""
    return page.evaluate(
        """(s) => [...document.querySelectorAll(s)]
             .flatMap((el) => el.getAnimations({ subtree: true }))
             .filter((a) => a.playState === "running").length""",
        selector,
    )


# ---------------------------------------------------------------- alternatives sheet


def test_fitted_row_is_first_tagged_and_never_the_widest(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    sheet = open_sheet(page)
    reply = api(base_url, "states/TL/alternatives?r=adu")
    built = [r for r in reply["rows"] if r["status"] == "built"]
    first = reply["rows"][0]
    assert first["basis"] == "fitted" and first["basis_text"] == FIT
    assert all(r["basis_text"] == JUDGEMENT for r in reply["rows"][1:])
    rows = sheet.locator("tbody tr.alt-row")
    expect(rows).to_have_count(len(reply["rows"]))
    top = rows.first
    expect(top).to_have_attribute("data-id", first["id"])
    expect(top.get_by_test_id("alt-basis")).to_have_text(FIT)
    expect(top.get_by_test_id("alt-basis")).to_have_attribute("data-basis", "fitted")
    expect(top.get_by_test_id("alt-basis")).to_have_attribute("title", first["basis_note"])
    expect(top.locator(".alt-title")).to_have_text(first["title"])
    assert "upper reference" in first["title"]
    expect(top.locator("td.alt-num strong").first).to_have_text(first["added"]["mid"])
    expect(top.locator("td.alt-num strong").nth(1)).to_have_text(first["diff"]["mid"])
    for i in range(1, len(reply["rows"])):
        expect(rows.nth(i).get_by_test_id("alt-basis")).to_have_text(JUDGEMENT)
    expect(sheet.get_by_test_id("alt-basis-note")).to_have_count(1)
    expect(sheet.get_by_test_id("alt-basis-note")).to_contain_text(first["basis_note"])
    # the note sits just above the table, not thousands of pixels under the fitted row
    note_box = sheet.get_by_test_id("alt-basis-note").bounding_box()
    table_box = sheet.get_by_test_id("alt-table").bounding_box()
    assert note_box["y"] + note_box["height"] <= table_box["y"] + 1
    caption = sheet.locator("caption.alt-caption").inner_text()
    assert reply["summary"]["widest_text"] in caption
    assert "among the team-judgement rows" in caption
    assert first["title"] not in caption
    if len(built) > 1:
        assert reply["summary"]["widest_text"], "a judgement row names the widest swing"
    assert "forecast" not in sheet.inner_text().lower()
    no_sideways_scroll(page, DESKTOP["width"])
    shot(page, "alternatives-fitted-desktop")
    assert watch.problems == []
    context.close()


def test_alternatives_sheet_fits_a_phone_with_reduced_motion(browser, base_url):
    for vp in (NARROW, PHONE):
        context, page, watch = open_route(
            browser, base_url, "reform", vp, query="v=1&s=TL&r=adu", reduced_motion="reduce"
        )
        sheet = open_sheet(page)
        tag = sheet.locator("tbody tr.alt-row").first.get_by_test_id("alt-basis")
        expect(tag).to_have_text(FIT)
        no_sideways_scroll(page, vp["width"])
        # the table fits its scroll region: nothing is cut on the right
        fits = page.evaluate(
            """() => { const r = document.querySelector('.alt-scroll');
                       return r.scrollWidth <= r.clientWidth + 1; }"""
        )
        assert fits, vp
        assert still(page, "dialog.alt-sheet") == 0
        shot(page, f"alternatives-fitted-{vp['width']}")
        assert watch.problems == []
        context.close()


# ---------------------------------------------------------------- the Method card


def check_card(page, card: dict) -> None:
    box = page.locator("#takeup")
    expect(box).to_be_visible(timeout=60000)
    expect(box.locator(".card-title")).to_have_text(card["title"])
    expect(box.locator(".card-sub")).to_have_text(card["lead"])
    blocks = box.locator(".tu-row")
    expect(blocks).to_have_count(len(card["rows"]))
    for i, r in enumerate(card["rows"]):
        b = blocks.nth(i)
        expect(b).to_have_attribute("data-row", r["id"])
        dts = b.locator("dt")
        expect(dts).to_have_text(
            [card["columns"]["measured"], card["columns"]["bounded"], card["columns"]["result"]]
        )
        dds = b.locator("dd")
        expect(dds.nth(0)).to_have_text(r["measured"])
        expect(dds.nth(1)).to_have_text(r["bounded"])
        expect(dds.nth(2)).to_have_text(f"{r['result']}{r['use']}")
        expect(b.get_by_test_id("tu-tag")).to_have_count(1 if r["fitted"] else 0)
        if r["fitted"]:
            expect(b.get_by_test_id("tu-tag")).to_have_text(FIT)
    expect(box.get_by_test_id("tu-reasons").locator("li")).to_have_text(card["reasons"])
    expect(box.get_by_test_id("tu-outcome")).to_have_text(card["outcome"])
    for p in card["prereg"]:
        expect(box.get_by_test_id("tu-foot")).to_contain_text(p["sha12"])
    text = box.inner_text().lower()
    assert "forecast" not in text and "predict" not in text


def test_method_card_prints_the_servers_rows(browser, base_url):
    card = api(base_url, "validation?state=TL")["takeup_fit"]
    assert [r["id"] for r in card["rows"]] == ["adu", "mm"]
    for vp, name in ((DESKTOP, "desktop"), (NARROW, "360"), (PHONE, "390")):
        context, page, watch = open_route(browser, base_url, "method", vp, query="v=1&s=TL")
        check_card(page, card)
        page.locator("#takeup").scroll_into_view_if_needed()
        no_sideways_scroll(page, vp["width"])
        shot(page, f"takeup-card-{name}")
        assert watch.problems == []
        context.close()


def test_method_card_on_the_methods_screen_and_still_with_reduced_motion(browser, base_url):
    card = api(base_url, "validation?state=TL")["takeup_fit"]
    for vp in (DESKTOP, NARROW):
        context = browser.new_context(viewport=vp, reduced_motion="reduce")
        page = context.new_page()
        watch = shell.Watch(page, base_url)
        # The card left the home page with Method & data: it is on the Methods & GitHub screen.
        page.goto(f"{base_url}#/method?v=1&s=TL")
        page.get_by_role("button", name="Take-up beside the record").click()
        check_card(page, card)
        settle(page, 1500)
        assert still(page, "#takeup") == 0
        no_sideways_scroll(page, vp["width"])
        page.locator("#takeup").scroll_into_view_if_needed()
        shot(page, f"takeup-card-home-{vp['width']}")
        assert watch.problems == []
        context.close()


def test_static_method_card_reads_the_exported_file(browser, static_url):
    card = static_file(static_url, "TL/validation.json")["takeup_fit"]
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = shell.Watch(page, static_url)
    page.goto(f"{static_url}#/method?v=1&s=TL")
    check_card(page, card)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- state picker


def test_state_picker_tags_thin_states(browser, base_url, tmp_path, monkeypatch):
    # Every shipped state now has a hold-out count, so three states are made thin here by
    # hiding their count from the server's own rule (no entry = thin).
    from visionhousing.baseline import reliability as rel

    real = rel.reliability_for
    hidden = {"OH", "NC", "MI"}
    monkeypatch.setattr(
        rel, "reliability_for",
        lambda code, path=None: None if str(code).upper() in hidden else real(code, path),
    )  # fmt: skip
    for code in ("PA", "OH", "NC", "MI"):
        d = tmp_path / code
        d.mkdir()
        (d / "tracts.csv").write_text("geoid,county\n")
        (d / "pack_manifest.json").write_text(json.dumps({"pack_hash": f"h-{code}"}))
    states = service.available_states(tmp_path)
    thin = {s["code"] for s in states if s.get("thin")}
    assert thin == {"OH", "NC", "MI"}
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = shell.Watch(page, base_url)
    # The states reply is the server's own function on the packs folder above.
    page.route(
        "**/api/v1/states",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps({"states": states})
        ),
    )
    page.goto(f"{base_url}#/state?v=1&s=TL")
    shell.wait_results(page)
    # The state chooser (ui/state-chooser.js): one list row per listed state, with its tag.
    picker = page.get_by_test_id("state-chooser")
    expect(picker.locator(".sc-row")).to_have_count(len(states))
    for s in states:
        tags = picker.locator(f'.sc-row[data-code="{s["code"]}"] .sc-row-tag').all_inner_texts()
        assert (tags == ["thin data"]) is (s["code"] in thin), (s, tags)
    expect(picker.locator('.sc-row[data-code="TL"]')).to_have_attribute("aria-selected", "true")
    expect(page.get_by_test_id("thin-note")).to_have_count(0)  # Testland is not thin
    shot(page, "state-picker-thin")
    assert watch.problems == []
    context.close()


def test_picker_says_what_thin_data_means(browser, base_url):
    """With the shown state flagged thin, one visible line under the picker gives the meaning."""
    served = api(base_url, "states")["states"]
    states = [dict(s, thin=True) if s["code"] == "TL" else s for s in served]
    context = browser.new_context(viewport=PHONE)
    page = context.new_page()
    watch = shell.Watch(page, base_url)
    page.route(
        "**/api/v1/states",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps({"states": states})
        ),
    )
    page.goto(f"{base_url}#/state?v=1&s=TL")
    shell.wait_results(page)
    # On a phone the sheet opens on the results; the picker is under "Change".
    shell.open_controls(page)
    note = page.get_by_test_id("thin-note")
    expect(note).to_be_visible()
    expect(note).to_contain_text("hold-out study")
    expect(note).not_to_contain_text("not been back-tested")
    no_sideways_scroll(page, PHONE["width"])
    assert watch.problems == []
    context.close()
