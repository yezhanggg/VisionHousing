"""End-to-end: the paired-draw line on Compare's first view and the baseline-card warning tag.

On Testland, live (the back end), in a headless browser:

- Compare, first view (nothing opened): the top two under the bars for the leading pair of
  the ranking part's benchmark order, in plain words built from the server's share text; in
  Expand (one level, no fold inside) the server's paired win-share sentence, word for word
  (`pairs[].text`, "in X% of the modeled draws (Monte Carlo standard error ...)"), on the
  headline permit scope;
- the scope buttons (in Expand) switch the sentence to the server's sentence for
  another ADU scope (`pairs[].by_scope.<scope>.text`) and back, with `aria-pressed` following;
- "What would reverse it" lists exactly the tested input ends whose case swaps the two, and
  its button opens "More comparisons" on the ranking card;
- a reform the replies mark not measured (``reform_results.<k>.not_measured``,
  ``comparisons.ranking.not_measured``) carries the label "not measured" in the bars and the
  table, is never one of the pair, has its mark said under the line, and a question about it
  gets the mark, never the top two reforms' pair;
- the State screen's folded baseline card shows a "Warning" tag on the summary and on the
  row when the server's view has a row of kind `warning` (the reply is given a warning row
  by the test, because Testland has no permit history and so no baseline card).

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, api, no_sideways_scroll, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
SLOW = 240000  # the ranking part runs the engine many times the first time it is asked


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"a_u3-{name}.png"))


def leading_pair(rank: dict) -> dict:
    order = rank["benchmark"]["order"]
    return next(p for p in rank["pairs"] if p["higher"] == order[0] and p["lower"] == order[1])


def swaps(rank: dict, pair: dict) -> list[str]:
    """Labels of the tested input ends whose case puts the lower reform above the higher."""
    label = {x["parameter"]: x["label"] for x in rank["inputs"]}
    out = []
    for c in rank["cases"]:
        o = c["order"]
        if c["changed"] and o.index(pair["lower"]) < o.index(pair["higher"]):
            name = label.get(c["parameter"], c["parameter"])
            out.append(f"{name} at its {c['end']} end ({c['value_text']})")
    return out[:3]


def test_pair_line_on_the_first_view_equals_the_api(browser, base_url):
    rank = api(base_url, "states/TL/comparisons?part=ranking")["ranking"]
    pair = leading_pair(rank)
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    box = page.get_by_test_id("pair-line")
    expect(box).to_be_visible(timeout=SLOW)
    # In view: plain words with the server's own share text.
    expect(box.get_by_test_id("pair-plain")).to_contain_text(pair["share_text"])
    # Expand holds the sentence and the controls in place, one level: no fold inside it.
    shell.open_expand(page)
    expect(page.get_by_test_id("cmp-detail")).to_have_count(0)
    expect(page.locator('[data-zone="right"] .look-full details.look-more')).to_have_count(0)
    more = page.get_by_test_id("pair-detail")
    expect(more).to_be_visible()
    line = more.get_by_test_id("pair-line-text")
    # The headline scope: the server's sentence, word for word, with its standard error.
    expect(line).to_have_text(pair["text"])
    assert "of the modeled draws" in pair["text"] and "standard error" in pair["text"]
    expect(box).to_have_attribute("data-higher", pair["higher"])
    expect(box).to_have_attribute("data-lower", pair["lower"])
    # The verdict words are not the only comparison: the line sits in the first view,
    # with "More comparisons" still folded.
    expect(page.get_by_test_id("cmp-more")).not_to_have_attribute("open", "")
    shot(page, "compare-first-view")
    box.scroll_into_view_if_needed()
    shot(page, "compare-pair-line")

    # The other scopes, one press away, and back.
    others = {s: v for s, v in (pair.get("by_scope") or {}).items() if v.get("text")}
    assert others, "Testland's leading pair holds an ADU reform, so it has other scopes"
    head = more.locator(".pair-scopes .seg").first
    expect(head).to_have_attribute("aria-pressed", "true")
    for scope, v in others.items():
        btn = more.locator(f'.pair-scopes .seg[data-scope="{scope}"]')
        # Short words on the button, the long label as its title (both the server's).
        expect(btn).to_have_text(rank["by_scope"][scope]["short"])
        expect(btn).to_have_attribute("title", rank["by_scope"][scope]["label"])
        btn.focus()
        page.keyboard.press("Enter")
        expect(btn).to_have_attribute("aria-pressed", "true")
        expect(head).to_have_attribute("aria-pressed", "false")
        expect(line).to_have_text(v["text"])
        expect(box).to_have_attribute("data-scope", scope)
    more.scroll_into_view_if_needed()
    shot(page, "compare-other-scope")
    head.click()
    expect(line).to_have_text(pair["text"])

    # What would reverse it: the cases that swap the two, then the ranking card.
    flips = swaps(rank, pair)
    if flips:
        expect(more.get_by_test_id("pair-flips").locator("li")).to_have_text(flips)
    else:
        expect(more.get_by_test_id("pair-flips-none")).to_be_visible()
    more.get_by_test_id("pair-open-ranking").click()
    expect(page.get_by_test_id("cmp-more")).to_have_attribute("open", "")
    card = page.get_by_test_id("cmp-ranking")
    rows = card.locator(".cmp-rank-row")
    expect(rows).to_have_count(len(rank["benchmark"]["order"]), timeout=SLOW)
    expect(card).to_be_in_viewport()
    shot(page, "compare-ranking-opened")
    assert watch.problems == []
    context.close()


def test_bars_come_before_the_sentence_at_1280x720(browser, base_url):
    """Compare at 1280 x 720: the five bars first, then the pair line, then the sentence.

    All five bars are seen without scrolling; the pair line sits right under them and the
    long sentence comes after.
    """
    context, page, watch = open_route(
        browser, base_url, "compare", {"width": 1280, "height": 720}, query="v=1&s=TL&r=adu"
    )
    wait_results(page)
    expect(page.get_by_test_id("pair-line")).to_be_visible(timeout=SLOW)
    order = page.evaluate(
        """() => {
          const bars = document.querySelector('.dock ul.bars');
          const pair = document.querySelector('[data-testid=pair-line]');
          const sent = document.querySelector('[data-testid=compare-sentence]');
          const after = (a, b) =>
            !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
          return {
            barsBeforePair: after(bars, pair),
            pairNext: bars.nextElementSibling === pair,
            pairBeforeSentence: after(pair, sent),
          };
        }"""
    )
    assert order == {"barsBeforePair": True, "pairNext": True, "pairBeforeSentence": True}
    # Every benchmark bar lies inside the panel's visible area with the panel unscrolled.
    rows = page.locator(".dock ul.bars > li.bar-row")
    assert rows.count() >= 5
    for i in range(5):
        expect(rows.nth(i)).to_be_in_viewport(ratio=1)
    shot(page, "compare-1280x720-bars-first")
    assert watch.problems == []
    context.close()


def test_pair_line_fits_a_phone(browser, base_url):
    context, page, _watch = open_route(browser, base_url, "compare", PHONE, query="v=1&s=TL&r=adu")
    wait_results(page)
    expect(page.get_by_test_id("pair-line")).to_be_attached(timeout=SLOW)
    no_sideways_scroll(page, PHONE["width"])
    context.close()


WARNING_VIEW = {
    "version": 2,
    "source": "test reply",
    "rows": [
        {
            "id": "information_cutoff",
            "kind": "fact",
            "label": "Information cutoff",
            "text": "Nothing released after the cutoff is used.",
        },
        {
            "id": "baseline_nowcast_check_2026",
            "kind": "warning",
            "label": "Nowcast warning",
            "status": "warning: 2026 running below the carried level",
            "text": "The carried level is outside the nowcast range. Rule: a written test.",
            "formula": "test formula",
        },
    ],
}


def test_baseline_card_warning_tag(browser, base_url):
    context, page, watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL&r=adu")

    def with_warning(route):
        reply = route.fetch()
        body = reply.json()
        body["baseline_card"] = {"source": "test reply", "view": WARNING_VIEW}
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/v1/states/TL/summary*", with_warning)
    # The left panel's own requests (the ranking for the reform middles, runs) may still be
    # in flight; a reload would cut them off and Watch would list them as failed.
    watch.quiet()
    page.reload()
    wait_results(page)
    card = page.get_by_test_id("baseline-card")
    expect(card).to_be_visible(timeout=60000)
    expect(card.get_by_test_id("bc-fold-warning")).to_have_text("Warning")
    card.locator("summary").first.click()
    row = card.locator('[data-row="baseline_nowcast_check_2026"]')
    expect(row.get_by_test_id("bc-tag-warning")).to_have_text("Warning")
    expect(row.get_by_test_id("bc-text")).to_have_text(WARNING_VIEW["rows"][1]["text"])
    expect(card.locator('[data-row="information_cutoff"] .bc-tag')).to_have_count(0)
    card.scroll_into_view_if_needed()
    shot(page, "baseline-warning")
    assert watch.problems == []
    context.close()


NOT_MEASURED = {
    "label": "not measured",
    "reason": "a test footprint",
    "text": "Transit-oriented density: not measured statewide (a test footprint). It is left out "
    "of rankings and win shares; it is never counted as zero.",
}


def mark_tod_not_measured(page) -> None:
    """Replies in which transit is not measured, in the payload's own fields.

    ``reform_results.tod.not_measured`` and ``comparisons.ranking.not_measured``, with the
    ranking leaving it out of its order, ranges, pairs and cases as the engine does.
    """

    def run_reply(route):
        reply = route.fetch()
        body = reply.json()
        tod = (body.get("reform_results") or {}).get("tod")
        if tod:
            tod["not_measured"] = NOT_MEASURED
            tod["shown"] = False
        route.fulfill(response=reply, body=json.dumps(body))

    def ranking_reply(route):
        reply = route.fetch()
        body = reply.json()
        rk = body["ranking"]
        rk["not_measured"] = [{"reform": "tod", "title": rk["titles"]["tod"], **NOT_MEASURED}]
        rk["benchmark"]["order"] = [r for r in rk["benchmark"]["order"] if r != "tod"]
        rk["benchmark"]["ranges"].pop("tod", None)
        rk["pairs"] = [p for p in rk["pairs"] if "tod" not in (p["higher"], p["lower"])]
        for c in rk["cases"]:
            c["order"] = [r for r in c["order"] if r != "tod"]
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/v1/run", run_reply)
    page.route("**/api/v1/states/TL/comparisons?part=ranking*", ranking_reply)


def test_not_measured_reform_is_labelled_and_never_paired(browser, base_url):
    context, page, watch = open_route(browser, base_url, "compare", DESKTOP, query="v=1&s=TL&r=adu")
    # Let the first view settle, so the reload cuts off no request of its own.
    wait_results(page)
    expect(page.get_by_test_id("pair-line")).to_be_visible(timeout=SLOW)
    mark_tod_not_measured(page)
    # The left panel's own requests (the ranking for the reform middles, runs) may still be
    # in flight; a reload would cut them off and Watch would list them as failed.
    watch.quiet()
    page.reload()
    wait_results(page)
    bar = page.locator(".bar-row[data-key=tod]")
    expect(bar).to_have_attribute("data-hidden", "true", timeout=SLOW)
    expect(bar.get_by_test_id("not-measured-label")).to_have_text("not measured")
    expect(bar.locator(".range")).to_have_count(0)
    expect(page.locator("tr[data-key=tod]").get_by_test_id("not-measured-verdict")).to_have_text(
        "not measured"
    )
    box = page.get_by_test_id("pair-line")
    expect(box).to_be_visible(timeout=SLOW)
    assert "tod" not in (box.get_attribute("data-higher"), box.get_attribute("data-lower"))
    note = box.get_by_test_id("pair-not-measured")
    expect(note).to_contain_text(NOT_MEASURED["text"])
    box.scroll_into_view_if_needed()
    shot(page, "compare-not-measured")
    # The question box over the same replies: the mark, never the top two reforms' pair.
    toggle = page.locator(".ask .chat-toggle")
    toggle.focus()
    page.keyboard.press("Enter")
    ask = page.locator("#chat-input")
    ask.fill("Does transit-oriented density add more than ADUs?")
    ask.press("Enter")
    card = page.get_by_test_id("ask-answer")
    expect(card).to_be_visible(timeout=SLOW)
    expect(card).to_have_attribute("data-status", "unknown")
    expect(card).to_contain_text(NOT_MEASURED["text"])
    expect(card).not_to_contain_text("adds more homes than")
    shot(page, "ask-not-measured")
    assert watch.problems == []
    context.close()


def route_leading_pair(page, share: float, near_tie: bool) -> None:
    """The ranking reply with its leading pair's ranges overlapping at ``share``."""

    def ranking_reply(route):
        reply = route.fetch()
        body = reply.json()
        pair = leading_pair(body["ranking"])
        pair.update(ranges_overlap=True, share_draws_higher_adds_more=share, near_tie=near_tie)
        for entry in (pair.get("by_scope") or {}).values():
            entry["near_tie"] = near_tie
        route.fulfill(response=reply, body=json.dumps(body))

    page.route("**/api/v1/states/TL/comparisons?part=ranking*", ranking_reply)


