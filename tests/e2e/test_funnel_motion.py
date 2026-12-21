"""End-to-end: the Reform screen's funnel builds, the tornado grows, Compare's pair animates.

The static site with the committed exports (``web/public/data``), Pennsylvania and Oregon, at
1440 x 900 and 390 x 844, right panel Expanded:

- Funnel tab: one row per step of the saved run, in order, each with the engine's label and
  text; the last range row is the headline record (same P10, P50 and P90); the row the run
  flags ``headline`` carries the mark and no other row does; the lots and homes scales are
  named; the step the map reply names as the binding constraint carries its mark and flashes
  once (600 ms); the bars build top to bottom (320 ms each, 90 ms apart); on the phone each
  bar is at least 28 px tall.
- Why and limits tab: each tornado row grows from the centre tick (320 ms, 50 ms apart) and
  the tick sits at the all-central value.
- Reduced motion: no animation runs 100 ms after a tab opens or the scenario changes, and the
  final text is there in the first frame.
- A scenario change (ADU alone to all five) keeps the summed layout shift at most 0.02 on the
  Reform screen's Funnel tab and on Compare.
- Compare: the share of paired draws on the split bar is the ranking file's ``share_text``, the
  sentence beneath is the pair's own ``text``, the fill is the pair's share, and the flip
  points are the file's words.
"""

from __future__ import annotations

import functools
import itertools
import math
import os
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_motion import SHIFT_JS, serve
from test_shell import DESKTOP, PHONE, QuietHandler, Watch, vite_build

from visionhousing.export_static import read_saved

browser = shell.browser

WEB = shell.WEB
DATA = WEB / "public" / "data"
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
WIDE_KEY = "visionhousing.panel.wide"
CLS_LIMIT = 0.02
STATES = ("PA", "OR")
SIZES = {"desktop": DESKTOP, "phone": PHONE}
# Every script-started animation, recorded as it starts: [target class, duration].
PLAYED_JS = """
window.__played = [];
const plainAnimate = Element.prototype.animate;
Element.prototype.animate = function (k, o) {
  const cn = this.className;
  window.__played.push([String(cn && cn.baseVal !== undefined ? cn.baseVal : cn),
    typeof o === 'object' ? o.duration : o]);
  return plainAnimate.call(this, k, o); };
window.__starts2 = [];
document.addEventListener('animationstart', (e) => {
  const cn = e.target.className;
  window.__starts2.push([String(cn && cn.baseVal !== undefined ? cn.baseVal : cn), e.animationName,
    e.target.closest('#funnel .funnel-step') ? [...e.target.closest('li').parentElement.children]
      .indexOf(e.target.closest('li')) : -1, e.timeStamp]);
}, true);
"""
# Each element's declared animation (name, delay ms, duration ms) under a selector.
DECLARED_JS = """(sel) => [...document.querySelectorAll(sel)].map((e) => {
  const s = getComputedStyle(e);
  return [s.animationName, Math.round(parseFloat(s.animationDelay) * 1000),
          Math.round(parseFloat(s.animationDuration) * 1000)]; })"""
# Animations running in the parts this file checks (the funnel, the drivers, the pair box);
# the tabs' own hover and colour fades and the other cards are checked by their own tests.
RIGHT_ANIMS = """() => document.getAnimations().filter((a) => a.effect && a.effect.target
  && a.effect.target.closest && a.effect.target.closest('#funnel, #drivers, .pair-box'))
  .map((a) => [a.animationName || a.transitionProperty || 'script',
               String(a.effect.target.className).slice(0, 40)])"""
OWN_TEXT = """(el) => { const c = el.cloneNode(true);
  c.querySelectorAll('.tick-roll').forEach((n) => n.remove()); return c.textContent.trim(); }"""


@pytest.fixture(scope="module")
def site_url(tmp_path_factory) -> Iterator[str]:
    for st in STATES:
        if not (DATA / st / "runs" / "adu.json").is_file():
            pytest.skip(f"no committed export for {st} in web/public/data")
    dist = vite_build("build:static", tmp_path_factory.mktemp("dist-funnel"))
    server, url = serve(functools.partial(QuietHandler, directory=str(dist)))
    yield url
    server.shutdown()
    server.server_close()


