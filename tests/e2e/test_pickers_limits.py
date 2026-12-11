"""End-to-end: the Over time pickers and the short "What the model cannot tell you".

In a real browser (Chromium through Playwright, headless, Testland) it checks:

- "Show" under 3 Map (while Over time is on) is one segmented choice: the four models are the
  rows of one rounded group, in order, the row on is marked and carries its picker inside it
  (With a reform and Added by a reform: the reform; Model A vs Model B: both), and no other
  row holds a picker; a press on a row picks it and the picker moves with it;
- a reform picker is the same list box as "Colour by" (web/js/ui/list-box.js): a button that
  names the reform (its swatch, its name, a chevron; ``aria-haspopup="listbox"``,
  ``aria-expanded``, ``aria-controls``, named "Reform <name>"), and a list with one row per
  reform of the export's index, each with its swatch (the projection classes' own tokens),
  the index's name and the reform's own short line, a check on the one in force; the arrows,
  Home, End, a letter, Enter, Space, Escape and Tab work as on "Colour by", and the focus goes
  back to the button;
- in difference mode Model A's rows carry the warm difference tokens and Model B's the cool
  ones; Model B's row for Model A is greyed ("shown as Model A"), cannot be picked and is
  skipped by the keys; a reform the pairs file has no pair for is greyed with its reason;
- on a 390 px phone the Show rows and the list's rows are 44 px or taller, the list stays on
  the screen and nothing scrolls sideways;
- "What the model cannot tell you" on Why is short by default: its first three limits as
  one-line bullets (each the limit's own first sentence, or the words before its colon when
  that sentence is long), "N more limits", and "Show all limits (N)", which opens every limit
  in full in place by keyboard (``aria-expanded``, ``aria-controls``, the focus stays on the
  button, "Show fewer" folds it again); the full list is the engine's words, in its order;
- a profile section's limits (Place's "More detail") are the same, two bullets, each a
  sentence of the section's own text.

Screenshots (desktop and phone, picker open; limits folded and open) go to a git-ignored local
folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import test_projection_map as proj
import test_shell as shell
from colour_picker import expect_list_value, list_of, list_option, list_options, pick_from
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, open_controls, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
ROOT = Path(__file__).resolve().parents[2]
SHOW_WORDS = ["Today's pace", "With a reform", "Added by a reform", "Model A vs Model B"]
SHOWS = ["baseline", "reform", "added", "diff"]
# The legend's own tokens for what a pick draws (web/js/ui/projection.js PROJ_SEQ, DIFF_COLOURS).
ONE = ["--seq-2", "--seq-3", "--seq-5", "--seq-6"]
TONE_A = ["--div-4", "--div-5"]
TONE_B = ["--div-2", "--div-1"]


def shot(page, name: str, clip: str = "") -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(350)
    if clip:
        box = page.locator(clip).first.bounding_box()
        vw = page.viewport_size
        x, y = max(0, box["x"] - 8), max(0, box["y"] - 8)
        page.screenshot(
            path=str(OUT / f"pickers-limits-{name}.png"),
            clip={
                "x": x,
                "y": y,
                "width": min(vw["width"] - x, box["width"] + 16),
                "height": min(vw["height"] - y, box["height"] + 16),
            },
        )
    else:
        page.screenshot(path=str(OUT / f"pickers-limits-{name}.png"))


def hints() -> dict[str, str]:
    """Each reform's short line (web/js/content/reforms.js `hint`), read from the file."""
    text = (ROOT / "web" / "js" / "content" / "reforms.js").read_text()
    out = {}
    for block in re.findall(r"\{[^{}]*?\bid: \"[^\"]+\"[^{}]*?\}", text):
        rid = re.search(r"\bid: \"([^\"]+)\"", block).group(1)
        hint = re.search(r"\bhint: \"([^\"]+)\"", block)
        if hint:
            out[rid] = hint.group(1)
    return out


def split_first(text: str) -> tuple[str, str]:
    """The first sentence and the rest (web/js/ui/preview.js splitFirst)."""
    t = str(text or "").strip()
    m = re.search(r"[.!?](?=\s+[A-Z(“\"])", t)
    if not m:
        return t, ""
    return t[: m.start() + 1], t[m.start() + 1 :].strip()


