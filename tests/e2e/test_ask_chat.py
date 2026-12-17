"""End-to-end: the Ask box, the Ask assistant's chat (ui/ask.js, ui/ask-chat.js), on Testland.

No real model and no network: the assistant's two addresses are answered either by the
browser test itself (Playwright route mocking, for every reply shape: answers, cut-short
answers, each error) or by the real server with the scripted fake model
(``visionhousing.ask.fake.FakeModel``, put in the running app by ``routes.use_model``).

Checked:

- the box is the chat only: no suggested questions, no rule-based answer card, no switch,
  one "AI" badge that never changes;
- off (no key on the server): one line, "The assistant is not available right now."; a question
  sent then gets the same line, comes back to the text box and asks for no run; a static site
  built without the hosted assistant never asks for the status or sends a question;
- the hosted site (a static build with ``VISIONHOUSING_HOSTED_ASK=on``, its ``/api/ask``
  function mocked): an answer comes from ``/api/ask`` and says it is an AI answer; when the
  function is off, missing or unreachable, the same one line and no other answer; a limit or a
  service failure is its own plain words;
- on: an answer is plain text (HTML in it shows as text), its screens and sources are chips
  built from the tool steps, the request carries the view (state, reforms, screen) and the
  earlier turns, "Explain more" sends the history, the not-legal-advice line shows once,
  a cut-short answer says so, every error is plain words, Stop gives the question back and
  sends nothing again;
- keyboard and screen reader: the toggle opens the box with focus in the text box, Enter
  asks, the live region reads the answer, chips are reachable by Tab, Escape closes;
- reduced motion: nothing animates; widths 360 to 1440: no sideways scroll, no layout shift
  while the page loads, phone targets at least 44 px.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from pathlib import Path

import pytest
import test_shell as shell
import uvicorn
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, Watch, free_port, vite_build

from visionhousing.api import create_app
from visionhousing.ask import routes as ask_routes
from visionhousing.ask.fake import FakeModel

browser = shell.browser
static_url = shell.static_url

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
QUERY = "v=1&s=TL&r=adu"
RUN = "TL/adu/0123456789abcdef01234567.89abcdef0123.456789abcdef/seed-0/draws-2000"
WIDTHS = [1440, 1024, 768, 390, 360]
# Layout shifts without input whose moved nodes sit in the Ask box (the rest of the page has
# its own load shifts, which these tests do not cover).
SHIFT_WATCH = (
    "window.__askShift = []; new PerformanceObserver(l => { for (const e of l.getEntries()) {"
    " if (e.hadRecentInput) continue; for (const s of e.sources || []) {"
    " const n = s.node && (s.node.nodeType === 1 ? s.node : s.node.parentElement);"
    " if (n && n.closest && n.closest('.hud-chat')) window.__askShift.push(e.value); } } })"
    ".observe({type: 'layout-shift', buffered: true});"
)
TOGGLE_BOX = (
    "(() => { const r = document.querySelector('.ask .chat-toggle').getBoundingClientRect();"
    " return [r.x, r.y, r.width, r.height]; })()"
)

ON = {"available": True, "model": "fake-model", "reason": "test_model"}
NOTICE = (
    "This tool keeps nothing. Your question, the screen you are on and the tool results go to "
    "an AI service (Anthropic). Not legal advice."
)
OFF = {"available": False, "model": "claude-haiku-5-5", "reason": "no_key"}
NOT_AVAILABLE = "The assistant is not available right now."


def reply(
    answer: str = "ADUs add a likely range of homes in Testland, 2027-2031.", **extra
) -> dict:
    body = {
        "answer": answer,
        "steps": [
            {
                "tool": "get_reform_result",
                "input": {"state": "TL", "reform": "adu"},
                "status": "ok",
                "sources": ["bps_county_annual", "docs/methods/adu.md"],
                "run_id": RUN,
            },
            {
                "tool": "get_data_sources",
                "input": {"state": "TL"},
                "status": "ok",
                "sources": ["acs_5yr"],
                "run_id": None,
            },
        ],
        "runs": [RUN],
        "model": "fake-model",
        "rounds": 2,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "stop": "end_turn",
    }
    body.update(extra)
    return body


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"ask-chat-{name}.png"))


# ------------------------------------------------------------------ the live server


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The live build served by the real app on Testland; yields (base address, app)."""
    dist = vite_build("build", tmp_path_factory.mktemp("dist-ask"))
    app = create_app(web_dir=dist, packs_dir=tmp_path_factory.mktemp("packs"))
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
    yield f"http://127.0.0.1:{port}/", app.fastapi
    srv.should_exit = True
    thread.join(timeout=10)


