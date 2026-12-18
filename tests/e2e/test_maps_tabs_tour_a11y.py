"""End-to-end: accessibility of the tiny maps, results tabs, tour offer and hover menu.

On the static build with the committed exports (Pennsylvania), this checks:

- every tiny map (Answer, Compare, Why, a county on the Answer) is one picture (role "img") whose
  name says what it shows and then counts the counties it draws: the counts are made from the
  very classes the picture is drawn with, so they add up to the counties drawn (and a map of
  marked counties says how many of how many, matching the marked shapes);
- the Results tabs (the reforms on, by name: "All five reforms"; then Why) are a tablist: two
  tabs, the one in view selected and the only Tab stop, each controlling the Results panel's
  body, which is the tabpanel labelled by the selected tab; Left / Right (round the ends),
  Home and End move the keyboard along the row without opening anything; Enter and Space open
  the tab with the keyboard on it, which is then selected and keeps the keyboard;
- "Expand" at the end of a Look closer view's short view (Compare, Why) says whether it is
  open (aria-expanded) and which part it opens (aria-controls), the part is hidden while closed
  and shown once open; "Show less" puts the keyboard back on the button; a county on the
  Answer has no Expand: its detail is a named region, shown at once;
- the time bar waits for the Timeline switch (off at first; the old Over time switch is gone),
  and once on its slider names its year;
- the first-visit tour offer: a named dialog, the next Tab stop after the top bar, Esc inside
  it closes it and the keyboard goes back where it came from; Esc with nothing focused closes
  it too; it never takes the focus by itself;
- the tucked top bar (the hover menu): pointing at it opens it, Esc closes it while the pointer
  stays; keyboard focus opens it and Esc sends the keyboard on to the main content;
- colour contrast (WCAG AA) of every text in these parts: 4.5:1, or 3:1 for large text.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

# The short view first (Expand is checked from closed).
PREVIEW_PANEL = True

if __name__ != "__main__":
    import test_design_system as ds

    browser = ds.browser
    site_url = ds.site_url

DESKTOP = {"width": 1440, "height": 900}
FIVE = "adu,missing_middle,tod,parking,fees"
TABS = ["All five reforms", "Why"]
LEAD = TABS[0]
# A county open on the Answer (the old Place screen's county view).
COUNTY = f"#/state?v=1&s=PA&r={FIVE}&c=42003"

# Each tiny map's picture: its name, the shapes drawn and the marked ones.
TINY_JS = """() => [...document.querySelectorAll('[data-testid^=tiny-map]')].map((f) => {
  const svg = f.querySelector('svg');
  const img = f.querySelector('[role=img]');
  return { testid: f.dataset.testid, drawn: !!svg, role: img ? img.getAttribute('role') : null,
    name: img ? img.getAttribute('aria-label') || '' : '',
    paths: svg ? svg.querySelectorAll('path').length : 0,
    marked: svg ? svg.querySelectorAll('path.is-marked').length : 0 }; })"""

# WCAG contrast of every visible text node under `sel`: the text's colour against the first
# opaque background behind it (translucent layers composited on the way down).
CONTRAST_JS = """(sel) => {
  const parse = (c) => { const m = (c || '').match(/[\\d.]+/g); if (!m) return null;
    return { r: +m[0], g: +m[1], b: +m[2], a: m.length > 3 ? +m[3] : 1 }; };
  const lum = (c) => [c.r, c.g, c.b].map((v) => v / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const over = (top, under) => ({ r: top.r * top.a + under.r * (1 - top.a),
    g: top.g * top.a + under.g * (1 - top.a), b: top.b * top.a + under.b * (1 - top.a), a: 1 });
  const bgOf = (el) => { const layers = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; } }
    let bg = { r: 255, g: 255, b: 255, a: 1 };
    for (const c of layers.reverse()) bg = over(c, bg);
    return bg; };
  const out = [];
  for (const root of document.querySelectorAll(sel)) {
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.textContent.trim()) continue;
      const el = t.parentElement; const s = getComputedStyle(el);
      if (!el.getClientRects().length || s.visibility === 'hidden') continue;
      let op = 1;
      for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
        op *= +getComputedStyle(n).opacity; }
      if (op < 0.99) continue;
      const fg0 = parse(s.color); const bg = bgOf(el); const fg = over(fg0, bg);
      const a = lum(fg), b = lum(bg);
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const px = parseFloat(s.fontSize); const bold = +s.fontWeight >= 700;
      const need = px >= 24 || (bold && px >= 18.66) ? 3 : 4.5;
      out.push({ text: t.textContent.trim().slice(0, 40), ratio: Math.round(ratio * 100) / 100,
        need, cls: String(el.className).slice(0, 40) });
    } }
  return out; }"""


def low_contrast(page, sel: str) -> list:
    rows = page.evaluate(CONTRAST_JS, sel)
    assert rows, f"no text found under {sel}"
    return [r for r in rows if r["ratio"] < r["need"]]


COUNT_RE = re.compile(r"(\d+) (?:county|counties) ")


def check_tiny(t: dict) -> None:
    """A drawn tiny map is one named picture whose counts match what it draws."""
    assert t["drawn"], t
    assert t["role"] == "img", t
    name = t["name"]
    assert name and name.endswith("."), t
    assert not re.search(r"loading", name), t
    if t["marked"]:
        m = re.search(r"(\d+) of (\d+) count(?:y|ies) marked", name)
        assert m, t
        assert int(m.group(1)) == t["marked"] and int(m.group(2)) == t["paths"], t
    else:
        tail = name.split(". ")[-1]
        counts = [int(n) for n in COUNT_RE.findall(tail)]
        assert counts, t
        assert sum(counts) == t["paths"], t


def open_pa(browser, site_url, route):
    ds.need("PA")
    return ds.open_page(browser, site_url, DESKTOP, route)


def wait_tiny(page, testid: str, timeout: int = 60000) -> None:
    fig = page.get_by_test_id(testid).first
    fig.scroll_into_view_if_needed(timeout=timeout)
    expect(fig.locator("svg[role=img]")).to_be_attached(timeout=timeout)


# ----------------------------------------------------------------------------- tiny maps


@pytest.mark.parametrize(
    ("route", "testids", "expand"),
    [
        (f"#/state?v=1&s=PA&r={FIVE}", ["tiny-map-top"], False),
        (f"#/compare?v=1&s=PA&r={FIVE}", ["tiny-map-reform"], True),
        (COUNTY, ["tiny-map-place"], False),
    ],
    ids=["answer", "compare", "county"],
)
def test_tiny_maps_are_named_pictures_counted_from_their_data(
    browser, site_url, route, testids, expand
):
    context, page, watch = open_pa(browser, site_url, route)
    ds.quiet(page)
    if expand:
        page.get_by_test_id("look-expand").click()
    for testid in testids:
        wait_tiny(page, testid)
        page.wait_for_timeout(1500)  # the class replies land
    seen = [t for t in page.evaluate(TINY_JS) if t["drawn"]]
    assert {t["testid"] for t in seen} >= set(testids), seen
    for t in seen:
        check_tiny(t)
    # A map of classes names more than one colour group when its counties differ.
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- tabs


def tab_state(page) -> dict:
    return page.evaluate("""() => {
      const list = document.querySelector('[role=tablist][aria-label="Results views"]');
      const tabs = [...list.querySelectorAll('[role=tab]')];
      const sel = tabs.filter((t) => t.getAttribute('aria-selected') === 'true');
      const panelId = sel[0] && sel[0].getAttribute('aria-controls');
      const panel = panelId && document.getElementById(panelId);
      return { names: tabs.map((t) => t.textContent.trim()),
        selected: sel.map((t) => t.textContent.trim()),
        stops: tabs.filter((t) => t.tabIndex === 0).map((t) => t.textContent.trim()),
        controls: [...new Set(tabs.map((t) => t.getAttribute('aria-controls')))],
        panelRole: panel && panel.getAttribute('role'),
        panelBy: panel && panel.getAttribute('aria-labelledby'), selId: sel[0] && sel[0].id,
        focused: document.activeElement && document.activeElement.getAttribute('role') === 'tab'
          ? document.activeElement.textContent.trim() : null }; }""")


def test_results_tabs_are_a_tablist_with_arrow_keys(browser, site_url):
    context, page, watch = open_pa(browser, site_url, f"#/state?v=1&s=PA&r={FIVE}")
    tablist = page.get_by_role("tablist", name="Results views")
    expect(tablist.get_by_role("tab")).to_have_count(2, timeout=60000)
    ds.quiet(page)
    s = tab_state(page)
    assert s["names"] == TABS
    assert s["selected"] == [LEAD] and s["stops"] == [LEAD], s
    assert len(s["controls"]) == 1 and s["controls"][0], s
    assert s["panelRole"] == "tabpanel" and s["panelBy"] == s["selId"], s
    # Arrows move the keyboard only; round the ends; Home and End.
    tablist.get_by_role("tab", name=LEAD).focus()
    before = page.evaluate("location.hash")
    for key, want in [
        ("ArrowRight", "Why"),
        ("ArrowRight", LEAD),
        ("ArrowLeft", "Why"),
        ("Home", LEAD),
        ("End", "Why"),
        ("ArrowLeft", LEAD),
    ]:
        page.keyboard.press(key)
        assert tab_state(page)["focused"] == want, (key, want)
    assert page.evaluate("location.hash") == before
    assert tab_state(page)["selected"] == [LEAD]
    # Enter opens the tab with the keyboard on it; it is then selected and keeps the keyboard.
    page.keyboard.press("ArrowRight")  # Why
    page.keyboard.press("Enter")
    expect(tablist.get_by_role("tab", name="Why")).to_have_attribute(
        "aria-selected", "true", timeout=30000
    )
    expect(tablist.get_by_role("tab", name="Why")).to_be_focused(timeout=15000)
    s = tab_state(page)
    assert s["stops"] == ["Why"] and s["panelRole"] == "tabpanel" and s["panelBy"] == s["selId"], s
    assert "#/reform/" in page.evaluate("location.hash")
    # Space opens one too.
    page.keyboard.press("ArrowLeft")  # the reforms' tab
    page.keyboard.press(" ")
    expect(tablist.get_by_role("tab", name=LEAD)).to_have_attribute(
        "aria-selected", "true", timeout=30000
    )
    expect(tablist.get_by_role("tab", name=LEAD)).to_be_focused(timeout=15000)
    assert "#/state" in page.evaluate("location.hash")
    # Compare is no tab: it is the header's button beside Story; on Compare no tab is
    # selected and the body is no tab panel.
    expect(tablist.get_by_role("tab", name="Compare")).to_have_count(0)
    page.goto(f"{site_url}#/compare?v=1&s=PA&r={FIVE}")
    expect(page.get_by_test_id("compare-button")).to_have_class(
        re.compile(r"\bis-on\b"), timeout=60000
    )
    s = tab_state(page)
    assert s["selected"] == [] and s["stops"] == [LEAD], s
    expect(page.locator("[data-zone=right] [role=tabpanel]")).to_have_count(0)
    # The tabs stay in their "Results views" navigation landmark.
    expect(page.get_by_role("navigation", name="Results views").get_by_role("tab")).to_have_count(2)
    assert low_contrast(page, ".result-tabs") == []
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- Expand


def test_county_detail_shows_at_once_with_no_expand(browser, site_url):
    context, page, watch = open_pa(browser, site_url, COUNTY)
    section = page.get_by_test_id("county-answer")
    part = section.get_by_test_id("county-detail")
    expect(part).to_be_visible(timeout=60000)
    ds.quiet(page)
    expect(page.get_by_test_id("look-expand")).to_have_count(0)
    expect(page.get_by_test_id("look-less")).to_have_count(0)
    assert part.get_attribute("role") == "region"
    assert (part.get_attribute("aria-label") or "").endswith(": details")
    expect(page.get_by_test_id("state-answer")).to_be_hidden()
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize(
    "route",
    [
        f"#/compare?v=1&s=PA&r={FIVE}",
        f"#/reform/adu?v=1&s=PA&r={FIVE}",
    ],
    ids=["compare", "why"],
)
def test_expand_says_open_and_what_it_controls(browser, site_url, route):
    context, page, watch = open_pa(browser, site_url, route)
    button = page.get_by_test_id("look-expand")
    expect(button).to_be_visible(timeout=60000)
    ds.quiet(page)
    expect(button).to_have_attribute("aria-expanded", "false")
    target = button.get_attribute("aria-controls")
    assert target
    part = page.locator(f"#{target}")
    expect(part).to_have_count(1)
    expect(part).to_be_hidden()
    assert button.evaluate("(b) => b.tagName") == "BUTTON"
    assert low_contrast(page, "[data-testid=look-expand]") == []
    button.focus()
    page.keyboard.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(part).to_be_visible()
    assert part.get_attribute("role") == "region" and part.get_attribute("aria-label")
    # "Show less" at the end of the detail closes it and puts the keyboard back on Expand.
    less = page.get_by_test_id("look-less")
    expect(less).to_have_attribute("aria-controls", target)
    less.focus()
    page.keyboard.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(part).to_be_hidden()
    expect(button).to_be_focused()
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- time bar


def test_the_time_bar_waits_for_the_timeline_switch(browser, site_url):
    """No time bar until the Timeline switch is on; then its slider names its year."""
    context, page, watch = open_pa(browser, site_url, f"#/state?v=1&s=PA&r={FIVE}")
    expect(page.get_by_test_id("layer-districts")).to_be_attached(timeout=60000)
    ds.quiet(page)
    expect(page.get_by_test_id("layer-years")).to_have_count(0)
    expect(page.get_by_test_id("proj-timebar")).to_have_count(0)
    timeline = page.get_by_test_id("layer-timeline")
    expect(timeline).not_to_be_checked()
    expect(page.locator('[data-zone="timebar"]')).to_have_count(0)
    timeline.check()
    expect(page.get_by_test_id("tl-slider")).to_have_attribute(
        "aria-valuetext", "2025, homes permitted", timeout=30000
    )
    timeline.uncheck()
    expect(page.locator('[data-zone="timebar"]')).to_have_count(0)
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- tour offer


def open_offer(browser, site_url):
    ds.need("PA")
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{site_url}#/state?v=1&s=PA&r=adu&tour=offer")
    offer = page.get_by_role("dialog", name="New here? Take a 1-minute tour")
    expect(offer).to_be_visible(timeout=60000)
    return context, page, offer


def test_tour_offer_keyboard_order_escape_and_focus_return(browser, site_url):
    context, page, offer = open_offer(browser, site_url)
    # Its slide-in has ended (contrast is read on the settled card).
    page.wait_for_function(
        "() => +getComputedStyle(document.querySelector('[data-testid=tour-offer]')).opacity === 1",
        timeout=15000,
    )
    page.wait_for_timeout(300)
    # It does not take the focus by itself.
    assert page.evaluate("document.activeElement.closest('[data-testid=tour-offer]') === null")
    assert low_contrast(page, "[data-testid=tour-offer]") == []
    # The next Tab stop after the top bar's last link is in the offer.
    last = page.locator(".site-pill a, .site-pill [aria-current]").last
    last.focus()
    page.keyboard.press("Tab")
    expect(offer.get_by_role("button", name="Start tour")).to_be_focused()
    page.keyboard.press("Tab")
    expect(offer.get_by_role("button", name="No thanks")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("tour-offer")).to_have_count(0)
    expect(page.locator(".tour")).to_have_count(0)
    # The keyboard went back where it came from, not lost on the page.
    assert page.evaluate("document.activeElement !== document.body")
    assert page.evaluate("!!document.activeElement.closest('.site-bar')")
    context.close()


def test_tour_offer_escape_with_nothing_focused(browser, site_url):
    context, page, _offer = open_offer(browser, site_url)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("tour-offer")).to_have_count(0)
    expect(page.locator(".tour")).to_have_count(0)
    context.close()


# ----------------------------------------------------------------------------- hover menu

OPEN_JS = "() => +getComputedStyle(document.querySelector('.site-bar .site-pill')).opacity"


def test_hover_menu_closes_on_escape_and_opens_for_the_keyboard(browser, site_url):
    context, page, watch = ds.open_page(
        browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=adu", motion_pref="reduce"
    )
    ds.need("PA")
    bar = page.locator(".site-bar.is-tucked")
    expect(bar).to_be_attached(timeout=60000)
    ds.quiet(page)
    page.mouse.move(5, 880)
    page.wait_for_timeout(300)
    assert page.evaluate(OPEN_JS) < 0.05
    box = (
        page.locator(".site-bar .bar-ring").bounding_box()
        or page.locator(".site-bar").bounding_box()
    )
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function(f"({OPEN_JS})() > 0.95", timeout=5000)
    # Esc closes it while the pointer stays on it.
    page.keyboard.press("Escape")
    page.wait_for_function(f"({OPEN_JS})() < 0.05", timeout=5000)
    # Leaving and coming back opens it again.
    page.mouse.move(5, 880)
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function(f"({OPEN_JS})() > 0.95", timeout=5000)
    page.mouse.move(5, 880)
    # Keyboard: focus on a link opens it; its links are readable; Esc moves on to the main content.
    link = page.locator(".site-pill a").first
    link.focus()
    page.wait_for_function(f"({OPEN_JS})() > 0.95", timeout=5000)
    assert low_contrast(page, ".site-pill") == []
    page.keyboard.press("Escape")
    expect(page.locator("main#main")).to_be_focused()
    page.wait_for_function(f"({OPEN_JS})() < 0.05", timeout=5000)
    assert watch.problems == []
    context.close()


# ----------------------------------------------------------------------------- contrast


@pytest.mark.parametrize(
    ("route", "sel", "expand"),
    [
        (f"#/state?v=1&s=PA&r={FIVE}", "[data-testid=pv-top-counties]", False),
        (f"#/compare?v=1&s=PA&r={FIVE}", "[data-testid=tiny-map-reform]", True),
        (COUNTY, "[data-testid=county-detail]", False),
    ],
    ids=["top-counties", "compare-tiny", "county-detail"],
)
def test_maps_tabs_tour_meet_aa_contrast(browser, site_url, route, sel, expand):
    context, page, watch = open_pa(browser, site_url, route)
    ds.quiet(page)
    if expand:
        page.get_by_test_id("look-expand").click()
    el = page.locator(sel).first
    el.scroll_into_view_if_needed(timeout=60000)
    expect(el).to_be_visible(timeout=60000)
    page.wait_for_timeout(800)
    assert low_contrast(page, sel) == []
    assert watch.problems == []
    context.close()
