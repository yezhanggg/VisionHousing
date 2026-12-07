"""The named variant ``adu_cost_all_in`` (Q55) on Testland.

The California owner survey's cost per sq ft already includes design, labour,
materials and permits, so the variant adds no soft-cost share and no permit fee
on top of it. Site and utility runs and utility connection fees stay. The
benchmark is unchanged; the variant can only lower cost and raise ADUs.
"""

import numpy as np
import pytest

from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.variants import load_variants, variant_overrides
from visionhousing.ledger import scenario_ledger

N = 400
VARIANT = {"adu": {"variant": "adu_cost_all_in"}}


@pytest.fixture(scope="module")
def runs():
    ctx = load_context("TL")
    bench = run("TL", ["adu"], seed=0, draws=N, context=ctx, use_cache=False)
    allin = run("TL", VARIANT, seed=0, draws=N, context=ctx, use_cache=False)
    return bench.reforms["adu"], allin.reforms["adu"]


def test_variant_is_registered_and_off_by_default():
    v = load_variants()["adu_cost_all_in"]
    assert v.reform == "adu"
    assert v.overrides == {
        "adu.soft_cost_share": "adu.allin_soft_cost_share",
        "adu.permit_fee": "adu.allin_permit_fee",
    }


def test_adu_cost_all_in_total_cost_not_above_benchmark(runs):
    bench, allin = runs
    b, a = bench.records["installed_cost"], allin.records["installed_cost"]
    assert (a.p10, a.p50, a.p90) <= (b.p10, b.p50, b.p90)
    assert a.p10 <= b.p10 and a.p50 < b.p50 and a.p90 <= b.p90
    diff = np.asarray(allin.state_draws) - np.asarray(bench.state_draws)
    assert np.all(diff >= -1e-9)
    assert np.mean(diff > 1e-9) > 0.5


def test_adu_cost_all_in_keeps_site_and_connection_lines(runs):
    bench, allin = runs
    b, a = bench.records["installed_utility_cost"], allin.records["installed_utility_cost"]
    assert (a.p10, a.p50, a.p90) == pytest.approx((b.p10, b.p50, b.p90))
    ctx = load_context("TL")
    led = scenario_ledger(ctx.ledger, ctx.scenarios["adu"])
    swaps = variant_overrides("adu", {"variant": "adu_cost_all_in"}, led)
    assert set(swaps) == {"adu.soft_cost_share", "adu.permit_fee"}
    for pid in swaps:
        assert (swaps[pid]["low"], swaps[pid]["central"], swaps[pid]["high"]) == (0, 0, 0)
