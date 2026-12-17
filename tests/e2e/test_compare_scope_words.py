"""End-to-end: Compare's scope words, the brief's name and pattern notes (Testland, live, headless).

- the user guide calls the decision view's long brief "Full brief", as its button does;
- Compare, the pair box: the headline-scope button's words stay on one line and inside the
  button and the screen, at phone width (390 px) and at desktop width (1280 px); its full
  scope words stay readable (visible text or title);
- Compare, the other scope buttons: the server's short words on one line, the long label as
  title and description;
- a county open on the Answer on a phone, the Homes layer with no reform on: the legend is
  never an empty box
  (shown with words, or not shown at all); on State "County table" is in the right panel's
  header;
- Patterns: the decision rule's note is printed beside the declared date, word for word from
  the server's reply.

Screenshots go to a git-ignored local folder, or to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, api, open_route

base_url = shell.base_url
browser = shell.browser

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
SLOW = 240000  # the ranking part runs the engine many times the first time it is asked
WIDE = {"width": 1280, "height": 900}

LINES_JS = """(el) => {
  const r = document.createRange();
  r.selectNodeContents(el);
  const rects = [...r.getClientRects()].filter((x) => x.width > 0);
  const tops = new Set(rects.map((x) => Math.round(x.top)));
  const b = el.getBoundingClientRect();
  return { lines: tops.size, over: el.scrollWidth > el.clientWidth + 1,
           right: b.right, left: b.left, title: el.title || "", text: el.innerText.trim() };
}"""


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / f"r2-left-{name}.png"))


def test_user_guide_names_the_full_brief():
    text = (ROOT / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8")
    assert "one-page brief, the table and the share link" not in " ".join(text.split())
    assert "Full brief" in text


def open_compare_detail(page) -> None:
    """Open Compare's detail: Expand, one level, no fold inside (a phone opens it the same way)."""
    expect(page.get_by_test_id("look-expand")).to_be_attached(timeout=SLOW)
    shell.open_expand(page)
    expect(page.get_by_test_id("cmp-detail")).to_have_count(0)
    expect(page.get_by_test_id("pair-detail")).to_be_attached(timeout=SLOW)


def check_scope_button(browser, base_url, viewport, name, **kw):
    api(base_url, "states/TL/comparisons?part=ranking")  # the page then reads the kept part
    context, page, watch = open_route(
        browser, base_url, "compare", viewport, query="v=1&s=TL&r=adu", **kw
    )
    expect(page.get_by_test_id("pair-line")).to_be_attached(timeout=SLOW)
    # The scope buttons sit in Compare's Expand.
    open_compare_detail(page)
    box = page.get_by_test_id("pair-detail")
    head = box.locator(".pair-scopes .seg").first
    expect(head).to_be_attached()
    head.scroll_into_view_if_needed()
    expect(head).to_be_visible()
    m = head.evaluate(LINES_JS)
    shot(page, f"compare-scope-{name}")
    assert m["lines"] == 1, m
    assert not m["over"], m
    assert m["left"] >= 0 and m["right"] <= viewport["width"], m
    # The scope's full words are still there for a reader (visible text or the title).
    full = m["text"] + " " + m["title"]
    assert "permit survey" in full, m
    assert watch.problems == []
    context.close()


def test_compare_scope_button_fits_on_a_phone(browser, base_url):
    check_scope_button(browser, base_url, PHONE, "phone", is_mobile=True, has_touch=True)


def test_compare_scope_button_fits_on_a_desktop(browser, base_url):
    check_scope_button(browser, base_url, WIDE, "desktop")


def test_compare_other_scope_buttons_say_the_short_words(browser, base_url):
    """Every other scope button prints the server's short words on one line.

    The long label is its title and its description (visually hidden span), so no server word
    is lost.
    """
    rank = api(base_url, "states/TL/comparisons?part=ranking")["ranking"]
    scopes = {s: v for s, v in (rank.get("by_scope") or {}).items() if v.get("short")}
    assert scopes, "the ranking reply carries no short scope words"
    context, page, watch = open_route(browser, base_url, "compare", WIDE, query="v=1&s=TL&r=adu")
    expect(page.get_by_test_id("pair-line")).to_be_attached(timeout=SLOW)
    open_compare_detail(page)
    box = page.get_by_test_id("pair-detail")
    seen = 0
    for scope, v in scopes.items():
        btn = box.locator(f'.pair-scopes .seg[data-scope="{scope}"]')
        if btn.count() == 0:
            continue
        seen += 1
        btn.scroll_into_view_if_needed()
        m = btn.evaluate(LINES_JS)
        assert m["text"] == v["short"], m
        assert m["title"] == v["label"], m
        assert m["lines"] == 1 and not m["over"], m
        described = btn.get_attribute("aria-describedby")
        assert described, m
        assert page.locator(f"#{described}").inner_text().strip() == v["label"]
    assert seen, "no other scope button in the top two's detail"
    shot(page, "compare-scope-short")
    assert watch.problems == []
    context.close()


EMPTY_JS = """(el) => el.offsetParent === null
  || getComputedStyle(el).display === 'none'
  || el.innerText.trim().length > 0"""


def test_phone_place_homes_key_is_never_an_empty_box(browser, base_url):
    context, page, _watch = open_route(
        browser, base_url, "#/state", PHONE, query="v=1&s=TL&c=99001", is_mobile=True,
        has_touch=True,
    )  # fmt: skip
    expect(page.locator(".map-canvas canvas")).to_have_count(1, timeout=30000)
    key = page.locator(".hud .map-legend")
    expect(key).to_have_count(1, timeout=30000)
    expect(key).to_have_class(re.compile("is-prompt"))
    page.wait_for_timeout(800)
    shot(page, "place-phone-key")
    assert key.evaluate(EMPTY_JS), "the legend is an empty box"
    context.close()
    # State on a phone, no reform on: the key holds only its prompt, so it steps aside (no
    # empty box); the "County table" button is in the right panel's header.
    context, page, _watch = open_route(
        browser, base_url, "state", PHONE, query="v=1&s=TL", is_mobile=True, has_touch=True
    )
    key = page.locator(".hud .map-legend")
    expect(key).to_have_count(1, timeout=30000)
    expect(key).to_be_hidden()
    expect(page.get_by_test_id("county-table-button")).to_be_attached(timeout=30000)
    context.close()


def test_patterns_print_the_rule_note_beside_the_declared_date(browser, base_url):
    reply = api(base_url, "context/patterns?state=TL")
    assert reply["status"] == "ok" and reply["rule_note"]
    context, page, _watch = open_route(browser, base_url, "state", DESKTOP, query="v=1&s=TL")
    # The patterns sit in the closed Background drawer at the end of the Answer: open it.
    drawer = page.get_by_test_id("background")
    expect(drawer).to_be_attached(timeout=30000)
    drawer.locator("summary").first.click()
    expect(drawer).to_have_attribute("open", "")
    panel = page.get_by_test_id("ctx-patterns")
    expect(panel.locator(".pt-declared").first).to_be_visible(timeout=30000)
    rule = panel.get_by_test_id("pt-rule")
    expect(rule).to_contain_text(reply["rule_note"])
    expect(rule).to_contain_text(reply["rule_declared_on"])
    context.close()
