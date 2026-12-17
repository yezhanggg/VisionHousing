"""End-to-end: exports follow the screen, and the static site's saved switch ranges.

On Testland, live (the back end) and static (the exported files):

- exports follow the screen: on the Reform screen of one reform, with another reform switched
  on in the address (the Why tab needs one on), the Share and export menu's Open slides link
  and every export item and the decision view's "Use it" step carry that reform (``r=fees``),
  and the Ask box sends it as the view on screen with a question, never the scenario's reform
  or the baseline; the menu names the
  scenario it exports; the download names hold the state and the reform; a moved input
  (``a=...``) comes along; on Compare they carry the five benchmark reforms together;
- the static site's "What to change" step reads the saved switch ranges
  (``data/TL/switch-ranges/<reform>.json``): each of the top three drivers has Low / Central /
  High, and the chosen setting shows the state's likely range (and the top county's) exactly
  as the file's record wrote it; a reform with no saved file says it needs the local app.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import functools
import importlib
import json
import os
import re
import shutil
import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PACKAGE, SHOTS, QuietHandler, open_route, static_file, vite_build

from visionhousing.export_static import export_static

SWITCH = importlib.import_module("visionhousing.sensitivity.switch_runs")
"""The switch-runs module (the package exports a function of the same name)."""

base_url = shell.base_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
SAVED = ["adu", "fees"]
"""The reforms whose switch ranges the static fixture saves; the others have no file."""
DRAWS = 100


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / f"a-u-{name}.png"))


@pytest.fixture(scope="module")
def switch_url(tmp_path_factory) -> Iterator[str]:
    """The static build plus an exported Testland whose ADU and fee cut have switch ranges."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("VISIONHOUSING_COMPARISONS_DIR", "none")
        dist = vite_build("build:static", tmp_path_factory.mktemp("dist-switch"))
        shutil.rmtree(dist / "data", ignore_errors=True)
        # The exporter reads switch ranges from the engine's cache only (``visionhousing
        # switch-ranges`` fills it). Here the cache look-up works them out for two reforms on
        # the export's own run, and has nothing for the other three.
        mp.setattr(
            SWITCH,
            "cached_switch_runs",
            lambda result, key, top=3: (
                SWITCH.switch_runs(result, key, top, use_cache=False) if key in SAVED else None
            ),
        )
        export_static("TL", dist / "data", packs_dir=tmp_path_factory.mktemp("packs"), draws=DRAWS)
    handler = functools.partial(QuietHandler, directory=str(dist))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()


def wait_decision(page) -> None:
    expect(page.get_by_test_id("decision-view")).to_be_visible(timeout=60000)
    expect(page.locator(".status-line[role=status]")).to_have_count(0, timeout=60000)


def actions(page):
    return page.locator('[data-zone="right"] .dock-actions')


def open_menu(page):
    """Open the one Share and export menu (if it is closed) and return it."""
    button = actions(page).get_by_role("button", name="Share and export")
    if button.get_attribute("aria-expanded") != "true":
        button.click()
    return page.get_by_role("menu")


def export_item(page, label: str):
    return open_menu(page).get_by_role("menuitem", name=label)


def slides_href(page) -> str:
    """The menu's Open slides link address; the menu is closed again after."""
    href = export_item(page, "Open slides").get_attribute("href") or ""
    page.keyboard.press("Escape")
    return href


def ask_context(page) -> dict:
    """Ask one question in the Ask box; return the view on screen it sent to the assistant.

    The assistant's address is answered here (no model); the server has no key, so its status
    says off, and the box still sends the question and shows the reply.
    """
    bodies: list[dict] = []

    def answer(route) -> None:
        bodies.append(json.loads(route.request.post_data or "{}"))
        reply = {"answer": "From the run on screen.", "steps": [], "runs": [], "model": "test",
                 "rounds": 1, "usage": {}, "stop": "end_turn"}  # fmt: skip
        route.fulfill(status=200, content_type="application/json", body=json.dumps(reply))

    page.route(re.compile(r".*/api/v1/ask$"), answer)
    page.locator(".chat-toggle").click()
    page.locator("#chat-input").fill("Can I share this number?")
    page.get_by_role("button", name="Ask", exact=True).click()
    expect(page.get_by_test_id("ask-chat-answer")).to_contain_text("From the run on screen.")
    assert len(bodies) == 1
    return bodies[0]["context"]


