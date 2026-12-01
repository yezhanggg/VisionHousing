"""Take-up fitted to real places (validation.takeup_fit), on fixtures with known answers.

Covers the weighted quantile rule, the two bridges and their bounds, the zero
floor, the price-adjusted ridge with county-grouped folds, refusal on a
pre-registration mismatch, the generated file's schema, the ledger block and
"ledger = study output", the variants and the alternatives rows, and benchmark
identity on Testland and the demo state (the new entries change no benchmark draw).
"""

from __future__ import annotations

import copy
import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import yaml

from visionhousing.ledger import Ledger, load_ledger
from visionhousing.ledger.loader import ROOT
from visionhousing.validation import preregistration as pr
from visionhousing.validation import takeup_fit as tf
from visionhousing.validation.apr_data import AprSettings

NEW_IDS = ("adu.takeup_feasible_annual_ca_fit",)
"""The ledger entries the study writes in this edition (the ADU fit only)."""
MM_ID = "missing_middle.redevelopment_hazard_annual_retro_fit"
"""The missing-middle fit's id: evidence only, never in the ledger or a variant."""
BENCHMARK = {
    "adu.takeup_feasible_annual": (0.01, 0.003, 0.025),
    "missing_middle.redevelopment_hazard_annual": (0.003, 0.0005, 0.01),
}


def _apr(**extra):
    raw = {
        "first_year": 2018,
        "last_year": 2025,
        "censor_date": "2025-12-31",
        "earliest_valid_date": "2000-01-01",
        "chunk_rows": 3,
        **extra,
    }
    return AprSettings(raw)


@pytest.fixture(scope="module")
def settings():
    return tf.load_settings()


# --------------------------------------------------------------------------- small rules


def test_weighted_quantile_is_the_lower_inverse_cdf():
    v, w = [4.0, 1.0, 3.0, 2.0], [1, 1, 1, 1]
    assert tf.weighted_quantile(v, w, 0.5) == 2.0  # shares 0.25, 0.5, ...: first at or above
    assert tf.weighted_quantile(v, w, 0.1) == 1.0
    assert tf.weighted_quantile(v, w, 0.9) == 4.0
    assert tf.weighted_quantile(v, w, 0.0) == 1.0
    assert tf.weighted_quantile(v, w, 1.0) == 4.0
    # a heavy place moves the median to itself
    assert tf.weighted_quantile([1.0, 2.0, 3.0, 4.0], [1, 1, 1, 7], 0.5) == 4.0
    for bad in (([], []), ([1.0], [-1.0]), ([1.0], [0.0])):
        with pytest.raises(ValueError):
            tf.weighted_quantile(*bad, 0.5)
    with pytest.raises(ValueError):
        tf.weighted_quantile([1.0], [1.0], 1.5)


def test_significant_digits_and_entry_fields():
    assert tf.significant(0.0123456, 4) == 0.01235
    assert tf.significant(123456.0, 4) == 123500.0
    assert tf.significant(0.0, 4) == 0.0
    e = tf.entry_fields(0.001, 0.01, 0.2, digits=4)
    assert e == {"central": 0.01, "low": 0.001, "high": 0.2, "shape": "pert"}
    assert tf.entry_fields(0.0, 0.0, 0.0, digits=4)["shape"] == "fixed"
    capped = tf.entry_fields(0.1, 0.5, 3.0, digits=4, cap=1.0)
    assert capped["high"] == 1.0 and capped["low"] <= capped["central"] <= capped["high"]


# --------------------------------------------------------------------------- ADU record


def _lots():
    rows = [
        ("1600000US0600001", "place", "Alpha city, California", "ALPHA", True, 10_000),
        ("1600000US0600002", "place", "Beta city, California", "BETA", True, 6_000),
        ("1600000US0600003", "place", "Gamma city, California", "GAMMA", True, 4_000),
        ("1600000US0600004", "place", "Delta city, California", "DELTA", True, 8_000),
        ("1600000US0600005", "place", "Eps town, California", "EPS", True, 5_000),
        ("1600000US0600006", "place", "Rural CDP, California", "RURAL", False, 9_000),
        ("0400000US06", "state", "California", "CALIFORNIA", True, 50_000),
    ]
    return pd.DataFrame(rows, columns=["geo_id", "level", "name", "juris", "incorporated", "lots"])


