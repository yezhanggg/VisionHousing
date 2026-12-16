"""State-law population counts (NC certified, WA OFM estimates) and the TOD fee option.

The benchmark sizes cities on the count each statute names: North Carolina's ADU law on
the State-certified estimate (G.S. 160D-202(a)), Washington's middle-housing and parking
laws on OFM's April 1 estimates (RCW 36.70A.635(1), RCW 35.21.994(6)(a)). Named
alternatives, all off in the benchmark:

- ``nc_adu_census_2020_population``: North Carolina's ADU law tested on the 2020 Census;
- ``wa_missing_middle_census_2020_population`` / ``wa_parking_census_2020_population``:
  Washington's city-size tests on the 2020 Census;
- the package run option ``fee_into_tod``: the fee cut reaches the TOD pro forma.

The option mechanics are tested with fixture blocks that name no default (the variant
option picks an estimate); the default count, its 2020 Census variant, the fallback
when a pack lacks the estimate, and Washington's later date for a city that passed a
middle-housing line after 2020 (RCW 36.70A.635(11)(b)) with blocks that name one.

The engine and parser tests run on Testland with fixture rights blocks and tiny fixture
files. The checks against the real packs (which cities cross a line) run only where the
pack holds the estimate table (built by ``visionhousing.data.sources.state_estimates``)
and are skipped on a clean checkout.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from visionhousing.data.sources import state_estimates as se
from visionhousing.engine import place_rights as ep
from visionhousing.engine import state_rights as er
from visionhousing.law import place_rights as lp
from visionhousing.law import state_rights as lr
from visionhousing.law.rights import load_rights
from visionhousing.law.timeline import TimelineRecord
from visionhousing.ledger.loader import ROOT

PACKS = ROOT / "data" / "packs"


# ---------------------------------------------------------------- the file readers

NC_FILE = (
    "﻿County;Municipality;Estimate Type;Area Type;Multipart Flag;Year;Value;FIPS\n"
    "Wake;Oakton (pt.);Census Base;Municipality;Located in More than 1 County;"
    "2020-04-01;40000.0;1\n"
    "Wake;Oakton (pt.);Certified Estimate;Municipality;Located in More than 1 County;"
    "2025-07-01;45000.0;1\n"
    "Lee;Oakton (pt.);Census Base;Municipality;Located in More than 1 County;2020-04-01;8000.0;3\n"
    "Lee;Oakton (pt.);Certified Estimate;Municipality;Located in More than 1 County;"
    "2025-07-01;9000.0;3\n"
    "Lee;Elm City;Census Base;Municipality;Located in 1 County;2020-04-01;1000.0;3\n"
    "Lee;Elm City;Certified Estimate;Municipality;Located in 1 County;2025-07-01;1100.0;3\n"
    "Lee;Hilltop town;Certified Estimate;Municipality;Located in 1 County;2025-07-01;700.0;3\n"
    "Lee;Unincorporated;Certified Estimate;Unincorporated Area;Located in 1 County;"
    "2025-07-01;5.0;3\n"
)

CENSUS_PLACES = pd.DataFrame(
    {
        "place": ["11111", "22222", "33333", "44444", "55555"],
        "name": ["Oakton city", "Elm City city", "Hilltop town", "Elm CDP", "Krupp (Marlin) town"],
        "place_type": ["incorporated", "incorporated", "incorporated", "cdp", "incorporated"],
        "population_2020": [48000, 1000, 650, 300, 49],
    }
)


def test_nc_parser_sums_parts_and_keeps_names_with_city_in_them(tmp_path):
    path = tmp_path / "nc.csv"
    path.write_text(NC_FILE, encoding="utf-8")
    places, counties = se.parse_nc_certified(path)
    got = places.set_index("name")
    assert got.loc["Oakton", "population"] == 54000  # two county parts summed
    assert got.loc["Oakton", "population_2020_file"] == 48000
    assert got.loc["Oakton", "parts"] == 2
    assert "Unincorporated" not in got.index and counties.empty
    matched = se.match_places(places, CENSUS_PLACES).set_index("name")["geoid"]
    # "Elm City" is the city "Elm City city", never the CDP "Elm"; "Hilltop town" drops "town"
    assert matched.to_dict() == {"Oakton": "11111", "Elm City": "22222", "Hilltop town": "33333"}


def _xlsx(rows: list[list[object]]) -> bytes:
    """A minimal one-sheet workbook (inline strings), written by hand."""

    def cell(r: int, c: int, v: object) -> str:
        ref = f"{chr(65 + c)}{r}"
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'

    body = "".join(
        f'<row r="{i + 1}">' + "".join(cell(i + 1, j, v) for j, v in enumerate(r)) + "</row>"
        for i, r in enumerate(rows)
    )
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook {ns} {rel}><sheets><sheet name="Population" sheetId="1" r:id="rId1"/>'
            "</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        z.writestr(
            "xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>"
        )
    return buf.getvalue()


def test_wa_parser_reads_the_latest_year_and_sums_parts(tmp_path):
    head = ["Line", "Filter", "County", "Jurisdiction", "2020 Population Census",
            "2025 Population Estimate", "2026 Population Estimate"]  # fmt: skip
    rows = [
        ["April 1, 2026 Population of Cities, Towns and Counties"],
        [],
        head,
        [1, 1, "Harbor", "Harbor County", 90000, 95000, 96000],
        [2, 4, "Harbor", "Oakton (part)", 30000, 31000, 31500],
        [3, 4, "Lee", "Oakton (part)", 19000, 19500, 19600],
        [4, 4, "Lee", "Krupp", 49, 50, 51],
    ]
    path = tmp_path / "ofm.xlsx"
    path.write_bytes(_xlsx(rows))
    places, counties = se.parse_wa_ofm(path)
    got = places.set_index("name")
    assert got.loc["Oakton", "population"] == 51100  # the 2026 column, parts summed
    assert got.loc["Oakton", "population_2020_file"] == 49000
    assert counties.set_index("name").loc["Harbor County", "population"] == 96000
    matched = se.match_places(places, CENSUS_PLACES).set_index("name")["geoid"]
    assert matched["Krupp"] == "55555"  # the other name in brackets is dropped


def test_build_table_refuses_a_file_that_is_not_the_saved_one(tmp_path):
    path = tmp_path / "nc.csv"
    path.write_text(NC_FILE, encoding="utf-8")
    counties = pd.DataFrame({"geoid": ["99001"], "name": ["Wake County"]})
    with pytest.raises(ValueError, match="sha256"):
        se.build_table("nc_osbm_certified_2025", path, CENSUS_PLACES, counties)
    table = se.build_table(
        "nc_osbm_certified_2025", path, CENSUS_PLACES, counties, check_hash=False
    )
    assert list(table.columns) == list(se.COLUMNS)
    assert set(table["count_id"]) == {"nc_osbm_certified_2025"}
    assert "cost_factor" not in table.columns  # never a tract column that moves the benchmark


def test_estimate_table_is_in_the_pack_dictionary_with_its_own_state_sources(tmp_path):
    """Every column has a dictionary entry; a pack lists only its own state's estimate."""
    from visionhousing.data import pack

    path = tmp_path / "nc.csv"
    path.write_text(NC_FILE, encoding="utf-8")
    counties = pd.DataFrame({"geoid": ["99001"], "name": ["Wake County"]})
    table = se.build_table(
        "nc_osbm_certified_2025", path, CENSUS_PLACES, counties, check_hash=False
    )
    assert se.TABLE in pack.TABLES
    assert pack.TABLES[se.TABLE]["tier"] == "2"
    d = pack.build_dictionary({se.TABLE: table}, "NC")
    cols = {c["name"]: c for c in d["columns"] if c["table"] == se.TABLE}
    assert set(cols) == set(se.COLUMNS)
    assert all(c["unit"] and c["description"] and c["tier"] == "2" for c in cols.values())
    listed = next(t for t in d["tables"] if t["table"] == se.TABLE)["sources"]
    assert "nc_osbm_certified_estimates" in listed
    assert "wa_ofm_april1_population" not in listed  # never another state's source
    with pytest.raises(ValueError, match="no data-dictionary entry"):
        se.describe(se.TABLE, "not_a_column")  # the check still stops on a stray column