class Mock:
    """Answers GET /ask/status and POST /ask in the browser; records the asks it got."""

    def __init__(self, status: dict = ON, replies=None):
        self.status = status
        self.replies = list(replies or [reply()])
        self.bodies: list[dict] = []
        self.status_calls = 0
        self.held = []  # routes kept unanswered (the Stop test)

    def install(self, context) -> None:
        context.route("**/api/v1/ask/status", self._status)
        context.route(re.compile(r".*/api/v1/ask$"), self._ask)

    def _status(self, route) -> None:
        self.status_calls += 1
        route.fulfill(status=200, content_type="application/json", body=json.dumps(self.status))

    def _ask(self, route) -> None:
        self.bodies.append(json.loads(route.request.post_data or "{}"))
        out = self.replies[min(len(self.bodies), len(self.replies)) - 1]
        if out == "hold":
            self.held.append(route)
        elif out == "abort":
            route.abort("failed")
        elif isinstance(out, tuple):  # (status, body, headers)
            status, body, headers = out
            route.fulfill(
                status=status,
                content_type="application/json",
                body=json.dumps(body),
                headers=headers,
            )
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(out))


def open_page(browser, base: str, viewport: dict = DESKTOP, mock: Mock | None = None, **ctx):
    """The State screen of Testland with ADUs on, with the assistant's addresses mocked."""
    context = browser.new_context(viewport=viewport, **ctx)
    if mock is not None:
        mock.install(context)
    page = context.new_page()
    watch = Watch(page, base)
    page.goto(f"{base}#/state?{QUERY}")
    expect(page.locator("main#main")).to_be_visible()
    expect(page.locator(".map-area")).not_to_have_attribute(
        "data-map-status", "loading", timeout=30000
    )
    return context, page, watch


def open_box(page) -> None:
    toggle = page.locator(".ask .chat-toggle")
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    # The box opens with a short glide; under a full suite's load focus can land late.
    expect(page.locator("#chat-input")).to_be_focused(timeout=15000)


def ask(page, text: str) -> None:
    box = page.locator("#chat-input")
    box.fill(text)
    box.press("Enter")


def answers(page):
    return page.get_by_test_id("ask-chat-answer")


def no_fixed_box(page) -> None:
    """The box is the chat only: no suggestions, no rule-based answer, no switch, one badge."""
    box = page.locator(".ask")
    expect(page.get_by_test_id("ask-chat")).to_have_count(1)
    expect(box.locator(".ask-chip, .ask-offers, [data-testid=ask-answer]")).to_have_count(0)
    expect(box.get_by_role("group", name="Suggested questions")).to_have_count(0)
    expect(box.get_by_role("button", name=re.compile("fixed|AI assistant", re.I))).to_have_count(0)
    expect(box.locator(".ask-badge")).to_have_count(1)
    expect(box.locator(".ask-badge").first).to_have_text("AI")


def problems(watch: Watch) -> list[str]:
    """Console lines other than the error replies a test asked for on purpose."""
    expected = ("the server responded with a status of", "/api/v1/ask", "net::ERR_FAILED")
    return [p for p in watch.problems if not any(e in p for e in expected)]


# ------------------------------------------------------------------ off


