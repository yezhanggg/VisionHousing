"""Verified municipal ADU readings tract by tract, no county bar (engine/municipal_scope.py)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from visionhousing.engine import municipal_scope as ms
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.variants import load_variants

ROOT = Path(__file__).resolve().parents[1]
S = "adu.already_legal_share"
C = "adu.conditions_exposure_share"
A, B, D = "4200100001", "4200100002", "4200100003"
T1, T2, T3 = "42001000100", "42001000200", "42001000300"


def _rule_row(geoid, status="verified", adu="by_right", detached="1", owner="0", **kw):
    row = {
        "geoid": geoid, "name": f"Place {geoid[-1]}", "adu_status": adu, "adu_detached": detached,
        "adu_owner_occupancy": owner, "occupancy_restriction": "", "unlisted_uses": "",
        "status": status, "reviewed_on": "2026-01-10", "adopted_on": "2020-01-01",
        "effective_date": "2020-02-01", "in_force_by": "",
    }  # fmt: skip
    row.update(kw)
    return row


def _rules(*rows):
    return pd.DataFrame(list(rows), dtype=str)


def _split():
    """T1: 60% in A, 40% in B. T2: all in B. T3: all in D."""
    return pd.DataFrame({
        "tract": [T1, T1, T2, T3], "county": ["42001"] * 4,
        "cousub": [A[5:], B[5:], B[5:], D[5:]], "housing_units_2020": ["60", "40", "80", "50"],
    })  # fmt: skip


def _state():
    tracts = pd.DataFrame({"geoid": [T1, T2, T3], "county": ["42001"] * 3,
                           "units_1_detached": [100.0, 100.0, 100.0]})  # fmt: skip
    return SimpleNamespace(tracts=tracts, derived={})


def _col(s=0.3, c=0.7, n=4):
    return {S: np.full((n, 1), s), C: np.full((n, 1), c)}


def _rule(rules, **kw):
    kw.setdefault("as_of", "2026-11-30")
    kw.setdefault("tests", "known_and_in_force")
    return ms.municipal_rule(_state(), rules=rules, tract_munis=_split(), **kw)


def test_weights_sum_to_one_per_tract():
    w = ms.tract_weights(_split(), [T1, T2, T3])
    sums = w.groupby("tract")["weight"].sum()
    assert np.allclose(sums.to_numpy(), 1.0)
    assert w.set_index(["tract", "geoid"]).loc[(T1, A), "weight"] == pytest.approx(0.6)


def test_tract_without_units_or_rows_has_no_weights():
    split = _split()
    split.loc[split["tract"] == T3, "housing_units_2020"] = "0"
    w = ms.tract_weights(split, [T1, T2, T3, "42001000400"])
    assert set(w["tract"]) == {T1, T2}


def test_reading_lands_on_its_own_tracts_by_housing_unit_share():
    rule = _rule(_rules(_rule_row(A)))
    legal = rule.share(_col())
    # T1: 0.6 already permitted + 0.4 unread at the statewide 0.3; T2, T3 unread.
    assert legal[0, 0] == pytest.approx(0.6 + 0.4 * 0.3)
    assert np.allclose(legal[:, 1:], 0.3)
    assert rule.replaces_county_rule


def test_categories_read_as_the_county_hook_does():
    rules = _rules(
        _rule_row(A, owner="1"),  # by right with an owner rule: conditions
        _rule_row(B, adu="special_exception"),  # hearing: not legal
        _rule_row(D, adu="prohibited"),
    )
    rule = _rule(rules)
    legal = rule.share(_col(s=0.3, c=0.7))
    assert legal[0, 0] == pytest.approx(0.6 * (1 - 0.7) + 0.4 * 0.0)
    assert np.allclose(legal[:, 1:], 0.0)
    assert sorted(rule.munis["category"]) == ["by_right_conditions", "discretionary", "prohibited"]


def test_drafts_are_ignored():
    rule = _rule(_rules(_rule_row(A, status="draft"), _rule_row(B, status="draft")))
    assert rule.munis.empty and not rule.read.any()
    base = np.full((4, 3), 0.42)
    assert np.array_equal(rule.share(_col(), base=base), base)
    assert "no verified ADU reading" in rule.notes[0]


def test_as_of_gating():
    late = _rule_row(A, effective_date="2026-12-15", adopted_on="2026-12-01")
    assert _rule(_rules(late)).munis.empty
    assert list(_rule(_rules(late), as_of="2026-12-31").munis["geoid"]) == [A]
    # Checked after the as-of date: not counted under known_and_in_force.
    checked_late = _rule_row(A, reviewed_on="2026-12-05")
    assert _rule(_rules(checked_late)).munis.empty
    assert list(_rule(_rules(checked_late), tests="in_force").munis["geoid"]) == [A]


def test_unanswered_reading_stays_unread():
    assert _rule(_rules(_rule_row(A, adu="unknown"))).munis.empty


def test_no_tables_gives_the_base_exactly():
    state = _state()
    state.derived[("pack_table", ms.RULES_TABLE)] = None
    state.derived[("pack_table", "tract_municipalities")] = None
    rule = ms.municipal_rule(state)
    base = np.full((4, 3), 0.37)
    assert np.array_equal(rule.share(_col(), base=base), base)
    assert rule.records(np.ones((4, 3)), base, _col()) == {}


def test_variant_equals_the_benchmark_without_readings():
    bench = run("TL", {"adu": {}}, seed=3, draws=200, use_cache=False)
    var = run("TL", {"adu": {"variant": "adu_readings_by_municipality"}}, seed=3, draws=200,
              use_cache=False)  # fmt: skip
    assert np.array_equal(bench.reforms["adu"].state_draws, var.reforms["adu"].state_draws)
    assert any("every tract keeps the benchmark" in n for n in var.reforms["adu"].result.notes)


def test_demo_state_variant_reads_its_municipalities():
    ctx = load_context("DM", folder=ROOT / "tests/fixtures/demo_state")
    bench = run("DM", {"adu": {}}, seed=0, draws=300, context=ctx, use_cache=False)
    var = run("DM", {"adu": {"variant": "adu_readings_by_municipality"}}, seed=0, draws=300,
              context=ctx, use_cache=False)  # fmt: skip
    rec = var.reforms["adu"].result.records
    assert {"already_legal_share_municipal_readings", "municipal_readings_read_lots",
            "municipal_readings_read_legal_share"} <= set(rec)  # fmt: skip
    assert S in rec["net"].assumption_ids
    # The county bar's notes are gone: the municipal rule replaces it.
    assert not any("cover enough residents" in n for n in var.reforms["adu"].result.notes)
    # Conservation: the state is the sum of counties in every draw.
    out = var.reforms["adu"]
    assert np.allclose(np.asarray(out.county_draws).sum(axis=0), out.state_draws)
    assert not np.array_equal(bench.reforms["adu"].state_draws, out.state_draws)


def test_variant_and_alternatives_row():
    v = load_variants()["adu_readings_by_municipality"]
    assert v.reform == "adu" and v.options == {"legal": ms.OPTION} and not v.overrides
    alt = yaml.safe_load((ROOT / "assumptions/alternatives.yaml").read_text(encoding="utf-8"))
    rows = {r.get("variant"): r for r in alt["reforms"]["adu"]["rows"] if r.get("variant")}
    assert rows["adu_readings_by_municipality"]["states"] == ["PA", "VT"]
    assert "parking_verified_minimums" in {
        r.get("variant") for r in alt["reforms"]["parking"]["rows"]
    }


def test_source_ids_are_in_the_registry():
    text = (ROOT / "src/visionhousing/data/sources.yaml").read_text(encoding="utf-8")
    rule = _rule(_rules(_rule_row(A)))
    for sid in rule.source_ids:
        assert f"- id: {sid}\n" in text, sid
