"""Small data fixes, each checked on fixtures.

HUD crawl delay, New England income limits by town, Fair Market Rents,
subcounty population vintage and recoded towns, top-coded medians, impossible margins,
award-list names, negative atlas capacities and the dated input rows of two add-on files.

All on fixtures; nothing here reads the network or a real pack.
"""

from __future__ import annotations

import urllib.request

import numpy as np
import pandas as pd
import pytest

from tests.pack_fakes import FileServer, client
from tests.test_affordability import _il_rows, make_xlsx
from visionhousing.data.registry import load_registry
from visionhousing.data.sources import affordability as src
from visionhousing.data.sources import munstats, phfa
from visionhousing.features import acs as acs_fx
from visionhousing.features import affordability as af
from visionhousing.features import pipeline_local

# --------------------------------------------------------------------------- crawl delay


class _Recorder:
    """An opener that records the hosts it was asked for and answers nothing useful."""

    def __init__(self):
        self.hosts: list[str] = []

    def open(self, request, timeout=None):
        self.hosts.append(urllib.request.urlparse(request.full_url).hostname)
        return "ok"


class _Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_paced_opener_waits_the_hosts_delay_between_two_requests():
    inner, clock, waits = _Recorder(), _Clock(), []

    def sleep(seconds):
        waits.append(seconds)
        clock.now += seconds

    opener = src.PacedOpener(inner, {"www.huduser.gov": 10.0}, sleep=sleep, clock=clock)
    hud = urllib.request.Request("https://www.huduser.gov/portal/datasets/a.xlsx")
    other = urllib.request.Request("https://services.arcgis.com/x/query")
    opener.open(hud)  # first request: no wait
    clock.now += 3
    opener.open(hud)  # 3 s later: waits the other 7
    opener.open(other)  # another host is never paced
    opener.open(other)
    assert waits == [pytest.approx(7.0)]
    assert inner.hosts == ["www.huduser.gov"] * 2 + ["services.arcgis.com"] * 2


def test_hud_client_reads_the_delay_from_the_assumptions_and_wraps_once():
    assert src.crawl_delays()["www.huduser.gov"] == 10
    http = src.hud_client(client(FileServer({})))
    assert isinstance(http.opener, src.PacedOpener)
    assert http.opener.delays["www.huduser.gov"] == 10
    again = src.hud_client(http)
    assert again.opener is http.opener  # one pacing clock per client, not one per wrapper


# --------------------------------------------------------------------------- town codes


def test_income_limits_keep_new_england_town_codes_only():
    vt = src.read_income_limits(make_xlsx(_il_rows()), "VT")
    assert sorted(vt["town_code"]) == ["06550", "10675", "13300"]
    pa = src.read_income_limits(make_xlsx(_il_rows()), "PA")
    assert pa["town_code"].isna().all()
    assert src._fips_text(2500155500.0) == "2500155500"
    assert src._fips_text(500706550.0) == "0500706550"  # a number read from the sheet


def _limits(town: str, area: str, l50: float, county: str = "25017") -> dict:
    row = {
        "county": county,
        "town_code": town,
        "hud_area_code": area,
        "hud_area_name": f"area {area}",
        "town": f"town {town}",
        "median": l50 * 2,
    }
    row.update(
        {f"l{p}_{s}": l50 * p / 50 * (0.7 + 0.1 * s) for p in (30, 50, 80) for s in range(1, 9)}
    )
    return row


RAW = pd.DataFrame(
    [
        _limits("00001", "BOSTON", 85_700),
        _limits("00002", "LOWELL", 71_500),
        _limits("00003", "LOWELL", 71_500),
        _limits("00004", "LOWELL", 71_500),
        _limits("73405", "BOSTON", 85_700),  # recoded since 2020 (was 73440)
    ]
)
CROSSWALK = pd.DataFrame(
    {
        "tract": ["25017000100", "25017000200", "25017000300", "25017000300", "25017000400"],
        "county": ["25017"] * 5,
        "cousub": ["00001", "00002", "00003", "00001", "73440"],
        "housing_units_2020": [5000, 600, 300, 100, 2000],
    }
)
CHANGES = {("25017", "73405"): "73440"}