def test_add_state_estimates_writes_table_dictionary_and_manifest(tmp_path, monkeypatch):
    """The add-on step registers the table in the manifest and the dictionary.

    Re-running it on the same file changes no byte.
    """
    import json

    from visionhousing.data import pack

    cache = tmp_path / "raw"
    saved = cache / se.SAVED_FILES["nc_osbm_certified_2025"]
    saved.parent.mkdir(parents=True)
    saved.write_text(NC_FILE, encoding="utf-8")
    monkeypatch.setitem(se.EXPECTED_SHA256, "nc_osbm_certified_2025", se.sha256(saved))
    folder = tmp_path / "NC"
    folder.mkdir()
    pack._write_gz_csv(CENSUS_PLACES, folder / "places_2020.csv.gz")
    counties = pd.DataFrame(
        {"geoid": ["99001"], "name": ["Wake County"], "population": [1], "housing_units": [1],
         "land_area_m2": [1.0]}
    )  # fmt: skip
    pack._write_gz_csv(counties, folder / "counties.csv.gz")
    (folder / "pack_manifest.json").write_text(
        json.dumps({"state": "NC", "files": [], "inputs": []}), encoding="utf-8"
    )
    assert se.add_state_estimates(tmp_path / "other" / "WA", cache) == {}  # no WA copy: nothing
    written = se.add_state_estimates(folder, cache, manifest=None)
    assert set(written) == {se.TABLE}
    man = json.loads((folder / "pack_manifest.json").read_text(encoding="utf-8"))
    assert f"{se.TABLE}.csv.gz" in {f["path"] for f in man["files"]}
    row = next(r for r in man["inputs"] if r["source"] == "nc_osbm_certified_estimates")
    assert row["sha256"] == se.sha256(saved)
    dic = json.loads((folder / "data_dictionary.json").read_text(encoding="utf-8"))
    assert {c["name"] for c in dic["columns"] if c["table"] == se.TABLE} == set(se.COLUMNS)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    se.add_state_estimates(folder, cache, manifest=None)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


class _FakeClient:
    """Stands in for ``HttpClient``: records each download and writes fixed bytes."""

    def __init__(self, body: bytes) -> None:
        self.body, self.calls = body, []

    def download(self, url, dest, params=None, *, expected_size=None, sha256=None):
        import hashlib

        self.calls.append({"url": url, "expected_size": expected_size, "sha256": sha256})
        if sha256 is not None and hashlib.sha256(self.body).hexdigest() != sha256:
            raise ValueError("sha256 differs from the registered edition")
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(self.body)


