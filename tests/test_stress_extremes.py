"""Stress tests: zero cases, the ends of every range, and a state with no major stop.

(a) **Zero cases** give exact results: no fee cut adds exactly 0 homes by fees,
every formerly required space still built adds exactly 0 by parking, no take-up
or every lot already legal adds 0 ADUs, no redevelopment adds 0 missing-middle
homes, no reform gives the baseline exactly, and a run of 1 or 2 draws works.

(b) **Corners.** Every ledger entry that has a range set at its low end together,
then at its high end together, and 40 single entries set at one end (a seeded
choice): every value finite, no reform removes homes, P10 <= P50 <= P90 on every
range, and the package still adds up draw by draw.

(c) **No major transit stop.** A state whose stop table has no major stop gives
transit-oriented density exactly 0 with a note saying why, never an error.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from visionhousing.engine.context import PACK_FOLDER_KEY, load_context
from visionhousing.engine.core import compute

ROOT = Path(__file__).resolve().parents[1]
FIVE = ["adu", "missing_middle", "tod", "parking", "fees"]
DRAWS = 200
SINGLES = 40
SINGLE_SEED = 20261205


@pytest.fixture(scope="module")
def contexts():
    return {
        "TL": load_context("TL"),
        "DM": load_context("DM", folder=ROOT / "tests/fixtures/demo_state"),
    }


def _sound(res) -> None:
    """Finite, never negative, ordered ranges, and the package identity in every draw."""
    for key, o in res.reforms.items():
        assert np.all(np.isfinite(o.county_draws)), f"{key}: not finite"
        assert np.all(o.county_draws >= -1e-9), f"{key}: removes homes ({o.county_draws.min()})"
    pkg = res.package
    for arr in (pkg.state_draws, pkg.parts_draws, pkg.overlap_draws, pkg.interaction_draws):
        assert np.all(np.isfinite(arr))
    assert np.all(pkg.state_draws >= -1e-9)
    parts = sum(o.state_draws for o in res.reforms.values())
    assert np.allclose(pkg.state_draws, parts - pkg.overlap_draws + pkg.interaction_draws)
    assert np.all(pkg.state_draws <= parts + pkg.interaction_draws + 1e-9)
    assert np.allclose(pkg.county_draws.sum(axis=0), pkg.state_draws)
    for r in res.records():
        if r.is_range:
            assert np.all(np.isfinite([r.p10, r.p50, r.p90])), r.name
            assert r.p10 <= r.p50 <= r.p90, r.name


# ---------------------------------------------------------------- (a) zero cases

ZERO_CASES = [
    ("fees", {"fees.fee_cut_share": 0.0}),
    (
        "parking",
        {"parking.share_still_built_transit_rich": 1.0, "parking.share_still_built_elsewhere": 1.0},
    ),
    ("adu", {"adu.takeup_feasible_annual": 0.0}),
    ("missing_middle", {"missing_middle.redevelopment_hazard_annual": 0.0}),
]


def _exactly_zero(res, key) -> None:
    o = res.reforms[key]
    assert np.all(o.state_draws == 0) and np.all(o.county_draws == 0)
    assert np.all(np.asarray(o.annual.state_draws) == 0)
    assert o.added.p10 == o.added.p50 == o.added.p90 == 0
    assert np.all(res.package.state_draws == 0)
    assert res.total == res.baseline


@pytest.mark.parametrize(("key", "change"), ZERO_CASES, ids=[k for k, _ in ZERO_CASES])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_zero_inputs_give_exactly_zero(contexts, state, key, change):
    _exactly_zero(compute(contexts[state], key, change, seed=4, draws=DRAWS), key)


def test_every_lot_already_legal_gives_zero_adus(contexts):
    """Testland only: the demo state's read local rules replace this share (law/hooks.py)."""
    res = compute(contexts["TL"], "adu", {"adu.already_legal_share": 1.0}, seed=4, draws=DRAWS)
    _exactly_zero(res, "adu")


@pytest.mark.parametrize("state", ["TL", "DM"])
def test_no_reform_gives_the_baseline_exactly(contexts, state):
    ctx = contexts[state]
    with_all = compute(ctx, FIVE, seed=4, draws=DRAWS)
    for none in (None, []):
        res = compute(ctx, none, seed=4, draws=DRAWS)
        assert res.reforms == {} and res.total == res.baseline
        assert np.all(res.package.state_draws == 0)
        assert np.array_equal(res.baseline_draws, with_all.baseline_draws)


@pytest.mark.parametrize("draws", [1, 2])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_one_or_two_draws_run(contexts, state, draws):
    res = compute(contexts[state], FIVE, seed=0, draws=draws)
    assert res.draws == draws and res.package.state_draws.shape == (draws,)
    _sound(res)


# ---------------------------------------------------------------- (b) ends of the ranges


def _ranged(ctx) -> list[str]:
    return sorted(p for p in ctx.ledger if ctx.ledger[p].shape != "fixed")


@pytest.mark.parametrize("end", ["low", "high"])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_every_ranged_entry_at_one_end_together(contexts, state, end):
    ctx = contexts[state]
    ids = _ranged(ctx)
    assert len(ids) > 200
    _sound(compute(ctx, FIVE, dict.fromkeys(ids, end), seed=3, draws=DRAWS))


def _single_extremes() -> list[tuple[str, str]]:
    ctx = load_context("TL")  # the ledger is the same in every context
    pairs = [(p, end) for p in _ranged(ctx) for end in ("low", "high")]
    rng = np.random.default_rng(SINGLE_SEED)
    return [pairs[i] for i in sorted(rng.choice(len(pairs), size=SINGLES, replace=False))]


@pytest.mark.parametrize(("pid", "end"), _single_extremes(), ids=lambda v: str(v))
def test_one_entry_at_one_end(contexts, pid, end):
    _sound(compute(contexts["DM"], FIVE, {pid: end}, seed=3, draws=DRAWS))


# ---------------------------------------------------------------- (c) no major stop


def _without_major_stops(ctx, stops):
    out = dataclasses.replace(ctx, stops=stops)
    if PACK_FOLDER_KEY in ctx.derived:
        out.derived[PACK_FOLDER_KEY] = ctx.derived[PACK_FOLDER_KEY]
    return out


def _no_major(ctx):
    stops = ctx.stops.copy()
    stops["mode"] = "bus"
    stops["weekday_departures"] = 2
    stops["major"] = 0
    return stops


def _empty(ctx):
    stops = ctx.stops.iloc[0:0].copy()
    stops["major"] = []
    return stops


@pytest.mark.parametrize("make", [_no_major, _empty], ids=["infrequent-bus-only", "empty"])
@pytest.mark.parametrize("state", ["TL", "DM"])
def test_no_major_stop_gives_a_tod_zero_with_its_note(contexts, state, make):
    ctx = contexts[state]
    res = compute(_without_major_stops(ctx, make(ctx)), FIVE, seed=5, draws=DRAWS)
    tod = res.reforms["tod"]
    assert np.all(tod.state_draws == 0) and np.all(tod.county_draws == 0)
    assert any(n.startswith("No major transit stop") for n in tod.notes), tod.notes
    if res.package.tod_overlap_draws is not None:
        assert np.all(np.asarray(res.package.tod_overlap_draws) == 0)
    _sound(res)
