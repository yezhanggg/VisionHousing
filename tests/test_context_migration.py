"""Migration context: Census components of change and IRS tax-filer flows, on small made-up files.

The fixture files below copy the publishers' layouts exactly (column names, the
IRS special codes, ``-1`` for a removed cell, a byte-order mark, Latin-1 county
names) with made-up numbers, so every expected value can be worked out by hand.
No real data is stored here.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
import yaml

from visionhousing.context import build as ctx_build
from visionhousing.context.build import BuildInputs
from visionhousing.context.indicators import migration as mig
from visionhousing.context.schema import (
    REGISTRY_PATH,
    ThinData,
    check_flow,
    check_row,
    load_registry,
    load_settings,
)
from visionhousing.context.store import read_table
from visionhousing.context.wording import banned_hits

YEARS = range(2020, 2026)
COMP = ("BIRTHS", "DEATHS", "NATURALCHG", "INTERNATIONALMIG", "DOMESTICMIG")

# Place: (sumlev, state, county, name, populations 2020-2025, yearly counts by component)
PLACES = [
    (
        "040",
        "50",
        "000",
        "Vermont",
        [3000, 3010, 3030, 3060, 3100, 3150],
        {"BIRTHS": 30, "DEATHS": 32, "INTERNATIONALMIG": 5, "DOMESTICMIG": 37},
    ),
    (
        "050",
        "50",
        "001",
        "Addison County",
        [2000, 2008, 2020, 2040, 2070, 2100],
        {"BIRTHS": 20, "DEATHS": 22, "INTERNATIONALMIG": 3, "DOMESTICMIG": 21},
    ),
    (
        "050",
        "50",
        "003",
        "Bennington Cañada County",  # a Latin-1 byte, as in some IRS and Census years
        [1000, 1002, 1010, 1020, 1030, 1050],
        {"BIRTHS": 10, "DEATHS": 10, "INTERNATIONALMIG": 2, "DOMESTICMIG": 16},
    ),
    (
        "040",
        "33",
        "000",
        "New Hampshire",
        [5000, 5000, 5000, 5000, 5000, 5000],
        {"BIRTHS": 50, "DEATHS": 60, "INTERNATIONALMIG": 0, "DOMESTICMIG": 10},
    ),
]


def _census_file(path: Path) -> None:
    head = ["SUMLEV", "REGION", "DIVISION", "STATE", "COUNTY", "STNAME", "CTYNAME"]
    head += [f"POPESTIMATE{y}" for y in YEARS]
    head += [f"{c}{y}" for c in COMP for y in YEARS]
    head += [f"RDOMESTICMIG{y}" for y in YEARS if y > 2020]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(head)
    for sumlev, st, co, name, pops, counts in PLACES:
        row = [sumlev, "1", "1", st, co, "Vermont" if st == "50" else name, name, *pops]
        for c in COMP:
            for _year in YEARS:
                if c == "NATURALCHG":
                    row.append(counts["BIRTHS"] - counts["DEATHS"])
                else:
                    row.append(counts[c])
        for i, _ in enumerate(YEARS[1:], start=1):
            row.append(round(1000 * counts["DOMESTICMIG"] / ((pops[i - 1] + pops[i]) / 2), 6))
        w.writerow(row)
    path.write_bytes(out.getvalue().encode("latin-1"))


def _irs_rows(county: str, direction: str, *, latest: bool, small: bool = False) -> list[list]:
    """IRS rows for one county. ``small``: a county whose other-state cells were all removed."""
    st, co = county[:2], county[2:]
    name = "Addison County" if co == "001" else "Bennington County"
    if small:
        total, same, other, foreign = 45, 45, None, None
    else:
        total, same, other, foreign = (
            (300, 120, 150, 30) if direction == "in" else (250, 100, 130, 20)
        )
    rows = [
        ["96", "000", "VT", f"{name} Total Migration-US and Foreign", total, 2 * total, 15 * total],
        ["97", "000", "VT", f"{name} Total Migration-US", total - (foreign or 0), 0, 0],
        ["97", "001", "VT", f"{name} Total Migration-Same State", same, 2 * same, 10 * same],
    ]
    if other is not None:
        rows.append(["97", "003", "VT", f"{name} Total Migration-Different State", other, 0, 0])
    if foreign is not None:
        rows.append(["98", "000", "VT", f"{name} Total Migration-Foreign", foreign, 0, 0])
    rows.append([st, co, "VT", f"{name} Non-migrants", 900, 1750, 50000])
    if not latest:
        return rows
    if small:
        rows += [
            ["58", "000", "SS", "Other flows - Same State", 45, 70, 1700],
            ["59", "001", "DS", "Other flows - Northeast", -1, -1, -1],
            ["59", "007", "DS", "Other flows - West", -1, -1, -1],
        ]
        return rows
    partner = "003" if co == "001" else "001"
    rows += [
        ["50", partner, "VT", "neighbour", 80, 150, 4000],
        ["33", "011", "NH", "Hillsborough County", 60, 100, 3500],
        ["36", "061", "NY", "New York County", 40, 55, 5000],
        ["57", "001", "FR", "Foreign - Overseas", 30, 40, 900],
        ["58", "000", "SS", "Other flows - Same State", 40, 70, 1500],
        ["59", "000", "DS", "Other flows - Different State", 50, 80, 2000],
        ["59", "001", "DS", "Other flows - Northeast", 50, 80, 2000],
        ["59", "003", "DS", "Other flows - Midwest", -1, -1, -1],
        ["57", "009", "FR", "Foreign - Other flows", -1, -1, -1],
    ]
    return rows


def _irs_file(path: Path, direction: str, pair: str, *, bom: bool) -> None:
    own, other = ("y2", "y1") if direction == "in" else ("y1", "y2")
    head = [f"{own}_statefips", f"{own}_countyfips", f"{other}_statefips", f"{other}_countyfips"]
    head += [f"{other}_state", f"{other}_countyname", "n1", "n2", "agi"]
    latest = pair == mig.IRS_PAIRS[-1]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(head)
    for county, small in (("50001", False), ("50003", True)):
        for r in _irs_rows(county, direction, latest=latest, small=small):
            w.writerow([county[:2], county[2:], *r])
    text = out.getvalue()
    path.write_bytes((("﻿" if bom else "") + text).encode("utf-8"))


@pytest.fixture(autouse=True)
def _no_real_downloads(tmp_path, monkeypatch):
    """Never read the real download folder: the fallback points into the test's own folder."""
    monkeypatch.setattr(mig, "FALLBACK_RAW", tmp_path / "fallback")


