"""County screen: growth parts, growth rank, rank band, cross-check, lines, CSV and weight report.

Every input file below is made up here in its publisher's exact layout (column
names, quoting, special codes), with numbers small enough to work out by hand.
No real data is stored.
"""

from __future__ import annotations

import ast
import csv
import gzip
import importlib
import io
import json
import re
import types
import zipfile
from pathlib import Path

import pytest
import yaml

from visionhousing.context import build as ctx_build
from visionhousing.context.build import BuildInputs
from visionhousing.context.indicators import acs, migration
from visionhousing.context.indicators import screen as scr
from visionhousing.context.schema import REGISTRY_PATH, check_row, load_registry, load_settings
from visionhousing.context.store import payload
from visionhousing.context.wording import banned_hits, scan_payload
from visionhousing.ledger.loader import ROOT

STATE, FIPS = "VT", "50"
COUNTIES = ("50001", "50003", "50005", "50007")
# July 1 populations 2020..2025 and yearly (2021..2025) net domestic, net international.
POP = {
    "50001": ([1000, 1010, 1020, 1030, 1040, 1100], 18, 2),
    "50003": ([2000, 2000, 2000, 2000, 2000, 2000], -3, 1),
    "50005": ([500, 498, 496, 494, 492, 490], -2, 0),
    "50007": ([800, 805, 810, 815, 820, 840], 7, 1),
}
# Mid-March paid jobs (2018, 2023, the 2023 noise flag).
JOBS = {
    "50001": (400, 500, "G"),
    "50003": (1000, 1000, "G"),
    "50005": (300, 240, "H"),
    "50007": (600, 0, "D"),  # withheld in 2023
}
# Homes in 2020 and units authorized each year 2021..2025 (1-unit, 5+).
HOMES = {"50001": 400, "50003": 1000, "50005": 250, "50007": 300}
PERMITS = {"50001": (10, 2), "50003": (5, 0), "50005": (0, 0), "50007": (6, 0)}
# Median home value and its annotation (a top-coded one has no margin).
VALUE = {"50001": (200000, ""), "50003": (300000, ""), "50005": (150000, ""),
         "50007": (2000000, "2,000,000+")}  # fmt: skip


# ------------------------------------------------------------------ fixture files