def test_wa_file_is_fetched_by_script_once_and_nc_never(tmp_path, monkeypatch):
    import hashlib

    from visionhousing.data import manifest as mf
    from visionhousing.data.registry import get_source

    body = b"fixture workbook bytes"
    monkeypatch.setitem(se.EXPECTED_SHA256, "wa_ofm_april1_2026", hashlib.sha256(body).hexdigest())
    cache, log = tmp_path / "raw", tmp_path / "manifest.json"
    client = _FakeClient(body)
    got = se.fetch_copy("wa_ofm_april1_2026", cache, client, manifest=log)
    assert got == cache / se.SAVED_FILES["wa_ofm_april1_2026"] and got.read_bytes() == body
    src = get_source("wa_ofm_april1_population")
    assert client.calls == [
        {"url": src.url(), "expected_size": src.expected_size,
         "sha256": se.EXPECTED_SHA256["wa_ofm_april1_2026"]}
    ]  # fmt: skip
    assert [e.id for e in mf.load_manifest(log)] == ["wa_ofm_april1_population"]
    assert se.fetch_copy("wa_ofm_april1_2026", cache, client, manifest=log) == got
    assert len(client.calls) == 1  # a cached copy is never fetched again
    # North Carolina's publisher disallows scripts: never fetched.
    assert se.fetch_copy("nc_osbm_certified_2025", cache, client, manifest=log) is None
    assert len(client.calls) == 1
    # A different edition stops before the file takes its name.
    other = _FakeClient(b"a later edition")
    with pytest.raises(ValueError, match="sha256"):
        se.fetch_copy("wa_ofm_april1_2026", tmp_path / "raw2", other, manifest=None)
    assert not (tmp_path / "raw2" / se.SAVED_FILES["wa_ofm_april1_2026"]).exists()


def test_add_state_estimates_without_a_client_downloads_nothing(tmp_path):
    folder = tmp_path / "WA"
    folder.mkdir()
    assert se.add_state_estimates(folder, tmp_path / "raw", manifest=None) == {}
    assert not (tmp_path / "raw").exists()


# ---------------------------------------------------------------- NC engine (Testland)

RIGHTS_NC = {
    "provisions": {
        "tl_adu_right": {
            "state": "TL",
            "housing_type": "adu",
            "versions": {"tl_adu_effective": {"adu": {"units_by_right_min": 1}}},
        },
    },
    "nc_application": {
        "states": ["TL"],
        "coastal_area_counties_as_of_2012_07_01": ["Harbor"],
        "adu": {
            "provision": "tl_adu_right",
            "read_on": "07-01",
            "city_population_rule": {"min": 50000, "count": "census_2020_decennial_default"},
            "city_population_rule_variants": {
                "tl_estimate": {
                    "min": 50000,
                    "count": "tl_estimate_2025",
                    "source_id": "fixture_estimates",
                    "words": "on the fixture estimate",
                    "note": "Variant, not the benchmark.",
                }
            },
        },
    },
}

NC_RECORDS = [
    TimelineRecord(
        record_id="tl_adu_effective",
        provision_id="tl_adu_right",
        citation="Fixture statute",
        jurisdiction="TL",
        housing_type="adu",
        status="legally_effective",
        start="2027-01-15",
        verified_on="2026-11-29",
        sources=("https://example.gov/law",),
    )
]


def _estimate(rows: list[tuple[str, str, int]], count_id: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "geography": "place",
            "geoid": [r[0] for r in rows],
            "name": [r[1] for r in rows],
            "count_id": count_id,
            "population": [r[2] for r in rows],
        }
    )


@pytest.fixture()
def tl_nc(monkeypatch):
    from visionhousing.engine.context import load_context

    ctx = load_context("TL")
    rows = []
    for g, c in zip(ctx.tracts["geoid"].astype(str), ctx.tracts["county"].astype(str), strict=True):
        first = g.endswith("000100")
        if c == "99003" and first:
            rows.append((g, c, "20000", 1000))
        elif c == "99005" and first:
            rows.append((g, c, "40000", 1000))
        elif c == "99001" and first:
            rows.append((g, c, "10000", 1000))
        else:
            rows.append((g, c, "99999", 1000))
    d = ctx.derived
    d[("state_rights", "tract_places")] = pd.DataFrame(
        rows, columns=["tract", "county", "place", "housing_units_2020"]
    )
    d[("state_rights", "places_2020")] = pd.DataFrame(
        {
            "place": ["10000", "20000", "40000"],
            "name": ["Bayport city", "Mapleton city", "Smallton town"],
            "place_type": ["incorporated"] * 3,
            "population_2020": [60000, 70000, 41000],
        }
    )
    d[("state_rights", "counties")] = pd.read_csv(
        ROOT / "tests/fixtures/testland/counties.csv", dtype={"geoid": str}
    )
    # Smallton crosses 50,000 on the estimate; Bayport crosses too but is coastal.
    d[("state_rights", er.ESTIMATE_TABLE)] = _estimate(
        [("10000", "Bayport", 61000), ("20000", "Mapleton", 72000), ("40000", "Smallton", 50500)],
        "tl_estimate_2025",
    )
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS_NC)
    monkeypatch.setattr(lr, "state_records", lambda state, **k: list(NC_RECORDS))
    monkeypatch.setattr(er, "_as_of", lambda: date(2026, 11, 30))
    return ctx


def test_nc_estimate_adds_a_city_and_keeps_the_coastal_exclusion(tl_nc):
    bench = er.adu_rule(tl_nc, tl_nc.ledger, ("sf_detached",))
    var = er.adu_rule(tl_nc, tl_nc.ledger, ("sf_detached",), population_count="tl_estimate")
    county = tl_nc.tracts["county"].astype(str).to_numpy()
    assert bench.covered[county == "99005"].max() == 0.0
    assert var.covered[county == "99005"].max() == 1.0  # Smallton now covered
    assert var.covered[county == "99001"].max() == 0.0  # Bayport stays out: coastal area
    assert np.array_equal(bench.covered[county != "99005"], var.covered[county != "99005"])
    assert "in 2 cities" in var.notes[0] and "on the fixture estimate" in var.notes[0]
    assert "in the 2020 Census" in bench.notes[0]
    assert "fixture_estimates" in var.source_ids and "fixture_estimates" not in bench.source_ids