def _adu_rows():
    def row(j, y, n, day=None):
        when = pd.Timestamp(day or f"{y}-06-01")
        return {"juris": j, "year": y, "unit_cat": "ADU", "bp_date": when, "bp_units": n}

    out = [
        row("ALPHA", y, n) for y, n in zip((2022, 2023, 2024, 2025), (10, 20, 30, 40), strict=True)
    ]
    out += [row("BETA", y, 6) for y in (2022, 2023, 2024, 2025)]
    out += [row("GAMMA", 2023, 100), row("DELTA", 2022, 50)]
    out += [row("RURAL", 2023, 90)]
    out.append(row("BETA", 2023, 600, day="2022-12-30"))  # permit dated in an earlier year
    return pd.DataFrame(out)


def _reported():
    rows = []
    for j, c in (("ALPHA", "A"), ("BETA", "B"), ("GAMMA", "A"), ("EPS", "C"), ("RURAL", "C")):
        rows += [(j, y, c) for y in range(2018, 2026)]
    rows += [("DELTA", y, "B") for y in (2018, 2019, 2020, 2021, 2022, 2023, 2025)]  # no 2024
    return pd.DataFrame(rows, columns=["juris", "year", "county"])


def test_jurisdiction_rates_keep_the_stated_cities(settings):
    rates, counts = tf.jurisdiction_rates(
        _adu_rows(), _reported(), _lots(), _apr(), settings[tf.ADU_BLOCK]
    )
    by = rates.set_index("juris")
    assert set(by.index) == {"ALPHA", "BETA", "EPS"}  # GAMMA too small, DELTA missed 2024
    assert counts == {
        "places_with_lots": 5,
        "with_min_detached_homes": 4,
        "dropped_missing_report": 1,
        "kept": 3,
        "zero_rate": 1,
    }
    assert by.loc["ALPHA", "rate"] == pytest.approx(25 / 10_000)
    assert by.loc["BETA", "rate"] == pytest.approx(
        6 / 6_000
    )  # the earlier-dated row is not counted
    assert by.loc["EPS", "rate"] == 0.0  # reported every year, no ADU
    assert by.loc["ALPHA", "county"] == "A"


def test_read_adu_rows_streams_six_columns(tmp_path):
    csv = tmp_path / "a2.csv"
    csv.write_text(
        "JURIS_NAME,CNTY_NAME,YEAR,APN,UNIT_CAT,BP_ISSUE_DT1,NO_BUILDING_PERMITS,NOTES\n"
        "Alpha,Aco,2022,1,ADU,2022-03-01,2,x\n"
        "Alpha,Aco,2022,2,SFD,2022-03-01,1,x\n"
        "Beta,Bco,2023,3,ADU,,0,x\n"
        "Beta,Bco,2017,4,ADU,2017-03-01,5,x\n"
        "Alpha,Aco,2024,5,5+,2024-01-01,40,x\n",
        encoding="utf-8",
    )
    adu, reported = tf.read_adu_rows(csv, _apr())
    assert sorted(adu["juris"]) == ["ALPHA", "BETA"]
    assert adu.loc[adu["juris"] == "ALPHA", "bp_units"].tolist() == [2]
    assert adu["bp_date"].isna().sum() == 1
    got = {(r.juris, r.year) for r in reported.itertuples()}
    assert got == {("ALPHA", 2022), ("BETA", 2023), ("ALPHA", 2024)}  # 2017 is outside the years
    assert set(reported["county"]) == {"ACO", "BCO"}


def test_adu_entry_divides_by_the_bounded_feasible_share(settings):
    block = settings[tf.ADU_BLOCK]
    rates = pd.DataFrame(
        {"juris": list("ABCDEFGHIJ"), "rate": np.arange(1, 11) / 1000.0, "lots": [1] * 10}
    )
    out = tf.adu_entry(rates, 0.04, block)
    q = out["rate_quantiles"]
    assert (q["low"], q["central"], q["high"]) == (0.001, 0.005, 0.009)
    phi = out["feasible_share"]
    assert phi == {"low": 0.04, "middle": pytest.approx(0.2), "high": 1.0}
    e = out["entry"]
    assert e["low"] == 0.001 and e["central"] == pytest.approx(0.025)
    assert e["high"] == pytest.approx(0.225) and e["shape"] == "pert"
    with pytest.raises(ValueError):
        tf.adu_entry(rates, 0.0, block)
    with pytest.raises(ValueError):
        tf.adu_entry(rates.iloc[0:0], 0.04, block)
    capped = tf.adu_entry(rates.assign(rate=rates["rate"] * 100), 0.04, block)["entry"]
    assert capped["high"] == 1.0  # a yearly share is never above 1


