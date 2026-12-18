"""End-to-end: the tool reads as one system (tokens, titles, summary, labels, stability, focus).

On the static build with the committed exports (Pennsylvania, Oregon, Maine), this checks:

- the right panel's sections carry the left panel's title style ("1 Statewide", "2 Where",
  "3 Why", "4 How sure") on the results, also under a county open on them, at 1440 x 900 and
  390 x 844; Compare leads with one plain headline instead, and Why with its parts in order
  (short: Decision,
  Drivers and limits; under Expand: Steps, Evidence, Full detail);
- the right panel's sticky one-line summary shows once the panel scrolls, and its range and
  middle are the headline's text, which is the saved run's own text;
- on a phone the sheet opens on a 72 px results peek above the controls, with the same text;
  a tap on it brings the results into view; pulled up, the peek hides (the headline's range
  shows once) and the sheet fits the screen, from under the top bar to the screen's foot;
- every headline carries its unit line (the record's label, the years, the measure);
- the gross and net strip uses the glossary's short words, the record's own name as tooltip;
- phone tap targets are 44 px or more; nothing scrolls sideways at 320, 390, 768 or 1440 px;
- layout shift: at most 0.05 while a screen loads, at most 0.02 on a scenario change
  (ADU alone to all five, Pennsylvania and Oregon);
- reduced motion: 100 ms after a scenario change (or a press in the left panel) no animation
  runs and the final text was there in the first frame;
- every control a keyboard reaches shows a visible focus ring;
- every text and control colour pair of the tokens meets WCAG AA (4.5:1 text, 3:1 large text
  and controls). Run this file as a script to write the pairs as a CSV:
  ``python tests/e2e/test_design_system.py contrast.csv``.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pytest

# The reader's defaults: the right panel opens on Preview, the Methods details folded
# (tests/e2e/conftest.py opens the full detail for other modules).
PREVIEW_PANEL = True
METHOD_FOLDED = True

ROOT = Path(__file__).resolve().parents[2]
TOKENS = ROOT / "web" / "css" / "tokens.css"

# ---------------------------------------------------------------------------------------------
# Contrast (no browser)
# ---------------------------------------------------------------------------------------------

TEXT = 4.5
UI = 3.0
BACKS = ["page", "surface", "surface-2", "surface-3", "accent-soft"]
ACCENTS = ("accent", "accent-hover", "accent-strong")
# (foreground token, background token, minimum, what it is)
PAIRS = (
    [(fg, bg, TEXT, "text") for fg in ("text", "text-muted", "text-quiet") for bg in BACKS]
    + [(fg, bg, TEXT, "link or accent text") for fg in ACCENTS for bg in BACKS]
    + [("notice-text", "notice-bg", TEXT, "notice text")]
    + [("on-accent", bg, TEXT, "button text") for bg in ACCENTS]
    + [("line-strong", bg, UI, "control border, switch track") for bg in BACKS]
    + [("accent-ring", bg, UI, "focus ring") for bg in BACKS[:4]]
    + [("accent", bg, UI, "switch on, selected mark") for bg in ("page", "surface", "surface-2")]
    + [("surface", "line-strong", UI, "switch knob on its track")]
)  # fmt: skip


def tokens() -> dict[str, str]:
    """The hex colour tokens of tokens.css's first :root block."""
    css = TOKENS.read_text(encoding="utf-8")
    root = css[css.index(":root") :]
    root = root[: root.index("\n}")]
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", root))


def luminance(hex_: str) -> float:
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def contrast_rows() -> list[dict]:
    tok = tokens()
    rows = []
    for fg, bg, need, what in PAIRS:
        r = ratio(tok[fg], tok[bg])
        rows.append({
            "foreground": f"--{fg}", "fg_hex": tok[fg], "background": f"--{bg}", "bg_hex": tok[bg],
            "ratio": f"{r:.2f}", "needs": f"{need:.1f}", "use": what, "pass": r >= need,
        })  # fmt: skip
    return rows


def test_token_colour_pairs_meet_wcag_aa():
    failing = [r for r in contrast_rows() if not r["pass"]]
    assert failing == [], failing