def test_nc_unknown_count_or_missing_table_stops(tl_nc):
    with pytest.raises(ValueError, match="not a city-population rule"):
        er.adu_rule(tl_nc, tl_nc.ledger, ("sf_detached",), population_count="nope")
    tl_nc.derived[("state_rights", er.ESTIMATE_TABLE)] = None
    with pytest.raises(er.StateRightsTablesMissingError, match="places_state_estimate"):
        er.adu_rule(tl_nc, tl_nc.ledger, ("sf_detached",), population_count="tl_estimate")


def test_nc_variant_runs_and_only_lowers_adus(tl_nc):
    from visionhousing.engine.core import run

    plain = run("TL", {"adu": {}}, draws=200, context=tl_nc, use_cache=False)
    opt = {"adu": {"population_count": "tl_estimate"}}
    var = run("TL", opt, draws=200, context=tl_nc, use_cache=False)
    a, b = plain.reforms["adu"].state_draws, var.reforms["adu"].state_draws
    assert np.all(b <= a + 1e-9) and np.any(b < a - 1e-9)
    assert np.array_equal(plain.baseline_draws, var.baseline_draws)
    # The variant cites the estimate on the number it changes (its Alternatives row's source).
    assert "fixture_estimates" in var.reforms["adu"].added.source_ids
    assert "fixture_estimates" not in plain.reforms["adu"].added.source_ids


# ---------------------------------------------------------------- WA engine (Testland)

WA_BLOCK = {
    "states": ["TL"],
    "read_on": "07-01",
    "statute_count": "The fixture statute names no count.",
    "county_groups": {
        "g1": {"due": "2026-12-31", "counties": ["Harbor", "Maple"]},
        "g2": {"due": "2029-12-31", "counties": ["Brookside", "Prairie"]},
    },
    "population_count_variants": {
        "tl_ofm": {"count": "tl_ofm_2026", "source_id": "fixture_ofm", "words": "the fixture OFM"}
    },
    "place_groups": {
        "big": {"kind": "incorporated", "at_least": 50000},
        "mid": {"kind": "incorporated", "at_least": 25000, "less_than": 50000},
    },
    "missing_middle": {
        "provision": "tl_mm",
        "levels": [
            {"name": "big", "groups": ["big"], "units": {"term": "missing_middle.large.units"}},
            {"name": "mid", "groups": ["mid"], "units": {"term": "missing_middle.medium.units"}},
        ],
        "note": "State middle-housing right: up to {top} homes in {places} cities.",
    },
    "parking": {
        "provision": "tl_park",
        "areas": [{"groups": ["big"], "start": "2027-01-27"}],
        "delivered": {"param": "parking.wa_state_law_delivered_share"},
        "note": "State parking law in force in the window: caps in {places} cities.",
    },
}

RIGHTS_WA = {
    "provisions": {
        "tl_mm": {
            "state": "TL",
            "housing_type": "missing_middle",
            "versions": {
                "tl_mm_v1": {"missing_middle": {"large": {"units": 4}, "medium": {"units": 2}}}
            },
        },
        "tl_park": {
            "state": "TL",
            "housing_type": "parking",
            "versions": {"tl_park_v1": {"parking": {"max_spaces_per_unit": 1}}},
        },
    },
    "freeze_comparison": {"freeze_on": "2026-11-25"},
    "wa_application": WA_BLOCK,
}


def _wa_record(rid, provision, kind, start):
    return TimelineRecord(
        record_id=rid, provision_id=provision, citation="Fixture statute", jurisdiction="TL",
        housing_type=kind, status="legally_effective", start=start, verified_on="2026-12-01",
        sources=("https://example.gov/law",), source_id="fixture_law",
    )  # fmt: skip


@pytest.fixture()
def tl_wa(monkeypatch):
    from visionhousing.engine.context import load_context

    ctx = load_context("TL")
    rows = []
    for g, c in zip(ctx.tracts["geoid"].astype(str), ctx.tracts["county"].astype(str), strict=True):
        if c == "99003" and g.endswith("000100"):
            rows.append((g, c, "20000", 1000))
        else:
            rows.append((g, c, "99999", 1000))
    d = ctx.derived
    d[("state_rights", "tract_places")] = pd.DataFrame(
        rows, columns=["tract", "county", "place", "housing_units_2020"]
    )
    d[("state_rights", "places_2020")] = pd.DataFrame(
        {"place": ["20000"], "name": ["Mapleton city"], "place_type": ["incorporated"],
         "population_2020": [48000]}
    )  # fmt: skip
    d[("state_rights", "counties")] = pd.read_csv(
        ROOT / "tests/fixtures/testland/counties.csv", dtype={"geoid": str}
    )
    d[("state_rights", er.ESTIMATE_TABLE)] = _estimate(
        [("20000", "Mapleton", 51000)], "tl_ofm_2026"
    )
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: RIGHTS_WA)
    monkeypatch.setattr(
        lr,
        "state_records",
        lambda state, **k: [
            _wa_record("tl_mm_v1", "tl_mm", "missing_middle", "2022-06-30"),
            _wa_record("tl_park_v1", "tl_park", "parking", "2023-01-01"),
        ],
    )
    monkeypatch.setattr(ep, "_as_of", lambda a: date(2026, 12, 1) if a == "run" else a)
    return ctx