def shoot(page, name: str) -> None:
    """A screenshot when VH_SHOTS names a folder (none by default)."""
    folder = os.environ.get("VH_SHOTS")
    if folder:
        page.screenshot(path=str(Path(folder) / f"{name}.png"))


def run_of(st: str, name: str) -> dict:
    return read_saved(DATA / st / "runs" / f"{name}.json")


def map_of(st: str, name: str) -> dict:
    return read_saved(DATA / st / "maps" / f"{name}.json")


def ranking(st: str) -> dict:
    return read_saved(DATA / st / "comparisons" / "ranking.json")["ranking"]


def step_text(step: dict) -> str:
    sh = step["shown"]
    return f"{sh['p10']} to {sh['p90']}" if "p10" in sh else sh["value"]


def open_page(browser, size: dict, motion: str = "no-preference"):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion
    )
    context.add_init_script(f"try {{ sessionStorage.setItem('{WIDE_KEY}', '1'); }} catch (e) {{}}")
    context.add_init_script(SHIFT_JS)
    context.add_init_script(PLAYED_JS)
    page = context.new_page()
    return context, page


def open_reform(page, url: str, st: str, reform: str = "adu", reforms: str = "adu") -> None:
    page.goto(f"{url}#/reform/{reform}?v=1&s={st}&r={reforms}")
    expect(page.locator(".lead-number").first).to_be_visible(timeout=60000)
    page.wait_for_load_state("networkidle")


# The old tab names and the jump links of How it works ("Why") that replaced them.
WHY_PARTS = {"Funnel": "Steps", "Why and limits": "Drivers and limits"}


def open_tab(page, name: str) -> None:
    """Bring a part of Why into view (its jump link; the parts were tabs before)."""
    page.locator(".why-jump").get_by_role(
        "link", name=WHY_PARTS.get(name, name), exact=True
    ).click()


def funnel_rows(page) -> list[dict]:
    return page.evaluate(
        """(own) => { own = eval(own);
          return [...document.querySelectorAll('#funnel .funnel-step')].map((li) => ({
            label: li.querySelector('.funnel-label').textContent.trim(),
            value: own(li.querySelector('.funnel-value .num-btn .tick')
                       || li.querySelector('.funnel-value .value')),
            ref: li.dataset.ref,
            head: Boolean(li.querySelector('[data-testid=funnel-headline-mark]')),
            binding: Boolean(li.querySelector('[data-testid=funnel-binding-mark]')),
            scale: (li.querySelector('[data-testid=funnel-scale]') || {}).textContent || '',
            bar: (li.querySelector('.funnel-value .range') || { getBoundingClientRect:
              () => ({ height: 0 }) }).getBoundingClientRect().height,
          })); }""",
        OWN_TEXT,
    )


def played(page, name: str) -> None:
    """Wait (up to 5 s) until a script animation on ``name`` has started.

    It starts from an IntersectionObserver once the part is in view, which a busy machine can
    hold back past a fixed short wait; the caller then checks it started exactly once.
    """
    page.wait_for_function(
        "(n) => window.__played.some(([c]) => c.includes(n))", arg=name, timeout=5000
    )


ANIMS_JS = """(sel) => document.getAnimations()
  .filter((a) => a.effect && a.effect.target && a.effect.target.matches(sel))
  .map((a) => ({ delay: a.effect.getTiming().delay, duration: a.effect.getTiming().duration,
                 state: a.playState }))"""


CASES = [(st, sz) for st in STATES for sz in SIZES]


