"""End-to-end: the shared motion helpers and the chart transitions keep the motion rules.

Two parts.

A small lab page loads ``web/js/ui/motion.js`` and ``web/js/ui/charts.js`` as they are (an
import map points at the installed Preact and htm) and checks each helper:

- ``useGrow`` ends at scale 1 with nothing left on the element; ``useMorph`` ends with no
  transform left; neither leaves ``will-change`` behind;
- ``Ticker``: at every frame of a roll, the span's own text (its decorative roll layer aside)
  is the final text it was given;
- on a data change the charts move their marks with transform, opacity or SVG stroke only
  (``HBars`` fills, ``YearBars`` columns 40 ms apart, ``Donut`` arcs, ``Sparkline`` stroke,
  ``StepChart`` crossfade, ``RangeMini`` band and mark), and every move ends;
- ``stagger`` caps its steps at 8; ``Skeleton`` keeps its height and runs one light;
- with reduced motion nothing runs 100 ms after a change and the final state is there at once.

The static site with the committed exports (``web/public/data``) checks a real scenario
change, Pennsylvania and Oregon, ADU alone to all five, at 1440 x 900 and 390 x 844, in the
right panel's Preview and Expanded forms:

- the summed layout shift without recent input stays at most 0.02;
- the headline numbers are the saved run's text, string for string, and no frame shows any
  other text in their place;
- focus stays where it was;
- with reduced motion no animation runs 100 ms after the new numbers land, and they land final;
- on the phone with a 4x slower processor, no long task over 100 ms begins within 50 ms of an
  animation start (CPU throttling over the Chromium DevTools session).
"""

from __future__ import annotations

import functools
import json
import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, QuietHandler, Watch, vite_build

from visionhousing.export_static import read_saved

PREVIEW_PANEL = True  # the reader's default; the Expanded form is opened per test
METHOD_FOLDED = True

browser = shell.browser

WEB = shell.WEB
DATA = WEB / "public" / "data"
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
WIDE_KEY = "visionhousing.panel.wide"
CLS_LIMIT = 0.02
# Properties a helper or chart may move (height only through useHeightMorph, checked apart).
ALLOWED = {
    "transform",
    "opacity",
    "scale",
    "translate",
    "stroke-dasharray",
    "stroke-dashoffset",
    "stroke-width",
}

# ---------------------------------------------------------------------------------------------
# The lab page
# ---------------------------------------------------------------------------------------------

