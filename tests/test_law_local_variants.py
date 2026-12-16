"""L2: Vermont and Wyoming local readings enter only through named variants.

- ``vt_missing_middle_town_bylaws``: a verified, in-force town bylaw that allows
  more homes by right than the state floor becomes the level already allowed on
  its part of a tract's lots; everything else keeps the statewide floor.
- ``vt_parking_town_bylaws`` / ``wy_parking_local``: verified local parking
  minimums into the parking mix, the default elsewhere.
- ``oh_parking_local`` / ``me_parking_local`` / ``nc_parking_local``: the same for
  the Ohio, Maine and North Carolina parking readings; a North Carolina county's
  own rule covers only its unincorporated area (pieces outside every
  incorporated place).

Every case checks the three rules: the variant equals the benchmark with no
readings (draw for draw), drafts never feed a number, and a reading counts only
from its effective date (else its review date) relative to the run's as-of date,
and only once it was checked (the knowledge date, ``as_of_tests:
known_and_in_force``); ``as_of_tests: in_force`` reproduces the earlier rule.
Everything is offline; the tract-to-town table is built in the test.
"""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from tests.test_law_floor_middle import run as mm_run
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.law_floor import (
    load_local_settings,
    local_parking_minimums,
    middle_floor_for,
    town_levels_for,
    town_tract_shares,
)
from visionhousing.engine.variants import load_variants
from visionhousing.law.local_readings import READINGS_PATH, LocalReadings, load_local_readings
from visionhousing.law.rights import middle_floor_schedule
from visionhousing.ledger import load_ledger, load_scenarios
from visionhousing.scenarios.missing_middle import LocalLevel, MiddleFloor

YEARS = range(2027, 2032)
AS_OF = "2026-11-30"  # the run's as-of date (assumptions/outcome.yaml)
OLD = "2026-11-24"  # the as-of date before the restatement
BARRE, BURLINGTON = "5002303175", "5000710675"


@pytest.fixture
def old_rule(monkeypatch):
    """The rule of the runs before the restatement: only the in-force date is tested."""
    monkeypatch.setattr("visionhousing.law.inforce.as_of_tests", lambda *a, **k: "in_force")


@pytest.fixture(scope="module")
def ledger():
    return load_ledger()


@pytest.fixture(scope="module")
def scenarios(ledger):
    return load_scenarios(ledger)


@pytest.fixture(scope="module")
def vt():
    return middle_floor_schedule("VT", YEARS)


def _readings(edit=None) -> LocalReadings:
    """The shipped readings, optionally edited as plain data first."""
    data = yaml.safe_load(READINGS_PATH.read_text(encoding="utf-8"))
    if edit is not None:
        edit(data)
    return LocalReadings(documents=tuple(data["documents"]), places=tuple(data["places"]))


def _vt_state(tm=None):
    tracts = pd.DataFrame({"geoid": ["50023000100", "50007000100", "50001000100"]})
    if tm is None:
        tm = pd.DataFrame(
            {
                "tract": ["50023000100", "50023000100", "50007000100"],
                "county": ["50023", "50023", "50007"],
                "cousub": ["03175", "99999", "10675"],  # Barre 3/4, other town 1/4; Burlington
                "housing_units_2020": [300, 100, 500],
            }
        )
    return SimpleNamespace(
        state="VT", tracts=tracts, derived={("parking_law_table", "tract_municipalities"): tm}
    )


# --------------------------------------------------------------------------- variants and rows


