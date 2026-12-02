"""The projection map's data files (``api.projection`` and ``ST/projection/`` in the export).

Synthetic fixtures only (Testland; the demo state for a second shape). Every number must be
the run's own: the yearly cells equal the run's ``annual`` block, the cumulative ranges are
the percentiles of each draw's running sum, and the pairs come from the paired draws.
"""

from __future__ import annotations

import json
from itertools import combinations

import numpy as np
import pytest

from visionhousing.api import projection as pj
from visionhousing.api.views import county_permit_years
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.explain.payload import pair_share
from visionhousing.export_static import (
    BENCHMARK_PACKAGE,
    effective_state_budget,
    export_static,
    projection_extra_for,
    projection_settings,
    read_saved,
    state_budget_for,
    state_over_budget,
)
from visionhousing.ledger.loader import ROOT

DRAWS = 200
TOL = 1e-6
B = list(BENCHMARK_PACKAGE)


@pytest.fixture(scope="module")
def package():
    return run("TL", B, seed=0, draws=DRAWS, use_cache=False)


@pytest.fixture(scope="module")
def adu():
    return run("TL", ["adu"], seed=0, draws=DRAWS, use_cache=False)


@pytest.fixture(scope="module")
def facts(adu):
    return {
        c: {"name": c, "housing_units": 40_000.0 + 1_000 * i} for i, c in enumerate(adu.county_ids)
    }