def test_off_says_not_available_and_gives_no_other_answer(browser, server):
    base, app = server
    ask_routes.use_model(app, None)
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, base)
    runs: list[str] = []
    page.on("request", lambda r: "/api/v1/run" in r.url and runs.append(r.url))
    with page.expect_response(re.compile(r".*/api/v1/ask/status$")) as status:
        page.goto(f"{base}#/state?{QUERY}")
    assert status.value.json() == {
        "available": False,
        "model": status.value.json()["model"],
        "reason": "no_key",
    }
    expect(page.locator("main#main")).to_be_visible()
    open_box(page)
    no_fixed_box(page)
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.get_by_test_id("ask-chat-notice")).to_have_text(NOTICE)
    shot(page, "off-open")
    # Every load request done (a fresh server computes the slow ranking check behind the
    # Reforms rows; "networkidle" gives up after 30 s and also returns too early once idle).
    watch.quiet()
    before = len(runs)
    # Asking still tries the server; it answers 503, so the same line, the question kept.
    with page.expect_response(re.compile(r".*/api/v1/ask$")) as asked:
        ask(page, "How many homes would ADUs add?")
    assert asked.value.status == 503
    assert asked.value.json()["error"] == "ask_unavailable"
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.locator("#chat-input")).to_have_value("How many homes would ADUs add?")
    expect(page.locator(".ask-send")).to_be_enabled()
    expect(page.get_by_test_id("ask-question")).to_have_count(0)
    expect(page.get_by_test_id("ask-chat-answer")).to_have_count(0)
    expect(page.get_by_test_id("ask-chat-error")).to_have_count(0)
    expect(page.get_by_test_id("ask-live")).to_have_text(NOT_AVAILABLE)
    no_fixed_box(page)
    page.wait_for_timeout(500)
    assert len(runs) == before, "the Ask box asked for a run"
    assert problems(watch) == []
    context.close()


def test_static_site_never_asks_for_the_assistant(browser, static_url):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    watch = Watch(page, static_url)
    asked: list[str] = []
    page.on("request", lambda r: "/ask" in r.url and asked.append(r.url))
    page.goto(f"{static_url}#/state?{QUERY}")
    expect(page.locator("main#main")).to_be_visible()
    open_box(page)
    no_fixed_box(page)
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.get_by_test_id("ask-chat-notice")).to_have_count(0)  # nothing is sent here
    ask(page, "How many homes would ADUs add?")
    expect(page.locator("#chat-input")).to_have_value("How many homes would ADUs add?")
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.get_by_test_id("ask-question")).to_have_count(0)
    page.wait_for_timeout(500)
    assert asked == []
    assert watch.problems == []
    context.close()


# ------------------------------------------------------------------ on, real server, fake model


def test_real_server_with_the_fake_model(browser, server):
    base, app = server

    def script(request: dict):
        last = request["messages"][-1]["content"]
        if isinstance(last, list) and any(b.get("type") == "tool_result" for b in last):
            return FakeModel.text("You are looking at Testland with ADUs on.")
        return FakeModel.tool("ping_context", {})

    fake = FakeModel(script)
    ask_routes.use_model(app, fake)
    try:
        context, page, watch = open_page(browser, base)
        open_box(page)
        expect(page.get_by_test_id("ask-chat")).to_be_visible()
        no_fixed_box(page)
        expect(page.get_by_test_id("ask-off")).to_have_count(0)
        expect(page.get_by_test_id("ask-chat-notice")).to_have_text(NOTICE)
        ask(page, "What am I looking at?")
        answer = answers(page).first
        expect(answer).to_contain_text("You are looking at Testland with ADUs on.", timeout=30000)
        expect(answer).to_have_attribute("data-stop", "end_turn")
        answer.locator("summary", has_text="How it was answered").click()
        expect(answer.locator(".ask-chat-steps li[data-tool=ping_context]")).to_contain_text(
            "Read what is on screen"
        )
        # The server got the view on screen as the context block.
        system_text = json.dumps(fake.requests[0]["system"])
        assert "TL" in system_text or "Testland" in system_text
        assert watch.problems == []
        context.close()
    finally:
        ask_routes.use_model(app, None)


# ------------------------------------------------------------------ on, mocked replies


