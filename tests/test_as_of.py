"""The as-of date: the day a reading was checked is kept apart from the day the rule is in force.

``as_of_tests`` in ``assumptions/outcome.yaml``: ``known_and_in_force`` (shipped)
counts a reading only when it was checked by the as-of date and is in force on
it; ``in_force`` (the rule before the restatement) tests only the in-force date.
"""

import pandas as pd
import pytest

from visionhousing.law import inforce
from visionhousing.law.local_readings import (
    counts_from,
    known_on,
    load_local_readings,
    not_counted_on,
)

ROW = {
    "status": "verified",
    "effective_date": "2020-01-01",
    "in_force_by": "",
    "adopted_on": "",
    "reviewed_on": "2026-11-26",
}


def test_the_setting_is_read_from_the_file_and_has_no_default(tmp_path):
    assert inforce.as_of_tests() in inforce.AS_OF_TESTS
    f = tmp_path / "outcome.yaml"
    f.write_text('as_of: "2026-11-24"\n', encoding="utf-8")
    with pytest.raises(KeyError, match="as_of_tests"):
        inforce.as_of_tests(f)
    f.write_text('as_of: "2026-11-24"\nas_of_tests: sometimes\n', encoding="utf-8")
    with pytest.raises(ValueError, match="as_of_tests"):
        inforce.as_of_tests(f)
    assert str(inforce.run_as_of(f)) == "2026-11-24"


def test_a_rule_in_force_long_ago_counts_only_once_checked():
    rows = pd.DataFrame([ROW])
    read, _ = inforce.read_flags(rows, "2026-11-24", tests="known_and_in_force")
    assert not read.iloc[0]  # in force since 2020, but checked after the as-of date
    read, _ = inforce.read_flags(rows, "2026-11-26", tests="known_and_in_force")
    assert read.iloc[0]
    read, _ = inforce.read_flags(rows, "2026-11-24", tests="in_force")
    assert read.iloc[0]  # the earlier rule: only the in-force date
    # no review date: the knowledge test does not hold it back
    assert inforce.known_by({"reviewed_on": None}, pd.Timestamp("2000-01-01").date())


def test_knowledge_date_for_the_statewide_records():
    assert str(inforce.knowledge_date("2026-11-30", tests="known_and_in_force")) == "2026-11-30"
    assert inforce.knowledge_date("2026-11-30", tests="in_force") is None


def test_every_verified_local_reading_counts_on_the_shipped_as_of_date():
    """Vermont and Wyoming: every verified, in-force reading is known on the run's date.

    Ohio, Maine and North Carolina were read on 2026-12-06, after the shipped as-of
    date, so they are left out here (their variants equal the benchmark until the
    as-of date moves; tests/test_law_local_variants.py).
    """
    on = inforce.run_as_of()
    places = [
        p
        for p in load_local_readings().places
        if p.status == "verified" and p.state in ("VT", "WY")
    ]
    assert places
    for p in places:
        assert known_on(p) == p.reviewed_on
        start = counts_from(p)
        if start is not None and start <= on:
            assert not_counted_on(p, on) == "", p.place_id
    late = next(p for p in places if p.place_id == "vt_barre_city")
    why = not_counted_on(late, pd.Timestamp("2026-11-24").date(), tests="known_and_in_force")
    assert why.startswith("checked on 2026-11-26")
    assert not_counted_on(late, pd.Timestamp("2026-11-24").date(), tests="in_force") == ""
