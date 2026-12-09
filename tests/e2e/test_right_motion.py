"""End-to-end: the Results tab as a live infographic (web/js/ui/infographics.js).

On the static site with the committed exports (Pennsylvania, Oregon, Maine) and on the live
app (Testland, the engine on the test server), with the right panel Expanded, this checks:

- the parts are there, top to bottom: the headline (range, middle, a range bar that grows from
  its middle mark), each reform alone as bars, the package steps, the gross and net strip, the
  package year by year, and the evidence slot (holding the evidence strip when the reply
  carries the reforms' evidence block, empty when it does not);
- every number in those parts is the run reply's own text, string for string: the headline
  record's ``shown``, each reform's ``reform_results.<r>.added``, the waterfall steps' ranges
  and means, the gross and net records, the package's yearly records;
- a reform with no statewide range (Maine's transit-oriented density) keeps the engine's word
  and an empty, hatched bar, never a 0;
- a scenario change, ADU alone to all five (no input: the address changes), at 1440 x 900 and
  390 x 844: the summed layout shift stays at most 0.02; while the reply is pending the
  headline is a skeleton with the running line; once the skeleton is up, no frame shows the
  old range; the last frame shows the new one;
- with reduced motion: nothing runs 100 ms after the new numbers land and they land final;
- on the phone with a 4x slower processor, no long task over 100 ms begins within 50 ms of an
  animation start;
- a tab change crossfades: a copy of the old panel fades out over the new one, hidden from
  assistive technology, and is gone afterwards;
- at 390 and 320 px wide nothing scrolls sideways.
"""

from __future__ import annotations

import contextlib
import json

import pytest
import test_motion as motion
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch

from visionhousing.export_static import read_saved

browser = shell.browser
base_url = shell.base_url
site_url = motion.site_url

DATA = shell.WEB / "public" / "data"
PACKAGE = ["adu", "missing_middle", "tod", "parking", "fees"]
WIDE_KEY = "visionhousing.panel.wide"
CLS_LIMIT = 0.02
LEAD = ".ig-head .lead-number"

# The page's own texts of the parts, the roll layers of a changing number left out.
PARTS_JS = """() => {
  const own = (el) => { if (!el) return null; const c = el.cloneNode(true);
    c.querySelectorAll('.tick-roll').forEach((n) => n.remove()); return c.textContent.trim(); };
  const all = (sel, f) => [...document.querySelectorAll(sel)].map(f);
  return {
    lead: own(document.querySelector('.ig-head .lead-number')),
    middle: own(document.querySelector('[data-testid=headline-middle] .tick')),
    grow: Boolean(document.querySelector('.ig-head .range-grow .range-band')),
    bars: all('[data-part=by-reform] .ig-row', (li) => ({ key: li.dataset.reform,
      text: own(li.querySelector('.hbar-value')), hatched: li.querySelector('.hbar-track')
        .classList.contains('is-hatched'),
      fill: getComputedStyle(li.querySelector('.hbar-fill')).getPropertyValue('--w').trim() })),
    steps: all('[data-part=steps] .ig-step', (li) => ({ ref: li.dataset.ref,
      range: own(li.querySelector('.ig-step-range')),
      mean: own(li.querySelector('.ig-step-mean .tick')) })),
    gross: all('[data-part=gross-net]', (ol) => ({ key: ol.dataset.reform,
      rows: [...ol.querySelectorAll('.ig-gn')].map((li) => ({ id: li.dataset.row,
        label: li.querySelector('.hbar-label').title,
        short: own(li.querySelector('.hbar-label')),
        mid: own(li.querySelector('.hbar-value .tick')),
        range: own(li.querySelector('.ig-gn-range')) })) })),
    years: all('[data-part=years] .year-value', (e) => own(e)),
    slot: (() => { const s = document.querySelector('[data-slot=evidence]');
      return s ? { empty: s.children.length === 0, h: s.getBoundingClientRect().height,
        strip: [...s.children].map((c) => c.dataset.testid || c.className) }
        : null; })(),
    order: all('[data-part], [data-slot=evidence]', (e) => e.dataset.part || 'evidence'),
    wide: document.scrollingElement.scrollWidth - window.innerWidth,
  };
}"""


def rng(sh: dict) -> str:
    return f"{sh['p10']} to {sh['p90']}"