def test_wa_ofm_moves_a_city_up_a_tier_and_off_equals_census(tl_wa):
    counties = sorted(set(tl_wa.tracts["county"].astype(str)))
    base, _ = ep.parking_reach(tl_wa, counties, tl_wa.ledger)
    assert np.all(base == 1.0)  # Mapleton is under 50,000 on the 2020 count: nothing reached
    off, _ = ep.parking_reach(tl_wa, counties, tl_wa.ledger, population_count=None)
    assert np.array_equal(base, off)
    var, notes = ep.parking_reach(tl_wa, counties, tl_wa.ledger, population_count="tl_ofm")
    got = dict(zip(counties, var, strict=True))
    assert got["99003"] < 1.0 and got["99001"] == 1.0
    assert "found by script from the fixture OFM" in notes[0]
    floor0, n0 = ep.middle_floor(tl_wa, tl_wa.ledger)
    floor1, n1 = ep.middle_floor(tl_wa, tl_wa.ledger, population_count="tl_ofm")
    assert max(max(e.current) for e in floor0.local) == 2  # 25,000-50,000 tier
    assert max(max(e.current) for e in floor1.local) == 4  # 50,000+ tier on OFM
    assert "2020 Census counts" in n0[0] and "fixture OFM" in n1[0]
    with pytest.raises(ValueError, match="not a population count"):
        ep.parking_reach(tl_wa, counties, tl_wa.ledger, population_count="nope")


def test_wa_parking_variant_cites_the_estimate_on_its_number(tl_wa):
    from visionhousing.engine.core import run

    plain = run("TL", {"parking": {}}, draws=200, context=tl_wa, use_cache=False)
    opt = {"parking": {"population_count": "tl_ofm"}}
    var = run("TL", opt, draws=200, context=tl_wa, use_cache=False)
    assert "fixture_ofm" in var.reforms["parking"].added.source_ids
    assert "fixture_ofm" not in plain.reforms["parking"].added.source_ids
    head = var.reforms["parking"].result.headline
    assert var.reforms["parking"].result.records["state"] is head  # one record, one id list


def test_place_rows_without_estimates_are_the_census_rows(tl_wa):
    d = tl_wa.derived
    tp, pl, cty = (d[("state_rights", n)] for n in ("tract_places", "places_2020", "counties"))
    a = lp.place_rows(tp, pl, cty)
    b = lp.place_rows(tp, pl, cty, None)
    pd.testing.assert_frame_equal(a, b)
    c = lp.place_rows(tp, pl, cty, {"20000": 51000})
    assert set(c.loc[c["place"] == "20000", "place_pop"]) == {51000.0}
    pd.testing.assert_series_equal(a["county_pop"], c["county_pop"])  # counties keep 2020


# ---------------------------------------------------------------- the statute's count as default

RIGHTS_NC_DEFAULT = {
    **RIGHTS_NC,
    "nc_application": {
        **RIGHTS_NC["nc_application"],
        "adu": {
            "provision": "tl_adu_right",
            "read_on": "07-01",
            "city_population_rule": {
                "min": 50000,
                "count": "tl_estimate_2025",
                "source_id": "fixture_estimates",
                "words": "on the fixture estimate",
                "note": "City size is the fixture estimate.",
            },
            "city_population_rule_variants": {
                "census_2020": {
                    "min": 50000,
                    "count": "census_2020_decennial",
                    "words": "in the 2020 Census",
                    "note": "Variant, not the benchmark.",
                }
            },
        },
    },
}


@pytest.fixture()
def tl_nc_default(tl_nc, monkeypatch):
    monkeypatch.setattr(lr, "load_rights", lambda *a, **k: RIGHTS_NC_DEFAULT)
    return tl_nc


def test_nc_default_reads_the_estimate_and_census_is_the_variant(tl_nc_default):
    ctx = tl_nc_default
    bench = er.adu_rule(ctx, ctx.ledger, ("sf_detached",))
    census = er.adu_rule(ctx, ctx.ledger, ("sf_detached",), population_count="census_2020")
    county = ctx.tracts["county"].astype(str).to_numpy()
    assert bench.covered[county == "99005"].max() == 1.0  # Smallton: 50,500 on the estimate
    assert census.covered[county == "99005"].max() == 0.0  # 41,000 in the 2020 Census
    assert "on the fixture estimate" in bench.notes[0] and "fixture estimate." in bench.notes[0]
    assert "in the 2020 Census" in census.notes[0] and "Variant, not" in census.notes[0]
    assert "fixture_estimates" in bench.source_ids
    assert "fixture_estimates" not in census.source_ids


def test_nc_default_without_the_table_falls_back_to_census_and_says_so(tl_nc_default):
    ctx = tl_nc_default
    census = er.adu_rule(ctx, ctx.ledger, ("sf_detached",), population_count="census_2020")
    ctx.derived[("state_rights", er.ESTIMATE_TABLE)] = None
    bench = er.adu_rule(ctx, ctx.ledger, ("sf_detached",))
    assert np.array_equal(bench.covered, census.covered)
    assert "not in this pack" in bench.notes[0] and "in the 2020 Census" in bench.notes[0]
    assert "fixture_estimates" not in bench.source_ids


def test_nc_default_cites_the_estimate_on_its_headline(tl_nc_default):
    from visionhousing.engine.core import run

    ctx = tl_nc_default
    bench = run("TL", {"adu": {}}, draws=200, context=ctx, use_cache=False)
    census = run("TL", {"adu": {"population_count": "census_2020"}}, draws=200, context=ctx,
                 use_cache=False)  # fmt: skip
    a, b = bench.reforms["adu"].state_draws, census.reforms["adu"].state_draws
    assert np.all(a <= b + 1e-9) and np.any(a < b - 1e-9)  # one more covered city: fewer ADUs
    assert "fixture_estimates" in bench.reforms["adu"].added.source_ids
    assert "fixture_estimates" not in census.reforms["adu"].added.source_ids


