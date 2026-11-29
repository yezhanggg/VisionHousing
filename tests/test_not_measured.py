"""Not measured is not zero; stale stops are not major.

Two rules under test:

- A reform whose statewide value is **not measured** (its run's
  ``status.statewide.shown`` is false: Wyoming's transit-oriented density today)
  is left out of the ranking, the paired win shares and the correlated-uncertainty
  ranking, with a "not measured" label and its reason. It is never ranked as a
  zero. A package that holds it keeps its measured contribution and says so.
- A bus stop whose only matched schedule had ended before it was fetched
  (``frequency`` = ``stale``) is never a major stop, whatever its departures.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from visionhousing.engine import core
from visionhousing.engine import records as rec
from visionhousing.engine.comparisons import Bench, ranking_stability
from visionhousing.engine.comparisons.settings import load_comparisons
from visionhousing.engine.correlated import ranking as correlated_ranking
from visionhousing.engine.registry import ReformResult
from visionhousing.features.transit import TransitRule, is_stale_stop, major_stop_table
from visionhousing.ledger import load_ledger

REPO = Path(__file__).resolve().parents[1]
LABEL = "partial footprint: 135 of 349 bus stops (38.6%) from 1 of 4 agencies have measured service"
HIDDEN = {"statewide": {"shown": False, "min_measured_share": 0.5, "label": LABEL}}
SHOWN = {"statewide": {"shown": True, "min_measured_share": 0.5, "label": "complete"}}


# ---------------------------------------------------------------- the mark


def test_mark_only_when_the_statewide_range_is_hidden():
    assert core.not_measured(None, "TOD") is None
    assert core.not_measured({}, "TOD") is None
    assert core.not_measured(SHOWN, "TOD") is None
    mark = core.not_measured(HIDDEN, "Transit-oriented density")
    assert mark["label"] == "not measured"
    assert mark["reason"] == LABEL
    assert "never counted as zero" in mark["text"]


def _result(status, values=(0.0, 0.0, 0.0, 0.0), key="tod") -> ReformResult:
    draws = np.array([list(values)])
    head = rec.from_draws("added", draws[0], "units", expression="x")
    return ReformResult(
        reform=key, title=key.upper(), level="county", geoids=("00001",), county_of=("00001",),
        added=draws, headline=head, status=status,
    )  # fmt: skip


def test_outcome_carries_a_typed_shown_flag():
    base = np.full(4, 100.0)
    hidden = core._outcome("tod", {}, _result(HIDDEN), ("00001",), base)
    shown = core._outcome("tod", {}, _result(SHOWN), ("00001",), base)
    plain = core._outcome("fees", {}, _result(None, key="fees"), ("00001",), base)
    assert hidden.shown is False and hidden.not_measured["reason"] == LABEL
    assert shown.shown is True and shown.not_measured is None
    assert plain.shown is True and plain.not_measured is None


def test_package_keeps_the_measured_contribution_and_says_so():
    base = np.full(4, 100.0)
    outcomes = {
        "tod": core._outcome("tod", {}, _result(HIDDEN, (1, 2, 3, 4)), ("00001",), base),
        "fees": core._outcome("fees", {}, _result(None, (5, 5, 5, 5), "fees"), ("00001",), base),
    }
    pkg = core._package(("fees", "tod"), outcomes, {}, None, ("00001",), base, 4)
    assert np.array_equal(pkg.state_draws, [6.0, 7.0, 8.0, 9.0])  # measured part is kept
    notes = [n for n in pkg.notes if "measured contribution only" in n]
    assert len(notes) == 1 and "TOD" in notes[0] and LABEL in notes[0]
    plain = core._package(("fees",), outcomes, {}, None, ("00001",), base, 4)
    assert not any("measured contribution" in n for n in plain.notes)


# ---------------------------------------------------------------- the ranking


@pytest.fixture(scope="module")
def cfg():
    return load_comparisons()


def _bench(hide: str | None) -> Bench:
    bench = Bench.build("TL", seed=3, draws=120)
    if hide is not None:
        res = bench.alone(hide)
        bench._alone[f"{hide}|{{}}"] = replace(res, status=HIDDEN)
    return bench


def test_a_not_measured_reform_is_never_ranked_as_zero(cfg):
    measured = ranking_stability(_bench(None), cfg)
    out = ranking_stability(_bench("tod"), cfg)
    assert measured["not_measured"] == []
    assert "tod" not in out["benchmark"]["order"]
    assert "tod" not in out["benchmark"]["ranges"]
    assert "tod" not in out["reforms"]
    assert all("tod" not in (p["higher"], p["lower"]) for p in out["pairs"])
    assert len(out["pairs"]) == 4 * 3 // 2
    assert all("tod" not in c["p50"] and "tod" not in c["order"] for c in out["cases"])
    title = out["titles"]["tod"]
    assert not any(title in p["text"] for p in out["pairs"])
    [mark] = out["not_measured"]
    assert mark["reform"] == "tod" and mark["label"] == "not measured"
    assert mark["reason"] == LABEL
    assert "Not measured, so not ranked" in out["sentence"] and title in out["sentence"]
    # The measured reforms keep their order and their paired shares.
    assert out["benchmark"]["order"] == [k for k in measured["benchmark"]["order"] if k != "tod"]
    old = {(p["higher"], p["lower"]): p for p in measured["pairs"]}
    for p in out["pairs"]:
        twin = old[(p["higher"], p["lower"])]
        assert p["share_draws_higher_adds_more"] == twin["share_draws_higher_adds_more"]
        assert p["text"] == twin["text"]


def test_correlated_ranking_leaves_out_a_not_measured_reform():
    series = {
        "fees": np.array([5.0, 6.0, 7.0]),
        "tod": np.zeros(3),
        "adu": np.array([4.0, 8.0, 1.0]),
    }
    both = correlated_ranking(series, ["fees", "tod", "adu"])
    out = correlated_ranking(series, ["fees", "tod", "adu"], ["tod"])
    assert "tod" in both["order_by_p50"] and both["not_measured"] == []
    assert out["order_by_p50"] == ["fees", "adu"]
    assert "tod" not in out["first_share"]
    assert all("tod" not in k for k in out["pair_share"])
    assert out["not_measured"] == ["tod"]
    assert correlated_ranking(series, ["tod"], ["tod"])["order_by_p50"] == []


# ---------------------------------------------------------------- stale stops


@pytest.fixture(scope="module")
def rule():
    return TransitRule.from_ledger(load_ledger())


def test_stale_stops_are_not_major(rule):
    many = rule.min_bus_departures + 10
    stops = pd.DataFrame(
        {
            "stop_id": ["r", "b", "s", "u", "few"],
            "lat": [40.0, 40.1, 40.2, 40.3, 40.4],
            "lon": [-77.0] * 5,
            "mode": ["rail", "bus", "bus", "bus", "bus"],
            "weekday_departures": [np.nan, many, many, np.nan, 1],
            "frequency": ["mode_only", "counted", "stale", "unknown", "counted"],
        }
    )
    assert is_stale_stop(stops).tolist() == [False, False, True, False, False]
    major = major_stop_table(stops, rule)
    assert major["stop_id"].tolist() == ["r", "b"]
    assert major["kind"].tolist() == ["rail", "bus"]
    flagged = stops.drop(columns=["frequency"]).assign(stale=[False, False, True, False, False])
    assert major_stop_table(flagged, rule)["stop_id"].tolist() == ["r", "b"]
    # A table with no frequency word has no stale stops (Testland).
    assert len(major_stop_table(stops.drop(columns=["frequency"]), rule)) == 3


@pytest.mark.realdata  # reads the built state packs; deselected by make test
@pytest.mark.parametrize("state", ["PA", "MA", "WY", "VT"])
def test_major_stops_by_the_land_rule_equal_the_pack_flag(state, rule):
    path = REPO / "data" / "packs" / state / "transit_stops.csv.gz"
    if not path.exists():
        pytest.skip(f"no {state} pack")
    stops = pd.read_csv(path, dtype={"tract": str, "county": str})
    assert len(major_stop_table(stops, rule)) == int(stops["major"].sum())


def test_parking_transit_rich_rule_drops_stale_stops_too(rule):
    from visionhousing.scenarios.parking import major_stops

    many = rule.min_bus_departures + 10
    stops = pd.DataFrame(
        {
            "lat": [40.0, 40.1, 40.2],
            "lon": [-77.0] * 3,
            "mode": ["rail", "bus", "bus"],
            "weekday_departures": [np.nan, many, many],
            "frequency": ["mode_only", "counted", "stale"],
        }
    )
    kept = major_stops(stops, rule.min_bus_departures)
    assert kept["frequency"].tolist() == ["mode_only", "counted"]