def expected(reply: dict, reforms: list[str]) -> dict:
    """What each part must say, read from the run reply (never worked out here)."""
    e = reply["explanation"]
    nums = e["numbers"]
    head = {x["key"]: x for x in e["headline"]["numbers"]}
    lead = head["added"]["shown"]
    views = reply.get("status_views") or {}
    bars = {}
    for k in reforms:
        v = views.get(k) or {}
        if v.get("shown") is False:
            bars[k] = v.get("hidden_word") or v.get("not_shown")
        else:
            bars[k] = rng(nums[f"reform_results.{k}.added"]["shown"])
    steps = {
        s["ref"]: (rng(s["shown"]), s.get("mean_shown"))
        for s in (e.get("waterfall") or {}).get("steps", [])
    }
    gross = {}
    for k in reforms:
        gn = reply["reform_results"][k].get("gross_net") or {}
        if (
            not (gn.get("removed") or {}).get("p50", 0) > 0
            or views.get(k, {}).get("shown") is False
        ):
            continue
        added = nums[f"reform_results.{k}.added"]["shown"]
        net = nums[f"reform_results.{k}.gross_net.net_stock"]["shown"]
        rem = nums[f"reform_results.{k}.gross_net.removed"]["shown"]
        gross[k] = [
            ("authorized", gn["authorized"]["name"], added),
            ("net", gn["net_stock"]["name"], net),
            ("removed", gn["removed"]["name"], rem),
        ]
    years = []
    if len(reforms) > 1:
        series = (reply.get("annual") or {}).get("package") or {}
        years = [
            nums[f"annual.package.state.{i}"]["shown"]["p50"]
            for i in range(len(series.get("years", [])))
        ]
    return {
        "lead": rng(lead),
        "middle": lead["p50"],
        "bars": bars,
        "steps": steps,
        "gross": gross,
        "years": years,
        # The evidence strip fills the slot when the reply carries the reforms' evidence block
        # (a reply or an export without it leaves the slot empty).
        "evidence": any(k in ((reply.get("evidence") or {}).get("reforms") or {}) for k in reforms),
    }


def check_parts(got: dict, want: dict, reforms: list[str]) -> None:
    assert got["lead"] == want["lead"], (got["lead"], want["lead"])
    assert got["middle"] == want["middle"], (got["middle"], want["middle"])
    assert got["grow"], "the headline range bar has no growing layer"
    if len(reforms) > 1:
        assert [b["key"] for b in got["bars"]] == reforms, got["bars"]
        for b in got["bars"]:
            assert b["text"] == want["bars"][b["key"]], (b, want["bars"])
        assert len(got["steps"]) == len(want["steps"]) == 4, got["steps"]
        for s in got["steps"]:
            rg, mean = want["steps"][s["ref"]]
            assert s["range"] == rg, (s, rg)
            assert s["mean"] == mean, (s, mean)
        assert got["years"] == want["years"] and len(got["years"]) == 5, got["years"]
    assert {g["key"] for g in got["gross"]} == set(want["gross"]), (got["gross"], want["gross"])
    for g in got["gross"]:
        rows = [(r["id"], r["label"], r["mid"], r["range"]) for r in g["rows"]]
        assert rows == [(i, lab, sh["p50"], rng(sh)) for i, lab, sh in want["gross"][g["key"]]], (
            rows
        )
    slot = got["slot"]
    assert slot and slot["h"] >= 30, slot
    assert slot["strip"] == (["evidence-strip"] if want["evidence"] else []), (
        slot,
        want["evidence"],
    )
    # Top to bottom, as the brief orders them (the parts this scenario has).
    order = [p for p in got["order"] if p != "pending"]
    ranks = {
        p: i
        for i, p in enumerate(["headline", "by-reform", "steps", "gross-net", "years", "evidence"])
    }
    assert order == sorted(order, key=lambda p: ranks[p]), order
    assert got["wide"] <= 0, f"the page scrolls sideways by {got['wide']} px"


def saved(st: str, run: str) -> dict:
    return read_saved(DATA / st / "runs" / f"{run}.json")


def open_page(browser, size: dict, motion_pref: str = "no-preference"):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion_pref
    )
    context.add_init_script(f"try {{ sessionStorage.setItem('{WIDE_KEY}', '1'); }} catch (e) {{}}")
    context.add_init_script(motion.SHIFT_JS)
    return context, context.new_page()