def range_text(record: dict) -> dict[str, str]:
    """The record's own text: ``shown``, else the values at the end of its formula (as api.js)."""
    if record.get("shown"):
        return {q: record["shown"][q] for q in ("p10", "p50", "p90")}
    tail = record["formula"].rsplit("=", 1)[1].strip()
    parts = [p.strip() for p in tail.replace(", ", "\n").split("\n")]
    assert len(parts) == 3, record["formula"]
    return dict(zip(("p10", "p50", "p90"), parts, strict=True))


# ---------------------------------------------------------------- live


def test_reform_screen_exports_the_reform_on_screen(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "#/reform/fees", DESKTOP, query="v=1&s=TL&r=adu", accept_downloads=True
    )
    wait_decision(page)
    # Only ADU is switched on in the address; the screen shows the fee cut alone.
    assert "r=fees" not in page.url
    assert slides_href(page) == "#/slides?v=1&s=TL&r=fees"
    menu_item = export_item(page, "Table (CSV)")
    expect(page.get_by_test_id("export-scope")).to_have_text(
        "For: Development fee reduction, Testland (synthetic)"
    )
    expect(page.get_by_role("menu")).to_have_attribute(
        "aria-label", "Share and export: Development fee reduction, Testland (synthetic)"
    )
    shot(page, "u1-export-menu-reform")
    csv = page.expect_request(lambda r: "/export/csv" in r.url)
    with csv as asked, page.expect_download() as got:
        menu_item.click()
    assert got.value.suggested_filename == "visionhousing-TL-fees-seed0.csv"
    assert "r=fees" in asked.value.url
    with context.expect_page() as pop:
        export_item(page, "Hearing brief (PDF)").click()
    assert "r=fees" in pop.value.url
    pop.value.close()
    # The decision view's step 5 hands over the same reform.
    use = page.get_by_test_id("decision-view").locator("[data-step=use]")
    brief = page.expect_request(lambda r: "/export/html" in r.url)
    with brief as asked, page.expect_download() as got:
        use.get_by_role("button", name="Full brief").click()
    assert got.value.suggested_filename == "visionhousing-TL-fees-seed0.html"
    assert "r=fees" in asked.value.url
    # The Ask box sends the reform on screen with the question, not the baseline.
    ctx = ask_context(page)
    assert (ctx["state"], ctx["reforms"], ctx["route"]) == ("TL", ["fees"], "reform")
    shot(page, "u1-ask-reform")
    assert watch.problems == []
    context.close()


def test_a_moved_input_comes_along(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "#/reform/adu", DESKTOP, query="v=1&s=TL&r=adu"
    )
    wait_decision(page)
    change = page.get_by_test_id("decision-view").locator("[data-step=change]")
    change.locator(".decision-try").click()
    expect(page.get_by_test_id("assumption-flag").first).to_be_visible(timeout=60000)
    href = slides_href(page)
    assert "r=adu" in href and "a=" in href and "~h" in href
    export_item(page, "Table (CSV)")
    expect(page.get_by_test_id("export-scope")).to_contain_text("with your assumption changes")
    assert watch.problems == []
    context.close()


def test_compare_exports_the_package(browser, base_url):
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP, query="v=1&s=TL&r=adu")
    expect(page.locator(".num-btn").first).to_be_visible(timeout=120000)
    href = slides_href(page)
    assert f"r={','.join(PACKAGE)}" in href
    export_item(page, "Table (CSV)")
    expect(page.get_by_test_id("export-scope")).to_have_text(
        "For: All five reforms together, Testland (synthetic)"
    )
    page.keyboard.press("Escape")
    ctx = ask_context(page)
    assert (ctx["state"], ctx["route"]) == ("TL", "compare")
    assert sorted(ctx["reforms"]) == sorted(PACKAGE)
    assert watch.problems == []
    context.close()


