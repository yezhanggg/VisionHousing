"""Small engine truths, one test or more per review finding.

Package interactions read the partner reform per draw, the waterfall adds (means),
the uncertainty sentence compares relative widths, a borrowed fee level says so,
alternative rows without the state floor are not comparable, and the run contract
prints what the as-of date tests. Each finding's test fails on the code before
the fix.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from visionhousing.api import alternatives as alt
from visionhousing.engine.adapters import OPTION_FEE_CUT
from visionhousing.engine.context import load_context
from visionhousing.engine.core import compute
from visionhousing.engine.packages import interaction_options
from visionhousing.engine.registry import REGISTRY
from visionhousing.explain.ids import record_index, resolve
from visionhousing.explain.payload import waterfall
from visionhousing.explain.readouts import fee_level_owner, reform_readouts
from visionhousing.ledger import sample
from visionhousing.ledger.sampling import scaled_draws

ROOT = Path(__file__).resolve().parents[1]
DRAWS = 200


@pytest.fixture(scope="module")
def dm():
    return load_context("DM", folder=ROOT / "tests/fixtures/demo_state")


@pytest.fixture(scope="module")
def tl():
    return load_context("TL")


@pytest.fixture(scope="module")
def five(dm):
    keys = ("adu", "missing_middle", "fees", "parking")
    return compute(dm, {k: {} for k in keys}, draws=DRAWS)


def _inter(result, name):
    return np.asarray(result.package.interaction_draws_by_name[name], dtype=float)


# ---------------------------------------------------------------- M6: the partner, per draw


def test_a_fee_deferral_gives_no_fee_interaction(tl, dm):
    """A deferral cuts no fee, so no fee line of the ADU or 2-6 unit pro forma moves."""
    a = compute(tl, {"adu": {}, "fees": {"variant": "fees_deferral"}}, draws=DRAWS)
    assert np.all(_inter(a, "fees -> adu") == 0)
    b = compute(dm, {"missing_middle": {}, "fees": {"variant": "fees_deferral"}}, draws=DRAWS)
    assert np.all(_inter(b, "fees -> missing_middle") == 0)


def test_parking_that_keeps_every_space_gives_no_parking_interaction(dm):
    r = compute(dm, {"missing_middle": {}, "parking": {"variant": "parking_no_response"}},
                draws=DRAWS)  # fmt: skip
    assert np.all(_inter(r, "parking -> missing_middle") == 0)


def test_fee_interaction_on_missing_middle_takes_the_fee_reforms_k_per_draw(five):
    """The 2-6 unit fee line is cut by cut share x k in each draw, k from the fee reform."""
    opts = interaction_options(
        "missing_middle", five.reform_ids, five.run_context, five.draws_obj, five.options
    )
    cut = opts["fees -> missing_middle"][OPTION_FEE_CUT]
    ledger = five.reforms["fees"].result.ledger
    d = sample(ledger, n=DRAWS, seed=five.seed, ids=["fees.fee_cut_share", "fees.passthrough_k"])
    assert np.allclose(cut, d["fees.fee_cut_share"] * d["fees.passthrough_k"])
    assert np.unique(np.round(cut, 9)).size > 1  # a share per draw, not one central value
    # The ADU owner holds the lot: the ADU fee lines take the whole cut.
    adu = interaction_options("adu", five.reform_ids, five.run_context, five.draws_obj)
    assert np.allclose(adu["fees -> adu"][OPTION_FEE_CUT], d["fees.fee_cut_share"])
    assert (
        "fees.passthrough_k" in five.package.interactions["fees -> missing_middle"].assumption_ids
    )


def test_with_k_pinned_at_one_the_interaction_is_the_full_cut(dm):
    """Pinning the partner's k at 1 gives back the full-cut interaction (old rule)."""
    r = compute(dm, {"missing_middle": {}, "fees": {}}, {"fees.passthrough_k": 1.0}, draws=DRAWS)
    mm = REGISTRY["missing_middle"].adapter
    alone = mm(r.run_context, r.draws_obj, {}).county_draws(r.run_context.county_ids)
    full = mm(r.run_context, r.draws_obj, {OPTION_FEE_CUT: 0.5}).county_draws(
        r.run_context.county_ids
    )
    assert np.allclose(_inter(r, "fees -> missing_middle"), (full - alone).sum(axis=0))
    assert np.any(_inter(r, "fees -> missing_middle") > 0)


def test_a_constant_share_per_draw_equals_the_single_number(dm):
    """The per-draw path is the ledger path when every draw has the same share."""
    r = compute(dm, {"missing_middle": {}, "adu": {}}, draws=DRAWS)
    for key in ("adu", "missing_middle"):
        fn = REGISTRY[key].adapter
        one = fn(r.run_context, r.draws_obj, {OPTION_FEE_CUT: 0.5})
        many = fn(r.run_context, r.draws_obj, {OPTION_FEE_CUT: np.full(DRAWS, 0.5)})
        ids = r.run_context.county_ids
        assert np.allclose(one.county_draws(ids), many.county_draws(ids), rtol=1e-9, atol=1e-9)