def test_a_near_tie_reads_too_close_to_call(browser, base_url):
    """A near tie reads "Too close to call" in its one plain point, with no second note.

    Overlapping ranges at 94% are not a near tie: the plain point names the leader.
    """
    for share, tie in ((0.94, False), (0.51, True)):
        context, page, watch = open_route(
            browser, base_url, "compare", DESKTOP, query="v=1&s=TL&r=adu"
        )
        wait_results(page)
        expect(page.get_by_test_id("pair-line")).to_be_visible(timeout=SLOW)
        route_leading_pair(page, share, tie)
        # The left panel's own requests (the ranking for the reform middles, runs) may still be
        # in flight; a reload would cut them off and Watch would list them as failed.
        watch.quiet()
        page.reload()
        wait_results(page)
        box = page.get_by_test_id("pair-line")
        expect(box).to_be_visible(timeout=SLOW)
        expect(box.get_by_test_id("pair-plain")).to_be_visible()
        expect(box.get_by_test_id("pair-not-settled")).to_have_count(0)
        expect(box).not_to_contain_text("not settled")
        if tie:
            expect(box.get_by_test_id("pair-plain")).to_contain_text("Too close to call")
        else:
            expect(box.get_by_test_id("pair-plain")).not_to_contain_text("Too close to call")
        box.scroll_into_view_if_needed()
        shot(page, f"compare-not-settled-{'tie' if tie else 'apart'}")
        assert watch.problems == []
        context.close()