def test_answer_is_text_with_chips_built_from_the_steps(browser, server):
    base, _ = server
    risky = 'ADUs add homes. <img src=x onerror="window.__hit=1"> [link](https://example.org)'
    mock = Mock(replies=[reply(risky)])
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "How many homes would ADUs add?")
    answer = answers(page).first
    expect(answer).to_be_visible()
    text = answer.locator(".ask-answer-text")
    expect(text).to_have_text(risky)
    assert text.locator("img, a").count() == 0
    assert page.evaluate("window.__hit") is None
    # The request: one question and the view on screen.
    body = mock.bodies[0]
    assert body["messages"] == [{"role": "user", "text": "How many homes would ADUs add?"}]
    ctx = body["context"]
    assert (ctx["state"], ctx["reforms"], ctx["route"], ctx["preset"]) == (
        "TL",
        ["adu"],
        "state",
        "central",
    )
    assert set(ctx) == {"state", "reforms", "overrides", "preset", "route", "param", "county"}
    # Chips: screens and data sources are links into this page; a document is plain text.
    chips = answer.get_by_test_id("ask-chat-chips")
    reform = chips.locator("a[data-route=reform]")
    expect(reform).to_have_count(1)
    assert reform.get_attribute("href").startswith("#/reform/adu?")
    expect(chips.locator("a[data-route=method]")).to_have_count(1)
    expect(chips.locator("a[data-source=bps_county_annual]")).to_have_count(1)
    expect(chips.locator("span[data-source='docs/methods/adu.md']")).to_have_count(1)
    for href in chips.locator("a").evaluate_all("els => els.map(e => e.getAttribute('href'))"):
        assert href.startswith("#/")
    # Run id behind "How it was answered"; one not-legal-advice line; the live region reads it.
    answer.locator("summary", has_text="How it was answered").click()
    expect(answer.get_by_test_id("ask-chat-run")).to_have_text(RUN)
    expect(page.get_by_text("Not legal advice", exact=False)).to_have_count(1)
    expect(page.get_by_test_id("ask-live")).to_contain_text("ADUs add homes.")
    expect(page.locator("#chat-input")).to_have_value("")
    shot(page, "answer-1440")
    # A source chip opens Method & data on its Sources section.
    chips.locator("a[data-source=bps_county_annual]").click()
    expect(page).to_have_url(re.compile(r"#/method\?"))
    expect(page.locator("#provenance")).to_be_visible(timeout=30000)
    assert problems(watch) == []
    context.close()


def test_explain_more_sends_the_history_and_keeps_focus(browser, server):
    base, _ = server
    mock = Mock(replies=[reply("First answer."), reply("Longer answer.")])
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "Why?")
    expect(answers(page)).to_have_count(1)
    more = page.get_by_role("button", name="Explain more")
    expect(more).to_have_count(1)
    more.focus()
    page.keyboard.press("Enter")
    expect(answers(page)).to_have_count(2)
    expect(answers(page).nth(1)).to_contain_text("Longer answer.")
    assert mock.bodies[1]["messages"] == [
        {"role": "user", "text": "Why?"},
        {"role": "assistant", "text": "First answer."},
        {"role": "user", "text": "Explain more."},
    ]
    # Only the last answer offers "Explain more"; focus is back in the text box.
    expect(page.get_by_role("button", name="Explain more")).to_have_count(1)
    expect(page.locator("#chat-input")).to_be_focused()
    assert problems(watch) == []
    context.close()


def test_cut_short_answers_say_so(browser, server):
    base, _ = server
    mock = Mock(
        replies=[
            reply("Part of it", stop="max_tokens"),
            reply("Some", stop="round_limit"),
            reply("Whole."),
        ]
    )
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "Tell me everything")
    first = answers(page).nth(0)
    expect(first.get_by_test_id("ask-chat-cut")).to_contain_text("length limit")
    expect(page.get_by_test_id("ask-live")).to_contain_text("Cut short")
    ask(page, "And the limits?")
    expect(answers(page).nth(1).get_by_test_id("ask-chat-cut")).to_contain_text("lookup limit")
    ask(page, "Thanks")
    expect(answers(page).nth(2)).to_contain_text("Whole.")
    expect(answers(page).nth(2).get_by_test_id("ask-chat-cut")).to_have_count(0)
    shot(page, "cut-short")
    assert problems(watch) == []
    context.close()


