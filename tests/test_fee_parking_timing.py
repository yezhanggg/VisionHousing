"""Fee cut and parking reform: the start delay and the ramp set the total, as for ADUs.

A cut that starts in 2030 is credited only for its active years; a delay as
long as the window gives zero homes and zero revenue given up; each year gets
at most the full yearly response; equal ramps give equal treatment in every
reform family.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from visionhousing.baseline import baseline_from_ledger
from visionhousing.engine import outcome as oc
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.ledger import apply_overrides, load_ledger, sample
from visionhousing.scenarios.adu import ramp_sum
from visionhousing.scenarios.fees import (
    FEE_TIMING_IDS,
    adoption_factor,
    baseline_by_type,
    fee_reform,
)
from visionhousing.scenarios.parking import PARKING_TIMING_IDS, parking_reform

TESTLAND = Path(__file__).parent / "fixtures" / "testland"
DRAWS = 200
SEED = 3


@pytest.fixture(scope="module")
def ledger():
    return load_ledger()


@pytest.fixture(scope="module")
def land(ledger):
    result, _ = baseline_from_ledger(pd.read_csv(TESTLAND / "permits_county_year.csv"), ledger)
    return {
        "baseline": baseline_by_type(result),
        "tracts": pd.read_csv(TESTLAND / "tracts.csv"),
        "blocks": pd.read_csv(TESTLAND / "blocks.csv"),
        "stops": pd.read_csv(TESTLAND / "transit_stops.csv"),
    }


def _pins(ids, delay, first, full):
    return dict(zip(ids, (delay, first, full), strict=True))


def _fees(land, ledger, **pins):
    return fee_reform(
        land["baseline"], land["tracts"], ledger, n_draws=DRAWS, seed=SEED, overrides=pins
    )


def _parking(land, ledger, **pins):
    return parking_reform(
        land["baseline"],
        land["tracts"],
        land["blocks"],
        land["stops"],
        ledger,
        n_draws=DRAWS,
        seed=SEED,
        overrides=pins,
    )


FULL_FEES = _pins(FEE_TIMING_IDS, 0.0, 1.0, 1.0)
FULL_PARKING = _pins(PARKING_TIMING_IDS, 0.0, 1.0, 1.0)


@pytest.fixture(scope="module")
def full(land, ledger):
    """Both reforms at the full yearly response in every year (factor 1)."""
    return _fees(land, ledger, **FULL_FEES), _parking(land, ledger, **FULL_PARKING)


def test_full_response_has_factor_one(full):
    fees, parking = full
    assert np.allclose(fees.adoption, 1.0) and np.allclose(parking.adoption, 1.0)


@pytest.mark.parametrize("delay", [3.0, 2.5])
def test_a_cut_starting_late_is_credited_only_for_its_active_years(land, ledger, full, delay):
    # A cut in force from 2030 (delay 3) at once at the full rate: 2 of 5 years.
    fees = _fees(land, ledger, **_pins(FEE_TIMING_IDS, delay, 1.0, 1.0))
    parking = _parking(land, ledger, **_pins(PARKING_TIMING_IDS, delay, 1.0, 1.0))
    share = (5.0 - delay) / 5.0
    np.testing.assert_allclose(fees.state_draws(), full[0].state_draws() * share, rtol=1e-12)
    np.testing.assert_allclose(parking.state_draws(), full[1].state_draws() * share, rtol=1e-12)
    # The cross-check and the per-unit base the readouts use follow the same factor.
    assert fees.crosscheck["state"].p50 == pytest.approx(full[0].crosscheck["state"].p50 * share)
    np.testing.assert_allclose(
        parking.per_unit["base"], np.asarray(full[1].per_unit["base"]) * share, rtol=1e-12
    )
    assert fees.records["adoption_factor"].p50 == pytest.approx(share)


@pytest.mark.parametrize("which", ["fees", "parking"])
def test_delay_as_long_as_the_window_gives_zero(land, ledger, which):
    if which == "fees":
        res = _fees(land, ledger, **_pins(FEE_TIMING_IDS, 5.0, 0.5, 2.0))
    else:
        res = _parking(land, ledger, **_pins(PARKING_TIMING_IDS, 5.0, 0.4, 3.0))
    assert np.all(res.state_draws() == 0.0)
    assert res.crosscheck["state"].p90 == 0.0
    steps = {s.id: s.record for s in res.steps}
    assert steps["timing"].point() == 0.0
    assert steps["added" if which == "fees" else "total"].point() == 0.0


def test_central_ramps_cut_fees_about_ten_and_parking_about_eighteen_percent(ledger):
    h = int(ledger["baseline.horizon_years"].central)
    for ids, expected in ((FEE_TIMING_IDS, 0.9), (PARKING_TIMING_IDS, 0.82)):
        central = {i: np.array([ledger[i].central]) for i in ids}
        assert adoption_factor(central, ids, h)[0] == pytest.approx(expected)


def test_equal_ramps_give_equal_treatment_across_reforms(ledger):
    """The fee, parking and ADU curves are one function: equal inputs, equal factors."""
    h = 5
    for delay, first, years in ((0.0, 0.3, 3.0), (1.5, 0.6, 2.0), (4.0, 1.0, 1.0)):
        fees = adoption_factor(_pins(FEE_TIMING_IDS, delay, first, years), FEE_TIMING_IDS, h)
        park = adoption_factor(
            _pins(PARKING_TIMING_IDS, delay, first, years), PARKING_TIMING_IDS, h
        )
        adu = ramp_sum(first, years, h, delay).sum(axis=-1) / h
        assert float(fees) == pytest.approx(float(adu)) == pytest.approx(float(park))


def test_funnel_and_swing_include_the_ramp(land, ledger):
    res = _fees(land, ledger)
    ids = [s.id for s in res.steps]
    assert ids[-3:] == ["full", "timing", "added"]
    steps = {s.id: s.record for s in res.steps}
    assert steps["added"].point() == pytest.approx(steps["full"].point() * 0.9)
    assert "fees.ramp_first_year_share" in set(res.swing["parameter"])
    assert "fees.ramp_first_year_share" in res.state.assumption_ids


# ---------------------------------------------------------------- through the engine


@pytest.fixture(scope="module")
def ctx():
    return load_context("TL")


def _run(ctx, overrides=None):
    return run(
        "TL",
        {"fees": {}, "parking": {}},
        overrides=overrides,
        draws=DRAWS,
        seed=SEED,
        context=ctx,
        use_cache=False,
    )


@pytest.fixture(scope="module")
def engine_full(ctx):
    return _run(ctx, {**FULL_FEES, **FULL_PARKING})


@pytest.fixture(scope="module")
def engine_late(ctx):
    late = {**_pins(FEE_TIMING_IDS, 3.0, 1.0, 1.0), **_pins(PARKING_TIMING_IDS, 3.0, 1.0, 1.0)}
    return _run(ctx, late)


@pytest.mark.parametrize("key", ["fees", "parking"])
def test_engine_years_start_in_2030_and_add_to_the_total(engine_full, engine_late, key):
    full, late = engine_full.reforms[key], engine_late.reforms[key]
    years = np.asarray(late.annual.state_draws)
    assert list(late.annual.years) == [2027, 2028, 2029, 2030, 2031]
    assert np.all(years[:, :3] == 0.0)
    np.testing.assert_allclose(years.sum(axis=1), late.state_draws, rtol=1e-12, atol=1e-9)
    # Each active year gets the full yearly response, never more.
    full_year = np.asarray(full.state_draws)[:, None] / 5.0
    np.testing.assert_allclose(years[:, 3:], np.repeat(full_year, 2, axis=1), rtol=1e-9)


def test_engine_yearly_values_never_exceed_the_full_yearly_response(ctx, engine_full):
    res = _run(ctx)  # central ramps
    for key in ("fees", "parking"):
        years = np.asarray(res.reforms[key].annual.state_draws)
        cap = np.asarray(engine_full.reforms[key].state_draws)[:, None] / 5.0
        assert np.all(years <= cap + 1e-9)
        assert np.all(years[:, 0] < cap[:, 0] + 1e-9)


def test_engine_year_shares_use_the_same_draws_as_the_total(ctx, engine_late):
    """The engine's yearly split and the reform's adoption factor read one set of draws."""
    o = engine_late.reforms["fees"]
    led = o.result.ledger
    shares, ids = oc.reform_year_shares("fees", led, DRAWS, SEED, horizon=5)
    assert set(ids) == set(FEE_TIMING_IDS)
    v = sample(led, n=DRAWS, seed=SEED, ids=list(FEE_TIMING_IDS))
    np.testing.assert_allclose(o.result.detail.adoption, adoption_factor(v, FEE_TIMING_IDS, 5))
    assert np.all(shares[:, :3] == 0.0)


def test_engine_revenue_given_up_counts_only_the_active_years(engine_full, engine_late):
    full = engine_full.reforms["fees"].readouts
    late = engine_late.reforms["fees"].readouts
    for name in ("fiscal_waived_on_baseline", "fiscal_waived_on_added", "revenue_given_up"):
        assert late[name].p50 == pytest.approx(full[name].p50 * 0.4, rel=1e-9)
    # Revenue with no cut is the whole window's; the cut is given up on 2 of 5 years.
    assert late["fiscal_revenue_before"].p50 == pytest.approx(full["fiscal_revenue_before"].p50)
    assert late["fee_cut_per_unit"].p50 == pytest.approx(full["fee_cut_per_unit"].p50)
    park_full = engine_full.reforms["parking"].readouts["private_saving_total"]
    park_late = engine_late.reforms["parking"].readouts["private_saving_total"]
    assert park_late.p50 == pytest.approx(park_full.p50 * 0.4, rel=1e-9)


def test_engine_delay_as_long_as_the_window_gives_no_revenue_given_up(ctx):
    res = _run(ctx, {"fees.start_delay_years": 5.0})
    o = res.reforms["fees"]
    assert np.all(np.asarray(o.state_draws) == 0.0)
    assert o.readouts["revenue_given_up"].p90 == 0.0
    assert o.readouts["fiscal_waived_on_baseline"].p90 == 0.0


def test_overrides_reach_the_fee_ledger(ledger):
    led = apply_overrides(ledger, _pins(FEE_TIMING_IDS, 3.0, 1.0, 1.0))
    assert led["fees.start_delay_years"].central == 3.0
