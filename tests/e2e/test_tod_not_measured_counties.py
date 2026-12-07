"""End-to-end: a not-measured reform shows no figure, its counties neither.

On the State screen a not-measured reform shows no figure, its counties neither; a reform
measured as zero shows its range.

On the static build with the committed exports, transit-oriented density (TOD) alone:

- Maine (the export's status view: ``shown`` false): the Preview and the Expanded results read
  "Not measured" where a figure would be, with the server's one line on the measured part
  (``status_views.tod.measured.text``, "Measured part only (… bus stops, … agencies): …") as
  the only secondary line; the top-counties card, the Counties tab's rows, the county table and
  a county page read "Not measured"; no "0 units" anywhere on the screen;
- Vermont and Wyoming (``shown`` true: measured as zero): the headline shows the engine's own
  range, no "Not measured" in its place and no measured-part line.

What the screen shows follows the status each export carries, never a state named in code.
"""

from __future__ import annotations

import re

import pytest

if __name__ != "__main__":
    import test_evidence_labels as ev
    from playwright.sync_api import expect

    browser = ev.browser
    site_url = ev.site_url

ZERO = re.compile(r"(?<![\d,.])0 units\b")
DESKTOP = {"width": 1440, "height": 900}


def tod_view(st: str) -> dict | None:
    path = ev.DATA / st / "runs" / "tod.json"
    if not path.is_file():
        pytest.skip(f"no committed TOD run for {st} in web/public/data")
    run = ev.read_saved(path)
    return (run.get("status_views") or {}).get("tod")


def screen_text(page) -> str:
    return "\n".join(page.locator("main, [data-zone]").all_inner_texts())


def test_maine_state_screen_and_counties_read_not_measured(browser, site_url):
    v = tod_view("ME")
    if not v or v["shown"] is not False:
        pytest.skip("Maine's export carries TOD as measured; the measured case is checked below")
    line = v["measured"]["text"] if v.get("version", 1) >= 2 else ""
    # Preview (the default right panel).
    context, page, watch = ev.open_page(
        browser, site_url, DESKTOP, "#/state?v=1&s=ME&r=tod", wide=False
    )
    hidden = page.get_by_test_id("tod-hidden").first
    expect(hidden).to_be_visible(timeout=60000)
    ev.quiet(page)
    expect(hidden).to_contain_text("Not measured")
    if line:
        expect(page.get_by_test_id("tod-measured").first).to_have_text(line)
        assert "bus stops" in line and not ZERO.search(line), line
    expect(page.get_by_test_id("pv-counties-not-measured")).to_have_text(v["not_shown"])
    text = screen_text(page)
    assert not ZERO.search(text), ZERO.findall(text)
    context.close()

    # Expanded: headline rows, Counties tab, county table, a county page.
    context, page, watch = ev.open_page(browser, site_url, DESKTOP, "#/state?v=1&s=ME&r=tod")
    right = page.locator("[data-zone=right]")
    expect(right.get_by_test_id("headline-not-measured").first).to_have_text(
        v["not_shown"], timeout=60000
    )
    ev.quiet(page)
    rows = right.locator(".headline-row[data-hidden=true]")
    assert rows.count() >= 1
    for i in range(rows.count()):
        assert not ZERO.search(rows.nth(i).inner_text()), rows.nth(i).inner_text()
    assert not ZERO.search(screen_text(page))
    page.locator("#results-tab-counties").click()
    expect(right.get_by_test_id("rankings-not-measured")).to_be_visible()
    bars = right.locator(".hbar")
    assert bars.count() > 0
    for i in range(bars.count()):
        assert "Not measured" in bars.nth(i).inner_text(), bars.nth(i).inner_text()
    assert not ZERO.search(screen_text(page))
    page.get_by_test_id("county-table-button").first.click()
    table = page.locator(".county-table tbody tr")
    expect(table.first).to_be_visible()
    for i in range(table.count()):
        row = table.nth(i).inner_text()
        assert "Not measured" in row and not ZERO.search(row), row
    page.locator(".county-table .link-btn").first.click()
    expect(page.get_by_test_id("county-not-measured")).to_have_text(v["not_shown"])
    assert not ZERO.search(screen_text(page))
    assert watch.problems == []
    context.close()


@pytest.mark.parametrize("st", ["VT", "WY"])
def test_measured_zero_state_shows_its_range(browser, site_url, st):
    v = tod_view(st)
    if v is None:
        pytest.skip(f"{st}'s TOD run carries no status view")
    if v["shown"] is False:
        pytest.skip(f"{st}'s export carries TOD as not measured")
    assert v["measured"] is None
    context, page, watch = ev.open_page(browser, site_url, DESKTOP, f"#/state?v=1&s={st}&r=tod")
    right = page.locator("[data-zone=right]")
    expect(right.locator(".headline-row[data-key=added]").first).to_be_visible(timeout=60000)
    ev.quiet(page)
    assert right.get_by_test_id("tod-hidden").count() == 0
    assert right.get_by_test_id("headline-not-measured").count() == 0
    assert right.get_by_test_id("tod-measured").count() == 0
    assert right.get_by_test_id("pv-counties-not-measured").count() == 0
    added = right.locator(".headline-row[data-key=added]").first.inner_text()
    assert " to " in added and "Not measured" not in added, added
    assert watch.problems == []
    context.close()
