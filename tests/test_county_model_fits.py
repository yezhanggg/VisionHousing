"""The county model's fitting parts on small made-up data: Poisson, trees, ranges, measures, types.

Each test builds its own data from a fixed seed, so the truth is known: the
Poisson fit must recover known coefficients, the trees must find a step, the
range rule must take the right order statistics, the words rule must say what
was fixed in advance, and K-means must give the same named types every time.
No real data and no network.
"""

from __future__ import annotations

import numpy as np
import pytest

from visionhousing.context.county_model import growth_types as gt
from visionhousing.context.county_model import measures as ms
from visionhousing.context.county_model import ranges as rg
from visionhousing.context.county_model.explain import permutation_rises
from visionhousing.context.county_model.poisson import Scaler, fit_poisson, objective
from visionhousing.context.county_model.trees import Binner, fit_trees

OFF = 0.1


def _poisson_data(n: int = 20_000, seed: int = 0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3)) * np.array([1.0, 2.0, 0.5]) + np.array([0.0, 1.0, -1.0])
    residents = np.exp(rng.normal(10, 1, n))
    offset = np.log(5 * residents / 1000)
    true_b0, true_b = 0.8, np.array([0.5, -0.2, 0.3])
    z = (x - x.mean(axis=0)) / x.std(axis=0)
    y = rng.poisson(np.exp(true_b0 + z @ true_b + offset))
    return x, y, offset, true_b0, true_b


def test_irls_recovers_known_coefficients():
    x, y, offset, b0, b = _poisson_data()
    fit = fit_poisson(x, y, offset, penalty=1e-6)
    assert fit.converged
    assert fit.intercept == pytest.approx(b0, abs=0.01)
    np.testing.assert_allclose(fit.coef, b, atol=0.01)


def test_ridge_penalty_shrinks_towards_the_average_county():
    x, y, offset, *_ = _poisson_data(5_000)
    sizes = [np.abs(fit_poisson(x, y, offset, penalty=p).coef).sum() for p in (0.01, 1, 100)]
    assert sizes[0] > sizes[1] > sizes[2]
    assert sizes[2] < 0.05 * sizes[0]


def test_irls_lands_on_the_minimum_of_the_stated_objective():
    x, y, offset, *_ = _poisson_data(3_000)
    fit = fit_poisson(x, y, offset, penalty=0.5)
    z = np.column_stack([np.ones(len(y)), fit.scaler.apply(x)])
    beta = np.concatenate([[fit.intercept], fit.coef])
    best = objective(beta, z, y, offset, 0.5)
    rng = np.random.default_rng(1)
    for _ in range(20):
        assert objective(beta + rng.normal(0, 1e-3, beta.size), z, y, offset, 0.5) >= best


def test_scaler_learns_from_training_rows_and_zeroes_a_constant_input():
    x = np.array([[1.0, 5.0], [3.0, 5.0], [5.0, 5.0]])
    s = Scaler.of(x)
    np.testing.assert_allclose(s.apply(x)[:, 0], [-1.2247449, 0.0, 1.2247449], rtol=1e-6)
    assert (s.apply(np.array([[9.0, 7.0]]))[:, 1] == 0).all()


def test_poisson_refuses_bad_inputs():
    with pytest.raises(ValueError):
        fit_poisson(np.zeros((3, 1)), np.array([1.0, -1.0, 2.0]), np.zeros(3), 1.0)


def _step_data(n: int = 4_000, seed: int = 2):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 4))
    t = np.where(x[:, 1] > 0.4, 2.0, 0.0) + 0.5 * (x[:, 3] > -0.5) + rng.normal(0, 0.1, n)
    return x, t


@pytest.mark.parametrize("depth", [1, 2])
def test_trees_beat_the_mean_on_a_step(depth):
    x, t = _step_data()
    m = fit_trees(
        x, t, rounds=150, depth=depth, rate=0.1, bins=32, min_leaf=50, subsample=0.7, seed=0
    )
    xt, tt = _step_data(2_000, seed=3)
    mse = float(((m.predict(xt) - tt) ** 2).mean())
    assert mse < 0.1 * float(((tt - tt.mean()) ** 2).mean())


