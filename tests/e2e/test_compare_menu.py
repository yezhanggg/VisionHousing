"""End-to-end: "Compare with other reforms" beside Story (ui/compare-menu.js, screens/compare.js).

On the live build served by the FastAPI app on the built state packs (Pennsylvania; Maine,
a thin state, for the button's absence with no reform on), this checks that:

- the button shows only while a reform is on, beside Story and before Share and export; its
  menu holds "All reforms" and one box per other reform the state offers (Pennsylvania: the
  four other benchmarks and its two bills; Maine: the four other benchmarks), with "Compare"
  disabled until the comparison would hold two reforms; Esc closes it and gives the button the
  keyboard back;
- "Compare" opens the comparison in the right panel for the reform on plus the ones ticked
  (the address names them, ``#/compare/<ids>``): the bars are exactly that set, the parts
  about all five together stay away, and "Back" returns to the
  reform's results; "All reforms" opens the plain ``#/compare`` (every reform offered, the five
  together included), so older links keep their meaning;
- every subset of the other reforms reads saved results only: from the moment the reform's
  results are in, no ``POST /api/v1/run`` is sent (Pennsylvania: the five benchmarks and its
  two bills, 63 subsets).
"""

from __future__ import annotations

import contextlib
import itertools
import re
import threading
import time
from collections.abc import Iterator

import pytest
import test_shell as shell
import uvicorn
from playwright.sync_api import expect
from test_shell import DESKTOP, Watch, api, free_port, vite_build

from visionhousing.api import create_app
from visionhousing.engine.context import PACKS_DIR

browser = shell.browser

RIGHT = '[data-zone="right"]'
BENCH = ["adu", "missing_middle", "tod", "parking", "fees"]
BILLS = ["pa_hb2186", "pa_sb1346"]
OFFERED = {"PA": BENCH + BILLS, "ME": BENCH}


def needs(*states: str) -> None:
    missing = [s for s in states if not (PACKS_DIR / s).is_dir()]
    if missing:
        pytest.skip(f"state pack not built: {', '.join(missing)}")


@pytest.fixture(scope="module")
def real_dist(tmp_path_factory):
    """The live build, made once for the module."""
    needs("PA", "ME")
    return vite_build("build", tmp_path_factory.mktemp("dist"))


@contextlib.contextmanager
def serve(dist) -> Iterator[str]:
    """The FastAPI app on the built state packs, serving ``dist``, on a free port."""
    app = create_app(web_dir=dist)
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", server_header=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "the test server did not start"
    yield f"http://127.0.0.1:{port}/"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="module")
def real_url(real_dist) -> Iterator[str]:
    """The live build, served by the FastAPI app on the built state packs."""
    with serve(real_dist) as url:
        yield url


@pytest.fixture
def fresh_url(real_dist) -> Iterator[str]:
    """The same build on a server of its own: no engine work left over from another test.

    The Pennsylvania check leaves its closed pages' engine jobs (comparison parts, map warm-ups)
    running on the shared server; a first load waits for the server's summary to know its saved
    results are its own, so on that busy server Maine's first screen would wait for them.
    """
    with serve(real_dist) as url:
        yield url


def open_state(browser, url: str, st: str):
    # The server's summary first (it keeps it): with it the page knows at once that its saved
    # results are the server's own, so it never asks the server for them too (on a loaded
    # machine a cold summary can pass the page's 10 s wait; the page then asks the server as
    # well and stops that request when the saved reply wins, which Watch lists as failed).
    api(url, f"states/{st}/summary")
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, url)
    runs: list[str] = []
    page.on(
        "request",
        lambda r: r.method == "POST" and "/api/v1/run" in r.url and runs.append(r.url),
    )
    page.goto(f"{url}#/state?v=1&s={st}&r=adu")
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead] .lead-number")).to_be_visible(
        timeout=120000
    )
    page.wait_for_timeout(1500)
    return context, page, watch, runs


def bar_keys(page) -> list[str]:
    return page.locator("[data-testid=cmp-each] .bar-row").evaluate_all(
        "els => els.map((e) => e.dataset.key)"
    )