def test_variants_and_alternative_rows_are_listed():
    v = load_variants()
    assert v["vt_missing_middle_town_bylaws"].options == {"local_rights": "town_bylaws"}
    assert v["vt_parking_town_bylaws"].options["readings_state"] == "VT"
    assert v["wy_parking_local"].options["readings_state"] == "WY"
    for st in ("OH", "ME", "NC"):
        name = f"{st.lower()}_parking_local"
        assert v[name].reform == "parking"
        assert v[name].options == {"minimums": "local_readings", "readings_state": st}
    with open("assumptions/alternatives.yaml", encoding="utf-8") as fh:
        alt = yaml.safe_load(fh)
    rows = {r.get("variant") or r.get("id"): r for f in alt["reforms"].values() for r in f["rows"]}
    assert rows["vt_missing_middle_town_bylaws"]["states"] == ["VT"]
    assert rows["vt_parking_town_bylaws"]["states"] == ["VT"]
    assert rows["wy_parking_local"]["states"] == ["WY"]
    for st in ("OH", "ME", "NC"):
        assert rows[f"{st.lower()}_parking_local"]["states"] == [st]
    wy_adu = rows["wy_adu_local"]
    assert wy_adu["kind"] == "planned" and wy_adu["states"] == ["WY"]
    assert "Laramie ADU permission not confirmed by a use-table row" in " ".join(
        wy_adu["absent"].split()
    )
    # the reason holds in the readings: the ADU fact is flagged, unlisted uses are prohibited
    laramie = next(p for p in load_local_readings().places if p.place_id == "wy_laramie")
    adu = next(f for f in laramie.facts if f.topic == "adu")
    assert "not confirmed in a use table" in adu.flag
    assert "prohibited" in next(f for f in laramie.facts if f.topic == "unlisted_uses").value


# --------------------------------------------------------------------------- missing middle


def test_town_tract_shares_split_by_2020_housing_units():
    st = _vt_state()
    assert list(town_tract_shares(st.tracts, st.derived[next(iter(st.derived))], BARRE)) == [
        0.75, 0.0, 0.0,
    ]  # fmt: skip
    assert town_tract_shares(st.tracts, None, BARRE) is None  # no table: cannot be placed
    assert town_tract_shares(st.tracts, st.derived[next(iter(st.derived))], "5645050") is None


def test_levels_count_only_once_checked_and_in_force(vt):
    st = _vt_state()
    on_as_of, src, _ = town_levels_for(st, vt, as_of=AS_OF)
    ids = {lv.place_id for lv in on_as_of}
    # every town was checked on 2026-11-26, before the as-of date: Barre and Montpelier
    # print effective dates; Burlington has none and is in force from its review date
    assert {"vt_barre_city", "vt_burlington"} <= ids
    barre = next(lv for lv in on_as_of if lv.place_id == "vt_barre_city")
    assert barre.current == (4,) * 5 and barre.frozen == 4
    assert set(src) == {"vt_wy_local_bylaws", "census_baf_2020_mcd"}
    # not read places and places with a draft small-multiunit fact never count
    assert {"vt_williston", "vt_colchester", "vt_essex"}.isdisjoint(ids)
    # before the check: nothing is known yet, even Barre's 2024 bylaw
    before, src0, notes0 = town_levels_for(st, vt, as_of=OLD)
    assert before == () and src0 == ()
    assert any(
        "Barre (city) (checked on 2026-11-26, after the run's as-of date" in n for n in notes0
    )


def test_the_old_rule_tests_only_the_in_force_date(vt, old_rule):
    st = _vt_state()
    on_old, _, notes = town_levels_for(st, vt, as_of=OLD)
    ids = {lv.place_id for lv in on_old}
    # Barre and Montpelier print effective dates before 2026-11-24; Burlington has none
    # and counts from its review date (2026-11-26), after it
    assert "vt_barre_city" in ids and "vt_burlington" not in ids
    assert any("Burlington (city) (in force from 2026-11-26" in n for n in notes)
    later, _, _ = town_levels_for(st, vt, as_of="2026-11-26")
    assert "vt_burlington" in {lv.place_id for lv in later}


def test_drafts_are_ignored(vt):
    def demote(data):
        for p in data["places"]:
            if p["place_id"] == "vt_barre_city":
                for f in p["facts"]:
                    if f["topic"] == "small_multiunit":
                        f["review"] = "draft"
                        f["check"] = "test: column reading not confirmed"

    got, _, notes = town_levels_for(_vt_state(), vt, as_of=AS_OF, readings=_readings(demote))
    assert "vt_barre_city" not in {lv.place_id for lv in got}
    assert any("Barre (city) (small_multiunit not verified)" in n for n in notes)


