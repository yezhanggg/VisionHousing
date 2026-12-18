"""End-to-end: every input and result says what it rests on; "not measured" is never zero.

Every surfaced input and result says what it rests on, and "not measured" is never drawn as
zero.

On the static build with the committed exports (Pennsylvania, Oregon, Maine, Vermont), this
checks:

- the legend's six labels are the rule file's (``assumptions/evidence_classes.yaml``);
- Methods ledger: the class counts above the table equal the export's own counts
  (``<ST>/ledger.json`` rows' ``evidence_class``); a press on a class filters the table to it;
  every row shows its class in the export's words;
- right panel evidence strip: each reform's counts and its top drivers' classes are the run
  reply's ``evidence.reforms.<key>.evidence_mix``; its range kind is the reply's
  ``range_tag``; a press on a count opens the Methods ledger filtered to that class;
- Maine: the TOD switch in the left panel reads "Not measured" in the hatched chip, the
  server's status text as its tooltip, and stays switchable; the State screen's headline and
  strip read "Not measured" and no "0 homes" (or "0 units") appears for TOD on the State
  screen; no TOD row of the Compare or Slides screens shows a figure;
- Vermont: TOD is measured, so its switch shows the engine's own figure, not "Not measured";
- the thin-data tag's tooltip says what it means (the hold-out note and the run's own words
  for the baseline range), never "borrowed";
- Pennsylvania missing middle: the unit line says "authorized" and the gross and net strip
  shows homes permitted and after homes removed with the saved values;
- the Methods page shows the baseline's range kind in the run's words;
- layout shift at most 0.02 on a scenario change (ADU to all five, Pennsylvania and Oregon)
  at 1440 x 900 and 390 x 844, with the strip in place after it;
- reduced motion: nothing runs 100 ms after a scenario change, and the strip's text is final
  in the first frame it shows;
- phone: the strip's and the legend's targets are 44 px or more.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "assumptions" / "evidence_classes.yaml"
LEGEND_JS = ROOT / "web" / "js" / "ui" / "evidence-legend.js"


def test_legend_labels_are_the_rule_files():
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))["classes"]
    js = LEGEND_JS.read_text(encoding="utf-8")
    block = js[js.index("export const EVIDENCE_CLASSES") :]
    block = block[: block.index("];")]
    got = dict(re.findall(r'\{ id: "(\w+)", label: "([^"]+)" \}', block))
    assert got == {k: " ".join(v["label"].split()) for k, v in rules.items()}, got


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
TOUR_SEEN = "try { localStorage.setItem('vh.tour.seen.v1', '1'); } catch (e) {}"
WIDE = "try { sessionStorage.setItem('visionhousing.panel.wide', '1'); } catch (e) {}"
DETAILS = "try { sessionStorage.setItem('visionhousing.method.details', '1'); } catch (e) {}"
CHANGE_CLS = 0.02
UNITS = re.compile(r"\d[\d,.]*\s*(units|homes)\b")

RUNNING_JS = """() => document.getAnimations()
  .filter((a) => a.playState === 'running' || a.playState === 'pending')
  .map((a) => [a.animationName || a.transitionProperty || 'script',
    String(a.effect && a.effect.target && a.effect.target.className).slice(0, 60)])"""

# Text of every visible element that is a TOD row (by its key) or a short row naming TOD.
TOD_ROWS_JS = """(name) => {
  const seen = new Set(); const out = [];
  const keep = (el) => { if (seen.has(el) || !el.getClientRects().length) return;
    seen.add(el); out.push(el.innerText.replace(/\\s+/g, ' ').trim()); };
  document.querySelectorAll('[data-reform=tod], [data-key=tod], [data-id=tod]').forEach(keep);
  document.querySelectorAll('li, tr, [role=row]').forEach((el) => {
    const t = el.innerText || '';
    if (t.includes(name) && t.length < 400 && !el.querySelector('li, tr')) keep(el);
  });
  return out; }"""


def saved(st: str, name: str) -> dict:
    return read_saved(DATA / st / name)


def run_of(st: str, key: str) -> dict:
    return saved(st, f"runs/{key}.json")


def need_me_tod_not_measured() -> None:
    """Skip a Maine "not measured" check once Maine's export carries TOD as measured.

    Maine's TOD reads "not measured" only while too few of its bus stops have a read schedule;
    with its agency feeds read it is measured (partial footprint), and Vermont's test below
    covers the measured case.
    """
    need("ME")
    view = (run_of("ME", "tod").get("status_views") or {}).get("tod") or {}
    if view.get("shown") is not False:
        pytest.skip("Maine's export carries TOD as measured; the measured case is checked below")


def need(*states: str) -> None:
    for st in states:
        if not (DATA / st / "runs" / "package.json").is_file():
            pytest.skip(f"no committed export for {st} in web/public/data (mid-export?)")
        if "evidence" not in run_of(st, "package"):
            pytest.skip(f"the export for {st} carries no evidence labels yet (older export)")


def open_page(
    browser, url, size, route, motion_pref="no-preference", wide=True, details=True, go=True
):
    phone = size["width"] < 768
    context = browser.new_context(
        viewport=size, is_mobile=phone, has_touch=phone, reduced_motion=motion_pref
    )
    context.add_init_script(TOUR_SEEN)
    context.add_init_script(motion.SHIFT_JS)
    if wide:
        context.add_init_script(WIDE)
    if details:
        context.add_init_script(DETAILS)
    page = context.new_page()
    watch = shell.Watch(page, url)
    if go:
        page.goto(f"{url}{route}")
    return context, page, watch


def quiet(page, ms: int = 1200) -> None:
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)


def counts_of(st: str) -> Counter:
    rows = saved(st, "ledger.json")["parameters"]
    assert all(r.get("evidence_class") for r in rows), st
    return Counter(r["evidence_class"] for r in rows)


def label_of(st: str) -> dict:
    """Class id -> the export's label (ledger rows), plus the rule file's for classes no row has."""
    out = {
        k: " ".join(v["label"].split())
        for k, v in yaml.safe_load(RULES.read_text())["classes"].items()
    }
    for r in saved(st, "ledger.json")["parameters"]:
        out[r["evidence_class"]] = r["evidence_words"]["label"]
    return out


# ---------------------------------------------------------------------------------------------
# Methods ledger: legend counts and the filter
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("st", ["PA", "ME"])
def test_ledger_legend_counts_equal_the_export(browser, site_url, st, size):
    need(st)
    want = counts_of(st)
    labels = label_of(st)
    context, page, watch = open_page(browser, site_url, size, f"#/method?v=1&s={st}&r=adu")
    legend = page.get_by_test_id("ledger-legend")
    expect(legend).to_be_visible(timeout=60000)
    quiet(page, 600)
    got = {}
    for li in legend.locator("li").all():
        cls = li.get_attribute("data-class")
        assert li.locator(".ev-label").inner_text().strip() == labels[cls]
        got[cls] = int(li.get_by_test_id("ev-count").inner_text())
    assert len(got) == 6, got
    assert got == {k: want.get(k, 0) for k in got}, (got, want)
    # Every row shows its class in the export's words.
    rows = saved(st, "ledger.json")["parameters"]
    cells = page.get_by_test_id("ledger-class")
    expect(cells).to_have_count(min(len(rows), 200))
    first = [c.get_attribute("data-class") for c in cells.all()[:20]]
    assert first == [r["evidence_class"] for r in rows[:20]]
    # Filter: one class, then all again.
    pick = max(want, key=lambda k: (k != "judgement", want[k]))  # a small class
    legend.locator(f"li[data-class={pick}] button").click()
    expect(cells).to_have_count(min(want[pick], 200))
    assert {c.get_attribute("data-class") for c in cells.all()} == {pick}
    expect(page.locator("#ledger [role=status]")).to_contain_text(f"{want[pick]} of {len(rows)}")
    if size is PHONE:
        for b in legend.locator("button").all():
            box = b.bounding_box()
            assert box["height"] >= 44, box
    legend.locator(f"li[data-class={pick}] button").click()
    expect(cells).to_have_count(min(len(rows), 200))
    assert watch.problems == []
    context.close()


def test_methods_page_shows_the_baseline_range_kind(browser, site_url):
    need("PA", "ME")
    for st in ("PA", "ME"):
        base = run_of(st, "baseline")["evidence"]["baseline"]
        context, page, watch = open_page(browser, site_url, DESKTOP, f"#/method?v=1&s={st}&r=adu")
        kind = page.get_by_test_id("baseline-range-kind")
        expect(kind).to_have_text(f"{base['range_tag']} · {base['range_words']}", timeout=60000)
        assert (
            "likely" not in kind.inner_text().lower()
        )  # the baseline's range is not called likely
        assert watch.problems == []
        context.close()


# ---------------------------------------------------------------------------------------------
# Right panel: the evidence strip
# ---------------------------------------------------------------------------------------------


def strip_state(page) -> dict:
    return page.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll(
          '[data-zone=right] [data-testid=evidence-row]')]
          .map((r) => [r.dataset.reform, {
            counts: Object.fromEntries([...r.querySelectorAll('[data-testid=ev-chip]')]
              .map((c) => [c.dataset.class, Number(c.querySelector('.ev-n').textContent)])),
            top: [...r.querySelectorAll('.ev-top-item')].map((t) => t.dataset.class),
            off: Boolean(r.querySelector('[data-testid=ev-not-measured]')),
          }]))"""
    )


