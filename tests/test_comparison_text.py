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


def test_overlapping_pairs_follow_the_near_tie_band(raw):
    """Overlap + share in the band: "too close to call"; overlap outside it: plain words."""
    from visionhousing.engine.readouts import share_percent
    from visionhousing.explain.payload import in_near_tie_band

    out = comparison_texts(copy.deepcopy(raw))
    pairs = out["ranking"]["pairs"]
    before = {(p["higher"], p["lower"]): p["text"] for p in raw["ranking"]["pairs"]}
    assert any(p["ranges_overlap"] for p in pairs)
    for p in pairs:
        engine_text = before[(p["higher"], p["lower"])]
        assert "ahead" not in p["text"].lower()
        share = p["share_draws_higher_adds_more"]
        if p["ranges_overlap"] and in_near_tie_band(share):
            assert p["near_tie"] is True
            assert p["text"] == f"Too close to call at the middle: {engine_text}"
        elif p["ranges_overlap"]:
            assert p["near_tie"] is False
            assert p["text"] == engine_text.rstrip(".") + "; the likely ranges overlap."
        else:
            assert p["near_tie"] is False and p["text"] == engine_text
        n = raw["ranking"].get("draws") or 200
        assert share_percent(share, n) in p["text"]
    # Writing the texts twice does not repeat the words.
    again = comparison_texts(out)
    assert [p["text"] for p in again["ranking"]["pairs"]] == [p["text"] for p in pairs]


def _pair(share, overlap=True):
    text = f"A adds more homes than B in {round(100 * share)}% of the modeled draws."
    return {"higher": "a", "lower": "b", "ranges_overlap": overlap, "text": text,
            "share_draws_higher_adds_more": share}  # fmt: skip


@pytest.mark.parametrize(
    ("share", "tie"), [(0.51, True), (0.88, False), (0.40, True), (0.60, True), (0.6001, False)]
)
def test_near_tie_band_on_a_pair(share, tie):
    """PA-like 51% is a near tie; Testland-like 88% is not; the band's edges are inside."""
    p = comparison_texts({"ranking": {"pairs": [_pair(share)]}})["ranking"]["pairs"][0]
    assert p["near_tie"] is tie
    assert p["text"].startswith("Too close to call at the middle: ") is tie
    if not tie:
        assert "too close" not in p["text"].lower()
        assert p["text"].endswith("; the likely ranges overlap.")


def test_pair_apart_keeps_the_engine_words():
    p = comparison_texts({"ranking": {"pairs": [_pair(0.5, overlap=False)]}})["ranking"]["pairs"][0]
    assert p["near_tie"] is False and p["text"] == _pair(0.5)["text"]


def test_draw_shares_keep_their_own_rule():
    """Shares of draws are whole percents (two figures), records three figures."""
    pair = {"higher": "a", "lower": "b", "ranges_overlap": False, "text": "t"}
    rep = {"ranking": {"pairs": [{**pair, "share_draws_higher_adds_more": 0.5134}]}}
    out = comparison_texts(rep)
    assert out["ranking"]["pairs"][0]["share_text"] == "51%"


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


def test_cycle_case_prints_the_preset_words():
    """A baseline-cycle case prints its preset ("baseline housing cycle: weak"), not 0.2."""
    rank = {
        "inputs": [{"parameter": "engine.baseline_cycle",
                    "label": "Baseline housing cycle (weak or strong preset)"}],
        "cases": [
            {"parameter": "engine.baseline_cycle", "end": "low", "value": 0.2, "preset": "weak"},
            {"parameter": "engine.baseline_cycle", "end": "high", "value": 0.8,
             "preset": "strong"},
        ],
    }  # fmt: skip
    cases = comparison_texts({"ranking": rank})["ranking"]["cases"]
    assert [c["value_text"] for c in cases] == [
        "baseline housing cycle: weak",
        "baseline housing cycle: strong",
    ]
    # Without the input row, the words come from assumptions/comparisons.yaml.
    bare = comparison_texts({"ranking": {"cases": rank["cases"][:1]}})["ranking"]["cases"]
    assert bare[0]["value_text"] == "baseline housing cycle: weak"


def test_ranking_scopes_carry_the_short_words():
    """Each other ADU scope in the ranking reply carries outcome.yaml's `short` words.

    Compare's scope buttons print the short words and keep the long label as title.
    """
    from visionhousing.engine import outcome as oc

    rep = {"ranking": {"pairs": [], "by_scope": {s: {"label": "x"} for s in oc.SCOPES[1:]}}}
    out = comparison_texts(rep)["ranking"]["by_scope"]
    for scope, entry in out.items():
        want = oc.scope_words(scope)
        assert entry["short"] == want["short"], scope
        assert entry["label"] == "x", scope  # the long label is left as it was
    assert out["comparable_with_uncertain"]["short"] == "counting attached ADUs too"
    assert out["all_work_types"]["short"] == "counting every locally authorized ADU"
