"""State law of Michigan, North Carolina and Ohio, and the guard that it leaves other states alone.

What is checked (no network; the state files and the shipped timeline only):

- Michigan and Ohio have no state law in force on the five benchmark reforms: their
  state files list provisions but no dated record, so the State law card says
  "No state reform law found", and pending bills stay out of the records.
- North Carolina's two 2026 session laws are dated records: Session Law 2026-39 bans
  parking minimums from 2027-01-01 and Session Law 2026-59 gives an ADU right from
  2027-01-15 (enacted, not in force, on the as-of date 2026-11-30). The home-on-
  commercial-land section is in force since 2026-08-11.
- Every statutory_rights version of North Carolina is keyed by a dated record of the
  same provision, and its operative numbers are the statute's.
- Every row added for the three states is filed under its own state, and every reader
  of these files gives the same answer for Pennsylvania, Vermont, Massachusetts,
  Wyoming and Testland with or without those rows.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import pytest
import yaml

from visionhousing.data.registry import load_registry
from visionhousing.data.sources import transit as tr
from visionhousing.law import rights as law_rights
from visionhousing.law import states
from visionhousing.law import tables as law_tables
from visionhousing.law import timeline as tl
from visionhousing.profile.context import load_profile_context
from visionhousing.profile.registry import build_section

ROOT = Path(__file__).resolve().parents[1]
NEW = {"MI": "26", "NC": "37", "OH": "39"}
OLD = {"PA": "42", "VT": "50", "MA": "25", "WY": "56", "TL": "99"}
REFORMS = {"adu", "missing_middle", "tod", "parking", "fees", "multifamily"}
REGISTRY_IDS = {"mi_statutes", "nc_session_laws", "nc_general_statutes", "oh_general_assembly"}


def _write(folder: Path, name: str, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(folder / f"{name}.csv", index=False)


def _section(tmp_path: Path, state: str, county: str):
    f = tmp_path / state
    f.mkdir()
    _write(f, "counties", [{"geoid": county, "name": "A county"}])
    _write(f, "tracts", [{"geoid": f"{county}000100", "county": county}])
    ctx = load_profile_context(state, folder=f)
    return build_section("state_law", ctx, county)


def _file(state: str) -> dict:
    data = states.load_state_file(state)
    assert data is not None, state
    return data


# ---------------------------------------------------------------- the three state files


@pytest.mark.parametrize("state", sorted(NEW))
def test_each_new_state_file_is_complete_and_cites_registered_sources(state):
    data = _file(state)
    assert data["state"] == state and data["version"] == 1
    registry = load_registry()
    assert set(registry) >= REGISTRY_IDS
    provisions = data["provisions"]
    ids = [p["provision_id"] for p in provisions]
    assert len(ids) == len(set(ids)) and all(i.startswith(f"{state.lower()}_") for i in ids)
    for p in provisions:
        assert p["reform"] in REFORMS, p["provision_id"]
        assert p["source_id"] in registry, p["provision_id"]
        assert str(p["checked_on"]) == "2026-11-29", p["provision_id"]
        assert p["summary_own_words"].strip() and p["benchmark_gap"].strip()
        assert p["url"].startswith("https://")
    fetched = [d["source_id"] for d in data["documents"] if d.get("access") == "fetched"]
    assert any(s in registry for s in fetched)
    # no document is read from the Ohio code site (robots.txt disallows every agent)
    for d in data["documents"]:
        host = urlsplit(d["url"]).hostname or ""
        if host == "codes.ohio.gov" or host.endswith(".codes.ohio.gov"):
            assert d["access"] == "link_only", d["doc_id"]


@pytest.mark.parametrize("state", ["MI", "OH"])
def test_michigan_and_ohio_have_no_dated_record_and_their_bills_stay_out(state):
    data = _file(state)
    assert data["records"] == []
    assert states.state_records(state, NEW[state]) == []
    bills = data["bills_not_enacted"]
    assert bills and {b["status"] for b in bills} <= {"pending", "lapsed"}
    # bills never become records anywhere: not in the shipped timeline either
    assert not [r for r in tl.load_timeline() if r.jurisdiction in (state, NEW[state])]
    for item in data["non_benchmark_enacted"]:
        assert item["benchmark_bearing"].strip(), item["provision_id"]


@pytest.mark.parametrize(
    ("state", "county", "provisions"), [("MI", "26163", 8), ("OH", "39049", 7)]
)
def test_michigan_and_ohio_say_no_state_reform_law_found(tmp_path, state, county, provisions):
    s = _section(tmp_path, state, county)
    none = s.fact("state_law.no_reform_law")
    assert none.text == "No state reform law found (checked 2026-11-29)"
    assert s.summary == "No state reform law found (checked 2026-11-29)."
    law = [f for f in s.facts if f.id.startswith(f"state_law.law_{state.lower()}_")]
    assert len(law) == provisions
    registry = load_registry()
    assert all(f.source in registry for f in s.facts)
    ids = {f.id for f in s.facts}
    assert "state_law.already_legal_adu" not in ids


# ---------------------------------------------------------------- North Carolina records


@pytest.fixture(scope="module")
def nc_records():
    return states.state_records("NC", NEW["NC"])


def test_nc_records_are_in_the_timeline_once_and_not_in_the_state_file(nc_records):
    assert _file("NC")["records"] == []
    ids = [r.record_id for r in nc_records]
    assert sorted(ids) == sorted(
        [
            "nc_sl2026_39_parking_enacted",
            "nc_sl2026_39_parking_effective",
            "nc_sl2026_59_adu_enacted",
            "nc_sl2026_59_adu_effective",
            "nc_sl2026_59_commercial_effective",
        ]
    )
    for r in nc_records:
        assert r.review == "verified" and r.verified_on == date(2026, 11, 29)
        assert r.version_state == "final" and r.sources and r.source_id == "nc_session_laws"
        assert r.jurisdiction == "NC"


@pytest.mark.parametrize(
    ("htype", "on", "status", "in_force"),
    [
        ("parking", date(2026, 11, 30), "enacted", False),
        ("parking", date(2026, 12, 31), "enacted", False),
        ("parking", date(2027, 1, 1), "legally_effective", True),
        ("parking", date(2031, 12, 31), "legally_effective", True),
        ("adu", date(2026, 11, 30), "enacted", False),
        ("adu", date(2027, 1, 14), "enacted", False),
        ("adu", date(2027, 1, 15), "legally_effective", True),
        ("multifamily", date(2026, 8, 10), "unknown", None),
        ("multifamily", date(2026, 11, 30), "legally_effective", True),
    ],
)
def test_nc_session_laws_switch_on_at_their_own_dates(nc_records, htype, on, status, in_force):
    e = tl.eligibility_status(nc_records, state="NC", housing_type=htype, on=on)
    assert (e.status, e.in_force) == (status, in_force), (htype, on, e)


def test_nc_records_are_invisible_to_a_run_made_before_they_were_verified(nc_records):
    e = tl.eligibility_status(
        nc_records,
        state="NC",
        housing_type="parking",
        on=date(2027, 6, 1),
        as_of=date(2026, 11, 28),
    )
    assert e.in_force is None and e.status == "unknown"


def test_nc_card_lists_the_dated_rules_with_the_current_law_note(tmp_path):
    s = _section(tmp_path, "NC", "37119")
    assert "state_law.no_reform_law" not in {f.id for f in s.facts}
    parking = s.fact("state_law.law_nc_160d_702_c2a_parking")
    assert parking.value == "enacted" and "effective 2027-01-01" in parking.text
    assert "enacted change from 2027-01-01 applies with and without the reform" in parking.text
    adu = s.fact("state_law.law_nc_160d_917_adu")
    assert "effective 2027-01-15" in adu.text and adu.source == "nc_session_laws"
    land = s.fact("state_law.law_nc_160d_703_1_commercial")
    assert land.value == "legally_effective"
    assert all(f.source in load_registry() for f in s.facts)


# ---------------------------------------------------------------- North Carolina rights


def test_nc_rights_versions_are_dated_records_of_the_same_provision(nc_records):
    rights = law_rights.load_rights()
    by_id = {r.record_id: r for r in nc_records}
    nc = {pid: spec for pid, spec in rights["provisions"].items() if spec["state"] == "NC"}
    assert set(nc) == {"nc_160d_917_adu", "nc_160d_702_c2a_parking", "nc_160d_703_1_commercial"}
    for pid, spec in nc.items():
        for vid in spec["versions"]:
            rec = by_id[vid]
            assert rec.provision_id == pid and rec.housing_type == spec["housing_type"]
            assert rec.status == "legally_effective"


def test_nc_rights_carry_the_statutes_numbers(nc_records):
    rights = law_rights.load_rights()
    vid, terms = law_rights._version(nc_records, rights, "nc_160d_917_adu", date(2027, 7, 1), None)
    adu = terms["adu"]
    assert vid == "nc_sl2026_59_adu_effective"
    assert adu["size_cap"]["local_max_sqft_floor"] == 800
    assert adu["size_cap"]["local_max_sqft_ceiling"] == 1000
    assert adu["applies_to"]["min_population"] == 50000
    assert adu["parking"]["minimum_forbidden"] is True
    assert (
        law_rights._version(nc_records, rights, "nc_160d_917_adu", date(2027, 1, 14), None)[1]
        is None
    )
    vid, terms = law_rights._version(
        nc_records, rights, "nc_160d_702_c2a_parking", date(2027, 1, 1), None
    )
    assert vid == "nc_sl2026_39_parking_effective"
    assert terms["parking"]["minimum_spaces_forbidden"] is True
    app = rights["nc_application"]
    counties = app["coastal_area_counties_as_of_2012_07_01"]
    assert len(counties) == len(set(counties)) == 20
    assert app["adu"]["provision"] == "nc_160d_917_adu"
    assert app["parking"]["provision"] == "nc_160d_702_c2a_parking"
    assert app["adu"]["city_population_rule"]["min"] == 50000


# ---------------------------------------------------------------- other states unchanged


def _strip(rows: list[dict], key: str) -> list[dict]:
    return [
        r
        for r in rows
        if str(r.get(key, "")).upper() not in NEW
        and not str(r.get(key, "")).startswith(tuple(NEW.values()))
    ]


def test_every_new_row_is_filed_under_a_new_state():
    timeline = yaml.safe_load(tl.TIMELINE_PATH.read_text(encoding="utf-8"))
    for r in timeline["records"]:
        if r["record_id"].startswith(("nc_", "mi_", "oh_")):
            assert r["jurisdiction"] in NEW, r["record_id"]
    rights = law_rights.load_rights()
    for pid, spec in rights["provisions"].items():
        if pid.startswith(("nc_", "mi_", "oh_")):
            assert spec["state"] in NEW, pid
    assert rights["nc_application"]["states"] == ["NC"]
    for f in tr.load_feed_register()["feeds"]:
        if f["id"].endswith(("-mi", "-nc", "-oh")):
            assert f["state"] == f["id"][-2:].upper(), f["id"]


def test_old_states_read_the_same_law_without_the_new_rows(tmp_path):
    timeline = yaml.safe_load(tl.TIMELINE_PATH.read_text(encoding="utf-8"))
    stripped = dict(timeline, records=_strip(timeline["records"], "jurisdiction"))
    assert len(stripped["records"]) < len(timeline["records"])
    path = tmp_path / "timeline.yaml"
    path.write_text(yaml.safe_dump(stripped, sort_keys=False), encoding="utf-8")
    old_recs = tl.load_timeline(path)
    for st, fips in OLD.items():
        a = states.state_records(st, fips)
        b = states.state_records(st, fips, timeline=path)
        assert a == b, st
        pa = law_tables.provision_version_table(st)
        pb = law_tables.provision_version_table(st, records=old_recs)
        pd.testing.assert_frame_equal(pa, pb)
    rights = law_rights.load_rights()
    bare = dict(rights)
    bare["provisions"] = {k: v for k, v in rights["provisions"].items() if v["state"] not in NEW}
    bare.pop("nc_application")
    for st in OLD:
        a = law_rights.middle_floor_schedule(st, range(2027, 2032))
        b = law_rights.middle_floor_schedule(st, range(2027, 2032), records=old_recs, rights=bare)
        assert a == b, st


def test_old_states_read_the_same_feeds_without_the_new_rows():
    reg = tr.load_feed_register()
    bare = dict(reg)
    bare["feeds"] = _strip(reg["feeds"], "state")
    bare["not_found"] = _strip(reg["not_found"], "state")
    bare.pop("catalog_left_out", None)
    for st in OLD:
        assert tr.register_feeds(st, reg) == tr.register_feeds(st, bare), st
        assert [a for a in reg["not_found"] if a["state"] == st] == [
            a for a in bare["not_found"] if a["state"] == st
        ]


def test_the_state_files_are_the_old_two_the_w6_three_and_the_w7_three():
    assert {p.stem for p in states.STATES_DIR.glob("*.yaml")} == {
        "ma",
        "wy",
        "mi",
        "nc",
        "oh",
        "or",
        "wa",
        "me",
    }
    for st in ("PA", "VT", "TL"):
        assert states.load_state_file(st) is None, st


def _left_out_unnamed(reg: dict) -> list[str]:
    """Catalogue feeds left out for unclear terms whose agency has no not_found row."""
    named = {(a["state"], str(a["agency"]).split(" (")[0]) for a in reg["not_found"]}
    return [
        f"{row['state']} {row['agency']}"
        for row in reg.get("catalog_left_out", [])
        if row["status"] == "terms_unclear"
        and (row["state"], str(row["agency"]).split(" (")[0]) not in named
    ]


def test_every_feed_left_out_for_its_terms_is_named_in_the_gap_list():
    reg = tr.load_feed_register()
    assert _left_out_unnamed(reg) == []
    lansing = [a for a in reg["not_found"] if a["state"] == "MI" and "CATA" in a["agency"]]
    assert len(lansing) == 1 and lansing[0]["status"] == "terms_unclear"
    bare = dict(reg)
    bare["not_found"] = [a for a in reg["not_found"] if a not in lansing]
    assert _left_out_unnamed(bare) == ["MI Capital Area Transportation Authority (CATA)"]