def _write_pep(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    years = range(2020, 2026)
    head = ["SUMLEV", "REGION", "DIVISION", "STATE", "COUNTY", "STNAME", "CTYNAME"]
    head += [f"POPESTIMATE{y}" for y in years]
    comps = ("BIRTHS", "DEATHS", "NATURALCHG", "INTERNATIONALMIG", "DOMESTICMIG")
    for comp in comps:
        head += [f"{comp}{y}" for y in years[1:]]
    rows = []
    for geoid, (pops, dom, intl) in POP.items():
        rec = {"SUMLEV": "050", "REGION": "1", "DIVISION": "1", "STATE": geoid[:2],
               "COUNTY": geoid[2:], "STNAME": "Vermont", "CTYNAME": f"County {geoid}"}  # fmt: skip
        for y, p in zip(years, pops, strict=True):
            rec[f"POPESTIMATE{y}"] = p
        for y in years[1:]:
            rec |= {f"BIRTHS{y}": 0, f"DEATHS{y}": 0, f"NATURALCHG{y}": 0,
                    f"INTERNATIONALMIG{y}": intl, f"DOMESTICMIG{y}": dom}  # fmt: skip
        rows.append(rec)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=head, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    path = folder / "co-est2025-alldata.csv"
    path.write_text(buf.getvalue(), encoding="latin-1")
    return path


SIZE_COLS = ["n<5", "n5_9", "n10_19", "n20_49", "n50_99", "n100_249", "n250_499", "n500_999",
             "n1000", "n1000_1", "n1000_2", "n1000_3", "n1000_4"]  # fmt: skip


def _cbp_text(year: int) -> str:
    head = ["fipstate", "fipscty", "naics", "emp_nf", "emp", "qp1_nf", "qp1", "ap_nf", "ap",
            "est", *SIZE_COLS]  # fmt: skip
    if year == 2018:
        head += ["censtate", "cencty"]
    lines = [",".join(f'"{h}"' for h in head)]

    def row(st, co, naics, flag, emp):
        cells = [f'"{st}"', f'"{co}"', f'"{naics}"', f'"{flag}"', str(emp), '"G"', "1", '"G"',
                 "4", "10", "6", "4"] + ['"N"'] * 11  # fmt: skip
        if year == 2018:
            cells += ['"13"', f'"{co}"']
        return ",".join(cells)

    for geoid, (e18, e23, flag23) in JOBS.items():
        emp, flag = (e18, "G") if year == 2018 else (e23, flag23)
        lines.append(row(geoid[:2], geoid[2:], "------", flag, emp))
        lines.append(row(geoid[:2], geoid[2:], "23----", "H", 7))  # a sector row: not read
    lines.append(row(FIPS, "999", "------", "G", 99999))  # statewide row: not read
    lines.append(row("33", "001", "------", "G", 5555))  # another state: not read
    return "\n".join(lines) + "\n"


def _write_cbp(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for year in (2018, 2023):
        with zipfile.ZipFile(folder / f"cbp{year % 100:02d}co.zip", "w") as zf:
            zf.writestr(f"cbp{year % 100:02d}co.txt", _cbp_text(year))


def _gz_csv(path: Path, head: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    path.write_bytes(gzip.compress(buf.getvalue().encode("utf-8"), mtime=0))


def _write_pack(pack: Path) -> None:
    _gz_csv(
        pack / "counties.csv.gz",
        ["geoid", "name", "population", "housing_units", "housing_units_2020"],
        [[g, f"County {g[2:]}", 1, 1, h] for g, h in HOMES.items()],
    )
    rows = []
    for g, (one, five) in PERMITS.items():
        for y in range(2019, 2026):
            rows.append([g, y, one, 0, 0, five, 1 if y == 2022 else 0])
    _gz_csv(
        pack / "permits_county_year.csv.gz",
        ["county", "year", "units_1", "units_2", "units_3_4", "units_5plus", "imputed"],
        rows,
    )


def _write_fmr(raw: Path) -> None:
    folder = raw / "afford"
    folder.mkdir(parents=True, exist_ok=True)
    lines = ["county,town_code,hud_area_code,hud_area_name,town,fmr_0,fmr_1,fmr_2,fmr_3,fmr_4"]
    towns = {"50001": [1000, 1200], "50003": [1500], "50005": [900], "50007": [2000]}
    for g, rents in towns.items():
        for i, r in enumerate(rents):
            lines.append(f'{g},{i:05d},A{i},"Area {i}",Town {i},1,1,{r:.1f},1,1')
    (folder / "hud_fmr_fy2027_50.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_acs(raw: Path) -> None:
    folder = raw / acs.FOLDER / str(acs.VINTAGE)
    folder.mkdir(parents=True, exist_ok=True)
    head = ["GEO_ID", "B25077_001E", "B25077_001M", "B25077_001EA", "B25077_001MA",
            "B25003_002E", "B25003_002M"]  # fmt: skip
    body = [[f"0500000US{g}", str(v), "-555555555" if a else "5000", a, "", "300", "20"]
            for g, (v, a) in VALUE.items()]  # fmt: skip
    (folder / f"{FIPS}_county_1.json").write_text(json.dumps([head, *body]), encoding="utf-8")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A made-up state: downloads in ``raw/``, a pack in ``packs/VT``; no real fallbacks."""
    raw = tmp_path / "raw"
    _write_pep(raw / migration.RAW_SUBDIR)
    _write_cbp(raw / "employers")
    _write_fmr(raw)
    _write_acs(raw)
    _write_pack(tmp_path / "packs" / STATE)
    nowhere = tmp_path / "nowhere"
    monkeypatch.setattr(scr, "FALLBACK_RAW", nowhere)
    monkeypatch.setattr(migration, "FALLBACK_RAW", nowhere)
    monkeypatch.setattr(acs, "RAW_ROOT", nowhere)
    monkeypatch.setattr(ctx_build, "PACKS", tmp_path / "packs")
    return tmp_path


def _inputs(world: Path) -> BuildInputs:
    return BuildInputs(
        STATE, world / "raw", world / "packs" / STATE, load_settings(), load_registry()
    )


def _rows(world: Path) -> dict[tuple[str, str], dict]:
    out = scr.build(_inputs(world), scr.INDICATORS)
    return {(r["indicator"], r["geoid"]): r for r in out.county}


# ------------------------------------------------------------------ pure maths


def test_percentile_ranks_share_the_middle_on_ties():
    pct = scr.percentile_ranks({"a": 1.0, "b": 2.0, "c": 2.0, "d": 5.0})
    assert pct == {"a": 0.0, "b": 0.5, "c": 0.5, "d": 1.0}
    assert scr.percentile_ranks({"a": 3.0}) == {"a": 0.5}


def test_rank_high_first_gives_ties_the_higher_place():
    assert scr.rank_high_first({"a": 0.9, "b": 0.5, "c": 0.5, "d": 0.1}) == {
        "a": 1, "b": 2, "c": 2, "d": 4}  # fmt: skip


def test_growth_combines_standardised_parts_and_reports_the_band():
    parts = {
        "population": {"a": 0.03, "b": 0.01, "c": 0.02, "d": 0.00},
        "jobs": {"a": 0.10, "b": 0.30, "c": 0.20},  # d has no jobs value
        "permits": {"a": 1.0, "b": 2.0, "c": 3.0, "d": 4.0},
    }
    g = scr.growth(parts, {"population": 1, "jobs": 1, "permits": 1})
    assert g.missing == {"d": ("jobs",)}
    assert g.of == 3
    # Percentile ranks over the three complete counties only.
    assert g.pct["population"] == {"a": 1.0, "b": 0.0, "c": 0.5}
    assert g.composite["c"] == pytest.approx((0.5 + 0.5 + 1.0) / 3)
    assert g.composite["a"] == pytest.approx((1.0 + 0.0 + 0.0) / 3)
    assert g.rank == {"c": 1, "b": 2, "a": 3}
    for k in g.rank:
        lo, hi = g.rank_band[k]
        assert lo <= g.rank[k] <= hi
        clo, chi = g.composite_band[k]
        assert clo <= g.composite[k] <= chi
    # Leaving jobs out: a 0.5, b 0.25, c 0.75 (a 2nd); leaving permits out: all three tie at
    # 0.5 and share rank 1. So a's band runs from 1 to 3: its rank leans on the weights.
    assert g.rank_band["a"] == (1, 3)
    assert g.rank_band["c"] == (1, 1)


def test_raw_spread_does_not_weigh_a_part_more():
    # Multiplying one part's values by 1,000 changes nothing: only the order counts.
    base = {"population": {"a": 1.0, "b": 2.0, "c": 3.0}, "jobs": {"a": 3.0, "b": 1.0, "c": 2.0},
            "permits": {"a": 2.0, "b": 3.0, "c": 1.0}}  # fmt: skip
    wide = {**base, "permits": {k: 1000 * v for k, v in base["permits"].items()}}
    w = {"population": 1, "jobs": 1, "permits": 1}
    assert scr.growth(base, w).composite == scr.growth(wide, w).composite


def test_spearman():
    assert scr.spearman({"a": 1, "b": 2, "c": 3}, {"a": 10, "b": 20, "c": 30}) == pytest.approx(1)
    assert scr.spearman({"a": 1, "b": 2, "c": 3}, {"a": 3, "b": 2, "c": 1}) == pytest.approx(-1)
    assert scr.spearman({"a": 1}, {"a": 1}) is None


# ------------------------------------------------------------------ the builder


def test_parts_are_worked_out_by_hand(world):
    rows = _rows(world)
    pop = rows[("scr_population_change_rate", "50001")]
    assert pop["value"] == pytest.approx((1100 / 1000) ** (1 / 5) - 1)
    assert pop["period"] == "2020-2025" and pop["n"] == 1000
    net = rows[("scr_net_migration_rate_5y", "50001")]
    assert net["value"] == pytest.approx(1000 * 5 * (18 + 2) / 1000)
    jobs = rows[("scr_jobs_change_rate", "50001")]
    assert jobs["value"] == pytest.approx((500 / 400) ** (1 / 5) - 1)
    assert jobs["period"] == "2018-2023" and jobs["source_ids"] == "cbp_county"
    permits = rows[("scr_permits_per_1000_homes", "50001")]
    assert permits["value"] == pytest.approx(1000 * 5 * 12 / 400)  # 2021-2025 only
    assert permits["period"] == "2021-2025"
    assert rows[("scr_permits_per_1000_homes", "50005")]["value"] == 0


def test_withheld_jobs_stay_withheld_and_leave_the_county_unranked(world):
    rows = _rows(world)
    jobs = rows[("scr_jobs_change_rate", "50007")]
    assert jobs["value"] is None and jobs["value_state"] == "suppressed"
    rank = rows[("scr_growth_rank", "50007")]
    assert rank["value"] is None and rank["value_state"] == "missing"
    assert ("scr_jobs_change_rate", "33001") not in rows  # another state's row is not read
    ranked = [rows[("scr_growth_rank", g)]["value"] for g in COUNTIES[:3]]
    assert sorted(ranked) == [1.0, 2.0, 3.0]


def test_growth_rows_rebuild_from_the_part_rows(world):
    rows = _rows(world)
    cfg = scr.load_screen_settings()
    parts = {
        p: {g: rows[(ind, g)]["value"] for g in COUNTIES if rows[(ind, g)]["value"] is not None}
        for p, ind in scr._part_indicators(cfg).items()
    }
    g = scr.growth(parts, scr._default_weights(cfg))
    for geoid, comp in g.composite.items():
        row = rows[("scr_growth_composite", geoid)]
        assert row["value"] == pytest.approx(comp)
        assert (row["low"], row["high"]) == pytest.approx(g.composite_band[geoid])
        rank = rows[("scr_growth_rank", geoid)]
        assert rank["value"] == g.rank[geoid]
        assert (rank["low"], rank["high"]) == tuple(float(x) for x in g.rank_band[geoid])
        assert row["n"] is None  # a rank is not a count: never withheld for a small state


def test_fmr_cross_check_uses_the_town_median_and_skips_top_coded_values(world):
    rows = _rows(world)
    two = rows[("scr_fmr_two_bedroom_yield", "50001")]
    assert two["value"] == pytest.approx(12 * 1100 / 200000)  # median of 1,000 and 1,200
    assert two["source_ids"] == "hud_fmr_county;acs5_context_2024"
    top = rows[("scr_fmr_two_bedroom_yield", "50007")]
    assert top["value"] is None and top["value_state"] == "missing"


def test_every_row_meets_the_contract(world):
    reg = load_registry()
    out = scr.build(_inputs(world), scr.INDICATORS)
    assert out.state == [] and out.tract == [] and out.flows == []
    for r in out.county:
        check_row({**r, "level": "county"}, reg.indicators[r["indicator"]])


def test_us_gets_no_rows_and_nothing_fetched_says_so(world, tmp_path):
    inputs = _inputs(world)
    us = BuildInputs("US", inputs.raw, None, inputs.settings, inputs.registry)
    assert scr.build(us, scr.INDICATORS).county == []
    empty = BuildInputs(STATE, tmp_path / "empty", None, inputs.settings, inputs.registry)
    with pytest.raises(FileNotFoundError, match="screen fetch"):
        scr.build(empty, scr.INDICATORS)


def test_a_missing_part_leaves_the_rank_unbuilt(world, tmp_path):
    inputs = _inputs(world)
    no_pack = BuildInputs(STATE, inputs.raw, tmp_path / "no-pack", inputs.settings,
                          inputs.registry)  # fmt: skip
    ids = {r["indicator"] for r in scr.build(no_pack, scr.INDICATORS).county}
    assert "scr_permits_per_1000_homes" not in ids
    assert "scr_growth_rank" not in ids and "scr_growth_composite" not in ids
    assert "scr_jobs_change_rate" in ids


# ------------------------------------------------------------------ the screen


@pytest.fixture
def built(world, monkeypatch):
    """A full context build of the made-up state.

    Builders other than the screen and migration are replaced by stubs, so the
    test does not depend on their files.
    """
    real = importlib.import_module

    def stub(name):
        if name.endswith((".screen", ".migration")):
            return real(name)

        def build(inputs, ids):
            raise FileNotFoundError("not in this test")

        return types.SimpleNamespace(build=build)

    monkeypatch.setattr(ctx_build, "importlib", types.SimpleNamespace(import_module=stub))
    root = world / "context"
    manifest = ctx_build.build(STATE, raw=world / "raw", root=root, built_on="2026-11-27")
    assert {i for i in scr.INDICATORS if i != "scr_fmr_two_bedroom_yield"} <= set(
        manifest["indicators"]
    )
    return root


def test_screen_table_cells_ranks_bins_and_band(built):
    t = scr.screen_table(STATE, root=built)
    assert t["status"] == "ok" and t["feeds_model"] is False
    assert "acs_home_value_to_family_income" in t["not_built"]  # its builder was stubbed
    assert "emp_bds_large_firm_jobs_share" not in t["columns"]  # optional, not built
    by = {r["geoid"]: r["cells"] for r in t["rows"]}
    first = next(g for g, c in by.items() if c["scr_growth_rank"]["value"] == 1)
    cell = by[first]["scr_growth_rank"]
    assert re.fullmatch(r"rank 1-\d of 3", cell["band"])
    assert set(cell["parts"]) == {"population", "jobs", "permits"}
    assert cell["bin"] == 4  # rank 1 is coloured as the highest (reversed scale)
    assert by["50007"]["scr_growth_rank"]["missing_parts"] == ["jobs"]
    assert by["50007"]["scr_growth_rank"]["bin"] is None  # grey, never the lowest bin
    pop = by["50001"]["scr_population_change_rate"]
    assert pop["rank"] == 1 and pop["of"] == 4 and pop["bin"] == 4


def test_csv_equals_the_api(built):
    t = scr.screen_table(STATE, root=built)
    reply = payload(STATE, root=built)
    rows = list(csv.DictReader(io.StringIO(scr.to_csv(t))))
    assert [r["geoid"] for r in rows] == sorted(COUNTIES)
    for ident in t["columns"]:
        col = reply["values"]["county"][ident]
        api = dict(zip(col["geoid"], zip(col["value"], col["rank"], strict=True), strict=True))
        for r in rows:
            value, rank = api[r["geoid"]]
            got = r[f"{ident}.value"]
            want = None if value is None else pytest.approx(value)
            assert (float(got) if got else None) == want
            assert (int(r[f"{ident}.rank"]) if r[f"{ident}.rank"] else None) == rank


def test_lines_never_count_n_a_as_yes(built):
    t = scr.screen_table(STATE, root=built)
    line = next(ln for ln in t["lines"] if ln["id"] == "growth_rank_upper_half")
    assert line["by_county"]["50007"] == {"result": "n/a", "why": "no value"}
    assert sum(line["counts"].values()) == len(COUNTIES)
    missing = next(ln for ln in t["lines"] if ln["id"] == "rent_to_income_at_most_30")
    assert missing["counts"] == {"yes": 0, "no": 0, "n/a": 4}  # not built here: all n/a
    assert t["funnel"][0]["counties"] == 0


def test_line_result_reads_ranges_and_caps():
    line = {"at_most": 0.30}
    obs = {"value_state": "observed", "label": ""}

    def res(cell, ln=line, of=0):
        return scr.line_result(cell, ln, of)["result"]

    assert res({**obs, "value": 0.2, "low": 0.1, "high": 0.29}) == "yes"
    assert res({**obs, "value": 0.4, "low": 0.31, "high": 0.5}) == "no"
    crossing = scr.line_result({**obs, "value": 0.28, "low": 0.25, "high": 0.32}, line, 0)
    assert crossing == {"result": "n/a", "why": "the range crosses the line"}
    capped = {**obs, "label": "at_least", "value": 0.2}
    assert scr.line_result(capped, line, 0)["result"] == "n/a"
    assert scr.line_result({**capped, "value": 0.5}, line, 0)["result"] == "no"
    gap = {"value": None, "value_state": "suppressed"}
    assert scr.line_result(gap, line, 0)["result"] == "n/a"
    half = {"at_most": "upper_half"}
    assert res({**obs, "value": 3.0, "low": 2.0, "high": 3.0}, half, 7) == "yes"
    assert res({**obs, "value": 3.0, "low": 2.0, "high": 4.0}, half, 7) == "n/a"


def test_weight_sensitivity_report(built):
    rep = scr.weight_sensitivity(STATE, root=built)
    cfg = scr.load_screen_settings()
    assert rep["status"] == "ok" and rep["counties_ranked"] == 3
    assert rep["not_ranked"] == {"50007": ["jobs"]}
    alt_ids = [a["id"] for a in cfg["growth"]["alternatives"]]
    assert [a["id"] for a in rep["alternatives"]] == alt_ids
    for a in rep["alternatives"]:
        assert set(a["rank"]) == set(rep["default_rank"])
        assert -1 <= a["spearman_with_default"] <= 1
    # The leave-one-out alternatives reproduce the band printed beside each rank.
    loo = [a for a in rep["alternatives"] if a["id"].startswith("without_")]
    for geoid, (lo, hi) in rep["rank_band_leave_one_out"].items():
        seen = [rep["default_rank"][geoid]] + [a["rank"][geoid] for a in loo]
        assert (min(seen), max(seen)) == (lo, hi)
        lo_all, hi_all = rep["rank_range_all_weights"][geoid]
        assert lo_all <= lo and hi <= hi_all


def test_screen_and_report_words_are_clean(built):
    t = scr.screen_table(STATE, root=built)
    rep = scr.weight_sensitivity(STATE, root=built)
    assert scan_payload(t) == []
    assert scan_payload(rep) == []
    assert "cap rate" not in json.dumps({k: v for k, v in t.items() if k != "definitions"}).lower()


def test_not_built_state(tmp_path):
    assert scr.screen_table("WY", root=tmp_path)["status"] == "not_built"
    assert scr.weight_sensitivity("WY", root=tmp_path)["status"] == "not_built"


# ------------------------------------------------------------------ settings and registry


def test_settings_match_the_registry():
    cfg = scr.load_screen_settings()
    reg = load_registry(REGISTRY_PATH)
    assert set(scr.INDICATORS) == set(reg.by_module["visionhousing.context.indicators.screen"])
    for ident in cfg["columns"]:
        assert ident in reg.indicators, ident
    for line in cfg["lines"]:
        assert line["indicator"] in cfg["columns"]
    assert scr._default_weights(cfg) == {"population": 1, "jobs": 1, "permits": 1}
    periods = cfg["periods"]
    ind = reg.indicators
    assert ind["scr_population_change_rate"].period.startswith(
        f"July {periods['population'][0]} to July {periods['population'][1]}"
    )
    jobs = f"{periods['jobs'][0]} to mid-March {periods['jobs'][1]}"
    assert jobs in ind["scr_jobs_change_rate"].period
    assert ind["scr_permits_per_1000_homes"].period == "{}-{}".format(*periods["permits"])
    assert f"FY{periods['fmr_fiscal_year']}" in ind["scr_fmr_two_bedroom_yield"].period


def test_titles_never_say_cap_rate_or_institutional():
    reg = load_registry(REGISTRY_PATH)
    for ident in scr.INDICATORS:
        entry = reg.indicators[ident]
        assert "cap rate" not in entry.title.lower() and "institutional" not in entry.title.lower()
    assert reg.indicators["acs_gross_rent_yield"].title == "Gross rent yield"
    assert reg.indicators["scr_fmr_two_bedroom_yield"].caveat.startswith("Not a cap rate")
    assert reg.indicators["scr_fmr_two_bedroom_yield"].label == "proxy"


def test_screen_yaml_words_are_clean():
    data = yaml.safe_load(scr.SCREEN_PATH.read_text(encoding="utf-8"))
    texts = [ln["words"] for ln in data["lines"]] + [ln["reason"] for ln in data["lines"]]
    texts += [a["label"] for a in data["growth"]["alternatives"]]
    for text in texts:
        assert banned_hits(text) == [], text


def test_bad_weights_are_refused(tmp_path):
    data = yaml.safe_load(scr.SCREEN_PATH.read_text(encoding="utf-8"))
    data["growth"]["parts"][0]["weight"] = 0
    bad = tmp_path / "screen.yaml"
    bad.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="positive"):
        scr.load_screen_settings(bad)


# ------------------------------------------------------------------ fetch, wall, Makefile


class _FakeClient:
    def __init__(self):
        self.urls = []

    def download(self, url, dest):
        self.urls.append(url)
        Path(dest).write_bytes(b"zip")


def test_fetch_downloads_the_two_jobs_files(tmp_path):
    client = _FakeClient()
    paths = scr.fetch(tmp_path, client=client)
    assert [p.name for p in paths] == ["cbp18co.zip", "cbp23co.zip"]
    assert all(p.parent == tmp_path / "employers" for p in paths)
    assert client.urls == [
        "https://www2.census.gov/programs-surveys/cbp/datasets/2018/cbp18co.zip",
        "https://www2.census.gov/programs-surveys/cbp/datasets/2023/cbp23co.zip",
    ]
    scr.fetch(tmp_path, client=client)  # already there: nothing fetched again
    assert len(client.urls) == 2


def test_screen_imports_nothing_from_the_model():
    tree = ast.parse(Path(scr.__file__).read_text(encoding="utf-8"))
    names = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    names += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    model = ("engine", "scenarios", "baseline", "sensitivity", "ledger.sampling", "proforma")
    assert not [n for n in names if any(n.startswith(f"visionhousing.{m}") for m in model)]


def test_make_context_fetches_then_builds():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    block = text.split("\ncontext:", 1)[1].split("\n\n", 1)[0]
    order = [
        # The keyless fetches first; the two ACS lines (need a key, may fail) after them.
        "visionhousing.context.indicators.migration fetch",
        "visionhousing.context.indicators.employers fetch",
        "visionhousing.context.indicators.screen fetch",
        "visionhousing.context.indicators.acs fetch --state $(STATE)",
        "visionhousing.context.indicators.acs fetch --state US",
        "visionhousing context build --state $(STATE)",
        "visionhousing context build --state US",
    ]
    at = [block.index(s) for s in order]
    assert at == sorted(at)
    # The key file is passed only when it exists (a clean checkout has none).
    assert "$(ENV_FILE)" in block
    assert "ENV_FILE := $(if $(wildcard .env),--env-file .env,)" in text