def short_limit(text: str) -> str:
    """A limit's one-line form (web/js/ui/limits.js shortLimit)."""
    first, _ = split_first(text)
    if len(first) <= 90:
        return first
    at = first.find(": ")
    return first[:at] if 12 <= at <= 72 else first


def sentences(text: str) -> list[str]:
    """A paragraph as its sentences (web/js/ui/limits.js sentencesOf)."""
    out, rest = [], str(text or "").strip()
    while rest:
        first, rest = split_first(rest)
        out.append(first)
    return out


def swatch_tokens(row) -> list[str]:
    return row.locator(".mc-swatch > span").evaluate_all(
        "(els) => els.map((e) => (e.getAttribute('style').match(/var\\((--[\\w-]+)\\)/) || [])[1])"
    )


def turn_on(page) -> None:
    page.locator(".map-section").get_by_test_id("layer-years").check()
    expect(page.get_by_test_id("layer-years")).to_be_checked()
    expect(page.get_by_test_id("proj-chooser")).to_be_visible(timeout=30000)
    expect(page.get_by_test_id("proj-a")).to_be_visible(timeout=30000)


def active_is(page, testid: str, value: str) -> None:
    box = list_of(page, testid)
    expect(box).to_have_attribute(
        "aria-activedescendant", list_option(page, testid, value).get_attribute("id")
    )


# --------------------------------------------------------------------------- the pickers


def test_show_is_one_segmented_choice_with_the_picker_on_its_row(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=proj.QUERY)
    proj.serve_fixture(context)
    wait_results(page)
    turn_on(page)
    show = page.get_by_test_id("proj-show")
    group = show.locator(".proj-seg")
    expect(group).to_have_count(1)
    rows = group.locator(".proj-seg-row")
    expect(rows.locator(".proj-seg-name")).to_have_text(SHOW_WORDS)
    expect(rows).to_have_count(4)
    # One rounded box, the rows stacked in it edge to edge.
    look = group.evaluate(
        "(el) => ({ border: getComputedStyle(el).borderTopWidth,"
        " radius: parseFloat(getComputedStyle(el).borderTopLeftRadius),"
        " rows: [...el.children].map((r) => r.getBoundingClientRect().width),"
        " width: el.clientWidth })"
    )
    assert look["border"] == "1px" and look["radius"] >= 6, look
    assert all(abs(w - look["width"]) <= 1 for w in look["rows"]), look
    # The scenario's reform, "With a reform": that row is on and holds the one picker.
    expect(page.get_by_test_id("proj-show-reform")).to_be_checked()
    on = group.locator(".proj-seg-row.is-on")
    expect(on).to_have_count(1)
    expect(on).to_have_attribute("data-value", "reform")
    expect(show.get_by_test_id("proj-pick")).to_have_count(1)
    expect(on.get_by_test_id("proj-a")).to_be_visible()
    expect_list_value(page, "proj-a", "adu")
    # The picker sits inside its row, under the row's name.
    name_box = on.locator(".proj-seg-name").bounding_box()
    pick_box = page.get_by_test_id("proj-a").bounding_box()
    row_box = on.bounding_box()
    assert pick_box["y"] >= name_box["y"] + name_box["height"] - 1, (pick_box, name_box)
    assert row_box["x"] <= pick_box["x"], (row_box, pick_box)
    assert pick_box["x"] + pick_box["width"] <= row_box["x"] + row_box["width"], (row_box, pick_box)
    assert pick_box["y"] + pick_box["height"] <= row_box["y"] + row_box["height"]
    # A press anywhere on a row picks it; the picker moves with it.
    rows.nth(2).locator(".proj-seg-choice").click()
    expect(page.get_by_test_id("proj-show-added")).to_be_checked()
    expect(group.locator(".proj-seg-row.is-on")).to_have_attribute("data-value", "added")
    expect(group.locator(".proj-seg-row.is-on").get_by_test_id("proj-a")).to_be_visible()
    expect(show.get_by_test_id("proj-pick")).to_have_count(1)
    expect_list_value(page, "proj-a", "adu")
    # Today's pace has no picker.
    rows.nth(0).click()
    expect(page.get_by_test_id("proj-show-baseline")).to_be_checked()
    expect(show.get_by_test_id("proj-pick")).to_have_count(0)
    expect(page.get_by_test_id("proj-a")).to_have_count(0)
    # The arrows move along the rows (radio buttons): Down from Today's pace is "With a reform".
    page.get_by_test_id("proj-show-baseline").focus()
    page.keyboard.press("ArrowDown")
    expect(page.get_by_test_id("proj-show-reform")).to_be_checked()
    expect(page.get_by_test_id("proj-show-reform")).to_be_focused()
    # Model A vs Model B: both pickers, in that row, A over B.
    page.get_by_test_id("proj-show-diff").check()
    on = group.locator(".proj-seg-row.is-on")
    expect(on).to_have_attribute("data-value", "diff")
    expect(on.get_by_test_id("proj-a")).to_be_visible()
    expect(on.get_by_test_id("proj-b")).to_be_visible()
    expect(on.locator(".proj-pair-tag")).to_have_text(["A", "B"])
    a = page.get_by_test_id("proj-a").bounding_box()
    b = page.get_by_test_id("proj-b").bounding_box()
    assert a["y"] + a["height"] <= b["y"], (a, b)
    expect(page.get_by_test_id("proj-a")).to_have_accessible_name(re.compile(r"^Model A "))
    expect(page.get_by_test_id("proj-b")).to_have_accessible_name(re.compile(r"^Model B "))
    shot(page, "show-diff-desktop", ".map-section")
    assert watch.problems == []
    context.close()


