"""State statute rights in the no-reform case (North Carolina's 2027 ADU and parking laws).

Everything runs on Testland with a fixture rights block that names Testland, so no
real law file is needed: one county plays the coastal area, one place a covered city.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from visionhousing.data.sources import munstats
from visionhousing.engine import state_rights as er
from visionhousing.features import zoning_status as zfx
from visionhousing.law import state_rights as lr
from visionhousing.law.timeline import TimelineRecord
from visionhousing.ledger.loader import ROOT

CODES = (
    "STATEFP|STATE|PLACEFP|PLACENS|PLACENAME|TYPE|CLASSFP|FUNCSTAT|COUNTIES\n"
    "99|TL|10000|01|Bayport city|INCORPORATED PLACE|C1|A|Harbor County\n"
    "99|TL|20000|02|Mapleton city|INCORPORATED PLACE|C1|A|Maple County\n"
    "99|TL|30000|03|Lakeside CDP|CENSUS DESIGNATED PLACE|U1|S|Maple County\n"
    "99|TL|40000|04|Smallton town|INCORPORATED PLACE|C1|A|Maple County\n"
)

RIGHTS = {
    "provisions": {
        "tl_adu_right": {
            "state": "TL",
            "housing_type": "adu",
            "versions": {"tl_adu_effective": {"adu": {"units_by_right_min": 1}}},
        },
        "tl_parking_right": {
            "state": "TL",
            "housing_type": "parking",
            "versions": {"tl_parking_effective": {"parking": {"minimum_spaces_forbidden": True}}},
        },
    },
    "nc_application": {
        "states": ["TL"],
        "coastal_area_counties_as_of_2012_07_01": ["Harbor"],
        "adu": {
            "provision": "tl_adu_right",
            "read_on": "07-01",
            "city_population_rule": {"min": 5000, "count": "census_2020_decennial_default"},
        },
        "parking": {"provision": "tl_parking_right", "read_on": "07-01"},
    },
}


def _record(rid, provision, housing_type, start, verified="2026-11-29"):
    return TimelineRecord(
        record_id=rid,
        provision_id=provision,
        citation="Fixture statute",
        jurisdiction="TL",
        housing_type=housing_type,
        status="legally_effective",
        start=start,
        verified_on=verified,
        sources=("https://example.gov/law",),
    )


RECORDS = [
    _record("tl_adu_effective", "tl_adu_right", "adu", "2027-01-15"),
    _record("tl_parking_effective", "tl_parking_right", "parking", "2027-01-01"),
]


def test_place_codes_are_read_by_header_and_kind():
    t = munstats.parse_place_codes(CODES)
    assert list(t.columns) == ["place", "name", "place_type", "funcstat"]
    assert t.set_index("place")["place_type"].to_dict() == {
        "10000": "incorporated",
        "20000": "incorporated",
        "30000": "cdp",
        "40000": "incorporated",
    }
    with pytest.raises(ValueError, match="unknown place TYPE"):
        munstats.parse_place_codes(CODES.replace("CENSUS DESIGNATED PLACE", "OTHER"))


def _blocks():
    return pd.DataFrame(
        {
            "geoid": [f"9900100010010{i:02d}" for i in range(4)]
            + [f"9900300010010{i:02d}" for i in range(4)],
            "population": [4000, 3000, 10, 5, 6000, 2000, 900, 50],
            "housing_units": [1600, 1200, 4, 2, 2500, 800, 400, 20],
        }
    )


def _block_place():
    places = ["10000", "10000", "99999", "99999", "20000", "30000", "40000", "99999"]
    return pd.DataFrame({"block": _blocks()["geoid"], "place": places})


def test_place_counts_are_sums_of_blocks_with_kind_and_counties():
    t = zfx.places_2020(_blocks(), _block_place(), munstats.parse_place_codes(CODES), "99999")
    row = t.set_index("place")
    assert row.loc["10000", "population_2020"] == 7000
    assert row.loc["10000", "housing_units_2020"] == 2800
    assert row.loc["10000", "counties"] == "99001"
    assert row.loc["30000", "place_type"] == "cdp"
    assert "99999" not in row.index
    codes = munstats.parse_place_codes(CODES)
    with pytest.raises(ValueError, match="place code list"):
        zfx.places_2020(_blocks(), _block_place(), codes[codes["place"] != "20000"], "99999")


def test_covered_cities_are_incorporated_and_over_the_count():
    places = zfx.places_2020(_blocks(), _block_place(), munstats.parse_place_codes(CODES), "99999")
    cov = lr.covered_places(places, {"min": 5000})
    assert list(cov["place"]) == ["10000", "20000"]  # the CDP and the small town are not
    assert list(lr.covered_places(places, {"min": 7000})["place"]) == ["10000"]


def test_coastal_counties_join_by_name_and_refuse_unknown_names():
    counties = pd.DataFrame(
        {"geoid": ["99001", "99003"], "name": ["Harbor County", "Maple County"]}
    )
    assert lr.coastal_counties(RIGHTS["nc_application"], counties) == {"99001": "Harbor"}
    bad = {"coastal_area_counties_as_of_2012_07_01": ["Nowhere"]}
    with pytest.raises(ValueError, match="Nowhere"):
        lr.coastal_counties(bad, counties)


def test_covered_share_counts_homes_in_covered_places_outside_excluded_counties():
    tp = pd.DataFrame(
        {
            "tract": ["A", "A", "B", "B", "C"],
            "county": ["99001", "99001", "99003", "99003", "99003"],
            "place": ["10000", "99999", "20000", "30000", "99999"],
            "housing_units_2020": [300, 100, 50, 50, 0],
        }
    )
    covered = pd.DataFrame({"place": ["10000", "20000"]})
    got = lr.covered_share(["A", "B", "C", "D"], tp, covered, [])
    assert got.tolist() == pytest.approx([0.75, 0.5, 0.0, 0.0])
    coastal = lr.covered_share(["A", "B"], tp, covered, ["99001"])
    assert coastal.tolist() == pytest.approx([0.0, 0.5])


def test_application_and_in_force_by_read_day():
    assert lr.application("PA", RIGHTS) is None
    block = lr.application("tl", RIGHTS)
    assert block["key"] == "nc_application"
    assert lr.application_states(RIGHTS) == ("TL",)
    rid, terms = lr.right_in_force(block["adu"], "TL", 2027, rights=RIGHTS, records=RECORDS)
    assert rid == "tl_adu_effective" and terms["adu"]["units_by_right_min"] == 1
    # not in force on the read day of 2026, nor when the record was verified after the as-of date
    assert lr.right_in_force(block["adu"], "TL", 2026, rights=RIGHTS, records=RECORDS) == ("", None)
    late = [_record("tl_adu_effective", "tl_adu_right", "adu", "2027-01-15", "2026-12-15")]
    assert lr.right_in_force(
        block["adu"], "TL", 2027, rights=RIGHTS, records=late, as_of=date(2026, 11, 30)
    ) == ("", None)


@pytest.fixture()
def tl():
    from visionhousing.engine.context import load_context

    ctx = load_context("TL")
    tracts = ctx.tracts
    # Two covered cities: all of Maple County's first tract and half of one Harbor tract.
    rows = []
    for g, c in zip(tracts["geoid"].astype(str), tracts["county"].astype(str), strict=True):
        hu = 1000
        if c == "99003" and g.endswith("000100"):
            rows.append((g, c, "20000", hu))
        elif c == "99001" and g.endswith("000100"):
            rows += [(g, c, "10000", hu // 2), (g, c, "99999", hu // 2)]
        else:
            rows.append((g, c, "99999", hu))
    tp = pd.DataFrame(rows, columns=["tract", "county", "place", "housing_units_2020"])
    places = pd.DataFrame(
        {
            "place": ["10000", "20000"],
            "name": ["Bayport city", "Mapleton city"],
            "place_type": ["incorporated", "incorporated"],
            "population_2020": [60000, 70000],
        }
    )
    ctx.derived[("state_rights", "tract_places")] = tp
    ctx.derived[("state_rights", "places_2020")] = places
    # Testland is a synthetic context: its pack tables are handed over, never read by path.
    counties = pd.read_csv(ROOT / "tests/fixtures/testland/counties.csv", dtype={"geoid": str})
    ctx.derived[("state_rights", "counties")] = counties
    return ctx


@pytest.fixture()
def fixture_law(monkeypatch):
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(er, "_as_of", lambda: date(2026, 11, 30))


def test_adu_rule_keeps_the_base_outside_covered_cities(tl, fixture_law):
    rule = er.adu_rule(tl, tl.ledger, ("sf_detached", "sf_attached"))
    assert rule is not None and rule.version == "tl_adu_effective"
    assert set(rule.ids) == {er.LEGAL_PARAM, er.REACH_PARAM}
    # Harbor (99001) is the coastal area: its covered city does not count
    county = tl.tracts["county"].astype(str).to_numpy()
    assert rule.covered[county == "99001"].max() == 0.0
    assert rule.covered[county == "99003"].max() == 1.0
    n = len(tl.tracts)
    base = np.full((3, n), 0.2)
    col = {er.LEGAL_PARAM: np.full((3, 1), 0.2), er.REACH_PARAM: np.array([[0.0], [0.5], [1.0]])}
    got = rule.share(col, base=base)
    outside = rule.covered == 0
    assert np.allclose(got[:, outside], 0.2)  # the benchmark's own share
    assert np.allclose(got[0], 0.2)  # reach 0: no change anywhere
    d = rule.detached_share(col)[0]
    inside = ~outside
    assert np.allclose(got[2, inside], 0.2 + rule.covered[inside] * d[inside] * 0.8)
    note = rule.notes[0]
    assert "in 1 city (Mapleton city)" in note
    assert "1 more such city lies wholly in the coastal area" in note  # Bayport is coastal


def test_rights_notes_are_short_cite_the_law_and_say_what_is_counted_nowhere(tl, fixture_law):
    adu = er.adu_rule(tl, tl.ledger, ("sf_detached",)).notes[0]
    counties = sorted(tl.tracts["county"].astype(str).unique())
    park = er.parking_reach(tl, counties, tl.ledger)[1][0]
    for note in (adu, park):
        assert "_effective" not in note  # no internal record id on screen
        assert "Fixture statute" in note  # the law, cited by its own words
        assert "counted in neither the baseline number" in note
        assert "s + c x d x r" not in note  # the formula stays in the trace record
        sentences = [x for x in note.split(". ") if x]
        assert max(len(x.split()) for x in sentences) <= 40, note
    first = er.rights_sentence([adu])
    assert first.startswith("State ADU right in force in the window") and first.endswith(".")
    assert len(first.split()) <= 40 and "1 city" in first
    assert "off-street parking lot" in park and "not tested" in park
    assert "only in the 1 coastal-area county" in park  # never "those counties"
    assert er.rights_sentence(["Some other note."]) is None
    # A citation's short forms do not cut the sentence (Maine's note cites "M.R.S. §").
    me = (
        "State ADU right in force in the window: every Maine municipality must allow an ADU "
        "(30-A M.R.S. § 4364-B, since 2024), so the benchmark counts fewer. The law: c. 655 Pt. A."
    )
    assert er.rights_sentence([me]) == me.split(" The law:")[0]
    assert er.first_sentence("A law: s. 44. The rest.") == "A law: s. 44."


def test_missing_place_tables_stop_a_state_whose_adu_right_is_in_force(tl, fixture_law):
    tl.derived[("state_rights", "tract_places")] = None
    with pytest.raises(er.StateRightsTablesMissingError, match="tract-crosswalks --state TL"):
        er.adu_rule(tl, tl.ledger, ("sf_detached",))
    tl.derived[("state_rights", "places_2020")] = None
    with pytest.raises(er.StateRightsTablesMissingError, match="places_2020, tract_places"):
        er.adu_rule(tl, tl.ledger, ("sf_detached",))


def test_parking_reach_is_zero_where_state_law_bars_minimums(tl, fixture_law):
    counties = sorted(tl.tracts["county"].astype(str).unique())
    reach, notes = er.parking_reach(tl, counties, tl.ledger)
    assert reach.tolist() == [1.0 if c == "99001" else 0.0 for c in counties]
    assert "coastal-area county" in notes[0]


def test_no_rights_block_or_not_in_force_leaves_the_benchmark(tl, monkeypatch):
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: {"provisions": {}})
    assert er.adu_rule(tl, tl.ledger, ("sf_detached",)) is None
    assert er.parking_reach(tl, ["99001"], tl.ledger) == (None, ())
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: [])
    assert er.adu_rule(tl, tl.ledger, ("sf_detached",), as_of=None) is None


def test_runs_count_only_what_goes_beyond_state_law(tl, monkeypatch):
    """Paired draws: ADU and parking with the state rights are at or below the benchmark."""
    from visionhousing.api.decision import decision_view
    from visionhousing.engine.context import load_context
    from visionhousing.engine.core import run

    keys = ["adu", "parking"]
    plain = run("TL", keys, draws=300, context=load_context("TL"), use_cache=False)
    for key in keys:  # no state law: no "state_law" line in the decision view
        bare = load_context("TL")
        one = run("TL", [key], draws=50, context=bare, use_cache=False)
        assert "state_law" not in decision_view(bare, one, [], {})
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(RECORDS))
    monkeypatch.setattr(er, "_as_of", lambda: date(2026, 11, 30))
    with_law = run("TL", keys, draws=300, context=tl, use_cache=False)
    a, b = plain.reforms["adu"].state_draws, with_law.reforms["adu"].state_draws
    assert np.all(b <= a + 1e-9) and np.any(b < a - 1e-9)
    assert "already_legal_share_state_right" in with_law.reforms["adu"].records
    pa, pb = plain.reforms["parking"].state_draws, with_law.reforms["parking"].state_draws
    assert np.all(pb <= pa + 1e-9) and np.any(pb < pa - 1e-9)
    assert any("coastal-area county" in n for n in with_law.reforms["parking"].notes)
    assert np.array_equal(plain.baseline_draws, with_law.baseline_draws)  # baseline unchanged
    # The state-law note comes first, and the decision view repeats its first sentence.
    for key, word in (("adu", "State ADU right"), ("parking", "State parking law")):
        assert with_law.reforms[key].notes[0].startswith(word)
        one = run("TL", [key], draws=50, context=tl, use_cache=False)
        view = decision_view(tl, one, [], {})
        assert view["state_law"] == er.rights_sentence(one.reforms[key].notes)
        assert view["state_law"].startswith(word)


def test_crosswalk_step_builds_place_tables_for_rights_states(monkeypatch):
    from visionhousing.data import pack

    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS)
    assert pack.rights_states() == ("TL",)
    towns, places = pack.crosswalk_states()
    assert "TL" in places and "TL" not in towns