LAB_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Motion lab</title>
<script type="importmap">{"imports": {
  "preact": "/node_modules/preact/dist/preact.mjs",
  "preact/hooks": "/node_modules/preact/hooks/dist/hooks.mjs",
  "htm": "/node_modules/htm/dist/htm.mjs",
  "htm/preact": "/node_modules/htm/preact/index.mjs"
}}</script>
<link rel="stylesheet" href="/css/tokens.css">
<link rel="stylesheet" href="/css/app.css">
<link rel="stylesheet" href="/css/shell.css">
<style>body { margin: 0; padding: 16px; width: 360px; } .lab-row { display: flex; }
  .lab-bar { width: 200px; height: 10px; background: #888; }
  .lab-box { width: 40px; height: 20px; background: #888; }</style>
</head><body><div id="lab"></div>
<script type="module" src="/__lab.js"></script></body></html>"""

LAB_JS = """
import { html, render, useRef, useState } from "/js/lib/html.js";
import { useGrow, useMorph, Ticker, Skeleton, Stagger, useCrossfade } from "/js/ui/motion.js";
import { HBars, YearBars, Donut, Sparkline, StepChart, RangeMini } from "/js/ui/charts.js";

const years = (f) => [1, 2, 3, 4, 5].map((y) => {
  const [p10, p50, p90] = f(y);
  const shown = { p10: String(p10), p50: String(p50), p90: String(p90) };
  return { label: String(2020 + y), p10, p50, p90, shown };
});
const A = {
  key: "a", text: "1,970 to 9,030", left: 0,
  bars: [
    { key: "x", label: "One", value: 10, text: "10", cmpValue: 4 },
    { key: "y", label: "Two", value: 5, text: "5", cmpValue: 2 },
  ],
  years: years((y) => [y, 2 * y, 3 * y]),
  pie: [{ label: "P", value: 1, share: 0.25 }, { label: "Q", value: 3, share: 0.75 }],
  line: [{ label: "a", value: 1 }, { label: "b", value: 3 }, { label: "c", value: 2 }],
  steps: [{ label: "1", value: 0.9, text: "90%" }, { label: "2", value: 0.5, text: "50%" }],
  range: { p10: 10, p50: 30, p90: 60, shown: { p10: "10", p50: "30", p90: "60" } },
  fade: "first",
};
const B = {
  key: "b", text: "7,786 to 19,947", left: 120,
  bars: [
    { key: "x", label: "One", value: 4, text: "4", cmpValue: 9 },
    { key: "y", label: "Two", value: 9, text: "9", cmpValue: 1 },
  ],
  years: years((y) => [7 - y, 13 - 2 * y, 18 - 3 * y]),
  pie: [{ label: "P", value: 3, share: 0.6 }, { label: "Q", value: 2, share: 0.4 }],
  line: [{ label: "a", value: 3 }, { label: "b", value: 1 }, { label: "c", value: 4 }],
  steps: [{ label: "1", value: 0.7, text: "70%" }, { label: "2", value: 0.2, text: "20%" }],
  range: { p10: 40, p50: 70, p90: 95, shown: { p10: "40", p50: "70", p90: "95" } },
  fade: "second, a longer line that wraps onto more lines than the first one did here",
};

function Fade({ k }) {
  const f = useCrossfade(k);
  return html`<div class=${`lab-fade ${f.className}`} ref=${f.ref}><p>${k}</p></div>`;
}

function Lab() {
  const [s, set] = useState(A);
  window.__lab = { a: () => set(A), b: () => set(B) };
  const grow = useRef(null);
  const box = useRef(null);
  useGrow(grow, s.key);
  useMorph(box, s.key);
  return html`<div>
    <div class="lab-bar" id="grow" ref=${grow}></div>
    <div class="lab-row"><span style=${`display:inline-block;width:${s.left}px`}></span>
      <div class="lab-box" id="morph" ref=${box}></div></div>
    <p id="tick"><${Ticker} text=${s.text} /></p>
    <div id="hbars"><${HBars} title="Bars" items=${s.bars} /></div>
    <div id="years"><${YearBars} title="Years" items=${s.years} /></div>
    <div id="donut"><${Donut} title="Pie" items=${s.pie} /></div>
    <div id="spark"><${Sparkline} title="Line" points=${s.line} /></div>
    <div id="steps"><${StepChart} title="Steps" items=${s.steps} /></div>
    <div id="mini"><${RangeMini} n=${s.range} lo=${0} hi=${100} label="Range" /></div>
    <div id="fade"><${Fade} k=${s.fade} /></div>
    <div id="skel"><${Skeleton} lines=${3} height=${80} /></div>
    <${Stagger} as="ul" id="stag">${Array.from({ length: 14 }, (_, i) => html`<li>${i}</li>`)}<//>
  </div>`;
}
render(html`<${Lab} />`, document.getElementById("lab"));
window.__ready = true;
"""


class LabHandler(QuietHandler):
    """Serves web/ as it is, plus the lab page and its script."""

    def do_GET(self):  # noqa: N802 (the base class's name)
        pages = {"/__lab.html": ("text/html", LAB_HTML), "/__lab.js": ("text/javascript", LAB_JS)}
        if self.path in pages:
            kind, body = pages[self.path]
            data = body.encode()
            self.send_response(200)
            self.send_header("content-type", kind)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


def serve(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


@pytest.fixture(scope="module")
def lab_url() -> Iterator[str]:
    server, url = serve(functools.partial(LabHandler, directory=str(WEB)))
    yield url
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def site_url(tmp_path_factory) -> Iterator[str]:
    """The static build with the committed exports (Pennsylvania and Oregon among them)."""
    for st in ("PA", "OR"):
        if not (DATA / st / "runs" / "package.json").is_file():
            pytest.skip(f"no committed export for {st} in web/public/data")
    dist = vite_build("build:static", tmp_path_factory.mktemp("dist-motion"))
    server, url = serve(functools.partial(QuietHandler, directory=str(dist)))
    yield url
    server.shutdown()
    server.server_close()


def open_lab(browser, url: str, motion: str = "no-preference"):
    context = browser.new_context(viewport={"width": 420, "height": 2400}, reduced_motion=motion)
    page = context.new_page()
    watch = Watch(page, url)
    page.goto(f"{url}__lab.html")
    page.wait_for_function("window.__ready === true && document.querySelector('#stag li')")
    page.wait_for_timeout(1200)  # entry moves done
    return context, page, watch


# The properties moving now, per element class, from the page's own animation list.
RUNNING_JS = """() => document.getAnimations()
  .filter((a) => a.playState === 'running' || a.playState === 'pending')
  .map((a) => {
    const t = a.effect && a.effect.target;
    // A property moves when its keyframes differ (one held the same, like an origin, does not).
    const kf = a.effect.getKeyframes ? a.effect.getKeyframes() : [];
    const keys = [...new Set(kf.flatMap((k) => Object.keys(k)))]
      .filter((p) => !['offset', 'easing', 'composite', 'computedOffset'].includes(p));
    const moves = (p) => kf.length < 2 || new Set(kf.map((k) => String(k[p]))).size > 1;
    const props = a.transitionProperty ? [a.transitionProperty] : keys.filter(moves);
    const cn = t && t.className;
    const cls = t ? String(cn && cn.baseVal !== undefined ? cn.baseVal : cn) : '';
    return { cls, props: props.map((p) => p.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase())),
      name: a.animationName || a.transitionProperty || 'script',
      delay: a.effect.getTiming().delay, duration: a.effect.getTiming().duration };
  })"""


def test_lab_helpers_and_charts_move_and_end(browser, lab_url):
    context, page, watch = open_lab(browser, lab_url)
    page.evaluate("window.__lab.b()")
    page.wait_for_timeout(30)
    running = page.evaluate(RUNNING_JS)
    by = lambda part: [r for r in running if part in r["cls"]]  # noqa: E731
    # Each helper and chart started its move.
    assert any("lab-bar" in r["cls"] and "transform" in r["props"] for r in running), running
    assert any("lab-box" in r["cls"] and "transform" in r["props"] for r in running), running
    fills = [r for r in by("hbar-fill") if r["props"] == ["transform"]]
    assert len(fills) == 2 and all(r["duration"] == 420 for r in fills), fills
    assert [r for r in by("hbar-cmp") if r["props"] == ["transform"]], running
    years = sorted(r["delay"] for r in by("year-fill") if r["props"] == ["transform"])
    assert years == [0, 40, 80, 120, 160], years
    assert len([r for r in by("year-whisker") if r["props"] == ["transform"]]) == 5, running
    arcs = [r for r in by("donut-arc") if r["props"] == ["stroke-dasharray"]]
    assert len(arcs) == 2 and all(r["duration"] == 520 for r in arcs), arcs
    assert [r for r in by("spark-line") if r["name"] == "spark-draw" and r["duration"] == 520], (
        running
    )
    assert [r for r in by("xfade-old") if r["props"] == ["opacity"]], running
    assert [r for r in by("rm-band") if r["props"] == ["transform"]], running
    assert [r for r in by("rm-mid") if r["props"] == ["transform"]], running
    # Only transform, opacity and SVG stroke properties move (height: the crossfade's glide).
    for r in running:
        props = set(r["props"]) - ALLOWED
        if "xfade" in r["cls"]:
            props -= {"height", "min-height", "overflow"}
        if r["cls"].startswith("tick"):  # the existing glow of a changed number
            continue
        assert not props, r
    page.wait_for_timeout(1500)
    end = page.evaluate("""() => {
      const g = document.getElementById('grow'), m = document.getElementById('morph');
      const fill = [...document.querySelectorAll('#hbars .hbar-fill')]
        .map((e) => getComputedStyle(e).transform);
      return { anims: document.getAnimations().filter((a) => a.playState !== 'finished'
                 && !(a.effect.target && a.effect.target.closest
                      && a.effect.target.closest('#skel'))).length,
               grow: getComputedStyle(g).transform, growW: g.getBoundingClientRect().width,
               morph: getComputedStyle(m).transform, wc: [g.style.willChange, m.style.willChange],
               ghosts: document.querySelectorAll('.xfade-old').length, fill,
               band: document.querySelector('#mini .rm-band').getBoundingClientRect().toJSON(),
               svg: document.querySelector('#mini svg').getBoundingClientRect().toJSON() };
    }""")
    assert end["anims"] == 0, end
    assert end["grow"] == "none" and end["growW"] == 200, end  # scale 1: its own size
    assert end["morph"] == "none", end
    assert end["wc"] == ["", ""], end
    assert end["ghosts"] == 0, end
    assert end["fill"][0].startswith("matrix(0.444") and end["fill"][1].startswith("matrix(1,"), end
    # The small range bar's band spans P10 to P90 (40 to 95 of 100).
    band, svg = end["band"], end["svg"]
    assert abs((band["x"] - svg["x"]) / svg["width"] - 0.40) < 0.01, end
    assert abs(band["width"] / svg["width"] - 0.55) < 0.01, end
    assert watch.problems == []
    context.close()


def test_ticker_text_is_final_in_every_frame(browser, lab_url):
    context, page, watch = open_lab(browser, lab_url)
    frames = page.evaluate("""() => new Promise((done) => {
      const out = [];
      const span = () => document.querySelector('#tick .tick');
      const own = () => { const c = span().cloneNode(true);
        c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
        return [c.textContent, Boolean(span().querySelector('.tick-roll'))]; };
      window.__lab.b();
      const t0 = performance.now();
      const step = () => { out.push(own());
        if (performance.now() - t0 < 600) requestAnimationFrame(step); else done(out); };
      requestAnimationFrame(step);
    })""")
    texts = {t for t, _ in frames}
    assert texts == {"7,786 to 19,947"}, texts
    assert any(rolled for _, rolled in frames), "the digits did not roll"
    assert len(frames) > 10
    assert watch.problems == []
    context.close()


def test_stagger_caps_and_skeleton_holds_its_height(browser, lab_url):
    context, page, watch = open_lab(browser, lab_url)
    got = page.evaluate("""() => {
      const lis = [...document.querySelectorAll('#stag > li')];
      return { cls: document.getElementById('stag').className,
               i: lis.map((li) => li.style.getPropertyValue('--i')),
               delay: lis.map((li) => getComputedStyle(li).animationDelay),
               anim: lis.map((li) => getComputedStyle(li).animationName),
               skelH: document.querySelector('#skel .mskel').getBoundingClientRect().height,
               skelHidden: document.querySelector('#skel .mskel').getAttribute('aria-hidden'),
               skelAnims: document.querySelector('#skel .mskel')
                 .getAnimations({ subtree: true }).length };
    }""")
    assert got["cls"] == "stagger-list", got
    assert got["i"] == [str(min(i, 8)) for i in range(14)], got
    assert got["delay"][8] == got["delay"][11] == "0.48s", got
    assert got["anim"][12] == got["anim"][13] == "none", got
    assert got["skelH"] == 80 and got["skelHidden"] == "true", got
    assert got["skelAnims"] == 1, got
    assert watch.problems == []
    context.close()


def test_lab_reduced_motion_runs_nothing(browser, lab_url):
    context, page, watch = open_lab(browser, lab_url, motion="reduce")
    first = page.evaluate("""() => new Promise((done) => {
      window.__lab.b();
      requestAnimationFrame(() => done({
        tick: document.querySelector('#tick .tick').textContent,
        roll: document.querySelectorAll('.tick-roll').length,
        ghosts: document.querySelectorAll('.xfade-old').length }));
    })""")
    assert first == {"tick": "7,786 to 19,947", "roll": 0, "ghosts": 0}, first
    page.wait_for_timeout(100)
    left = page.evaluate(
        "document.getAnimations().map((a) => a.animationName || a.transitionProperty || 'script')"
    )
    assert left == [], left
    assert (
        page.evaluate("getComputedStyle(document.querySelector('#skel .mskel'), '::after').display")
        == "none"
    )
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# A real scenario change on the static site
# ---------------------------------------------------------------------------------------------

SHIFT_JS = """
window.__shifts = [];
new PerformanceObserver((list) => { for (const e of list.getEntries()) {
  if (!e.hadRecentInput) window.__shifts.push([e.startTime, e.value]);
}}).observe({type: 'layout-shift', buffered: true});
window.__long = [];
try { new PerformanceObserver((list) => { for (const e of list.getEntries())
  window.__long.push([e.startTime, e.duration]); })
  .observe({type: 'longtask', buffered: true}); } catch (e) {}
window.__starts = [];
for (const ev of ['animationstart', 'transitionstart', 'transitionrun'])
  document.addEventListener(ev, (e) => window.__starts.push(e.timeStamp), true);
const plain = Element.prototype.animate;
Element.prototype.animate = function (...a) {
  window.__starts.push(performance.now()); return plain.apply(this, a); };
"""


def headline(st: str, run: str) -> dict:
    """The saved run's headline numbers as the engine wrote them (key -> shown texts)."""
    reply = read_saved(DATA / st / "runs" / f"{run}.json")
    return {x["key"]: x["shown"] for x in reply["explanation"]["headline"]["numbers"]}


def lead_text(form: str) -> str:
    return "[data-testid=pv-lead] .pv-value" if form == "preview" else ".lead-number"


def open_site(browser, url: str, size: dict, form: str, motion: str = "no-preference"):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion
    )
    if form == "expanded":
        context.add_init_script(
            f"try {{ sessionStorage.setItem('{WIDE_KEY}', '1'); }} catch (e) {{}}"
        )
    context.add_init_script(SHIFT_JS)
    page = context.new_page()
    return context, page, Watch(page, url)