# --------------------------------------------------------------------------- missing middle


def _effect(point, lo, hi):
    return {"label": "fixture", "file": "x", "point": point, "interval": [lo, hi]}


def test_mm_entry_has_a_zero_floor_and_the_stated_bounds(settings):
    block = settings[tf.MM_BLOCK]
    cities = [{"name": "Town", "record": "t", "point": -0.2, "interval": [-0.9, 0.3]}]
    out = tf.mm_entry(_effect(0.0044, -0.25, 0.27), None, cities, 0.001, block)
    e = out["entry"]
    assert e["low"] == 0.0 and e["shape"] == "pert"
    assert e["central"] == pytest.approx(tf.significant(0.0044 / (1000 * math.sqrt(0.001) * 3), 4))
    assert e["high"] == pytest.approx(tf.significant(0.27 / (1000 * 0.001 * 2), 4))
    assert out["per_city"][0]["implied_central"] == 0.0  # a fall is read as no change
    below = tf.mm_entry(_effect(-0.03, -0.3, 0.2), None, [], 0.001, block)["entry"]
    assert below["central"] == 0.0 and below["low"] == 0.0 and below["high"] > 0
    none = tf.mm_entry(_effect(-0.3, -0.5, -0.1), None, [], 0.001, block)["entry"]
    assert none == {"central": 0.0, "low": 0.0, "high": 0.0, "shape": "fixed"}
    with pytest.raises(ValueError):
        tf.mm_entry(_effect(0.0, -0.1, 0.1), None, [], 0.0, block)


def test_pooled_effects_and_cities_read_the_registered_files(settings):
    b = settings[tf.MM_BLOCK]
    main = tf.pooled_effect(ROOT, b["pooled"]["primary"], b["fields"])
    other = tf.pooled_effect(ROOT, b["pooled"]["sensitivity"], b["fields"])
    assert main["comparisons"] == 81 and other["comparisons"] == 68
    assert main["includes_zero"] and other["includes_zero"]
    cities = tf.per_city_effects(ROOT, b["per_city"], b["outcome"])
    assert len(cities) == 6
    assert {c["name"] for c in cities} >= {"Minneapolis", "Portland", "Arlington County"}


# --------------------------------------------------------------------------- price-adjusted


def test_ridge_is_least_squares_at_zero_penalty_and_shrinks_with_it():
    rng = np.random.default_rng(3)
    x = rng.normal(12.5, 0.5, 200)
    y = -7 + 0.8 * (x - 12.5) + rng.normal(0, 0.1, 200)
    a, b, mu, sd = tf.ridge_fit(x, y, 0.0)
    slope, icept = np.polyfit(x, y, 1)
    assert b / sd == pytest.approx(slope) and a - b * mu / sd == pytest.approx(icept)
    assert abs(tf.ridge_fit(x, y, 1e9)[1]) < 1e-6


def test_group_folds_keep_each_county_whole_and_are_seeded():
    groups = [f"c{i % 12}" for i in range(60)]
    f1 = tf.grouped_folds(groups, 5, 20261201)
    f2 = tf.grouped_folds(groups, 5, 20261201)
    assert (f1 == f2).all() and set(f1) == {0, 1, 2, 3, 4}
    for g in set(groups):
        assert len({f for f, h in zip(f1, groups, strict=True) if h == g}) == 1
    assert not (tf.grouped_folds(groups, 5, 1) == f1).all()