@pytest.mark.parametrize(("st", "size"), CASES, ids=[f"{s}-{z}" for s, z in CASES])
def test_funnel_rows_are_the_engine_text_and_build_in_order(browser, site_url, st, size):
    context, page = open_page(browser, SIZES[size])
    watch = Watch(page, site_url)
    open_reform(page, site_url, st)
    reply = run_of(st, "adu")
    steps = reply["explanation"]["funnels"]["adu"]["steps"]
    # The bars build when the tab opens (a hidden panel runs no animation).
    open_tab(page, "Funnel")
    expect(page.locator("#funnel .funnel-step")).to_have_count(len(steps))
    rows = funnel_rows(page)
    # One row per step, in order, with the engine's label and text.
    assert [r["label"] for r in rows] == [s["label"]["text"] for s in steps]
    assert [r["value"] for r in rows] == [step_text(s) for s in steps]
    assert [r["ref"] for r in rows] == [s["ref"] for s in steps]
    # Build order: top to bottom, 320 ms each, 90 ms apart; each bar starts after the one above.
    ranged = [s for s in steps if s["kind"] == "range"]
    declared = page.evaluate(DECLARED_JS, "#funnel .range-band")
    want = [["bar-in", 90 * min(i, 8), 320] for i, s in enumerate(steps) if s["kind"] == "range"]
    assert declared == want, declared
    page.wait_for_timeout(1200)
    starts = [x for x in page.evaluate("window.__starts2") if "range-band" in x[0] and x[2] >= 0]
    rows_started = [x[2] for x in starts if x[1] == "bar-in"]
    assert rows_started == [i for i, s in enumerate(steps) if s["kind"] == "range"], starts
    times = [x[3] for x in starts if x[1] == "bar-in"]
    # Bars that start in the same frame carry event times up to a few tenths of a ms apart, in
    # either order (the browser coarsens the clock), so "after" allows 1 ms.
    assert all(t2 >= t1 - 1 for t1, t2 in itertools.pairwise(times)), times
    # The last range row is the headline record (same P10, P50, P90 as the reform's added).
    added = reply["reform_results"]["adu"]["added"]
    last = ranged[-1]
    for q in ("p10", "p50", "p90"):  # the engine's own test: equal up to float noise
        assert math.isclose(last[q], added[q], rel_tol=1e-9, abs_tol=1e-9), (q, last, added)
    # The headline mark follows the engine's flag, and only it.
    assert [r["head"] for r in rows] == [s.get("headline") is True for s in steps]
    # The two scales are named: lots first, then homes.
    scales = [r["scale"] for r in rows if r["scale"]]
    assert scales == ["Scale: lots", "Scale changes: now homes, not lots."], scales
    # The binding constraint: the row whose step the map reply names.
    binding = map_of(st, "adu")["decision"]["binding"]["binding"]
    want = (binding.get("to_label") or binding.get("step")).lower()
    names = [s["name"].split(" (")[0].lower() for s in reply["reform_results"]["adu"]["steps"]]
    marked = [i for i, r in enumerate(rows) if r["binding"]]
    assert marked == [names.index(want)], (marked, want)
    # The binding row flashes once (600 ms) when it is in view.
    page.locator("#funnel .funnel-step.is-binding").scroll_into_view_if_needed()
    played(page, "funnel-flash")
    page.wait_for_timeout(300)
    flash = [d for c, d in page.evaluate("window.__played") if "funnel-flash" in c]
    assert flash == [600], flash
    page.wait_for_timeout(2000)
    # The flash waits for the build (its delay) and a busy runner can start it late: wait for
    # every funnel animation to end, then check none is left and the flash played only once.
    page.wait_for_function(
        f"(sel) => ({ANIMS_JS})(sel).length === 0", arg="#funnel *", timeout=15000
    )
    assert page.evaluate(ANIMS_JS, "#funnel *") == []
    flash = [d for c, d in page.evaluate("window.__played") if "funnel-flash" in c]
    assert flash == [600], flash
    if size == "phone":
        assert min(r["bar"] for r, s in zip(rows, steps, strict=True) if s["kind"] == "range") >= 28
    shoot(page, f"funnel-{st}-{SIZES[size]['width']}")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", STATES)
