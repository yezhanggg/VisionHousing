"""End-to-end: the short "What the model cannot tell you".

In a real browser (Chromium through Playwright, headless, Testland) it checks:

- "What the model cannot tell you" on Why is short by default: its first three limits as
  one-line bullets (each the limit's own first sentence, or the words before its colon when
  that sentence is long) and "Show all limits (N)", which opens every limit
  in full in place by keyboard (``aria-expanded``, ``aria-controls``, the focus stays on the
  button, "Show fewer" folds it again); the full list is the engine's words, in its order;
- a profile section's limits (Place's "More detail") are the same, two bullets, each a
  sentence of the section's own text.

(The Over time pickers this module also checked went with the map's year-by-year view; the map
section's absence of it is checked in tests/e2e/test_left_panel.py and test_part_c.py.)

Screenshots (desktop and phone; limits folded and open) go to a git-ignored local folder, or
to ``$VH_SHOTS`` when set.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import test_shell as shell
from playwright.sync_api import expect
from test_shell import DESKTOP, PHONE, SHOTS, open_route, wait_results

base_url = shell.base_url
browser = shell.browser

OUT = Path(os.environ.get("VH_SHOTS") or SHOTS)
ROOT = Path(__file__).resolve().parents[2]


def shot(page, name: str, clip: str = "") -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(350)
    if clip:
        box = page.locator(clip).first.bounding_box()
        vw = page.viewport_size
        x, y = max(0, box["x"] - 8), max(0, box["y"] - 8)
        page.screenshot(
            path=str(OUT / f"pickers-limits-{name}.png"),
            clip={
                "x": x,
                "y": y,
                "width": min(vw["width"] - x, box["width"] + 16),
                "height": min(vw["height"] - y, box["height"] + 16),
            },
        )
    else:
        page.screenshot(path=str(OUT / f"pickers-limits-{name}.png"))


def split_first(text: str) -> tuple[str, str]:
    """The first sentence and the rest (web/js/ui/preview.js splitFirst)."""
    t = str(text or "").strip()
    m = re.search(r"[.!?](?=\s+[A-Z(“\"])", t)
    if not m:
        return t, ""
    return t[: m.start() + 1], t[m.start() + 1 :].strip()


def short_limit(text: str) -> str:
    """A limit's one-line form (web/js/ui/limits.js shortLimit)."""
    first, _ = split_first(text)
    if len(first) <= 90:
        return first
    at = first.find(": ")
    return first[:at] if 12 <= at <= 72 else first


def sentences(text: str) -> list[str]:
    """A paragraph as its sentences (web/js/ui/limits.js sentencesOf)."""
    out, rest = [], str(text or "").strip()
    while rest:
        first, rest = split_first(rest)
        out.append(first)
    return out


# --------------------------------------------------------------------------- the limits


def why_limits(base: str) -> tuple[list[str], dict]:
    e = shell.run_of(base, ["adu"])["explanation"]
    mine = [t["text"] for t in e["limits"]["reforms"]["adu"]["items"]]
    general = e["limits"]["general"]
    notes = [t["text"] for t in (e.get("reform_notes") or {}).get("adu", [])]
    titles = [f"{general['title']}{len(general['items'])}"]
    if notes:
        titles.append(f"Notes on this reform{len(notes)}")
    return mine + [t["text"] for t in general["items"]] + notes, {"titles": titles}


def one_line(items) -> None:
    """Each short bullet is one line: no wrap, its height under two of its lines."""
    rows = items.evaluate_all(
        """(els) => els.map((li) => {
          const t = li.querySelector('.lim-text');
          const c = getComputedStyle(t);
          return { h: li.getBoundingClientRect().height, size: parseFloat(c.fontSize),
                   wrap: c.whiteSpace };
        })"""
    )
    for r in rows:
        assert r["wrap"] == "nowrap" and r["h"] < 2 * r["size"] * 1.2, r


