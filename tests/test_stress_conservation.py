"""Stress tests: every account adds up in every draw, and seeds behave.

For all 31 non-empty mixes of the five benchmark reforms, on Testland and on the
demo state, each Monte Carlo draw (one run of the model with one plausible value
of every uncertain input) must keep these accounts:

- the five yearly values 2027-2031 add up to the five-year total (each reform,
  the package and the baseline);
- tracts add up to their counties, and counties add up to the state;
- the package is the sum of the parts, minus the lots counted twice, plus the
  stated interactions, and never more than the parts plus the interactions;
- the lots counted twice are never more than missing middle's own units;
- with the TOD-over-missing-middle rule switched off the package is the old,
  double-counted total.

Seeds: the same seed gives byte-identical draws, a new seed gives new draws, and
changing one ledger entry leaves every other entry's draws unchanged, draw by draw.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from visionhousing.engine.context import load_context
from visionhousing.engine.core import compute
from visionhousing.engine.packages import tod_package

ROOT = Path(__file__).resolve().parents[1]
FIVE = ("adu", "missing_middle", "tod", "parking", "fees")
SUBSETS = [c for n in range(1, len(FIVE) + 1) for c in combinations(FIVE, n)]
DRAWS = 200
SEED = 13
YEARS = (2027, 2028, 2029, 2030, 2031)
TOL = {"rtol": 1e-9, "atol": 1e-9}

# Testland's rents are low, so missing middle and TOD rarely pencil at central costs.
# Cheap construction and rich rents make the overlap and the TOD rule visible there.
# The demo state runs at its own ledger, with no change.
TL_CHEAP = {
    "multifamily.hard_cost_per_sqft": 120,
    "tod.new_unit_rent_premium": 2.5,
    "tod.acquisition_premium": 0.05,
    "missing_middle.hard_cost_per_sqft": 100,
}


@pytest.fixture(scope="module")
def contexts():
    return {
        "TL": (load_context("TL"), TL_CHEAP),
        "DM": (load_context("DM", folder=ROOT / "tests/fixtures/demo_state"), None),
    }


def _close(a, b) -> bool:
    return bool(np.allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), **TOL))


def _to_counties(rows: np.ndarray, row_counties, county_ids) -> np.ndarray:
    at = {str(c): i for i, c in enumerate(county_ids)}
    out = np.zeros((len(county_ids), rows.shape[1]))
    for county, row in zip(row_counties, rows, strict=True):
        out[at[str(county)]] += row
    return out


def _check_years(res) -> None:
    for key, o in res.reforms.items():
        ann = o.annual
        assert tuple(ann.years) == YEARS, key
        assert _close(ann.state_draws.sum(axis=1), o.state_draws), f"{key}: years != five-year"
        assert _close(ann.county_draws.sum(axis=2), o.county_draws), f"{key}: county years"
    pkg_ann = res.package_annual
    assert tuple(pkg_ann.years) == YEARS
    assert _close(pkg_ann.state_draws.sum(axis=1), res.package.state_draws), "package years"
    assert _close(pkg_ann.county_draws.sum(axis=2), res.package.county_draws), "package county"
    base_ann = res.baseline_annual
    assert _close(base_ann.state_draws.sum(axis=1), res.baseline_draws), "baseline years"
    assert _close(
        res.total_annual.state_draws.sum(axis=1), res.baseline_draws + res.package.state_draws
    )


def _check_geography(res) -> None:
    ids = res.county_ids
    assert _close(res.baseline_county_draws.sum(axis=0), res.baseline_draws)
    for key, o in res.reforms.items():
        assert _close(o.county_draws.sum(axis=0), o.state_draws), f"{key}: counties != state"
        if o.level == "tract":
            r = o.result
            summed = _to_counties(np.asarray(r.added, dtype=float), r.county_of, ids)
            assert _close(summed, o.county_draws), f"{key}: tracts != counties"
    pkg = res.package
    assert _close(pkg.county_draws.sum(axis=0), pkg.state_draws), "package counties != state"
    if pkg.tract_draws is not None:
        summed = _to_counties(np.asarray(pkg.tract_draws), pkg.tract_counties, ids)
        assert _close(summed, pkg.tract_county_draws), "package tracts != counties"
        rest = sum((res.reforms[k].county_draws for k in pkg.county_reforms), np.zeros_like(summed))
        assert _close(pkg.tract_county_draws + rest, pkg.county_draws)


def _check_package(res, subset) -> None:
    pkg = res.package
    parts = sum(o.state_draws for o in res.reforms.values())
    assert _close(pkg.parts_draws, parts), "sum of parts"
    combined = parts - pkg.overlap_draws + pkg.interaction_draws
    assert _close(pkg.state_draws, combined), "combined != parts - overlap + interaction"
    assert np.all(pkg.state_draws <= parts + pkg.interaction_draws + 1e-9), "above the bound"
    assert np.all(pkg.overlap_draws >= -1e-9)
    assert np.all(pkg.interaction_draws >= -1e-9)
    by_name = pkg.interaction_draws_by_name
    if by_name:
        assert _close(sum(np.asarray(v) for v in by_name.values()), pkg.interaction_draws)
    if "missing_middle" in subset:
        middle = res.reforms["missing_middle"].state_draws
        assert np.all(pkg.overlap_draws <= middle + 1e-9), "overlap above missing middle's draws"
    else:
        assert np.all(pkg.overlap_draws == 0)
    off = tod_package(res, tod_wins=False)
    on = tod_package(res)
    assert np.array_equal(on.state_draws, np.asarray(pkg.state_draws, dtype=float))
    if "tod" in subset and "missing_middle" in subset:
        removed = np.asarray(pkg.tod_overlap_draws, dtype=float)
        assert np.all(removed >= 0)
        assert np.all(removed <= pkg.overlap_draws + 1e-9)
        assert _close(off.state_draws, np.asarray(pkg.state_draws) + removed), "flag off"
    else:
        assert pkg.tod_overlap_draws is None
        assert _close(off.state_draws, pkg.state_draws)


@pytest.mark.parametrize("subset", SUBSETS, ids=["+".join(s) for s in SUBSETS])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_every_account_adds_up_in_every_draw(contexts, state, subset):
    ctx, overrides = contexts[state]
    res = compute(ctx, list(subset), overrides, seed=SEED, draws=DRAWS)
    assert res.reform_ids == subset
    _check_years(res)
    _check_geography(res)
    _check_package(res, subset)


def test_the_cheap_testland_mix_makes_the_overlap_and_the_tod_rule_bite(contexts):
    """Guard: the TL overrides really exercise the overlap and the TOD rule."""
    ctx, overrides = contexts["TL"]
    res = compute(ctx, list(FIVE), overrides, seed=SEED, draws=DRAWS)
    assert res.package.overlap_draws.max() > 0
    assert np.asarray(res.package.tod_overlap_draws).max() > 0


# ---------------------------------------------------------------- seeds


def _draw_bytes(res) -> dict[str, bytes]:
    out = {
        "baseline": np.asarray(res.baseline_draws).tobytes(),
        "baseline_counties": np.asarray(res.baseline_county_draws).tobytes(),
        "package": np.asarray(res.package.state_draws).tobytes(),
        "package_years": np.asarray(res.package_annual.state_draws).tobytes(),
    }
    for key, o in res.reforms.items():
        out[key] = np.asarray(o.state_draws).tobytes()
        out[f"{key}_counties"] = np.asarray(o.county_draws).tobytes()
    return out


@pytest.mark.parametrize("state", ["TL", "DM"])
def test_same_seed_gives_byte_identical_draws_and_a_new_seed_differs(contexts, state):
    ctx, overrides = contexts[state]
    a = compute(ctx, list(FIVE), overrides, seed=41, draws=DRAWS)
    b = compute(ctx, list(FIVE), overrides, seed=41, draws=DRAWS)
    c = compute(ctx, list(FIVE), overrides, seed=42, draws=DRAWS)
    assert _draw_bytes(a) == _draw_bytes(b)
    assert a.to_dict() == b.to_dict()
    new = _draw_bytes(c)
    assert new["baseline"] != _draw_bytes(a)["baseline"]
    for key, o in a.reforms.items():
        if np.any(o.state_draws != 0):
            assert new[key] != _draw_bytes(a)[key], f"{key}: a new seed gave the same draws"


PAIRED = [
    ("adu.hard_cost_per_sqft", "high"),
    ("missing_middle.cap_rate", 0.07),
    ("supply.elasticity_medium_run", {"low": 0.5, "high": 1.5}),
    ("fees.passthrough_k", "low"),
]


@pytest.mark.parametrize(("pid", "change"), PAIRED, ids=[p for p, _ in PAIRED])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_changing_one_entry_leaves_every_other_entrys_draws_unchanged(contexts, state, pid, change):
    ctx, overrides = contexts[state]
    base = {**(overrides or {})}
    a = compute(ctx, list(FIVE), base, seed=7, draws=DRAWS)
    b = compute(ctx, list(FIVE), {**base, pid: change}, seed=7, draws=DRAWS)
    va, vb = a.draws_obj.values, b.draws_obj.values
    assert set(va) == set(vb)
    assert len(va) == len(list(ctx.ledger))
    others = [k for k in va if k != pid]
    for k in others:
        assert np.array_equal(va[k], vb[k]), f"{k} moved when only {pid} changed"
    assert not np.array_equal(va[pid], vb[pid])