def test_tornado_grows_from_the_centre(browser, site_url, st):
    context, page = open_page(browser, DESKTOP)
    watch = Watch(page, site_url)
    open_reform(page, site_url, st)
    drivers = run_of(st, "adu")  # the saved run holds the drivers
    items = drivers["explanation"]["drivers"]["adu"]["items"]
    open_tab(page, "Why and limits")
    expect(page.locator(".tornado-row")).to_have_count(len(items), timeout=60000)
    n = min(len(items), 12)
    declared = page.evaluate(DECLARED_JS, ".tornado-grow")
    assert declared[:n] == [["tornado-out", 50 * min(i, 8), 320] for i in range(n)], declared
    assert all(d[0] == "none" for d in declared[n:]), declared
    got = page.evaluate("""() => [...document.querySelectorAll('.tornado-row')].map((r) => {
      const g = r.querySelector('.tornado-grow'), m = r.querySelector('.tornado-mid');
      return { label: r.querySelector('.tornado-label').textContent.trim(),
               c: g.style.getPropertyValue('--c'), x: m.style.getPropertyValue('--x'),
               origin: getComputedStyle(g).transformOrigin.split(' ')[0],
               w: g.getBoundingClientRect().width }; })""")
    assert [g["label"] for g in got] == [f"{x['rank']}. {x['label']}" for x in items]
    for g in got:
        # The bars grow from the centre tick: the tick's place is the grow origin.
        assert g["c"] == g["x"], g
    page.wait_for_timeout(1500)
    got = page.evaluate("""() => [...document.querySelectorAll('.tornado-row')].map((r) => {
      const g = r.querySelector('.tornado-grow');
      return [parseFloat(getComputedStyle(g).transformOrigin), g.getBoundingClientRect().width,
              parseFloat(g.style.getPropertyValue('--c'))]; })""")
    for origin, width, c in got:
        assert abs(origin - width * c / 100) < 1.5, (origin, width, c)
    assert page.evaluate(ANIMS_JS, ".tornado *, .tornado-grow") == []
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", STATES)
def test_reduced_motion_lands_final(browser, site_url, st):
    context, page = open_page(browser, DESKTOP, motion="reduce")
    watch = Watch(page, site_url)
    open_reform(page, site_url, st)
    steps = run_of(st, "adu")["explanation"]["funnels"]["adu"]["steps"]
    first = page.evaluate(
        """(own) => new Promise((done) => { own = eval(own);
          [...document.querySelectorAll('.why-jump a')]
            .find((t) => t.textContent.trim() === 'Steps').click();
          requestAnimationFrame(() => done([...document.querySelectorAll('#funnel .funnel-step')]
            .map((li) => own(li.querySelector('.funnel-value .num-btn .tick')
                             || li.querySelector('.funnel-value .value'))))); })""",
        OWN_TEXT,
    )
    assert first == [step_text(s) for s in steps]
    page.wait_for_timeout(100)
    assert page.evaluate(RIGHT_ANIMS) == []
    # A scenario change: nothing runs 100 ms after the new reply lands.
    page.evaluate(f"location.hash = '#/reform/adu?v=1&s={st}&r={','.join(PACKAGE)}'")
    page.wait_for_load_state("networkidle")
    expect(page.locator("#funnel .funnel-step")).to_have_count(len(steps))
    page.wait_for_timeout(100)
    assert page.evaluate(RIGHT_ANIMS) == []
    open_tab(page, "Why and limits")
    page.wait_for_timeout(100)
    assert page.evaluate(RIGHT_ANIMS) == []
    # Compare: the split bar is full at once, with the engine's share text.
    pair = leading_pair(ranking(st))
    page.goto(f"{site_url}#/compare?v=1&s={st}&r={','.join(PACKAGE)}")
    expect(page.locator("[data-testid=pair-share-text]").first).to_have_text(pair["share_text"])
    page.locator(".pair-split").first.scroll_into_view_if_needed()
    page.wait_for_timeout(100)
    assert page.evaluate(RIGHT_ANIMS) == []
    assert page.evaluate("window.__played") == []
    assert watch.problems == []
    context.close()


def shift_after(page, hash_: str) -> float:
    page.evaluate("window.__shifts = []")
    page.evaluate(f"location.hash = '{hash_}'")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    return sum(v for _, v in page.evaluate("window.__shifts"))


SHIFT_CASES = [(st, sz) for st in STATES for sz in SIZES]


