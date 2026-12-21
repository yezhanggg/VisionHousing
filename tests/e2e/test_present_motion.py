"""End-to-end: the story ("Present") and the Slides view move calmly and show only engine text.

Runs on the static build with the committed exports (``web/public/data``), Pennsylvania and
Oregon, at 1440 x 900 and 390 x 844. For each page and slide the test reads the saved run reply
and compares strings:

- the story has one page per slide of ``explanation.slides``; each page's title, big range,
  chart values and sentences are the reply's text, string for string, in every frame of a page
  change (no frame shows any other number);
- forward, the new page slides in from the right (back: from the left) and the current
  progress bar fills; a page shown for the first time plays its entry (big range, then the
  bars from their middle marks, then the sentences); a page shown again plays nothing;
- it never moves on by itself (still on its page after 3 s); focus stays on the story;
- at most 12 animations run at once, and only transform, opacity, scale and translate move;
- under each page and in each slide footer: the state, the scenario, the frozen-at date (the
  reply's ``as_of``) and the run id;
- with reduced motion nothing runs 100 ms after a page change and the new text is there in
  the first frame;
- a scenario change (ADU alone to all five) with the story or the slides open shifts the
  layout by at most 0.02;
- the Slides view crossfades with a move in the direction of travel; printed, every slide is
  at its final state, one slide per page;
- on a phone the page follows the finger and snaps back, or on, past 40 px.
"""

from __future__ import annotations

import contextlib
import functools
import itertools
import re
import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import pytest
import test_shell as shell
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, QuietHandler, Watch, vite_build

from visionhousing.export_static import read_saved

PREVIEW_PANEL = True
METHOD_FOLDED = True

browser = shell.browser

WEB = shell.WEB
DATA = WEB / "public" / "data"
SHOTS = shell.SHOTS / "present-motion"
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
CLS_LIMIT = 0.02
MAX_RUNNING = 12
MOVES = {"transform", "opacity", "scale", "translate"}
SIZES = {"desktop": DESKTOP, "phone": PHONE}


# ---------------------------------------------------------------------------------------------
# The engine's text
# ---------------------------------------------------------------------------------------------


def reply(st: str, run: str) -> dict:
    return read_saved(DATA / st / "runs" / f"{run}.json")


def range_text(shown: dict | None) -> str:
    if not shown:
        return ""
    if "p10" in shown:
        return f"{shown['p10']} to {shown['p90']}"
    return shown.get("value") or ""


def pages_of(rep: dict) -> list[dict]:
    """What each slide shows, from the reply (the rules of content/slides.js and slide-face.js)."""
    views = rep.get("status_views") or {}
    disclaimer = rep["explanation"]["stamp"].get("disclaimer", "")

    def hidden(ref: str | None):
        key = (ref or "").removeprefix("reform_results.").removesuffix(".added")
        view = views.get(key)
        return view if view and view.get("shown") is False else None

    out = []
    for s in rep["explanation"]["slides"]:
        off = hidden((s.get("big") or {}).get("ref"))
        big = off["measured"]["text"] if off else (s.get("big") or {}).get("text", {}).get("text")
        chart = None if off else s.get("chart")
        values = []
        if chart and chart.get("items"):
            if chart["type"] == "tornado":
                values = [
                    f"{x['shown']['total_low']} / {x['shown']['total_high']}"
                    for x in chart["items"]
                ]
            else:
                items = [
                    x
                    for x in chart["items"]
                    if not (chart["type"] == "interval" and hidden(x.get("ref")))
                ]
                values = [range_text(x.get("shown")) for x in items[:7]]
        body = [b["text"] for b in s.get("body") or []]
        if off:
            body = [off["text"], *body]
        body = [b for b in body if b != disclaimer]
        shown_body = body if s["kind"] == "limits" else body[:2]
        out.append({"title": s["title"]["text"], "big": big, "values": values, "body": shown_body})
    return out


def run_short(rep: dict, key: str) -> str:
    """The run id as the screens shorten it (lib/answers.js runId, lib/ask-links.js shortRun)."""
    return f"{rep['state']}/{key} · {rep['hashes']['code'][:8]}"


# ---------------------------------------------------------------------------------------------
# The site
# ---------------------------------------------------------------------------------------------


