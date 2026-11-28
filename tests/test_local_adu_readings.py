"""Structured town ADU answers in local_readings.yaml, read by the municipal-readings variant."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from visionhousing.engine import municipal_scope as ms
from visionhousing.law import local_readings as lr

ROOT = Path(__file__).resolve().parents[1]
VT_MAPPED = {
    "vt_barre_city", "vt_bennington", "vt_colchester", "vt_essex", "vt_milton",
    "vt_montpelier", "vt_rutland", "vt_south_burlington",
}  # fmt: skip


def _doc(doc_id="tl_bylaw", **kw):
    d = {
        "doc_id": doc_id, "state": "TL", "title": "Testland bylaw", "publisher": "Testland",
        "url": "https://example.org/bylaw.pdf", "retrieved_on": "2026-11-26", "sha256": "a" * 64,
    }  # fmt: skip
    d.update(kw)
    return d


def _ev(quote="One accessory dwelling unit is a permitted use."):
    return {"doc_id": "tl_bylaw", "locator": "Sec. 1", "quote": quote, "offset": 10}


def _reading(**kw):
    a = {
        "adu_status": "by_right", "adu_detached": True, "adu_owner_occupancy": False,
        "citation": "Sec. 1", "review": "verified", "reviewed_on": "2026-11-28",
        "evidence": [_ev()],
    }  # fmt: skip
    a.update(kw)
    return a


def _place(reading=None, **kw):
    p = {
        "place_id": "tl_town", "state": "TL", "name": "Town (town)", "geoid": "9900100001",
        "status": "verified", "reviewed_on": "2026-11-26", "effective_date": "2025-01-01",
        "facts": [{"topic": "adu", "value": "ADU permitted", "review": "verified",
                   "evidence": [_ev()]}],
    }  # fmt: skip
    if reading is not None:
        p["adu_reading"] = reading
    p.update(kw)
    return p


def _readings(*places):
    return lr.LocalReadings(documents=(_doc(),), places=tuple(places))


def test_shipped_vermont_answers():
    t = lr.adu_rules_table("VT")
    assert set(t["place_id"]) == VT_MAPPED
    assert (t["status"] == "verified").all() and (t["adu_status"] == "by_right").all()
    # Burlington (ADU section reserved), Hartford and Winooski (draft ADU facts) stay unread.
    for pid in ("vt_burlington", "vt_hartford", "vt_winooski"):
        assert pid not in set(t["place_id"])
    cats = ms.municipal_categories(t, as_of="2026-11-30", tests="known_and_in_force")
    assert len(cats) == 8
    # Act 179 voids the owner condition from 2026-07-01: the three towns whose
    # text also allows a detached ADU become already permitted.
    got = dict(zip(cats["name"].str.split(" ").str[0], cats["category"], strict=True))
    assert {k for k, v in got.items() if v == "already_permitted"} == {
        "Bennington", "Colchester", "Rutland",
    }  # fmt: skip
    assert set(got.values()) == {"already_permitted", "by_right_conditions"}
    town_text = ms.municipal_categories(
        lr.adu_rules_table("VT", state_floor=False), as_of="2026-11-30", tests="known_and_in_force"
    )
    assert len(town_text) == 8 and set(town_text["category"]) == {"by_right_conditions"}
    assert lr.adu_rules_table("MA").empty and lr.adu_rules_table("WY").empty


def test_owner_condition_void_only_from_act_179():
    void = lr.owner_condition_void_from("VT")
    assert void is not None and void[0].isoformat() == "2026-07-01"
    assert "4412(1)(E)" in void[2]
    assert lr.owner_condition_void_from("TL") is None
    t = lr.adu_rules_table("VT")
    owner_towns = {p.place_id for p in lr.places_for("VT") if p.adu_reading
                   and p.adu_reading.adu_owner_occupancy is True}  # fmt: skip
    assert len(t) == 8 + len(owner_towns)
    extra = t[t.duplicated("place_id", keep="first")]
    assert set(extra["place_id"]) == owner_towns
    assert set(extra["adu_owner_occupancy"]) == {"0"}
    assert (extra["effective_date"] >= "2026-07-01").all()
    # Before the act took effect only the town's own text counts.
    before = ms.municipal_categories(t, as_of="2026-06-30", tests="in_force")
    assert set(before["category"]) == {"by_right_conditions"}
    after = ms.municipal_categories(t, as_of="2026-07-01", tests="in_force")
    assert "Colchester (town)" in set(after.loc[after["category"] == "already_permitted", "name"])


def test_every_answer_rests_on_a_verified_adu_fact_with_quotes():
    readings = lr.load_local_readings()
    docs = {d.doc_id: d for d in readings.documents}
    for p in readings.places:
        a = p.adu_reading
        if a is None:
            continue
        assert {f.review for f in p.facts if f.topic == "adu"} == {"verified"}
        assert a.evidence and a.citation
        for e in a.evidence:
            assert docs[e.doc_id].kind == "bylaw" and docs[e.doc_id].sha256
            assert e.offset is not None and len(e.quote) <= lr.QUOTE_MAX


def test_rutland_owner_occupancy_corrected():
    (place,) = [p for p in lr.places_for("VT") if p.place_id == "vt_rutland"]
    owner = next(f for f in place.facts if f.topic == "adu_owner_occupancy_text")
    assert owner.value.startswith("yes")
    assert place.adu_reading.adu_owner_occupancy is True


def test_answers_are_checked_by_the_loader():
    with pytest.raises(ValueError, match="needs evidence"):
        _readings(_place(_reading(evidence=[])))
    with pytest.raises(ValueError, match="state floor"):
        _readings(_place(_reading(adu_status="conditional", by_right_basis="state_floor")))
    with pytest.raises(ValueError, match="adu_status"):
        _readings(_place(_reading(adu_status="allowed")))
    with pytest.raises(ValueError, match="no facts"):
        _readings(_place(_reading(), status="not_read", facts=[], not_read_reason="robots"))
    facts = [
        {"topic": "adu", "value": "x", "review": "draft", "evidence": []},
        {"topic": "parking", "value": "1", "review": "verified", "evidence": [_ev()]},
    ]
    with pytest.raises(ValueError, match="verified place and ADU fact"):
        _readings(_place(_reading(), facts=facts))


def test_table_rows_and_categories():
    r = _readings(
        _place(_reading()),
        _place(_reading(adu_detached=None), place_id="tl_b", geoid="9900100002"),
        _place(
            _reading(adu_status="conditional", adu_detached=None, adu_owner_occupancy=None),
            place_id="tl_c",
            geoid="9900100003",
        ),
        _place(_reading(review="draft"), place_id="tl_d", geoid="9900100004"),
        _place(_reading(), place_id="tl_e", geoid="9900101"),  # a Census place: left out
        _place(None, place_id="tl_f", geoid="9900100005"),  # no answer: left out
    )
    t = lr.adu_rules_table("TL", r)
    assert list(t["geoid"]) == ["9900100001", "9900100002", "9900100003", "9900100004"]
    assert list(t["status"]) == ["verified"] * 3 + ["draft"]
    # The later of the place's and the answer's check dates is the knowledge date.
    assert set(t["reviewed_on"]) == {"2026-11-28"}
    cats = ms.municipal_categories(t, as_of="2026-11-30", tests="known_and_in_force")
    assert dict(zip(cats["geoid"], cats["category"], strict=True)) == {
        "9900100001": "already_permitted",
        "9900100002": "by_right_conditions",
        "9900100003": "discretionary",
    }
    # Checked after the as-of date: not counted under known_and_in_force.
    early = ms.municipal_categories(t, as_of="2026-11-27", tests="known_and_in_force")
    assert early.empty
    assert len(ms.municipal_categories(t, as_of="2026-11-27", tests="in_force")) == 3


def test_pack_without_rules_table_uses_the_local_answers(tmp_path):
    tracts = pd.DataFrame({"geoid": ["50007000100", "50007000200"], "county": ["50007"] * 2,
                           "units_1_detached": [100.0, 100.0]})  # fmt: skip
    state = SimpleNamespace(state="VT", tracts=tracts, derived={})
    rules = ms.read_rules(state)
    assert rules is not None and set(rules["place_id"]) == VT_MAPPED
    assert rules.attrs["law_source_id"] == ms.LOCAL_SOURCE_ID
    split = pd.DataFrame(
        {
            "tract": ["50007000100", "50007000100"],
            "county": ["50007"] * 2,
            "cousub": ["66175", "99999"],
            "housing_units_2020": ["75", "25"],
        }
    )
    rule = ms.municipal_rule(
        state, as_of="2026-11-30", tests="known_and_in_force", tract_munis=split
    )
    assert rule.read == pytest.approx([0.75, 0.0])
    col = {ms.LEGAL_PARAM: np.full((2, 1), 0.7), ms.CONDITIONS_PARAM: np.full((2, 1), 0.7)}
    assert rule.share(col)[0] == pytest.approx([0.75 * 0.3 + 0.25 * 0.7, 0.7])
    assert rule.source_ids[0] == ms.LOCAL_SOURCE_ID
    text = (ROOT / "src/visionhousing/data/sources.yaml").read_text(encoding="utf-8")
    for sid in rule.source_ids:
        assert f"- id: {sid}\n" in text, sid
    # A state with no structured answers keeps no table (the variant then equals the benchmark).
    assert ms.read_rules(SimpleNamespace(state="MA", tracts=tracts, derived={})) is None


def test_shipped_file_parses_with_answers():
    data = yaml.safe_load((ROOT / "assumptions/law/local_readings.yaml").read_text("utf-8"))
    n = sum(1 for p in data["places"] if p.get("adu_reading"))
    assert n == len(VT_MAPPED)