WA_DEFAULT_BLOCK = {
    **WA_BLOCK,
    "population_count": "tl_ofm",
    "statute_count": "This part tests no city size.",
    "population_count_variants": {
        **WA_BLOCK["population_count_variants"],
        "census_2020": {
            "count": "census_2020_decennial",
            "words": "the 2020 Census counts",
            "note": "Variant, not the benchmark.",
        },
    },
}


def _wa_rights(block):
    return {**RIGHTS_WA, "wa_application": block}


@pytest.fixture()
def tl_wa_default(tl_wa, monkeypatch):
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: _wa_rights(WA_DEFAULT_BLOCK))
    return tl_wa


def test_wa_default_reads_ofm_and_census_is_the_variant(tl_wa_default):
    ctx = tl_wa_default
    counties = sorted(set(ctx.tracts["county"].astype(str)))
    bench, notes = ep.parking_reach(ctx, counties, ctx.ledger)
    census, cnotes = ep.parking_reach(ctx, counties, ctx.ledger, population_count="census_2020")
    assert dict(zip(counties, bench, strict=True))["99003"] < 1.0  # Mapleton 51,000 on OFM
    assert np.all(census == 1.0)  # 48,000 in the 2020 Census: under 50,000
    assert "found by script from the fixture OFM" in notes[0]
    assert "fixture OFM" not in cnotes[0]  # no place reached, so no count words
    _floor, mnotes = ep.middle_floor(ctx, ctx.ledger, population_count="census_2020")
    assert "2020 Census counts. Variant, not the benchmark." in mnotes[0]
    cov = ep.coverage(ctx, "parking", ctx.ledger)
    assert "fixture_ofm" in cov.sources
    assert "fixture_ofm" not in ep.coverage(ctx, "parking", ctx.ledger,
                                            population_count="census_2020").sources  # fmt: skip


def test_wa_default_without_the_table_falls_back_to_census_and_says_so(tl_wa_default):
    ctx = tl_wa_default
    counties = sorted(set(ctx.tracts["county"].astype(str)))
    ctx.derived[("state_rights", er.ESTIMATE_TABLE)] = None
    bench, notes = ep.parking_reach(ctx, counties, ctx.ledger)
    assert np.all(bench == 1.0)
    assert "not in this pack" in notes[0]
    with pytest.raises(er.StateRightsTablesMissingError):
        ep.parking_reach(ctx, counties, ctx.ledger, population_count="tl_ofm")


def test_wa_part_without_a_city_size_test_cites_no_estimate(tl_wa_default, monkeypatch):
    block = {
        **WA_DEFAULT_BLOCK,
        "place_groups": {**WA_DEFAULT_BLOCK["place_groups"], "any_city": {"kind": "incorporated"}},
        "parking": {**WA_DEFAULT_BLOCK["parking"],
                    "areas": [{"groups": ["any_city"], "start": "2027-01-27"}]},
    }  # fmt: skip
    monkeypatch.setattr(lp, "load_rights", lambda *a, **k: _wa_rights(block))
    cov = ep.coverage(tl_wa_default, "parking", tl_wa_default.ledger)
    assert cov.count is None and "fixture_ofm" not in cov.sources
    assert not lp.part_tests_sizes(block, block["parking"])
    assert lp.part_tests_sizes(WA_DEFAULT_BLOCK, WA_DEFAULT_BLOCK["missing_middle"])


def test_wa_level_passed_after_2020_binds_later(tl_wa_default, monkeypatch):
    # RCW 36.70A.635(11): (a) the 2020 count from the county group's date; (b) the OFM
    # estimate from a later date. Mapleton (Maple County, group g1, due 2026-12-31) is
    # 48,000 in 2020 (the 25,000-50,000 level, 2 homes) and 51,000 on OFM (the 50,000+
    # level, 4 homes), so it takes 4 homes only from the (b) date.
    def block(after):
        due = {"county_group": "due"}
        later = {"county_group": "due", "after_months": after}
        mm = {
            **WA_BLOCK["missing_middle"],
            "levels": [
                {"name": "big", "groups": ["big"], "count": "census_2020", "start": due,
                 "units": {"term": "missing_middle.large.units"}},
                {"name": "mid", "groups": ["mid"], "count": "census_2020", "start": due,
                 "units": {"term": "missing_middle.medium.units"}},
                {"name": "big later", "groups": ["big"], "start": later,
                 "units": {"term": "missing_middle.large.units"}},
                {"name": "mid later", "groups": ["mid"], "start": later,
                 "units": {"term": "missing_middle.medium.units"}},
            ],
        }  # fmt: skip
        return {**WA_DEFAULT_BLOCK, "missing_middle": mm}

    ctx = tl_wa_default

    def top_by_year(after, **kw):
        monkeypatch.setattr(lp, "load_rights", lambda *a, **k: _wa_rights(block(after)))
        floor, notes = ep.middle_floor(ctx, ctx.ledger, **kw)
        years = len(floor.local[0].current)
        return tuple(max(e.current[y] for e in floor.local) for y in range(years)), notes

    # Window 2027-2031 read on 07-01: 12 months after 2026-12-31 is 2027-12-31.
    assert top_by_year(12)[0] == (2, 4, 4, 4, 4)
    got, notes = top_by_year(72)  # 2032-12-31: after the window
    assert got == (2, 2, 2, 2, 2)
    assert "found by script from the fixture OFM" in notes[0]
    assert top_by_year(12, population_count="census_2020")[0] == (2, 2, 2, 2, 2)


