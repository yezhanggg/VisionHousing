"""No look-ahead and no peeking at held-out places, checked on the synthetic example.

The county model may learn only from windows whose five target years had all
happened by the origin, and never from the counties it is tested on when a
region is held out. These tests check it the hard way:

- **NaN poison.** Every permit count after the origin is replaced by ``NaN``.
  If any input, target, scaling, bin, grid choice, error pool or range used a
  later year, a number would change or turn into ``NaN``. Every fitted number
  must be identical.
- **Fold membership.** No training row is unmatured, and no held-out county
  is in any training set; a row that breaks either rule is refused.
- **Target rows stay unseen.** Changing the target counties' own target values
  changes no fitted number.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from visionhousing.context.county_model import folds as fd
from visionhousing.context.county_model.features import build_table, features_at
from visionhousing.context.county_model.panel import load_panel
from visionhousing.context.county_model.pipeline import fixture_plan
from visionhousing.context.county_model.settings import load_settings
from visionhousing.context.county_model.study import MODELS, fit_at_origin, study_jobs

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "context" / "county_model"
ORIGIN = 2013


@pytest.fixture(scope="module")
def setup():
    settings = load_settings()
    plan = fixture_plan(settings)
    panel = load_panel(settings, fixture=FIXTURE)
    return plan, panel, build_table(panel, plan)


POISONS = [np.nan, 0.0, 1e9]
"""Values written over every later year: not a number, zero (which the empty-years input
counts) and a huge count (which any sum, mean or maximum would show)."""


def _poison(panel, origin, value=np.nan):
    later = panel.years > origin
    units = panel.units.copy()
    reported = panel.reported.copy()
    units[:, later, :] = value
    reported[:, later] = value
    return replace(panel, units=units, reported=reported)


def _numbers(fit):
    """Every number a fit produces before any actual value of a target county is read."""
    out = {}
    for m, mf in fit.models.items():
        out[f"{m}.rate"] = mf.rate
        out[f"{m}.p10"] = mf.p10
        out[f"{m}.p90"] = mf.p90
        out[f"{m}.ends"] = np.concatenate([mf.ends.lo, mf.ends.hi])
        out[f"{m}.state"] = np.concatenate([mf.state_p10, mf.state_p50, mf.state_p90])
        out[f"{m}.state_ends"] = np.array(mf.state_ends[:2])
        out[f"{m}.first"] = np.concatenate([mf.p10_first, mf.p90_first])
        out[f"{m}.state_first"] = np.concatenate([mf.state_p10_first, mf.state_p90_first])
        if mf.fitted is not None and hasattr(mf.fitted, "coef"):
            out[f"{m}.coef"] = np.concatenate([[mf.fitted.intercept], mf.fitted.coef])
        if mf.fitted is not None and hasattr(mf.fitted, "value"):
            out[f"{m}.trees"] = mf.fitted.value.ravel()
    return out


@pytest.mark.parametrize("value", POISONS)
def test_inputs_at_an_origin_never_read_a_later_year(setup, value):
    plan, panel, table = setup
    poisoned = build_table(_poison(panel, ORIGIN, value), plan)
    for o in table.origins:
        if o <= ORIGIN:
            np.testing.assert_array_equal(poisoned.inputs[o], table.inputs[o])
            np.testing.assert_array_equal(poisoned.shipped_rule[o], table.shipped_rule[o])
            assert poisoned.national[o] == table.national[o]
        if o + plan.lead + plan.horizon - 1 <= ORIGIN:
            np.testing.assert_array_equal(poisoned.counts[o], table.counts[o])


def test_the_feature_builder_refuses_a_panel_that_runs_past_the_origin(setup):
    plan, panel, table = setup
    with pytest.raises(ValueError, match="years <= "):
        features_at(panel, ORIGIN, plan, table.distance)


@pytest.mark.parametrize("value", POISONS)
@pytest.mark.parametrize("holdout", ["out_of_time", "space_and_time"])
def test_nan_poison_after_the_origin_changes_no_fitted_number(setup, holdout, value):
    plan, panel, table = setup
    poisoned = build_table(_poison(panel, ORIGIN, value), plan)
    every = np.ones(panel.n, dtype=bool)
    if holdout == "out_of_time":
        train, target, spatial = every, every, False
    else:
        target = panel.division == 5
        train, spatial = ~target, True
    kw = {"holdout": holdout, "spatial": spatial}
    a = _numbers(fit_at_origin(table, plan, ORIGIN, train, target, **kw))
    b = _numbers(fit_at_origin(poisoned, plan, ORIGIN, train, target, **kw))
    assert set(a) == set(b) and len(a) >= 4 * 8
    for key in a:
        assert np.all(np.isfinite(b[key])), key
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


def test_the_poison_test_would_catch_a_leak(setup):
    """Poisoning the origin year itself (which a fit may read) must change the fit."""
    plan, panel, _ = setup
    poisoned = build_table(_poison(panel, ORIGIN - 1), plan)
    every = np.ones(panel.n, dtype=bool)
    with pytest.raises(ValueError):
        fit_at_origin(poisoned, plan, ORIGIN, every, every, holdout="out_of_time", spatial=False)


def test_target_values_of_the_tested_counties_are_never_read(setup):
    plan, panel, table = setup
    every = np.ones(panel.n, dtype=bool)
    a = _numbers(fit_at_origin(table, plan, ORIGIN, every, every, holdout="x", spatial=False))
    counts = dict(table.counts)
    counts[ORIGIN] = counts[ORIGIN] * 7.0 + 3.0  # the tested windows' real totals
    b = _numbers(
        fit_at_origin(
            replace(table, counts=counts), plan, ORIGIN, every, every, holdout="x", spatial=False
        )
    )
    for key in a:
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


def test_every_training_row_is_matured_and_outside_the_held_out_group(setup):
    plan, panel, table = setup
    jobs = study_jobs(table, plan, plan.oot_origins())
    kinds = {j[1] for j in jobs}
    assert {"out_of_time", "space_and_time", *plan.named} <= kinds
    for origin, holdout, group, train, target, spatial in jobs:
        fit = fit_at_origin(
            table,
            plan,
            origin,
            train,
            target,
            holdout=holdout,
            group=group,
            spatial=spatial,
            models=("shipped_rule",),
        )
        rows = fit.rows
        assert (rows.origin + plan.lead + plan.horizon - 1 <= origin).all()
        assert rows.origin.min() >= plan.first_origin
        if spatial:
            assert not target[rows.county].any(), (origin, holdout, group)
            assert set(np.flatnonzero(target)) == set(fit.target.tolist())
        else:
            assert set(rows.county.tolist()) == set(range(panel.n))


def test_the_division_and_named_groups_cover_what_the_rules_say(setup):
    plan, panel, _ = setup
    divs = fd.division_masks(panel)
    assert len(divs) == 9 and sum(m.sum() for m in divs.values()) == panel.n
    named = fd.named_masks(panel, plan.named)
    assert set(panel.state[named["midwest"]]) == {"OH", "IN", "IL", "MN", "IA", "MO"}
    assert set(panel.state[named["rust_belt"]]) == {"OH", "IN", "IL", "PA"}
    assert "TX" in set(panel.state[named["sun_belt"]]) and "PA" not in set(
        panel.state[named["sun_belt"]]
    )


def test_a_leaking_row_is_refused(setup):
    plan, panel, _ = setup
    every = np.ones(panel.n, dtype=bool)
    rows = fd.training_rows(plan, ORIGIN, every, range(plan.first_origin, 2026))
    late = fd.TrainingRows(county=rows.county, origin=rows.origin + 1, fit_origin=ORIGIN)
    with pytest.raises(fd.LeakError, match="unmatured"):
        fd.check_training(late, plan, None)
    held = panel.division == 1
    with pytest.raises(fd.LeakError, match="held-out"):
        fd.check_training(rows, plan, held)
    with pytest.raises(ValueError, match="spatial"):
        fit_at_origin(setup[2], plan, ORIGIN, every, held, holdout="space_and_time", spatial=True)


def test_grid_choice_folds_keep_each_state_whole():
    states = np.array(["PA", "PA", "OH", "TX", "TX", "CA", "NY", "NY", "WY", "VT", "MA"])
    f = fd.state_folds(states, 5, 0)
    for s in set(states):
        assert len(set(f[states == s])) == 1
    assert set(f) == set(range(5))
    np.testing.assert_array_equal(f, fd.state_folds(states, 5, 0))


def test_all_four_models_are_fitted_by_default(setup):
    plan, panel, table = setup
    every = np.ones(panel.n, dtype=bool)
    fit = fit_at_origin(table, plan, ORIGIN, every, every, holdout="out_of_time", spatial=False)
    assert tuple(fit.models) == MODELS


def test_scaling_bins_and_grid_choice_never_see_the_tested_rows(setup):
    """Changing the tested counties' own inputs moves their estimates, never the fit."""
    plan, panel, table = setup
    every = np.ones(panel.n, dtype=bool)
    inputs = dict(table.inputs)
    inputs[ORIGIN] = inputs[ORIGIN] * 3.0 + 1.0
    kw = {"holdout": "out_of_time", "spatial": False}
    a = fit_at_origin(table, plan, ORIGIN, every, every, **kw)
    b = fit_at_origin(replace(table, inputs=inputs), plan, ORIGIN, every, every, **kw)
    pa, pb = a.models["poisson"].fitted, b.models["poisson"].fitted
    np.testing.assert_array_equal(pa.coef, pb.coef)
    np.testing.assert_array_equal(pa.scaler.mean, pb.scaler.mean)
    ta, tb = a.models["trees"].fitted, b.models["trees"].fitted
    for ea, eb in zip(ta.binner.edges, tb.binner.edges, strict=True):
        np.testing.assert_array_equal(ea, eb)
    np.testing.assert_array_equal(ta.value, tb.value)
    for m in ("poisson", "trees"):
        assert a.models[m].chosen == b.models[m].chosen
        np.testing.assert_array_equal(a.models[m].ends.lo, b.models[m].ends.lo)
    assert not np.array_equal(a.models["poisson"].rate, b.models["poisson"].rate)


def test_held_out_targets_are_never_read_in_space_and_time(setup):
    """The held-out division's targets set to NaN at every origin change no fitted number."""
    plan, panel, table = setup
    target = panel.division == 5
    counts = {o: np.where(target, np.nan, c) for o, c in table.counts.items()}
    kw = {"holdout": "space_and_time", "spatial": True}
    a = _numbers(fit_at_origin(table, plan, ORIGIN, ~target, target, **kw))
    b = _numbers(fit_at_origin(replace(table, counts=counts), plan, ORIGIN, ~target, target, **kw))
    for key in a:
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)
