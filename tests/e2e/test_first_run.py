"""End-to-end: the first run of the local app on a fresh checkout (no state pack built yet).

The live build is served by the app with an empty packs folder, as after ``make setup`` and
``make app`` without ``make data``. Only Testland (the synthetic practice state) is available.
The checks:

- a link to Pennsylvania opens Testland instead, with one plain line saying why and how to
  see Pennsylvania (``make site`` or ``make data STATE=PA``), and never the "results did not
  load" error over a blank map;
- the intro page's figures show Testland's results, not "The figures did not load".
"""

from __future__ import annotations

import re

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, Watch

browser = shell.browser
base_url = shell.base_url


def _page(browser, url: str):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, url)
    return context, page, watch


def test_missing_pack_opens_testland_with_a_plain_note(browser, base_url):
    context, page, watch = _page(browser, base_url)
    page.goto(f"{base_url}#/state?v=1&s=PA")
    note = page.get_by_test_id("pack-fallback")
    expect(note).to_be_visible(timeout=15000)
    expect(note).to_contain_text("No data pack for Pennsylvania")
    expect(note).to_contain_text("Testland")
    expect(note).to_contain_text("make site")
    expect(note).to_contain_text("make data STATE=PA")
    expect(page).to_have_url(re.compile(r"s=TL"))
    expect(page.locator(".map-canvas canvas")).to_have_count(1, timeout=15000)
    # Testland's results load; the missing-pack error is never shown.
    expect(page.get_by_text("did not load")).to_have_count(0, timeout=15000)
    expect(page.get_by_text("no state pack")).to_have_count(0)
    # The only problems allowed are the first requests for the missing state (404).
    real = [p for p in watch.problems if "404" not in p]
    assert real == [], real
    context.close()


def test_intro_figures_show_testland_when_no_pack_is_built(browser, base_url):
    context, page, _watch = _page(browser, base_url)
    page.goto(base_url)
    board = page.locator(".intro-board")
    board.scroll_into_view_if_needed()
    expect(board.locator(".intro-figs")).to_be_visible(timeout=30000)
    expect(board).not_to_contain_text("did not load")
    expect(board.locator(".intro-board-head")).to_contain_text("Testland")
    context.close()
