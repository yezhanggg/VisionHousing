"""Paired ranges: a changed range moves draw by draw with the benchmark.

A named variant, a user's own range or a hidden-data test can change a range.

``ledger.sampling.sample`` places an entry whose range differs from its pairing
base (the benchmark's entry) in the order of the base entry's draws. These tests
check that (1) the benchmark's own draws never change, (2) a variant whose range
is higher is higher in every draw, and (3) the same holds through a real run on
Testland for named variants, user ranges and the hidden-data mask.
"""

from __future__ import annotations

import numpy as np
import pytest

from visionhousing.engine import run
from visionhousing.engine.comparisons.ablation import masked_context
from visionhousing.engine.comparisons.settings import load_data_tiers
from visionhousing.engine.context import load_context
from visionhousing.engine.variants import variant_overrides
from visionhousing.ledger import (
    apply_overrides,
    draw,
    load_ledger,
    pair_with,
    sample,
    scenario_ledger,
    stream,
)
from visionhousing.ledger.sampling import placed

PID = "adu.already_legal_share"
DEFAULT = {"low": 0.05, "central": 0.10, "high": 0.25, "shape": "pert"}
STATE_RANGE = {"low": 0.09, "central": 0.15, "high": 0.22}
HIGHER = {"low": 0.09, "central": 0.15, "high": 0.30}
N = 2000


def ranks(x: np.ndarray) -> np.ndarray:
    out = np.empty(x.size, dtype=int)
    out[np.argsort(x, kind="stable")] = np.arange(x.size)
    return out


@pytest.fixture(scope="module")
def base():
    return apply_overrides(load_ledger(), {PID: DEFAULT})


# ------------------------------------------------------------------ the sampler


def test_placed_keeps_values_and_copies_order():
    rng = np.random.default_rng(1)
    own, ref = rng.normal(size=500), rng.normal(size=500)
    out = placed(own, ref)
    assert np.array_equal(np.sort(out), np.sort(own))
    assert np.array_equal(ranks(out), ranks(ref))
    with pytest.raises(ValueError):
        placed(own, ref[:10])


def test_unpaired_ledger_draws_exactly_as_before(base):
    """No pairing base: every id is the plain draw of its own stream (benchmark path)."""
    ids = [PID, "adu.loan_share", "fees.fee_cut_share"]
    got = sample(base, N, 0, ids)
    for pid in ids:
        assert np.array_equal(got[pid], draw(base[pid], N, stream(0, pid)))


def test_ordinary_override_is_mirrored_into_the_pairing_base(base):
    """A scenario-style change made after pairing counts on both sides: no difference."""
    paired = apply_overrides(base, {PID: STATE_RANGE}, paired=True)
    later = apply_overrides(paired, {"adu.loan_share": {"low": 0.6}})
    assert later.pairing_base(PID) is not None
    assert later.pairing_base("adu.loan_share") is None
    plain = apply_overrides(base, {"adu.loan_share": {"low": 0.6}})
    got = sample(later, N, 0, ["adu.loan_share"])["adu.loan_share"]
    assert np.array_equal(got, sample(plain, N, 0, ["adu.loan_share"])["adu.loan_share"])


def test_unchanged_range_and_words_only_change_are_not_paired(base):
    words = apply_overrides(base, {PID: {"rationale": "Reworded only."}}, paired=True)
    assert words.pairing_base(PID) is None
    assert np.array_equal(sample(words, N, 0, [PID])[PID], sample(base, N, 0, [PID])[PID])


def test_changed_range_follows_the_base_rank_in_every_draw(base):
    v = apply_overrides(base, {PID: STATE_RANGE}, paired=True)
    x, y = sample(base, N, 0, [PID])[PID], sample(v, N, 0, [PID])[PID]
    assert np.array_equal(ranks(y), ranks(x))
    # the entry keeps exactly its own values: the unpaired draws, reordered
    assert np.array_equal(np.sort(y), np.sort(draw(v[PID], N, stream(0, PID))))
    assert np.all((y >= STATE_RANGE["low"]) & (y <= STATE_RANGE["high"]))


@pytest.mark.parametrize("seed", range(10))
def test_dominated_variant_never_falls_below_in_any_draw(base, seed):
    """A range higher at both ends and the middle is higher in every single draw."""
    v = apply_overrides(base, {PID: HIGHER}, paired=True)
    x, y = sample(base, N, seed, [PID])[PID], sample(v, N, seed, [PID])[PID]
    assert np.all(y >= x)
    lower = apply_overrides(base, {PID: {"low": 0.02, "central": 0.06, "high": 0.20}}, paired=True)
    assert np.all(sample(lower, N, seed, [PID])[PID] <= x)