def test_errors_are_plain_words(browser, server):
    base, _ = server
    mock = Mock(
        replies=[
            (
                429,
                {"error": "rate_limited", "message": "Too many questions from this address."},
                {"Retry-After": "120"},
            ),
            reply("Back again."),
            "abort",
            (
                429,
                {"error": "daily_cap", "message": "The Ask assistant reached today's limit."},
                {"Retry-After": "36000"},
            ),
            (503, {"error": "ask_failed", "message": "The model service did not answer."}, {}),
            (
                503,
                {"error": "ask_unavailable", "message": "The Ask assistant is off on this server."},
                {},
            ),
        ]
    )
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "One")
    err = page.get_by_test_id("ask-chat-error").last
    expect(err).to_have_attribute("data-code", "rate_limited")
    expect(err).to_contain_text(
        "Too many questions from this address. Try again in about 2 minutes."
    )
    expect(page.get_by_test_id("ask-live")).to_contain_text("Too many questions")
    shot(page, "rate-limited")
    err.get_by_role("button", name="Try again").click()
    expect(answers(page).last).to_contain_text("Back again.")
    assert mock.bodies[1]["messages"] == [{"role": "user", "text": "One"}]
    # No connection: the one line, the question back in the text box, no error card.
    errors = page.get_by_test_id("ask-chat-error").count()
    ask(page, "Two")
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.locator("#chat-input")).to_have_value("Two")
    expect(page.get_by_test_id("ask-chat-error")).to_have_count(errors)
    expect(page.get_by_test_id("ask-question").last).not_to_have_text("Two")
    ask(page, "Three")
    cap = page.get_by_test_id("ask-chat-error").last
    expect(cap).to_have_attribute("data-code", "daily_cap")
    expect(page.get_by_test_id("ask-off")).to_have_count(0)  # it answered: it is reachable
    expect(cap.get_by_role("button", name="Try again")).to_have_count(0)
    ask(page, "Four")
    expect(page.get_by_test_id("ask-chat-error").last).to_contain_text(
        "The model service did not answer."
    )
    # Off on the server: the one line; the question comes back; nothing else answers.
    ask(page, "Five")
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.locator("#chat-input")).to_have_value("Five")
    no_fixed_box(page)
    assert len(mock.bodies) == 6
    assert problems(watch) == []
    context.close()


def test_stop_gives_the_question_back(browser, server):
    base, _ = server
    mock = Mock(replies=["hold", reply("After stop.")])
    context, page, _watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "A slow one")
    expect(page.get_by_test_id("ask-chat-busy")).to_be_visible()
    stop = page.get_by_test_id("ask-chat").get_by_role("button", name="Stop", exact=True)
    stop.click()
    expect(page.get_by_test_id("ask-chat-busy")).to_have_count(0)
    expect(page.locator("#chat-input")).to_have_value("A slow one")
    expect(page.locator("#chat-input")).to_be_focused()
    expect(page.get_by_test_id("ask-question")).to_have_count(0)
    page.locator("#chat-input").press("Enter")
    expect(answers(page)).to_contain_text("After stop.")
    for route in mock.held:
        with contextlib.suppress(Exception):  # the browser dropped it already
            route.fulfill(
                status=200, content_type="application/json", body=json.dumps(reply("late"))
            )
    page.wait_for_timeout(300)
    expect(page.get_by_text("late", exact=True)).to_have_count(0)
    context.close()


def test_no_suggestions_and_no_switch_before_or_after_an_answer(browser, server):
    base, _ = server
    mock = Mock(replies=[reply("Kept answer.")])
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    no_fixed_box(page)
    expect(page.locator(".ask-thread")).to_be_hidden()  # empty until a question is asked
    ask(page, "Keep me")
    expect(answers(page)).to_have_count(1)
    no_fixed_box(page)
    page.locator(".ask").get_by_role("button", name="Clear", exact=True).click()
    expect(answers(page)).to_have_count(0)
    no_fixed_box(page)
    expect(page.locator("#chat-input")).to_be_focused()
    assert problems(watch) == []
    context.close()


def test_keyboard_path_and_escape(browser, server):
    base, _ = server
    mock = Mock(replies=[reply("Keyboard answer.")])
    context, page, watch = open_page(browser, base, mock=mock)
    open_box(page)
    expect(page.get_by_label("Your question for the assistant")).to_be_focused()
    page.keyboard.type("By keyboard")
    page.keyboard.press("Shift+Enter")
    page.keyboard.type("two lines")
    expect(page.locator("#chat-input")).to_have_value("By keyboard\ntwo lines")
    page.keyboard.press("Enter")
    expect(answers(page)).to_contain_text("Keyboard answer.")
    # Tab from the thread start reaches the chips, then "Explain more", in reading order.
    page.locator(".ask-thread").focus()
    seen = []
    for _ in range(8):
        page.keyboard.press("Tab")
        seen.append(page.evaluate("document.activeElement.textContent.trim()"))
        box = page.evaluate(
            "(() => { const r = document.activeElement.getBoundingClientRect();"
            " return [r.top, r.bottom, innerHeight]; })()"
        )
        assert box[1] > 0 and box[0] < box[2], seen[-1]
    assert any("Explain more" in s for s in seen)
    assert any("bps_county_annual" in s for s in seen)
    page.locator("#chat-input").focus()
    page.keyboard.press("Escape")
    toggle = page.locator(".ask .chat-toggle")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    assert problems(watch) == []
    context.close()