@pytest.mark.parametrize(
    ("st", "key"), [("PA", "adu"), ("PA", "package"), ("ME", "tod"), ("VT", "tod")]
)
def test_strip_equals_the_run_reply(browser, site_url, st, key):
    need(st)
    reply = run_of(st, key)
    reforms = PACKAGE if key == "package" else [key]
    context, page, watch = open_page(
        browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r={','.join(reforms)}"
    )
    strip = page.locator("[data-zone=right] [data-testid=evidence-strip]")
    expect(strip).to_be_visible(timeout=60000)
    quiet(page)
    got = strip_state(page)
    ev = reply["evidence"]["reforms"]
    assert list(got) == [k for k in reforms if k in ev], got
    for k, row in got.items():
        mix = ev[k]["evidence_mix"]
        assert row["counts"] == {c: n for c, n in mix["counts"].items() if n > 0}, (k, row, mix)
        assert row["top"] == [t["evidence_class"] for t in mix["top_inputs"]], (k, row)
        assert row["off"] == (mix["result_class"] == "not_measured"), (k, row)
    tag = (reply["evidence"]["package"] if len(reforms) > 1 else None) or ev[reforms[0]]
    expect(strip.get_by_test_id("range-kind")).to_have_text(f"Likely range: {tag['range_tag']}")
    assert tag["range_tag"] == "simulation range, not checked against past reforms"
    # A press on a count opens the Methods ledger filtered to that class.
    chip = strip.get_by_test_id("ev-chip").first
    cls = chip.get_attribute("data-class")
    chip.click()
    legend = page.get_by_test_id("ledger-legend")
    expect(legend.locator(f"li[data-class={cls}] button")).to_have_attribute(
        "aria-pressed", "true", timeout=60000
    )
    cells = page.get_by_test_id("ledger-class")
    expect(cells.first).to_be_attached()
    assert {c.get_attribute("data-class") for c in cells.all()} == {cls}
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# Maine TOD: "Not measured", never zero; Vermont TOD: measured
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
def test_maine_tod_switch_reads_not_measured(browser, site_url, size):
    need_me_tod_not_measured()
    ranking = saved("ME", "comparisons/ranking.json")["ranking"]
    nm = {m["reform"]: m for m in ranking["not_measured"]}
    assert "tod" in nm
    # From the baseline, so a press leaves TOD alone (a mix the static site has saved).
    context, page, watch = open_page(browser, site_url, size, "#/state?v=1&s=ME&r=")
    shell.open_controls(page)
    sw = page.locator('[data-testid=ctl-reforms] .switch[data-reform="tod"]')
    if size is PHONE:
        page.locator(".sheet-handle").click()
    chip = sw.locator(".switch-value [data-testid=not-measured]")
    expect(chip).to_have_text("Not measured", timeout=60000)
    assert "not-measured" in chip.get_attribute("class")
    assert sw.locator(".switch-value").get_attribute("title") == nm["tod"]["text"]
    assert not UNITS.search(sw.inner_text()) and "n/a" not in sw.inner_text()
    # Still switchable.
    assert sw.get_attribute("aria-disabled") is None
    sw.click()
    expect(sw).to_have_attribute("aria-pressed", "true")
    assert watch.problems == []
    context.close()