def test_scaled_draws_only_touch_its_own_seed_and_size(tl):
    ledger = tl.ledger
    pid = "fees.fee_total_per_unit"
    f = np.linspace(0.0, 1.0, 10)
    with scaled_draws(0, 10, {pid: f}):
        assert np.allclose(sample(ledger, n=10, seed=0, ids=[pid])[pid], ledger[pid].central * f)
        assert np.all(sample(ledger, n=10, seed=1, ids=[pid])[pid] == ledger[pid].central)
    assert np.all(sample(ledger, n=10, seed=0, ids=[pid])[pid] == ledger[pid].central)


# ---------------------------------------------------------------- M8: a waterfall that adds


def test_waterfall_steps_are_means_that_add(five):
    w = waterfall(five)
    by = {s["kind"]: s["mean"] for s in w["steps"]}
    assert by["total"] == pytest.approx(by["start"] - by["minus"] + by["plus"], rel=1e-9)
    assert sum(p["mean"] for p in w["parts"]) == pytest.approx(by["start"], rel=1e-9)
    assert by["total"] == pytest.approx(float(np.mean(five.package.state_draws)), rel=1e-9)
    data = five.to_dict()
    for c in w["text"]["cites"]:
        assert c["ref"].startswith("package.means.")
        assert resolve(data, c["ref"])[c["field"]] == pytest.approx(c["value"])
    assert "do not add up" in w["text"]["text"]
    assert "package.means.combined" in record_index(five)


# ---------------------------------------------------------------- M9: relative widths


def test_paired_sentence_uses_relative_widths_and_honest_reason(five):
    for key in ("adu", "missing_middle", "fees", "parking"):
        o = five.reforms[key]
        r = o.readouts
        base, added = r["baseline_relative_width"].value, r["added_relative_width"].value
        b = np.percentile(five.baseline_draws, [10, 50, 90])
        assert base == pytest.approx((b[2] - b[0]) / b[1])
        assert r["relative_width_ratio"].value == pytest.approx(added / base)
        text = reform_readouts(five, key)["paired"]["text"]
        assert ("cancels" in text) is (key in ("fees", "parking"))
        if r["relative_width_ratio"].value >= 1:
            assert "at least as uncertain" in text
        else:
            assert "less so, for its size" in text


# ---------------------------------------------------------------- M28: borrowed fee level


def test_fee_level_owner_reads_the_state_from_the_id():
    assert fee_level_owner(["fees.fee_cut_share", "fees.pa_assumed_fee_per_unit_judgement"]) == "PA"
    assert fee_level_owner(["fees.fee_cut_share"]) is None


def test_a_state_without_its_own_fee_level_says_it_is_borrowed(tl):
    r = compute(tl, {"fees": {}}, draws=DRAWS)
    texts = reform_readouts(r, "fees")["cost"]
    variant = texts.get("state_fees")
    assert variant is not None
    assert "borrowed from Pennsylvania" in variant["text"]


# ---------------------------------------------------------------- M31: comparable rows


class _O:
    def __init__(self, notes):
        self.notes = tuple(notes)


def test_rows_that_drop_the_state_floor_are_marked_not_comparable():
    bench = _O(["State floor by date: Vermont 4412 ...", "other"])
    proto = _O(["State floor (24 V.S.A. 4412) not applied under the prototypes method; ..."])
    assert alt._floor_applied(bench) and alt._floor_dropped(proto)
    assert not alt._floor_dropped(bench)
    row = {"id": "missing_middle_prototype_choice", "status": "built", "diff": {"p50": 28.0}}
    out = alt._comparability(row, alt._floor_applied(bench), {})
    assert out["comparable"] is False and out["not_comparable"]["label"] == "not comparable"
    assert alt._comparability(row, False, {}) == row  # no floor in the benchmark: unchanged
    head = {"mid": "4", "range": "1 to 17"}
    other = {"id": "x", "title": "X", "status": "built", "diff": {"p50": 2.0, "mid": "+2"}}
    s = alt._reform_summary("Missing middle", head, [{**out, "title": "P"}, other], False)
    assert s["widest"] == "x"


# ---------------------------------------------------------------- A-E7-R1: the as-of test


def test_the_contract_prints_what_the_as_of_date_tests(tl):
    r = compute(tl, {"adu": {}}, draws=20)
    assert r.contract["as_of_tests"] in ("known_and_in_force", "in_force")
    assert r.contract["as_of_tests_text"]
    assert r.to_dict()["as_of_tests"] == r.contract["as_of_tests"]