def test_reduced_motion_runs_nothing(browser, server):
    base, _ = server
    mock = Mock(replies=["hold"])
    context, page, _watch = open_page(browser, base, mock=mock, reduced_motion="reduce")
    open_box(page)
    ask(page, "Still?")
    expect(page.get_by_test_id("ask-chat-busy")).to_be_visible()
    page.wait_for_timeout(500)
    running = page.evaluate(
        "document.getAnimations().filter(a => a.effect && a.effect.target"
        " && a.effect.target.closest && a.effect.target.closest('.ask')).length"
    )
    assert running == 0
    page.get_by_test_id("ask-chat").get_by_role("button", name="Stop", exact=True).click()
    context.close()


@pytest.mark.perf_budget
@pytest.mark.parametrize("width", WIDTHS)
def test_widths_fit_without_shift(browser, server, width):
    base, _ = server
    long_ids = reply(
        "A long answer " * 40,
        steps=[
            {
                "tool": "get_reform_result",
                "input": {"state": "TL", "reform": "adu"},
                "status": "ok",
                "sources": [
                    "a_very_long_source_identifier_without_spaces_that_must_wrap_somewhere_ok",
                    "docs/modules/a_long_module_note_name.md",
                ],
                "run_id": RUN,
            }
        ],
    )
    viewport = {"width": width, "height": 900 if width > 400 else 800}
    extra = {"has_touch": True, "is_mobile": True} if width < 768 else {}
    # The Ask box moves nothing while the page loads, and its toggle has the same box whether
    # the assistant is off or on (the status reply arrives after the first paint).
    shift, toggle_box = {}, {}
    for mode, status in (("off", OFF), ("on", ON)):
        mock = Mock(status=status, replies=[long_ids])
        context = browser.new_context(viewport=viewport, **extra)
        mock.install(context)
        page = context.new_page()
        page.add_init_script(SHIFT_WATCH)
        watch = Watch(page, base)
        page.goto(f"{base}#/state?{QUERY}")
        expect(page.locator("main#main")).to_be_visible()
        expect(page.locator(".map-area")).not_to_have_attribute(
            "data-map-status", "loading", timeout=30000
        )
        page.wait_for_timeout(2500)
        shift[mode] = page.evaluate("window.__askShift")
        toggle_box[mode] = page.evaluate(TOGGLE_BOX)
        if mode == "off":
            context.close()
    toggle = page.locator(".ask .chat-toggle")
    toggle.click()
    ask(page, "Long?")
    expect(answers(page)).to_have_count(1)
    page.wait_for_timeout(400)
    sizes = page.evaluate(
        "(() => { const s = document.scrollingElement;"
        " const p = document.querySelector('.ask-chat');"
        " return [s.scrollWidth, s.clientWidth, p.scrollWidth, p.clientWidth]; })()"
    )
    assert sizes[0] <= sizes[1], f"page scrolls sideways at {width}: {sizes}"
    assert sizes[2] <= sizes[3], f"panel scrolls sideways at {width}: {sizes}"
    if width < 768:
        for sel in [".ask-chat-chip", ".ask-send", ".ask-chat-more", ".ask-chat-link"]:
            heights = page.locator(sel).evaluate_all(
                "els => els.map(e => e.getBoundingClientRect().height)"
            )
            assert all(h >= 43.5 for h in heights), (sel, heights)
    shot(page, f"width-{width}")
    assert shift == {"off": [], "on": []}, f"layout shift in the Ask box at {width}: {shift}"
    assert toggle_box["on"] == toggle_box["off"], toggle_box
    assert problems(watch) == []
    context.close()