def test_new_england_county_takes_the_area_with_most_homes_not_most_towns(monkeypatch):
    monkeypatch.setattr(munstats, "code_changes", lambda *a, **k: CHANGES)
    table = af.income_limits_table(RAW, CROSSWALK)
    row = table.iloc[0]
    # Lowell has three of the five towns, but Boston holds 7,100 of the 8,000 homes
    assert row["hud_area_code"] == "BOSTON" and row["areas_in_county"] == 2
    assert row["area_basis"] == "most homes"
    assert row["homes_share_in_area"] == pytest.approx(7_100 / 8_000, abs=1e-4)
    # without a crosswalk the old rule (most towns) is used and named
    fallback = af.income_limits_table(RAW).iloc[0]
    assert fallback["hud_area_code"] == "LOWELL" and fallback["area_basis"] == "most towns"
    assert pd.isna(fallback["homes_share_in_area"])


def test_each_tract_takes_its_own_towns_area_through_the_2020_codes():
    tracts = af.income_limits_tract_table(RAW, CROSSWALK)
    assert tracts.empty is False
    by = tracts.set_index("tract")
    assert by.loc["25017000100", "hud_area_code"] == "BOSTON"
    assert by.loc["25017000200", "hud_area_code"] == "LOWELL"
    # split tract: 300 homes in a Lowell town, 100 in a Boston town
    assert by.loc["25017000300", "hud_area_code"] == "LOWELL"
    assert by.loc["25017000300", "areas_in_tract"] == 2
    assert by.loc["25017000300", "area_homes_share"] == pytest.approx(0.75)
    # the recoded town is found under its 2020 code (assumptions/zoning.yaml)
    assert by.loc["25017000400", "hud_area_code"] == "BOSTON"
    assert (by["homes_unmatched"] == 0).all()
    areas = af.income_limit_areas_table(RAW).set_index("hud_area_code")
    assert areas.loc["LOWELL", "towns"] == 3 and areas.loc["BOSTON", "l50_4"] == pytest.approx(
        RAW.loc[0, "l50_4"]
    )


def test_unmatched_towns_are_counted_not_given_an_area():
    pieces = CROSSWALK.assign(cousub=["00001", "99999", "00003", "00001", "73440"])
    tracts = af.income_limits_tract_table(RAW, pieces).set_index("tract")
    assert "25017000200" not in tracts.index  # its only town is not in HUD's file
    assert tracts.loc["25017000100", "homes_unmatched"] == 0


def test_outside_new_england_nothing_changes():
    pa = src.read_income_limits(make_xlsx(_il_rows()), "PA")
    table = af.income_limits_table(pa, CROSSWALK)
    assert "area_basis" not in table.columns  # the schema Testland and the engine read
    assert af.income_limit_areas_table(pa).empty
    assert af.income_limits_tract_table(pa, CROSSWALK).empty


def test_pack_tables_add_the_tract_join_only_where_a_county_spans_areas(monkeypatch):
    monkeypatch.setattr(munstats, "code_changes", lambda *a, **k: CHANGES)
    inputs = src.AffordInputs(income_limits=RAW)
    tables = {
        "tracts": pd.DataFrame({"geoid": CROSSWALK["tract"].unique()}),
        "counties": pd.DataFrame({"geoid": ["25017"]}),
        "tract_municipalities": CROSSWALK,
    }
    monkeypatch.setattr(af, "assisted_table", lambda *a, **k: pd.DataFrame())
    out = af.affordability_tables(inputs, tables, "25", [], settings={})
    assert {
        "afford_income_limits",
        "afford_income_limit_areas",
        "afford_income_limits_tract",
    } <= set(out)
    one_area = RAW[RAW["hud_area_code"] == "BOSTON"]
    out = af.affordability_tables(
        src.AffordInputs(income_limits=one_area), tables, "25", [], settings={}
    )
    assert "afford_income_limits_tract" not in out
    for table in ("afford_income_limit_areas", "afford_income_limits_tract", "afford_fmr"):
        for col in {"afford_income_limit_areas": af.income_limit_areas_table(RAW),
                    "afford_income_limits_tract": af.income_limits_tract_table(RAW, CROSSWALK),
                    "afford_fmr": af.fmr_table(_fmr_raw(), CROSSWALK)}[table].columns:  # fmt: skip
            unit, text = af.describe(table, col)
            assert unit and text


# --------------------------------------------------------------------------- Fair Market Rents


FMR_HEADER = [
    "stusps",
    "state",
    "hud_area_code",
    "countyname",
    "county_town_name",
    "metro",
    "hud_area_name",
    "fips",
    "pop2024",
    *(f"fmr_{k}" for k in range(5)),
]


