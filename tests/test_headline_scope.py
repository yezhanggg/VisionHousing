"""One permit scope for every headline: the ADU headline scope switch and what reads it.

The ADU headline counts only the work types its scope counts (``headline_scope.adu`` in
``assumptions/outcome.yaml``; by default the ADUs the Building Permits Survey counts, the
baseline's own universe). These tests check, on Testland:

- the switch: each of the three scopes gives the matching accounting record as the
  headline, and ``all_work_types`` gives back the module's full count bit for bit;
- every headline's scope equals the baseline's (the invariant), and ADUs treat
  conversions as adaptive reuse does (beside the headline, never in it);
- percent of baseline, the package total and the ranking read the scoped headline,
  worked out inside each draw;
- the companion records and the headline line are present and read from the records.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

from visionhousing.api import alternatives as alt
from visionhousing.engine import outcome as oc
from visionhousing.engine.comparisons import ranking
from visionhousing.engine.comparisons.bench import Bench
from visionhousing.engine.context import load_context
from visionhousing.engine.core import compute, prepare
from visionhousing.engine.registry import get_reform
from visionhousing.explain.numbers import count
from visionhousing.scenarios.adu import SCOPE_STAGE

DRAWS = 300
REFORMS = ["adu", "missing_middle", "tod", "parking", "fees"]


@pytest.fixture(scope="module")
def ctx():
    return load_context("TL")


def _with_scope(monkeypatch, scope: str) -> None:
    original = oc.load_rules

    def patched(path=None):
        rules = copy.deepcopy(original(path))
        rules["headline_scope"]["adu"] = scope
        return rules

    monkeypatch.setattr(oc, "load_rules", patched)


@pytest.fixture(scope="module")
def default_run(ctx):
    return compute(ctx, REFORMS, seed=0, draws=DRAWS)


def test_default_scope_is_comparable():
    assert oc.headline_scope("adu") == "comparable"
    assert oc.scope_work_types("comparable") == ("new_standalone", "new_attached", "new_unsplit")
    assert oc.scope_work_types("all_work_types") is None
    # A family without a setting keeps its full count.
    assert oc.headline_scope("fees") == "all_work_types"


def test_bad_scope_is_refused():
    with pytest.raises(ValueError, match=r"headline_scope\.adu"):
        oc.headline_scope("adu", {"headline_scope": {"adu": "everything"}})


@pytest.mark.parametrize("scope", oc.SCOPES)
def test_each_scope_gives_its_record_as_the_headline(ctx, monkeypatch, scope):
    _with_scope(monkeypatch, scope)
    res = compute(ctx, ["adu"], seed=0, draws=DRAWS)
    o = res.reforms["adu"]
    detail = o.result.detail
    assert detail.headline_scope == scope
    assert o.accounting.headline["scope"] == scope
    np.testing.assert_allclose(o.state_draws, oc.scope_draws(detail, scope), rtol=1e-12)
    named = o.accounting.records[oc.SCOPE_RECORDS[scope]]
    assert o.added.p50 == pytest.approx(named.p50, rel=1e-12)
    assert (SCOPE_STAGE in detail.stages) == (scope != "all_work_types")
    # The other two scopes are the companions, in order, read from their records.
    comps = o.accounting.headline["companions"]
    assert [c["scope"] for c in comps] == [s for s in oc.SCOPES if s != scope]
    for c in comps:
        assert c["p50"] == o.accounting.records[c["record"]].p50


def test_all_work_types_restores_the_full_count_bit_for_bit(ctx, monkeypatch):
    _with_scope(monkeypatch, "all_work_types")
    run_context, shared = prepare(ctx, None, seed=0, draws=DRAWS)
    res = get_reform("adu").adapter(run_context, shared, {})
    # The headline is the funnel's own net stage: the same array, no multiplication.
    assert np.array_equal(res.added, np.asarray(res.detail.stages["net"]).T)
    assert res.headline is res.detail.records["net"]
    assert res.detail.scope_share is None
    assert len(res.steps) == 5


def test_scopes_nest_in_every_draw(default_run):
    o = default_run.reforms["adu"]
    detail = o.result.detail
    cmp_ = oc.scope_draws(detail, "comparable")
    unc = oc.scope_draws(detail, "comparable_with_uncertain")
    every = oc.scope_draws(detail, "all_work_types")
    assert np.all(cmp_ <= unc + 1e-9) and np.all(unc <= every + 1e-9)
    assert np.all(cmp_ < every)  # Testland has attached and inside-the-house ADUs
    np.testing.assert_allclose(every, np.asarray(detail.stages["net"]).sum(axis=1), rtol=1e-12)


def test_every_headline_is_on_the_baseline_scope(default_run):
    for key, o in default_run.reforms.items():
        head = o.accounting.headline
        assert head["is_comparable"], key
        gap = o.accounting.records["headline_minus_comparable"]
        assert abs(gap.p10) < 1e-6 and abs(gap.p90) < 1e-6, key


def test_conversions_sit_beside_the_headline(default_run):
    o = default_run.reforms["adu"]
    recs = o.accounting.records
    detail = o.result.detail
    conv = np.asarray(detail.work_types["conversion"])
    unc = np.asarray(detail.work_types["uncertain"])
    # Headline + attached + conversions = every locally authorized ADU, in each draw.
    np.testing.assert_allclose(
        np.asarray(o.state_draws) + unc + conv,
        oc.scope_draws(detail, "all_work_types"),
        rtol=1e-9,
    )
    assert recs["local_outside_bps"].p50 == pytest.approx(float(np.percentile(conv, 50)))
    assert recs["added_all_work_types"].p50 > o.added.p50


def test_percent_of_baseline_is_per_draw_on_the_headline(default_run):
    o = default_run.reforms["adu"]
    base = np.asarray(default_run.baseline_draws)
    pct = 100.0 * np.asarray(o.state_draws) / base
    assert o.pct_change.p50 == pytest.approx(float(np.percentile(pct, 50)), rel=1e-9)


def test_package_reads_the_scoped_headline(default_run):
    p = default_run.package
    parts = sum(np.asarray(default_run.reforms[k].state_draws) for k in REFORMS)
    np.testing.assert_allclose(
        p.state_draws, parts - p.overlap_draws + p.interaction_draws, rtol=1e-9, atol=1e-9
    )
    assert p.headline_scope == "comparable"
    assert set(p.scopes) == set(oc.SCOPES)
    assert p.scopes["comparable"].p50 == p.combined.p50
    detail = default_run.reforms["adu"].result.detail
    gap = oc.scope_draws(detail, "all_work_types") - np.asarray(
        default_run.reforms["adu"].state_draws
    )
    every = np.asarray(p.state_draws) + gap
    assert p.scopes["all_work_types"].p50 == pytest.approx(float(np.percentile(every, 50)))
    d = default_run.to_dict()["package"]
    assert d["headline_scope"] == "comparable"
    assert set(d["scopes"]) == set(oc.SCOPES)


def test_headline_line_carries_the_bound(default_run):
    o = default_run.reforms["adu"]
    head = o.accounting.headline
    recs = o.accounting.records
    line = head["line"]
    # Every count in the line prints by the one display rule (three figures).
    c = count
    assert line.startswith(f"{c(o.added.p50)} ({c(o.added.p10)}-{c(o.added.p90)})")
    assert c(recs["comparable_with_uncertain"].p50) in line
    assert c(recs["added_all_work_types"].p50) in line
    assert "all work types" not in line
    assert head["setting"] == "headline_scope.adu"
    assert "permit survey" in head["text"]
    # Reforms without a scope setting have no companions.
    assert default_run.reforms["fees"].accounting.headline["companions"] == []


def test_ranking_carries_both_scopes():
    bench = Bench.build("TL", draws=DRAWS)
    keys = ("adu", "fees", "parking")
    base = {k: np.asarray(bench.alone_county(k)).sum(axis=0) for k in keys}
    order = sorted(base, key=lambda k: -float(np.percentile(base[k], 50)))
    pairs = [{"higher": a, "lower": b} for i, a in enumerate(order) for b in order[i + 1 :]]
    titles = {k: k for k in keys}
    head, by_scope = ranking._by_scope(bench, keys, base, order, pairs, titles)
    assert head == "comparable"
    assert set(by_scope) == {"comparable_with_uncertain", "all_work_types"}
    detail = bench.alone("adu").detail
    every = oc.scope_draws(detail, "all_work_types")
    for pair in pairs:
        if "adu" not in (pair["higher"], pair["lower"]):
            assert "by_scope" not in pair
            continue
        a, b = pair["higher"], pair["lower"]
        da = every if a == "adu" else base[a]
        db = every if b == "adu" else base[b]
        got = pair["by_scope"]["all_work_types"]["share_draws_higher_adds_more"]
        assert got == pytest.approx(float(np.mean(da > db)))
    sentence = ranking._scope_sentence(head, order, by_scope, titles)
    assert "counted by the permit survey" in sentence


def test_alternatives_scope_rows(default_run):
    o = default_run.reforms["adu"]
    b = np.asarray(o.state_draws)
    kinds = alt.load_settings()["kinds"]
    rules = oc.load_rules()
    head = dict(o.accounting.headline)
    spec = {"kind": "scope", "id": "adu_all_work_types", "scope": "all_work_types"}
    row = alt._scope_row(spec, o, b, False, kinds, rules, head)
    assert row["status"] == "built" and row["id"] == "adu_all_work_types"
    assert row["added"]["p50"] == pytest.approx(o.accounting.records["added_all_work_types"].p50)
    assert row["above"]["share"] == 1.0  # attached and inside-the-house ADUs add in every draw
    same = {"kind": "scope", "id": "x", "scope": "comparable"}
    assert alt._scope_row(same, o, b, False, kinds, rules, head) is None


def test_user_range_is_paired_in_the_baseline_ledger(ctx):
    pid = "adu.loan_share"
    _rc, shared = prepare(ctx, {pid: {"low": 0.2}}, seed=0, draws=10)
    assert shared.ledger.pairing is not None
    assert shared.ledger.pairing[pid] == ctx.ledger[pid]


def test_other_reforms_never_say_they_count_adus(default_run):
    """A reform without a scope setting is labelled in its own words, never the ADU words.

    Every reader prints the label after "the headline counts", so no label may start with
    "counted" (no "counts counted").
    """
    rules = oc.load_rules()
    for key, o in default_run.reforms.items():
        head = o.accounting.headline
        sentence = f"the headline counts {head['scope_label']}."
        assert "counts counted" not in sentence, key
        if key == "adu":
            assert "ADU" in head["scope_label"]
            continue
        assert "ADU" not in head["scope_label"], key
        assert "ADU" not in head["text"], key
    for scope in oc.SCOPES:
        assert not oc.scope_words(scope, rules)["label"].startswith("counted"), scope
    # The words for a family that is not listed, both cases, from the rules file.
    for comparable in (True, False):
        block = oc._headline_block("fees", "all_work_types", comparable, {}, rules)
        assert "ADU" not in block["scope_label"] and "ADU" not in block["text"]
        assert block["setting"] is None and block["line"] is None
