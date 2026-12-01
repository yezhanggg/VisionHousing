"""The Ask tool contract: the result envelope and the tool registry."""

from __future__ import annotations

import json

import pytest

from visionhousing.ask.settings import load_settings
from visionhousing.ask.tools import envelope as e
from visionhousing.ask.tools.registry import RegistryError, ToolContext, load_registry


def test_built_results_are_valid():
    good = [
        e.envelope("ok", facts=[e.fact("A", p10=1, p50=2, p90=3, shown="1 to 3 (middle 2)")]),
        e.envelope("ok", facts=[e.fact("B", value="yes")], run={"run_id": "TL/x"}),
        e.not_found(),
        e.busy(),
        e.unavailable(),
    ]
    for env in good:
        assert e.check_envelope(env) == [], env
    assert e.not_found()["say_exactly"] == "Not in this tool's data."
    assert list(good[0]) == list(e.TOP_KEYS)
    assert list(good[0]["facts"][0]) == list(e.FACT_KEYS)


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda v: v.update(status="maybe"), "status"),
        (lambda v: v.update(extra=1), "unknown keys"),
        (lambda v: v["facts"].append({"label": "x", "p50": 2}), "lone middle"),
        (
            lambda v: v["facts"].append({"label": "x", "p10": 1, "p50": 2, "p90": 3, "value": 2}),
            "both",
        ),
        (lambda v: v["facts"].append({"p10": 1, "p50": 2, "p90": "3"}), "label"),
        (lambda v: v.update(run={"seed": 0}), "run_id"),
        (lambda v: v.update(status="not_found", say_exactly=None), "say_exactly"),
        (lambda v: v.update(status="busy", notes=[]), "busy"),
        (lambda v: v["facts"].append({"label": "x", "value": float("nan")}), "plain JSON"),
        (lambda v: v["sources"].append({"title": "no id"}), "id"),
    ],
)
def test_checker_finds_each_problem(change, words):
    env = e.envelope("ok")
    change(env)
    problems = e.check_envelope(env)
    assert problems and any(words in p for p in problems), problems


def test_status_mapping():
    assert e.envelope_for_status(200, {}) is None
    nf = e.envelope_for_status(404, {"message": "no county 99999"})
    assert nf["status"] == "not_found" and nf["notes"] == ["no county 99999"] and nf["say_exactly"]
    assert e.envelope_for_status(503, {"error": "busy"})["status"] == "busy"
    assert e.envelope_for_status(504, None)["status"] == "busy"
    assert e.envelope_for_status(400, {"message": "bad"})["status"] == "unavailable"


def test_trim_keeps_valid_and_says_what_was_left_out():
    env = e.envelope("ok", facts=[e.fact(f"row {i}", value=i) for i in range(300)])
    small = e.trim(env, 1500)
    assert e.size(small) <= 1500 and e.check_envelope(small) == []
    left = int(small["notes"][-1].split()[0])
    assert left + len(small["facts"]) == 300
    assert e.trim(env, 10**6) is env  # short enough: unchanged
    tiny = e.trim(e.not_found(notes=["x" * 5000]), 300)
    assert e.size(tiny) <= 300 and tiny["say_exactly"]


def test_shipped_tools_pair_words_and_executors():
    reg = load_registry()
    assert "ping_context" in reg.names()
    for d in reg.definitions():
        assert d["description"] and d["input_schema"]["type"] == "object"


def test_registry_refuses_executors_without_words(tmp_path):
    (tmp_path / "tools.yaml").write_text(
        json.dumps({"tools": {"a": {"description": "A.", "input_schema": {"type": "object"}}}}),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError):
        load_registry(
            tmp_path, {"a": lambda a, t: e.envelope("ok"), "b": lambda a, t: e.envelope("ok")}
        )
    reg = load_registry(tmp_path, {})
    assert reg.missing == ["a"] and reg.definitions() == []


def test_malformed_result_is_replaced(tmp_path):
    (tmp_path / "tools.yaml").write_text(
        json.dumps({"tools": {"a": {"description": "A.", "input_schema": {"type": "object"}}}}),
        encoding="utf-8",
    )
    reg = load_registry(tmp_path, {"a": lambda a, t: {"status": "ok", "facts": [{"p50": 1}]}})
    tc = ToolContext(
        call=lambda *a: (200, b""), api="/api/v1", context={"state": "TL"}, settings=load_settings()
    )
    _used, env = reg.run("a", {}, tc)
    assert env["status"] == "unavailable" and e.check_envelope(env) == []


def test_tool_context_builds_queries():
    seen = []

    def call(method, path, body):
        seen.append((method, path, body))
        return 200, b'{"ok": true}'

    tc = ToolContext(call=call, api="/api/v1", context={}, settings=load_settings())
    assert tc.get("/lever/TL", r="adu", county=None) == (200, {"ok": True})
    tc.post("/run", {"state": "TL"})
    assert seen == [
        ("GET", "/api/v1/lever/TL?r=adu", None),
        ("POST", "/api/v1/run", {"state": "TL"}),
    ]