def own_text_js(sel: str) -> str:
    return f"""() => {{ const el = document.querySelector('{sel}'); if (!el) return null;
      const c = el.cloneNode(true); c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
      return c.textContent.trim(); }}"""


def land(page, url: str, st: str, form: str):
    """Open ADU alone, wait for its numbers and a quiet page."""
    page.goto(f"{url}#/state?v=1&s={st}&r=adu")
    want = headline(st, "adu")["added"]
    expect(page.locator(lead_text(form)).first).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def change_to_all_five(page, st: str, form: str) -> tuple[list, float]:
    """Switch to all five (no input: the address changes) and watch each frame until it settles."""
    want = headline(st, "package")["added"]
    final = f"{want['p10']} to {want['p90']}"
    page.evaluate("window.__shifts = []; window.__long = []; window.__starts = []")
    page.evaluate(
        """([hash, sel, final]) => new Promise((done) => {
          const seen = [];
          window.__seen = seen;
          location.hash = hash;
          const t0 = performance.now();
          const own = () => { const el = document.querySelector(sel); if (!el) return null;
            const c = el.cloneNode(true);
            c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
            return c.textContent.trim(); };
          const step = () => { seen.push(own());
            if (performance.now() - t0 < 20000 && seen[seen.length - 1] !== final)
              requestAnimationFrame(step);
            else done(); };
          step();
        })""",
        [f"#/state?v=1&s={st}&r={','.join(PACKAGE)}", lead_text(form), final],
    )
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    seen = page.evaluate("window.__seen")
    shifts = page.evaluate("window.__shifts")
    return seen, sum(v for _, v in shifts)


