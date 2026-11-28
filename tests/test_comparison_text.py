"""The comparisons reply carries a text form beside every number (api.comparison_text)."""

from __future__ import annotations

import copy

import pytest

from visionhousing.api.comparison_text import comparison_texts, homes_text
from visionhousing.engine.comparisons import comparisons


@pytest.fixture(scope="module")
def raw():
    return comparisons(
        "TL", ["interactions", "dials", "matrix", "ranking", "ablation"], seed=0, draws=200
    )


def _ranges(node, path=""):
    if isinstance(node, dict):
        if all(isinstance(node.get(k), float | int) for k in ("p10", "p50", "p90")):
            yield path, node
        for k, v in node.items():
            yield from _ranges(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _ranges(v, f"{path}[{i}]")


def test_every_range_has_text_and_no_value_changes(raw):
    before = copy.deepcopy(raw)
    out = comparison_texts(raw)
    assert raw == before  # the input is not changed
    found = list(_ranges(out))
    assert found
    for path, r in found:
        assert set(r["shown"]) == {"p10", "p50", "p90"}, path
        assert r["likely"] == f"{r['shown']['p10']} to {r['shown']['p90']}", path
    # values are copied, never altered
    assert (
        out["interactions"]["state"]["package"]["p50"]
        == raw["interactions"]["state"]["package"]["p50"]
    )
    pkg = out["interactions"]["state"]["package"]
    assert pkg["shown"]["p50"] == homes_text(pkg["p50"])


def test_headlines_and_row_texts(raw):
    out = comparison_texts(raw)
    for part in ("interactions", "matrix", "ranking"):
        assert out[part]["headline"], part
    for dial in out["dials"]["dials"].values():
        assert dial["headline"].startswith("At the benchmark")
        for row in dial["targets"]["rows"]:
            assert row["homes_text"] and row["p50"]["text"] and row["p10"]["text"]
            if row["p50"]["status"] == "out_of_reach":
                assert row["p50"]["text"] == "out of reach"
    for row in out["dials"]["adoption"]["rows"]:
        assert row["p50"]["sentence"] and row["p10"]["sentence"]
    assert len(out["matrix"]["rows"]["multipliers_text"]) == len(
        out["matrix"]["rows"]["multipliers"]
    )
    assert out["ablation"]["single_input"]["sentence"]
    assert out["ablation"]["property"]["sentence"]
    for pair in out["ranking"]["pairs"]:
        assert pair["share_text"].endswith("%")


def test_homes_text_noise_and_sign():
    assert homes_text(7e-16) == "0"
    assert homes_text(-12.4) == "\u221212"
    assert homes_text(1234.5) == "1,230"


def test_waterfall_bars_chain_the_means(raw):
    """The bars chain each step's mean (means add; middles do not), and the title says so."""
    wf = comparison_texts(copy.deepcopy(raw))["interactions"]["waterfall"]
    steps = wf["steps"]
    assert "mean" in wf["title"] and "mean" in wf["bar_column"]
    for s in steps:
        assert s["mean_shown"] == homes_text(s["mean"]["value"])
        if s["kind"] == "step":
            assert s["signed"].lstrip("+") == s["mean_shown"]
    assert steps[-1]["bar"]["to"] == pytest.approx(steps[-1]["mean"]["value"])
    assert steps[-2]["bar"]["to"] == pytest.approx(steps[-1]["mean"]["value"], abs=1e-6)


def test_waterfall_without_means_chains_middles_and_says_so(raw):
    old = copy.deepcopy(raw)
    for s in old["interactions"]["waterfall"]["steps"]:
        s.pop("mean", None)
    wf = comparison_texts(old)["interactions"]["waterfall"]
    assert "middle" in wf["title"] and wf["bar_column"] == "Homes (P50)"
    assert wf["steps"][0]["bar"]["to"] == pytest.approx(wf["steps"][0]["record"]["p50"])