def test_trees_are_repeatable_and_respect_the_minimum_leaf():
    x, t = _step_data(1_000)
    kw = {"rounds": 30, "depth": 2, "rate": 0.1, "bins": 32, "min_leaf": 50, "subsample": 0.7}
    a, b = fit_trees(x, t, seed=0, **kw), fit_trees(x, t, seed=0, **kw)
    np.testing.assert_array_equal(a.value, b.value)
    np.testing.assert_array_equal(a.feature, b.feature)
    c = fit_trees(x, t, seed=1, **kw)
    assert not np.array_equal(a.value, c.value)
    # every question leaves at least min_leaf rows of the whole sample on each side
    codes = a.binner.codes(x)
    for tree in range(kw["rounds"]):
        f, cut = a.feature[tree, 0], a.cut[tree, 0]
        if f >= 0:
            right = codes[:, f] > cut
            assert right.sum() >= 50 and (~right).sum() >= 50


def test_tree_rate_is_never_below_zero_and_bins_use_training_quantiles():
    x, t = _step_data(500)
    m = fit_trees(
        np.abs(x), t - 5, rounds=5, depth=1, rate=0.5, bins=8, min_leaf=20, subsample=1.0, seed=0
    )
    assert (m.rate_of(np.abs(x), OFF) >= 0).all()
    b = Binner.of(x, 8)
    assert all(len(e) <= 7 for e in b.edges)
    assert b.codes(x).max() <= 7


def test_order_statistic_ends_match_the_baseline_rule():
    errors = np.arange(1, 20, dtype=float)  # n = 19 -> k_lo = 2, k_hi = 18
    lo, hi = rg.pool_ends(errors, (0.1, 0.9))
    assert (lo, hi) == (2.0, 18.0)
    assert np.isnan(rg.pool_ends(np.array([]), (0.1, 0.9))[0])


def test_small_classes_use_the_whole_pool():
    rng = np.random.default_rng(4)
    errors = rng.normal(size=1_000)
    classes = np.where(np.arange(1_000) < 950, 0, 1)
    ends = rg.class_ends(errors, classes, 2, 200, (0.1, 0.9))
    assert not ends.pooled[0] and ends.pooled[1]
    assert (ends.lo[1], ends.hi[1]) == ends.whole


def test_ranges_hold_the_middle_and_never_go_below_zero():
    est = np.array([0.0, 1.0, 5.0])
    p10, p90 = rg.apply_ends(est, np.full(3, -3.0), np.full(3, 0.5), OFF)
    assert (p10 >= 0).all() and (p10 <= est).all() and (p90 >= est).all()
    p10, p90 = rg.apply_ends(est, np.full(3, 0.2), np.full(3, 0.4), OFF)  # both ends above
    np.testing.assert_array_equal(p10, est)


def test_window_measures_count_coverage_error_width_and_independent_windows():
    est = np.array([1.0, 2.0, 3.0, 4.0])
    m = ms.window_measures(
        est,
        est * 0.5,
        est * 1.5,
        np.array([1.2, 4.0, 3.0, 4.1]),
        np.array([1.0, 1.0, 1.0, 10.0]),
        np.array([2010, 2011, 2015, 2016]),
        horizon=5,
        log_offset=OFF,
        band=(0.75, 0.85),
    )
    assert (m["windows"], m["covered"], m["coverage"]) == (4, 3, 0.75)
    assert m["independent"] == 2 and m["band"] == "inside"
    assert m["width"] == pytest.approx(1.0)
    assert m["w_coverage"] == pytest.approx(12 / 13)
    assert m["w_middle_error"] == pytest.approx(np.log(4.2 / 4.1))


def test_weighted_median_is_the_first_value_reaching_half_the_weight():
    assert ms.weighted_median(np.array([3.0, 1.0, 2.0]), np.array([1.0, 1.0, 2.0])) == 2.0
    assert np.isnan(ms.weighted_median(np.array([]), np.array([])))


@pytest.mark.parametrize(
    ("err", "cov", "want"),
    [
        (0.95, 0.80, "more_accurate"),
        (0.95, 0.70, "about_as_accurate"),  # lower error but coverage under the band
        (0.96, 0.80, "about_as_accurate"),  # under 5% lower
        (1.05, 0.80, "less_accurate"),
        (1.04, 0.80, "about_as_accurate"),
    ],
)
def test_the_words_rule_is_the_pre_stated_one(err, cov, want):
    shipped = {"middle_error": 1.0, "coverage": 0.8}
    assert ms.verdict({"middle_error": err, "coverage": cov}, shipped, (0.75, 0.85), 0.05) == want