CASES = [
    (st, size, form)
    for st in ("PA", "OR")
    for size in (DESKTOP, PHONE)
    for form in ("preview", "expanded")
]


@pytest.mark.perf_budget
@pytest.mark.parametrize(
    ("st", "size", "form"), CASES, ids=[f"{s}-{z['width']}-{f}" for s, z, f in CASES]
)
def test_scenario_change_keeps_still_and_shows_the_engine_text(browser, site_url, st, size, form):
    context, page, watch = open_site(browser, site_url, size, form)
    land(page, site_url, st, form)
    before = headline(st, "adu")["added"]
    want = headline(st, "package")
    old = f"{before['p10']} to {before['p90']}"
    final = f"{want['added']['p10']} to {want['added']['p90']}"
    # Focus a control; the change must not move it.
    page.locator("button:visible").first.focus()
    focused = page.evaluate(
        "document.activeElement && document.activeElement.outerHTML.slice(0, 120)"
    )
    seen, cls = change_to_all_five(page, st, form)
    # Every frame shows the old engine text, nothing (loading) or the new engine text.
    assert set(seen) <= {old, final, None}, sorted({s for s in seen if s not in (old, final, None)})
    assert seen[-1] == final, seen[-5:]
    assert cls <= CLS_LIMIT, f"layout shift {cls:.4f} ({st}, {size['width']}, {form})"
    # The other headline numbers are the engine's text too.
    if form == "preview":
        sub = page.locator(
            "[data-testid=pv-lead] .pv-sub, [data-testid=pv-lead] p"
        ).all_inner_texts()
        assert any(f"middle {want['added']['p50']}" in t for t in sub), sub
        # The change from the baseline is a fact under the headline (its middle).
        facts = page.locator("[data-testid=pv-lead] [data-testid=pv-facts]").inner_text()
        assert want["pct_change"]["p50"] in facts, facts
    after = page.evaluate(
        "document.activeElement && document.activeElement.outerHTML.slice(0, 120)"
    )
    assert after == focused, (focused, after)
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "OR"])
def test_scenario_change_with_reduced_motion_lands_final(browser, site_url, st):
    context, page, watch = open_site(browser, site_url, DESKTOP, "expanded", motion="reduce")
    land(page, site_url, st, "expanded")
    seen, _cls = change_to_all_five(page, st, "expanded")
    want = headline(st, "package")["added"]
    final = f"{want['p10']} to {want['p90']}"
    old = headline(st, "adu")["added"]
    assert set(seen) <= {final, f"{old['p10']} to {old['p90']}", None}, set(seen)
    # The first frame with the new numbers already shows the final text, with no roll layer.
    assert page.locator(".tick-roll").count() == 0
    # 100 ms after the numbers land, nothing runs.
    left = page.evaluate("""() => new Promise((done) => setTimeout(() => done(
      document.getAnimations().map((a) => [a.animationName || a.transitionProperty || 'script',
        String(a.effect && a.effect.target && a.effect.target.className).slice(0, 60)])), 100))""")
    assert left == [], left
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_phone_long_tasks_do_not_start_with_an_animation(browser, site_url, st):
    context, page, watch = open_site(browser, site_url, PHONE, "preview")
    land(page, site_url, st, "preview")
    cdp = context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    try:
        change_to_all_five(page, st, "preview")
        longs = page.evaluate("window.__long")
        starts = page.evaluate("window.__starts")
    finally:
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    bad = [
        (round(t), round(d)) for t, d in longs if d > 100 and any(abs(t - s) <= 50 for s in starts)
    ]
    assert bad == [], (
        f"long tasks over 100 ms near an animation start: {bad} ({len(starts)} starts)"
    )
    assert watch.problems == []
    context.close()


def test_motion_tokens_and_sheet_are_wired():
    """The new tokens exist and are zeroed for reduced motion; the sheet is loaded with them."""
    tokens = (WEB / "css" / "tokens.css").read_text()
    assert '@import "./motion.css";' in tokens
    for name in ("--dur-stagger: 60ms", "--dur-fade-in: 200ms", "--dur-shimmer: 1200ms"):
        assert name in tokens, name
    reduced = tokens.split("@media (prefers-reduced-motion: reduce)")[1]
    for name in ("--dur-stagger: 0ms", "--dur-fade-in: 0ms", "--dur-shimmer: 0ms"):
        assert name in reduced, name
    assert Path(WEB / "css" / "motion.css").is_file()
    assert json.loads((DATA / "states.json").read_text()) is not None