def test_reform_picker_rows_aria_and_keys(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=proj.QUERY)
    proj.serve_fixture(context)
    wait_results(page)
    turn_on(page)
    index = proj.fixture("index.json")
    models = [m for m in index["models"] if m["kind"] != "baseline"]
    names = {m["key"]: m["name"] for m in models}
    lines = hints()
    button = page.get_by_test_id("proj-a")
    box = list_of(page, "proj-a")
    expect(button).to_have_attribute("aria-haspopup", "listbox")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_have_attribute("aria-controls", box.get_attribute("id"))
    expect(button).to_have_accessible_name(f"Reform {names['adu']}")
    expect(button.locator(".mc-swatch > span")).to_have_count(4)
    expect(button.locator("svg")).to_have_count(1)
    expect(box).to_be_hidden()
    # Closed: no native select anywhere in the chooser.
    expect(page.get_by_test_id("proj-chooser").locator("select")).to_have_count(0)
    button.click()
    expect(box).to_be_visible()
    expect(box).to_have_attribute("role", "listbox")
    expect(box).to_be_focused()
    expect(button).to_have_attribute("aria-expanded", "true")
    opts = list_options(page, "proj-a")
    expect(opts).to_have_count(len(models))
    expect(opts.locator(".ms-option-name")).to_have_text([m["name"] for m in models])
    expect(opts.locator(".ms-why")).to_have_text([lines[m["key"]] for m in models])
    for i in range(len(models)):
        assert swatch_tokens(opts.nth(i)) == ONE, swatch_tokens(opts.nth(i))
    expect(opts.and_(page.locator("[aria-selected=true]"))).to_have_count(1)
    adu = list_option(page, "proj-a", "adu")
    expect(adu).to_have_attribute("aria-selected", "true")
    expect(adu.locator(".mc-check svg")).to_have_count(1)
    expect(list_option(page, "proj-a", "fees").locator(".mc-check svg")).to_have_count(0)
    expect(opts.and_(page.locator("[aria-disabled=true]"))).to_have_count(0)
    # The list stays in the screen and in the left panel.
    at = box.bounding_box()
    panel = page.locator('[data-zone="left"]').bounding_box()
    assert at["y"] >= 0 and at["y"] + at["height"] <= DESKTOP["height"], at
    assert at["x"] >= panel["x"] - 1 and at["x"] + at["width"] <= panel["x"] + panel["width"] + 1
    shot(page, "picker-open-desktop")
    shot(page, "picker-open-desktop-panel", '[data-zone="left"]')
    # Keys: the list opened on the reform in force; Down, Home, End; Escape changes nothing.
    active_is(page, "proj-a", "adu")
    page.keyboard.press("ArrowDown")
    active_is(page, "proj-a", "fees")
    page.keyboard.press("Home")
    active_is(page, "proj-a", "adu")
    page.keyboard.press("End")
    active_is(page, "proj-a", "fees")
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    expect(button).to_be_focused()
    expect_list_value(page, "proj-a", "adu")
    # The button's own keys: Down opens it; a letter jumps; Enter picks and gives focus back.
    page.keyboard.press("ArrowDown")
    expect(box).to_be_visible()
    page.keyboard.press(names["fees"][0].lower())
    active_is(page, "proj-a", "fees")
    page.keyboard.press("Enter")
    expect(box).to_be_hidden()
    expect(button).to_be_focused()
    expect_list_value(page, "proj-a", "fees")
    expect(button).to_have_accessible_name(f"Reform {names['fees']}")
    expect(list_option(page, "proj-a", "fees")).to_have_attribute("aria-selected", "true")
    # The map and the year card follow the pick (a projected year names the model).
    proj.go_to_year(page, 2028)
    expect(page.get_by_test_id("proj-card")).to_contain_text(names["fees"])
    # Space opens and picks too.
    button.focus()
    page.keyboard.press("Space")
    expect(box).to_be_visible()
    page.keyboard.press("Home")
    page.keyboard.press("Space")
    expect(box).to_be_hidden()
    expect_list_value(page, "proj-a", "adu")
    # Tab closes it and moves on from the button.
    button.click()
    expect(box).to_be_visible()
    page.keyboard.press("Tab")
    expect(box).to_be_hidden()
    expect(button).not_to_be_focused()
    # A press outside closes it.
    button.click()
    expect(box).to_be_visible()
    page.mouse.click(720, 600)
    expect(box).to_be_hidden()
    expect(button).to_have_attribute("aria-expanded", "false")
    # The shared helper picks by a click.
    pick_from(page, "proj-a", "fees")
    assert watch.problems == []
    context.close()