def _fmr_rows() -> list[list]:
    return [
        FMR_HEADER,
        ["PA", "42", "METRO37980M37980", "Philadelphia County", "Philadelphia County", 1.0,
         "Philadelphia area", "4210199999", 1.5e6, 1400.0, 1550.0, 1800.0, 2200.0, 2500.0],
        ["MA", "25", "METRO14460MM1120", "Middlesex County", "Watertown city", 1.0,
         "Boston area", "2501773405", 35000.0, 2500.0, 2700.0, 3200.0, 3900.0, 4300.0],
    ]  # fmt: skip


def _fmr_raw() -> pd.DataFrame:
    return src.read_fmr(make_xlsx(_fmr_rows()), "MA")


def test_read_fmr_finds_columns_by_name_and_keeps_town_codes():
    pa = src.read_fmr(make_xlsx(_fmr_rows()), "PA")
    assert list(pa["county"]) == ["42101"] and pa["town_code"].isna().all()
    assert pa["fmr_1"].iloc[0] == 1550
    ma = _fmr_raw()
    assert list(ma["town_code"]) == ["73405"] and ma["fmr_2"].iloc[0] == 3200
    with pytest.raises(ValueError, match="missing columns"):
        src.read_fmr(make_xlsx([["stusps", "fips"], ["PA", "4210199999"]]), "PA")


def test_fmr_is_registered_for_fy2027_and_fetched_into_its_own_extract(tmp_path):
    reg = load_registry()
    row = reg["hud_fmr_county"]
    assert "2027" in row.vintage and src.FMR_FISCAL_YEAR == 2027
    url = row.url(fiscal_year=2027, fy2="27")
    assert url.endswith("/fmr2027/FY27_FMRs.xlsx")
    http = src.hud_client(client(FileServer({url: make_xlsx(_fmr_rows())})))
    path = src._fetch_fmr("PA", "42", tmp_path, http, None)
    assert path.name == "hud_fmr_fy2027_42.csv"
    table = af.fmr_table(pd.read_csv(path, dtype={"county": str, "town_code": str}))
    assert table.iloc[0]["fmr_1"] == 1550 and table.iloc[0]["area_basis"] == "one area"


def test_old_new_england_extract_without_town_codes_is_read_again(tmp_path):
    old = tmp_path / f"hud_il_fy{src.IL_FISCAL_YEAR}_50.csv"
    pd.DataFrame({"county": ["50007"], "hud_area_code": ["A"]}).to_csv(old, index=False)
    url = load_registry()["hud_income_limits"].url(yy=f"{src.IL_FISCAL_YEAR % 100:02d}")
    http = src.hud_client(client(FileServer({url: make_xlsx(_il_rows())})))
    path = src._fetch_il("VT", "50", tmp_path, http, None)
    assert "town_code" in pd.read_csv(path).columns


# --------------------------------------------------------------------------- population


def test_subcounty_population_is_vintage_2025():
    row = load_registry()["census_subcounty_pop"]
    assert munstats.POP_YEAR == 2025
    assert "sub-est2025_" in row.url_pattern and "2020-2025" in row.url_pattern
    assert row.vintage.startswith("Vintage 2025")


def test_recoded_towns_get_their_2020_codes_back():
    changes = munstats.code_changes()
    assert changes[("42003", "51794")] == "51696"  # Mount Lebanon, read by the law files
    assert changes[("25017", "73405")] == "73440"
    frame = pd.DataFrame({"county": ["42003", "42003"], "cousub": ["51794", "02184"]})
    assert list(munstats.to_2020_codes(frame)["cousub"]) == ["51696", "02184"]


# --------------------------------------------------------------------------- ACS


def _acs_raw() -> pd.DataFrame:
    """Two tracts and their county with every cell tract_features reads."""
    cells = set()
    for cell in (*acs_fx.SIMPLE.values(), *acs_fx.BEDROOM_CELLS.values(), *acs_fx._AGE_65):
        cells.add(cell)
    for group in acs_fx.SUMS.values():
        cells |= set(group)
    cells |= {"B25002_001", "B01001_001"}
    for table in (acs_fx.br.VALUE, acs_fx.br.RENT):
        cells |= {v[:-1] for v in table.variables()}
    rows = []
    for level, geoid in (("county", "42101"), ("tract", "42101000100"), ("tract", "42101000200")):
        row = {"level": level, "geoid": geoid}
        for c in cells:
            row[f"{c}E"], row[f"{c}M"] = 100.0, 10.0
        rows.append(row)
    frame = pd.DataFrame(rows)
    for c in acs_fx._AGE_65:  # 24 of 100 residents aged 65 or older
        frame[f"{c}E"], frame[f"{c}M"] = 2.0, 1.0
    top = frame["geoid"] == "42101000100"
    frame.loc[top, "B19013_001E"] = 250_001
    frame.loc[top, "B25064_001E"] = 3_501
    frame.loc[top, "B25031_003E"] = np.nan  # one-bedroom filled by the county ratio
    tiny = frame["geoid"] == "42101000200"
    frame.loc[tiny, "B01001_001E"] = 3  # three residents with a wide margin
    frame.loc[tiny, "B01001_001M"] = 0
    for c in acs_fx._AGE_65:
        frame.loc[tiny, f"{c}E"] = 0
        frame.loc[tiny, f"{c}M"] = 12
    return frame


