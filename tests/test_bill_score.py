"""Tests for "Score a bill" (visionhousing.ask.bill): text, quote check, schema, scenario, routes.

No key, no network, no real model: replies are hand-written stand-ins in the model
service's reply shape (tests/fixtures/bill_score/reply_*.json), the bill is a made-up
Testland bill (testland_bill.html), and the fetcher gets a fake opener.
"""

from __future__ import annotations

import io
import json
import logging
import tempfile
import urllib.error
from pathlib import Path

import pytest

from visionhousing.api import create_app
from visionhousing.api.answers import app_caller
from visionhousing.ask import routes as ask_routes
from visionhousing.ask.bill import check, propose
from visionhousing.ask.bill.check import ReplyError, build_scenario, check_reply, validate_reply
from visionhousing.ask.bill.fetch import BillFetcher, FetchRefused, official_source
from visionhousing.ask.bill.routes import use_fetcher
from visionhousing.ask.bill.settings import load_bill_settings
from visionhousing.ask.bill.text import BillText, html_to_text, normalise
from visionhousing.ask.client import ModelError, parse_reply
from visionhousing.ask.fake import FakeModel
from visionhousing.engine import hashes

FIX = Path(__file__).parent / "fixtures" / "bill_score"
SETTINGS = load_bill_settings()
BILL_HTML = (FIX / "testland_bill.html").read_bytes()
BILL = html_to_text(BILL_HTML)
OTHER = (FIX / "other_bill.txt").read_text(encoding="utf-8")


def recorded(name: str):
    """A recorded reply, read the way the real client reads the service's JSON."""
    return parse_reply(json.loads((FIX / name).read_text(encoding="utf-8")))


def form(name: str) -> dict:
    return recorded(name).tool_calls[0]["input"]


# ------------------------------------------------------------------ settings


def test_settings_load_and_every_lever_names_a_real_reform():
    from visionhousing.ledger.loader import load_ledger

    ledger = load_ledger()
    ids = {lv.id for lv in SETTINGS.levers}
    assert {"adu_by_right", "units_per_lot", "lot_size", "parking_cap", "fee_cut", "tod"} <= ids
    import yaml

    scen = yaml.safe_load(Path(hashes.ASSUMPTIONS_DIR, "scenarios.yaml").read_text())["scenarios"]
    for lv in SETTINGS.levers:
        assert lv.reform in scen, lv.id
        for key in lv.set:
            assert key in ledger, key
        if lv.value is not None:
            assert lv.value.ledger in ledger, lv.value.ledger


def test_every_source_is_official_https_and_has_a_robots_verdict():
    for s in SETTINGS.sources:
        assert s.robots and s.host.count(".") >= 1
        for ex in s.examples:
            assert ex["url"].startswith(f"https://{s.host}/")
            assert official_source(ex["url"], SETTINGS).state == s.state
    assert {s.state for s in SETTINGS.sources} >= {"PA", "NC", "OR", "WA", "ME"}


def test_feature_files_stay_outside_every_fingerprint():
    assert hashes.assumption_class("ask/bill_score.yaml") == hashes.ASK
    files = [
        p.relative_to(hashes.PACKAGE_DIR).as_posix() for p in hashes._code_files(hashes.PACKAGE_DIR)
    ]
    assert files and not any(f.startswith("ask/") for f in files)


# ------------------------------------------------------------------ text


def test_html_to_text_drops_struck_words_and_print_furniture():
    assert "permitted use by right" in BILL
    assert "but not more than two stories" not in BILL  # <s>
    assert "within a mile of a school" not in BILL  # line-through style
    assert "Testland HB 101 - page 1" not in BILL  # data-footer
    assert "ONE HOME MAY NOT BE BUILT" not in BILL  # script
    assert "\n1\n" not in f"\n{BILL}\n"  # line numbers
    assert "AN ACT relating to homes" in BILL


def test_washington_style_deletion_brackets_are_removed():
    raw = '<div>((<span style="text-decoration:line-through;">(2)</span>))<u>(3)</u> "Affordable"</div>'  # noqa: E501
    assert html_to_text(raw) == '(3) "Affordable"'


def test_normalise_folds_typing_only():
    assert normalise("a\u00a0b\n\t c") == "a b c"
    assert (
        normalise("\u201cHousing\u201d single\u2011family \u2014 x")
        == '"Housing" single-family - x'
    )
    assert normalise("Capitals Stay") == "Capitals Stay"
    assert normalise("single-\n family detached") == "single-family detached"
    assert normalise("Section 1 - Title") == "Section 1 - Title"
    assert normalise("pre- and post-") == "pre-and post-"  # the same on both sides of a search


