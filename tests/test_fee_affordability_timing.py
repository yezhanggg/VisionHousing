"""Fee relief with affordability terms: the start delay and ramp shape the total (as fees).

The deal reaches only the rental baseline homes of the years it is in force and
acted on: the baseline is scaled by the fee cut's adoption factor
(``scenarios.fees.adoption_factor``, the same ids and draws). So a delay as long
as the window gives zero homes and zero public cost, every year is at most the
full yearly response, and with the full rate from the first day the result is
the full response.
"""

import numpy as np
import pytest

from visionhousing.engine.adapters import _channel_b_inputs
from visionhousing.engine.context import load_context
from visionhousing.engine.core import prepare
from visionhousing.ledger import apply_overrides, sample, scenario_ledger
from visionhousing.scenarios.fee_affordability import MODES, fee_affordability
from visionhousing.scenarios.fees import FEE_TIMING_IDS, adoption_factor

DRAWS = 300
KEY = "fee_deferral_with_affordability"
DELAY, FIRST, FULL = FEE_TIMING_IDS


def fixed(value):
    return {"central": value, "low": value, "high": value, "shape": "fixed"}


FULL_RATE = {DELAY: fixed(0), FIRST: fixed(1), FULL: fixed(1)}


@pytest.fixture(scope="module")
def ctx():
    return load_context("TL")


def run(ctx, extra=None, seed=2):
    run_context, draws = prepare(ctx, None, seed=seed, draws=DRAWS)
    baseline, scale, _ = _channel_b_inputs(run_context, draws)
    led = apply_overrides(scenario_ledger(ctx.ledger, ctx.scenarios[KEY]), {**(extra or {})})
    res = fee_affordability(
        baseline, ctx.tracts, led, limits=None, rent_share=0.3, n_draws=DRAWS, seed=seed,
        baseline_scale=scale,
    )  # fmt: skip
    return res, led


def test_the_factor_is_the_fee_cuts_on_the_same_draws(ctx):
    res, led = run(ctx)
    v = sample(led, n=DRAWS, seed=2, ids=list(FEE_TIMING_IDS))
    want = adoption_factor(v, FEE_TIMING_IDS, int(led["baseline.horizon_years"].central))
    np.testing.assert_array_equal(res.adoption, want)
    assert 0 < float(np.median(res.adoption)) < 1  # central ramp: half the rate in year one
    rec = res.records["adoption_factor"]
    assert set(FEE_TIMING_IDS) <= set(rec.assumption_ids)
    assert res.records["eligible_active"].p50 < res.records["eligible_baseline"].p50
    assert [s.name.split(" 20")[0] for s in res.steps][:2] == [
        res.records["eligible_baseline"].name.split(" 20")[0],
        res.records["eligible_active"].name.split(" 20")[0],
    ]


def test_totals_are_the_full_response_times_the_factor_in_every_draw(ctx):
    timed, _ = run(ctx)
    full, _ = run(ctx, FULL_RATE)
    np.testing.assert_allclose(full.adoption, 1.0)
    for m in MODES:
        np.testing.assert_allclose(
            timed.added_by_mode[m].sum(axis=0),
            full.added_by_mode[m].sum(axis=0) * timed.adoption,
            rtol=1e-12,
            atol=1e-9,
        )
        np.testing.assert_allclose(
            timed.restricted_by_mode[m], full.restricted_by_mode[m] * timed.adoption[None, :]
        )
        for name in ("net_public_cost", "revenue_given_up", "new_revenue"):
            t, f = timed.records[f"{m}_{name}"], full.records[f"{m}_{name}"]
            assert t.p50 <= f.p50 + 1e-6 or f.p50 < 0


def test_a_delay_as_long_as_the_window_gives_nothing(ctx):
    res, led = run(ctx, {DELAY: fixed(5)})
    assert int(led["baseline.horizon_years"].central) == 5
    np.testing.assert_allclose(res.adoption, 0.0)
    for m in MODES:
        assert np.allclose(res.added_by_mode[m], 0.0)
        assert np.allclose(res.restricted_by_mode[m], 0.0)
        assert res.records[f"{m}_net_public_cost"].p90 == pytest.approx(0.0)
        assert res.records[f"{m}_revenue_given_up"].p90 == pytest.approx(0.0)
    assert res.records["cash_2027_at_permit"].p90 == pytest.approx(0.0)


def test_each_year_is_at_most_the_full_yearly_response(ctx):
    timed, _ = run(ctx, {DELAY: fixed(2)})  # the deal starts in 2029
    full, _ = run(ctx, FULL_RATE)
    added_t = timed.added.sum(axis=0)[:, None] * timed.year_share
    added_f = full.added.sum(axis=0)[:, None] * full.year_share
    assert np.all(added_t <= added_f + 1e-9)
    assert np.allclose(added_t[:, :2], 0.0)  # 2027-2028: not in force
    # the cash at permit follows the participating homes of the active years
    for y in (2027, 2028):
        assert timed.records[f"cash_{y}_at_permit"].p90 == pytest.approx(0.0)
    cash = sum(timed.records[f"cash_{y}_at_permit"].p50 for y in range(2027, 2032))
    assert cash > 0