def test_vermont_tod_is_measured_not_hidden(browser, site_url):
    need("VT")
    ranking = saved("VT", "comparisons/ranking.json")["ranking"]
    assert "tod" not in {m["reform"] for m in ranking.get("not_measured") or []}
    want = saved("VT", "runs/tod.json")["explanation"]["headline"]["numbers"]
    added = next(x for x in want if x["key"] == "added")["shown"]
    # Controls carry no figures; the measured range is a result: the headline of TOD alone.
    context, page, watch = open_page(browser, site_url, DESKTOP, "#/state?v=1&s=VT&r=tod")
    sw = page.locator('[data-testid=ctl-reforms] .switch[data-reform="tod"]')
    expect(sw).to_be_visible(timeout=60000)
    assert sw.get_by_test_id("not-measured").count() == 0
    lead = page.locator('[data-zone="right"] [data-testid=pv-lead]')
    expect(lead.get_by_test_id("headline-middle")).to_have_text(
        f"middle {added['p50']}", timeout=60000
    )
    assert "Not measured" not in lead.inner_text()
    assert watch.problems == []
    context.close()


def test_maine_state_screen_shows_no_zero_for_tod(browser, site_url):
    need_me_tod_not_measured()
    context, page, watch = open_page(browser, site_url, DESKTOP, "#/state?v=1&s=ME&r=tod")
    strip = page.locator("[data-zone=right] [data-testid=evidence-strip]")
    expect(strip).to_be_visible(timeout=60000)
    quiet(page)
    expect(strip.get_by_test_id("ev-not-measured")).to_have_text("Not measured")
    expect(
        page.locator("[data-zone=right]").get_by_text("Not measured", exact=True).first
    ).to_be_visible()
    text = page.locator("main, [data-zone]").all_inner_texts()
    hits = sorted(
        {
            m.group(0)
            for t in text
            for m in re.finditer(r"(?<![\d,.])0 (?:units|homes)\b[^\n]{0,40}", t)
        }
    )
    assert hits == [], hits
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("route", ["state", "compare", "slides"])
def test_maine_no_figure_for_statewide_tod(browser, site_url, route):
    need_me_tod_not_measured()
    context, page, watch = open_page(browser, site_url, DESKTOP, f"#/{route}?v=1&s=ME&r={FIVE}")
    page.wait_for_timeout(1500)
    quiet(page, 2000)
    rows = page.evaluate(TOD_ROWS_JS, "Transit-oriented density")
    if route != "slides":  # the slides name the package; TOD may have no row of its own there
        assert rows, route
    lines = [
        ln
        for ln in page.locator("body").inner_text().split("\n")
        if "Transit-oriented density" in ln
    ]
    rows += [ln for ln in lines if len(ln) < 400]
    bad = [
        r for r in rows if UNITS.search(r) and "Not measured" not in r and "not measured" not in r
    ]
    assert bad == [], bad
    assert watch.problems == []
    context.close()