@pytest.fixture
def raw(tmp_path) -> Path:
    folder = tmp_path / "raw" / mig.RAW_SUBDIR
    folder.mkdir(parents=True)
    _census_file(folder / "co-est2025-alldata.csv")
    for pair in mig.IRS_PAIRS:
        latest = pair == mig.IRS_PAIRS[-1]
        _irs_file(folder / f"countyinflow{pair}.csv", "in", pair, bom=latest)
        _irs_file(folder / f"countyoutflow{pair}.csv", "out", pair, bom=latest)
    return tmp_path / "raw"


def _inputs(raw: Path, state: str = "VT") -> BuildInputs:
    return BuildInputs(state, raw, None, load_settings(), load_registry())


def _ids() -> tuple[str, ...]:
    return load_registry().by_module["visionhousing.context.indicators.migration"]


def _by(rows, ident, geoid):
    hits = [r for r in rows if r["indicator"] == ident and r["geoid"] == geoid]
    assert len(hits) == 1, (ident, geoid, hits)
    return hits[0]


# ----------------------------------------------------------------- registry


def test_registry_entries_are_descriptive_context_only():
    reg = load_registry()
    ids = _ids()
    assert len(ids) >= 15 and all(i.startswith("mig_") for i in ids)
    for i in ids:
        ind = reg.indicators[i]
        assert ind.feeds_model is False and ind.group == "migration"
        for name, text in ind.text_fields.items():
            assert banned_hits(text, caveat=name == "caveat") == []
        if i.startswith("mig_irs"):
            assert "tax" in ind.title.lower()  # IRS values say "tax filers" / "tax returns"
            assert set(ind.sources) <= set(mig.IRS_SOURCES.values())
        else:
            assert ind.sources == (mig.COMPONENTS_SOURCE,)
    raw = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    for entry in raw["indicators"]:
        if entry["id"] in ("mig_irs_flow_returns", "mig_irs_flow_people"):
            assert entry["static"] is False  # flows stay in the local app


def test_sources_are_registered_public_domain_files():
    from visionhousing.data.registry import load_registry as sources

    src = sources()
    for ident in (mig.COMPONENTS_SOURCE, *mig.IRS_SOURCES.values()):
        assert "Public domain" in src[ident].licence
        assert src[ident].url_pattern.startswith(
            ("https://www2.census.gov/", "https://www.irs.gov/")
        )
    assert src["irs_soi_county_inflow"].url(pair="2324").endswith("countyinflow2324.csv")


# ----------------------------------------------------------------- Census


def test_components_read_by_name_with_latin1_names(raw):
    comps = mig.read_components(raw / mig.RAW_SUBDIR / "co-est2025-alldata.csv")
    assert set(comps) == {"50", "50001", "50003", "33"}
    assert comps["50003"].population[2025] == 1050
    assert comps["50"].counts["natural_change"][2025] == -2