def land(page, url: str, st: str, reforms: list[str], want: str) -> None:
    page.goto(f"{url}#/state?v=1&s={st}&r={','.join(reforms)}")
    expect(page.locator(LEAD).first).to_have_text(want, timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


# ---------------------------------------------------------------------------------------------
# The static site: Pennsylvania, Oregon, Maine
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_parts_show_the_reply_text(browser, site_url, st, size):
    reply = saved(st, "package")
    want = expected(reply, PACKAGE)
    context, page = open_page(browser, size)
    watch = Watch(page, site_url)
    land(page, site_url, st, PACKAGE, want["lead"])
    got = page.evaluate(PARTS_JS)
    check_parts(got, want, PACKAGE)
    # Missing middle and transit-oriented density remove homes in both states.
    assert {g["key"] for g in got["gross"]} == {"missing_middle", "tod"}, got["gross"]
    # One reform that removes homes: its strip alone, no package parts.
    one = saved(st, "missing_middle")
    w1 = expected(one, ["missing_middle"])
    land(page, site_url, st, ["missing_middle"], w1["lead"])
    got1 = page.evaluate(PARTS_JS)
    check_parts(got1, w1, ["missing_middle"])
    assert got1["bars"] == [] and got1["steps"] == [] and got1["years"] == [], got1
    assert watch.problems == []
    context.close()


def test_not_measured_keeps_its_word_and_an_empty_hatched_bar(browser, site_url):
    if not (DATA / "ME" / "runs" / "package.json").is_file():
        pytest.skip("no committed export for ME")
    reply = saved("ME", "package")
    if reply["status_views"]["tod"].get("shown") is not False:
        pytest.skip("Maine's export carries TOD as measured; no reform is hidden here")
    want = expected(reply, PACKAGE)
    context, page = open_page(browser, DESKTOP)
    watch = Watch(page, site_url)
    land(page, site_url, "ME", PACKAGE, want["lead"])
    got = page.evaluate(PARTS_JS)
    tod = next(b for b in got["bars"] if b["key"] == "tod")
    assert tod["text"] == reply["status_views"]["tod"]["hidden_word"], tod
    assert tod["hatched"] and float(tod["fill"]) == 0, tod
    assert not any(ch.isdigit() for ch in tod["text"]), tod
    check_parts(got, want, PACKAGE)
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_scenario_change_is_still_and_never_stale(browser, site_url, st, size):
    old = expected(saved(st, "adu"), ["adu"])["lead"]
    final = expected(saved(st, "package"), PACKAGE)["lead"]
    context, page = open_page(browser, size)
    watch = Watch(page, site_url)
    land(page, site_url, st, ["adu"], old)
    page.evaluate("window.__shifts = []; window.__long = []; window.__starts = []")
    frames = page.evaluate(
        """([hash, final]) => new Promise((done) => {
          const out = [];
          const own = (el) => { if (!el) return null; const c = el.cloneNode(true);
            c.querySelectorAll('.tick-roll').forEach((n) => n.remove());
            return c.textContent.trim(); };
          location.hash = hash;
          const t0 = performance.now();
          const step = () => {
            const pend = document.querySelector('[data-part=pending]');
            out.push([own(document.querySelector('.ig-head .lead-number')), Boolean(pend),
              pend ? pend.textContent.trim() : '']);
            if (performance.now() - t0 < 20000 && out[out.length - 1][0] !== final)
              requestAnimationFrame(step);
            else done(out);
          };
          step();
        })""",
        [f"#/state?v=1&s={st}&r={','.join(PACKAGE)}", final],
    )
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    cls = sum(v for _, v in page.evaluate("window.__shifts"))
    assert cls <= CLS_LIMIT, f"layout shift {cls:.4f} ({st}, {size['width']})"
    texts = [f[0] for f in frames]
    assert set(texts) <= {old, final, None}, set(texts)
    assert texts[-1] == final, frames[-3:]
    # Once the old range has left (the skeleton, or the new range when the reply was already
    # read), it never shows again. A pending reply shows the running line over the skeleton.
    gone = next(i for i, t in enumerate(texts) if t != old)
    assert old not in texts[gone:], frames[gone : gone + 5]
    pending = [f for f in frames if f[1]]
    assert all(f[0] is None for f in pending), pending[:3]
    assert all("Running all five reforms together" in f[2] for f in pending), pending[:1]
    got = page.evaluate(PARTS_JS)
    check_parts(got, expected(saved(st, "package"), PACKAGE), PACKAGE)
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "OR"])
def test_reduced_motion_lands_final_and_still(browser, site_url, st):
    old = expected(saved(st, "adu"), ["adu"])["lead"]
    want = expected(saved(st, "package"), PACKAGE)
    context, page = open_page(browser, DESKTOP, "reduce")
    watch = Watch(page, site_url)
    land(page, site_url, st, ["adu"], old)
    first = page.evaluate(
        """([hash, final]) => new Promise((done) => {
          location.hash = hash;
          const step = () => {
            const el = document.querySelector('.ig-head .lead-number');
            if (el && el.textContent.trim() === final)
              done({ text: el.textContent.trim(),
                roll: document.querySelectorAll('.tick-roll').length,
                bars: document.querySelectorAll('[data-part=by-reform] .ig-row').length });
            else requestAnimationFrame(step);
          };
          step();
        })""",
        [f"#/state?v=1&s={st}&r={','.join(PACKAGE)}", want["lead"]],
    )
    # The first frame with the new numbers is final: no roll layer, every bar there.
    assert first == {"text": want["lead"], "roll": 0, "bars": 5}, first
    # 100 ms on, read at the next frame (the animation clock moves with frames). The page's
    # reduced-motion rule (css/tokens.css) turns every transition into a 0.01 ms one, so a part
    # that lands late (the hearing-brief link once its file is found) may show a 0.01 ms colour
    # change for one frame; nothing longer may run.
    left = page.evaluate("""() => new Promise((done) => setTimeout(() =>
      requestAnimationFrame(() => done(document.getAnimations()
        .filter((a) => Number(a.effect.getTiming().duration) > 0.01
          || Number(a.effect.getTiming().delay) > 0)
        .map((a) => [a.animationName || a.transitionProperty || 'script',
          String(a.effect.target && a.effect.target.className).slice(0, 60)]))), 100))""")
    assert left == [], left
    check_parts(page.evaluate(PARTS_JS), want, PACKAGE)
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_phone_long_tasks_do_not_start_with_an_animation(browser, site_url, st):
    old = expected(saved(st, "adu"), ["adu"])["lead"]
    final = expected(saved(st, "package"), PACKAGE)["lead"]
    context, page = open_page(browser, PHONE)
    watch = Watch(page, site_url)
    land(page, site_url, st, ["adu"], old)
    cdp = context.new_cdp_session(page)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    try:
        page.evaluate("window.__long = []; window.__starts = []")
        page.evaluate(f"location.hash = '#/state?v=1&s={st}&r={','.join(PACKAGE)}'")
        expect(page.locator(LEAD).first).to_have_text(final, timeout=60000)
        page.wait_for_timeout(3000)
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
    assert starts, "nothing animated"
    assert watch.problems == []
    context.close()