def test_top_coded_medians_are_flagged_and_kept():
    t = acs_fx.tract_features(_acs_raw()).set_index("geoid")
    top = t.loc["42101000100"]
    assert top["median_household_income"] == 250_001  # the published value stays
    assert top["median_household_income_topcoded"] == 1
    assert top["median_gross_rent_topcoded"] == 1
    assert top["median_rent_b1_method"] == "county_ratio" and top["median_rent_b1_topcoded"] == 1
    assert top["median_home_value_topcoded"] == 0
    assert t.loc["42101000200", "median_household_income_topcoded"] == 0


def test_a_share_margin_above_one_is_left_blank():
    t = acs_fx.tract_features(_acs_raw()).set_index("geoid")
    assert pd.isna(t.loc["42101000200", "share_age_65plus_moe"])
    assert 0 < t.loc["42101000100", "share_age_65plus_moe"] <= 1


def test_pack_dictionary_describes_the_flags():
    from visionhousing.data import pack

    unit, text = pack._describe("tracts", "median_gross_rent_topcoded")
    assert unit == "flag" and "top code" in text


# --------------------------------------------------------------------------- awards, capacity


def test_award_list_date_lines_are_never_names():
    text = "\n".join(
        [
            "November 10, 2022",
            "Normandy Lofts",
            "12 King St.",
            "Shippensburg, PA 17257",
            "Cumberland County",
            "48 $1,315,000",
        ]
    )
    rows = phfa.parse_awards(text, 2022)
    assert list(rows["development"]) == ["Normandy Lofts"]
    assert rows["address"].iloc[0] == "12 King St."
    # an extract read before the fix: the date is blanked, never shown as a name
    old = pd.DataFrame(
        {
            "year": [2022],
            "development": ["November 10, 2022"],
            "city": ["X"],
            "county": ["42041"],
            "tract": [""],
            "units": [48],
            "lihtc_award": [1],
        }
    )
    assert pipeline_local.lihtc_table(old)["development"].iloc[0] == ""


def test_negative_atlas_capacity_is_kept_and_flagged():
    from visionhousing.features import ma_intake as ma_fx

    districts = pd.DataFrame(
        {
            "objectid": [1, 2],
            "municipality": ["Acton", "Acton"],
            "muni_id": [2, 2],
            "capacity_cleaned": [-432, 120],
            "geometry": ["", ""],
        }
    )
    lookup = pd.DataFrame({"key": ["ACTON"], "county": ["25017"], "cousub": ["00380"]})
    table, _ = ma_fx.districts_table(districts, lookup, [], read_on="2026-11-27")
    assert list(table["capacity_cleaned"]) == [-432, 120]  # the publisher's value stays
    assert list(table["capacity_cleaned_negative"]) == [1, 0]
    unit, text = ma_fx.describe("mbta_3a_districts", "capacity_cleaned_negative")
    assert unit == "flag" and "negative" in text


# --------------------------------------------------------------------------- input rows


def test_law_versions_cite_their_registry_sources():
    from visionhousing.law import tables as law_tables

    assert law_tables.version_sources("VT") == ["vt_acts_2026"]
    assert {"pa_hb2186", "pa_sb1346"} <= set(law_tables.version_sources("PA"))
    assert law_tables.version_sources("WY") == []


def test_atlas_pairing_file_carries_its_read_date(tmp_path):
    from visionhousing.data.sources import transit

    dest = tmp_path / "gtfs_atlas_56.csv"
    pd.DataFrame({"mdb_source_id": ["tl-a"]}).to_csv(dest, index=False)
    assert transit._atlas_cache_current(dest, ["tl-a"]) is False  # undated: read again
    pd.DataFrame({"mdb_source_id": ["tl-a"], "read_on": ["2026-11-27"]}).to_csv(dest, index=False)
    assert transit._atlas_cache_current(dest, ["tl-a"]) is True
