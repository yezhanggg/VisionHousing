"""Browser checks for the county atlas and the county model card (both on Methods & GitHub).

The atlas sits in the Methods & GitHub page's County model check part, under the card, and is
drawn once that part's "Details" fold is opened (the page opens it here, as a reader would).

The national county model is a check on the baseline that never feeds an estimate. Until its
first real fit there is no real reply, so the "built" checks answer the page's request with a
reply built by the model's own code on its synthetic example (``pipeline.run_fixture`` and
``payload.build_payload``, the same schema the live route sends), with its 180 synthetic
counties laid over the real county codes of the outline file (``edition.synthetic`` stays
true, and the page says "Synthetic test numbers"). Connecticut's planning regions are listed
as left out, as the real model lists them. Checks:

- the map draws (the fill canvas is not blank) and a county pointed at or tapped shows its
  name, its middle and range, its last five years and the shipped rule's figure, equal to the
  reply's values; a left-out county is hatched grey and says "No result" with the reason;
- the four views switch by button (legend from the server's class labels); the held-out view
  prints the server's coverage for the chosen division;
- the county table: one state, every county of that state in the reply, sorted by a column,
  and a row's button shows that county on the map (keyboard only);
- the not-built path, live (Testland has no results: the route says "not_built") and static
  (a site built without the file asks for nothing): the atlas and the card say "not in this
  build" and never show a number;
- the Method & data card prints the shipped baseline and the county model side by side and
  the server's two sentences, and all four model rows of the picked hold-out;
- at 360 and 390 pixels nothing scrolls sideways and the view buttons are at least 44 px
  tall; with reduced motion nothing animates; no console error under the real CSP, no
  request to another host; frame gaps while the views switch stay short;
- the words the context layer bans never appear in the atlas or the card.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import Page, expect
from test_shell import DESKTOP, SHOTS

from visionhousing.context.wording import banned_hits

base_url = shell.base_url
static_url = shell.static_url
browser = shell.browser

ROOT = Path(__file__).resolve().parents[2]
SHAPES = ROOT / "web" / "js" / "content" / "us-counties.json"
OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
ROUTE = "**/api/v1/context/county-model*"
NOT_BUILT = "The county model is not in this build."
# The page that holds the atlas: Methods & GitHub, in its County model check part.
ATLAS_PAGE = "#/method?v=1&s=TL"

# Census divisions and regions of the states (the Census Bureau's fixed classification;
# identifiers for the test reply, not measured values).
DIVISIONS = {
    1: "CT ME MA NH RI VT",
    2: "NJ NY PA",
    3: "IL IN MI OH WI",
    4: "IA KS MN MO NE ND SD",
    5: "DE DC FL GA MD NC SC VA WV",
    6: "AL KY MS TN",
    7: "AR LA OK TX",
    8: "AZ CO ID MT NV NM UT WY",
    9: "AK CA HI OR WA",
}
REGION = {1: 1, 2: 1, 3: 2, 4: 2, 5: 3, 6: 3, 7: 3, 8: 4, 9: 4}


def _fake_saved_run(folder: Path, state: str) -> None:
    """A saved baseline for one state (the reply's `beside` block reads it)."""
    d = folder / state
    d.mkdir(parents=True, exist_ok=True)
    summary = {
        "state": state,
        "baseline": {
            "name": "baseline permitted units 2027-2031, state",
            "p10": 2000.0,
            "p50": 3000.0,
            "p90": 4000.0,
        },
        "hashes": {"code": "a" * 64, "data": "b" * 64, "assumptions": "c" * 64},
        "seed": 0,
        "draws": 2000,
    }
    (d / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "baseline-card.json").write_text(
        json.dumps({"forecast_window": [2027, 2031]}), encoding="utf-8"
    )


def laid_over_real_codes(reply: dict, shapes: dict, beside_state: str = "TL") -> dict:
    """The example reply with its synthetic counties laid over the outline file's real codes.

    Each real county (Connecticut's planning regions excepted: they are listed as left out)
    takes the values of synthetic county ``k mod n``; the states block gets one row per real
    state with its Census division and region. Everything else in the reply is kept.
    """
    out = json.loads(json.dumps(reply))
    c = reply["counties"]
    n = len(c["fips"])
    s = reply["states"]
    abbr = dict(zip(shapes["states"]["fips"], shapes["states"]["abbr"], strict=True))
    names = dict(zip(shapes["states"]["abbr"], shapes["states"]["name"], strict=True))
    div = {st: d for d, sts in DIVISIONS.items() for st in sts.split()}
    codes = sorted(names)
    states = {k: [] for k in s}
    for i, code in enumerate(codes):
        donor = i % len(s["code"])
        for k in s:
            states[k].append(s[k][donor])
        states["code"][i] = code
        states["fips"][i] = next(f for f, a in abbr.items() if a == code)
        states["name"][i] = names[code]
        states["division"][i] = div[code]
        states["region"][i] = REGION[div[code]]
        states["has_pack"][i] = False
    out["states"] = states
    counties = {k: [] for k in c}
    left = {"fips": [], "name": [], "state": [], "reason": []}
    k = 0
    for fips, name in zip(shapes["counties"]["fips"], shapes["counties"]["name"], strict=True):
        st = abbr[fips[:2]]
        if st == "CT":
            left["fips"].append(fips)
            left["name"].append(name)
            left["state"].append(st)
            left["reason"].append("no_continuous_record")
            continue
        donor = k % n
        k += 1
        for key in c:
            counties[key].append(c[key][donor])
        counties["fips"][-1] = fips
        counties["name"][-1] = name
        counties["state"][-1] = codes.index(st)
    out["counties"] = counties
    out["left_out"] = {**reply["left_out"], **left, "count": len(left["fips"])}
    for b in out.get("beside", []):
        b["state"] = beside_state
    return out


@pytest.fixture(scope="module")
def reply(tmp_path_factory) -> dict:
    from visionhousing.context.county_model import payload as pl
    from visionhousing.context.county_model import pipeline

    work = tmp_path_factory.mktemp("county-model")
    out = pipeline.run_fixture(work)
    saved = work / "saved"
    _fake_saved_run(saved, "PA")
    body = pl.build_payload(results=out.results, sidecar=out.sidecar, static_data=saved)
    assert body["status"] == "ok" and body["edition"]["synthetic"] is True
    return laid_over_real_codes(body, json.loads(SHAPES.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def shapes() -> dict:
    return json.loads(SHAPES.read_text(encoding="utf-8"))


def shot(page: Page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"county-atlas-{name}.png"), full_page=False)


def open_part(page: Page) -> None:
    """Open the County model check part's "Details" fold (the atlas is drawn when it opens)."""
    fold = page.get_by_test_id("mp-more-county-model")
    expect(fold).to_be_attached(timeout=30000)
    if not fold.evaluate("el => el.open"):
        fold.locator(":scope > summary").click()


def open_page(
    browser,
    url: str,
    *,
    reply: dict | None = None,
    viewport=DESKTOP,
    reduced: bool = True,
    hash_: str = ATLAS_PAGE,
    **options,
):
    context = browser.new_context(
        viewport=viewport, reduced_motion="reduce" if reduced else "no-preference", **options
    )
    page = context.new_page()
    watch = shell.Watch(page, url)
    asked: list[str] = []
    page.on(
        "request",
        lambda r: ("county-model" in r.url or "county_model" in r.url) and asked.append(r.url),
    )
    if reply is not None:
        page.route(
            ROUTE,
            lambda route: route.fulfill(
                status=200, content_type="application/json", body=json.dumps(reply)
            ),
        )
    page.goto(f"{url}{hash_}")
    if hash_.startswith("#/method"):
        open_part(page)
    return context, page, watch, asked


def to_atlas(page: Page, more: bool = True):
    """The atlas, loaded; with ``more`` its fold (other views, table, how it was tested) open."""
    atlas = page.get_by_test_id("county-atlas")
    atlas.scroll_into_view_if_needed()
    expect(atlas).not_to_have_attribute("data-status", "loading", timeout=30000)
    fold = page.get_by_test_id("ca-more")
    if more and fold.count() and not fold.evaluate("el => el.open"):
        fold.locator("summary").click()
    return atlas


def rate(x: float) -> str:
    return f"{x:,.2f}"


def point_of(page: Page, shapes: dict, fips: str) -> tuple[float, float]:
    """Page coordinates of a county's label point (the outline file's point inside it)."""
    i = shapes["counties"]["fips"].index(fips)
    cx, cy = shapes["counties"]["cx"][i], shapes["counties"]["cy"][i]
    box = page.get_by_test_id("ca-map").bounding_box()
    s = min(box["width"] / shapes["frame"]["width"], box["height"] / shapes["frame"]["height"])
    ox = (box["width"] - shapes["frame"]["width"] * s) / 2
    oy = (box["height"] - shapes["frame"]["height"] * s) / 2
    return box["x"] + ox + (cx + 0.5) * s, box["y"] + oy + (cy + 0.5) * s


def canvas_inked(page: Page) -> int:
    """How many sampled pixels of the showing fill canvas are not empty."""
    return page.evaluate(
        """() => {
          const cv = document.querySelector('.ca-canvas.is-shown');
          if (!cv) return 0;
          const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
          let n = 0;
          for (let i = 3; i < d.length; i += 4 * 97) if (d[i] > 0) n += 1;
          return n;
        }"""
    )


# ---------------------------------------------------------------- built (live, example reply)


def test_map_draws_and_a_county_shows_the_reply_values(browser, base_url, reply, shapes):
    context, page, watch, _ = open_page(browser, base_url, reply=reply)
    atlas = to_atlas(page)
    expect(atlas).to_have_attribute("data-status", "ok")
    # The map in the middle of the window, clear of the fixed top bar.
    page.get_by_test_id("ca-map").evaluate("el => el.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    expect(page.get_by_test_id("ca-synthetic")).to_have_text("Synthetic test numbers")
    assert canvas_inked(page) > 500
    labels = reply["classes"]["p50"]["labels"]
    expect(page.get_by_test_id("ca-legend").locator("li")).to_have_count(len(labels) + 1)
    # A county in the middle of the country (Kansas), clicked at its label point.
    c = reply["counties"]
    j = next(i for i, f in enumerate(c["fips"]) if f.startswith("20"))
    page.mouse.click(*point_of(page, shapes, c["fips"][j]))
    card = page.get_by_test_id("ca-county")
    expect(card).to_have_attribute("data-fips", c["fips"][j])
    expect(card).to_contain_text(c["name"][j])
    expect(page.get_by_test_id("ca-p50")).to_have_text(rate(c["p50"][j]))
    expect(page.get_by_test_id("ca-range")).to_have_text(
        f"{rate(c['p10'][j])} to {rate(c['p90'][j])}"
    )
    expect(page.get_by_test_id("ca-rate5")).to_have_text(rate(c["rate_5y"][j]))
    expect(page.get_by_test_id("ca-shipped")).to_have_text(rate(c["shipped_rule"][j]))
    shot(page, "picked")
    # A left-out county (Connecticut): grey, "No result" and the reason in words.
    ct = reply["left_out"]["fips"][0]
    page.mouse.click(*point_of(page, shapes, ct))
    expect(card).to_have_attribute("data-fips", ct)
    expect(card).to_contain_text("No result")
    expect(card).to_contain_text(reply["left_out"]["reasons"]["no_continuous_record"])
    assert banned_hits(atlas.inner_text()) == []
    assert watch.problems == []
    context.close()


@pytest.mark.perf_budget
def test_views_switch_and_the_held_out_view_prints_the_reply(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply, reduced=False)
    atlas = to_atlas(page)
    page.wait_for_timeout(800)
    page.evaluate(
        """() => { window.__long = [];
          new PerformanceObserver((l) => {
            for (const e of l.getEntries()) window.__long.push(e.duration);
          }).observe({ type: "longtask" }); }"""
    )
    # Frame gaps while each view cross-fades (software rendering): short; no long task.
    gaps: list[float] = []
    for view, n in (("type", 3), ("past_error", 5), ("p50", 5)):
        page.evaluate(
            """() => { window.__gaps = []; let last = 0; const end = performance.now() + 400;
              const tick = (t) => { if (last) window.__gaps.push(t - last); last = t;
                if (t < end) requestAnimationFrame(tick); };
              requestAnimationFrame(tick); }"""
        )
        atlas.locator(f'.ca-view[data-view="{view}"]').click()
        expect(atlas).to_have_attribute("data-view", view)
        expect(page.get_by_test_id("ca-legend").locator("li")).to_have_count(n + 1)
        page.wait_for_timeout(500)
        gaps += page.evaluate("window.__gaps")
    gaps.sort()
    assert gaps, "no frame recorded"
    assert gaps[len(gaps) // 2] <= 34, gaps
    assert max(page.evaluate("window.__long"), default=0) <= 200
    atlas.locator('.ca-view[data-view="holdout"]').click()
    held = page.get_by_test_id("ca-holdout")
    expect(held).to_be_visible()
    held.locator("select").select_option("d2")
    g = reply["groups"]
    i = next(
        k
        for k in range(len(g["kind"]))
        if g["kind"][k] == "census_division"
        and g["holdout"][k] == "space_and_time"
        and g["model"][k] == reply["named_model"]
        and str(g["group"][k]) == "2"
    )
    expect(page.get_by_test_id("ca-coverage")).to_have_text(f"{round(g['coverage'][i] * 100)}%")
    expect(page.get_by_test_id("ca-miss")).to_have_text(f"{round(g['typical_miss'][i] * 100)}%")
    shot(page, "held-out")
    # Only opacity (the fill cross-fade) and colours ever move.
    props = page.evaluate(
        """() => document.getAnimations().flatMap((a) => a.transitionProperty
             ? [a.transitionProperty]
             : (a.effect?.getKeyframes?.() || []).flatMap((k) => Object.keys(k)))"""
    )
    allowed = {
        "opacity",
        "transform",
        "color",
        "background-color",
        "offset",
        "easing",
        "composite",
        "computedOffset",
    }
    assert set(props) <= allowed, props
    assert watch.problems == []
    context.close()


def test_county_table_by_keyboard(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply)
    atlas = to_atlas(page)
    button = atlas.get_by_role("button", name="County table")
    button.focus()
    page.keyboard.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "true")
    table = page.get_by_test_id("ca-table")
    table.locator("select").select_option("KS")
    ks = reply["states"]["code"].index("KS")
    rows = [i for i, s in enumerate(reply["counties"]["state"]) if s == ks]
    expect(table.locator("tbody tr")).to_have_count(len(rows))
    # Sorted by the middle, highest first.
    top = max(rows, key=lambda i: reply["counties"]["p50"][i])
    expect(table.locator("tbody tr").first.locator("td").first).to_have_text(
        rate(reply["counties"]["p50"][top])
    )
    pick = table.locator("tbody tr").first.locator(".ca-row-pick")
    pick.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("ca-county")).to_have_attribute(
        "data-fips", reply["counties"]["fips"][top]
    )
    # Sort by name: the first row is the first name in the alphabet.
    table.get_by_role("button", name="County", exact=True).click()
    first = sorted(reply["counties"]["name"][i] for i in rows)[0]
    expect(table.locator("tbody tr").first.locator("th")).to_contain_text(first)
    shot(page, "table")
    assert watch.problems == []
    context.close()


def test_method_card_sets_the_two_ranges_side_by_side(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply, hash_="#/method?v=1&s=TL")
    card = page.locator("#county-model")
    expect(card.get_by_test_id("cm-body")).to_be_visible(timeout=30000)
    b = next(x for x in reply["beside"] if x["state"] == "TL")
    expect(card.get_by_test_id("cm-shipped")).to_contain_text(f"{round(b['shipped']['p50']):,}")
    mid = (b.get("county_model") or {}).get("p50")
    # A state with a county left out is "not compared": the model's side shows no number.
    expect(card.get_by_test_id("cm-model")).to_contain_text(
        "—" if mid is None else f"{round(mid):,}"
    )
    sentences = card.get_by_test_id("cm-sentences").locator("li")
    assert sentences.all_inner_texts() == b["sentences"]
    rows = card.get_by_test_id("cm-scores").locator("tbody tr")
    expect(rows).to_have_count(len(reply["models"]))
    card.get_by_test_id("cm-synthetic").scroll_into_view_if_needed()
    assert banned_hits(card.inner_text()) == []
    shot(page, "method-card")
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- not built


def test_not_built_live_says_so_and_shows_no_number(browser, base_url):
    # The route's own "not built" reply (the repository may hold a real build by now).
    from visionhousing.context.county_model import payload as pl
    from visionhousing.context.county_model.settings import load_settings

    body = pl.not_built(load_settings()["words"])
    context, page, watch, asked = open_page(browser, base_url, reply=body)
    atlas = to_atlas(page)
    expect(atlas).to_have_attribute("data-status", "not_built")
    expect(page.get_by_test_id("ca-status")).to_have_text(NOT_BUILT)
    expect(atlas.locator(".ca-views")).to_be_hidden()  # kept in place, hidden and inert
    expect(atlas.get_by_role("button", name="County table")).to_have_count(0)
    assert not any(ch.isdigit() for ch in atlas.locator(".ca-panel").inner_text())
    assert canvas_inked(page) > 500  # plain outlines
    shot(page, "not-built")
    page.goto(f"{base_url}#/method?v=1&s=TL")
    expect(page.locator("#county-model").get_by_test_id("cm-not-built")).to_contain_text(
        NOT_BUILT, timeout=30000
    )
    assert asked, "the live app asks its route"
    assert watch.problems == []
    context.close()


def test_static_site_without_the_file_asks_for_nothing(browser, static_url):
    context, page, watch, asked = open_page(browser, static_url)
    missing: list[str] = []
    page.on("response", lambda r: r.status >= 400 and missing.append(f"{r.status} {r.url}"))
    atlas = to_atlas(page)
    expect(atlas).to_have_attribute("data-status", "not_built")
    expect(page.get_by_test_id("ca-status")).to_have_text(NOT_BUILT)
    page.wait_for_timeout(500)
    assert asked == [] and missing == [], (asked, missing)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- phones, motion


@pytest.mark.parametrize("width", [360, 390])
def test_phone_widths_keep_the_page_still_sideways(browser, base_url, reply, width):
    context, page, watch, _ = open_page(
        browser, base_url, reply=reply, viewport={"width": width, "height": 780}
    )
    atlas = to_atlas(page)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    for h in atlas.locator(".ca-view").evaluate_all(
        "els => els.map(e => e.getBoundingClientRect().height)"
    ):
        assert h >= 44, h
    atlas.get_by_role("button", name="County table").click()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    shot(page, f"phone-{width}")
    assert watch.problems == []
    context.close()


def test_reduced_motion_runs_nothing(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply, reduced=True)
    atlas = to_atlas(page)
    atlas.locator('.ca-view[data-view="type"]').click()
    page.wait_for_timeout(500)
    running = page.evaluate(
        # The tool's reduced-motion rule (tokens.css) leaves 0.01 ms transitions; those are still.
        "() => document.getAnimations().filter((a) => a.effect?.target?.closest?.('.ca')"
        " && a.effect.getComputedTiming().duration > 1)"
        ".map((a) => `${a.effect.target.className} ${a.transitionProperty || a.animationName}`)"
    )
    assert running == [], running
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- review fixes


def _named_row(reply: dict, holdout: str, model: str) -> int:
    r = reply["scores"]["rows"]
    return next(
        i
        for i, (h, m) in enumerate(zip(r["holdout"], r["model"], strict=True))
        if h == holdout and m == model
    )


def _big(reply: dict, years=(2030, 2034)) -> dict:
    """The reply with other target years and counts over a thousand.

    Shows where the page reads the years from and how it writes large counts.
    """
    out = json.loads(json.dumps(reply))
    out["edition"]["target_years"] = list(years)
    for block in (out["scores"]["rows"], out["groups"]):
        block["windows"] = [29120 + k for k in range(len(block["windows"]))]
        block["covered"] = [21592 + k for k in range(len(block["covered"]))]
    return out


def test_lede_prints_the_verdict_and_coverage_and_links_to_the_test(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply)
    atlas = to_atlas(page)
    named = reply["named_model"]
    lines = atlas.get_by_test_id("ca-verdict").locator("p")
    assert lines.all_inner_texts() == [
        reply["scores"]["verdicts"][named]["text"],
        reply["scores"]["sentences"][0],
    ]
    link = atlas.get_by_role("link", name="How this was tested")
    expect(link).to_have_attribute("href", re.compile(r"^#/method\?"))
    link.click()
    card = page.locator("#county-model")
    expect(card.get_by_test_id("cm-body")).to_be_visible(timeout=30000)
    expect(page.locator("#county-model-title")).to_be_focused(timeout=10000)
    assert in_view(page, "#county-model-title")
    assert watch.problems == []
    context.close()


def test_years_and_counts_come_from_the_reply(browser, base_url, reply):
    big = _big(reply)
    context, page, watch, _ = open_page(browser, base_url, reply=big)
    atlas = to_atlas(page)
    c = big["counties"]
    j = next(i for i, f in enumerate(c["fips"]) if f.startswith("20"))
    page.mouse.click(*point_of(page, json.loads(SHAPES.read_text("utf-8")), c["fips"][j]))
    expect(atlas.locator(".ca-big dt")).to_contain_text("2030\u20132034")
    # Screen readers hear the middle and the range apart, not run together.
    said = atlas.locator(".ca-big dd").first.text_content()
    assert re.search(r"\d[^\d]*[A-Za-z][^\d]*\d", said), said
    atlas.locator('.ca-view[data-view="holdout"]').click()
    expect(page.get_by_test_id("ca-holdout")).to_contain_text("of 29,")
    page.goto(f"{base_url}#/method?v=1&s=TL")
    card = page.locator("#county-model")
    expect(card.get_by_test_id("cm-body")).to_be_visible(timeout=30000)
    expect(card.locator(".cm-years")).to_contain_text("2030\u20132034")
    expect(card.get_by_test_id("cm-scores")).to_contain_text("of 29,1")
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("width", [1440, 1024, 390])
def test_held_out_panel_prints_the_band_and_the_shipped_rule_beside(
    browser, base_url, reply, width
):
    context, page, watch, _ = open_page(
        browser, base_url, reply=reply, viewport={"width": width, "height": 900}
    )
    atlas = to_atlas(page)
    button = atlas.locator(".ca-table-btn")
    # What follows the atlas on the page: the next part's card on Methods & GitHub.
    after_atlas = page.locator("#mp-county-model + .mp-card")

    def spot():
        # Page positions (the view buttons sit in the fold under the map, so a press may scroll).
        y = page.evaluate("scrollY")
        return (button.bounding_box()["y"] + y, after_atlas.bounding_box()["y"] + y)

    # The parts above the atlas answer on their own (the data report card is an engine request
    # that can wait its turn, lib/api.js `engineSlot`, and grows the page by its table when it
    # lands): the spot is taken once none of them is still loading, so only the panel can move it.
    expect(page.locator(".method-page .status-line.is-loading")).to_have_count(0, timeout=60000)
    before = spot()
    atlas.locator('.ca-view[data-view="holdout"]').click()
    held = page.get_by_test_id("ca-holdout")
    held.locator("select").select_option("sun_belt")
    expect(held.get_by_test_id("ca-band")).to_have_text(reply["scores"]["band_text"])
    named = reply["named_model"]
    r = reply["scores"]["rows"]
    i = _named_row(reply, "sun_belt", named)
    k = _named_row(reply, "sun_belt", "shipped_rule")
    rows = held.get_by_test_id("ca-hold-rows").locator("tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text(f"{round(r['coverage'][i] * 100)}%")
    expect(rows.nth(0)).to_contain_text(r["band"][i])
    expect(rows.nth(1)).to_contain_text(f"{round(r['coverage'][k] * 100)}%")
    # Rows of a division carry their band word too.
    held.locator("select").select_option("d2")
    expect(held.get_by_test_id("ca-hold-rows").locator("tbody tr")).to_have_count(2)
    # The panel never pushes the table button (or the page) down.
    sizes = page.evaluate(
        """() => ['.ca-map-card', '.ca-panel', '.ca-panel-main', '.ca-hold']
             .map(s => [s, document.querySelector(s)?.getBoundingClientRect().height])"""
    )

    def same(a, b):
        return all(abs(x - y) < 1 for x, y in zip(a, b, strict=True))

    for sel in ("sun_belt", "d2"):
        held.locator("select").select_option(sel)
        assert same(spot(), before), (sel, spot(), before, sizes)
    atlas.locator('.ca-view[data-view="p50"]').click()
    assert same(spot(), before), (spot(), before)
    assert watch.problems == []
    context.close()


def test_method_card_puts_the_named_verdict_under_the_two_sentences(browser, base_url, reply):
    context, page, watch, _ = open_page(browser, base_url, reply=reply, hash_="#/method?v=1&s=TL")
    card = page.locator("#county-model")
    expect(card.get_by_test_id("cm-body")).to_be_visible(timeout=30000)
    named = reply["named_model"]
    v = reply["scores"]["verdicts"][named]
    # The list right after the two `beside` sentences: the named model's verdict and its
    # coverage sentence.
    after = card.get_by_test_id("cm-named").locator("li")
    assert after.all_inner_texts() == [v["text"], v["coverage"]]
    order = card.evaluate(
        """el => [...el.querySelectorAll('[data-testid="cm-sentences"],[data-testid="cm-named"]')]
             .map(x => x.dataset.testid)"""
    )
    assert order == ["cm-sentences", "cm-named"]
    for m, other in reply["scores"]["verdicts"].items():
        if m != named:
            expect(card.get_by_test_id(f"cm-verdict-{m}")).to_contain_text(other["coverage"])
    expect(card).to_contain_text(reply["scores"]["shipped_rule_note"])
    assert watch.problems == []
    context.close()


def in_view(page: Page, selector: str) -> bool:
    return page.evaluate(
        """(sel) => { const b = document.querySelector(sel)?.getBoundingClientRect();
             return !!b && b.height > 0 && b.top >= 0 && b.bottom <= innerHeight; }""",
        selector,
    )


def test_tab_reaches_the_atlas_on_a_phone_the_first_time(browser, base_url, reply):
    """The atlas's fold is in the Tab order once its part is open (Tab from the part's fold)."""
    context, page, watch, _ = open_page(
        browser, base_url, reply=reply, viewport={"width": 390, "height": 844}, reduced=False
    )
    page.wait_for_timeout(500)
    # Tab from the part's fold (the one the reader opened), as the docstring says.
    page.get_by_test_id("mp-more-county-model").locator(":scope > summary").focus()
    reached = False
    for _ in range(40):
        page.keyboard.press("Tab")
        page.wait_for_timeout(60)
        if page.evaluate("document.activeElement.classList.contains('ca-more-sum')"):
            reached = True
            break
    assert reached
    page.keyboard.press("Enter")
    expect(page.locator(".ca-view").first).to_be_visible()
    assert watch.problems == []
    context.close()


def test_county_table_opens_into_view_and_show_on_map_keeps_focus_seen(browser, base_url, reply):
    for viewport in (DESKTOP, {"width": 768, "height": 1024}, {"width": 390, "height": 844}):
        context, page, watch, _ = open_page(browser, base_url, reply=reply, viewport=viewport)
        atlas = to_atlas(page)
        button = atlas.locator(".ca-table-btn")
        button.click()
        expect(button).to_have_attribute("aria-expanded", "true")
        expect(button).to_contain_text("Hide")
        table = page.get_by_test_id("ca-table")
        page.wait_for_timeout(400)
        top = table.bounding_box()["y"]
        assert 0 <= top < viewport["height"], (viewport, top)
        # The unit is printed, and every column fits inside the table's box.
        expect(table.locator("caption")).to_be_visible()
        expect(table.locator("caption")).to_contain_text(reply["unit_short"])
        if viewport["width"] >= 768:
            wrap = table.locator(".ca-table-wrap")
            assert wrap.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), viewport
        # A thin record is explained in words under the table.
        if any(reply["counties"]["thin"]):
            expect(table).to_contain_text(reply["counties_meta"]["thin_text"])
        pick = table.locator(".ca-row-pick").first
        pick.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(600)
        where = page.evaluate(
            """() => { const b = document.activeElement.getBoundingClientRect();
                 return [document.activeElement.className, b.top, b.height, innerHeight]; }"""
        )
        assert "ca-panel" in where[0], (viewport, where)
        assert where[2] > 0 and 0 <= where[1] < where[3], (viewport, where)
        top_of = page.evaluate(
            """() => [document.querySelector('.ca-where')?.getBoundingClientRect().top,
                 document.querySelector('.ca-panel').getBoundingClientRect().top,
                 document.querySelector('.ca-panel').scrollTop, scrollY]"""
        )
        assert top_of[0] is not None and top_of[0] >= 0, (viewport, top_of)
        back = page.get_by_role("button", name="Back to the table")
        back.click()
        expect(pick).to_be_focused()
        assert watch.problems == []
        context.close()


def test_touch_hint_points_to_the_table(browser, base_url, reply):
    context, page, watch, _ = open_page(
        browser,
        base_url,
        reply=reply,
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
    )
    atlas = to_atlas(page)
    expect(atlas.locator(".ca-panel .ca-status")).to_contain_text("county table")
    assert watch.problems == []
    context.close()


def test_thin_record_is_explained_in_the_panel(browser, base_url, reply, shapes):
    c = reply["counties"]
    j = next(
        (i for i, t in enumerate(c["thin"]) if t == 1 and c["fips"][i][:2] not in ("02", "15")),
        None,
    )
    if j is None:
        pytest.fail("the example reply has no thin county")
    context, page, watch, _ = open_page(browser, base_url, reply=reply)
    to_atlas(page)
    page.mouse.click(*point_of(page, shapes, c["fips"][j]))
    expect(page.get_by_test_id("ca-county")).to_contain_text(reply["counties_meta"]["thin_text"])
    assert watch.problems == []
    context.close()


def test_map_label_says_loading_while_the_reply_is_on_its_way(browser, base_url, reply):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    page = context.new_page()
    held: list = []
    page.route(ROUTE, lambda route: held.append(route))
    page.goto(f"{base_url}{ATLAS_PAGE}")
    open_part(page)
    atlas = page.get_by_test_id("county-atlas")
    atlas.scroll_into_view_if_needed()
    page.wait_for_function("() => document.querySelector('.ca-map')")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the page asked for the reply"
    expect(page.get_by_test_id("ca-map")).to_have_attribute("aria-label", "Loading the county map…")
    held[0].fulfill(status=200, content_type="application/json", body=json.dumps(reply))
    expect(atlas).to_have_attribute("data-status", "ok", timeout=30000)
    context.close()