# ---------------------------------------------------------------- static


def test_static_reform_exports_and_switch_ranges(browser, switch_url):
    context, page, watch = open_route(
        browser, switch_url, "#/reform/fees", DESKTOP, query="v=1&s=TL&r=adu", accept_downloads=True
    )
    wait_decision(page)
    saved_csv = page.expect_request(lambda r: "/exports/" in r.url)
    with saved_csv as asked, page.expect_download() as got:
        export_item(page, "Table (CSV)").click()
    assert got.value.suggested_filename == "visionhousing-TL-fees-seed0.csv"
    assert asked.value.url.endswith("/data/TL/exports/fees.csv")
    assert slides_href(page) == "#/slides?v=1&s=TL&r=fees"

    saved = static_file(switch_url, "TL/switch-ranges/fees.json")
    run = static_file(switch_url, "TL/runs/fees.json")
    change = page.get_by_test_id("decision-view").locator("[data-step=change]")
    box = change.get_by_test_id("saved-switches")
    expect(box).to_be_visible()
    expect(change).not_to_contain_text("Runs in the local app only")
    rows = box.locator(".switch-row")
    expect(rows).to_have_count(len(saved["drivers"]))
    assert 1 <= len(saved["drivers"]) <= 3
    top = None
    maps = static_file(switch_url, "TL/maps/fees.json")
    top = (maps.get("decision") or {}).get("top_county")
    for driver in saved["drivers"]:
        row = box.locator(f'.switch-row[data-parameter="{driver["parameter"]}"]')
        expect(row.locator(".readout-label")).to_have_text(f"{driver['rank']}. {driver['label']}")
        for setting in ("low", "high"):
            button = row.locator(f'button[data-setting="{setting}"]')
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
            want = range_text(driver["settings"][setting]["state"])
            expect(box.get_by_test_id("switch-state")).to_have_text(
                f"{want['p10']} to {want['p90']}"
            )
            expect(box.get_by_test_id("switch-result")).to_contain_text(f"middle {want['p50']}")
            counties = driver["settings"][setting].get("counties") or {}
            if top and top["fips"] in counties:
                c = range_text(counties[top["fips"]])
                expect(box.get_by_test_id("switch-county")).to_have_text(
                    f"{top['name']}: {c['p10']} to {c['p90']}, middle {c['p50']}."
                )
    # The headline is still the benchmark run's.
    assert run["reform_results"]["fees"]["added"]["p50"] == saved["run"]["p50"]
    shot(page, "u2-static-switch-fees")

    # A reform with no saved file says, only there, that it needs the local app.
    page.goto(f"{switch_url}#/reform/tod?v=1&s=TL&r=tod")
    wait_decision(page)
    change = page.get_by_test_id("decision-view").locator("[data-step=change]")
    missing = change.get_by_test_id("switch-missing")
    expect(missing).to_contain_text("Runs in the local app only (make app)")
    shot(page, "u2-static-switch-missing")

    # The ADU file works the same way, and the keyboard reaches the switches.
    page.goto(f"{switch_url}#/reform/adu?v=1&s=TL&r=adu")
    wait_decision(page)
    box = page.get_by_test_id("saved-switches")
    first = box.locator('button[data-setting="high"]').first
    first.focus()
    page.keyboard.press("Enter")
    expect(first).to_have_attribute("aria-pressed", "true")
    adu = static_file(switch_url, "TL/switch-ranges/adu.json")
    want = range_text(adu["drivers"][0]["settings"]["high"]["state"])
    expect(box.get_by_test_id("switch-state")).to_have_text(f"{want['p10']} to {want['p90']}")
    shot(page, "u2-static-switch-adu")
    assert watch.problems == []
    context.close()