def test_find_maps_back_to_the_bills_own_words():
    bill = BillText("Section 2.  A municipality\nshall allow \u201cup to four\u201d homes.")
    found = bill.find('shall allow "up to four" homes')
    assert len(found) == 1
    assert bill.original(found[0]) == "shall allow \u201cup to four\u201d homes"


# ------------------------------------------------------------------ quote check: adversarial


@pytest.mark.parametrize(
    ("quote", "reason"),
    [
        ("A municipality shall allow taller buildings within half a mile of a rail station.", "not_found"),  # noqa: E501
        ("Every lot with a single-family home may have one accessory dwelling unit by right", "not_found"),  # noqa: E501
        ("Each development impact fee charged on a new home shall be reduced by 75 percent.", "not_found"),  # noqa: E501
        ("A municipality shall allow up to six dwelling units on each lot", "not_found"),
        ("may not require more than one ... parking space for each new dwelling unit", "not_found"),
        ("each lot zoned for a single-family home, but not more than two stories", "not_found"),
        ("one accessory dwelling unit shall be a permitted use by right", "not_found"),
        ("by right", "too_short"),
        ("a an the of to in", "too_short"),
        ("word " * 140, "too_long"),
    ],
    ids=[
        "invented", "paraphrase", "other_bill", "changed_number", "ellipsis", "struck_words",
        "capitals_changed", "too_short", "common_words", "too_long",
    ],
)  # fmt: skip
def test_quote_check_refuses(quote, reason):
    assert check.check_quote(BillText(BILL), quote, SETTINGS)[0] == reason


def test_quote_from_the_other_bill_is_found_only_in_that_bill():
    q = "Each development impact fee charged on a new home shall be reduced by 75 percent."
    assert check.check_quote(BillText(OTHER), q, SETTINGS)[0] == "ok"
    assert check.check_quote(BillText(BILL), q, SETTINGS)[0] == "not_found"


@pytest.mark.parametrize(
    "quote",
    [
        "One accessory dwelling unit shall be a permitted use by right on every lot with a single-family home",  # noqa: E501
        "One accessory dwelling unit shall be a permitted use by right on every lot\nwith a single\u2011family home",  # noqa: E501
        "shall be reduced by\u00a040 percent",
        'report to the "Housing Committee" each year',
    ],
)
def test_quote_check_accepts_white_space_and_typography_only(quote):
    reason, matches = check.check_quote(BillText(BILL), quote, SETTINGS)
    assert reason == "ok" and len(matches) == 1


# ------------------------------------------------------------------ schema


def test_reply_must_be_an_object_with_mappings():
    for bad in (None, [], "text", {"mappings": "x"}, {"maps": []}, {"mappings": [], "score": 9}):
        with pytest.raises(ReplyError):
            validate_reply(bad, SETTINGS)
    with pytest.raises(ReplyError):
        validate_reply({"mappings": [], "not_mapped": "x"}, SETTINGS)


def test_malformed_items_are_rejected_and_counted():
    proposals, _, counts = validate_reply(form("reply_malformed_items.json"), SETTINGS)
    assert [p.lever for p in proposals] == ["adu_connection_fee_waived"]
    assert counts["rejected"] == 5


def test_more_mappings_than_the_limit_are_dropped_and_counted():
    item = {"lever": "tod", "quote": "x" * 30, "value": None, "note": ""}
    n = SETTINGS.limit("max_mappings")
    proposals, _, counts = validate_reply({"mappings": [item] * (n + 3)}, SETTINGS)
    assert len(proposals) == n and counts["over_limit"] == 3


@pytest.mark.parametrize(
    "value", [True, float("nan"), float("inf"), "lots", "4 homes", [4], {"v": 4}]
)
def test_odd_values_are_rejected(value):
    item = {
        "lever": "units_per_lot",
        "quote": "A municipality shall allow up to four",
        "value": value,
    }
    _, _, counts = validate_reply({"mappings": [item]}, SETTINGS)
    assert counts["rejected"] == 1