def test_unknown_district_rights_keep_the_statewide_floor(vt):
    def blank(data):
        for p in data["places"]:
            if p["place_id"] == "vt_barre_city":
                p["districts"]["R-4"]["local_max_units"] = None

    got, _, notes = town_levels_for(_vt_state(), vt, as_of=AS_OF, readings=_readings(blank))
    assert "vt_barre_city" not in {lv.place_id for lv in got}
    assert any("units allowed not known in R-4" in n for n in notes)


def test_no_crosswalk_no_levels_and_the_engine_hook_names_sources(ledger, vt):
    st = _vt_state()
    st.derived[("parking_law_table", "tract_municipalities")] = None
    got, src, notes = town_levels_for(st, vt, as_of=AS_OF)
    assert got == () and src == ()
    assert any("no tract_municipalities table" in n for n in notes)
    floor, fnotes = middle_floor_for(_vt_state(), ledger, local="town_bylaws", as_of=AS_OF)
    assert floor is not None and floor.local and "vt_wy_local_bylaws" in floor.source_ids
    assert any("Town bylaws (variant" in n for n in fnotes)
    plain, _ = middle_floor_for(_vt_state(), ledger)
    assert plain is not None and plain.local == () and "vt_wy_local_bylaws" not in plain.source_ids
    with pytest.raises(ValueError, match="local_rights"):
        middle_floor_for(_vt_state(), ledger, local="everything")


def _floor(sched, sewer, local=()):
    return MiddleFloor(sched, np.array([sewer]), ("vt_acts_2026",), local)


def _level(share, units=4):
    return LocalLevel("vt_test", "Testtown", np.array([share]), (units,) * 5, units)


def test_variant_equals_the_benchmark_with_no_readings(ledger, scenarios, vt):
    plain = mm_run(ledger, scenarios, _floor(vt, 0.0), rent=4000)
    for local in ((), (_level(0.0),), (_level(1.0, units=2),)):  # none, no lots, not above floor
        got = mm_run(ledger, scenarios, _floor(vt, 0.0, local), rent=4000)
        for stage in ("feasible", "units", "authorized", "net"):
            np.testing.assert_array_equal(got.stages[stage], plain.stages[stage])


def test_a_town_allowing_four_takes_out_the_fourplex_on_its_lots(ledger, scenarios, vt):
    plain = mm_run(ledger, scenarios, _floor(vt, 0.0), rent=4000)
    assert plain.stages["authorized"][0, 0] > 0  # unserved: the fourplex is new above the duplex
    full = mm_run(ledger, scenarios, _floor(vt, 0.0, (_level(1.0),)), rent=4000)
    assert full.stages["authorized"][0, 0] == pytest.approx(0.0)
    half = mm_run(ledger, scenarios, _floor(vt, 0.0, (_level(0.5),)), rent=4000)
    assert half.stages["authorized"][0, 0] == pytest.approx(0.5 * plain.stages["authorized"][0, 0])
    assert half.records["floor_town_bylaw_share"].p50 == pytest.approx(0.5)
    assert "Testtown" in half.records["floor_town_bylaw_share"].name
    # "freeze today's rules" stays a separate record and is zero when the rules agree
    assert half.records["floor_freeze_difference"].p50 == 0.0


# --------------------------------------------------------------------------- parking


def test_parking_minimums_gate_on_dates_and_ignore_drafts_and_flags():
    t, notes = local_parking_minimums("VT", as_of=AS_OF)
    by = t.set_index("geoid")
    # every verified, in-force town with a verified, unflagged parking fact
    assert set(by.index) == {
        BARRE,
        BURLINGTON,
        "5000714875",
        "5002346000",
        "5000304825",
        "5000745250",
        "5000766175",
        "5000785150",
    }  # Barre, Burlington, Colchester, Montpelier, Bennington, Milton, S. Burlington, Winooski
    assert by.loc[BARRE, "min_small"] == 1.0 and by.loc[BARRE, "min_apartment"] == 1.0
    assert by.loc[BURLINGTON, "min_small"] == 0.0  # a zero minimum is a number, not a blank
    text = " ".join(notes)
    assert "Essex" in text and "flagged" in text  # flagged fact keeps the default
    assert "Rutland (city) (parking fact is draft)" in text  # drafts never feed
    wy, wnotes = local_parking_minimums("WY", as_of=AS_OF)
    row = wy.set_index("geoid").loc["5645050"]
    assert row["min_small"] == 1.0 and pd.isna(row["min_apartment"])  # apartments: default
    assert "superseded" in " ".join(wnotes)  # Teton County's former text never feeds
    assert load_local_settings()["parking"]["skip_flagged"] is True
    # before the check (2026-11-26) nothing is known: no place counts in either state
    old, onotes = local_parking_minimums("VT", as_of=OLD)
    assert old.empty and "Burlington (city) (checked on 2026-11-26" in " ".join(onotes)
    wy0, wnotes0 = local_parking_minimums("WY", as_of=OLD)
    assert wy0.empty and "Laramie (city) (checked on 2026-11-26" in " ".join(wnotes0)