@pytest.mark.perf_budget
@pytest.mark.parametrize(("st", "size"), SHIFT_CASES, ids=[f"{s}-{z}" for s, z in SHIFT_CASES])
def test_scenario_change_keeps_still(browser, site_url, st, size):
    context, page = open_page(browser, SIZES[size])
    watch = Watch(page, site_url)
    # Reform screen, Funnel tab open: ADU alone to all five.
    open_reform(page, site_url, st)
    open_tab(page, "Funnel")
    page.wait_for_timeout(1500)
    before = funnel_rows(page)
    cls = shift_after(page, f"#/reform/adu?v=1&s={st}&r={','.join(PACKAGE)}")
    assert cls <= CLS_LIMIT, f"reform funnel: layout shift {cls:.4f}"
    assert [r["value"] for r in funnel_rows(page)] == [r["value"] for r in before]
    # Compare: ADU alone to all five.
    page.goto(f"{site_url}#/compare?v=1&s={st}&r=adu")
    expect(page.locator("[data-testid=pair-plain]").first).to_be_visible(timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    cls = shift_after(page, f"#/compare?v=1&s={st}&r={','.join(PACKAGE)}")
    assert cls <= CLS_LIMIT, f"compare: layout shift {cls:.4f}"
    assert watch.problems == []
    context.close()


def leading_pair(rank: dict) -> dict:
    skip = {u["reform"] for u in rank.get("not_measured") or []}
    order = [k for k in rank["benchmark"]["order"] if k not in skip]
    return next(p for p in rank["pairs"] if p["higher"] == order[0] and p["lower"] == order[1])


@pytest.mark.parametrize(("st", "size"), CASES, ids=[f"{s}-{z}" for s, z in CASES])
def test_compare_share_is_the_ranking_text(browser, site_url, st, size):
    context, page = open_page(browser, SIZES[size])
    watch = Watch(page, site_url)
    rank = ranking(st)
    pair = leading_pair(rank)
    page.goto(f"{site_url}#/compare?v=1&s={st}&r={','.join(PACKAGE)}")
    box = page.locator("[data-testid=pair-line]").first
    expect(box).to_be_visible(timeout=60000)
    # The share fills when the bar comes into view (520 ms).
    box.locator(".pair-split").scroll_into_view_if_needed()
    played(page, "pair-split-grow")
    page.wait_for_timeout(100)
    fill = [d for c, d in page.evaluate("window.__played") if "pair-split-grow" in c]
    assert fill == [520], fill
    expect(box.locator("[data-testid=pair-share-text]")).to_have_text(pair["share_text"])
    # The server's sentence and the flip points sit in Expand, one level (no fold inside).
    shell.open_expand(page)
    expect(page.get_by_test_id("cmp-detail")).to_have_count(0)
    more = page.get_by_test_id("pair-detail")
    expect(more.locator("[data-testid=pair-line-text]")).to_have_text(pair["text"])
    s = box.locator(".pair-split-fill").evaluate(
        "(e) => parseFloat(e.style.getPropertyValue('--s'))"
    )
    assert abs(s - pair["share_draws_higher_adds_more"]) < 1e-4
    # The tick at one half.
    half = box.locator(".pair-split-half").evaluate(
        """(e) => { const t = e.parentElement.getBoundingClientRect();
          const r = e.getBoundingClientRect();
          return (r.left + r.width / 2 - t.left) / t.width; }"""
    )
    assert abs(half - 0.5) < 0.01
    pts = [
        f["text"]
        for f in rank.get("flip_points") or []
        if {f["leader"], f["other"]} == {pair["higher"], pair["lower"]}
    ][:4]
    if pts:
        expect(more.locator("[data-testid=pair-flip-points] li")).to_have_text(pts)
    page.wait_for_timeout(1500)
    assert page.evaluate(ANIMS_JS, ".pair-split *, .pair-split-grow") == []
    shoot(page, f"compare-{st}-{SIZES[size]['width']}")
    assert watch.problems == []
    context.close()


def test_not_measured_is_listed_apart():
    """Bars list a reform not measured after the measured ones; the pair never holds it."""
    src = (WEB / "js" / "screens" / "compare.js").read_text()
    assert re.search(r"filter\(\(r\) => r\.nm && !r\.hidden\)\]", src)
    for st in STATES:
        rank = ranking(st)
        pair = leading_pair(rank)
        skip = {u["reform"] for u in rank.get("not_measured") or []}
        assert not {pair["higher"], pair["lower"]} & skip
