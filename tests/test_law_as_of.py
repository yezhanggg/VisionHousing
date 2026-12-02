"""The law as-of date moves to the day of the December re-check of the state laws.

``assumptions/outcome.yaml`` keeps the run's as-of date (``as_of``). The Oregon,
Washington and Maine law rows were verified on 2026-12-01, after the shipped as-of date,
so under ``known_and_in_force`` no run sees them until the date moves. The move is made
once the enacted acts of every state with law rows have been re-checked: the re-check
day goes in ``law_recheck.done_on`` and ``as_of`` takes the same day.

These tests fail on purpose while that placeholder is left empty, so a build can never
ship the new states' law rows invisible to every run.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from visionhousing.law.inforce import as_of_tests, run_as_of
from visionhousing.law.timeline import load_timeline

ROOT = Path(__file__).resolve().parents[1]
NEW_STATES = ("OR", "WA", "ME")


def _recheck() -> object:
    data = yaml.safe_load((ROOT / "assumptions" / "outcome.yaml").read_text(encoding="utf-8"))
    return (data.get("law_recheck") or {}).get("done_on")


def test_the_recheck_day_is_set_and_the_as_of_date_is_that_day():
    done = _recheck()
    assert done not in (None, ""), (
        "law_recheck.done_on in assumptions/outcome.yaml is still the placeholder: set it to "
        "the day the December re-check of the enacted acts finished, and as_of to the same day"
    )
    day = done if isinstance(done, date) else date.fromisoformat(str(done))
    assert run_as_of() == day


def test_every_state_law_row_is_known_by_the_as_of_date():
    as_of = run_as_of()
    assert as_of_tests() == "known_and_in_force"
    late = sorted(
        r.record_id
        for r in load_timeline()
        if len(r.jurisdiction) == 2 and r.verified_on is not None and r.verified_on > as_of
    )
    assert not late, f"state law rows verified after the as-of date {as_of}: {late[:5]}"
    for st in NEW_STATES:
        assert [r for r in load_timeline() if r.jurisdiction == st], st
