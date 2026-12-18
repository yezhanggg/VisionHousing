"""End-to-end: accessibility of the switches, story, phone controls and map classes.

On the static build with the committed exports (Pennsylvania, Maine, Vermont), this checks:

- a reform switch's screen-reader name is its label alone ("Accessory dwelling units"), pressed
  or not; its caption and its middle estimate, in words ("Alone, middle estimate: ..."), are its
  description, so "+4,570" is never read bare; a reform not measured statewide (Maine's
  transit reform) is described by its "not measured" status words, with no middle estimate;
- on a phone the story (Present) covers the screen, so Tab and Shift+Tab go round its own
  controls and never reach the controls hidden behind it; Escape still closes it and puts the
  focus back on Present;
- on a phone the small text-sized controls (evidence-grade chip, a card's More, a glossary term)
  take a press at least 32 px tall, centred on them (WCAG 2.5.8 asks for 24 px);
- on a phone, keyboard focus that moves into the closed sheet pulls the sheet up (a tap on the
  handle still opens and closes it);
- on the static site a switch whose press would make a mix the site does not hold is greyed out
  (aria-disabled) from the start, not only once focused, and its reason is a short plain line
  (no developer command) kept out of sight: the greyed switch's tooltip and description;
- the story's baseline row says "Baseline: homes permitted under current law, range",
  with no back-test jargon in the label or the bar's name;
- the two lightest map classes: their legend swatches carry a dark edge at least 3:1 against
  the map's background and the legend card, and the ramp keeps its light-to-dark order;
- the state wheel's rows are drawn 44 px tall on a phone (no tilt shrinks them), with the band
  and the snap on the picked row (and on the row the arrow keys reach);
- under reduced motion no CSS transition is created at all (the phone sheet coming up used to
  leave the legend's labels "running" a 0.01 ms visibility transition).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

# The reader's defaults: the right panel opens on Preview (tests/e2e/conftest.py).
PREVIEW_PANEL = True
METHOD_FOLDED = True

if __name__ != "__main__":
    import test_design_system as ds

    browser = ds.browser
    site_url = ds.site_url

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
FIVE = "adu,missing_middle,tod,parking,fees"
LABELS = {
    "adu": "Accessory dwelling units",
    "missing_middle": "Missing middle",
    "tod": "Transit-oriented density",
    "parking": "Parking reduction",
    "fees": "Development fee reduction",
}

DESCRIBED_JS = """(el) => (el.getAttribute('aria-describedby') || '').split(/\\s+/).filter(Boolean)
  .map((id) => document.getElementById(id)?.textContent.trim() || '').join(' | ')"""

IN_STORY_JS = """() => { const s = document.querySelector('[data-testid=story]');
  const a = document.activeElement;
  return { inside: !!(s && a && s.contains(a)),
    what: a ? (a.dataset.testid || a.className || a.tagName) : '' }; }"""

LUM_JS = """(c) => { const m = c.match(/[\\d.]+/g).slice(0, 3).map(Number).map((v) => v / 255)
  .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]; }"""

# A token's colour as the browser computes it ("rgb(r, g, b)").
COLOUR_OF_JS = """(name) => { const d = document.createElement('div');
  d.style.color = `var(${name})`; document.body.append(d);
  const c = getComputedStyle(d).color; d.remove(); return c; }"""


def ratio(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


HIT_JS = """(el) => { el.scrollIntoView({ block: 'center' }); const r = el.getBoundingClientRect();
  const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
  const hits = (dy) => { const t = document.elementFromPoint(cx, cy + dy);
    return !!t && (t === el || el.contains(t)); };
  return { h: r.height, up: hits(-15), down: hits(15) }; }"""


@pytest.mark.parametrize("st", ["PA", "ME", "VT"])
def test_reform_switch_name_is_its_label_and_controls_carry_no_figure(browser, site_url, st):
    ds.need(st)
    context, page, watch = ds.open_page(browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r=adu")
    reforms = page.get_by_test_id("ctl-reforms")
    expect(reforms.locator(".switch")).to_have_count(5, timeout=60000)
    ds.quiet(page)
    for rid, label in LABELS.items():
        sw = reforms.get_by_role("button", name=label, exact=True)
        expect(sw).to_have_count(1)
        expect(sw).to_have_attribute("aria-pressed", "true" if rid == "adu" else "false")
        said = sw.evaluate(DESCRIBED_JS)
        caption = sw.locator(".switch-caption").inner_text().strip()
        assert said.startswith(caption), (rid, said)
        value = sw.locator(".switch-value")
        # No figures in Controls (they are results). A reform not measured statewide (Maine's
        # transit reform) keeps its "Not measured" chip, read with the server's status words.
        if value.count():
            assert value.inner_text().strip() == "Not measured", (rid, value.inner_text())
            assert "not measured" in said.lower(), (rid, said)
        assert not re.search(r"middle estimate|homes added", said), (rid, said)
    # The snapshot a screen reader gets: five pressed-or-not buttons named by their labels.
    snap = reforms.get_by_role("group", name="Reforms").aria_snapshot()
    for label in LABELS.values():
        assert f'button "{label}"' in snap, snap
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "VT"])
def test_phone_story_keeps_tab_inside_and_escape_returns(browser, site_url, st):
    ds.need(st)
    context, page, watch = ds.open_page(browser, site_url, PHONE, f"#/state?v=1&s={st}&r={FIVE}")
    present = page.get_by_test_id("present-button")
    expect(present).to_be_attached(timeout=60000)
    ds.quiet(page)
    present.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("story-next")).to_be_enabled(timeout=30000)
    for _ in range(10):
        page.keyboard.press("Tab")
        now = page.evaluate(IN_STORY_JS)
        assert now["inside"], now
    page.locator(".story-close").focus()
    page.keyboard.press("Shift+Tab")
    assert page.evaluate(IN_STORY_JS)["inside"]
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("story")).to_have_count(0)
    expect(present).to_be_focused()
    assert watch.problems == []
    context.close()


def test_desktop_story_lets_tab_move_on(browser, site_url):
    """At 1440 the story sits in the right panel beside the map: Tab may leave it."""
    ds.need("PA")
    context, page, watch = ds.open_page(browser, site_url, DESKTOP, f"#/state?v=1&s=PA&r={FIVE}")
    present = page.get_by_test_id("present-button")
    expect(present).to_be_attached(timeout=60000)
    ds.quiet(page)
    present.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("story-next")).to_be_enabled(timeout=30000)
    page.get_by_test_id("story-next").focus()
    page.keyboard.press("Tab")
    assert not page.evaluate(IN_STORY_JS)["inside"]
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "ME"])
def test_phone_small_controls_take_a_32px_press(browser, site_url, st):
    ds.need(st)
    context, page, watch = ds.open_page(browser, site_url, PHONE, f"#/state?v=1&s={st}&r={FIVE}")
    expect(page.get_by_test_id("pv-lead")).to_be_attached(timeout=60000)
    ds.quiet(page)
    page.locator(".sheet-handle").click()
    page.wait_for_timeout(600)
    # The grade chip and the unit line's term sit in the headline's Details.
    ds.shell.lead_details(page)
    expect(page.locator(".grade-chip").first).to_be_visible(timeout=60000)
    page.wait_for_timeout(600)
    checked = 0
    # The unit line's term sits just above the grade chip: there the chip's own area wins below
    # the term (the overlap is in the gap between them), so the term is checked above only.
    small = [
        ("[data-zone=right] .grade-chip", True),
        ("[data-zone=right] .pv-toggle", True),
        ("[data-zone=right] .term", False),
    ]
    for sel, both in small:
        el = page.locator(sel).first
        if not el.count() or not el.is_visible():
            continue
        hit = el.evaluate(HIT_JS)
        assert hit["h"] < 32, (sel, hit)  # a small control, as drawn
        assert hit["up"] and (hit["down"] or not both), (sel, hit)
        checked += 1
    assert checked >= 2
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- phone sheet, switches, motion


@pytest.mark.parametrize("st", ["PA", "VT"])
def test_phone_keyboard_focus_in_the_sheet_pulls_it_up(browser, site_url, st):
    ds.need(st)
    context, page, watch = ds.open_page(browser, site_url, PHONE, f"#/state?v=1&s={st}&r=adu")
    handle = page.locator(".sheet-handle")
    expect(handle).to_be_visible(timeout=60000)
    ds.quiet(page)
    hud = page.locator("main.hud")
    expect(hud).not_to_have_class(re.compile(r"\bsheet-up\b"))
    # The handle is a plain open / close button: focus on it alone does not pull the sheet up.
    handle.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(handle).to_be_focused()
    expect(hud).not_to_have_class(re.compile(r"\bsheet-up\b"))
    # Tab on into the sheet's controls: the sheet comes up and the control is on screen.
    page.keyboard.press("Tab")
    expect(hud).to_have_class(re.compile(r"\bsheet-up\b"))
    page.wait_for_timeout(700)
    box = page.evaluate(
        "() => { const r = document.activeElement.getBoundingClientRect();"
        " return { top: r.top, bottom: r.bottom, h: innerHeight,"
        " inside: !!document.activeElement.closest('.hud-sheet') }; }"
    )
    assert box["inside"] and box["top"] >= 0 and box["bottom"] <= box["h"], box
    # The handle closes it again, and a tap does not reopen it.
    handle.click()
    expect(hud).not_to_have_class(re.compile(r"\bsheet-up\b"))
    page.wait_for_timeout(300)
    expect(hud).not_to_have_class(re.compile(r"\bsheet-up\b"))
    assert watch.problems == []
    context.close()


def test_static_unsaved_switches_are_greyed_from_the_start_with_a_plain_reason(browser, site_url):
    ds.need("PA")
    context, page, watch = ds.open_page(browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu")
    from test_shell import open_controls  # on a phone the controls fold behind "Change"

    open_controls(page)
    reforms = page.get_by_test_id("ctl-reforms")
    # The reason is not a line in the panel: it is kept out of sight, as the greyed switches'
    # description for screen readers and their tooltip.
    note = page.get_by_test_id("static-mixes")
    expect(note).to_have_text(
        "Not on this site: this mix of reforms runs only in the local app.", timeout=60000
    )
    expect(note).to_have_class(re.compile(r"\bvisually-hidden\b"))
    ds.quiet(page)
    assert "make app" not in note.text_content()
    note_id = note.get_attribute("id")
    assert note_id
    fees = reforms.locator('.switch[data-reform="fees"]')
    adu = reforms.locator('.switch[data-reform="adu"]')
    # Greyed with nothing focused: no state change waits for focus.
    assert page.evaluate("() => !document.activeElement.closest('[data-testid=ctl-reforms]')")
    expect(fees).to_have_attribute("aria-disabled", "true", timeout=15000)
    expect(fees).to_have_class(re.compile("is-blocked"))
    assert note_id in (fees.get_attribute("aria-describedby") or "").split()
    said = fees.evaluate(DESCRIBED_JS)
    assert said.endswith(note.text_content().strip()), said
    expect(fees).to_have_attribute("title", note.text_content().strip())
    # The switch that is on is not greyed (and has no such tooltip); it goes back to the baseline.
    expect(adu).not_to_have_attribute("aria-disabled", "true")
    expect(adu).not_to_have_attribute("title", note.text_content().strip())
    # Focus changes nothing: the same state and the same description.
    fees.focus()
    expect(fees).to_have_attribute("aria-disabled", "true")
    assert fees.evaluate(DESCRIBED_JS) == said
    fees.click(force=True)
    expect(fees).to_have_attribute("aria-pressed", "false")
    adu.click()
    expect(adu).to_have_attribute("aria-pressed", "false")
    expect(fees).not_to_have_attribute("aria-disabled", "true")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
def test_story_baseline_row_uses_plain_words(browser, site_url, size):
    ds.need("PA")
    context, page, watch = ds.open_page(browser, site_url, size, "#/state?v=1&s=PA&r=adu")
    present = page.locator("[data-testid=present-button]:visible").first
    expect(present).to_be_visible(timeout=60000)
    ds.quiet(page)
    present.click()
    story = page.get_by_test_id("story")
    expect(story).to_be_visible()
    label = story.locator(".slide-chart-label", has_text="Baseline")
    expect(label).to_have_text("Baseline: homes permitted under current law, range", timeout=30000)
    names = story.evaluate(
        "(s) => [...s.querySelectorAll('[aria-label], [role=img]')].map((e) =>"
        " e.getAttribute('aria-label') || '').join(' | ')"
    )
    text = story.inner_text() + " " + names
    for jargon in ("back-test", "overlapping past windows", "independent)"):
        assert jargon not in text, (jargon, text[:400])
    assert watch.problems == []
    context.close()


def test_light_map_classes_carry_a_3_to_1_edge_and_keep_their_order(browser, site_url):
    ds.need("PA")
    context, page, watch = ds.open_page(browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu")
    swatches = page.locator(".map-legend .key-ramp .key-swatch")
    expect(swatches.first).to_be_visible(timeout=60000)
    ds.quiet(page)
    lum = {
        t: page.evaluate(LUM_JS, page.evaluate(COLOUR_OF_JS, t))
        for t in (
            "--seq-1",
            "--seq-2",
            "--seq-3",
            "--seq-4",
            "--seq-5",
            "--seq-6",
            "--map-surface",
            "--page",
            "--surface",
        )
    }
    # The ramp keeps its order, light to dark (the colour-blind-safe reading).
    ramp = [lum[f"--seq-{i}"] for i in range(1, 7)]
    assert ramp == sorted(ramp, reverse=True), ramp
    edge = lum["--seq-5"]
    for bg in ("--map-surface", "--page", "--surface"):
        assert ratio(edge, lum[bg]) >= 3, (bg, ratio(edge, lum[bg]))
    light = page.locator(".map-legend .key-swatch.is-light")
    assert light.count() >= 1
    for i in range(light.count()):
        sw = light.nth(i)
        style = sw.get_attribute("style") or ""
        assert any(f"--seq-{k})" in style for k in (1, 2, 3)), style
        shadow = sw.evaluate("(e) => getComputedStyle(e).boxShadow")
        assert "inset" in shadow, shadow
        assert ratio(page.evaluate(LUM_JS, shadow), lum["--surface"]) >= 3, shadow
    # The darker classes need no edge.
    for i in range(swatches.count()):
        sw = swatches.nth(i)
        style = sw.get_attribute("style") or ""
        if "--seq-5)" in style or "--seq-6)" in style:
            assert "is-light" not in (sw.get_attribute("class") or "")
    assert watch.problems == []
    context.close()


def test_phone_wheel_rows_are_44px_and_the_band_still_centres(browser, site_url):
    ds.need("PA")
    context, page, watch = ds.open_page(browser, site_url, PHONE, "#/state?v=1&s=PA&r=adu")
    expect(page.locator(".sheet-handle")).to_be_visible(timeout=60000)
    ds.quiet(page)
    page.locator(".sheet-handle").click()
    from test_shell import open_controls  # on a phone the controls fold behind "Change"

    open_controls(page)
    chooser = page.get_by_test_id("state-chooser")
    expect(chooser).to_be_visible()
    page.wait_for_timeout(600)
    # Drawn heights (getBoundingClientRect, after any transform): what a finger can hit.
    geo = chooser.evaluate(
        """(c) => { const rows = [...c.querySelectorAll('.sc-row')]
            .map((r) => r.getBoundingClientRect().height);
          const band = c.querySelector('.sc-band').getBoundingClientRect();
          const on = c.querySelector('.sc-row.is-band').getBoundingClientRect();
          const box = c.querySelector('.sc-wheel-box').getBoundingClientRect();
          return { rows, band: [band.top, band.height], on: [on.top, on.height], box: box.height,
            snap: getComputedStyle(c.querySelector('.sc-wheel')).scrollSnapType,
            code: c.querySelector('.sc-row.is-band').dataset.code }; }"""
    )
    assert geo["rows"] and min(geo["rows"]) >= 44, geo["rows"]
    assert abs(geo["band"][1] - 44) < 0.5 and abs(geo["box"] - 5 * 44) <= 2, geo
    assert all(abs(a - b) < 1.5 for a, b in zip(geo["band"], geo["on"], strict=True)), geo
    assert "mandatory" in geo["snap"], geo
    assert geo["code"] == "PA", geo
    # ArrowDown turns the wheel one row; the new row is in the band.
    wheel = chooser.get_by_role("listbox", name="Pick a state")
    first = chooser.locator(".sc-row.is-band").get_attribute("data-code")
    wheel.focus()
    page.keyboard.press("ArrowDown")
    expect(chooser.locator(".sc-row.is-band")).not_to_have_attribute("data-code", first or "")
    page.wait_for_timeout(800)
    top = chooser.evaluate(
        "(c) => [c.querySelector('.sc-band').getBoundingClientRect().top,"
        " c.querySelector('.sc-row.is-band').getBoundingClientRect().top]"
    )
    assert abs(top[0] - top[1]) < 1.5, top
    assert watch.problems == []
    context.close()


NEW_TRANSITIONS_JS = """() => { const hud = document.querySelector('.hud');
  hud.classList.add('sheet-up');
  const out = document.getAnimations().filter((a) => a.constructor.name === 'CSSTransition')
    .map((a) => `${a.transitionProperty} ${String(a.effect.target.className).slice(0, 30)}`);
  hud.classList.remove('sheet-up');
  return out; }"""


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
def test_reduced_motion_makes_no_transitions(browser, site_url, size):
    """The cause of the flaky reduced-motion story test: no transition may start at all."""
    ds.need("PA")
    context, page, watch = ds.open_page(
        browser, site_url, size, "#/state?v=1&s=PA&r=adu", motion_pref="reduce"
    )
    expect(page.locator(".map-legend .key-label").first).to_be_attached(timeout=60000)
    ds.quiet(page)
    # The style change the phone story makes (the sheet up hides the legend), read in the same
    # task: a transition would show as running here.
    assert page.evaluate(NEW_TRANSITIONS_JS) == []
    prop = page.locator(".map-legend .key-label").first.evaluate(
        "(e) => getComputedStyle(e).transitionProperty"
    )
    assert prop == "none", prop
    assert watch.problems == []
    context.close()