def test_difference_mode_colours_and_greyed_rows(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=proj.QUERY)
    proj.serve_fixture(context)
    wait_results(page)
    turn_on(page)
    page.get_by_test_id("proj-show-diff").check()
    expect_list_value(page, "proj-a", "adu")
    expect_list_value(page, "proj-b", "fees")
    # Model A takes the warm classes on the map, Model B the cool ones: so do their swatches.
    assert swatch_tokens(page.get_by_test_id("proj-a")) == TONE_A
    assert swatch_tokens(page.get_by_test_id("proj-b")) == TONE_B
    b = page.get_by_test_id("proj-b")
    b.click()
    box = list_of(page, "proj-b")
    expect(box).to_be_visible()
    for i in range(list_options(page, "proj-b").count()):
        assert swatch_tokens(list_options(page, "proj-b").nth(i)) == TONE_B
    # Model A's own row is greyed, with its reason, and cannot be picked.
    same = list_option(page, "proj-b", "adu")
    expect(same).to_have_attribute("aria-disabled", "true")
    expect(same).to_be_disabled()
    expect(same.locator(".ms-why")).to_have_text("shown as Model A")
    expect(list_option(page, "proj-b", "fees")).not_to_have_attribute("aria-disabled", "true")
    same.click(force=True)
    expect(box).to_be_visible()
    expect_list_value(page, "proj-b", "fees")
    # The keys skip it: Home and End both land on the one row that can be picked.
    page.keyboard.press("Home")
    active_is(page, "proj-b", "fees")
    page.keyboard.press("End")
    active_is(page, "proj-b", "fees")
    shot(page, "picker-b-greyed-desktop", '[data-zone="left"]')
    page.keyboard.press("Escape")
    expect(b).to_be_focused()
    # Picking B's reform as A swaps the two.
    pick_from(page, "proj-a", "fees")
    expect_list_value(page, "proj-b", "adu")
    assert watch.problems == []
    context.close()