LATER = "2026-12-15"  # after the Ohio, Maine and North Carolina check (2026-12-06)


def test_ohio_maine_north_carolina_minimums_count_only_once_checked():
    """Only verified, unflagged facts with a number feed, and only from their check date."""
    for st in ("OH", "ME", "NC"):
        early, notes = local_parking_minimums(st, as_of="2026-12-05")
        assert early.empty and "after the run's as-of date" in " ".join(notes)
    oh, notes = local_parking_minimums("OH", as_of=LATER)
    assert len(oh) == 6 and set(oh["geoid"].str.len()) == {7}  # Census places
    text = " ".join(notes)
    assert "Piqua (city) (no number in the parking fact)" in text  # demand-based, no minimum
    assert "Dayton (city) (draft reading)" in text  # drafts never feed
    berea = oh.set_index("name").loc["Berea (city)"]
    assert berea["min_apartment"] == 1.0  # a range: the smallest stated minimum first
    me, notes = local_parking_minimums("ME", as_of=LATER)
    assert list(me["name"]) == ["Lewiston (city)"]  # the other verified towns are flagged
    assert " ".join(notes).count("parking fact flagged") == 4
    nc, notes = local_parking_minimums("NC", as_of=LATER)
    assert set(nc["geoid"]) == {"37019", "37129"}  # Brunswick, New Hanover: county rules
    assert set(nc["county"]) == {"37019", "37129"}
    assert "Jacksonville (city) (no number in the parking fact)" in " ".join(notes)


def test_county_reading_covers_only_the_unincorporated_area():
    from visionhousing.law.places import place_pieces, readings_on_places

    tp = pd.DataFrame(
        {
            "tract": ["37129000100"] * 3 + ["37129000200"],
            "county": ["37129"] * 4,
            "place": ["74440", "12345", "99999", "99999"],  # a town, a CDP, outside places
            "housing_units_2020": [600, 300, 100, 400],
        }
    )
    pieces = place_pieces(tp, incorporated=["74440"])
    by = pieces.set_index(["tract", "cousub"])["housing_units_2020"]
    assert by[("37129000100", "99999")] == 400  # the CDP counts with the rest of the county
    assert by[("37129000100", "74440")] == 600
    assert pieces.groupby("tract")["housing_units_2020"].sum().tolist() == [1000, 400]
    assert set(place_pieces(tp)["cousub"]) == {"74440", "12345", "99999"}  # default: unchanged
    rows = pd.DataFrame(
        {"geoid": ["37129", "3774440", "37999"], "county": ["37129", "37744", "37999"],
         "name": ["County", "Town", "Nowhere"]}
    )  # fmt: skip
    out = readings_on_places(rows, tp).set_index("name")
    assert out.loc["County", "geoid"] == "3712999999" and out.loc["County", "county"] == "37129"
    assert out.loc["Town", "geoid"] == "3712974440"
    assert "Nowhere" not in out.index  # a county with no piece cannot be placed