def need_me_tod_measured_zero() -> None:
    """Skip unless Maine's export carries TOD as measured and adding none (likely 0 to 0)."""
    need("ME")
    run = run_of("ME", "tod")
    view = (run.get("status_views") or {}).get("tod") or {}
    lead = next(x for x in run["explanation"]["headline"]["numbers"] if x["key"] == "added")
    if view.get("shown") is False or (lead["p10"], lead["p50"], lead["p90"]) != (0, 0, 0):
        pytest.skip("Maine's TOD is not a measured zero in this export")


ZERO_RANGE = re.compile(r"(?<![\d,.])0(\s*units|\s*homes)?\s*(to|\u2013|-)\s*0(?![\d,.%])")


@pytest.mark.parametrize(
    "route",
    ["state?v=1&s=ME&r=tod", f"state?v=1&s=ME&r={FIVE}", f"compare?v=1&s=ME&r={FIVE}",
     "slides?v=1&s=ME&r=tod"],
    ids=["state-tod", "state-five", "compare-five", "slides-tod"],
)  # fmt: skip
def test_maine_measured_zero_tod_reads_0_measured(browser, site_url, route):
    """Maine's TOD, measured and adding none, reads "0 (measured)": never "0 to 0" or "0-0"."""
    need_me_tod_measured_zero()
    context, page, watch = open_page(browser, site_url, DESKTOP, f"#/{route}")
    if route.startswith("slides"):
        big = page.locator(".slide-big-value").first
        expect(big).to_have_text("0 (measured)", timeout=60000)
        texts = [page.locator(".slide-big").first.inner_text()]
    elif route.startswith("compare"):
        cell = page.locator('[data-testid=cmp-each] .bar-row[data-key="tod"]')
        expect(cell).to_contain_text("0 (measured)", timeout=60000)
        texts = [cell.inner_text()]
    elif route.endswith("r=tod"):
        lead = page.locator('[data-zone="right"] [data-testid=pv-lead] .lead-number')
        expect(lead).to_have_text("0 (measured)", timeout=60000)
        texts = [page.locator('[data-zone="right"] [data-testid=pv-lead]').inner_text()]
    else:
        row = page.locator('[data-zone="right"] [data-testid=each-alone] [data-reform="tod"]')
        expect(row.get_by_test_id("reform-value")).to_have_text("0 (measured)", timeout=60000)
        texts = [row.inner_text()]
    quiet(page)
    texts += page.evaluate(TOD_ROWS_JS, "Transit-oriented density")
    bad = [t for t in texts if ZERO_RANGE.search(t)]
    assert bad == [], bad
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# Thin data; authorized and net
# ---------------------------------------------------------------------------------------------


