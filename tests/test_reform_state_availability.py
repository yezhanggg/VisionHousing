"""Every registered reform runs on Testland, and a state bill is refused in another state.

A state bill (for example Pennsylvania's SB 1346) is written against one state's law.
On another state's pack it used to crash deep inside the ADU module (a pandas
"Buffer has wrong number of dimensions" error on Maine). The engine now refuses it up
front with ``ReformNotAvailableError`` and the API answers 400 ``reform_not_available``.
"""

from __future__ import annotations

import dataclasses

import pandas as pd
import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app
from visionhousing.engine import REGISTRY
from visionhousing.engine.core import _context, run
from visionhousing.engine.registry import (
    REFORM_STATES,
    ReformNotAvailableError,
    available_in,
    state_bills,
)
from visionhousing.law.places import place_tract_shares

DRAWS = 50


@pytest.fixture(scope="module")
def testland():
    return _context("TL")


@pytest.mark.parametrize("key", sorted(REGISTRY))
def test_every_reform_runs_or_is_refused_on_testland(testland, key):
    """No registered reform raises an unhandled error on Testland; a refusal is allowed."""
    try:
        result = run("TL", key, draws=DRAWS, context=testland, use_cache=False)
    except ReformNotAvailableError:
        assert not available_in(key, "TL")
        return
    assert key in result.reforms


def test_state_bills_are_registered_with_their_states():
    for key, states in REFORM_STATES.items():
        assert REGISTRY[key].states == states
    assert state_bills("PA") == ("pa_hb2186", "pa_sb1346")
    assert state_bills("TL") == ("pa_hb2186", "pa_sb1346")
    assert state_bills("ME") == ()
    assert available_in("adu", "ME") and not available_in("pa_sb1346", "ME")


@pytest.mark.parametrize("key", sorted(REFORM_STATES))
def test_a_bill_is_refused_in_another_state(testland, key):
    """A Pennsylvania bill on another state's context: a clear refusal, nothing run."""
    elsewhere = dataclasses.replace(testland, state="ME")
    with pytest.raises(ReformNotAvailableError, match="not available in ME"):
        run("ME", key, draws=DRAWS, context=elsewhere, use_cache=False)


def test_the_adapter_itself_refuses_another_state(testland):
    """Paths that call an adapter directly (package reruns, comparisons) are guarded too."""
    from visionhousing.engine.core import prepare

    elsewhere = dataclasses.replace(testland, state="ME")
    run_context, draws = prepare(elsewhere, None, seed=0, draws=DRAWS, cycle="typical")
    with pytest.raises(ReformNotAvailableError):
        REGISTRY["pa_sb1346"].adapter(run_context, draws, {})


def test_export_and_scenario_list_follow_the_registry():
    from visionhousing.api.projection import scenarios
    from visionhousing.export_static import STATE_BILLS

    assert {"PA": state_bills("PA"), "TL": state_bills("TL")} == STATE_BILLS
    assert "pa_sb1346" in scenarios("PA") and "pa_sb1346" not in scenarios("ME")


def test_api_refuses_a_bill_outside_its_states(monkeypatch, tmp_path):
    """POST /run answers 400 reform_not_available, not a 500."""
    client = AsgiClient(create_app(packs_dir=tmp_path))
    listed = {r["key"]: r for r in client.get("/api/v1/reforms").json()["reforms"]}
    assert listed["pa_sb1346"]["states"] == ["PA", "TL"] and listed["adu"]["states"] == []
    # Testland is the only state with data here: pretend the bill is Pennsylvania's alone.
    monkeypatch.setitem(
        REGISTRY, "pa_sb1346", dataclasses.replace(REGISTRY["pa_sb1346"], states=("PA",))
    )
    r = client.post(
        "/api/v1/run", {"state": "TL", "reforms": ["pa_sb1346"], "draws": 100, "seed": 7}
    )
    assert r.status == 400
    body = r.json()
    assert body["error"] == "reform_not_available"
    assert "not available in TL" in body["message"]


def test_place_shares_of_a_county_with_no_rows():
    """A county absent from the table gives an empty table, not a pandas shape error."""
    table = pd.DataFrame(
        {
            "tract": ["23001000100", "23001000100"],
            "county": ["23001", "23001"],
            "cousub": ["02060", "38740"],
            "housing_units_2020": ["10", "30"],
        }
    )
    empty = place_tract_shares(table, "42003", "61000")
    assert empty.empty
    assert list(empty.columns) == ["tract", "units_in_place", "units_total", "share", "split"]
    shares = place_tract_shares(table, "23001", "38740")
    assert shares["share"].tolist() == [0.75] and shares["split"].tolist() == [True]


def test_web_bill_states_match_the_registry():
    """The page offers bills only in the states the engine runs them in."""
    import json
    import re
    from pathlib import Path

    text = (Path(__file__).parents[1] / "web/js/content/reforms.js").read_text()
    found = re.search(r"export const BILL_STATES = (\[[^\]]*\]);", text)
    assert found is not None
    assert sorted(json.loads(found.group(1))) == sorted(
        {s for where in REFORM_STATES.values() for s in where}
    )