def _close(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return a.shape == b.shape and bool(np.all(np.abs(a - b) <= TOL))


def _rows(body, series_key, record_table):
    """The run record's table, rows in the projection file's county order."""
    idx = {g: i for i, g in enumerate(record_table["geoids"])}
    return {q: [record_table[q][idx[c]] for c in body["counties"]] for q in ("p10", "p50", "p90")}


@pytest.mark.parametrize("which", ["adu", "package"])
def test_yearly_cells_equal_the_runs_annual_block(which, adu, package, facts):
    result = adu if which == "adu" else package
    body = pj.scenario_payload(result, which, facts)
    record = json.loads(json.dumps(result.to_dict()["annual"]))
    for mine, theirs in (("baseline", "baseline"), ("added", "package"), ("total", "total")):
        want = _rows(body, mine, record[theirs]["counties"])
        for q in ("p10", "p50", "p90"):
            assert _close(body["series"][mine]["year"][q], want[q]), (mine, q)
    assert body["years"] == record["baseline"]["years"]
    assert body["run_id"].startswith(f"TL/{which}/") and body["as_of"] == result.as_of


def test_baseline_run_has_the_baseline_only(facts):
    base = run("TL", None, seed=0, draws=DRAWS, use_cache=False)
    body = pj.scenario_payload(base, "baseline", facts)
    assert set(body["series"]) == {"baseline"} and body["kind"] == "baseline"
    assert body["name"] == pj.BASELINE_NAME


def test_cumulative_is_the_per_draw_running_sum(adu, facts):
    body = pj.scenario_payload(adu, "adu", facts)
    series = adu.package_annual
    geo = list(series.counties.geoids)
    order = [geo.index(c) for c in body["counties"]]
    draws = np.asarray(series.county_draws)[order]
    want = np.percentile(np.cumsum(draws, axis=2), [10, 50, 90], axis=1)
    cum = body["series"]["added"]["cumulative"]
    for i, q in enumerate(("p10", "p50", "p90")):
        assert _close(cum[q], np.round(want[i], 3))
    # The first year's cumulative is the year itself; the last is the five-year total,
    # which the run's own five-year county records give.
    assert _close(
        np.asarray(cum["p50"])[:, 0], np.asarray(body["series"]["added"]["year"]["p50"])[:, 0]
    )
    five = [adu.package.counties[c].p50 for c in body["counties"]]
    assert np.allclose(np.asarray(cum["p50"])[:, -1], five, atol=1e-3)
    # Not a sum of yearly percentiles (that would be a different, wrong number).
    summed = np.asarray(body["series"]["added"]["year"]["p90"]).sum(axis=1)
    assert not _close(np.asarray(cum["p90"])[:, -1], summed)


def test_rate_and_percent_use_engine_values(adu, facts):
    body = pj.scenario_payload(adu, "adu", facts)
    added = body["series"]["added"]
    for i, c in enumerate(body["counties"]):
        stock = facts[c]["housing_units"]
        for h in range(len(body["years"])):
            p50 = added["year"]["p50"][i][h]
            assert abs(added["year"]["per_1000"][i][h] - round(1000 * p50 / stock, 3)) <= 1e-3
    a = np.asarray(adu.package_annual.county_draws)
    b = np.asarray(adu.baseline_annual.county_draws)
    geo = list(adu.package_annual.counties.geoids)
    i = geo.index(body["counties"][0])
    want = np.percentile(100 * a[i, :, 0] / b[i, :, 0], 50)
    assert abs(added["pct_of_baseline"]["year"][0][0] - round(want, 3)) <= TOL


def test_classes_match_permit_years(adu, facts):
    ctx = load_context("TL")
    history = county_permit_years(ctx, facts, adu)
    body = pj.scenario_payload(adu, "adu", facts)
    assert body["classes"]["per_1000"] == history["classes"]
    # The baseline's yearly class equals the permit-years projected class, county by county.
    by = {r["fips"]: i for i, r in enumerate(history["counties"])}
    proj = history["projected"]["counties"]
    for i, c in enumerate(body["counties"]):
        assert body["series"]["baseline"]["year"]["class"][i] == proj[by[c]]["class"]
        assert _close(body["series"]["baseline"]["year"]["per_1000"][i], proj[by[c]]["per_1000"])


def test_lean_keeps_every_number(adu, facts):
    full = pj.scenario_payload(adu, "adu", facts)
    lean = pj.scenario_payload(adu, "adu", facts, lean=True)
    assert (
        "shown" not in lean["series"]["added"]["year"]
        and "shown" in full["series"]["added"]["year"]
    )
    assert (
        lean["series"]["added"]["cumulative"]["p50"] == full["series"]["added"]["cumulative"]["p50"]
    )


def test_pairs_mirror_and_share_bounds(package):
    body = pj.pairs_payload(package, B)
    assert len(body["pairs"]) == 20  # the 10 benchmark pairs, both orders stored
    by = {(p["a"], p["b"]): p for p in body["pairs"]}
    assert set(by) == {o for x, y in combinations(B, 2) for o in ((x, y), (y, x))}
    geo = list(package.reforms["adu"].annual.counties.geoids)
    order = [geo.index(c) for c in body["counties"]]
    five = {k: np.asarray(package.reforms[k].annual.county_draws).sum(axis=2)[order] for k in B}
    for (a, b), ab in by.items():
        ba = by[(b, a)]
        assert [r["fips"] for r in ab["counties"]] == body["counties"]
        for r, q in zip(ab["counties"], ba["counties"], strict=True):
            assert 0.0 <= r["share"] <= 1.0 and 0.0 <= r["tie"] <= 1.0
            assert abs(r["share"] + q["share"] + r["tie"] - 1.0) <= 2e-4  # stored at 4 decimals
            assert r["tie"] == q["tie"]
            assert abs(r["p10"] + q["p90"]) <= TOL and abs(r["p50"] + q["p50"]) <= TOL
            assert abs(r["p90"] + q["p10"]) <= TOL
        cells = pj.pair_cells(five[a], five[b])
        assert _close([r["p50"] for r in ab["counties"]], np.round(cells["p50"], 3))
        assert _close([r["share"] for r in ab["counties"]], np.round(cells["a_more"], 4))
        # The state share is the explanation's own pair share (the existing compare path).
        share, _, _ = pair_share(package, a, b)
        assert abs(ab["state"]["share"] - round(share, 4)) <= TOL
        assert ab["paired"] is True


def test_pairs_are_the_paired_draws_of_runs_alone(package, adu):
    a = np.asarray(package.reforms["adu"].annual.county_draws)
    assert np.array_equal(a, np.asarray(adu.package_annual.county_draws))


def test_index_lists_models_years_ticks_and_history(package):
    models = [{"key": "adu", "kind": "reform", "name": "ADUs", "file": "adu.json"}]
    body = pj.index_payload(package, models, pairs=True, benchmarks_only=False)
    assert body["years"] == [2027, 2028, 2029, 2030, 2031]
    assert body["models"] == models and body["pairs"] == pj.PAIRS_FILE
    assert body["history"]["file"] == "permit-years.json"
    assert {s["reform"] for s in body["starts"]} == set(B)
    assert all(s["year"] == 2027 + int(s["start_delay_years"]) for s in body["starts"])
    assert [c["id"] for c in body["classes"]["per_1000"]] == ["q1", "q2", "q3", "q4"]
    assert set(body["classes"]) == {"per_1000", "units", "pct_baseline", "diff"}


def test_demo_state_payload_has_one_row_per_county():
    ctx = load_context("DM", folder=ROOT / "tests/fixtures/demo_state")
    res = run("DM", ["adu"], seed=0, draws=100, context=ctx, use_cache=False)
    body = pj.scenario_payload(res, "adu", {})
    assert len(body["counties"]) == len(res.county_ids)
    # No housing-unit count: no rate, class "nodata", never a made-up number.
    assert all(v is None for row in body["series"]["added"]["year"]["per_1000"] for v in row)
    assert all(v == "nodata" for row in body["series"]["added"]["year"]["class"] for v in row)


def test_settings_read_the_static_site_file(tmp_path):
    path = tmp_path / "s.yaml"
    path.write_text("projection:\n  benchmarks_only: [NC]\n  lean: [nc]\n  none: [WY]\n")
    assert projection_settings("NC", path) == ("benchmarks", True)
    assert projection_settings("WY", path) == ("no", False)
    assert projection_settings("PA", path) == ("all", False)


def test_export_writes_the_projection_files(tmp_path):
    out = tmp_path / "data"
    export_static(
        "TL", out, packs_dir=tmp_path / "packs", draws=100, tracts="no", explain="no",
        comparisons=False, context=False, projection="benchmarks",
    )  # fmt: skip
    folder = out / "TL" / "projection"
    index = read_saved(folder / "index.json")
    assert [m["key"] for m in index["models"]] == ["baseline", *B]
    assert not (folder / "package.json").exists() and index["benchmarks_only"] is True
    assert read_saved(out / "TL" / "index.json")["projection"] == "benchmarks"
    pairs = read_saved(folder / "pairs.json")
    assert len(pairs["pairs"]) == 20
    saved = read_saved(folder / "adu.json")
    record = read_saved(out / "TL" / "runs" / "adu.json")["annual"]
    want = _rows(saved, "added", record["package"]["counties"])
    assert _close(saved["series"]["added"]["year"]["p50"], want["p50"])
    assert saved["run_id"].endswith("/seed-0/draws-100")


@pytest.fixture(scope="module")
def full_export(tmp_path_factory):
    root = tmp_path_factory.mktemp("proj")
    out = root / "data"
    export_static(
        "TL", out, packs_dir=root / "packs", draws=100, tracts="no", explain="no",
        comparisons=False, context=False, projection="all",
    )  # fmt: skip
    return out, root / "packs"


def test_live_route_serves_the_same_files(full_export):
    from tests.asgi_client import AsgiClient
    from visionhousing.api import create_app

    out, packs = full_export
    client = AsgiClient(create_app(packs_dir=packs))
    folder = out / "TL" / "projection"
    names = sorted(p.name for p in folder.glob("*.json"))
    assert {"index.json", "pairs.json", "baseline.json", "package.json", "adu.json"} <= set(names)
    for name in names:
        reply = client.get(f"/api/v1/states/TL/projection/{name}?seed=0&draws=100")
        assert reply.status == 200, (name, reply.text[:200])
        assert reply.json() == read_saved(folder / name), name
    assert client.get("/api/v1/states/TL/projection/nope.json").status == 404
    assert client.get("/api/v1/states/TL/projection/../index.json").status != 200


def test_class_scales_are_fixed_settings_from_the_decision_file(package, adu, facts):
    from visionhousing.api.decision import load_decision

    cfg = load_decision()
    spec = cfg["projection_classes"]
    scale = pj.projection_classes(cfg)
    assert scale["breaks"]["units"] == [float(b) for b in spec["units"]["breaks"]]
    assert scale["breaks"]["pct_baseline"] == [float(b) for b in spec["pct_baseline"]["breaks"]]
    assert scale["ids"]["units"] == "decision.projection_classes.units"
    assert [c["id"] for c in scale["classes"]["diff"]] == spec["diff"]["ids"]
    assert scale["classes"]["pct_baseline"][0]["label"].endswith("%")
    # The same scale in every file, whatever the scenario: never moves with it.
    one = pj.scenario_payload(adu, "adu", facts)
    two = pj.scenario_payload(package, "package", facts)
    index = pj.index_payload(package, [], pairs=True, benchmarks_only=False)
    assert one["classes"] == two["classes"] == index["classes"] == scale["classes"]
    # Each cell's class is its value on the fixed breaks.
    breaks = scale["breaks"]
    year = one["series"]["added"]["year"]
    for row, cls in zip(year["p50"], year["class_units"], strict=True):
        for v, c in zip(row, cls, strict=True):
            assert c == f"q{1 + sum(v >= b for b in breaks['units'])}"
    pct = one["series"]["added"]["pct_of_baseline"]
    for row, cls in zip(pct["cumulative"], pct["class"]["cumulative"], strict=True):
        for v, c in zip(row, cls, strict=True):
            want = "nodata" if v is None else f"q{1 + sum(v >= b for b in breaks['pct_baseline'])}"
            assert c == want


def test_pair_classes_follow_both_shares_and_mirror(package):
    body = pj.pairs_payload(package, B)
    scale = pj.projection_classes()
    strong, lean = scale["diff"]["strong"], scale["diff"]["lean"]
    mirror = {"pd_a2": "pd_b2", "pd_a1": "pd_b1", "pd_tie": "pd_tie", "pd_b1": "pd_a1",
              "pd_b2": "pd_a2"}  # fmt: skip
    by = {(p["a"], p["b"]): p for p in body["pairs"]}
    for (a, b), ab in by.items():
        for r, q in zip(ab["counties"], by[(b, a)]["counties"], strict=True):
            assert mirror[r["class"]] == q["class"]
            if r["share"] >= strong:
                assert r["class"] == "pd_a2"
            elif q["share"] >= strong:
                assert r["class"] == "pd_b2"
            elif r["share"] > lean:
                assert r["class"] == "pd_a1"
            elif q["share"] > lean:
                assert r["class"] == "pd_b1"
            else:
                assert r["class"] == "pd_tie"
    assert body["classes"] == scale["classes"]["diff"]


def test_nc_projection_room_is_a_named_setting_for_nc_only():
    assert state_budget_for("NC") == state_budget_for("OH") == state_budget_for("MI") == 24
    assert projection_extra_for("NC") == 0.5
    for code in ("OH", "MI", "PA", "MA", "VT", "WY", "TL"):
        assert projection_extra_for(code) == 0.0, code
    text = (ROOT / "assumptions" / "static_site.yaml").read_text(encoding="utf-8")
    assert "projection_extra:" in text and "reason:" in text


def _sized(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(int(size))  # sparse: the size counts, no bytes written


def test_nc_passes_with_its_projection_room_and_only_for_projection_bytes(tmp_path):
    mib, kb = 2**20, 1024
    extra = projection_extra_for("NC")
    # NC as measured: 177 KB left of 24 MiB, then about 420 KB of projection files.
    _sized(tmp_path / "NC" / "runs" / "rest.json", 24 * mib - 177 * kb)
    _sized(tmp_path / "NC" / "projection" / "files.json", 420 * kb)
    assert state_over_budget(tmp_path, "NC", 24)  # over the plain 24 MiB ...
    budget = effective_state_budget(tmp_path, "NC", 24, extra)
    assert state_over_budget(tmp_path, "NC", budget) == ""  # ... within it with the room
    # The room holds projection bytes only: other files growing into it are still over.
    _sized(tmp_path / "NC" / "projection" / "files.json", 0)
    _sized(tmp_path / "NC" / "runs" / "rest.json", 24 * mib + 300 * kb)
    assert state_over_budget(tmp_path, "NC", effective_state_budget(tmp_path, "NC", 24, extra))
    # And it is capped at 0.5 MiB.
    _sized(tmp_path / "NC" / "runs" / "rest.json", 24 * mib - 177 * kb)
    _sized(tmp_path / "NC" / "projection" / "files.json", 800 * kb)
    assert state_over_budget(tmp_path, "NC", effective_state_budget(tmp_path, "NC", 24, extra))
    # Another state keeps its 24 MiB: no room for it.
    assert effective_state_budget(tmp_path, "OH", 24, projection_extra_for("OH")) == 24


def test_backtest_coverage_equals_the_validation_file():
    import yaml

    doc = yaml.safe_load(
        (ROOT / "assumptions/calibration/baseline_reliability.yaml").read_text(encoding="utf-8")
    )
    for code, entry in doc["states"].items():
        got = pj.backtest_coverage(code)
        want = entry["county_ranges"]["all"]
        assert got["cases"] == want["cases"] and got["covered"] == want["covered"], code
        assert got["coverage"] == want["coverage"]
        assert got["source"]["id"] == doc["id"]
        assert f"{want['covered']} of {want['cases']}" in got["shown"]
        assert pj.backtest_coverage(code, rule="not-the-rule") is None
    assert pj.backtest_coverage("TL") is None  # synthetic: no count, never a made-up one


def test_index_carries_the_backtest_figure(package):
    body = pj.index_payload(package, [], pairs=True, benchmarks_only=False)
    assert "backtest" in body and body["backtest"] is None  # Testland


def test_ranks_are_server_ordered_and_lean_keeps_them(adu, facts):
    full = pj.scenario_payload(adu, "adu", facts)
    lean = pj.scenario_payload(adu, "adu", facts, lean=True)
    names = [facts[c]["name"] for c in full["counties"]]
    for skey, blk in full["series"].items():
        for view in ("year", "cumulative"):
            units = ["units", "per_1000"] + (["pct_baseline"] if skey == "added" else [])
            assert sorted(full["ranks"][skey][view]) == sorted(units)
            for unit in units:
                r = full["ranks"][skey][view][unit]
                grid = (
                    blk["pct_of_baseline"][view]
                    if unit == "pct_baseline"
                    else blk[view]["p50" if unit == "units" else "per_1000"]
                )
                for h, order in enumerate(r["order"]):
                    vals = [grid[i][h] for i in order]
                    assert vals == sorted(vals, reverse=True)
                    assert sorted(order) == [i for i, row in enumerate(grid) if row[h] is not None]
                    assert r["top"][h] == [full["counties"][i] for i in order[:5]]
                    assert r["bottom"][h] == [full["counties"][i] for i in order[::-1][:5]]
                    assert r["shown"]["top"][h][0] == f"1st of {len(order)}"
                    ties = [i for i in order if grid[i][h] == vals[0]]
                    assert ties == sorted(ties, key=lambda i: names[i])
                lr = lean["ranks"][skey][view][unit]
                assert "shown" not in lr and "title" not in lr
                assert {k: lr[k] for k in ("order", "count", "top", "bottom")} == {
                    k: r[k] for k in ("order", "count", "top", "bottom")
                }