def test_census_rates_by_hand_and_equal_to_the_publisher_rate(raw):
    rows = mig.build(_inputs(raw), _ids()).county
    # Addison: five-year domestic = 1,000 x (5 x 21) / 2,000 = 52.5
    assert _by(rows, "mig_domestic_rate_5y", "50001")["value"] == pytest.approx(52.5)
    assert _by(rows, "mig_domestic_rate_5y", "50001")["period"] == "2020-2025"
    # Latest: 1,000 x 21 / ((2,070 + 2,100) / 2) = the file's own RDOMESTICMIG2025
    latest = _by(rows, "mig_domestic_rate_latest", "50001")
    assert latest["value"] == pytest.approx(1000 * 21 / 2085)
    assert latest["period"] == "2024-2025"
    comps = mig.read_components(raw / mig.RAW_SUBDIR / "co-est2025-alldata.csv")
    published = 1000 * 21 / ((2070 + 2100) / 2)
    assert latest["value"] == pytest.approx(round(published, 6), abs=1e-6)
    assert comps  # read once more: the reader is pure
    # Natural change is births minus deaths: 5 x (20 - 22) / 2,000 x 1,000 = -5
    assert _by(rows, "mig_natural_change_rate_5y", "50001")["value"] == pytest.approx(-5.0)
    assert _by(rows, "mig_births_rate_5y", "50003")["value"] == pytest.approx(50.0)
    assert _by(rows, "mig_international_rate_5y", "50003")["n"] == 1000


def test_county_values_add_up_to_the_state_within_one_percent(raw):
    comps = mig.read_components(raw / mig.RAW_SUBDIR / "co-est2025-alldata.csv")
    gaps = mig.county_sum_gap(comps, "50")
    assert set(gaps) == {"births", "deaths", "natural_change", "international", "domestic"}
    assert max(gaps.values()) <= 0.01


def test_us_build_writes_state_rows_for_every_state(raw):
    out = mig.build(_inputs(raw, "US"), _ids())
    assert not out.county and not out.flows
    assert {r["geoid"] for r in out.state} == {"33", "50"}
    nh = _by(out.state, "mig_domestic_rate_5y", "33")
    assert nh["value"] == pytest.approx(1000 * 50 / 5000)
    assert all(r["indicator"].startswith("mig_") and "irs" not in r["indicator"] for r in out.state)


# ----------------------------------------------------------------- IRS


def test_removed_cells_are_withheld_never_zero(raw):
    flows = mig.read_irs(raw / mig.RAW_SUBDIR / "countyinflow2324.csv", "in", "50")
    small = flows["50003"]
    assert small.removed_parts == 2
    assert all(c.returns is None for k, c in small.pooled.items() if k != ("58", "000"))
    assert ("97", "003") not in small.totals  # the IRS dropped the other-state total row


def test_irs_county_values_by_hand(raw):
    rows = mig.build(_inputs(raw), _ids()).county
    big, small = "50001", "50003"
    returns_in = _by(rows, "mig_irs_returns_in", big)
    assert returns_in["value"] == 300 and returns_in["label"] == "floor"  # parts were removed
    assert _by(rows, "mig_irs_people_out", big)["value"] == 500
    ratio = _by(rows, "mig_irs_in_out_ratio", big)
    assert ratio["value"] == pytest.approx(300 / 250) and ratio["window"] == 1
    assert ratio["period"] == "2023-2024" and not ratio["thin"]
    # Net people per 1,000 first-year people: (600 - 500) / (1,750 stayers + 500 leavers)
    assert _by(rows, "mig_irs_net_people_rate", big)["value"] == pytest.approx(1000 * 100 / 2250)
    # Other state or abroad: (150 + 30) / 300 arrivals
    share = _by(rows, "mig_irs_other_state_share_in", big)
    assert share["value"] == pytest.approx(0.6) and not share.get("label")
    # Income per return: 15 x 300 thousand dollars / 300 returns = 15,000 dollars
    assert _by(rows, "mig_irs_agi_per_return_in", big)["value"] == pytest.approx(15000)
    # Pooled rows: same state 40 + other states 50 (the removed foreign row adds nothing)
    assert _by(rows, "mig_irs_pooled_share_in", big)["value"] == pytest.approx(90 / 300)
    # Five pairs: 5 x (600 - 500) per 1,000 people on the first pair's returns
    five = _by(rows, "mig_irs_net_people_rate_5pairs", big)
    assert five["value"] == pytest.approx(1000 * 500 / 2250)
    assert five["period"] == "2019-2024" and five["window"] == 5
    # The small county: every other-state cell removed -> the share is withheld, not zero
    gap = _by(rows, "mig_irs_other_state_share_in", small)
    assert gap["value"] is None and gap["value_state"] == "suppressed"


