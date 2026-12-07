"""Variant ``sf_only_state_floor``: lots at or below a state floor (off in the benchmark).

The funnel cases reuse the golden fourplex tract of ``test_law_floor_middle.py`` (every
input pinned, single-family-only share ``s`` = 0.5), so the variant's effect can be
worked out by hand: under a floor the reform's output is proportional to the eligible
lots it reaches, so on covered lots it scales by ``c / s`` and elsewhere not at all.
Everything is offline.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from tests.test_law_floor_middle import run as mm_run
from visionhousing.engine.adapters import OPTION_SF_ONLY, _sf_only_floor
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.variants import expand_options, load_variants
from visionhousing.law.rights import MiddleFloorSchedule, middle_floor_schedule
from visionhousing.ledger import load_ledger, load_scenarios
from visionhousing.scenarios.missing_middle import (
    AT_FLOOR_NAME,
    AT_FLOOR_PARAM,
    ZONED_PARAM,
    LocalLevel,
    MiddleFloor,
)

YEARS = tuple(range(2027, 2032))
STAGES = ("eligible", "fit", "feasible", "redeveloped", "units", "authorized", "net")
LATER = ("feasible", "redeveloped", "units", "authorized", "net")
GOLDEN_S = 0.5  # missing_middle.sf_only_zoned_share in the golden case


@pytest.fixture(scope="module")
def ledger():
    return load_ledger()


@pytest.fixture(scope="module")
def scenarios(ledger):
    return load_scenarios(ledger)


@pytest.fixture(scope="module")
def vt():
    return middle_floor_schedule("VT", YEARS)


def _vt_floor(sched, sewer=0.0, lift=False):
    floor = MiddleFloor(sched, np.array([sewer]), ("vt_acts_2026",))
    return replace(floor, at_floor_share=AT_FLOOR_PARAM) if lift else floor


def _place_schedule():
    """A one-class schedule like Oregon's and Washington's: one home outside reached places."""
    one = (1,) * len(YEARS)
    return MiddleFloorSchedule(
        state="TL",
        provision="tl_place_floor",
        years=YEARS,
        dates=tuple(date(y, 7, 1) for y in YEARS),
        versions=("tl_v",) * len(YEARS),
        freeze_on=date(2026, 11, 25),
        frozen_version="tl_v",
        current={c: one for c in ("served", "unserved", "unknown")},
        frozen={c: one for c in ("served", "unserved", "unknown")},
        history={c: 1 for c in ("served", "unserved", "unknown")},
        history_version="tl_v",
        history_since=date(2027, 7, 1),
        service_params={},
        why="test",
    )


def _place_floor(share, current=(4,) * 5, frozen=4, lift=False):
    level = LocalLevel("tl:place", "Testcity", np.array([share]), tuple(current), frozen)
    floor = MiddleFloor(_place_schedule(), np.zeros(1), ("tl_src",), local=(level,))
    return replace(floor, at_floor_share=AT_FLOOR_PARAM) if lift else floor


def _go(ledger, scenarios, floor, c=None, rent=4000):
    over = {} if c is None else {AT_FLOOR_PARAM: c}
    return mm_run(ledger, scenarios, floor, overrides=over, rent=rent)


# ---------------------------------------------------------------- off = the benchmark


def test_off_is_the_benchmark_draw_for_draw(ledger, scenarios, vt):
    plain = _go(ledger, scenarios, _vt_floor(vt))
    assert plain.stages["authorized"][0, 0] > 0
    # the variant's entry present in the ledger but not asked for: nothing moves
    again = _go(ledger, scenarios, _vt_floor(vt), c=1.0)
    for stage in STAGES:
        np.testing.assert_array_equal(again.stages[stage], plain.stages[stage])


def test_c_equal_to_s_reproduces_the_benchmark_exactly(ledger, scenarios, vt):
    plain = _go(ledger, scenarios, _vt_floor(vt))
    same = _go(ledger, scenarios, _vt_floor(vt, lift=True), c=GOLDEN_S)
    for stage in STAGES:
        np.testing.assert_array_equal(same.stages[stage], plain.stages[stage])
    plain_p = _go(ledger, scenarios, _place_floor(0.4))
    same_p = _go(ledger, scenarios, _place_floor(0.4, lift=True), c=GOLDEN_S)
    for stage in STAGES:
        np.testing.assert_array_equal(same_p.stages[stage], plain_p.stages[stage])


# ---------------------------------------------------------------- coverage logic


def test_whole_state_floor_scales_every_stage_by_c_over_s(ledger, scenarios, vt):
    plain = _go(ledger, scenarios, _vt_floor(vt))
    lifted = _go(ledger, scenarios, _vt_floor(vt, lift=True), c=1.0)
    for stage in STAGES:
        np.testing.assert_allclose(lifted.stages[stage], 2.0 * plain.stages[stage], rtol=1e-12)
    assert lifted.records["eligible"].name.startswith(AT_FLOOR_NAME)
    assert AT_FLOOR_PARAM in lifted.records["authorized"].assumption_ids
    assert AT_FLOOR_PARAM not in plain.records["authorized"].assumption_ids
    # shares of the grown eligible lots stay shares
    assert lifted.records["floor_newly_legal_share"].p50 == pytest.approx(
        plain.records["floor_newly_legal_share"].p50
    )


def test_only_covered_lots_take_the_new_share(ledger, scenarios):
    w, c = 0.4, 0.95
    plain = _go(ledger, scenarios, _place_floor(w))
    full = _go(ledger, scenarios, _place_floor(1.0))  # every lot covered
    none = _go(ledger, scenarios, _place_floor(0.0))  # no lot covered
    lifted = _go(ledger, scenarios, _place_floor(w, lift=True), c=c)
    ratio = c / GOLDEN_S
    np.testing.assert_allclose(
        lifted.stages["eligible"], plain.stages["eligible"] * (1 + (ratio - 1) * w), rtol=1e-12
    )
    for stage in LATER:
        want = w * ratio * full.stages[stage] + (1 - w) * none.stages[stage]
        np.testing.assert_allclose(lifted.stages[stage], want, rtol=1e-12)
        # the benchmark is the same mix with the statewide share everywhere
        np.testing.assert_allclose(
            plain.stages[stage], w * full.stages[stage] + (1 - w) * none.stages[stage], rtol=1e-12
        )
    # the reached share of eligible lots is reweighted to the grown lots
    got = lifted.records["floor_town_bylaw_share"].p50
    assert got == pytest.approx(w * ratio / (1 + (ratio - 1) * w))


def test_uncovered_lots_and_one_home_levels_are_not_lifted(ledger, scenarios):
    plain = _go(ledger, scenarios, _place_floor(0.0))
    lifted = _go(ledger, scenarios, _place_floor(0.0, lift=True), c=1.0)
    for stage in STAGES:
        np.testing.assert_array_equal(lifted.stages[stage], plain.stages[stage])
    # a reached place whose level is one home is not covered either
    one = (1,) * 5
    plain1 = _go(ledger, scenarios, _place_floor(1.0, current=one, frozen=1))
    lifted1 = _go(ledger, scenarios, _place_floor(1.0, current=one, frozen=1, lift=True), c=1.0)
    for stage in STAGES:
        np.testing.assert_allclose(lifted1.stages[stage], plain1.stages[stage], rtol=1e-12)


def test_coverage_counts_only_the_years_the_floor_is_in_force(ledger, scenarios):
    late = (1, 1, 2, 2, 2)  # a duplex floor from the third year (the golden mix is fourplexes)
    plain = _go(ledger, scenarios, _place_floor(1.0, current=late, frozen=1))
    lifted = _go(ledger, scenarios, _place_floor(1.0, current=late, frozen=1, lift=True), c=1.0)
    ys = np.asarray(plain.year_share)[0]
    cover = ys[2:].sum()
    want = 1 + (1.0 / GOLDEN_S - 1) * cover
    np.testing.assert_allclose(lifted.stages["eligible"], plain.stages["eligible"] * want)
    # before the floor the extra lots add nothing; after it they add as a one-home lot does:
    # authorized = years-before part (unchanged) + years-after part x 2
    early = _go(ledger, scenarios, _place_floor(1.0, current=(1,) * 5, frozen=1))
    full = _go(ledger, scenarios, _place_floor(1.0, current=(2,) * 5, frozen=2))
    for stage in ("feasible", "units"):
        before = early.stages[stage] * ys[:2].sum()
        after_plain = plain.stages[stage] - before
        np.testing.assert_allclose(lifted.stages[stage], before + 2.0 * after_plain, rtol=1e-9)
    assert 0 < full.stages["units"][0, 0] < early.stages["units"][0, 0]
    assert lifted.stages["units"][0, 0] > plain.stages["units"][0, 0]


def test_freeze_record_reads_covered_lots_on_the_freeze_date(ledger, scenarios):
    # covered in every window year but not on the freeze date: under "freeze today's rules"
    # the extra lots add nothing, so the freeze difference grows by the lift of current law.
    two = (2,) * 5
    plain = _go(ledger, scenarios, _place_floor(1.0, current=two, frozen=1))
    lifted = _go(ledger, scenarios, _place_floor(1.0, current=two, frozen=1, lift=True), c=1.0)
    assert plain.records["authorized"].p50 > 0
    frozen_plain = plain.records["floor_freeze_difference"].p50 + plain.records["authorized"].p50
    frozen_lift = lifted.records["floor_freeze_difference"].p50 + lifted.records["authorized"].p50
    assert frozen_lift == pytest.approx(frozen_plain)
    assert lifted.records["authorized"].p50 == pytest.approx(2.0 * plain.records["authorized"].p50)


# ---------------------------------------------------------------- the engine option


def test_option_sets_the_floor_share_and_notes(vt):
    floor = _vt_floor(vt)
    same, notes = _sf_only_floor(floor, {}, "VT")
    assert same is floor and notes == ()
    same, notes = _sf_only_floor(floor, {OPTION_SF_ONLY: "statewide"}, "VT")
    assert same is floor and notes == ()
    on, notes = _sf_only_floor(floor, {OPTION_SF_ONLY: "state_floor"}, "VT")
    assert on.at_floor_share == AT_FLOOR_PARAM and on.schedule is floor.schedule
    assert notes and AT_FLOOR_PARAM in notes[0]
    none, notes = _sf_only_floor(None, {OPTION_SF_ONLY: "state_floor"}, "PA")
    assert none is None and "changes nothing" in notes[0]
    with pytest.raises(ValueError, match="sf_only_share"):
        _sf_only_floor(floor, {OPTION_SF_ONLY: "everywhere"}, "VT")


def test_variant_entry_row_and_ledger(ledger):
    v = load_variants()["sf_only_state_floor"]
    assert v.reform == "missing_middle" and v.overrides == {}
    assert v.options == {"sf_only_share": "state_floor"}
    opts = expand_options("missing_middle", {"variant": "sf_only_state_floor"})
    assert opts[OPTION_SF_ONLY] == "state_floor"
    e = ledger[AT_FLOOR_PARAM]
    assert (e.low, e.central, e.high, e.shape, e.kind) == (0.85, 0.95, 1.0, "pert", "judgement")
    assert e.used_by == ["missing_middle"] or tuple(e.used_by) == ("missing_middle",)
    assert ledger[ZONED_PARAM].central == 0.75  # the statewide share is untouched
    from visionhousing.api import alternatives as alt

    rows = alt.load_settings()["reforms"]["missing_middle"]["rows"]
    row = next(r for r in rows if r.get("variant") == "sf_only_state_floor")
    assert row["states"] == ["ME", "OR", "VT", "WA"]


def test_testland_has_no_floor_so_the_variant_changes_nothing():
    ctx = load_context("TL")
    plain = run("TL", ["missing_middle"], draws=200, context=ctx, use_cache=False)
    on = run(
        "TL",
        {"missing_middle": {"variant": "sf_only_state_floor"}},
        draws=200,
        context=ctx,
        use_cache=False,
    )
    a, b = plain.reforms["missing_middle"], on.reforms["missing_middle"]
    np.testing.assert_array_equal(np.asarray(a.state_draws), np.asarray(b.state_draws))
    assert any("changes nothing" in n for n in b.notes)


def test_statutory_floor_blocks_are_the_four_states():
    from visionhousing.law.place_rights import load_rights

    rights = load_rights()
    assert rights["missing_middle_application"]["states"] == ["VT"]
    floors = {
        s
        for key in ("or_application", "wa_application", "me_application")
        for s in rights[key]["states"]
        if rights[key].get("missing_middle")
    }
    assert floors == {"OR", "WA", "ME"}