@pytest.mark.parametrize("width", [390, 360])
def test_ai_badge_shows_on_phones_when_the_chat_is_open(browser, server, width):
    """On a phone the open box shows its "AI" badge; closed it hides it, off and on alike."""
    base, _ = server
    viewport = {"width": width, "height": 800}
    mock = Mock(status=ON, replies=[reply()])
    context, page, watch = open_page(
        browser, base, viewport=viewport, mock=mock, has_touch=True, is_mobile=True
    )
    badge = page.locator(".ask .ask-badge")
    expect(badge).to_have_count(1)
    expect(badge).to_be_hidden()  # closed: the bar stays short
    page.locator(".ask .chat-toggle").click()
    expect(badge).to_be_visible()
    expect(page.get_by_test_id("ask-chat-notice")).to_have_text(NOTICE)
    fit = page.evaluate(
        "(() => { const t = document.querySelector('.ask .chat-toggle');"
        " const s = document.scrollingElement;"
        " return [t.scrollWidth, t.clientWidth, s.scrollWidth, s.clientWidth]; })()"
    )
    assert fit[0] <= fit[1] and fit[2] <= fit[3], fit
    shot(page, f"phone-badge-{width}")
    assert problems(watch) == []
    context.close()
    # off: the same box and badge, and the one "not available" line
    context, page, watch = open_page(
        browser, base, viewport=viewport, mock=Mock(status=OFF), has_touch=True, is_mobile=True
    )
    expect(page.locator(".ask .ask-badge")).to_be_hidden()
    page.locator(".ask .chat-toggle").click()
    expect(page.locator(".ask .ask-badge")).to_be_visible()
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    no_fixed_box(page)
    shot(page, f"phone-off-{width}")
    context.close()


def test_phone_shot(browser, server):
    base, _ = server
    mock = Mock(replies=[reply()])
    context, page, watch = open_page(
        browser, base, viewport=PHONE, mock=mock, has_touch=True, is_mobile=True
    )
    page.locator(".ask .chat-toggle").click()
    ask(page, "How many homes would ADUs add?")
    expect(answers(page)).to_have_count(1)
    shot(page, "phone-390")
    assert problems(watch) == []
    context.close()


# ------------------------------------------------------------------ Stop sends nothing again


@pytest.mark.parametrize("how", ["click", "enter"])
def test_stop_does_not_ask_again(browser, server, how):
    """A real click or Enter on Stop drops the ask; the form sends nothing again."""
    base, _ = server
    mock = Mock(replies=["hold", reply("After stop.")])
    context, page, _watch = open_page(browser, base, mock=mock)
    open_box(page)
    ask(page, "How sure is the baseline?")
    stop = page.locator(".ask .ask-send.is-stop")
    expect(stop).to_be_visible()
    if how == "click":
        stop.click()
    else:
        stop.focus()
        page.keyboard.press("Enter")
    expect(page.locator(".ask .ask-send.is-stop")).to_have_count(0)
    expect(page.locator("#chat-input")).to_have_value("How sure is the baseline?")
    page.wait_for_timeout(800)
    assert len(mock.bodies) == 1, "Stop sent the question again"
    for route in mock.held:
        with contextlib.suppress(Exception):  # the page dropped it already
            route.abort()
    context.close()


# ------------------------------------------------------------------ the hosted site (/api/ask)


@pytest.fixture(scope="module")
def hosted_url(tmp_path_factory):
    """The static build with the hosted assistant on, plus an exported Testland (no engine).

    The plain file server has no /api/ask: each test answers it in the browser (or leaves it
    unanswered, which is a 404 like a site without the function).
    """
    import functools
    import shutil
    from http.server import ThreadingHTTPServer

    from visionhousing.export_static import export_static

    dist = vite_build(
        "build:static",
        tmp_path_factory.mktemp("dist-hosted"),
        env={"VISIONHOUSING_HOSTED_ASK": "on", "VISIONHOUSING_ASSISTANT": "on"},
    )
    shutil.rmtree(dist / "data", ignore_errors=True)
    export_static(
        "TL", dist / "data", packs_dir=tmp_path_factory.mktemp("packs-hosted"), draws=100,
        tract_sections="static",
    )  # fmt: skip
    handler = functools.partial(shell.QuietHandler, directory=str(dist))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()
    srv.server_close()


class HostedMock(Mock):
    """Answers the hosted function: GET /api/ask (status) and POST /api/ask (one ask)."""

    def install(self, context) -> None:
        context.route(re.compile(r".*/api/ask$"), self._route)

    def _route(self, route) -> None:
        if route.request.method == "GET":
            self._status(route)
        else:
            self._ask(route)


def _hosted_problems(watch: Watch) -> list[str]:
    expected = ("the server responded with a status of", "/api/ask")
    return [p for p in watch.problems if not any(e in p for e in expected)]