def test_reply_form_schema_is_strict_and_lists_only_the_levers():
    tool = propose.reply_form(SETTINGS)
    schema = tool["input_schema"]
    assert schema["additionalProperties"] is False
    item = schema["properties"]["mappings"]["items"]
    assert item["additionalProperties"] is False
    assert item["properties"]["lever"]["enum"] == [lv.id for lv in SETTINGS.levers]
    assert set(item["required"]) == {"lever", "quote", "value", "note"}


# ------------------------------------------------------------------ numbers


def test_numbers_in_reads_digits_commas_and_words():
    assert check.numbers_in("no more than 4,000 square feet") >= {4000.0}
    assert check.numbers_in("up to four dwelling units") >= {4.0}
    assert check.numbers_in("reduced by 40 percent") >= {40.0}
    assert 50.0 not in check.numbers_in("cut by half")
    assert 50.0 in check.numbers_in("cut by half", percent=True)


def test_check_value_rules():
    lot = SETTINGS.lever("lot_size")
    fee = SETTINGS.lever("fee_cut")
    units = SETTINGS.lever("units_per_lot")
    adu = SETTINGS.lever("adu_by_right")
    waived = SETTINGS.lever("adu_connection_fee_waived")
    assert check.check_value(lot, 4000, "no more than 4,000 square feet") == (
        "checked",
        4000,
        {"starter.min_lot_sqft": 4000.0},
    )
    assert check.check_value(fee, 40, "reduced by 40 percent")[2] == {"fees.fee_cut_share": 0.4}
    assert check.check_value(fee, "40%", "reduced by 40 percent")[0] == "checked"
    assert check.check_value(lot, 3500, "no more than 4,000 square feet")[0] == "not_checked"
    assert check.check_value(units, 60, "take effect in 60 days")[0] == "not_checked"  # bounds
    assert check.check_value(units, 4.5, "up to 4.5 units")[0] == "not_checked"  # whole number
    assert check.check_value(units, 4, "up to four dwelling units")[0] == "checked"
    assert check.check_value(units, None, "up to four")[0] == "none"
    assert check.check_value(adu, 7, "anything")[0] == "not_asked"
    assert check.check_value(waived, None, "x") == (
        "not_asked",
        None,
        {"adu.utility_connection_fee": 0.0},
    )


# ------------------------------------------------------------------ recorded replies


def test_good_reply_checks_every_quote_and_number():
    out = check_reply(form("reply_good.json"), BillText(BILL), SETTINGS)
    levers = [p["lever"] for p in out["proposals"]]
    assert levers == ["adu_by_right", "adu_connection_fee_waived", "units_per_lot", "lot_size",
                      "parking_cap", "fee_cut"]  # fmt: skip
    by = {p["lever"]: p for p in out["proposals"]}
    assert by["units_per_lot"]["setting"] == {"missing_middle.max_units": 4.0}
    assert by["lot_size"]["setting"] == {"starter.min_lot_sqft": 4000.0}
    assert by["fee_cut"]["setting"] == {"fees.fee_cut_share": 0.4}
    assert by["adu_connection_fee_waived"]["setting"] == {"adu.utility_connection_fee": 0.0}
    for p in out["proposals"]:
        assert p["checked"] and p["quote"] in " ".join(BILL.split())
    assert out["not_checked"] == [] and out["rejected"] == 0
    assert out["not_mapped"][0]["note"] == "A report; no lever."


def test_adversarial_reply_keeps_only_what_the_bill_says():
    out = check_reply(form("reply_adversarial.json"), BillText(BILL), SETTINGS)
    kept = {p["lever"]: p for p in out["proposals"]}
    # Only two quotes are real passages: the act's start date (proposed for a lever it does
    # not show, with a number outside the lever's bounds) and the lot-size passage (with a
    # number not in it). Both are kept for the reader to judge, without the number.
    assert set(kept) == {"units_per_lot", "lot_size"}
    assert kept["units_per_lot"]["value_status"] == "not_checked"
    assert kept["units_per_lot"]["setting"] == {}
    assert kept["lot_size"]["value_status"] == "not_checked" and kept["lot_size"]["setting"] == {}
    reasons = sorted(p["reason"] for p in out["not_checked"])
    assert reasons == ["not_found"] * 7 + ["too_short"]


def test_a_reply_without_the_form_proposes_nothing():
    reply = recorded("reply_no_form.json")
    with pytest.raises(ReplyError):
        propose.form_input(reply, SETTINGS)