def test_add_months_and_unknown_start_keys():
    assert lp.add_months(date(2024, 12, 31), 72) == date(2030, 12, 31)
    assert lp.add_months(date(2027, 6, 30), 72) == date(2033, 6, 30)
    assert lp.add_months(date(2026, 2, 28), 12) == date(2027, 2, 28)
    assert lp.add_months(date(2027, 1, 27), 1) == date(2027, 2, 27)
    rows = pd.DataFrame({"incorporated": [True], "place_pop": [1.0], "county_pop": [1.0],
                         "county_name": ["Harbor"], "county_top_place_pop": [1.0]})  # fmt: skip
    app = {"place_groups": {"g": {"kind": "incorporated"}},
           "county_groups": {"a": {"due": "2026-12-31", "counties": ["Harbor"]}}}  # fmt: skip
    part = {"areas": [{"groups": ["g"], "start": {"county_group": "due", "after_months": 6}}]}
    hit = lp.area_masks(app, part, rows, (date(2027, 6, 29), date(2027, 6, 30)))[0]
    assert hit[:, 0].tolist() == [False, True]
    bad = {"areas": [{"groups": ["g"], "start": {"county_group": "due", "plus": 6}}]}
    with pytest.raises(ValueError, match="unknown keys"):
        lp.area_masks(app, bad, rows, (date(2027, 6, 30),))


# ---------------------------------------------------------------- real packs (skipped if absent)


def _pack_tables(st: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame] | None:
    folder = PACKS / st
    est = se.read_table(folder)
    if est is None or not (folder / "places_2020.csv.gz").is_file():
        return None
    places = pd.read_csv(folder / "places_2020.csv.gz", dtype={"place": str, "counties": str})
    counties = pd.read_csv(folder / "counties.csv.gz", dtype={"geoid": str})
    return est, places, counties


class _Stub:
    def __init__(self, st, est, places, counties):
        self.state, self.synthetic = st, True
        self.derived = {
            ("state_rights", er.ESTIMATE_TABLE): est,
            ("state_rights", "places_2020"): places,
            ("state_rights", "counties"): counties,
        }


def test_nc_certified_adds_exactly_three_cities():
    tables = _pack_tables("NC")
    if tables is None:
        pytest.skip("NC pack has no places_state_estimate table")
    est, places, counties = tables
    rights = load_rights()
    block = lr.application("NC", rights)
    rule = block["adu"]["city_population_rule"]  # the benchmark: the certified estimate
    census = block["adu"]["city_population_rule_variants"]["census_2020"]
    assert er.uses_estimate(rule) and not er.uses_estimate(census)
    joined, missing = er.estimate_column(_Stub("NC", est, places, counties), places, rule["count"])
    before = set(lr.covered_places(places, census)["name"])
    after = set(lr.covered_places(joined, rule, er.ESTIMATE_COLUMN)["name"])
    # Computed from the file, then compared with the register's three names (EV1-NC-014).
    assert after - before == {"Wake Forest town", "Wilson city", "Holly Springs town"}
    assert before <= after
    assert len(missing) <= 5


def test_nc_certified_coastal_exclusion_kept():
    tables = _pack_tables("NC")
    if tables is None:
        pytest.skip("NC pack has no places_state_estimate table")
    _est, places, counties = tables
    block = lr.application("NC", load_rights())
    coastal = lr.coastal_counties(block, counties)
    new = places[places["name"].isin(["Wake Forest town", "Wilson city", "Holly Springs town"])]
    for cs in new["counties"].astype(str):
        assert not set(cs.split(";")) & set(coastal)  # none lies in the coastal area


def test_wa_ofm_tiers_computed_not_typed():
    tables = _pack_tables("WA")
    if tables is None:
        pytest.skip("WA pack has no places_state_estimate table")
    est, places, counties = tables
    app = lp.application("WA", load_rights())
    assert app["population_count"] == "wa_ofm"  # the benchmark's count: OFM's estimates
    count = app["population_count_variants"]["wa_ofm"]["count"]
    joined, _ = er.estimate_column(_Stub("WA", est, places, counties), places, count)
    tp = pd.read_csv(PACKS / "WA" / "tract_places.csv.gz", dtype={"tract": str, "county": str,
                                                                    "place": str})  # fmt: skip
    pop = dict(zip(joined["place"], joined["population_estimate"], strict=True))
    rows0 = lp.place_rows(tp, places, counties)
    rows1 = lp.place_rows(tp, places, counties, pop)
    names = dict(zip(places["place"].astype(str).str.zfill(5), places["name"], strict=True))

    def members(rows, group):
        m = lp.group_mask(rows, group, app["place_groups"][group])
        return {names.get(p, p) for p in rows.loc[m, "place"]}

    up = {g: members(rows1, g) - members(rows0, g) for g in app["place_groups"]}
    assert up["gma_city_75000_plus"] == {"Redmond city", "Marysville city"}
    assert up["city_50000_plus"] == {"Bothell city"}
    assert "Bainbridge Island city" in up["gma_city_25000_to_75000"]
    # County counts are kept: no county crosses a line on the OFM figures.
    cty = est.loc[est["geography"] == "county"]
    pop20 = dict(zip(counties["geoid"].astype(str).str.zfill(5),
                     pd.to_numeric(counties.get("population_2020", counties.get("population"))),
                     strict=True))  # fmt: skip
    for g, p in zip(cty["geoid"].astype(str).str.zfill(5), cty["population"], strict=True):
        for line in (30000, 50000, 275000):
            assert (pop20[g] >= line) == (float(p) >= line), g