def test_thin_tag_says_what_it_means(browser, site_url):
    """The thin-data tag's tooltip, with Maine flagged thin in the served states list.

    The hold-out study now holds every shipped state, so no state is thin in the export; the
    list is served with Maine flagged so the tag and its tooltip are still checked.
    """
    need("ME")
    words = run_of("ME", "adu")["evidence"]["baseline"]["range_words"]
    listed = json.loads((DATA / "states.json").read_text(encoding="utf-8"))
    flagged = {**listed, "states": [dict(s, thin=s["code"] == "ME") for s in listed["states"]]}
    context, page, watch = open_page(browser, site_url, DESKTOP, "#/state?v=1&s=ME&r=adu", go=False)
    page.route("**/states.json", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(flagged)))  # fmt: skip
    page.goto(f"{site_url}#/state?v=1&s=ME&r=adu")
    tag = page.locator('[data-testid=state-wheel] li[data-code="ME"] [data-testid=thin-tag]')
    expect(tag).to_have_attribute("title", re.compile(re.escape(words)), timeout=60000)
    title = tag.get_attribute("title")
    assert "hold-out" in title and "borrowed" not in title.lower(), title
    for other in page.locator("[data-testid=state-wheel] [data-testid=thin-tag]").all():
        t = other.get_attribute("title")
        assert "hold-out" in t and "borrowed" not in t.lower(), t
    assert watch.problems == []
    context.close()