def test_trees_are_named_only_by_the_five_percent_rule():
    p = {"middle_error": 1.0, "coverage": 0.8}
    assert ms.named_model({"middle_error": 0.95, "coverage": 0.8}, p, (0.75, 0.85), 0.05) == "trees"
    assert (
        ms.named_model({"middle_error": 0.96, "coverage": 0.8}, p, (0.75, 0.85), 0.05) == "poisson"
    )
    assert (
        ms.named_model({"middle_error": 0.5, "coverage": 0.9}, p, (0.75, 0.85), 0.05) == "poisson"
    )


def _types_settings(**kw):
    base = {"k": 3, "restarts": 20, "seed": 0, "max_iterations": 300}
    base.update({"names": ["growing", "steady", "shrinking"], "also_report_k": [2, 3, 4]})
    base.update(kw)
    return base


def _three_groups(seed: int = 5):
    rng = np.random.default_rng(seed)
    centres = np.array(
        [[1.0, 0.2, 8.0, 40.0, 3.0], [0.5, 0.0, 1.0, 0.0, 0.0], [0.0, -0.2, -5.0, -20, -4.0]]
    )
    return np.vstack([c + rng.normal(0, [0.1, 0.05, 1.0, 5.0, 1.0], size=(60, 5)) for c in centres])


def test_kmeans_is_repeatable_and_names_follow_the_centres():
    raw = _three_groups()
    a = gt.growth_types(raw, _types_settings())
    b = gt.growth_types(raw, _types_settings())
    np.testing.assert_array_equal(a.type, b.type)
    assert a.names == ("growing", "steady", "shrinking")
    assert list(a.centres[:, 2]) == sorted(a.centres[:, 2], reverse=True)  # population change
    assert (a.type[:60] == 0).all() and (a.type[60:120] == 1).all() and (a.type[120:] == 2).all()
    assert a.counts.tolist() == [60, 60, 60]
    assert a.wcss[2] > a.wcss[3] > a.wcss[4]


def test_kmeans_refuses_a_county_without_inputs():
    raw = _three_groups()
    raw[0, 1] = np.nan
    with pytest.raises(ValueError):
        gt.growth_types(raw, _types_settings())


def test_a_noise_input_gets_about_zero_importance():
    rng = np.random.default_rng(6)
    n = 6_000
    x = np.column_stack([rng.normal(size=n), rng.normal(size=n)])  # input 1 is pure noise
    residents = np.full(n, 50_000.0)
    offset = np.log(5 * residents / 1000)
    y = rng.poisson(np.exp(1.0 + 0.6 * x[:, 0] + offset))
    fit = fit_poisson(x[:3_000], y[:3_000], offset[:3_000], penalty=0.01)
    rate = 1000 * y[3_000:] / (5 * residents[3_000:])
    rises = permutation_rises(
        [fit.rate], [x[3_000:]], np.log(rate + OFF), repeats=10, seed=0, log_offset=OFF
    )
    mean = rises.mean(axis=0)
    assert mean[0] > 0.1
    assert abs(mean[1]) < 0.01


def test_recentre_moves_each_origin_to_the_shipped_rules_median():
    origins = np.array([2000, 2000, 2000, 2001, 2001])
    own = np.array([1.0, 2.0, 6.0, -1.0, 3.0])  # medians 2.0 and 1.0
    shipped = np.array([0.5, 0.0, 9.0, 4.0, -2.0])  # medians 0.5 and 1.0
    got = rg.recentre(own, origins, shipped)
    np.testing.assert_allclose(
        got, own - np.array([2, 2, 2, 1, 1]) + np.array([0.5, 0.5, 0.5, 1, 1])
    )


def test_poisson_inputs_are_held_at_the_edge_of_the_training_values():
    x, y, offset, *_ = _poisson_data(3_000)
    fit = fit_poisson(x, y, offset, penalty=0.1)
    s = fit.scaler
    np.testing.assert_array_equal(s.apply(x), (x - s.mean) / s.sd)  # training rows untouched
    edge = x[:1].copy()
    edge[0, 0] = x[:, 0].max()
    far = edge.copy()
    far[0, 0] = x[:, 0].max() + 100.0
    assert fit.rate(far)[0] == fit.rate(edge)[0]
    low = edge.copy()
    low[0, 0] = x[:, 0].min() - 100.0
    edge[0, 0] = x[:, 0].min()
    assert fit.rate(low)[0] == fit.rate(edge)[0]
