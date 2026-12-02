"""Browser check of the AI draft of the hearing brief and story (ui/ai-brief.js).

The real app serves the live build on Testland, and the recorded-reply player
(``VISIONHOUSING_AI_BRIEF_REPLAY`` = ``tests/fixtures/ai_brief``) stands in for the model, so
no key and no network are needed. Checks: the folded card sits in the right panel beside the
fixed-rule brief's link; a draft shows the checked numbers and the removed sentences with the
numbers that failed; the invented numbers never reach the draft text; no sideways scroll at
390 px; and with no model and no recording the card is not shown at all.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
import test_shell as shell
import uvicorn
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, Watch, free_port, vite_build

from visionhousing.api import create_app
from visionhousing.ask.brief.draft import REPLAY_ENV

browser = shell.browser
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ai_brief"
QUERY = "v=1&s=TL&r=adu"


@pytest.fixture(scope="module")
def dist(tmp_path_factory):
    return vite_build("build", tmp_path_factory.mktemp("dist-ai-brief"))


def _serve(dist, packs):
    app = create_app(web_dir=dist, packs_dir=packs)
    port = free_port()
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", server_header=False)
    )
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started, "the test server did not start"
    return srv, thread, f"http://127.0.0.1:{port}/"


@pytest.fixture
def served(dist, tmp_path, monkeypatch):
    def start(replay: bool):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        if replay:
            monkeypatch.setenv(REPLAY_ENV, str(FIXTURES))
        else:
            monkeypatch.delenv(REPLAY_ENV, raising=False)
        started.append(_serve(dist, tmp_path))
        return started[-1][2]

    started: list = []
    yield start
    for srv, thread, _ in started:
        srv.should_exit = True
        thread.join(timeout=10)


def _open(browser, base, viewport=DESKTOP):
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    watch = Watch(page, base)
    page.goto(f"{base}#/state?{QUERY}")
    expect(page.locator("main#main")).to_be_visible()
    expect(page.locator(".map-area")).not_to_have_attribute(
        "data-map-status", "loading", timeout=30000
    )
    return context, page, watch


def test_recorded_draft_is_checked_and_shown_beside_the_fixed_brief(browser, served):
    base = served(replay=True)
    context, page, watch = _open(browser, base)
    card = page.get_by_test_id("ai-brief")
    expect(card).to_be_visible(timeout=15000)
    card.locator("summary").first.click()
    expect(page.get_by_test_id("ai-brief-fixed")).to_be_visible()
    page.get_by_test_id("ai-brief-write").click()
    draft = page.get_by_test_id("ai-brief-draft")
    expect(draft).to_be_visible(timeout=30000)
    expect(draft).to_contain_text("Recorded draft")
    expect(draft).to_contain_text("19 and 100")
    expect(page.get_by_test_id("ai-brief-count")).to_contain_text("numbers checked")
    kept = draft.locator("section, .ai-brief-story").all_inner_texts()
    assert not any("250" in t or "double" in t for t in kept)
    removed = page.get_by_test_id("ai-brief-removed")
    expect(removed.locator("summary")).to_contain_text("(2)")
    removed.locator("summary").click()
    expect(removed).to_contain_text("Not in the engine's text: 250")
    assert watch.problems == []
    context.close()


def test_phone_width_has_no_sideways_scroll(browser, served):
    base = served(replay=True)
    context, page, _ = _open(browser, base, PHONE)
    card = page.get_by_test_id("ai-brief")
    card.scroll_into_view_if_needed(timeout=15000)
    card.locator("summary").first.click()
    page.get_by_test_id("ai-brief-write").click()
    expect(page.get_by_test_id("ai-brief-draft")).to_be_visible(timeout=30000)
    width = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert width <= 1
    context.close()


def test_no_model_and_no_recording_shows_no_card(browser, served):
    base = served(replay=False)
    context, page, _ = _open(browser, base)
    page.wait_for_timeout(1500)
    expect(page.get_by_test_id("ai-brief")).to_have_count(0)
    context.close()
