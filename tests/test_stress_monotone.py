"""Stress tests: moving one input moves the result the documented way, in every draw.

Each input is pinned at five evenly spaced points from the low end of its range to
the high end, with the same seed, while every other input keeps its own draws.
The reform it feeds must move in the documented direction in every Monte Carlo
draw (one run of the model with one plausible value of every uncertain input),
not only at the middle value (P50). Ties are allowed: an input that a fixture
leaves inert (flat) passes and is listed in :data:`INERT` with the reason.

The fee cut share is a fixed value (0.5, set by the Challenge) with no range, so it
is moved as an override from 0 to 1; the benchmark preset is not changed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from visionhousing.engine.context import load_context
from visionhousing.engine.core import compute

ROOT = Path(__file__).resolve().parents[1]
DRAWS = 200
SEED = 7
POINTS = 5

# (input, reform it feeds, documented direction)
CASES = [
    ("adu.takeup_feasible_annual", "adu", "up"),
    ("adu.nonfinancial_share", "adu", "up"),
    ("missing_middle.redevelopment_hazard_annual", "missing_middle", "up"),
    ("missing_middle.new_unit_rent_premium", "missing_middle", "up"),
    ("supply.elasticity_medium_run", "parking", "up"),
    ("supply.elasticity_medium_run", "fees", "up"),
    ("parking.site_yield_gain", "parking", "up"),
    ("supply.saving_passthrough_k", "parking", "up"),
    ("fees.passthrough_k", "fees", "up"),
    ("fees.fee_cut_share", "fees", "up"),
    ("adu.hard_cost_per_sqft", "adu", "down"),
    ("adu.already_legal_share", "adu", "down"),
    ("missing_middle.cap_rate", "missing_middle", "down"),
    ("multifamily.cap_rate", "tod", "down"),
    # The fee cut values a rented 5+ unit home as rent x 12 x (1 - running costs) / cap
    # rate (src/visionhousing/scenarios/fees.py module note, "V"; docs/modules/
    # scenario_fees.md, value table). A higher cap rate gives a lower value, so the same
    # $25,000 saving is a larger share of it: the fee cut adds more homes, not fewer.
    ("multifamily.cap_rate", "fees", "up"),
    ("multifamily.hard_cost_per_sqft", "tod", "down"),
    ("multifamily.unit_size_sqft", "tod", "down"),
    ("parking.share_still_built_transit_rich", "parking", "down"),
    ("parking.share_still_built_elsewhere", "parking", "down"),
]

# Fixture cases where the input does not move the reform at all (OBSERVED at seed 7,
# 200 draws). Monotonicity is still asserted (ties allowed); movement is not.
INERT = {
    # Testland's rents are low: 2-6 unit rebuilds and mid-rise TOD never pencil.
    ("TL", "missing_middle.redevelopment_hazard_annual", "missing_middle"),
    ("TL", "missing_middle.new_unit_rent_premium", "missing_middle"),
    ("TL", "missing_middle.cap_rate", "missing_middle"),
    ("TL", "multifamily.cap_rate", "tod"),
    ("TL", "multifamily.hard_cost_per_sqft", "tod"),
    ("TL", "multifamily.unit_size_sqft", "tod"),
    # The demo state's counties are covered by read local ADU rules, which replace the
    # statewide already-legal share (src/visionhousing/law/hooks.py module note).
    ("DM", "adu.already_legal_share", "adu"),
}


@pytest.fixture(scope="module")
def contexts():
    return {
        "TL": load_context("TL"),
        "DM": load_context("DM", folder=ROOT / "tests/fixtures/demo_state"),
    }


def _points(ctx, pid: str) -> np.ndarray:
    if pid == "fees.fee_cut_share":
        return np.linspace(0.0, 1.0, POINTS)
    p = ctx.ledger[pid]
    assert p.low < p.high, f"{pid} has no range to move over"
    return np.linspace(p.low, p.high, POINTS)


@pytest.mark.parametrize(
    ("pid", "reform", "direction"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES]
)
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_one_input_moves_its_reform_the_documented_way_in_every_draw(
    contexts, state, pid, reform, direction
):
    ctx = contexts[state]
    runs = [
        compute(ctx, reform, {pid: float(v)}, seed=SEED, draws=DRAWS).reforms[reform].state_draws
        for v in _points(ctx, pid)
    ]
    steps = np.diff(np.asarray(runs, dtype=float), axis=0)  # (points - 1, draws)
    if direction == "down":
        steps = -steps
    wrong = np.argwhere(steps < -1e-9)
    assert wrong.size == 0, (
        f"{state} {pid} -> {reform}: against the documented direction ({direction}) at "
        f"(step, draw) {wrong[:5].tolist()}; worst {steps.min():.6g}"
    )
    moved = bool(np.any(np.abs(steps) > 1e-9))
    if (state, pid, reform) in INERT:
        return
    assert moved, f"{state} {pid} -> {reform}: flat; add it to INERT with the reason"