def test_pa_missing_middle_authorized_and_net(browser, site_url):
    need("PA")
    reply = run_of("PA", "missing_middle")
    nums = reply["explanation"]["numbers"]
    gn = reply["reform_results"]["missing_middle"]["gross_net"]
    context, page, watch = open_page(
        browser, site_url, DESKTOP, "#/state?v=1&s=PA&r=missing_middle"
    )
    strip = page.locator('[data-part=gross-net][data-reform="missing_middle"]')
    expect(strip).to_be_visible(timeout=60000)
    quiet(page)
    # The unit line sits in the headline's Details.
    expect(shell.lead_details(page).get_by_test_id("unit-line")).to_contain_text("authorized")
    want = {
        "authorized": nums["reform_results.missing_middle.added"]["shown"]["p50"],
        "net": nums["reform_results.missing_middle.gross_net.net_stock"]["shown"]["p50"],
    }
    for row, value in want.items():
        li = strip.locator(f'.ig-gn[data-row="{row}"]')
        own = li.get_by_test_id("gn-value").evaluate(
            "el => { const c = el.cloneNode(true);"
            " c.querySelectorAll('.tick-roll, small').forEach((n) => n.remove());"
            " return c.textContent.trim(); }"
        )
        assert own == value, (row, own, value)
    assert (
        strip.locator('.ig-gn[data-row="net"] .hbar-label').get_attribute("title")
        == gn["net_stock"]["name"]
    )
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------------------------------------
# Motion: layout shift, reduced motion, phone
# ---------------------------------------------------------------------------------------------


@pytest.mark.perf_budget
@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("st", ["PA", "OR"])
def test_layout_shift_on_a_scenario_change(browser, site_url, st, size):
    need(st)
    context, page, watch = open_page(browser, site_url, size, f"#/state?v=1&s={st}&r=adu")
    want = motion.headline(st, "adu")["added"]
    expect(page.locator(".lead-number").first).to_have_text(
        f"{want['p10']} to {want['p90']}", timeout=60000
    )
    quiet(page, 1500)
    seen, cls = motion.change_to_all_five(page, st, "expanded")
    final = motion.headline(st, "package")["added"]
    assert seen[-1] == f"{final['p10']} to {final['p90']}", seen[-3:]
    assert cls <= CHANGE_CLS, f"layout shift on a scenario change {cls:.4f}"
    expect(page.locator("[data-zone=right] [data-testid=evidence-row]")).to_have_count(
        len([k for k in PACKAGE if k in run_of(st, "package")["evidence"]["reforms"]])
    )
    if size is PHONE:
        page.locator("[data-zone=right] [data-testid=evidence-strip]").scroll_into_view_if_needed()
        for a in page.locator("[data-zone=right] [data-testid=ev-chip]").all():
            if a.is_visible():
                assert a.bounding_box()["height"] >= 44, a.bounding_box()
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["PA", "OR"])
def test_reduced_motion_strip_is_final_at_once(browser, site_url, st):
    need(st)
    context, page, watch = open_page(
        browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r=adu", motion_pref="reduce"
    )
    expect(page.locator("[data-zone=right] [data-testid=evidence-strip]")).to_be_visible(
        timeout=60000
    )
    quiet(page)
    final_rows = len([k for k in PACKAGE if k in run_of(st, "package")["evidence"]["reforms"]])
    # Watch every frame: the first frame the strip shows all five rows, its text is the last.
    page.evaluate(
        """([hash, n]) => new Promise((done) => {
          const seen = []; window.__strip = seen; location.hash = hash;
          const t0 = performance.now();
          const step = () => { const rows = document.querySelectorAll(
              '[data-zone=right] [data-testid=evidence-row]');
            const s = document.querySelector('[data-zone=right] [data-testid=evidence-strip]');
            if (rows.length === n) seen.push(s.innerText);
            if (performance.now() - t0 < 20000 && seen.length < 3) requestAnimationFrame(step);
            else done(); };
          step(); })""",
        [f"#/state?v=1&s={st}&r={FIVE}", final_rows],
    )
    seen = page.evaluate("window.__strip")
    assert seen and len(set(seen)) == 1, seen
    left = page.evaluate(f"() => new Promise((d) => setTimeout(() => d(({RUNNING_JS})()), 100))")
    assert left == [], left
    quiet(page)
    assert page.locator("[data-zone=right] [data-testid=evidence-strip]").inner_text() == seen[0]
    assert watch.problems == []
    context.close()