def serve(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


@pytest.fixture(scope="module")
def site_url(tmp_path_factory) -> Iterator[str]:
    for st in ("PA", "OR"):
        if not (DATA / st / "runs" / "package.json").is_file():
            pytest.skip(f"no committed export for {st} in web/public/data")
    dist = vite_build("build:static", tmp_path_factory.mktemp("dist-present"))
    server, url = serve(functools.partial(QuietHandler, directory=str(dist)))
    yield url
    server.shutdown()
    server.server_close()


WATCH_JS = """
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


def open_site(browser, url: str, size: dict, motion: str = "no-preference", wide: bool = False):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion
    )
    if wide:
        context.add_init_script(
            "try { sessionStorage.setItem('visionhousing.panel.wide', '1'); } catch (e) {}"
        )
    context.add_init_script(WATCH_JS)
    page = context.new_page()
    return context, page, Watch(page, url)


def shoot(page, name: str) -> None:
    """A screenshot when VH_SHOTS names a folder (none by default)."""
    if not shell.SHOTS_SET:
        return
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / f"{name}.png"))


def open_story(page, url: str, st: str, reforms: list[str]):
    page.goto(f"{url}#/state?v=1&s={st}&r={','.join(reforms)}")
    button = page.locator("[data-testid=present-button]:visible").first
    expect(button).to_be_visible(timeout=60000)
    page.wait_for_load_state("networkidle")
    button.click()
    story = page.get_by_test_id("story")
    expect(story).to_be_visible()
    # A tap leaves the pointer (and its hover) where it was; move it off the page.
    page.mouse.move(1, 1)
    return story


# Every animation on the page: kind, name, element class and the nearest test id.
ALL_JS = """() => document.getAnimations().map((a) => {
  const t = a.effect && a.effect.target;
  return [a.constructor.name, a.playState, a.animationName || a.transitionProperty || 'script',
    t ? String(t.className && t.className.baseVal !== undefined ? t.className.baseVal
      : t.className).slice(0, 60) : '',
    t && t.closest ? (t.closest('[data-testid]') || {dataset: {}}).dataset.testid || '' : ''];
})"""

# What the page or slide on show says now: its own text in every part the test compares.
FACE_JS = """(root) => {
  const el = typeof root === 'string' ? document.querySelector(root) : root;
  if (!el) return null;
  const t = (n) => n ? n.textContent.trim() : null;
  return { title: t(el.querySelector('.slide-title')), big: t(el.querySelector('.slide-big-value')),
    values: [...el.querySelectorAll('.slide-chart-value')].map(t),
    body: [...el.querySelectorAll('.slide-text, .slide-bullets li')].map(t) };
}"""

# The animations running now: element class, moved properties, timing.
RUNNING_JS = """() => document.getAnimations()
  .filter((a) => a.playState === 'running' || a.playState === 'pending')
  .map((a) => {
    const t = a.effect && a.effect.target;
    const kf = a.effect.getKeyframes ? a.effect.getKeyframes() : [];
    const keys = [...new Set(kf.flatMap((k) => Object.keys(k)))]
      .filter((p) => !['offset', 'easing', 'composite', 'computedOffset'].includes(p));
    const moves = (p) => kf.length < 2 || new Set(kf.map((k) => String(k[p]))).size > 1;
    const props = a.transitionProperty ? [a.transitionProperty] : keys.filter(moves);
    const cn = t && t.className;
    const cls = t ? String(cn && cn.baseVal !== undefined ? cn.baseVal : cn) : '';
    const first = kf[0] || {};
    return { cls, props: props.map((p) => p.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase())),
      from: String(first.transform || first.translate || ''),
      delay: a.effect.getTiming().delay, duration: a.effect.getTiming().duration };
  })"""

# Press a key and watch every frame for `ms`: the page's text and how many animations run.
PRESS_JS = """([key, sel, ms]) => new Promise((done) => {
  const face = __FACE__;
  const out = [];
  document.querySelector('[data-testid=story]').dispatchEvent(new KeyboardEvent('keydown',
    { key, code: key === ' ' ? 'Space' : key, bubbles: true }));
  const t0 = performance.now();
  const step = () => {
    out.push({ face: face(sel), running: new Set(document.getAnimations()
      .filter((a) => a.playState === 'running').map((a) => a.effect.target)).size });
    if (performance.now() - t0 < ms) requestAnimationFrame(step); else done(out);
  };
  step();
})""".replace("__FACE__", FACE_JS)


def press_and_watch(page, key: str, sel: str, ms: int = 800) -> list[dict]:
    return page.evaluate(PRESS_JS, [key, sel, ms])


def text_of(page, sel: str) -> dict:
    return page.evaluate(FACE_JS, sel)


def expect_page(page, sel: str, want: dict) -> None:
    got = text_of(page, sel)
    assert got == want, (got, want)


# ---------------------------------------------------------------------------------------------
# The story
# ---------------------------------------------------------------------------------------------

STORY_CASES = [(st, size) for st in ("PA", "OR") for size in ("desktop", "phone")]


@pytest.mark.parametrize(("st", "size"), STORY_CASES, ids=[f"{s}-{z}" for s, z in STORY_CASES])
def test_story_pages_move_and_show_the_engine_text(browser, site_url, st, size):
    context, page, watch = open_site(browser, site_url, SIZES[size])
    rep = reply(st, "adu")
    pages = pages_of(rep)
    total = len(pages)
    assert total >= 3
    story = open_story(page, site_url, st, ["adu"])
    count = story.get_by_test_id("story-count")
    expect(count).to_have_text(f"Page 1 of {total}", timeout=60000)
    expect(story.locator(".story-bar")).to_have_count(total)
    face = "[data-testid=story-face]"
    expect_page(page, face, pages[0])
    # The stamp under the page: state, scenario, frozen-at date and run id.
    stamp = story.get_by_test_id("story-stamp")
    for part in (
        rep["explanation"]["stamp"]["state_name"],
        f"Frozen {rep['as_of']}",
        run_short(rep, "adu"),
    ):
        expect(stamp).to_contain_text(part)
    for key in ("code", "data", "assumptions"):
        expect(stamp).to_contain_text(rep["explanation"]["stamp"][key][:12])
    page.wait_for_timeout(1000)
    shoot(page, f"story-{st}-{size}-page1")
    # Forward: every frame shows the old page's or the new page's engine text, nothing else.
    frames = press_and_watch(page, "ArrowRight", face)
    allowed = [pages[0], pages[1]]
    for f in frames:
        assert f["face"] in allowed, f["face"]
        assert f["running"] <= MAX_RUNNING, f
    assert frames[-1]["face"] == pages[1]
    expect(count).to_have_text(f"Page 2 of {total}")
    # Page 2's own entry may still run on a busy machine, and the motion budget (12 at once,
    # ui/motion.js) only frees a slot once a finished animation's event has fired: let it end
    # (and two frames pass) before the next page, whose entry is checked as it starts.
    page.wait_for_function(
        "() => document.querySelector('[data-testid=story]').getAnimations({ subtree: true })"
        ".every((a) => a.playState === 'finished' || a.playState === 'idle')",
        timeout=15000,
    )
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    # Forward again, and look at the motion as it starts.
    page.evaluate(
        "document.querySelector('[data-testid=story]').dispatchEvent(new KeyboardEvent("
        "'keydown', {key: 'ArrowRight', bubbles: true}))"
    )
    running = page.evaluate(RUNNING_JS)
    slide_in = [r for r in running if r["cls"] == "story-face"]
    assert slide_in and slide_in[0]["duration"] == 320, running
    assert "translateX(24px)" in slide_in[0]["from"], slide_in  # from the right
    assert [r for r in running if r["cls"] == "story-bar-fill" and r["duration"] == 320], running
    entry = [r for r in running if r["cls"] != "story-face" and r["cls"] != "story-bar-fill"]
    assert entry, "a page shown for the first time plays its entry"
    bars = sorted(r["delay"] for r in running if "band" in r["cls"])
    if bars:
        assert bars[0] == 120 and all(b - a == 60 for a, b in itertools.pairwise(bars)), bars
        assert all(r["duration"] == 520 for r in running if "band" in r["cls"]), running
    big = [r for r in running if r["cls"] == "slide-big"]
    if pages[2]["big"]:
        assert big and big[0]["duration"] == 420, running
    assert len(running) <= MAX_RUNNING, running
    for r in running:
        assert set(r["props"]) <= MOVES, r
    page.wait_for_timeout(60)
    shoot(page, f"story-{st}-{size}-page3-entering")
    page.wait_for_timeout(1200)
    expect(count).to_have_text(f"Page 3 of {total}")
    expect_page(page, face, pages[2])
    shoot(page, f"story-{st}-{size}-page3")
    # Back: the page comes from the left and replays nothing (final state at once).
    page.evaluate(
        "document.querySelector('[data-testid=story]').dispatchEvent(new KeyboardEvent("
        "'keydown', {key: 'ArrowLeft', bubbles: true}))"
    )
    running = page.evaluate(RUNNING_JS)
    assert [r["cls"] for r in running] == ["story-face"], running
    assert "translateX(-24px)" in running[0]["from"], running
    expect(count).to_have_text(f"Page 2 of {total}")
    expect_page(page, face, pages[1])
    # It never moves on by itself; focus stays on the story.
    page.wait_for_timeout(3000)
    expect(count).to_have_text(f"Page 2 of {total}")
    assert page.evaluate("document.activeElement.dataset.testid") == "story"
    # Every page, to the last: the engine's text.
    for i in range(2, total):
        page.keyboard.press("ArrowRight")
        expect(count).to_have_text(f"Page {i + 1} of {total}")
        page.wait_for_timeout(900)
        expect_page(page, face, pages[i])
    expect(story.get_by_test_id("story-end")).to_be_visible()
    shoot(page, f"story-{st}-{size}-last")
    # Esc closes; focus goes back to Present.
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("story")).to_have_count(0)
    page.wait_for_timeout(100)
    assert page.evaluate("document.activeElement.dataset.testid") == "present-button"
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("size", ["desktop", "phone"])
def test_story_with_reduced_motion_moves_nothing(browser, site_url, size):
    context, page, watch = open_site(browser, site_url, SIZES[size], motion="reduce")
    pages = pages_of(reply("PA", "adu"))
    story = open_story(page, site_url, "PA", ["adu"])
    expect(story.get_by_test_id("story-count")).to_have_text(
        f"Page 1 of {len(pages)}", timeout=60000
    )
    page.wait_for_timeout(300)
    for i, key in ((1, "ArrowRight"), (2, "ArrowRight"), (1, "ArrowLeft")):
        first = page.evaluate(
            """([key, sel]) => new Promise((done) => {
              const face = __FACE__;
              document.querySelector('[data-testid=story]').dispatchEvent(
                new KeyboardEvent('keydown', { key, bubbles: true }));
              requestAnimationFrame(() => done(face(sel)));
            })""".replace("__FACE__", FACE_JS),
            [key, "[data-testid=story-face]"],
        )
        assert first == pages[i], (first, pages[i])
        page.wait_for_timeout(100)
        left = page.evaluate(ALL_JS)
        assert left == [], left
    assert watch.problems == []
    context.close()


SHIFT_CASES = [(st, size) for st in ("PA", "OR") for size in ("desktop", "phone")]


@pytest.mark.perf_budget
@pytest.mark.parametrize(("st", "size"), SHIFT_CASES, ids=[f"{s}-{z}" for s, z in SHIFT_CASES])
def test_story_scenario_change_keeps_still(browser, site_url, st, size):
    """ADU alone to all five with the story open: layout shift at most 0.02."""
    context, page, watch = open_site(browser, site_url, SIZES[size])
    adu = pages_of(reply(st, "adu"))
    pkg_rep = reply(st, "package")
    pkg = pages_of(pkg_rep)
    story = open_story(page, site_url, st, ["adu"])
    count = story.get_by_test_id("story-count")
    expect(count).to_have_text(f"Page 1 of {len(adu)}", timeout=60000)
    page.keyboard.press("ArrowRight")
    expect(count).to_have_text(f"Page 2 of {len(adu)}")
    page.wait_for_timeout(1200)
    page.evaluate("window.__shifts = []")
    page.evaluate(f"location.hash = '#/state?v=1&s={st}&r={','.join(PACKAGE)}'")
    # Another deck starts at its first page.
    expect(count).to_have_text(f"Page 1 of {len(pkg)}", timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    cls = sum(v for _, v in page.evaluate("window.__shifts"))
    assert cls <= CLS_LIMIT, f"layout shift {cls:.4f} ({st}, {size})"
    expect_page(page, "[data-testid=story-face]", pkg[0])
    expect(story.get_by_test_id("story-stamp")).to_contain_text(run_short(pkg_rep, "package"))
    assert watch.problems == []
    context.close()


def test_story_on_a_phone_follows_the_finger(browser, site_url):
    context, page, watch = open_site(browser, site_url, PHONE)
    pages = pages_of(reply("PA", "adu"))
    story = open_story(page, site_url, "PA", ["adu"])
    count = story.get_by_test_id("story-count")
    expect(count).to_have_text(f"Page 1 of {len(pages)}", timeout=60000)
    page.wait_for_timeout(1200)
    # Tap targets stay 44 px or more.
    for b in ("story-back", "story-next"):
        box = story.get_by_test_id(b).bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
    box = story.locator(".story-page").bounding_box()
    y = box["y"] + box["height"] / 2
    x0 = box["x"] + box["width"] / 2
    cdp = context.new_cdp_session(page)

    def touch(kind: str, x: float | None = None) -> None:
        points = [] if x is None else [{"x": x, "y": y}]
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    # A short drag: the page follows, then glides back; still page 1.
    touch("touchStart", x0)
    for dx in (-10, -20, -30):
        touch("touchMove", x0 + dx)
        page.wait_for_timeout(50)
    # The page draws the finger's last place on its next frame: wait for that frame (a slow
    # machine may not have drawn it within the 50 ms), then the place must be exact.
    face_js = "document.querySelector('[data-testid=story-face]').style.transform"
    with contextlib.suppress(PlaywrightTimeout):
        page.wait_for_function(f"{face_js} === 'translateX(-30px)'", timeout=2000)
    moved = page.evaluate(face_js)
    assert moved == "translateX(-30px)", moved
    touch("touchEnd")
    running = page.evaluate(RUNNING_JS)
    assert [r for r in running if r["cls"] == "story-face" and r["duration"] == 200], running
    page.wait_for_timeout(400)
    expect(count).to_have_text(f"Page 1 of {len(pages)}")
    # Past 40 px: the next page snaps in (200 ms) from the right.
    touch("touchStart", x0)
    for dx in (-20, -50, -80):
        touch("touchMove", x0 + dx)
        page.wait_for_timeout(50)
    touch("touchEnd")
    expect(count).to_have_text(f"Page 2 of {len(pages)}")
    page.wait_for_timeout(900)
    expect_page(page, "[data-testid=story-face]", pages[1])
    assert page.evaluate("document.querySelector('[data-testid=story-face]').style.transform") == ""
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_story_on_a_slow_phone_starts_no_long_task_with_an_animation(browser, site_url, st):
    context, page, watch = open_site(browser, site_url, PHONE)
    pages = pages_of(reply(st, "adu"))
    story = open_story(page, site_url, st, ["adu"])
    count = story.get_by_test_id("story-count")
    expect(count).to_have_text(f"Page 1 of {len(pages)}", timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    cdp = context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    page.evaluate("window.__long = []; window.__starts = []")
    for i in range(1, len(pages)):
        page.get_by_test_id("story-next").click()
        expect(count).to_have_text(f"Page {i + 1} of {len(pages)}")
        page.wait_for_timeout(1500)
    page.get_by_test_id("story-back").click()
    page.wait_for_timeout(1500)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    longs = [(t, d) for t, d in page.evaluate("window.__long") if d > 100]
    starts = page.evaluate("window.__starts")
    near = [(t, d) for t, d in longs if any(abs(t - s) <= 50 for s in starts)]
    assert near == [], (near, len(starts))
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# The Slides view
# ---------------------------------------------------------------------------------------------

SLIDE = ".slide-frame:not(.is-off)"


@pytest.mark.parametrize("size", ["desktop", "phone"])
def test_slides_crossfade_stamp_and_engine_text(browser, site_url, size):
    context, page, watch = open_site(browser, site_url, SIZES[size])
    rep = reply("PA", "package")
    pages = pages_of(rep)
    total = len(pages)
    page.goto(f"{site_url}#/slides?v=1&s=PA&r={','.join(PACKAGE)}")
    read = page.get_by_role("button", name="Read as page")
    if size == "phone":
        # A phone opens the slides as a page (a slide face that small cannot be read); the
        # same button shows the slides.
        expect(page.locator(".slides-text-item")).to_have_count(total, timeout=60000)
        expect(read).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".slide-frame")).to_have_count(0)
        expect(page.locator(".slides-count")).to_have_text(f"{total} slides")
        read.click()
    count = page.locator(".slides-count")
    expect(count).to_have_text(f"Slide 1 of {total}", timeout=60000)
    expect(read).to_have_attribute("aria-pressed", "false")
    page.wait_for_timeout(1200)
    expect_page(page, SLIDE, pages[0])
    # The scenario and the frozen date sit at the top right of the slide; the footer is one
    # line: the disclaimer and the slide number. The run id and the fingerprints are not on
    # screen: they are printed (`.slide-ids`) and listed under "Read as page".
    stamp = rep["explanation"]["stamp"]
    meta = page.locator(f"{SLIDE} .slide-meta")
    for part in ("Pennsylvania", "All five reforms together", f"Frozen {rep['as_of']}"):
        expect(meta).to_contain_text(part)
    foot = page.locator(f"{SLIDE} .slide-foot")
    expect(foot.locator(".slide-say")).to_have_text(f"VisionHousing · {stamp['disclaimer']}")
    expect(foot.locator(".slide-n")).to_have_text(f"1 / {total}")
    ids = foot.locator(".slide-ids")
    expect(ids).to_be_hidden()
    for part in (run_short(rep, "package"), stamp["code"][:12], stamp["data"][:12]):
        expect(ids).to_contain_text(part)
        assert part not in foot.inner_text(), (part, foot.inner_text())
    # The footer keeps to one line on screen: its height is one line of its words.
    assert foot.evaluate(
        """el => el.getBoundingClientRect().height <= parseFloat(getComputedStyle(el).paddingTop)
          + el.querySelector('.slide-say').getBoundingClientRect().height + 2"""
    )
    # Every slide says the same (the printed deck carries it on every page).
    metas = page.locator(".slide-frame .slide-meta").all_text_contents()
    assert len(metas) == total and all(f"Frozen {rep['as_of']}" in m for m in metas), metas
    shoot(page, f"slides-{size}-1")
    # Next: the old slide fades out to the left while the new one comes in from the right.
    page.keyboard.press("ArrowRight")
    running = page.evaluate(RUNNING_JS)
    frames = [r for r in running if r["cls"].startswith("slide-frame")]
    assert len(frames) == 2 and all(r["duration"] == 320 for r in frames), running
    leaving = next(r for r in frames if "is-leaving" in r["cls"])
    coming = next(r for r in frames if "is-leaving" not in r["cls"])
    assert leaving["from"] in ("none", "") and "translateX(12px)" in coming["from"], frames
    assert len(running) <= MAX_RUNNING, running
    for r in running:
        assert set(r["props"]) <= MOVES, r
    assert page.locator(".slide-frame.is-leaving").count() == 1
    page.wait_for_timeout(60)
    shoot(page, f"slides-{size}-crossfade")
    page.wait_for_timeout(1200)
    assert page.locator(".slide-frame.is-leaving").count() == 0
    expect_page(page, SLIDE, pages[1])
    # Back: from the left, and the slide seen before replays nothing.
    page.keyboard.press("ArrowLeft")
    running = page.evaluate(RUNNING_JS)
    assert sorted(r["cls"].strip() for r in running) == [
        "slide-frame",
        "slide-frame is-off is-leaving",
    ], running
    coming = next(r for r in running if r["cls"].strip() == "slide-frame")
    assert "translateX(-12px)" in coming["from"], running
    page.wait_for_timeout(600)
    for i in range(total):
        if i:
            page.keyboard.press("ArrowRight")
        expect(count).to_have_text(f"Slide {i + 1} of {total}")
        page.wait_for_timeout(900)
        expect_page(page, SLIDE, pages[i])
    # Read as page: the same text, nothing moving.
    read.click()
    expect(page.locator(".slides-text-item")).to_have_count(total)
    expect(page.locator(".slides-text-stamp")).to_contain_text(f"Frozen {rep['as_of']}")
    for part in (run_short(rep, "package"), stamp["code"][:12], stamp["assumptions"][:12]):
        expect(page.locator(".slides-text-stamp")).to_contain_text(part)
    page.wait_for_timeout(100)
    # Only the pressed button's own colour change runs; no slide or text moves.
    running = page.evaluate(RUNNING_JS)
    assert all(r["cls"].startswith("btn") for r in running), running
    assert watch.problems == []
    context.close()


def test_slides_with_reduced_motion_move_nothing(browser, site_url):
    context, page, watch = open_site(browser, site_url, DESKTOP, motion="reduce")
    pages = pages_of(reply("PA", "package"))
    page.goto(f"{site_url}#/slides?v=1&s=PA&r={','.join(PACKAGE)}")
    expect(page.locator(".slides-count")).to_have_text(f"Slide 1 of {len(pages)}", timeout=60000)
    page.wait_for_timeout(300)
    first = page.evaluate(
        """(sel) => new Promise((done) => {
          const face = __FACE__;
          document.dispatchEvent(
            new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
          requestAnimationFrame(() => done(face(sel)));
        })""".replace("__FACE__", FACE_JS),
        SLIDE,
    )
    assert first == pages[1], first
    page.wait_for_timeout(100)
    left = page.evaluate(ALL_JS)
    assert left == [], left
    assert page.locator(".slide-frame.is-leaving").count() == 0
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_slides_scenario_change_keeps_still(browser, site_url, st):
    context, page, watch = open_site(browser, site_url, DESKTOP)
    page.goto(f"{site_url}#/slides?v=1&s={st}&r=adu")
    adu = pages_of(reply(st, "adu"))
    pkg = pages_of(reply(st, "package"))
    count = page.locator(".slides-count")
    expect(count).to_have_text(f"Slide 1 of {len(adu)}", timeout=60000)
    page.wait_for_timeout(1500)
    page.evaluate("window.__shifts = []")
    page.evaluate(f"location.hash = '#/slides?v=1&s={st}&r={','.join(PACKAGE)}'")
    expect(count).to_have_text(re.compile(rf"^Slide \d+ of {len(pkg)}$"), timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    cls = sum(v for _, v in page.evaluate("window.__shifts"))
    assert cls <= CLS_LIMIT, f"layout shift {cls:.4f} ({st})"
    assert watch.problems == []
    context.close()


def test_printed_slides_are_static_one_per_page(browser, site_url):
    context, page, watch = open_site(browser, site_url, DESKTOP)
    rep = reply("PA", "package")
    total = len(rep["explanation"]["slides"])
    page.goto(f"{site_url}#/slides?v=1&s=PA&r={','.join(PACKAGE)}")
    expect(page.locator(".slides-count")).to_have_text(f"Slide 1 of {total}", timeout=60000)
    # Print in the middle of a slide change: every slide is still at its final state.
    page.keyboard.press("ArrowRight")
    page.emulate_media(media="print")
    state = page.evaluate("""() => [...document.querySelectorAll('.slide-frame')].map((f) => {
      const parts = [f, ...f.querySelectorAll(
        '.slide-big, .slide-text, .slide-bullets li, .slide-chart-row')];
      const bands = [...f.querySelectorAll('.range-band, .tornado-band')];
      return {
        shown: getComputedStyle(f).display !== 'none' && f.getBoundingClientRect().height > 0,
        opacity: Math.min(...parts.map((p) => Number(getComputedStyle(p).opacity))),
        moved: parts.filter((p) => getComputedStyle(p).transform !== 'none').length,
        scaled: bands.filter((b) => !['none', ''].includes(getComputedStyle(b).scale)).length,
        meta: f.querySelector('.slide-meta').textContent,
        ids: f.querySelector('.slide-ids').innerText,
        idsShown: getComputedStyle(f.querySelector('.slide-ids')).display !== 'none' };
    })""")
    assert len(state) == total
    stamp = rep["explanation"]["stamp"]
    for s in state:
        assert s["shown"] and s["opacity"] == 1 and s["moved"] == 0 and s["scaled"] == 0, s
        assert f"Frozen {rep['as_of']}" in s["meta"], s
        # A printed slide is the export: its footer carries the run id and the fingerprints.
        assert s["idsShown"], s
        for key in ("code", "data", "assumptions"):
            assert stamp[key][:12] in s["ids"], (key, s)
    if shell.SHOTS_SET:
        SHOTS.mkdir(parents=True, exist_ok=True)
        frames = page.locator(".slide-frame")
        for i in (0, 1, total - 1):
            frames.nth(i).screenshot(path=str(SHOTS / f"print-slide-{i + 1}.png"))
    page.wait_for_timeout(500)
    pdf = page.pdf(width="13.333in", height="7.5in", print_background=True)
    if shell.SHOTS_SET:
        (SHOTS / "print-slides.pdf").write_bytes(pdf)
    pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf))
    assert pages == total, pages
    assert watch.problems == []
    context.close()
