"""Rolling-origin plan: mirrored lead and window, no leak, origin-date cutoffs, whole-town folds."""

from datetime import date

import pandas as pd
import pytest

from visionhousing.context.robust_forecast.splits import (
    LeakError,
    SplitPlan,
    assign_whole_folds,
    check_no_leak,
    check_whole_folds,
    input_cutoff_violations,
    latest_vintage,
    matured_origins,
    split_manifest,
)

PLAN = SplitPlan()


def test_shipped_origin_is_mirrored():
    assert PLAN.target_years(2025) == [2027, 2028, 2029, 2030, 2031]
    assert PLAN.target_years(2014) == [2016, 2017, 2018, 2019, 2020]
    assert PLAN.decision_date(2025) == date(2026, 12, 2)
    assert PLAN.last_scored_origin == 2019


def test_training_origins_have_published_outcomes():
    train = matured_origins(PLAN, 2014)
    assert train[0] == PLAN.first_origin == 1994 and train[-1] == 2008
    for o in train:
        assert PLAN.release_date(PLAN.target_years(o)[-1]) <= PLAN.decision_date(2014)
    assert 2009 not in train  # its last target year 2015 is published only in 2016


def test_manifest_passes_and_a_leak_is_caught():
    m = split_manifest(PLAN, range(2004, 2020))
    check_no_leak(PLAN, m)
    assert m["fitted_eligible"].all() and m["scorable"].all()
    leaky = m.copy()
    leaky.loc[0, "training_outcome_last_year"] = leaky.loc[0, "origin"] + 1
    with pytest.raises(LeakError, match="training outcomes"):
        check_no_leak(PLAN, leaky)
    ahead = m.copy()
    ahead.loc[3, "inputs_last_year"] = ahead.loc[3, "origin"] + 1
    with pytest.raises(LeakError, match="not yet published"):
        check_no_leak(PLAN, ahead)


def test_origin_date_cutoffs_and_population_vintage():
    inputs = pd.DataFrame(
        {
            "field": ["permits_2014", "permits_2015", "pop_base2020"],
            "release_date": ["2015-05-31", "2016-05-31", "2021-12-21"],
        }
    )
    bad = input_cutoff_violations(inputs, PLAN.decision_date(2014))
    assert bad["field"].tolist() == ["permits_2015", "pop_base2020"]
    vint = {"v2013": date(2014, 3, 31), "v2014": date(2015, 3, 31), "base2020": date(2021, 12, 21)}
    assert latest_vintage(vint, PLAN.decision_date(2014)) == "v2014"
    assert latest_vintage(vint, date(2000, 1, 1)) is None
    m = split_manifest(PLAN, [2014, 2021], population_vintages=vint, population_used="base2020")
    assert m["population_strict"].tolist() == [False, True]


def test_towns_spanning_counties_stay_in_one_fold():
    parts = pd.DataFrame(
        {
            "town": ["A", "A", "B", "C"],
            "county": ["001", "003", "003", "005"],
            "weight": [10, 90, 5, 5],
        }
    )
    folds = assign_whole_folds(parts, {"001": 0, "003": 1, "005": 2})
    assert folds == {"A": 1, "B": 1, "C": 2}
    rows = parts.assign(fold=parts["town"].map(folds))
    check_whole_folds(rows)
    split = rows.assign(fold=parts["county"].map({"001": 0, "003": 1, "005": 2}))
    with pytest.raises(LeakError, match="A"):
        check_whole_folds(split)