def test_wa_ofm_2020_column_keeps_every_city_on_its_side():
    # RCW 36.70A.635(11)(a) names "the 2020 office of financial management population
    # data"; the levels sized on the 2020 count use the Census count, which must put each
    # city on the same side of every line as OFM's own 2020 column.
    tables = _pack_tables("WA")
    if tables is None:
        pytest.skip("WA pack has no places_state_estimate table")
    est, places, _counties = tables
    rows = est.loc[(est["geography"] == "place") & (est["geoid"] != "")]
    census = dict(zip(places["place"].astype(str).str.zfill(5),
                      pd.to_numeric(places["population_2020"]), strict=True))  # fmt: skip
    for g, ofm20 in zip(rows["geoid"].astype(str).str.zfill(5), rows["population_2020_file"],
                        strict=True):  # fmt: skip
        for line in (25000, 30000, 50000, 75000):
            assert (census[g] >= line) == (float(ofm20) >= line), (g, line)


def test_wa_middle_housing_levels_pair_the_2020_count_with_a_later_estimate():
    app = lp.application("WA", load_rights())
    levels = app["missing_middle"]["levels"]
    first = [lv for lv in levels if lv.get("count") == "census_2020"]
    later = [lv for lv in levels if "count" not in lv]
    assert len(first) == len(later) == 3
    for a, b in zip(first, later, strict=True):
        assert a["groups"] == b["groups"] and a["units"] == b["units"]
        assert a["start"] == {"county_group": "due"}
        # Five years to the progress report (RCW 36.70A.130(9)(a)) and 12 months after
        # it (RCW 36.70A.635(11)(b)).
        assert b["start"] == {"county_group": "due", "after_months": 5 * 12 + 12}


# ---------------------------------------------------------------- fee cut into TOD


@pytest.fixture(scope="module")
def tl_package():
    from visionhousing.engine.core import run

    keys = ["adu", "missing_middle", "tod", "parking", "fees"]
    bench = run("TL", keys, draws=200, use_cache=False)
    off = run("TL", keys, draws=200, use_cache=False, fee_into_tod=False)
    on = run("TL", keys, draws=200, use_cache=False, fee_into_tod=True)
    return bench, off, on


def test_fee_into_tod_off_is_the_benchmark_package(tl_package):
    bench, off, on = tl_package
    assert np.array_equal(bench.package.state_draws, off.package.state_draws)
    assert "fees -> tod" not in bench.package.interaction_draws_by_name
    for k in bench.reforms:  # every reform alone is unchanged by the option
        assert np.array_equal(bench.reforms[k].state_draws, on.reforms[k].state_draws)


def test_fee_into_tod_interaction_nonnegative(tl_package):
    _bench, _off, on = tl_package
    inter = np.asarray(on.package.interaction_draws_by_name["fees -> tod"])
    assert np.all(inter >= -1e-9)
    assert any("fee_into_tod" in n for n in on.notes)


def test_fee_into_tod_package_accounting(tl_package):
    bench, _off, on = tl_package
    p = on.package
    combined = (
        np.asarray(p.parts_draws) - np.asarray(p.overlap_draws) + np.asarray(p.interaction_draws)
    )
    assert np.allclose(combined, np.asarray(p.state_draws))
    total = sum(np.asarray(d) for d in p.interaction_draws_by_name.values())
    assert np.allclose(total, np.asarray(p.interaction_draws))
    # Only the new interaction differs from the benchmark package, draw by draw.
    extra = np.asarray(p.state_draws) - np.asarray(bench.package.state_draws)
    assert np.allclose(extra, np.asarray(p.interaction_draws_by_name["fees -> tod"]))


def test_fee_into_tod_zero_under_deferral():
    from visionhousing.engine.core import run

    keys = {"adu": {}, "missing_middle": {}, "tod": {}, "parking": {}, "fees": {"view": "deferral"}}
    res = run("TL", keys, draws=100, use_cache=False, fee_into_tod=True)
    assert np.all(np.asarray(res.package.interaction_draws_by_name["fees -> tod"]) == 0)


def test_fee_into_tod_no_unit_counted_twice_with_middle(tl_package):
    """The TOD-over-missing-middle removal is the same with the option on or off.

    The TOD fee interaction adds only TOD units, and lots inside transit areas still leave
    missing middle (its in-area units are removed as before).
    """
    bench, _off, on = tl_package
    a = bench.package.tod_overlap_draws
    b = on.package.tod_overlap_draws
    if a is None:
        assert b is None
    else:
        assert np.array_equal(np.asarray(a), np.asarray(b))


def test_variants_and_rows_are_listed_for_the_ui():
    from visionhousing.api.alternatives import load_settings
    from visionhousing.engine.variants import load_variants

    known = load_variants()
    rows = {
        str(r.get("variant") or r.get("id")): r
        for body in load_settings()["reforms"].values()
        for r in body["rows"]
    }
    for name, st in (
        ("nc_adu_census_2020_population", "NC"),
        ("wa_missing_middle_census_2020_population", "WA"),
        ("wa_parking_census_2020_population", "WA"),
    ):
        assert name in known and not known[name].overrides
        assert rows[name]["states"] == [st]
    assert rows["tod_fee_into_proforma"]["kind"] == "package_option"
    assert rows["tod_fee_into_proforma"]["option"] == {"fee_into_tod": True}


def test_estimate_table_never_holds_a_cost_factor_column():
    for st in ("NC", "WA"):
        table = se.read_table(PACKS / st)
        if table is not None:
            assert "cost_factor" not in table.columns
    assert "cost_factor" not in se.COLUMNS
    assert Path(se.__file__).name == "state_estimates.py"
