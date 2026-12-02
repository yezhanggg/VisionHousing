"""Tests for the analyst tools ``run_scenario`` and ``compare_scenarios`` (Ask assistant).

Every number a tool returns must be the engine's own record for that scenario: the tests
run the same scenario through ``POST /run`` or ``POST /compare`` and compare. No key, no
network: the loop test uses the scripted fake model. Testland only.
"""

from __future__ import annotations

import json

import pytest

from visionhousing.api import create_app
from visionhousing.api.answers import app_caller
from visionhousing.ask import routes as ask_routes
from visionhousing.ask.fake import FakeModel
from visionhousing.ask.settings import load_settings
from visionhousing.ask.tools.envelope import NOT_FOUND_TEXT, check_envelope
from visionhousing.ask.tools.registry import ToolContext, load_registry

CTX = {"state": "TL", "reforms": [], "overrides": {}, "preset": "central", "route": "state",
       "param": "", "county": ""}  # fmt: skip


@pytest.fixture(scope="module")
def app():
    return create_app().fastapi


@pytest.fixture(scope="module")
def call(app):
    return app_caller(app)


@pytest.fixture(scope="module")
def registry():
    return load_registry()


def _run(registry, call, name, args):
    tc = ToolContext(call=call, api="/api/v1", context=CTX, settings=load_settings())
    _, result = registry.run(name, dict(args), tc)
    assert check_envelope(result) == []
    return result


def _post(call, path, body):
    status, raw = call("POST", f"/api/v1{path}", body)
    assert status == 200, raw[:300]
    return json.loads(raw)


def test_both_tools_are_described_and_registered(registry):
    names = set(registry.tools)
    assert {"run_scenario", "compare_scenarios"} <= names


def test_run_scenario_copies_the_engines_record_with_a_changed_assumption(registry, call):
    args = {"reforms": ["adu"], "overrides": {"adu.loan_share": "h"}, "preset": "high"}
    result = _run(registry, call, "run_scenario", args)
    assert result["status"] == "ok"
    run = _post(call, "/run", {"state": "TL", "reforms": ["adu"], "overrides":
                                {"adu.loan_share": "h"}, "preset": "high", "seed": 0})  # fmt: skip
    rec = run["explanation"]["numbers"]["reform_results.adu.added"]
    (fact,) = [f for f in result["facts"] if f["record_id"] == "reform_results.adu.added"]
    assert fact["p50"] == pytest.approx(rec["p50"])
    assert rec["shown"]["p50"] in fact["shown"]
    assert any("adu.loan_share" in n for n in result["notes"])
    assert result["run"]["seed"] == 0


def test_run_scenario_baseline_only(registry, call):
    result = _run(registry, call, "run_scenario", {"reforms": ["baseline"]})
    assert [f["record_id"] for f in result["facts"]][-1] == "baseline"


@pytest.mark.parametrize(
    "args",
    [
        {"reforms": ["no_such_reform"]},
        {"reforms": ["adu"], "overrides": {"adu.loan_share": "lots"}},
        {"reforms": ["adu"], "overrides": {"Bad Key": 1}},
        {"reforms": ["adu"], "preset": "boom"},
    ],
)
def test_run_scenario_refuses_malformed_input(registry, call, args):
    result = _run(registry, call, "run_scenario", args)
    assert result["status"] == "not_found" and result["say_exactly"] == NOT_FOUND_TEXT


def test_the_engine_refuses_an_unknown_ledger_id(registry, call):
    result = _run(registry, call, "run_scenario", {"reforms": ["adu"],
                  "overrides": {"adu.no_such_input": "h"}})  # fmt: skip
    assert result["status"] != "ok"


def test_compare_scenarios_copies_each_column(registry, call):
    scenarios = [
        {"label": "Central", "reforms": ["adu"]},
        {"label": "High loans", "reforms": ["adu"], "overrides": {"adu.loan_share": "h"}},
        {"label": "Package", "reforms": ["package"]},
    ]
    result = _run(registry, call, "compare_scenarios", {"scenarios": scenarios})
    assert result["status"] == "ok"
    body = _post(call, "/compare", {"state": "TL", "seed": 0, "scenarios": [
        {"label": "Central", "reforms": ["adu"], "overrides": {}, "preset": "central"},
        {"label": "High loans", "reforms": ["adu"], "overrides": {"adu.loan_share": "h"},
         "preset": "central"},
    ]})  # fmt: skip
    high = body["columns"][1]["reform_results"]["adu"]["added"]
    (fact,) = [f for f in result["facts"] if f["record_id"] == "compare.High loans.adu.added"]
    assert fact["p50"] == pytest.approx(high["p50"])
    assert any(f["record_id"] == "compare.Package.package.combined" for f in result["facts"])
    assert any("subtract" in n for n in result["notes"])


@pytest.mark.parametrize("n", [1, 5])
def test_compare_scenarios_needs_two_to_four(registry, call, n):
    items = [{"label": f"S{i}", "reforms": ["adu"]} for i in range(n)]
    result = _run(registry, call, "compare_scenarios", {"scenarios": items})
    assert result["status"] == "not_found"


def test_the_loop_runs_a_scenario_the_model_proposes(app):
    """AI proposes, the engine computes: the scripted model calls the tool; the run is real."""
    fake = FakeModel(
        [
            FakeModel.tool(
                "run_scenario", {"reforms": ["adu"], "overrides": {"adu.loan_share": "h"}}
            ),
            FakeModel.text("The engine's likely range is in the tool result."),
        ]
    )
    ask_routes.use_model(app, fake)
    try:
        status, raw = app_caller(app)(
            "POST",
            "/api/v1/ask",
            {"messages": [{"role": "user", "text": "What if more owners get loans?"}],
             "context": {"state": "TL"}},
        )  # fmt: skip
    finally:
        ask_routes.use_model(app, None)
    assert status == 200, raw[:300]
    out = json.loads(raw)
    assert [s["tool"] for s in out["steps"]][:1] == ["run_scenario"]
    sent = json.dumps(fake.requests[1]["messages"])
    assert "reform_results.adu.added" in sent
