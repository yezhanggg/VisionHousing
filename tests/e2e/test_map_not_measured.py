"""End-to-end: the map hatches a not-measured reform's counties; a measured zero is shaded.

On the static build with the committed exports, transit-oriented density (TOD) alone:

- Maine (the run's status view: ``shown`` false): every county carries the hatch (the map's
  ``data-gap-counties`` is the county count) and the legend has one row, the view's own word
  ("Not measured") with the gap mark, and no class of homes added (no "Little effect" drawn
  from the zeros);
- Vermont and Wyoming (``shown`` true: measured as zero): the counties are shaded by the
  export's own classes, only "no data" counties are hatched, and no "Not measured" row shows.

What the map shows follows the status each export carries, never a state named in code.
"""

from __future__ import annotations

import pytest

if __name__ != "__main__":
    import test_evidence_labels as ev
    from playwright.sync_api import expect

    browser = ev.browser
    site_url = ev.site_url

DESKTOP = {"width": 1440, "height": 900}


def tod_view(st: str) -> dict | None:
    path = ev.DATA / st / "runs" / "tod.json"
    if not path.is_file():
        pytest.skip(f"no committed TOD run for {st} in web/public/data")
    return (ev.read_saved(path).get("status_views") or {}).get("tod")


def tod_map(st: str) -> dict:
    path = ev.DATA / st / "maps" / "tod.json"
    if not path.is_file():
        pytest.skip(f"no committed TOD map for {st} in web/public/data")
    return ev.read_saved(path)


def open_map(browser, site_url, st):
    context, page, watch = ev.open_page(browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r=tod")
    legend = page.locator(".map-legend")
    expect(legend.locator(".key-step").first).to_be_visible(timeout=60000)
    ev.quiet(page)
    return context, page, watch, legend


@pytest.mark.parametrize("st", ["ME", "VT", "WY"])
def test_map_hatches_only_what_is_not_measured(browser, site_url, st):
    v = tod_view(st)
    reply = tod_map(st)
    counties = reply["counties"]
    context, page, watch, legend = open_map(browser, site_url, st)
    canvas = page.locator(".map-canvas")
    steps = legend.locator(".key-step")
    if v and v["shown"] is False:
        # Not measured: every county hatched, one legend row in the view's word, no class.
        expect(canvas).to_have_attribute("data-gap-counties", str(len(counties)), timeout=60000)
        expect(steps).to_have_count(1)
        row = legend.locator(".key-step[data-class=not_measured]")
        expect(row).to_have_text(v["not_shown"])
        expect(row.locator(".gap-mark[data-gap=unknown]")).to_have_count(1)
        for cls in reply["classes"]:
            assert legend.locator(f".key-step[data-class={cls['id']}]").count() == 0, cls
        assert legend.get_by_text(reply["classes"][0]["word"]).count() == 0
    else:
        # Measured (zero or not): the export's classes; only "no data" counties hatched.
        nodata = sum(1 for c in counties if c.get("class") == "nodata")
        expect(canvas).to_have_attribute("data-gap-counties", str(nodata), timeout=60000)
        assert legend.locator(".key-step[data-class=not_measured]").count() == 0
        assert "Not measured" not in legend.inner_text()
        expect(steps).to_have_count(len(reply["classes"]))
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["ME", "VT"])
def test_alternatives_sheet_follows_the_status(browser, site_url, st):
    """The Alternatives sheet follows the export's flag, never a state named here.

    Not measured (Maine today): the benchmark and rows read "Not measured" (no "middle 0", no
    swing). Measured as zero (Vermont): the benchmark reads "0 (measured)".
    """
    import test_shell as shell

    path = ev.DATA / st / "alternatives.json"
    if not path.is_file():
        pytest.skip(f"no committed alternatives table for {st}")
    part = ev.read_saved(path)["reforms"]["tod"]
    head = part["headline"]
    context, page, watch = ev.open_page(browser, site_url, DESKTOP, f"#/reform?v=1&s={st}&r=tod")
    shell.open_variants(page)
    page.get_by_test_id("alternatives-button").click()
    sheet = page.locator("dialog.alt-sheet")
    expect(sheet.get_by_test_id("alt-table")).to_be_visible(timeout=60000)
    bench = sheet.get_by_test_id("alt-benchmark")
    text = sheet.inner_text()
    if head.get("hidden"):
        expect(bench.get_by_test_id("alt-not-measured")).to_have_text("Not measured")
        built = sum(r["status"] == "built" for r in part["rows"])
        expect(sheet.get_by_test_id("alt-row-not-measured")).to_have_count(built)
        assert "middle 0" not in text and "at the middle" not in text, text
        assert "below in " not in text, text
    elif head.get("mid") == "0" and head.get("range") == "0 to 0":
        expect(bench.get_by_test_id("alt-measured-zero")).to_have_text("0 (measured)")
        assert sheet.get_by_test_id("alt-row-not-measured").count() == 0
    assert watch.problems == []
    context.close()