def test_result_figures_are_the_strong_violet_and_one_family():
    """Result numbers use --figure, the strong violet, at 7:1 or more on every surface.

    The type tokens name one family only (no serif, no monospace).
    """
    css = TOKENS.read_text(encoding="utf-8")
    assert re.search(r"--figure:\s*var\(--accent-strong\);", css), "--figure"
    tok = tokens()
    low = {bg: round(ratio(tok["accent-strong"], tok[bg]), 2) for bg in BACKS}
    assert min(low.values()) >= 7.0, low
    fams = re.findall(r"--font-[\w-]+:", css)
    assert fams == ["--font-sans:"], fams


# ---------------------------------------------------------------------------------------------
# The static site
# ---------------------------------------------------------------------------------------------

if __name__ != "__main__":
    import test_motion as motion
    import test_shell as shell
    from playwright.sync_api import expect

    from visionhousing.export_static import read_saved

    browser = shell.browser
    site_url = motion.site_url
    DATA = shell.WEB / "public" / "data"

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
FIVE = ",".join(PACKAGE)
HEADS = ["Statewide", "Where", "Why", "How sure"]
SCREENS = {
    "answer": "#/state?v=1&s={st}&r=" + FIVE,
    "how": "#/reform/adu?v=1&s={st}&r=" + FIVE,
    "compare": "#/compare?v=1&s={st}&r=" + FIVE,
    # A county open on the Answer (the old Place screen): the state's sections are hidden.
    "county": "#/state?v=1&s={st}&r=" + FIVE + "&c=42003",
}
# Each screen's sections. Compare leads with one headline (`.look-head`) and no
# numbered sections; Why (the How it works screen) is its parts, stacked, under its row of
# jump links (`.why-part-head`): two in the short view, three more under Expand; it has no
# numbered sections either.
WANT_HEADS = {
    "answer": ["Statewide", "Where", "Why", "How sure"],
    "how": [],
    "compare": [],
    # A county takes the results: the state's numbered sections wait, hidden, until it closes.
    "county": [],
}
WHY_PARTS = ["Decision", "Drivers and limits"]
WHY_PARTS_EXPANDED = [*WHY_PARTS, "Steps", "Evidence", "Full detail"]
LEAD = {"how": ".why-part-head", "county": ".county-answer-title"}


def wait_heads(page, screen: str) -> None:
    """Wait for the screen's first section title, or its one headline (Why: its first part)."""
    sel = ".rp-head" if WANT_HEADS[screen] else LEAD.get(screen, ".look-head")
    expect(page.locator(f"[data-zone=right] {sel}").first).to_be_attached(timeout=60000)


TOUR_SEEN = "try { localStorage.setItem('vh.tour.seen.v1', '1'); } catch (e) {}"
LOAD_CLS = 0.05
CHANGE_CLS = 0.02

OWN_JS = """(sel) => { const el = document.querySelector(sel); if (!el) return null;
  const c = el.cloneNode(true); c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
  return c.textContent.replace(/\\s+/g, ' ').trim(); }"""

# Where the headline's range text shows (laid out, not hidden or see-through): "pv-lead" for the
# answer card, "peek" for the phone sheet's peek, "summary" for the sticky one-line summary.
SHOWN_RANGES_JS = """(want) => [
  ...document.querySelectorAll('.pv-value, [data-testid=summary-range]')]
  .filter((el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true }))
  .filter((el) => el.getBoundingClientRect().width > 0)
  .filter((el) => { const c = el.cloneNode(true);
    c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
    return c.textContent.replace(/\\s+/g, ' ').trim() === want; })
  .map((el) => el.closest('[data-testid=results-peek]') ? 'peek'
    : el.closest('[data-testid=pv-lead]') ? 'pv-lead' : 'summary')"""

HEADS_JS = """() => [...document.querySelectorAll('[data-zone=right] .rp-head')]
  .filter((h) => h.getClientRects().length)
  .map((h) => { const s = getComputedStyle(h);
    return { text: h.querySelector('span:not(.ctl-n)').textContent.trim(),
      n: h.querySelector('.ctl-n').textContent.trim(),
      size: s.fontSize, weight: s.fontWeight }; })"""

LEFT_TITLE_JS = """() => {
  const s = getComputedStyle(document.querySelector('.ctl-reforms .ctl-title'));
  return { size: s.fontSize, weight: s.fontWeight }; }"""

FOCUS_JS = """() => { const el = document.activeElement;
  if (!el || el === document.body) return null;
  const s = getComputedStyle(el);
  const ring = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2)
    || (s.boxShadow && s.boxShadow !== 'none');
  return { ring, tag: el.tagName, cls: String(el.className).slice(0, 50),
    text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 30) }; }"""