def test_price_adjusted_fit_and_refusal(settings):
    block = settings[tf.ADU_BLOCK]["price_adjusted"]
    rng = np.random.default_rng(7)
    n = 60
    value = np.exp(rng.normal(13.2, 0.4, n))
    rate = np.exp(-6.5 + 0.9 * (np.log(value) - 13.2) + rng.normal(0, 0.2, n))
    rates = pd.DataFrame(
        {
            "juris": [f"P{i}" for i in range(n)],
            "county": [f"C{i % 10}" for i in range(n)],
            "rate": rate,
        }
    )
    fit = tf.price_adjusted_fit(rates, dict(zip(rates["juris"], value, strict=True)), block)
    assert fit["places"] == n and fit["lambda"] in block["lambda_grid"]
    assert fit["slope_per_log_value"] == pytest.approx(0.9, abs=0.2)
    assert fit["residual_q10"] < 0 < fit["residual_q90"]
    phi = {"low": 0.05, "middle": math.sqrt(0.05), "high": 1.0}
    ok = tf.price_adjusted_entry(fit, float(np.exp(13.4)), phi, block)
    assert (
        ok["status"] == "fitted"
        and ok["entry"]["low"] <= ok["entry"]["central"] <= ok["entry"]["high"]
    )
    low = tf.price_adjusted_entry(fit, fit["refuse_below_value"] * 0.9, phi, block)
    assert low == {
        "status": "refused",
        "state_value": pytest.approx(fit["refuse_below_value"] * 0.9),
        "text": "outside California's range",
    }


# --------------------------------------------------------------------------- pre-registration


def test_refuses_on_a_preregistration_mismatch(settings, monkeypatch):
    assert [c["verified"] for c in tf.check_preregistration(settings)] == [True, True]
    changed = copy.deepcopy(settings)
    changed[tf.ADU_BLOCK]["jurisdictions"]["min_detached_homes"] = 4000
    with pytest.raises(pr.PreregistrationError, match=tf.ADU_BLOCK):
        tf.check_preregistration(changed)
    changed = copy.deepcopy(settings)
    changed[tf.MM_BLOCK]["homes_per_project"]["high"] = 4
    with pytest.raises(pr.PreregistrationError, match=tf.MM_BLOCK):
        tf.check_preregistration(changed)

    def boom(*a, **k):
        raise AssertionError("read before the check")

    monkeypatch.setattr(tf, "read_adu_rows", boom)
    with pytest.raises(pr.PreregistrationError):
        tf.run_study(ROOT / "data" / "raw", settings=changed)


def test_registry_rows_new_and_old(settings):
    reg = pr.load_registry(pr.REGISTRY_PATH)
    blocks = reg["blocks"]
    for name in (tf.ADU_BLOCK, tf.MM_BLOCK):
        assert blocks[name]["file"] == "assumptions/validation_takeup.yaml"
        assert blocks[name]["logged_before_first_score"] is True
        assert pr.fingerprint(settings[name]) == blocks[name]["sha256"]
    # every older block still matches its own file (no existing fingerprint moved)
    for name, entry in blocks.items():
        if name in (tf.ADU_BLOCK, tf.MM_BLOCK):
            continue
        data = yaml.safe_load((ROOT / entry["file"]).read_text(encoding="utf-8"))
        assert pr.verify(name, data, reg)["verified"], name


# --------------------------------------------------------------------------- engine bounds


@pytest.fixture(scope="module")
def tl():
    from visionhousing.engine.context import load_context

    return load_context("TL")


def test_engine_bounds_read_the_benchmark_draws(tl, settings):
    s = copy.deepcopy(settings)
    for blk, key in ((tf.ADU_BLOCK, "feasible_share"), (tf.MM_BLOCK, "lots_per_home")):
        s[blk][key]["low_bound"].update(state="TL", draws=200)
    out = tf.engine_bounds(s, context=tl)
    a, m = out["adu_feasible_share"], out["mm_lots_per_home"]
    assert 0 < a["p10"] <= a["used"] <= a["p50"] <= a["p90"] <= 1
    assert 0 <= m["p10"] <= m["used"] <= m["p50"] <= m["p90"] < 1 and m["area_type"] == "urban"
    assert out["run"]["state"] == "TL" and out["run"]["draws"] == 200
    o = out["outcome_space"]
    assert set(o) >= {
        "mm_units_2_6_per_1000_homes_per_year_state",
        "mm_units_2_6_per_1000_homes_per_year_urban",
        "adu_built_per_1000_eligible_lots_per_year",
    }
    assert 0 <= o["adu_built_per_1000_eligible_lots_per_year"]["p50"] < 1000
    bad = copy.deepcopy(s)
    bad[tf.MM_BLOCK]["lots_per_home"]["low_bound"]["seed"] = 1
    with pytest.raises(ValueError, match="same benchmark run"):
        tf.engine_bounds(bad, context=tl)