def test_why_limits_are_short_then_all_by_keyboard(browser, base_url):
    context, page, watch = open_route(browser, base_url, "reform", DESKTOP, query="v=1&s=TL&r=adu")
    wait_results(page)
    every, extra = why_limits(base_url)
    assert len(every) > 3, every
    block = page.locator("#limits").get_by_test_id("why-limits")
    expect(block).to_have_attribute("data-total", str(len(every)), timeout=60000)
    short = block.get_by_test_id("limits-short").locator("li")
    expect(short).to_have_text([short_limit(t) for t in every[:3]])
    one_line(short)
    expect(block.get_by_test_id("limits-more")).to_have_count(0)  # the button counts them
    full = block.get_by_test_id("limits-full")
    expect(full).to_be_hidden()
    expect(full).to_have_attribute("role", "region")
    toggle = block.get_by_test_id("limits-toggle")
    expect(toggle).to_have_text(f"Show all limits ({len(every)})")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_have_attribute("aria-controls", full.get_attribute("id"))
    page.locator("#limits").scroll_into_view_if_needed()
    shot(page, "limits-folded-desktop", "#limits")
    # Enter opens every limit in full, in place; the focus stays on the button.
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_be_focused()
    expect(toggle).to_have_text("Show fewer")
    expect(full).to_be_visible()
    expect(full.locator("li")).to_have_text(every)
    expect(full.locator("li:visible")).to_have_count(len(every))
    expect(full.locator(".lim-title")).to_have_text(extra["titles"])
    expect(block.get_by_test_id("limits-short")).to_be_hidden()
    page.locator("#limits").evaluate("(el) => el.scrollIntoView({ block: 'start' })")
    shot(page, "limits-open-desktop", '[data-zone="right"]')
    # Space folds it again; the button stays focused and in view.
    page.keyboard.press("Space")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    expect(full).to_be_hidden()
    expect(short).to_have_count(3)
    expect(toggle).to_be_in_viewport()
    # The link to the method stays under the limits.
    expect(page.locator("#limits .method-link")).to_be_visible()
    assert watch.problems == []
    context.close()


def test_why_limits_on_a_phone(browser, base_url):
    context, page, watch = open_route(
        browser, base_url, "reform", PHONE, query="v=1&s=TL&r=adu", is_mobile=True, has_touch=True
    )
    wait_results(page)
    every, _ = why_limits(base_url)
    block = page.locator("#limits").get_by_test_id("why-limits")
    expect(block).to_have_attribute("data-total", str(len(every)), timeout=60000)
    toggle = block.get_by_test_id("limits-toggle")
    toggle.scroll_into_view_if_needed()
    assert toggle.bounding_box()["height"] >= 44
    one_line(block.get_by_test_id("limits-short").locator("li"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(page, "limits-folded-phone")
    toggle.click()
    expect(block.get_by_test_id("limits-full").locator("li:visible")).to_have_count(len(every))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(page, "limits-open-phone")
    assert watch.problems == []
    context.close()


def test_place_section_limits_are_short_then_all(browser, base_url):
    county = "99001"
    profile = shell.api(base_url, f"profile/TL/{county}")
    context, page, watch = open_route(
        browser, base_url, f"#/place/{county}", DESKTOP, query="v=1&s=TL"
    )
    detail = page.get_by_test_id("place-detail")
    expect(detail).to_be_attached(timeout=120000)
    if detail.get_attribute("open") is None:
        detail.locator("summary").first.click()
    expect(detail).to_have_attribute("open", "")
    blocks = page.locator("[data-testid^=place-limits-]")
    expect(blocks.first).to_be_visible(timeout=60000)
    by_key = {s["key"]: s for s in profile["sections"] if s.get("limits")}
    seen = 0
    for i in range(blocks.count()):
        block = blocks.nth(i)
        key = block.get_attribute("data-testid").removeprefix("place-limits-")
        said = sentences(by_key[key]["limits"])
        expect(block).to_have_attribute("data-total", str(len(said)))
        expect(block.get_by_test_id("limits-short").locator("li")).to_have_text(
            [short_limit(t) for t in said[:2]]
        )
        toggle = block.get_by_test_id("limits-toggle")
        if len(said) > 2:
            seen += 1
            expect(block.get_by_test_id("limits-more")).to_have_count(0)
            expect(toggle).to_have_text(f"Show all limits ({len(said)})")
    assert seen > 0, "no section had more than two limits"
    people = page.get_by_test_id("place-limits-people")
    said = sentences(by_key["people"]["limits"])
    people.scroll_into_view_if_needed()
    shot(page, "place-limits-folded", "#facts-people")
    people.get_by_test_id("limits-toggle").press("Enter")
    expect(people.get_by_test_id("limits-toggle")).to_be_focused()
    expect(people.get_by_test_id("limits-full").locator("li:visible")).to_have_text(said)
    shot(page, "place-limits-open", "#facts-people")
    assert watch.problems == []
    context.close()