def test_fixed_entries_and_scaled_ranges_are_unchanged(base):
    pinned = apply_overrides(base, {PID: 0.12}, paired=True)
    assert np.all(sample(pinned, N, 0, [PID])[PID] == 0.12)
    p = base[PID]
    scaled = apply_overrides(
        base, {PID: {"low": 2 * p.low, "central": 2 * p.central, "high": 2 * p.high}}, paired=True
    )
    unpaired = draw(scaled[PID], N, stream(0, PID))
    assert np.array_equal(sample(scaled, N, 0, [PID])[PID], unpaired)


def test_pair_with_and_mask_pair_with_the_full_data_ledger(base):
    rebuilt = apply_overrides(load_ledger(), {PID: STATE_RANGE})  # a ledger built from scratch
    paired = pair_with(rebuilt, base)
    x, y = sample(base, N, 0, [PID])[PID], sample(paired, N, 0, [PID])[PID]
    assert np.array_equal(ranks(y), ranks(x))
    # pairing to an already paired ledger uses its own base
    deeper = pair_with(rebuilt, apply_overrides(base, {PID: HIGHER}, paired=True))
    assert np.array_equal(ranks(sample(deeper, N, 0, [PID])[PID]), ranks(x))


def test_hash_ignores_the_pairing_base(base):
    v = apply_overrides(base, {PID: STATE_RANGE}, paired=True)
    plain = apply_overrides(base, {PID: STATE_RANGE})
    assert v.hash() == plain.hash()


# ------------------------------------------------------------------ through a Testland run


@pytest.fixture(scope="module")
def tl():
    ctx = load_context("TL")
    bench = run("TL", ["adu"], seed=0, draws=N, context=ctx, use_cache=False)
    return ctx, np.asarray(bench.reforms["adu"].state_draws)


def test_variant_swaps_are_paired_with_the_benchmark_entries(tl):
    ctx, _ = tl
    b = scenario_ledger(ctx.ledger, ctx.scenarios["adu"])
    for name in ("adu_financing_easy", "adu_financing_tight", "adu_full_installed_cost"):
        swaps = variant_overrides("adu", {"variant": name}, b)
        v = apply_overrides(b, swaps, paired=True)
        sb, sv = sample(b, N, 0, list(swaps)), sample(v, N, 0, list(swaps))
        for pid in swaps:
            assert np.array_equal(ranks(sv[pid]), ranks(sb[pid])), (name, pid)


@pytest.mark.parametrize("name", ["adu_full_installed_cost", "adu_financing_tight"])
def test_costlier_variant_never_beats_the_benchmark_in_a_draw(tl, name):
    ctx, bench = tl
    res = run("TL", {"adu": {"variant": name}}, seed=0, draws=N, context=ctx, use_cache=False)
    diff = np.asarray(res.reforms["adu"].state_draws) - bench
    assert np.all(diff <= 1e-9)
    assert np.mean(diff < -1e-9) > 0.5


def test_user_range_override_is_paired(tl):
    """A user's own higher utility-cost range gives fewer ADUs in every draw."""
    ctx, bench = tl
    over = {"adu.site_utility_cost": {"low": 8000, "central": 20000, "high": 45000}}
    res = run("TL", ["adu"], overrides=over, seed=0, draws=N, context=ctx, use_cache=False)
    diff = np.asarray(res.reforms["adu"].state_draws) - bench
    assert np.all(diff <= 1e-9)


def test_benchmark_run_is_unchanged_by_a_no_op_paired_override(tl):
    ctx, bench = tl
    p = ctx.ledger["adu.site_utility_cost"]
    same = {"adu.site_utility_cost": {"low": p.low, "central": p.central, "high": p.high}}
    res = run("TL", ["adu"], overrides=same, seed=0, draws=N, context=ctx, use_cache=False)
    assert np.array_equal(np.asarray(res.reforms["adu"].state_draws), bench)


def test_masked_context_is_paired_with_the_full_data_ledger(tl):
    ctx, _ = tl
    tiers = load_data_tiers()
    masked = masked_context(ctx, tiers.masked_at(0), tiers)
    assert masked.ledger.pairing == dict(ctx.ledger.items())
