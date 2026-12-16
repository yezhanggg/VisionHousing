"""TOD in a state whose pack has no network walkshed table: said on every screen that shows TOD.

- the engine's TOD run carries one plain note that the land near stops is measured in a
  straight line and that the street-network alternatives are not in this build (Testland has
  no walkshed table; with one, the note is gone);
- the transit status view (the TOD screen's status block, its funnel "Explain" and the
  county page) carries that same note, word for word, as ``walk_note``;
- the alternatives table marks the three "walk on the street network" rows as not built,
  with the reason, when the pack has no walkshed table, and builds them when it has one;
- the documents' states-at-a-glance table reads the walkshed status from each state's
  saved alternatives, with the row's own reason, never a fixed word.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import pytest

import gen_docs_tables as g
from visionhousing.api import alternatives as alt
from visionhousing.api.status_view import view_of
from visionhousing.engine.adapters import NO_WALKSHED_LEAD
from visionhousing.engine.context import load_context
from visionhousing.engine.core import run
from visionhousing.engine.variants import load_variants

DRAWS = 40
NETWORK_ROWS = (
    "tod_network_half_mile",
    "tod_network_quarter_mile",
    "tod_network_three_quarter_mile",
)


@pytest.fixture(scope="module")
def ctx():
    return load_context("TL")


def _walk_table(tracts: pd.DataFrame) -> pd.DataFrame:
    """A small made-up walkshed table: network acres a fixed share of each tract's land."""
    acres = tracts["land_area_m2"].to_numpy(dtype=float) / 4046.8564224
    out = pd.DataFrame({"geoid": tracts["geoid"].astype(str), "tract_acres": acres})
    for lab, share in (("0_25mi", 0.02), ("0_50mi", 0.06), ("0_75mi", 0.12)):
        out[f"straight_acres_{lab}"] = acres * share * 1.3
        out[f"network_acres_{lab}"] = acres * share
        out[f"fallback_acres_{lab}"] = acres * share * 0.25
    return out


@pytest.fixture(scope="module")
def walk_ctx(ctx):
    return replace(ctx, transit_walk=_walk_table(ctx.tracts))


def _walk_notes(outcome) -> list[str]:
    return [n for n in outcome.notes if n.startswith(NO_WALKSHED_LEAD)]


def test_benchmark_tod_says_straight_line_when_the_pack_has_no_walksheds(ctx, walk_ctx):
    assert ctx.transit_walk is None
    tod = run("TL", ["tod"], draws=DRAWS, context=ctx, use_cache=False).reforms["tod"]
    notes = _walk_notes(tod)
    assert len(notes) == 1
    assert "straight line" in notes[0] and "not in this build" in notes[0]
    with_walk = run("TL", ["tod"], draws=DRAWS, context=walk_ctx, use_cache=False).reforms["tod"]
    assert _walk_notes(with_walk) == []


def test_network_walk_asked_without_walksheds_gives_one_note(ctx):
    asked = run(
        "TL", {"tod": {"variant": "tod_network_half_mile"}}, draws=DRAWS, context=ctx,
        use_cache=False,
    ).reforms["tod"]  # fmt: skip
    notes = _walk_notes(asked)
    assert len(notes) == 1 and "asked for" in notes[0]


def _reply(notes: list[str]) -> dict:
    row = {"geoid": "TL", "bus_stops": 2, "bus_stops_measured": 2, "completeness": "complete"}
    return {
        "reform_results": {
            "tod": {
                "title": "Transit-oriented density",
                "added": {"p10": 1.0, "p50": 2.0, "p90": 3.0, "unit": "units"},
                "notes": notes,
                "status": {
                    "stages": ["discovered"],
                    "state": {**row, "discovered": "yes"},
                    "counties": {"99001": {**row, "geoid": "99001", "discovered": "yes"}},
                    "statewide": {"shown": True, "min_measured_share": 0.5, "label": ""},
                },
            }
        }
    }


def test_status_view_carries_the_engine_note_word_for_word(ctx):
    tod = run("TL", ["tod"], draws=DRAWS, context=ctx, use_cache=False).reforms["tod"]
    note = _walk_notes(tod)[0]
    v = view_of(_reply(["Distance: 1/2 mile.", note]), "tod")
    assert v["walk_note"] == note
    assert view_of(_reply(["Distance: 1/2 mile."]), "tod")["walk_note"] is None


def test_network_rows_are_not_built_without_a_walkshed_table(ctx):
    v = load_variants()["tod_network_half_mile"]
    reason = alt.walk_gap(v, ctx)
    assert reason and "walkshed" in reason
    assert alt.walk_gap(load_variants()["tod_lowrise"], ctx) is None


def test_network_rows_are_built_with_a_walkshed_table(walk_ctx):
    v = load_variants()["tod_network_half_mile"]
    assert alt.walk_gap(v, walk_ctx) is None
    only_tod = replace(walk_ctx, scenarios={"tod": walk_ctx.scenarios["tod"]})
    table = alt._clean(alt.build_alternatives(only_tod, seed=0, draws=DRAWS))
    rows = {r["id"]: r for r in table["reforms"]["tod"]["rows"]}
    for name in NETWORK_ROWS:
        assert rows[name]["status"] == "built", rows[name]
        assert rows[name]["added"]["mid"]


def test_states_table_reads_the_walkshed_status_from_the_saved_rows():
    def alt_of(status: str, absent: str = "") -> dict:
        row = {"id": "tod_network_half_mile", "status": status}
        if absent:
            row["absent"] = absent
        return {"reforms": {"tod": {"rows": [row]}}}

    assert g._walk_words(alt_of("built")) == "built"
    why = "Not in this build: this state's pack has no walkshed table yet."
    assert g._walk_words(alt_of("not_built", why)) == (
        "not built: this state's pack has no walkshed table yet"
    )
    assert g._walk_words(alt_of("not_built")) == "not built"
    assert g._walk_words(None) == "not in this build"


def test_a_state_that_failed_the_walk_check_says_so(ctx):
    v = load_variants()["tod_network_half_mile"]
    maine = replace(ctx, state="ME")  # Maine's build failed the check: no walkshed table
    reason = alt.walk_gap(v, maine)
    assert reason.startswith("Not in this build: the mapped streets") and "50%" in reason
    assert "{floor}" not in reason
    assert alt.walk_gap(v, ctx) != reason  # a state not in the failed list keeps the plain gap
    row = {"id": "tod_network_half_mile", "status": "not_built", "absent": reason}
    cell = g._walk_words({"reforms": {"tod": {"rows": [row]}}})
    assert cell.startswith("not built: the mapped streets near this state's major stops failed")


def test_a_network_run_cites_the_states_own_walking_network(walk_ctx):
    def sources(state: str) -> set[str]:
        c = replace(walk_ctx, state=state, scenarios={"tod": walk_ctx.scenarios["tod"]})
        res = run(state, {"tod": {"walk": "network"}}, draws=DRAWS, context=c, use_cache=False)
        out = res.reforms["tod"]
        return {s for r in out.records.values() for s in r.source_ids}

    assert "overture_transportation_walk" in sources("OH")
    assert "osm_overpass_walk" not in sources("OH")
    assert "osm_overpass_walk" in sources("TL")
