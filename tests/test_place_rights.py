"""Place-by-place state rights in the no-reform case (Oregon, Washington and Maine paths).

Everything runs on Testland with fixture rights blocks that name Testland, so no real
pack is needed. Places: Bayport city (60,000, Harbor County), Mapleton city (30,000,
Maple County), Smallton town (2,000, Brookside County) and Lakeside (a census-designated
place, Brookside County). County groups: Harbor and Maple due 2026-12-31, Brookside and
Prairie due 2029-12-31. The window is 2027-2031, read on July 1.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from visionhousing.engine import place_rights as ep
from visionhousing.engine.state_rights import StateRightsTablesMissingError, rights_sentence
from visionhousing.law import place_rights as lp
from visionhousing.law import state_rights as lr
from visionhousing.law.timeline import TimelineRecord
from visionhousing.ledger.loader import ROOT

AS_OF = date(2026, 12, 1)

PROVISIONS = {
    "tl_adu": {
        "state": "TL",
        "housing_type": "adu",
        "versions": {"tl_adu_v1": {"adu": {"units_by_right_min": 1}}},
    },
    "tl_mm": {
        "state": "TL",
        "housing_type": "missing_middle",
        "versions": {
            "tl_mm_v1": {
                "missing_middle": {
                    "large": {"units_max_per_lot": 4},
                    "medium": {"units_max_per_lot": 2},
                }
            },
            "tl_mm_v2": {"missing_middle": {"inherits": "tl_mm_v1", "bonus": 6}},
        },
    },
    "tl_park": {
        "state": "TL",
        "housing_type": "parking",
        "versions": {"tl_park_v1": {"parking": {"max_spaces_per_unit": 1}}},
    },
    "tl_tod": {
        "state": "TL",
        "housing_type": "tod",
        "versions": {"tl_tod_v1": {"tod": {"min_far": 3.5}}},
    },
    "tl_me_mm": {
        "state": "TL",
        "housing_type": "missing_middle",
        "versions": {
            "tl_me_v2024": {"missing_middle": {"low": 2, "high": 4}},
            "tl_me_v2027": {"missing_middle": {"low3": 3, "high4": 4}},
        },
    },
}

PLACE_BLOCK = {
    "states": ["TL"],
    "read_on": "07-01",
    "statute_count": "The fixture statute names no count.",
    "county_groups": {
        "g1": {"due": "2026-12-31", "counties": ["Harbor", "Maple"]},
        "g2": {"due": "2029-12-31", "counties": ["Brookside", "Prairie"]},
    },
    "place_groups": {
        "big": {"kind": "incorporated", "at_least": 50000},
        "mid": {"kind": "incorporated", "at_least": 25000, "less_than": 50000},
        "small": {"kind": "incorporated", "more_than": 1000, "less_than": 25000},
        "uninc_big_county": {"kind": "unincorporated", "county_population_at_least": 60000},
    },
    "stand_ins": ["City limits stand in for growth boundaries."],
    "adu": {
        "provision": "tl_adu",
        "areas": [{"groups": ["big", "mid"]}],
        "reach": {"param": "adu.state_right_reach_share"},
        "host_types": ["sf_detached"],
        "note": "State ADU right in force in the window: an ADU is legal in {places} cities.",
    },
    "missing_middle": {
        "provision": "tl_mm",
        "levels": [
            {
                "name": "big",
                "groups": ["big"],
                "units": {"term": "missing_middle.large.units_max_per_lot"},
            },
            {
                "name": "others",
                "groups": ["mid", "small"],
                "start": {"county_group": "due"},
                "units": {"term": "missing_middle.medium.units_max_per_lot"},
            },
        ],
        "note": "State middle-housing right: up to {top} homes in {places} cities.",
    },
    "parking": {
        "provision": "tl_park",
        "areas": [
            {"groups": ["big"], "start": "2027-01-27"},
            {"groups": ["mid"], "start": "2028-07-27"},
            {"groups": ["uninc_big_county"]},
        ],
        "delivered": {"param": "parking.wa_state_law_delivered_share"},
        "note": "State parking law in force in the window: caps in {places} cities.",
    },
    "tod": {
        "provision": "tl_tod",
        "areas": [{"groups": ["big", "mid"], "start": {"county_group": "due"}}],
        "delivered": {"param": "tod.wa_station_area_land_share"},
        "note": "State station-area rule in {places} cities.",
    },
}

ME_BLOCK = {
    "states": ["TL"],
    "read_on": "07-01",
    "growth_area_stand_in": {
        "urban_area_types": ["urban", "suburban"],
        "in_urban": "missing_middle.me_growth_share_census_urban",
        "in_rural": "missing_middle.me_growth_share_rural",
    },
    "place_groups": {},
    "stand_ins": ["Growth areas are not mapped."],
    "adu": {
        "provision": "tl_adu",
        "areas": [{"groups": ["statewide"]}],
        "reach": {"param": "adu.me_cap_below_benchmark_share", "use": "one_minus"},
        "host_types": ["sf_detached", "sf_attached"],
        "note": "State ADU right in force in the window: every town allows an ADU.",
    },
    "missing_middle": {
        "provision": "tl_me_mm",
        "service_units": {
            "tl_me_v2024": {"served": "missing_middle.high", "unserved": "missing_middle.low"},
            "tl_me_v2027": {"served": "missing_middle.high4", "unserved": "missing_middle.low3"},
        },
        "history": {"version": "tl_me_v2024", "since": "2024-07-01"},
        "note": "State floor: {low} homes, {high} in a growth area.",
    },
    "parking": {
        "provision": "tl_park",
        "areas": [{"groups": ["growth_area_stand_in"]}],
        "delivered": {"param": "parking.me_state_law_delivered_share"},
        "note": "State parking law in force in the window: one space per home in growth areas.",
    },
}

RIGHTS = {
    "provisions": PROVISIONS,
    "freeze_comparison": {"freeze_on": "2026-11-25"},
    "wa_application": PLACE_BLOCK,
}
RIGHTS_ME = {
    "provisions": PROVISIONS,
    "freeze_comparison": {"freeze_on": "2026-11-25"},
    "me_application": ME_BLOCK,
}


def _record(rid, provision, housing_type, start, end=None, verified="2026-12-01"):
    return TimelineRecord(
        record_id=rid,
        provision_id=provision,
        citation=f"Fixture statute {rid[-2:]}",
        jurisdiction="TL",
        housing_type=housing_type,
        status="legally_effective",
        start=start,
        end=end,
        verified_on=verified,
        end_verified_on=verified if end else None,
        sources=("https://example.gov/law",),
        source_id="fixture_law",
    )


RECORDS = [
    _record("tl_adu_v1", "tl_adu", "adu", "2020-01-01"),
    _record("tl_mm_v1", "tl_mm", "missing_middle", "2022-06-30", "2027-01-01"),
    _record("tl_mm_v2", "tl_mm", "missing_middle", "2027-01-01"),
    _record("tl_park_v1", "tl_park", "parking", "2023-01-01"),
    _record("tl_tod_v1", "tl_tod", "tod", "2024-12-31"),
    _record("tl_me_v2024", "tl_me_mm", "missing_middle", "2024-07-01", "2027-07-01"),
    _record("tl_me_v2027", "tl_me_mm", "missing_middle", "2027-07-01"),
]


@pytest.fixture()
def tl():
    from visionhousing.engine.context import load_context

    ctx = load_context("TL")
    rows = []
    for g, c in zip(ctx.tracts["geoid"].astype(str), ctx.tracts["county"].astype(str), strict=True):
        first = g.endswith("000100")
        if c == "99001" and first:
            rows += [(g, c, "10000", 500), (g, c, "99999", 500)]
        elif c == "99003" and first:
            rows.append((g, c, "20000", 1000))
        elif c == "99005" and first:
            rows += [(g, c, "40000", 400), (g, c, "30000", 600)]
        else:
            rows.append((g, c, "99999", 1000))
    ctx.derived[("state_rights", "tract_places")] = pd.DataFrame(
        rows, columns=["tract", "county", "place", "housing_units_2020"]
    )
    ctx.derived[("state_rights", "places_2020")] = pd.DataFrame(
        {
            "place": ["10000", "20000", "30000", "40000"],
            "name": ["Bayport city", "Mapleton city", "Lakeside CDP", "Smallton town"],
            "place_type": ["incorporated", "incorporated", "cdp", "incorporated"],
            "population_2020": [60000, 30000, 5000, 2000],
        }
    )
    counties = pd.read_csv(ROOT / "tests/fixtures/testland/counties.csv", dtype={"geoid": str})
    ctx.derived[("state_rights", "counties")] = counties
    return ctx


@pytest.fixture()
def law(monkeypatch):
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: RIGHTS)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(ep, "_as_of", lambda a: AS_OF if a == "run" else a)


@pytest.fixture()
def me_law(monkeypatch):
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: RIGHTS_ME)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(ep, "_as_of", lambda a: AS_OF if a == "run" else a)


def _county(tl):
    return tl.tracts["county"].astype(str).to_numpy()


def _first(tl):
    return tl.tracts["geoid"].astype(str).str.endswith("000100").to_numpy()


# ---------------------------------------------------------------- law side


def test_terms_follow_inherits_and_unknown_paths_stop():
    assert lp.term(RIGHTS, "tl_mm", "tl_mm_v2", "missing_middle.large.units_max_per_lot") == 4
    assert lp.term(RIGHTS, "tl_mm", "tl_mm_v2", "missing_middle.bonus") == 6
    with pytest.raises(KeyError, match="no term"):
        lp.term(RIGHTS, "tl_mm", "tl_mm_v2", "missing_middle.huge.units")


def test_place_groups_test_the_2020_counts_and_refuse_unknowns(tl):
    rows = ep._rows(tl)
    by = rows.set_index("place")
    assert bool(by.loc["10000", "incorporated"]) and not bool(by.loc["30000", "incorporated"])
    groups = PLACE_BLOCK["place_groups"]
    big = lp.group_mask(rows, "big", groups["big"])
    assert set(rows.loc[big, "place"]) == {"10000"}
    small = lp.group_mask(rows, "small", groups["small"])
    assert set(rows.loc[small, "place"]) == {"40000"}  # the CDP is not a city
    uninc = lp.group_mask(rows, "u", groups["uninc_big_county"])
    assert set(rows.loc[uninc, "county"]) == {"99001"}  # Harbor 62,970 >= 60,000
    with pytest.raises(ValueError, match="Nowhere"):
        lp.group_mask(rows, "x", {"kind": "incorporated", "in_counties": ["Nowhere"]})
    with pytest.raises(ValueError, match="unknown keys"):
        lp.group_mask(rows, "x", {"kind": "incorporated", "population_over": 5})


def test_county_group_start_dates_switch_areas_on_inside_the_window(tl):
    rows = ep._rows(tl)
    days = lp.read_dates(PLACE_BLOCK, range(2027, 2032))
    part = {"areas": [{"groups": ["small"], "start": {"county_group": "due"}}]}
    (mask,) = lp.area_masks(PLACE_BLOCK, part, rows, days)
    smallton = (rows["place"] == "40000").to_numpy()
    assert mask[:, smallton].ravel().tolist() == [False, False, False, True, True]  # 2030, 2031
    bad = dict(PLACE_BLOCK, county_groups={"g1": {"due": "2026-12-31", "counties": ["Harbor"]}})
    with pytest.raises(ValueError, match="in no county group"):
        lp.area_masks(bad, part, rows, days)


def test_a_right_counts_only_when_its_record_is_known_by_the_as_of_date(tl, law):
    ids, terms = lp.part_years(PLACE_BLOCK, PLACE_BLOCK["adu"], "TL", [2027], as_of=AS_OF)
    assert ids == ("tl_adu_v1",) and terms[0]["adu"]["units_by_right_min"] == 1
    assert lp.part_years(PLACE_BLOCK, PLACE_BLOCK["adu"], "TL", [2027], as_of=date(2026, 11, 30))[
        0
    ] == ("",)
    assert ep.coverage(tl, "adu", tl.ledger, as_of=date(2026, 11, 30)) is None
    assert ep.adu_rule(tl, tl.ledger, ("sf_detached",), as_of=date(2026, 11, 30)) is None


def test_the_states_of_this_module_get_place_tables_from_the_crosswalk_step():
    assert lp.application_states(RIGHTS) == ("TL",)
    nc_and_place = {**RIGHTS, "nc_application": {"states": ["NC"]}}
    assert lr.application_states(nc_and_place) == ("NC", "TL")
    assert lp.application("PA", RIGHTS) is None
    assert lp.application("tl", RIGHTS)["key"] == "wa_application"


# ---------------------------------------------------------------- ADU


def test_adu_rule_raises_the_legal_share_only_in_reached_places(tl, law):
    rule = ep.adu_rule(tl, tl.ledger, ("sf_detached", "sf_attached"))
    assert rule is not None and rule.version == "tl_adu_v1"
    county, first = _county(tl), _first(tl)
    got = dict(zip(zip(county, first, strict=True), rule.covered, strict=True))
    assert got[("99001", True)] == pytest.approx(0.5)  # half of the tract in Bayport
    assert got[("99003", True)] == pytest.approx(1.0)  # Mapleton
    assert got[("99005", True)] == 0.0  # Smallton is under 25,000
    assert rule.covered[~first].max() == 0.0
    n = len(tl.tracts)
    col = {
        ep.LEGAL_PARAM: np.full((2, 1), 0.2),
        "adu.state_right_reach_share": np.array([[0.0], [1.0]]),
    }
    share = rule.share(col, base=np.full((2, n), 0.2))
    assert np.allclose(share[0], 0.2)  # reach 0: the benchmark's own share
    d = rule.host_share(col)[0]  # no two-to-four lots in scope: one row for every draw
    assert np.allclose(share[1], 0.2 + rule.covered * d * 0.8)
    note = rule.notes[0]
    assert note.startswith("State ADU right in force in the window: an ADU is legal in 2 cities.")
    assert "Fixture statute" in note and "Bayport city, Mapleton city" in note
    assert "City limits stand in" in note and "not counted again" in note
    assert (
        rights_sentence([note])
        == "State ADU right in force in the window: an ADU is legal in 2 cities."
    )


def test_maine_adu_reaches_every_tract_and_uses_one_minus_the_cap_share(tl, me_law):
    rule = ep.adu_rule(tl, tl.ledger, ("sf_detached", "sf_attached"))
    assert np.allclose(rule.covered, 1.0) and rule.one_minus
    col = {
        ep.LEGAL_PARAM: np.full((1, 1), 0.2),
        "adu.me_cap_below_benchmark_share": np.full((1, 1), 0.25),
    }
    share = rule.share(col)
    assert np.allclose(share, 0.2 + 1.0 * 1.0 * 0.75 * 0.8)  # both host types named: d = 1
    with pytest.raises(StateRightsTablesMissingError):
        tl.derived[("state_rights", "tract_places")] = None
        tl.derived.pop(("place_rights", "rows"), None)
        ep.coverage(tl, "adu", tl.ledger, rights=RIGHTS, as_of=AS_OF)
    assert ep.adu_rule(tl, tl.ledger, ("sf_detached",)) is not None  # statewide: no tables needed


# ---------------------------------------------------------------- parking and TOD


def test_parking_factor_follows_city_size_dates_and_county_rules(tl, law):
    counties = sorted(set(_county(tl)))
    factor, notes = ep.parking_reach(tl, counties, tl.ledger)
    q = tl.ledger["parking.wa_state_law_delivered_share"].central
    got = dict(zip(counties, factor, strict=True))
    assert got["99001"] == pytest.approx(1 - q)  # Bayport from 2027 + all unincorporated Harbor
    tracts = tl.tracts
    maple = tracts[tracts["county"].astype(str) == "99003"]
    first_share = float(maple["housing_units"].iloc[0]) / float(maple["housing_units"].sum())
    assert got["99003"] == pytest.approx(1 - q * first_share * 3 / 5)  # Mapleton 2029-2031
    assert got["99005"] == got["99007"] == 1.0
    assert notes[0].startswith("State parking law in force in the window")
    assert "a fixed team judgement" in notes[0]


def test_tod_land_factor_is_drawn_and_waits_for_the_county_group(tl, law):
    factor, info, notes = ep.tod_land(tl, tl.ledger, 200, 0)
    assert factor.shape == (200, len(tl.tracts))
    county, first = _county(tl), _first(tl)
    c = info["c"]
    assert c[(county == "99001") & first][0] == pytest.approx(0.5)
    assert c[(county == "99003") & first][0] == pytest.approx(1.0)
    assert np.allclose(factor[:, c == 0], 1.0)
    q = info["q"]
    assert np.allclose(factor[:, (county == "99003") & first][:, 0], 1 - q)
    assert q.min() < q.max()  # drawn, not fixed
    assert "state_law_land_share" in notes[0]


# ---------------------------------------------------------------- missing middle


def test_place_floor_levels_by_place_and_year(tl, law):
    floor, notes = ep.middle_floor(tl, tl.ledger, "mix")
    assert floor is not None and floor.schedule.service_params == {}
    by_name = {lv.name.split(":")[0]: lv for lv in floor.local}
    big = by_name["4 homes from 2027"]
    assert big.current == (4, 4, 4, 4, 4) and big.frozen == 4  # Bayport, no start date
    mid = by_name["2 homes from 2027"]
    assert mid.current == (2, 2, 2, 2, 2) and mid.frozen == 1  # Maple's group due 2026-12-31
    late = by_name["2 homes from 2030"]
    assert late.current == (1, 1, 1, 2, 2)  # Smallton: Brookside's group due 2029-12-31
    total = sum(lv.share for lv in floor.local)
    assert total.max() <= 1.0 + 1e-12
    assert "up to 4 homes in 3 cities" in notes[0]
    words = floor.word("local_name", state="TL", names="x")
    assert "state law sets the homes" in words and "bylaw" not in words
    assert ep.middle_floor(tl, tl.ledger, "prototypes")[0] is None


def test_maine_floor_reads_both_texts_on_their_dates(tl, me_law):
    floor, notes = ep.middle_floor(tl, tl.ledger, "mix")
    s = floor.schedule
    assert s.current["served"] == (4, 4, 4, 4, 4)
    assert s.current["unserved"] == (3, 3, 3, 3, 3)  # 2027 text from 2027-07-01 (read on 07-01)
    assert s.frozen["unserved"] == (2,) * 5 and s.history == {
        "served": 4,
        "unserved": 2,
        "unknown": 2,
    }
    assert s.comparator("unserved") == (3, 3, 3, 3, 3)
    assert set(s.service_params.values()) == {
        "missing_middle.me_growth_share_census_urban",
        "missing_middle.me_growth_share_rural",
    }
    urban = (tl.tracts["area_type"].astype(str) != "rural").to_numpy(float)
    assert np.array_equal(floor.sewer_share, urban)
    assert "3 homes, 4 in a growth area" in notes[0]


def test_no_block_or_no_record_leaves_every_benchmark_as_it_was(tl, monkeypatch):
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: {"provisions": PROVISIONS})
    assert ep.adu_rule(tl, tl.ledger, ("sf_detached",)) is None
    assert ep.parking_reach(tl, ["99001"], tl.ledger) == (None, ())
    assert ep.middle_floor(tl, tl.ledger)[0] is None
    assert ep.tod_land(tl, tl.ledger, 10, 0)[0] is None
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: RIGHTS)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: [])
    assert ep.coverage(tl, "parking", tl.ledger, as_of=AS_OF) is None


# ---------------------------------------------------------------- whole runs


def _runs(tl, keys, monkeypatch, rights):
    from visionhousing.engine.context import load_context
    from visionhousing.engine.core import run

    plain = run("TL", keys, draws=300, context=load_context("TL"), use_cache=False)
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: rights)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(ep, "_as_of", lambda a: AS_OF if a == "run" else a)
    with_law = run("TL", keys, draws=300, context=tl, use_cache=False)
    return plain, with_law


def test_runs_count_only_what_goes_beyond_state_law(tl, monkeypatch):
    keys = ["adu", "missing_middle", "parking", "tod"]
    plain, with_law = _runs(tl, keys, monkeypatch, RIGHTS)
    assert np.array_equal(plain.baseline_draws, with_law.baseline_draws)
    for key in keys:
        a, b = plain.reforms[key].state_draws, with_law.reforms[key].state_draws
        assert np.all(b <= a + 1e-9), key
    for key in ("adu", "parking"):
        a, b = plain.reforms[key].state_draws, with_law.reforms[key].state_draws
        assert np.any(b < a - 1e-9), key
    assert "already_legal_share_state_right" in with_law.reforms["adu"].records
    assert with_law.reforms["adu"].notes[0].startswith("State ADU right in force")
    assert with_law.reforms["parking"].notes[0].startswith("State parking law in force")
    if "state_law_land_share" in with_law.reforms["tod"].records:
        assert with_law.reforms["tod"].notes[0].startswith("State station-area rule")


def test_maine_runs_lower_adu_and_parking_and_keep_the_baseline(tl, monkeypatch):
    plain, with_law = _runs(tl, ["adu", "parking", "missing_middle"], monkeypatch, RIGHTS_ME)
    assert np.array_equal(plain.baseline_draws, with_law.baseline_draws)
    for key in ("adu", "parking", "missing_middle"):
        a, b = plain.reforms[key].state_draws, with_law.reforms[key].state_draws
        assert np.all(b <= a + 1e-9), key
    a, b = plain.reforms["adu"].state_draws, with_law.reforms["adu"].state_draws
    assert np.any(b < a - 1e-9)