RUNNING_JS = """() => document.getAnimations()
  .filter((a) => a.playState === 'running' || a.playState === 'pending')
  .map((a) => [a.animationName || a.transitionProperty || 'script',
    String(a.effect && a.effect.target && a.effect.target.className).slice(0, 60)])"""


LEAK_JS = (
    """() => new Promise((done) => {
  const seen = [];
  const note = () => document.getAnimations().forEach((a) => {
    const d = a.effect && a.effect.getComputedTiming();
    if (d && (d.duration > 1 || d.delay > 1)) seen.push([a.animationName || a.transitionProperty
      || 'script', d.duration, String(a.effect.target && a.effect.target.className).slice(0, 50)]);
  });
  const t0 = performance.now();
  const tick = () => { note(); if (performance.now() - t0 < 100) requestAnimationFrame(tick);
    else requestAnimationFrame(() => requestAnimationFrame(() => done({ long: seen,
      after: ("""
    + RUNNING_JS
    + """)() }))); };
  tick(); })"""
)


def engine(st: str, run: str) -> dict:
    reply = read_saved(DATA / st / "runs" / f"{run}.json")
    return {x["key"]: x for x in reply["explanation"]["headline"]["numbers"]} | {
        "_span": reply["explanation"].get("span"),
        "_reply": reply,
    }


def need(*states: str) -> None:
    for st in states:
        if not (DATA / st / "runs" / "package.json").is_file():
            pytest.skip(f"no committed export for {st} in web/public/data (mid-export?)")


def open_page(browser, url, size, route, motion_pref="no-preference", wide=False):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion_pref
    )
    context.add_init_script(TOUR_SEEN)
    context.add_init_script(motion.SHIFT_JS)
    if wide:
        context.add_init_script(
            f"try {{ sessionStorage.setItem('{motion.WIDE_KEY}', '1'); }} catch (e) {{}}"
        )
    page = context.new_page()
    watch = shell.Watch(page, url)
    page.goto(f"{url}{route}")
    return context, page, watch