def test_share_draws_on_a_known_funnel():
    from types import SimpleNamespace

    stages = {
        "eligible": np.array([[100.0, 300.0, 600.0], [100.0, 300.0, 600.0]]),
        "feasible": np.array([[10.0, 30.0, 60.0], [0.0, 3.0, 6.0]]),
    }
    outcome = SimpleNamespace(
        result=SimpleNamespace(
            detail=SimpleNamespace(stages=stages, geoids=np.array(["3", "1", "2"]))
        )
    )
    assert tf.adu_share_draws(outcome).tolist() == pytest.approx([0.1, 0.009])
    tracts = pd.DataFrame(
        {
            "geoid": ["1", "2", "3"],
            "area_type": ["urban", "rural", "urban"],
            "housing_units": [1000.0, 50.0, 3000.0],
        }
    )
    # urban tracts are "1" (column 1, feasible 30 / 3) and "3" (column 0, feasible 10 / 0)
    got = tf.mm_lots_per_home_draws(outcome, tracts, "urban")
    assert got.tolist() == pytest.approx([40 / 4000, 3 / 4000])
    with pytest.raises(ValueError):
        tf.mm_lots_per_home_draws(outcome, tracts, "suburban")


# --------------------------------------------------------------------------- the generated file


def _doc(settings):
    rates = pd.DataFrame(
        {
            "juris": ["A", "B", "C"],
            "county": ["X", "Y", "X"],
            "lots": [9000.0, 6000.0, 5000.0],
            "rate": [0.004, 0.002, 0.001],
        }
    )
    block = settings[tf.MM_BLOCK]
    mm = tf.mm_entry(_effect(0.0044, -0.25, 0.27), _effect(-0.02, -0.3, 0.2), [], 0.002, block)
    bounds = {
        "run": {"state": "TL", "seed": 0, "draws": 200},
        "adu_feasible_share": {"used": 0.05},
        "mm_lots_per_home": {"used": 0.002},
    }
    src = {
        "id": "hcd_apr_table_a2",
        "citation": "Fixture source",
        "url": "https://example.gov/a2.csv",
        "accessed": "2026-11-25",
    }
    return tf.build_document(
        settings,
        prereg=[{"block": tf.ADU_BLOCK, "verified": True}],
        bounds=bounds,
        adu_rates_table=rates,
        adu_counts={"kept": 3},
        statewide={2022: 3.05},
        mm=mm,
        as_of="2026-11-29",
        sources=[src, {**src, "id": "bps_place_annual"}],
    )


def test_generated_file_schema(settings, tmp_path):
    doc = _doc(settings)
    path = tf.write_results(doc, tmp_path / "takeup_fit.yaml")
    back = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert path.read_text(encoding="utf-8").startswith("# Take-up fitted to real places")
    for key in (
        "version",
        "id",
        "label",
        "status",
        "parameters",
        "provenance",
        "preregistration",
        "engine_bounds",
        "adu",
        "missing_middle",
        "entries",
    ):
        assert key in back, key
    # read by the grades and intake code: no single `parameter` or `state` header
    assert "parameter" not in back and "state" not in back
    assert set(back["entries"]) == set(NEW_IDS)
    assert back["missing_middle"]["use"] == "evidence only"
    assert back["missing_middle"]["variant"] is None and back["missing_middle"]["use_reason"]
    # the reason names the bridge's impossible top, filled from the study, never typed
    reason = back["missing_middle"]["use_reason"]
    top = tf._fmt_share(back["missing_middle"]["entry"]["high"])
    assert "{" not in reason and f"would be {top} a year" in reason
    assert "e-0" not in reason and "about 1 in " in reason  # no exponent on a public page
    assert not any("near zero" in r for r in back["missing_middle"]["reasons"])
    assert back["parameters"] == list(NEW_IDS)
    assert all("{" not in line for line in back["adu"]["bridge"] + back["missing_middle"]["bridge"])
    assert len(back["missing_middle"]["reasons"]) >= 3
    for e in back["entries"].values():
        assert e["low"] <= e["central"] <= e["high"] and e["shape"] in ("pert", "fixed")


