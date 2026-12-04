"""Draw-level accounting on made-up draws: cross-county allocation and sums inside every draw."""

import numpy as np
import pandas as pd
import pytest

from visionhousing.context.robust_forecast.accounting import (
    AccountingError,
    allocate,
    check_draws,
    summarise,
)
from visionhousing.context.robust_forecast.prereg import (
    RegistrationChangedError,
    check,
    fingerprint,
)


def _draws(seed=7, draws=500, counties=3, years=5):
    rng = np.random.default_rng(seed)
    shock = rng.lognormal(0, 0.3, size=(draws, 1, 1))  # shared state shock
    local = rng.lognormal(0, 0.4, size=(draws, counties, years))
    return 100 * shock * local


def test_cross_county_town_gets_units_from_both_counties_once():
    county = np.array([[100.0, 50.0, 30.0], [200.0, 10.0, 0.0]])
    parts = pd.DataFrame(
        {
            "town": ["A", "B", "A", "C"],
            "county": ["001", "001", "003", "003"],
            "weight": [3, 1, 1, 4],
        }
    )
    out, names = allocate(county, ["001", "003", "005"], parts)
    assert names == ["A", "B", "C", "005:remainder"]
    np.testing.assert_allclose(out[0], [75 + 10, 25, 40, 30])
    np.testing.assert_allclose(out.sum(axis=1), county.sum(axis=1))  # nothing lost or doubled


def test_every_draw_adds_up_and_breaks_are_caught():
    cy = _draws()
    total = cy.sum(axis=(1, 2))
    check_draws(cy, total)
    with pytest.raises(AccountingError):
        check_draws(cy, total + np.r_[0.0, 1.0, np.zeros(len(total) - 2)])
    neg = cy.copy()
    neg[0, 0, 0] = -1
    with pytest.raises(AccountingError, match="negative"):
        check_draws(neg, neg.sum(axis=(1, 2)))


def test_percentiles_come_after_the_sum():
    cy = _draws()
    state = summarise(cy.sum(axis=(1, 2)))
    county_p10 = sum(summarise(cy[:, c, :].sum(axis=1))["p10"] for c in range(cy.shape[1]))
    assert state["p10"] > county_p10  # adding county P10s would overstate the low end's width
    assert state["p10"] < state["p50"] < state["p90"]


def test_registration_fingerprint_ignores_comments_but_not_values(tmp_path):
    p = tmp_path / "reg.yaml"
    p.write_text("gate: 0.05  # five percent\nmetric: abs log1p\n")
    h = fingerprint(p)
    p.write_text("# a new comment\ngate: 0.05\nmetric: abs log1p\n")
    assert check(p, h) == h
    p.write_text("gate: 0.04\nmetric: abs log1p\n")
    with pytest.raises(RegistrationChangedError):
        check(p, h)