def test_tab_change_crossfades(browser, site_url):
    want = expected(saved("PA", "package"), PACKAGE)
    context, page = open_page(browser, DESKTOP)
    watch = Watch(page, site_url)
    land(page, site_url, "PA", PACKAGE, want["lead"])
    tab = page.get_by_role("tab", name="Counties")
    tab.focus()
    mid = page.evaluate("""() => new Promise((done) => {
      const t = [...document.querySelectorAll('[role=tab]')]
        .find((x) => x.textContent.trim() === 'Counties');
      t.click();
      requestAnimationFrame(() => { const g = document.querySelector('.results-tabs > .ig-ghost');
        done(g ? { hidden: g.getAttribute('aria-hidden'), inert: g.hasAttribute('inert'),
          ids: g.querySelectorAll('[id]').length,
          anims: g.getAnimations().map((a) => a.effect.getKeyframes().map((k) => k.opacity)) }
          : null); });
    })""")
    assert mid and mid["hidden"] == "true" and mid["inert"] and mid["ids"] == 0, mid
    assert [[float(v) for v in a] for a in mid["anims"]] == [[1, 0]], mid
    # Gone once its fade ends (the map may hold the page for a moment while it draws).
    expect(page.locator(".ig-ghost")).to_have_count(0, timeout=10000)
    # Focus stays on the tab row, not moved by the fade.
    assert page.evaluate("document.activeElement.getAttribute('role')") == "tab"
    assert watch.problems == []
    context.close()


def test_narrow_phone_has_no_sideways_scroll(browser, site_url):
    want = expected(saved("PA", "package"), PACKAGE)
    context, page = open_page(browser, {"width": 320, "height": 640})
    watch = Watch(page, site_url)
    land(page, site_url, "PA", PACKAGE, want["lead"])
    got = page.evaluate(PARTS_JS)
    check_parts(got, want, PACKAGE)
    # Each year column keeps its value inside its own box.
    spill = page.evaluate("""() => [...document.querySelectorAll('[data-part=years] .year-bar')]
      .map((b) => { const v = b.querySelector('.year-value').getBoundingClientRect();
        const r = b.getBoundingClientRect(); return v.right - r.right; })""")
    assert all(s <= 1 for s in spill), spill
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# The live app: Testland, the engine on the test server
# ---------------------------------------------------------------------------------------------


def test_testland_parts_show_the_live_reply(browser, base_url):
    reforms = ["adu", "fees"]
    context, page = open_page(browser, DESKTOP)
    watch = Watch(page, base_url)
    replies = []

    def keep(resp):
        if resp.request.method == "POST" and resp.url.endswith("/run") and resp.ok:
            with contextlib.suppress(ValueError):  # a reply that is not JSON is not ours
                replies.append(resp.json())

    page.on("response", keep)
    page.goto(f"{base_url}#/state?v=1&s=TL&r={','.join(reforms)}")
    expect(page.locator(LEAD).first).to_be_visible(timeout=120000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    reply = next(
        r
        for r in reversed(replies)
        if r.get("explanation") and sorted(r.get("reforms") or []) == sorted(reforms)
    )
    want = expected(reply, reforms)
    got = page.evaluate(PARTS_JS)
    check_parts(got, want, reforms)
    assert json.dumps(got).count("NaN") == 0
    assert watch.problems == []
    context.close()