def quiet(page, ms: int = 1200) -> None:
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("screen", list(SCREENS))
def test_right_panel_sections_mirror_the_left_panel(browser, site_url, screen, size):
    need("PA")
    context, page, watch = open_page(browser, site_url, size, SCREENS[screen].format(st="PA"))
    wait_heads(page, screen)
    quiet(page)
    heads = page.evaluate(HEADS_JS)
    texts = [h["text"] for h in heads]
    assert texts == WANT_HEADS[screen], (screen, texts)
    left = page.evaluate(LEFT_TITLE_JS)
    for h in heads:
        assert h["n"] == str(HEADS.index(h["text"]) + 1), h
        assert (h["size"], h["weight"]) == (left["size"], left["weight"]), (h, left)
    if screen == "how":
        parts = page.locator("[data-zone=right] .why-part-head")
        expect(parts).to_have_text(WHY_PARTS)
        page.locator("[data-zone=right]").get_by_test_id("look-expand").click()
        expect(parts).to_have_text(WHY_PARTS_EXPANDED)
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("screen", ["answer", "compare"])
def test_expanded_panel_keeps_the_section_titles(browser, site_url, screen):
    need("PA")
    context, page, watch = open_page(
        browser, site_url, DESKTOP, SCREENS[screen].format(st="PA"), wide=True
    )
    wait_heads(page, screen)
    quiet(page)
    texts = [h["text"] for h in page.evaluate(HEADS_JS)]
    assert texts == WANT_HEADS[screen], (screen, texts)
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "OR"])
def test_sticky_summary_is_the_headline(browser, site_url, st):
    need(st)
    want = engine(st, "package")["added"]["shown"]
    context, page, watch = open_page(
        browser, site_url, DESKTOP, SCREENS["answer"].format(st=st), wide=True
    )
    expect(page.locator(".lead-number")).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    quiet(page)
    bar = page.locator("[data-zone=right] .rs-sticky")
    assert bar.evaluate("el => getComputedStyle(el.firstElementChild).opacity") == "0"
    assert bar.evaluate("el => el.getBoundingClientRect().height") == 0  # takes no room
    page.evaluate("document.querySelector('#dock-right-body').scrollTop = 600")
    expect(bar).to_have_class(re.compile(r"\bis-stuck\b"), timeout=5000)
    page.wait_for_timeout(400)
    lead = page.evaluate(OWN_JS, ".lead-number")
    summary = page.evaluate(OWN_JS, "[data-zone=right] [data-testid=summary-range]")
    assert summary == lead == f"{want['p10']} to {want['p90']}", (summary, lead)
    mid = page.evaluate(OWN_JS, "[data-zone=right] .rs-bar .rs-mid")
    assert mid == f"middle {want['p50']}", mid
    # It sits at the top of the panel's scroll box, over the results.
    box = page.evaluate("""() => [document.querySelector('[data-zone=right] .rs-bar')
      .getBoundingClientRect().top, document.querySelector('#dock-right-body')
      .getBoundingClientRect().top]""")
    assert abs(box[0] - box[1]) <= 1, box
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "ME"])
def test_phone_peek_unit_lines_and_tap_targets(browser, site_url, st):
    need(st)
    rec = engine(st, "package")
    want = rec["added"]["shown"]
    context, page, watch = open_page(browser, site_url, PHONE, SCREENS["answer"].format(st=st))
    peek = page.get_by_test_id("results-peek")
    expect(peek.get_by_test_id("summary-range")).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    quiet(page)
    box = peek.bounding_box()
    assert abs(box["height"] - 72) <= 1, box
    shell.open_controls(page)
    reforms = page.locator('.hud-sheet [data-testid="ctl-reforms"]').bounding_box()
    assert box["y"] + box["height"] <= reforms["y"], (box, reforms)
    # The sheet, folded, shows the peek whole.
    assert box["y"] + box["height"] <= PHONE["height"], box
    # The unit line sits in the headline's Details, closed by default (checked below).
    expect(page.locator("[data-testid=pv-lead] [data-testid=unit-line]")).to_have_count(0)
    # Folded, a tap on the peek brings the results into the sheet's view.
    assert page.evaluate(shell.SMALL_TARGETS_JS) == []
    expect(peek).to_be_visible()
    peek.click()
    page.wait_for_timeout(1200)
    sheet = page.locator(".hud-sheet").bounding_box()
    top = page.locator("[data-zone=right]").bounding_box()["y"]
    assert sheet["y"] <= top < sheet["y"] + 120, (top, sheet)  # the results came into view
    # Pulled up, the peek is gone and the headline's range shows exactly once (the answer
    # card's); tap targets stay 44 px.
    page.locator(".sheet-handle").click()
    page.wait_for_timeout(700)
    expect(peek).to_be_hidden()
    page.locator(".hud-mode").evaluate("(el) => el.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    assert page.evaluate(shell.SMALL_TARGETS_JS) == []
    shown = page.evaluate(SHOWN_RANGES_JS, f"{want['p10']} to {want['p90']}")
    assert shown == ["pv-lead"], shown
    # The open sheet fits the screen: its top under the top bar, its foot on the screen's foot.
    sheet = page.locator(".hud-sheet").bounding_box()
    assert abs(sheet["y"] + sheet["height"] - PHONE["height"]) <= 1, sheet
    assert abs(sheet["y"] - 64) <= 1, sheet
    # The headline's Details opens with the unit line: the record's label, the years, the
    # measure; its targets stay 44 px too.
    unit = shell.lead_details(page).get_by_test_id("unit-line")
    expect(unit).to_contain_text(rec["added"]["label"]["text"])
    expect(unit).to_contain_text(rec["_span"])
    expect(unit).to_contain_text("Units authorized by permits")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
def test_nothing_scrolls_sideways(browser, site_url, width):
    need("PA")
    size = {"width": width, "height": 844 if width < 768 else 900}
    for screen in ("answer", "compare"):
        context, page, watch = open_page(browser, site_url, size, SCREENS[screen].format(st="PA"))
        wait_heads(page, screen)
        quiet(page, 600)
        shell.no_sideways_scroll(page, width)
        assert watch.problems == []
        context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
def test_layout_shift_on_load_and_on_a_scenario_change(browser, site_url, st, size):
    need(st)
    context, page, watch = open_page(browser, site_url, size, f"#/state?v=1&s={st}&r=adu")
    want = engine(st, "adu")["added"]["shown"]
    expect(page.locator("[data-testid=pv-lead] .pv-value")).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    quiet(page, 1500)
    load = sum(v for _, v in page.evaluate("window.__shifts"))
    assert load <= LOAD_CLS, f"layout shift on load {load:.4f}"
    seen, cls = motion.change_to_all_five(page, st, "preview")
    final = engine(st, "package")["added"]["shown"]
    assert seen[-1] == f"{final['p10']} to {final['p90']}", seen[-3:]
    assert cls <= CHANGE_CLS, f"layout shift on a scenario change {cls:.4f}"
    # The summary line and the phone peek say the same as the headline.
    for sel in (
        "[data-zone=right] [data-testid=summary-range]",
        "[data-testid=results-peek] [data-testid=summary-range]",
    ):
        got = page.evaluate(OWN_JS, sel)
        assert got in (None, f"{final['p10']} to {final['p90']}"), (sel, got)
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_reduced_motion_runs_nothing_and_lands_final(browser, site_url, st):
    need(st)
    context, page, watch = open_page(
        browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r=adu", motion_pref="reduce", wide=True
    )
    want = engine(st, "adu")["added"]["shown"]
    expect(page.locator(".lead-number")).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    quiet(page)
    seen, _ = motion.change_to_all_five(page, st, "expanded")
    final = engine(st, "package")["added"]["shown"]
    assert set(seen) <= {
        f"{want['p10']} to {want['p90']}",
        f"{final['p10']} to {final['p90']}",
        None,
    }
    assert page.locator(".tick-roll").count() == 0
    left = page.evaluate(f"() => new Promise((d) => setTimeout(() => d(({RUNNING_JS})()), 100))")
    assert left == [], left
    # Presses in the left panel: Clear, a switch, a Show row, a results tab.
    for press in (
        lambda: page.get_by_role("button", name="Back to baseline").click(),
        lambda: page.locator(".ctl-reforms .switch").first.click(),
        lambda: (
            page.get_by_test_id("compare-button").click(),
            page.get_by_test_id("compare-all").check(),
            page.get_by_test_id("compare-go").click(),
        ),
        lambda: page.locator(".result-tab[data-show=how]").click(),
        lambda: page.locator(".result-tab[data-show=answer]").click(),
    ):
        press()
        # A press may start a run that keeps the page busy for a moment: every animation it
        # starts must have no length (the reduced-motion rule), and none may be left once
        # the page has drawn two frames after those 100 ms.
        left = page.evaluate(LEAK_JS)
        assert left["long"] == [] and left["after"] == [], left
        page.wait_for_timeout(1500)
    assert watch.problems == []
    context.close()


def test_every_keyboard_stop_shows_a_focus_ring(browser, site_url):
    need("PA")
    context, page, watch = open_page(browser, site_url, DESKTOP, SCREENS["answer"].format(st="PA"))
    expect(page.locator("[data-zone=right] .rp-head").first).to_be_attached(timeout=60000)
    quiet(page)
    page.locator("body").click(position={"x": 700, "y": 880})
    missing, seen = [], 0
    for _ in range(60):
        page.keyboard.press("Tab")
        f = page.evaluate(FOCUS_JS)
        if f is None:
            continue
        seen += 1
        if not f["ring"]:
            missing.append(f)
    assert seen >= 30, seen
    assert missing == [], missing
    assert watch.problems == []
    context.close()


def test_gross_net_strip_uses_short_words(browser, site_url):
    need("PA")
    reply = engine("PA", "package")["_reply"]
    context, page, watch = open_page(
        browser, site_url, DESKTOP, SCREENS["answer"].format(st="PA"), wide=True
    )
    rows = page.locator("[data-part=gross-net] .ig-gn")
    expect(rows.first).to_be_attached(timeout=60000)
    quiet(page)
    words = {
        "authorized": "Homes permitted",
        "net": "After homes removed",
        "removed": "Homes removed",
    }
    keys = {"authorized": "authorized", "net": "net_stock", "removed": "removed"}
    for strip in page.locator("[data-part=gross-net]").all():
        k = strip.get_attribute("data-reform")
        gn = reply["reform_results"][k]["gross_net"]
        for li in strip.locator(".ig-gn").all():
            row = li.get_attribute("data-row")
            label = li.locator(".hbar-label")
            assert label.inner_text().strip() == words[row]
            assert label.get_attribute("title") == gn[keys[row]]["name"]
    assert watch.problems == []
    context.close()


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("contrast.csv")
    rows = contrast_rows()
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if not r["pass"]]
    print(f"{len(rows)} pairs, {len(bad)} failing -> {out}")
    sys.exit(1 if bad else 0)
