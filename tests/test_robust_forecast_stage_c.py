"""Tests for the stage C pieces: features, count models, joint draws, metrics and the gate."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from visionhousing.context.robust_forecast import stage_c as sc


def _table(n_counties: int = 4, years=range(1990, 2001)) -> pd.DataFrame:
    rows = []
    for i in range(n_counties):
        for y in years:
            rows.append(
                {
                    "county": f"{i:05d}",
                    "year": y,
                    "units_1": 10 * (i + 1) + (y - 1990),
                    "units_2": 0,
                    "units_3_4": 1,
                    "units_5plus": 2 if y % 2 else 0,
                    "imputed": int(y == 1999),
                }
            )
    return pd.DataFrame(rows)


def test_trailing_and_window():
    units, imp = sc.wide_units(_table())
    assert sc.trailing_mean(units, 1995, 3).iloc[0] == pytest.approx(14 + 1 + 4 / 3)
    assert sc.window_total(units, 1993, 2, 5).iloc[0] == units.loc[:, 1995:1999].sum(axis=1).iloc[0]
    assert imp.loc["00000", 1999] == 1


def test_features_use_only_data_to_origin():
    t = _table()
    pop = pd.Series(1000.0, index=[f"{i:05d}" for i in range(4)])
    a = sc.features(t, 1996, pop)
    b = sc.features(pd.concat([t, t.assign(year=t.year + 20)]), 1996, pop)
    pd.testing.assert_frame_equal(a, b)
    assert list(a.columns) == [*sc.FEATURES, "log_pop"]
    shares = a[["share_1", "share_2", "share_3_4", "share_5plus"]].sum(axis=1)
    assert np.allclose(shares, 1.0)


def test_poisson_ridge_recovers_rate_and_shrinks():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(2000, 2))
    off = np.log(rng.uniform(50, 500, 2000))
    y = rng.poisson(np.exp(-2 + 0.5 * x[:, 0] + off))
    m = sc.PoissonRidge(1e-6).fit(x, y, off)
    assert m.beta[1] / m.sd_x[0] == pytest.approx(0.5, abs=0.05)
    big = sc.PoissonRidge(100).fit(x, y, off)
    assert abs(big.beta[1]) < abs(m.beta[1]) / 2
    assert np.all(m.predict(x, off) > 0)


def test_shallow_boost_fits_a_step_and_stages():
    rng = np.random.default_rng(1)
    x = rng.uniform(size=(600, 3))
    off = np.zeros(600)
    y = rng.poisson(np.where(x[:, 0] > 0.5, 20.0, 2.0))
    m = sc.ShallowBoost(0.1, 100).fit(x, y, off)
    hi = m.predict(np.array([[0.9, 0.5, 0.5]]), np.zeros(1))[0]
    lo = m.predict(np.array([[0.1, 0.5, 0.5]]), np.zeros(1))[0]
    assert hi == pytest.approx(20, rel=0.2) and lo == pytest.approx(2, rel=0.3)
    early = m.predict(np.array([[0.9, 0.5, 0.5]]), np.zeros(1), rounds=5)[0]
    assert abs(early - 20) > abs(hi - 20)


def test_fold_of_is_sorted_fips_mod_5():
    f = sc.fold_of(["42003", "42001", "42005", "42007", "42009", "42011"])
    assert f == {"42001": 0, "42003": 1, "42005": 2, "42007": 3, "42009": 4, "42011": 0}


def test_joint_draws_sum_and_shared_shock():
    hist = pd.DataFrame(
        {"origin": [1, 1, 2, 2], "size_class": [0, 1, 0, 1], "log_err": [0.5, 0.5, -0.5, -0.5]}
    )
    d = sc.joint_draws(np.array([100.0, 50.0]), np.array([0, 1]), hist, draws=500, seed=0)
    assert d.shape == (2, 500) and np.all(d >= 0)
    # residuals are zero, so both counties move together with the shock
    ratio = np.log1p(d[0]) - np.log1p(100.0)
    assert np.allclose(ratio, np.log1p(d[1]) - np.log1p(50.0))
    p10, p50, p90 = sc.quantiles(d.sum(axis=0))
    assert p10 <= p50 <= p90


def test_size_classes_and_metrics():
    assert list(sc.size_classes(np.array([5, 1, 9, 3, 7, 2]))) == [1, 0, 2, 1, 2, 0]
    assert sc.abs_log_error(0, 0) == 0
    assert sc.interval_score(10, 20, 15) == 10
    assert sc.interval_score(10, 20, 5) == 10 + 50
    assert sc.interval_score(10, 20, 25) == 10 + 50


def test_sign_test():
    assert sc.sign_test_p(16, 0) == pytest.approx(2**-16)
    assert sc.sign_test_p(0, 0) == 1.0
    assert sc.sign_test_p(12, 4) == pytest.approx(0.0384, abs=1e-4)


def _frame(errs, is80, cov):
    return pd.DataFrame(
        {"err": errs, "is80": is80, "covered": cov}, index=range(2004, 2004 + len(errs))
    )


def test_gate_fail_inconclusive_pass_logic():
    ref = _frame([0.2] * 16, [100] * 16, [True] * 16)
    good = _frame([0.1] * 16, [90] * 16, [True] * 13 + [False] * 3)
    overall, parts = sc.gate(good, ref, [2004, 2009, 2014, 2019], 0.30, 0.30, None)
    assert overall == "inconclusive"  # coverage and transfer cannot pass with 4 periods
    assert [p.status for p in parts[:2]] == ["pass", "pass"]
    bad = _frame([0.3] * 16, [90] * 16, [True] * 16)
    assert sc.gate(bad, ref, [2004, 2009, 2014, 2019], 0.30, 0.30, None)[0] == "fail"
    worse_county = sc.gate(good, ref, [2004, 2009, 2014, 2019], 0.40, 0.30, None)
    assert worse_county[0] == "fail"
    full = sc.gate(good, ref, [2004], 0.3, 0.3, {"VT": (0.1, 0.2)}, independent_periods=12)
    assert full[1][1].status == "fail"  # fewer than 3 nonoverlapping origins available