def test_ledger_block_loads_and_rewrites_in_place(settings, tmp_path):
    doc = _doc(settings)
    text = tf.ledger_block_text(tf.ledger_entries(doc, settings))
    assert text.startswith(tf.MARK_BEGIN) and text.rstrip().endswith(tf.MARK_END)
    led = tmp_path / "parameters.yaml"
    led.write_text(
        "version: 1\nparameters:\n  x.y:\n    label: L\n    unit: u\n    central: 1\n"
        "    low: 0\n    high: 2\n    shape: pert\n    kind: judgement\n    source: []\n"
        "    rationale: r\n    used_by: [adu]\n    revisit: v\n    status: draft\n",
        encoding="utf-8",
    )
    tf.write_ledger_block(text, led)
    first = led.read_text(encoding="utf-8")
    tf.write_ledger_block(text, led)
    assert led.read_text(encoding="utf-8") == first  # the second write replaces, not appends
    ledger = load_ledger(led)
    assert MM_ID not in ledger  # evidence only
    for pid in NEW_IDS:
        p = ledger[pid]
        assert p.kind == "calibrated" and p.status == "sourced"
        assert not any(tok in p.rationale for tok in ("ev.",))
    assert tf.ledger_mismatches(ledger, doc) == []
    assert tf.ledger_mismatches(
        ledger, {"entries": {NEW_IDS[0]: {**doc["entries"][NEW_IDS[0]], "high": 9}}}
    )


def test_ledger_equals_the_study_output_and_benchmarks_are_untouched():
    ledger = load_ledger(tf.LEDGER_PATH)
    doc = yaml.safe_load(tf.OUT_PATH.read_text(encoding="utf-8"))
    assert tf.ledger_mismatches(ledger, doc) == []
    for pid, (c, lo, hi) in BENCHMARK.items():
        p = ledger[pid]
        assert (p.central, p.low, p.high, p.kind) == (c, lo, hi, "judgement"), pid


# --------------------------------------------------------------------------- variants, alternatives


def test_variants_swap_in_the_fitted_entries():
    from visionhousing.engine.variants import load_variants, parse_variants, variant_overrides

    found = load_variants()
    ledger = load_ledger(tf.LEDGER_PATH)
    assert found[tf.ADU_VARIANT].reform == "adu"
    assert dict(found[tf.ADU_VARIANT].overrides) == {"adu.takeup_feasible_annual": NEW_IDS[0]}
    assert tf.MM_VARIANT not in found  # the missing-middle fit is evidence only
    assert MM_ID not in ledger
    assert not any(MM_ID in v.overrides.values() for v in found.values())
    assert not found[tf.ADU_VARIANT].options
    assert "upper reference" in found[tf.ADU_VARIANT].title
    parse_variants({"variants": {k: v.__dict__ for k, v in found.items()}}, ledger)
    swap = variant_overrides("adu", {"variant": tf.ADU_VARIANT}, ledger)
    assert swap["adu.takeup_feasible_annual"]["high"] == ledger[NEW_IDS[0]].high


def test_alternatives_list_the_fitted_rows_first():
    from visionhousing.api import alternatives as alt

    cfg = alt.load_settings()
    assert cfg["reforms"]["adu"]["rows"][0] == {"variant": tf.ADU_VARIANT, "basis": "fitted"}
    fitted = [
        (key, row)
        for key, spec in cfg["reforms"].items()
        for row in spec.get("rows") or []
        if row.get("basis") == "fitted"
    ]
    assert fitted == [("adu", {"variant": tf.ADU_VARIANT, "basis": "fitted"})]
    words = cfg["kinds"]["fitted"]
    assert (words["tag"], words["other_tag"]) == (
        "upper reference, fitted to California",
        "team judgement",
    )


# --------------------------------------------------------------------------- benchmark identity