def test_a_reform_with_no_saved_pair_is_greyed(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query=proj.QUERY)
    proj.serve_fixture(context)
    pairs = proj.fixture("pairs.json")
    pairs["pairs"] = [p for p in pairs["pairs"] if p["a"] == "adu"]
    body = __import__("json").dumps(pairs)
    # Registered after the fixture's own route, so it answers pairs.json first.
    context.route(
        re.compile(r".*/projection/pairs\.json(\?.*)?$"),
        lambda route: route.fulfill(status=200, content_type="application/json", body=body),
    )
    wait_results(page)
    turn_on(page)
    page.get_by_test_id("proj-show-diff").check()
    expect(page.get_by_test_id("proj-state")).to_be_visible(timeout=30000)
    page.get_by_test_id("proj-a").click()
    fees = list_option(page, "proj-a", "fees")
    expect(fees).to_have_attribute("aria-disabled", "true")
    expect(fees.locator(".ms-why")).to_have_text("no paired comparison saved for it")
    expect(list_option(page, "proj-a", "adu")).not_to_have_attribute("aria-disabled", "true")
    page.keyboard.press("Escape")
    assert watch.problems == []
    context.close()


def test_pickers_fit_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "state", PHONE, query=proj.QUERY, is_mobile=True, has_touch=True
    )
    proj.serve_fixture(context)
    wait_results(page)
    open_controls(page)
    section = page.locator(".map-section")
    section.get_by_test_id("layer-years").scroll_into_view_if_needed()
    section.get_by_test_id("layer-years").check()
    open_controls(page)
    button = page.get_by_test_id("proj-a")
    expect(button).to_be_visible(timeout=30000)
    for i in range(4):
        row = page.locator(".proj-seg-choice").nth(i).bounding_box()
        assert row["height"] >= 44, row
    assert button.bounding_box()["height"] >= 44
    button.scroll_into_view_if_needed()
    button.click()
    box = list_of(page, "proj-a")
    expect(box).to_be_visible()
    page.wait_for_timeout(300)
    at = box.bounding_box()
    assert at["x"] >= 0 and at["x"] + at["width"] <= PHONE["width"], at
    assert at["y"] >= 0 and at["y"] + at["height"] <= PHONE["height"], at
    for i in range(list_options(page, "proj-a").count()):
        assert list_options(page, "proj-a").nth(i).bounding_box()["height"] >= 44
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(page, "picker-open-phone")
    list_option(page, "proj-a", "fees").click()
    expect(box).to_be_hidden()
    expect_list_value(page, "proj-a", "fees")
    assert watch.problems == []
    context.close()


# --------------------------------------------------------------------------- the limits


def why_limits(base: str) -> tuple[list[str], dict]:
    e = shell.run_of(base, ["adu"])["explanation"]
    mine = [t["text"] for t in e["limits"]["reforms"]["adu"]["items"]]
    general = e["limits"]["general"]
    notes = [t["text"] for t in (e.get("reform_notes") or {}).get("adu", [])]
    titles = [f"{general['title']}{len(general['items'])}"]
    if notes:
        titles.append(f"Notes on this reform{len(notes)}")
    return mine + [t["text"] for t in general["items"]] + notes, {"titles": titles}


def one_line(items) -> None:
    """Each short bullet is one line: no wrap, its height under two of its lines."""
    rows = items.evaluate_all(
        """(els) => els.map((li) => {
          const t = li.querySelector('.lim-text');
          const c = getComputedStyle(t);
          return { h: li.getBoundingClientRect().height, size: parseFloat(c.fontSize),
                   wrap: c.whiteSpace };
        })"""
    )
    for r in rows:
        assert r["wrap"] == "nowrap" and r["h"] < 2 * r["size"] * 1.2, r