@pytest.mark.parametrize("st", ["PA"])
def test_menu_picks_the_reforms_and_compare_reads_saved_results(browser, real_url, st):
    context, page, watch, runs = open_state(browser, real_url, st)
    before = len(runs)
    others = [k for k in OFFERED[st] if k != "adu"]
    # The header: Story, "Compare with other reforms", then Share and export.
    ids = page.locator(f"{RIGHT} .dock-actions").evaluate(
        "el => [...el.querySelectorAll('button')].filter((b) => b.offsetWidth"
        " && !b.closest('.menu-panel')).map((b) => b.dataset.testid)"
    )
    assert ids == ["present-button", "compare-button", "share-menu-button"], ids
    button = page.get_by_test_id("compare-button")
    expect(button).to_have_text("Compare with other reforms")
    button.click()
    menu = page.get_by_test_id("compare-menu")
    expect(menu).to_be_visible()
    expect(button).to_have_attribute("aria-expanded", "true")
    options = menu.get_by_test_id("compare-option")
    expect(options).to_have_count(len(others))
    assert [o.get_attribute("data-reform") for o in options.all()] == others
    expect(menu.get_by_test_id("compare-all")).to_be_focused()
    go = menu.get_by_test_id("compare-go")
    expect(go).to_be_disabled()
    # Esc closes it and gives the button the keyboard back.
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    expect(button).to_be_focused()
    # One box ticked: the reform on and that one, nothing about all five together.
    button.click()
    menu.locator("[data-testid=compare-option][data-reform=parking]").check()
    expect(go).to_be_enabled()
    expect(menu.get_by_test_id("compare-all")).not_to_be_checked()
    go.click()
    expect(page).to_have_url(re.compile(rf"#/compare/adu,parking\?v=1&s={st}&r=adu$"))
    expect(page.locator("[data-testid=cmp-each] .bar-row")).to_have_count(2, timeout=120000)
    assert bar_keys(page) == ["adu", "parking"]
    expect(page.get_by_test_id("cmp-total")).to_have_count(0)
    expect(button).to_have_class(re.compile(r"\bis-on\b"))
    expect(page.locator(f"{RIGHT} .result-tab[aria-selected=true]")).to_have_count(0)
    # Reopened on the comparison, the menu shows what it compares.
    button.click()
    expect(menu.locator("[data-testid=compare-option][data-reform=parking]")).to_be_checked()
    page.keyboard.press("Escape")
    # The way back: the reform's results, under its own tab.
    back = page.get_by_test_id("compare-back")
    expect(back).to_have_text("Back")
    back.click()
    expect(page).to_have_url(re.compile(rf"#/state\?v=1&s={st}&r=adu$"))
    expect(page.locator(f"{RIGHT} .result-tab[aria-selected=true]")).to_have_text(
        "Accessory dwelling units"
    )
    # "All reforms": the plain #/compare, every reform offered, the five together included.
    button.click()
    menu.get_by_test_id("compare-all").check()
    for o in options.all():
        expect(o).to_be_checked()
    go.click()
    expect(page).to_have_url(re.compile(rf"#/compare\?v=1&s={st}&r=adu$"))
    expect(page.locator("[data-testid=cmp-each] .bar-row")).to_have_count(
        len(OFFERED[st]), timeout=120000
    )
    assert bar_keys(page) == OFFERED[st]
    expect(page.get_by_test_id("cmp-total")).to_be_visible()
    # Every subset of the other reforms, by its address: the bars are that set, and nothing
    # is run.
    for n in range(1, len(others) + 1):
        for pick in itertools.combinations(others, n):
            want = [k for k in OFFERED[st] if k == "adu" or k in pick]
            page.evaluate(f"location.hash = '#/compare/{','.join(want)}?v=1&s={st}&r=adu'")
            expect(page.locator(f'.look[data-set="{",".join(want)}"]')).to_be_attached(
                timeout=60000
            )
            expect(page.locator("[data-testid=cmp-each] .bar-row")).to_have_count(len(want))
            # The same set (a bill whose own saved run arrives later keeps a place-holder row
            # after the loaded ones, so the bills' order may swap while they load).
            assert sorted(bar_keys(page)) == sorted(want), (pick, bar_keys(page))
            five = all(k in want for k in BENCH)
            expect(page.get_by_test_id("cmp-total")).to_have_count(1 if five else 0)
    page.wait_for_timeout(1500)
    assert runs[before:] == [], runs[before:]
    assert watch.problems == []
    context.close()


def test_no_reform_on_no_compare_button(browser, fresh_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    page.goto(f"{fresh_url}#/state?v=1&s=ME")
    expect(page.locator(f"{RIGHT} [data-testid=pv-lead]")).to_be_visible(timeout=120000)
    expect(page.get_by_test_id("present-button")).to_be_visible()
    expect(page.get_by_test_id("compare-button")).to_have_count(0)
    expect(page.locator(".result-tabs")).to_have_count(0)
    context.close()