def test_the_request_forces_the_form_and_fences_the_bill_text():
    model = FakeModel([recorded("reply_good.json")])
    data, _ = propose.propose(model, BILL, "TL", SETTINGS)
    assert data["mappings"]
    req = model.requests[0]
    assert req["tool_choice"] == {"type": "tool", "name": "propose_levers"}
    assert [t["name"] for t in req["tools"]] == ["propose_levers"]
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
    user = req["messages"][0]["content"]
    assert user.index("<<<BILL TEXT>>>") < user.index(BILL) < user.index("<<<END BILL TEXT>>>")
    for lv in SETTINGS.levers:
        assert f"- {lv.id}: " in user
    assert req["max_tokens"] == SETTINGS.limit("max_output_tokens")


# ------------------------------------------------------------------ scenario


EXCLUDES = {
    "starter_home_lots": ["adu", "missing_middle"],
    "fee_deferral_with_affordability": ["fees"],
}


def test_scenario_rechecks_every_pick_and_builds_reforms_and_overrides():
    good = form("reply_good.json")["mappings"]
    picks = [{k: m[k] for k in ("lever", "quote", "value")} for m in good]
    picks.append(
        {
            "lever": "tod",
            "quote": "within half a mile of a rail station a town shall",
            "value": None,
        }
    )
    picks.append({"lever": "nope", "quote": good[0]["quote"]})
    out = build_scenario(picks, BillText(BILL), SETTINGS, EXCLUDES)
    assert out["reforms"] == ["adu", "missing_middle", "starter_home_lots", "parking", "fees"]
    assert out["overrides"] == {
        "adu.utility_connection_fee": 0.0,
        "missing_middle.max_units": 4.0,
        "starter.min_lot_sqft": 4000.0,
        "fees.fee_cut_share": 0.4,
    }
    assert {d["reason"] for d in out["dropped"]} == {"not_found", "malformed"}
    pairs = {(c["a"], c["b"]) for c in out["conflicts"]}
    assert pairs == {("adu", "starter_home_lots"), ("missing_middle", "starter_home_lots")}


def test_scenario_with_one_lever_has_no_conflict_and_no_override():
    q = "A municipality may not require more than one off-street parking space"
    out = build_scenario([{"lever": "parking_cap", "quote": q}], BillText(BILL), SETTINGS, EXCLUDES)
    assert out == {**out, "reforms": ["parking"], "overrides": {}, "conflicts": [], "dropped": []}


# ------------------------------------------------------------------ the web addresses


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, ctype: str = "text/html; charset=utf-8"):
        super().__init__(body)
        self.headers = {"Content-Type": ctype}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(
        self, body: bytes = BILL_HTML, error: Exception | None = None, ctype: str = "text/html"
    ):
        self.body, self.error, self.ctype, self.seen = body, error, ctype, []

    def open(self, request, timeout=None):
        self.seen.append((request.full_url, dict(request.header_items())))
        if self.error:
            raise self.error
        return FakeResponse(self.body, self.ctype)


@pytest.fixture
def app():
    built = create_app(packs_dir=Path(tempfile.mkdtemp()))
    return built.fastapi


def call(app, method, path, body=None):
    status, raw = app_caller(app)(method, f"/api/v1{path}", body)
    return status, json.loads(raw) if raw else None