def test_why_limits_are_short_then_all_by_keyboard(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    every, extra = why_limits(base_url)
    assert len(every) > 3, every
    block = page.locator("#limits").get_by_test_id("why-limits")
    expect(block).to_have_attribute("data-total", str(len(every)), timeout=60000)
    short = block.get_by_test_id("limits-short").locator("li")
    expect(short).to_have_text([short_limit(t) for t in every[:3]])
    one_line(short)
    expect(block.get_by_test_id("limits-more")).to_have_text(f"{len(every) - 3} more limits")
    full = block.get_by_test_id("limits-full")
    expect(full).to_be_hidden()
    expect(full).to_have_attribute("role", "region")
    toggle = block.get_by_test_id("limits-toggle")
    expect(toggle).to_have_text(f"Show all limits ({len(every)})")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_have_attribute("aria-controls", full.get_attribute("id"))
    page.locator("#limits").scroll_into_view_if_needed()
    shot(page, "limits-folded-desktop", "#limits")
    # Enter opens every limit in full, in place; the focus stays on the button.
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_be_focused()
    expect(toggle).to_have_text("Show fewer")
    expect(full).to_be_visible()
    expect(full.locator("li")).to_have_text(every)
    expect(full.locator("li:visible")).to_have_count(len(every))
    expect(full.locator(".lim-title")).to_have_text(extra["titles"])
    expect(block.get_by_test_id("limits-short")).to_be_hidden()
    expect(block.get_by_test_id("limits-more")).to_be_hidden()
    page.locator("#limits").evaluate("(el) => el.scrollIntoView({ block: 'start' })")
    shot(page, "limits-open-desktop", '[data-zone="right"]')
    # Space folds it again; the button stays focused and in view.
    page.keyboard.press("Space")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    expect(full).to_be_hidden()
    expect(short).to_have_count(3)
    expect(toggle).to_be_in_viewport()
    # The link to the method stays under the limits.
    expect(page.locator("#limits .method-link")).to_be_visible()
    assert watch.problems == []
    context.close()


def test_why_limits_on_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "reform", PHONE, query="v=1&s=TL&r=adu", is_mobile=True, has_touch=True
    )
    wait_results(page)
    every, _ = why_limits(base_url)
    block = page.locator("#limits").get_by_test_id("why-limits")
    expect(block).to_have_attribute("data-total", str(len(every)), timeout=60000)
    toggle = block.get_by_test_id("limits-toggle")
    toggle.scroll_into_view_if_needed()
    assert toggle.bounding_box()["height"] >= 44
    one_line(block.get_by_test_id("limits-short").locator("li"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(page, "limits-folded-phone")
    toggle.click()
    expect(block.get_by_test_id("limits-full").locator("li:visible")).to_have_count(len(every))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(page, "limits-open-phone")
    assert watch.problems == []
    context.close()


def test_place_section_limits_are_short_then_all(browser, base_url):
    county = "99001"
    profile = shell.api(base_url, f"profile/TL/{county}")
    context, page, watch = open_route(
        browser, base_url, f"#/place/{county}", DESKTOP, query="v=1&s=TL"
    )
    detail = page.get_by_test_id("place-detail")
    expect(detail).to_be_attached(timeout=120000)
    if detail.get_attribute("open") is None:
        detail.locator("summary").first.click()
    expect(detail).to_have_attribute("open", "")
    blocks = page.locator("[data-testid^=place-limits-]")
    expect(blocks.first).to_be_visible(timeout=60000)
    by_key = {s["key"]: s for s in profile["sections"] if s.get("limits")}
    seen = 0
    for i in range(blocks.count()):
        block = blocks.nth(i)
        key = block.get_attribute("data-testid").removeprefix("place-limits-")
        said = sentences(by_key[key]["limits"])
        expect(block).to_have_attribute("data-total", str(len(said)))
        expect(block.get_by_test_id("limits-short").locator("li")).to_have_text(
            [short_limit(t) for t in said[:2]]
        )
        toggle = block.get_by_test_id("limits-toggle")
        if len(said) > 2:
            seen += 1
            expect(block.get_by_test_id("limits-more")).to_have_text(
                f"{len(said) - 2} more {'limit' if len(said) == 3 else 'limits'}"
            )
            expect(toggle).to_have_text(f"Show all limits ({len(said)})")
    assert seen > 0, "no section had more than two limits"
    people = page.get_by_test_id("place-limits-people")
    said = sentences(by_key["people"]["limits"])
    people.scroll_into_view_if_needed()
    shot(page, "place-limits-folded", "#facts-people")
    people.get_by_test_id("limits-toggle").press("Enter")
    expect(people.get_by_test_id("limits-toggle")).to_be_focused()
    expect(people.get_by_test_id("limits-full").locator("li:visible")).to_have_text(said)
    shot(page, "place-limits-open", "#facts-people")
    assert watch.problems == []
    context.close()
