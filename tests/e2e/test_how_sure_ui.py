"""End-to-end: the Methods page's "How sure" card and the right panel's link to it.

On the static build with the committed exports (Pennsylvania):

- the card shows four rows, each with its evidence label: the baseline back-test (the state's
  own ``validation.json`` ``reliability``: state ranges N of M overlapping past windows, county
  ranges N of M with the share), the richer forecasts tried, the facts behind the inputs and
  the reform ranges (``how-sure.json``, written by scripts/gen_how_sure.py); every figure on it
  is one of those files'; no fit score appears except in the note that says why none is shown;
- its links reach the back-test part and the full documents;
- the right panel's "4 How sure" section (Preview and Expanded) holds a link that opens the
  Methods page at the card, its heading focused and in view;
- layout shift at most 0.02 while the Methods page loads (default form, folds closed), at
  1440 x 900 and 390 x 844;
- reduced motion: nothing in the card animates; phone: no sideways page scroll and the card's
  and the link's targets are 44 px or more.
"""

from __future__ import annotations

import json

import pytest

if __name__ != "__main__":
    import test_evidence_labels as ev
    from playwright.sync_api import expect

    browser = ev.browser
    site_url = ev.site_url

# Measured in the page's default form (folds closed; tests/e2e/conftest.py opens them otherwise).
METHOD_FOLDED = True

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
CLS = 0.02
METHOD = "#/method?v=1&s=PA"
RUNNING_IN_CARD = """() => document.getAnimations()
  .filter((a) => a.effect && a.effect.target && a.effect.target.closest
    && a.effect.target.closest('[data-testid=how-sure-card]'))
  .map((a) => a.animationName || a.transitionProperty || 'script')"""


def files() -> tuple[dict, dict]:
    hs = ev.DATA / "how-sure.json"
    val = ev.DATA / "PA" / "validation.json"
    if not hs.is_file() or not val.is_file():
        pytest.skip("no how-sure.json or PA validation.json in web/public/data")
    rel = json.loads(val.read_text(encoding="utf-8")).get("reliability")
    if not rel:
        pytest.skip("the PA export carries no back-test count")
    return json.loads(hs.read_text(encoding="utf-8")), rel


def open_method(browser, url, size, motion="no-preference"):
    context, page, watch = ev.open_page(
        browser, url, size, METHOD, motion_pref=motion, details=False
    )
    card = page.get_by_test_id("how-sure-card")
    expect(card).to_be_visible(timeout=60000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(2000)
    return context, page, watch, card


@pytest.mark.perf_budget
@pytest.mark.parametrize("size", [DESKTOP, PHONE], ids=["desktop", "phone"])
def test_card_reads_the_saved_files_and_holds_still(browser, site_url, size):
    hs, rel = files()
    context, page, watch, card = open_method(browser, site_url, size)
    s, c = rel["state_range"], rel["county_ranges"]
    back = card.get_by_test_id("hs-back-test")
    expect(back).to_contain_text(f"in {s['covered']} of {s['cases']} overlapping past windows")
    expect(back).to_contain_text(
        f"in {c['covered']:,} of {c['cases']:,} ({round(c['coverage'] * 100)}%)"
    )
    expect(back.get_by_test_id("hs-tag")).to_have_text(
        hs["range_kinds"]["back_tested_range"]["tag"], ignore_case=True
    )
    sec = hs["studies"]["second"]
    studies = card.get_by_test_id("hs-studies")
    expect(studies).to_contain_text("no challenger passed its pass test")
    expect(studies).to_contain_text("no candidate passed")
    expect(studies).to_contain_text(f"{sec['county_cases']:,} county cases")
    expect(studies.get_by_test_id("hs-tag")).to_have_text("Research only")
    reg = hs["register"]
    expect(card.get_by_test_id("hs-facts")).to_contain_text(
        f"{reg['confirmed']} of {reg['rows']} facts confirmed"
    )
    reform = card.get_by_test_id("hs-reform")
    expect(reform.get_by_test_id("hs-tag")).to_have_text(
        hs["range_kinds"]["simulation_range"]["tag"], ignore_case=True
    )
    expect(card.get_by_test_id("hs-r2-note")).to_contain_text("No fit score is shown here.")
    rows_text = " ".join(card.locator(".hs-row").all_inner_texts())
    assert "R²" not in rows_text and "calibrat" not in rows_text.lower(), rows_text
    shifts = page.evaluate("window.__shifts")
    total = sum(v for _, v in shifts)
    assert total <= CLS, f"layout shift {total:.4f} at {size['width']}: {shifts}"
    assert page.evaluate("document.documentElement.scrollWidth") <= size["width"]
    if size["width"] < 768:
        for box in [el.bounding_box() for el in card.locator(".hs-go").all()]:
            assert box and box["height"] >= 44, box
    # The back-test link opens that part.
    back.locator(".hs-go").click()
    expect(page.locator("#mp-validation details.mp-more")).to_have_attribute("open", "")
    assert watch.problems == []
    context.close()


def test_card_does_not_move_with_reduced_motion(browser, site_url):
    files()
    context, page, _watch, card = open_method(browser, site_url, DESKTOP, motion="reduce")
    assert page.evaluate(RUNNING_IN_CARD) == []
    card.locator(".hs-go").first.hover()
    page.wait_for_timeout(100)
    assert page.evaluate(RUNNING_IN_CARD) == []
    context.close()


@pytest.mark.parametrize(
    ("size", "wide"),
    [(DESKTOP, True), (DESKTOP, False), (PHONE, False)],
    ids=["expanded", "preview", "phone"],
)
def test_right_panel_link_opens_the_card(browser, site_url, size, wide):
    files()
    context, page, watch = ev.open_page(
        browser, site_url, size, "#/state?v=1&s=PA&r=adu", wide=wide, details=False
    )
    link = page.locator(
        "[data-zone=right] [data-testid=how-sure-link], [data-testid=how-sure-link]"
    ).first
    expect(link).to_be_visible(timeout=60000)
    head = link.locator("xpath=preceding::*[contains(@class,'rp-head')][1]")
    expect(head).to_have_attribute("data-answer", "sure")
    if size["width"] < 768:
        assert link.bounding_box()["height"] >= 44
    link.click()
    expect(page.get_by_test_id("how-sure-card")).to_be_visible(timeout=60000)
    expect(page.locator("#mp-how-sure-h")).to_be_focused()
    page.wait_for_timeout(300)
    top = page.locator("#mp-how-sure").bounding_box()["y"]
    assert 0 <= top < size["height"] / 2, top
    assert "#/method" in page.url
    assert watch.problems == []
    context.close()