def test_hosted_answer_comes_from_the_function_and_says_ai(browser, hosted_url):
    mock = HostedMock()
    context, page, watch = open_page(browser, hosted_url, mock=mock)
    asked: list[str] = []
    page.on("request", lambda r: "/ask" in r.url and asked.append(r.url))
    open_box(page)
    no_fixed_box(page)
    ask(page, "How many homes would ADUs add?")
    expect(answers(page)).to_have_count(1, timeout=15000)
    expect(page.get_by_test_id("ask-chat-ai").first).to_contain_text("AI answer")
    assert mock.status_calls == 1 and len(mock.bodies) == 1
    assert mock.bodies[0]["context"]["state"] == "TL"
    assert asked and all(u.endswith("/api/ask") for u in asked)  # never /api/v1/ask
    expect(page.get_by_test_id("ask-off")).to_have_count(0)
    assert _hosted_problems(watch) == []
    context.close()


@pytest.mark.parametrize(
    ("failure", "off"),
    [
        (
            (
                429,
                {"error": "rate_limited", "message": "Too many questions."},
                {"Retry-After": "60"},
            ),
            False,
        ),
        ((429, {"error": "daily_cap", "message": "Today's limit."}, {"Retry-After": "600"}), False),
        ((503, {"error": "ask_unavailable", "message": "Off."}, {}), True),
        ((503, {"error": "ask_failed", "message": "Failed."}, {}), False),
        ("abort", True),
    ],
)
def test_hosted_failure_gives_no_other_answer(browser, hosted_url, failure, off):
    mock = HostedMock(replies=[failure])
    context, page, watch = open_page(browser, hosted_url, mock=mock)
    open_box(page)
    ask(page, "How many homes would ADUs add?")
    if off:
        expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE, timeout=15000)
        expect(page.locator("#chat-input")).to_have_value("How many homes would ADUs add?")
        expect(page.get_by_test_id("ask-chat-error")).to_have_count(0)
    else:
        err = page.get_by_test_id("ask-chat-error")
        expect(err).to_have_attribute("data-code", failure[1]["error"], timeout=15000)
        expect(err).to_contain_text(failure[1]["message"])
        expect(page.get_by_test_id("ask-off")).to_have_count(0)
    expect(page.get_by_test_id("ask-chat-answer")).to_have_count(0)
    no_fixed_box(page)
    page.wait_for_timeout(300)
    assert len(mock.bodies) == 1  # one ask, nothing answered it another way
    assert [p for p in _hosted_problems(watch) if "net::ERR_FAILED" not in p] == []
    context.close()


@pytest.mark.parametrize("status", ["off", "missing"])
def test_hosted_off_or_missing_says_not_available(browser, hosted_url, status):
    off = {"available": False, "model": "claude-sonnet-5-5", "reason": "off"}
    unavailable = (503, {"error": "ask_unavailable", "message": "Off."}, {})
    mock = HostedMock(status=off, replies=[unavailable]) if status == "off" else None
    context, page, watch = open_page(browser, hosted_url, mock=mock)
    open_box(page)
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    no_fixed_box(page)
    shot(page, f"hosted-{status}")
    # A question still tries the function (it may be back); off or missing, the same line.
    ask(page, "How many homes would ADUs add?")
    expect(page.locator("#chat-input")).to_have_value("How many homes would ADUs add?")
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    expect(page.get_by_test_id("ask-chat-answer")).to_have_count(0)
    no_fixed_box(page)
    assert mock is None or len(mock.bodies) == 1
    assert [p for p in _hosted_problems(watch) if "501" not in p] == []
    context.close()


def test_hosted_answer_after_off_clears_the_line(browser, hosted_url):
    """The status said off, but the function answers now: the answer shows and the line goes."""
    off = {"available": False, "model": "claude-sonnet-5-5", "reason": "off"}
    mock = HostedMock(status=off, replies=[reply("Back on.")])
    context, page, watch = open_page(browser, hosted_url, mock=mock)
    open_box(page)
    expect(page.get_by_test_id("ask-off")).to_have_text(NOT_AVAILABLE)
    ask(page, "How many homes would ADUs add?")
    expect(answers(page)).to_contain_text("Back on.", timeout=15000)
    expect(page.get_by_test_id("ask-off")).to_have_count(0)
    assert _hosted_problems(watch) == []
    context.close()