def _tl_with_county_reading(ctx, monkeypatch, level=3.0, places=True):
    """Testland with one verified county reading (5-digit geoid) and its place pieces."""
    c = replace(ctx, local_law=None)
    tracts = c.tracts.assign(geoid=c.tracts["geoid"].astype(str))
    county = str(tracts["county"].iloc[0])
    mine = tracts[tracts["county"].astype(str) == county]["geoid"]
    tp = pd.DataFrame(
        {"tract": list(mine) * 2, "county": county,
         "place": ["00001"] * len(mine) + ["99999"] * len(mine),
         "housing_units_2020": [3] * len(mine) + [1] * len(mine)}
    )  # fmt: skip  # every tract: 3/4 in a town, 1/4 unincorporated
    c.derived[("parking_law_table", "tract_places")] = tp
    if places:
        c.derived[("parking_law_table", "places_2020")] = pd.DataFrame(
            {"place": ["00001"], "place_type": ["incorporated"], "counties": [county]}
        )
    doc = {
        "doc_id": "tl_county", "state": "TL", "title": "Test County code", "publisher": "County",
        "url": "https://testcounty.example/code.pdf", "retrieved_on": "2026-11-01",
        "sha256": "0" * 64, "kind": "bylaw", "version_state": "final",
        "effective_date": "2026-01-01",
    }  # fmt: skip
    fact = {
        "topic": "parking", "value": f"{level} per unit", "review": "verified",
        "evidence": [{"doc_id": "tl_county", "locator": "Sec. 1", "quote": "spaces per unit"}],
        "numbers": {"residential_min_per_unit": level},
    }  # fmt: skip
    place = {
        "place_id": "tl_county", "state": "TL", "name": "Test County (unincorporated)",
        "geoid": county, "status": "verified", "reviewed_on": "2026-11-01",
        "effective_date": "2026-01-01", "facts": [fact],
    }  # fmt: skip
    readings = LocalReadings(documents=(doc,), places=(place,))
    import visionhousing.law.local_readings as lr

    monkeypatch.setattr(lr, "load_local_readings", lambda *a, **k: readings)
    return c


def test_county_reading_enters_the_mix_on_its_unincorporated_part(tl, monkeypatch):
    c = _tl_with_county_reading(tl, monkeypatch)
    a = _parking(c)
    b = _parking(c, minimums="local_readings", readings_state="TL")
    share = b.result.records["parking_verified_share"]
    assert 0 < share.p50 < 1
    assert b.added.p50 > a.added.p50  # 3.0 spaces is above the default minimum
    assert "census_place_codes_2020" in share.source_ids
    assert any("outside every incorporated place" in n for n in b.result.notes)
    # a quarter of the county's homes: the county reading never reaches the town's part
    whole = _tl_with_county_reading(tl, monkeypatch, places=True)
    whole.derived[("parking_law_table", "tract_places")] = whole.derived[
        ("parking_law_table", "tract_places")
    ].assign(place="99999")
    w = _parking(whole, minimums="local_readings", readings_state="TL")
    np.testing.assert_allclose(
        share.p50, w.result.records["parking_verified_share"].p50 / 4, rtol=1e-9
    )
    # no places_2020: towns cannot be told apart, so every home keeps the default
    bare = _tl_with_county_reading(tl, monkeypatch, places=False)
    d = _parking(bare, minimums="local_readings", readings_state="TL")
    np.testing.assert_allclose(d.result.added, _parking(bare).result.added, rtol=1e-12, atol=1e-9)
    assert any("no places_2020 table" in n for n in d.result.notes)


def test_parking_old_rule_reproduces_the_earlier_runs(old_rule):
    t, notes = local_parking_minimums("VT", as_of=OLD)
    assert set(t["geoid"]) == {BARRE, "5000714875", "5002346000"}  # Barre, Colchester, Montpelier
    assert "Burlington (city) (in force from 2026-11-26" in " ".join(notes)  # review-date rule
    wy, wnotes = local_parking_minimums("WY", as_of=OLD)
    assert wy.empty and "Laramie (city) (in force from 2026-11-26" in " ".join(wnotes)