def _with_new_entries(ctx):
    full = load_ledger(tf.LEDGER_PATH)
    params = dict(ctx.ledger.items())
    params.update({pid: full[pid] for pid in NEW_IDS})
    out = replace(ctx, ledger=Ledger(params, version=ctx.ledger.version))
    out.derived.update(ctx.derived)  # replace() starts `derived` empty: keep the pack folder
    return out


@pytest.mark.parametrize("state", ["TL", "DM"])
def test_benchmarks_are_identical_with_the_new_entries(state):
    from visionhousing.engine.context import load_context
    from visionhousing.engine.core import run

    folder = {"DM": {"folder": ROOT / "tests/fixtures/demo_state"}}.get(state, {})
    ctx = load_context(state, **folder)
    plus = _with_new_entries(ctx)
    keys = ["adu", "missing_middle"]
    a = run(state, keys, draws=300, context=ctx, use_cache=False)
    b = run(state, keys, draws=300, context=plus, use_cache=False)
    for k in keys:
        assert np.array_equal(a.reforms[k].state_draws, b.reforms[k].state_draws), (state, k)
    assert np.array_equal(a.baseline_draws, b.baseline_draws)
    # the variants run, are paired with the benchmark and differ from it
    v = run(state, {"adu": {"variant": tf.ADU_VARIANT}}, draws=300, context=plus, use_cache=False)
    assert not np.array_equal(v.reforms["adu"].state_draws, b.reforms["adu"].state_draws), state


def test_the_settings_keep_the_missing_middle_fit_as_evidence(settings):
    assert tf.uses_variant(settings, "adu") and not tf.uses_variant(settings, "mm")
    assert tf.uses_variant({}, "mm")  # with no `use` block the registered default holds
    # `use` sits outside both fingerprinted blocks
    reg = pr.load_registry(pr.REGISTRY_PATH)
    for name in (tf.ADU_BLOCK, tf.MM_BLOCK):
        assert pr.fingerprint(settings[name]) == reg["blocks"][name]["sha256"]


def test_outcome_space_line_says_where_the_benchmark_sits(settings):
    mm = {"primary": {"point": 0.0044, "interval": [-0.248, 0.267]}}
    space = {"p10": 0.005, "p50": 0.024, "p90": 0.082}
    bounds = {"outcome_space": {"mm_units_2_6_per_1000_homes_per_year_state": space}}
    line = tf._outcome_line(settings, bounds, mm)
    assert "inside the six cities' interval" in line and "{" not in line
    # alone, "inside" reads as support: the line says how wide the interval is
    assert "also holds zero and 11 times the benchmark's middle" in line
    far = {"outcome_space": {"mm_units_2_6_per_1000_homes_per_year_state":
                             {"p10": 0.5, "p50": 0.6, "p90": 0.9}}}  # fmt: skip
    assert "above the six cities' interval" in tf._outcome_line(settings, far, mm)
    assert tf._outcome_line(settings, {}, mm) is None


def test_a_fitted_row_is_tagged_and_never_the_widest_swing():
    from visionhousing.api import alternatives as alt

    kinds = alt.load_settings()["kinds"]
    fitted = alt._with_basis({"id": "f"}, {"variant": "f", "basis": "fitted"}, kinds)
    other = alt._with_basis({"id": "o"}, {"variant": "o"}, kinds)
    assert (fitted["basis"], fitted["basis_text"]) == (
        "fitted",
        "upper reference, fitted to California",
    )
    assert (other["basis"], other["basis_text"]) == ("judgement", "team judgement")

    def row(rid, basis, p50, mid):
        return {"id": rid, "title": rid, "status": "built", "basis": basis,
                "diff": {"p50": p50, "mid": mid}}  # fmt: skip

    head = {"mid": "100", "range": "50 to 150"}
    rows = [row("fit", "fitted", 900.0, "+900"), row("judged", "judgement", 20.0, "+20")]
    summary = alt._reform_summary("ADU", head, rows, False)
    assert summary["widest"] == "judged" and "fit" not in summary["widest_text"]
    # the caption says what kind of row it names, so it never reads as the fitted row's
    assert summary["widest_text"] == (
        "Widest swing among the team-judgement rows: judged, +20 at the middle"
    )
    only = alt._reform_summary("ADU", head, rows[:1], False)
    assert only["widest"] is None