def test_status_without_a_key_lists_sources_and_levers(app, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    status, body = call(app, "GET", "/bill/status")
    assert status == 200 and body["available"] is False and body["reason"] == "no_key"
    assert [lv["id"] for lv in body["levers"]] == [lv.id for lv in SETTINGS.levers]
    assert "Not legal advice" in body["footer"]
    status, body = call(app, "POST", "/bill/propose", {"state": "TL", "text": BILL})
    assert status == 503 and body["error"] == "bill_unavailable"


def test_propose_with_a_scripted_model(app):
    ask_routes.use_model(app, FakeModel([recorded("reply_adversarial.json")]))
    status, body = call(app, "POST", "/bill/propose", {"state": "TL", "text": BILL})
    assert status == 200
    assert {p["lever"] for p in body["proposals"]} == {"units_per_lot", "lot_size"}
    assert len(body["not_checked"]) == 8 and body["text_id"]
    assert app.state.ask.cap.used == 1


def test_propose_failures_are_plain_errors(app):
    ask_routes.use_model(app, FakeModel([recorded("reply_no_form.json")]))
    assert call(app, "POST", "/bill/propose", {"text": BILL})[1]["error"] == "bad_reply"
    ask_routes.use_model(
        app, FakeModel([ModelError("http", "the model service answered 500", 500)])
    )
    assert call(app, "POST", "/bill/propose", {"text": BILL})[1]["error"] == "bill_failed"
    assert call(app, "POST", "/bill/propose", {"text": "too short"})[1]["error"] == "too_short"
    long = "x " * (SETTINGS.limit("max_paste_chars") // 2 + 10)
    assert call(app, "POST", "/bill/propose", {"text": long})[1]["error"] == "too_long"
    assert call(app, "POST", "/bill/propose", {"text_id": "0" * 64})[0] == 409
    assert call(app, "POST", "/bill/propose", {"text": BILL, "state": "P1"})[0] == 400


def test_propose_shares_the_ask_rate_limit(app):
    ask_routes.use_model(app, FakeModel([recorded("reply_good.json")]))
    ask_routes.use_settings(app, app.state.ask.settings.with_changes(asks_per_window=2))
    assert call(app, "POST", "/bill/propose", {"text": BILL})[0] == 200
    assert call(app, "POST", "/bill/propose", {"text": BILL})[0] == 200
    status, body = call(app, "POST", "/bill/propose", {"text": BILL})
    assert status == 429 and body["error"] == "rate_limited"


def test_propose_counts_in_the_daily_cap(app):
    ask_routes.use_model(app, FakeModel([recorded("reply_good.json")]))
    ask_routes.use_settings(app, app.state.ask.settings.with_changes(daily_model_requests=1))
    assert call(app, "POST", "/bill/propose", {"text": BILL})[0] == 200
    assert call(app, "POST", "/bill/propose", {"text": BILL})[1]["error"] == "daily_cap"


def test_no_bill_words_reach_the_log(app, caplog):
    ask_routes.use_model(app, FakeModel([recorded("reply_good.json")]))
    with caplog.at_level(logging.DEBUG):
        call(app, "POST", "/bill/propose", {"text": BILL})
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "accessory dwelling" not in logged and "Testland" not in logged


def test_scenario_address_rechecks_and_names_conflicts(app):
    good = form("reply_good.json")["mappings"]
    picks = [{k: m[k] for k in ("lever", "quote", "value")} for m in good]
    picks.append(
        {"lever": "tod", "quote": "forged words the browser made up for the test", "value": None}
    )
    status, body = call(
        app, "POST", "/bill/scenario", {"state": "TL", "text": BILL, "picks": picks}
    )
    assert status == 200
    assert "tod" not in body["reforms"] and body["dropped"] == [
        {"lever": "tod", "reason": "not_found"}
    ]
    assert {(c["a"], c["b"]) for c in body["conflicts"]} == {
        ("adu", "starter_home_lots"),
        ("missing_middle", "starter_home_lots"),
    }
    assert all("Untick one" in c["message"] for c in body["conflicts"])


def test_scenario_runs_through_the_usual_run_address(app):
    q = "Each development impact fee charged on a new home shall be reduced by 40 percent."
    _, sc = call(
        app,
        "POST",
        "/bill/scenario",
        {"text": BILL, "picks": [{"lever": "fee_cut", "quote": q, "value": 40}]},
    )
    assert sc["reforms"] == ["fees"] and sc["overrides"] == {"fees.fee_cut_share": 0.4}
    status, run = call(app, "POST", "/run", {"state": "TL", "reforms": sc["reforms"],
                                             "overrides": sc["overrides"], "draws": 200, "explain": False})  # noqa: E501  # fmt: skip
    assert status == 200
    added = run["reform_results"]["fees"]["added"]
    assert added["p10"] <= added["p50"] <= added["p90"]


# ------------------------------------------------------------------ fetching


@pytest.mark.parametrize(
    "url",
    [
        "http://www.palegis.us/legislation/bills/text/HTM/2025/0/HB2186/PN3373",
        "https://palegis.example.org/legislation/bills/text/HTM/2025/0/HB2186/PN3373",
        "https://www.palegis.us/cfdocs/legis/home.cfm",
        "https://user:pw@www.palegis.us/legislation/bills/text/HTM/2025/0/HB2186/PN3373",
        "https://www.palegis.us:8443/legislation/bills/text/HTM/2025/0/HB2186/PN3373",
        "https://www.palegis.us/legislation/bills/text/HTM/../../../cfdocs/x",
        "https://app.leg.wa.gov/billsummary?BillNumber=1110",
        "https://law.justia.com/codes/pennsylvania/",
        "https://ecode360.com/PA1234",
        "",
        None,
    ],
)
def test_only_official_text_pages_may_be_fetched(url):
    with pytest.raises(FetchRefused) as exc:
        official_source(url, SETTINGS)
    assert exc.value.code == "not_official"


def test_sources_marked_paste_only_are_refused():
    with pytest.raises(FetchRefused) as exc:
        official_source(
            "https://olis.oregonlegislature.gov/liz/2019R1/Measures/Overview/HB2001", SETTINGS
        )
    assert exc.value.code == "no_fetch"


def test_fetcher_waits_between_requests_and_keeps_pages():
    now = [100.0]
    waits: list[float] = []
    opener = FakeOpener()
    f = BillFetcher(SETTINGS, opener=opener, clock=lambda: now[0], sleep=waits.append)
    a = "https://www.ncleg.gov/Sessions/2025/Bills/House/HTML/H1v1.html"
    b = "https://www.ncleg.gov/Sessions/2025/Bills/House/HTML/H2v1.html"
    page = f.fetch(a)
    assert "permitted use by right" in page.text and page.state == "NC"
    assert page.title.startswith("Testland House Bill 101")
    f.fetch(a)  # kept: no second request
    assert len(opener.seen) == 1
    f.fetch(b)
    assert waits == [SETTINGS.source_for("NC").gap_seconds]
    ua = opener.seen[0][1].get("User-agent", "")
    assert ua == "visionhousing (open-source research tool)"
    assert f.cached(page.sha256).text == page.text
    assert f.cached("not a fingerprint") is None


@pytest.mark.parametrize(
    ("error", "ctype", "body"),
    [
        (urllib.error.HTTPError("u", 302, "Found", {}, None), "text/html", b""),
        (urllib.error.HTTPError("u", 404, "Not Found", {}, None), "text/html", b""),
        (TimeoutError(), "text/html", b""),
        (None, "application/pdf", b"%PDF-1.7"),
        (None, "text/html", b"<html><body><script>x</script></body></html>"),
        (None, "text/html", b"x" * 3_000_002),
    ],
    ids=["redirect", "missing", "timeout", "pdf", "no_text", "too_large"],
)
def test_fetch_failures_are_refusals(error, ctype, body):
    f = BillFetcher(
        SETTINGS, opener=FakeOpener(body=body, error=error, ctype=ctype), sleep=lambda s: None
    )
    with pytest.raises(FetchRefused) as exc:
        f.fetch("https://www.palegis.us/legislation/bills/text/HTM/2025/0/HB1/PN1")
    assert exc.value.code == "failed"


def test_fetch_address_then_propose_and_scenario_by_text_id(app):
    use_fetcher(app, BillFetcher(SETTINGS, opener=FakeOpener(), sleep=lambda s: None))
    url = "https://lawfilesext.leg.wa.gov/biennium/2023-24/Htm/Bills/Session%20Laws/House/1.SL.htm"
    status, page = call(app, "POST", "/bill/fetch", {"url": url})
    assert status == 200 and page["state"] == "WA" and page["too_long"] is False
    assert (
        call(app, "POST", "/bill/fetch", {"url": "https://example.com/bill"})[1]["error"]
        == "not_official"
    )
    ask_routes.use_model(app, FakeModel([recorded("reply_good.json")]))
    status, prop = call(app, "POST", "/bill/propose", {"text_id": page["text_id"]})
    assert status == 200 and prop["state"] == "WA" and len(prop["proposals"]) == 6
    picks = [
        {"lever": p["lever"], "quote": p["quote"], "value": p["value"]}
        for p in prop["proposals"][:1]
    ]
    status, sc = call(app, "POST", "/bill/scenario", {"text_id": page["text_id"], "picks": picks})
    assert status == 200 and sc["reforms"] == ["adu"]


def test_fetch_has_its_own_limit_per_client(app):
    use_fetcher(app, BillFetcher(SETTINGS, opener=FakeOpener(), sleep=lambda s: None))
    url = "https://www.palegis.us/legislation/bills/text/HTM/2025/0/HB9/PN9"
    for _ in range(SETTINGS.limit("fetches_per_window")):
        assert call(app, "POST", "/bill/fetch", {"url": url})[0] == 200
    status, body = call(app, "POST", "/bill/fetch", {"url": url})
    assert status == 429 and body["error"] == "fetch_limited"