def test_a_thin_ratio_pools_earlier_pairs_and_shows_the_window(raw):
    rows = mig.build(_inputs(raw), _ids()).county
    # The small county's 45 leavers are above the 30-return rule: one pair is enough.
    assert _by(rows, "mig_irs_in_out_ratio", "50003")["window"] == 1
    reg = load_registry()
    ind = reg.indicators["mig_irs_in_out_ratio"]
    rule = ThinData(min_count=100, windows=(1, 2, 5))
    strict = ind.model_copy(update={"thin_data": rule})
    reg.indicators["mig_irs_in_out_ratio"] = strict
    inputs = BuildInputs("VT", raw, None, load_settings(), reg)
    row = _by(mig.build(inputs, _ids()).county, "mig_irs_in_out_ratio", "50003")
    assert row["window"] == 5 and row["period"] == "2019-2024"
    assert row["n"] == 5 * 45 and not row["thin"]


def test_flows_name_every_pair_once_and_top_flows_skip_withheld(raw):
    flows = mig.build(_inputs(raw), _ids()).flows
    returns = [r for r in flows if r["indicator"] == "mig_irs_flow_returns"]
    pairs = {(r["origin"], r["destination"]) for r in returns}
    assert len(pairs) == len(returns)
    # Pairs from the inflow file, then pairs only the outflow file names.
    assert ("50003", "50001") in pairs and ("50001", "50003") in pairs
    assert ("50001", "33011") in pairs and ("33011", "50001") in pairs
    top_in = mig.top_flows(flows, "50001", direction="in", k=2)
    assert [r["origin"] for r in top_in] == ["50003", "33011"]
    top_out = mig.top_flows(flows, "50001", direction="out", k=5)
    assert [r["destination"] for r in top_out] == ["50003", "33011", "36061"]
    withheld = [*flows, {**returns[0], "value": None, "value_state": "suppressed"}]
    assert len(mig.top_flows(withheld, "50001", direction="in", k=9)) == 3


def test_every_row_meets_the_contract(raw):
    reg = load_registry()
    out = mig.build(_inputs(raw), _ids())
    for row in out.county:
        check_row({**row, "level": "county"}, reg.indicators[row["indicator"]])
    for row in out.flows:
        check_flow(row, reg.indicators[row["indicator"]])
    for row in mig.build(_inputs(raw, "US"), _ids()).state:
        check_row({**row, "level": "state"}, reg.indicators[row["indicator"]])


def test_full_build_writes_the_sidecar(raw, tmp_path):
    reg = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    reg["indicators"] = [i for i in reg["indicators"] if i["id"].startswith("mig_")]
    path = tmp_path / "indicators.yaml"
    path.write_text(yaml.safe_dump(reg, allow_unicode=True), encoding="utf-8")
    root = tmp_path / "context"
    m = ctx_build.build("VT", raw=raw, root=root, registry_path=path, built_on="2026-11-27")
    assert m["missing"] == [] and "mig_irs_flow_returns" in m["indicators"]
    assert read_table(root / "VT" / "flows_county.csv.gz")
    us = ctx_build.build("US", raw=raw, root=root, registry_path=path, built_on="2026-11-27")
    assert {i for i in us["indicators"]} <= {i for i in m["indicators"]}
    rows = read_table(root / "VT" / "context_county.csv.gz")
    row = _by(rows, "mig_irs_returns_in", "50001")
    assert row["label"] == "floor" and row["value"] == "300"
    gap = _by(rows, "mig_irs_other_state_share_in", "50003")
    assert gap["value"] == "" and gap["value_state"] == "suppressed"


def test_unfetched_sources_are_listed_not_written(tmp_path):
    with pytest.raises(FileNotFoundError, match="fetch"):
        mig.build(_inputs(tmp_path / "empty"), _ids())


def test_census_alone_still_builds_and_irs_is_left_out(raw):
    for p in (raw / mig.RAW_SUBDIR).glob("county*flow2324.csv"):
        p.unlink()
    out = mig.build(_inputs(raw), _ids())
    assert out.county and not out.flows
    assert not any(r["indicator"].startswith("mig_irs") for r in out.county)


def test_fetch_uses_the_registry_addresses(tmp_path):
    seen = []

    class Fake:
        def download(self, url, dest):
            seen.append(url)
            Path(dest).write_text("x", encoding="utf-8")

    paths = mig.fetch(tmp_path, client=Fake())
    assert len(paths) == 1 + 2 * len(mig.IRS_PAIRS)
    assert seen[0].startswith("https://www2.census.gov/") and seen[0].endswith(
        "co-est2025-alldata.csv"
    )
    assert all(u.startswith("https://www.irs.gov/pub/irs-soi/county") for u in seen[1:])
    seen.clear()
    mig.fetch(tmp_path, client=Fake())
    assert seen == []  # files already there are kept