def test_the_state_floor_honours_the_as_of_date(monkeypatch):
    """The floor reads only the statewide records verified by the as-of date (knowledge date)."""
    from visionhousing.law.inforce import knowledge_date

    assert str(knowledge_date(AS_OF)) == AS_OF
    assert knowledge_date(AS_OF, tests="in_force") is None
    seen: list = []
    import visionhousing.law.rights as rights

    real = rights.middle_floor_schedule

    def spy(*a, **k):
        seen.append(k.get("as_of"))
        return real(*a, **k)

    monkeypatch.setattr(rights, "middle_floor_schedule", spy)
    led = load_ledger()
    now, _ = middle_floor_for(_vt_state(), led, as_of=AS_OF)
    assert [str(x) for x in seen] == [AS_OF]
    # Act 181's 2028 version was verified on 2026-11-25: a run frozen before it cannot see it
    early, _ = middle_floor_for(_vt_state(), led, as_of="2026-11-24")
    assert early is not None and now is not None
    assert early.schedule.versions != now.schedule.versions
    monkeypatch.setattr("visionhousing.law.inforce.as_of_tests", lambda *a, **k: "in_force")
    old, _ = middle_floor_for(_vt_state(), led, as_of="2026-11-24")
    assert seen[-1] is None and old.schedule.versions == now.schedule.versions


@pytest.fixture(scope="module")
def tl():
    return load_context("TL")


def _tl_with_readings(ctx, monkeypatch, level=3.0):
    """Testland with one verified 'TL' town reading in force, on every tract of one county."""
    c = replace(ctx, local_law=None)
    tracts = c.tracts.assign(geoid=c.tracts["geoid"].astype(str))
    county = str(tracts["county"].iloc[0])
    tm = pd.DataFrame(
        {"tract": tracts["geoid"], "county": tracts["county"].astype(str), "cousub": "00001",
         "housing_units_2020": 1}
    )  # fmt: skip
    c.derived[("parking_law_table", "tract_municipalities")] = tm
    doc = {
        "doc_id": "tl_bylaw", "state": "TL", "title": "Testtown bylaw", "publisher": "Testtown",
        "url": "https://testtown.example/bylaw.pdf", "retrieved_on": "2026-11-01",
        "sha256": "0" * 64, "kind": "bylaw", "version_state": "final",
        "effective_date": "2026-01-01",
    }  # fmt: skip
    fact = {
        "topic": "parking", "value": f"{level} per unit", "review": "verified",
        "evidence": [{"doc_id": "tl_bylaw", "locator": "Sec. 1", "quote": "spaces per unit"}],
        "numbers": {"residential_min_per_unit": level},
    }  # fmt: skip
    place = {
        "place_id": "tl_testtown", "state": "TL", "name": "Testtown", "geoid": f"{county}00001",
        "status": "verified", "reviewed_on": "2026-11-01", "effective_date": "2026-01-01",
        "facts": [fact],
    }  # fmt: skip
    readings = LocalReadings(documents=(doc,), places=(place,))
    import visionhousing.law.local_readings as lr

    monkeypatch.setattr(lr, "load_local_readings", lambda *a, **k: readings)
    return c


def _parking(c, **opts):
    return run("TL", {"parking": opts}, draws=300, context=c, use_cache=False).reforms["parking"]


def test_parking_variant_equals_benchmark_in_another_state(tl):
    c = replace(tl, local_law=None)
    a = _parking(c)
    b = _parking(c, variant="vt_parking_town_bylaws")  # a Vermont variant on Testland
    np.testing.assert_allclose(b.result.added, a.result.added, rtol=1e-12, atol=1e-9)
    assert b.result.records["parking_verified_share"].p50 == 0.0


def test_parking_local_readings_enter_the_mix(tl, monkeypatch):
    c = _tl_with_readings(tl, monkeypatch, level=3.0)
    a = _parking(c)
    b = _parking(c, minimums="local_readings", readings_state="TL")
    assert b.result.records["parking_verified_share"].p50 > 0
    assert b.added.p50 > a.added.p50  # 3.0 spaces is above the default minimum
    assert "vt_wy_local_bylaws" in b.result.records["parking_verified_share"].source_ids
    assert any("TL local readings" in n for n in b.result.notes)
    # the same reading before its effective date: nothing counts, equal to the benchmark
    monkeypatch.setattr("visionhousing.law.inforce.run_as_of", lambda *a, **k: pd.Timestamp(
        "2025-12-31").date())  # fmt: skip
    d = _parking(c, minimums="local_readings", readings_state="TL")
    np.testing.assert_allclose(d.result.added, a.result.added, rtol=1e-12, atol=1e-9)
