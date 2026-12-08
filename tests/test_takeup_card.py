"""The take-up card, the fitted / judgement row tags and the state picker's thin-data flag.

- ``api.takeup_card.card`` reads the study file and the state's ledger: every number it prints
  is the study's or the ledger's own value written as text, the reasons and the outcome line
  are the study's sentences, and the two fingerprints are the registered ones;
- it is part of the ``/validation`` reply (``takeup_fit``), so the static site holds it;
- a missing study file or missing words give no card (the screen then shows nothing);
- a fitted alternatives row carries the fitted kind's note; a judgement row does not;
- a real state with no hold-out reliability study is flagged ``thin``
  in the states list; a state in that study and the synthetic states are not;
- the question box names the three new states.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from tests.asgi_client import AsgiClient
from visionhousing.api import alternatives as alt
from visionhousing.api import create_app, service
from visionhousing.api import takeup_card as tc
from visionhousing.api.answers import load_table, parse
from visionhousing.baseline.reliability import reliability_for
from visionhousing.ledger import load_ledger

STUDY = yaml.safe_load(tc.STUDY_PATH.read_text(encoding="utf-8"))
PREREG = tc.STUDY_PATH.parents[1] / "preregistration.yaml"


@pytest.fixture(scope="module")
def reply():
    return tc.card(load_ledger())


def test_plain_numbers_never_use_exponents():
    assert tc.plain(1.06376e-06) == "0.0000011"
    assert tc.plain(0.0044, signed=True) == "+0.0044"
    assert tc.plain(-0.2476, signed=True) == "-0.25"
    assert tc.plain(1.0) == "1"
    assert tc.plain(0.0) == "0"
    assert tc.share(0.0005709) == "0.057%"
    assert tc.share(0.3755) == "38%"
    assert tc.share(0.025) == "2.5%"


def test_card_rows_print_the_study_and_ledger_numbers(reply):
    ledger = load_ledger()
    assert reply["schema"] == "takeup_card.v1"
    assert [r["id"] for r in reply["rows"]] == ["adu", "mm"]
    adu, mm = reply["rows"]
    fitted = ledger[STUDY["adu"]["ledger_id"]]
    bench = ledger["adu.takeup_feasible_annual"]
    q = STUDY["adu"]["rate_quantiles"]
    assert f"{STUDY['adu']['jurisdictions']['kept']:,} California cities" in adu["measured"]
    assert f"{tc.share(q['low'])} to {tc.share(q['high'])}" in adu["measured"]
    # the bottom bound is a percent like every other share, and says where it comes from
    assert tc.share(STUDY["adu"]["feasible_share"]["low"]) in adu["bounded"]
    assert "the tool's own Pennsylvania model" in adu["bounded"]
    assert f"{tc.share(fitted.low)} to {tc.share(fitted.high)} a year" in adu["result"]
    assert f"benchmark {tc.share(bench.low)} to {tc.share(bench.high)}" in adu["result"]
    assert adu["fitted"] is True and mm["fitted"] is False
    p = STUDY["missing_middle"]["primary"]
    lo, hi = p["interval"]
    # one rounding for the interval everywhere: the same as the study's outcome line
    interval = f"({lo:+.3f} to {hi:+.3f})"
    assert f"{p['point']:+.4f} {interval}" in mm["measured"]
    assert interval in reply["outcome"]
    s_low = STUDY["missing_middle"]["lots_per_home"]["low"]
    assert f"about 1 in {tc.one_in(s_low)}" in mm["bounded"] and "0.000" not in mm["bounded"]
    hpp = STUDY["missing_middle"]["homes_per_project"]
    assert (
        f"{hpp['central']} homes per building in the middle, {hpp['high']} at the top"
        in (mm["bounded"])
    )
    assert f"{p['comparisons']} comparison permit offices" in mm["measured"]
    # the result says what is about zero (the measured change), and that nothing is used
    assert mm["result"].startswith("The measured change is about zero")
    assert "No rate from it is used." in mm["result"] and mm["result"] != "About zero."


def test_card_lead_and_tag_carry_the_caveats(reply):
    assert "not a test the benchmark passed" in reply["lead"]
    assert reply["tag"] == "upper reference, fitted to California"
    kinds = alt.load_settings()["kinds"]["fitted"]
    assert reply["tag"] == kinds["tag"]  # the card and the Alternatives sheet say the same
    assert tc.one_in(1.06376e-06) == "940,000" and tc.one_in(0.25) == "4"


def test_card_sentences_are_the_studys(reply):
    mm = STUDY["missing_middle"]
    assert reply["reasons"] == [" ".join(t.split()) for t in mm["reasons"]]
    assert reply["outcome"] == " ".join(mm["outcome_space"].split())
    assert "sits inside the six cities' interval" in reply["outcome"]
    assert "also holds zero" in reply["outcome"]
    assert not any("near zero" in t for t in reply["reasons"])
    assert reply["title"] == "Take-up: judgement beside the record"
    assert reply["columns"] == {
        "measured": "What was measured",
        "bounded": "What was bounded",
        "result": "The result",
    }


def test_card_traces_ids_sources_and_fingerprints(reply):
    blocks = yaml.safe_load(PREREG.read_text(encoding="utf-8"))
    text = json.dumps(blocks, default=str)
    for p in reply["prereg"]:
        assert len(p["sha12"]) == 12 and p["sha12"] in text
    assert {p["block"] for p in reply["prereg"]} == {"takeup_fit_adu", "takeup_fit_mm"}
    ledger = load_ledger()
    assert all(i in ledger for i in reply["assumption_ids"])
    assert "adu.takeup_feasible_annual_ca_fit" in reply["assumption_ids"]
    assert reply["source_ids"] == [s["id"] for s in STUDY["provenance"]["sources"]]
    assert reply["source"] == "assumptions/calibration/takeup_fit.yaml"


def test_card_words_avoid_forecast_and_typed_numbers(reply):
    text = json.dumps(reply).lower()
    assert "forecast" not in text and "predict" not in text
    words = yaml.safe_load(tc.SETTINGS_PATH.read_text(encoding="utf-8"))["words"]["card"]
    # The words hold placeholders only: no digit outside a {name} or the fixed "2-4" label.
    flat = json.dumps(words)
    for token in ("0.0", "%", "265", "81 "):
        assert token not in flat


def test_no_study_no_card(tmp_path):
    assert tc.card(load_ledger(), study=tmp_path / "missing.yaml") is None
    empty = tmp_path / "settings.yaml"
    empty.write_text("words: {}\n", encoding="utf-8")
    assert tc.card(load_ledger(), settings=empty) is None


def test_validation_reply_carries_the_card():
    client = AsgiClient(create_app(packs_dir=Path("/nonexistent-packs")))
    v = client.get("/api/v1/validation?state=TL").json()
    assert v["takeup_fit"]["rows"][0]["id"] == "adu"
    assert v["takeup_fit"]["title"] == "Take-up: judgement beside the record"


def test_fitted_rows_carry_the_kind_note():
    kinds = alt.load_settings()["kinds"]
    fitted = alt._with_basis({"id": "f"}, {"variant": "f", "basis": "fitted"}, kinds)
    other = alt._with_basis({"id": "o"}, {"variant": "o"}, kinds)
    assert fitted["basis_note"] == " ".join(kinds["fitted"]["note"].split())
    assert "upper reference" in fitted["basis_note"]
    assert "basis_note" not in other


def _pack(root: Path, code: str, synthetic: bool = False) -> None:
    d = root / code
    d.mkdir()
    (d / "tracts.csv").write_text("geoid,county\n")
    if synthetic:
        (d / "data_dictionary.json").write_text(json.dumps({"synthetic": True}))
    else:
        (d / "pack_manifest.json").write_text(json.dumps({"pack_hash": f"h-{code}"}))


TEN = ("PA", "VT", "MA", "WY", "ME", "MI", "NC", "OH", "OR", "WA")


def test_states_list_flags_states_without_a_back_test(tmp_path):
    # Since the reliability study's amendment of 2026-12-07 every state with a pack has a
    # hold-out check, so none is thin; a real state with a pack but no entry would be.
    for code in (*TEN, "CO"):
        _pack(tmp_path, code)
    _pack(tmp_path, "DM", synthetic=True)
    states = {s["code"]: s for s in service.available_states(tmp_path)}
    assert states["TL"]["thin"] is False and states["DM"]["thin"] is False
    for code in (*TEN, "CO"):
        assert states[code]["thin"] is (reliability_for(code) is None), code
    assert not any(states[c]["thin"] for c in TEN)
    assert states["CO"]["thin"] is True


def test_question_box_names_the_new_states():
    table = load_table()
    for code, name in (("OH", "Ohio"), ("NC", "North Carolina"), ("MI", "Michigan")):
        assert table["states"][code]["name"] == name
        assert parse(f"How many homes would ADUs add in {name}?", table)["state"] == code
