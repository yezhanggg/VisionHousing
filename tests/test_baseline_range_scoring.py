"""The contest and the reliability counts score the range shape the engine ships.

Block ``range_scoring`` in ``assumptions/backtest.yaml``: where a rule's bias
correction is dropped, its range ends are divided by the pool's median ratio
(``proj x q10 / q50`` to ``proj x q90 / q50``), and coverage is scored on that
shape; the pick on the earlier (raw) shape is kept as ``baseline_prior_pick``.
"""

from __future__ import annotations

import copy
import dataclasses

import numpy as np
import pandas as pd
import pytest
import yaml

from visionhousing.baseline import reliability as rel
from visionhousing.baseline.backtest import leave_one_county_out
from visionhousing.baseline.contest import (
    alternative_pick,
    choose_winner,
    run_contest,
    scoring_shape,
    ships_centred,
)
from visionhousing.baseline.places import load_place_rules
from visionhousing.engine.context import load_context
from visionhousing.validation.preregistration import (
    fingerprint,
    load_registry,
    verify,
)


@pytest.fixture(scope="module")
def tl():
    return load_context("TL")


@pytest.fixture(scope="module")
def rules():
    return load_place_rules()


def _cases() -> pd.DataFrame:
    # Three counties, origins 2000-2010; county 0 is the scored one at 2010.
    rows = []
    rng = np.random.default_rng(3)
    for o in range(2000, 2011):
        for p in range(3):
            proj = 100.0
            ratio = float(np.exp(rng.normal(0.4, 0.3)))  # runs well low: actual > projected
            rows.append({"place": p, "origin": o, "projected": proj, "actual": proj * ratio,
                         "ratio": ratio})  # fmt: skip
    return pd.DataFrame(rows)


def test_centred_ends_are_the_raw_ends_divided_by_the_pool_median():
    cases = _cases()
    classes = {o: np.zeros(3, dtype=int) for o in range(2000, 2011)}
    raw = leave_one_county_out(cases, classes, 2, 5)
    cen = leave_one_county_out(cases, classes, 2, 5, centred=True)
    pd.testing.assert_index_equal(raw.index, cen.index)
    one = raw[(raw["origin"] == 2010) & (raw["place"] == 0)].iloc[0]
    pool = cases[(cases["origin"] <= 2010 - 2 - 5 + 1) & (cases["place"] != 0)]["ratio"]
    q10, q50, q90 = np.quantile(pool, [0.1, 0.5, 0.9])
    c = cen.loc[one.name]
    assert one["low"] == pytest.approx(100 * q10) and one["high"] == pytest.approx(100 * q90)
    assert c["low"] == pytest.approx(100 * q10 / q50) and c["high"] == pytest.approx(
        100 * q90 / q50
    )
    # Pools whose errors run to one side: the centred range is the one the
    # engine ships, and it sits on the projection, not on the pool's middle.
    assert (cen["low"] <= cen["projected"]).all() and (cen["high"] >= cen["projected"]).all()


def test_block_is_registered_and_names_a_known_shape(rules):
    assert scoring_shape(rules) == "shipped"
    reg = load_registry()["blocks"]
    for name in ("range_scoring", "contest"):
        assert reg[name]["sha256"] == fingerprint(rules[name])
        assert verify(name, rules)["verified"]
    assert rules["range_scoring"]["choosing_rule"] == "contest"
    with pytest.raises(ValueError, match=r"range_scoring\.shape"):
        scoring_shape({"range_scoring": {"shape": "neither"}})
    assert scoring_shape({}) == "scored"


def test_contest_scores_each_rule_on_the_shape_it_ships(tl, rules):
    c = run_contest(tl.permits, tl.ledger, rules)
    sk = c.skill.set_index("rule")
    assert c.shape == "shipped"
    assert set(c.corrections) == set(sk.index)
    for name, fit in c.corrections.items():
        assert bool(sk.loc[name, "bias_correction_kept"]) == fit["keep"]
        assert bool(sk.loc[name, "range_centred"]) == (not fit["keep"])
        assert ships_centred(c, name) == (not fit["keep"])
    assert (sk["coverage_80"] == sk["coverage_80_shipped"]).all()
    # The winner is the choosing rule applied word for word to those coverages.
    assert c.winner == choose_winner(c.skill, c.band, c.tolerance)[0]
    raw = c.skill.assign(coverage_80=c.skill["coverage_80_raw"])
    assert c.alternative == choose_winner(raw, c.band, c.tolerance)[0]
    assert c.alternative_id == "baseline_prior_pick"
    assert int(sk["alternative"].sum()) == 1 and sk.loc[c.alternative, "alternative"]
    # The engine applies the winner's own decision.
    assert c.correction["keep"] == c.corrections[c.winner]["keep"]


def test_scored_shape_restores_the_earlier_contest_and_mirrors_the_alternative(tl, rules):
    shipped = run_contest(tl.permits, tl.ledger, rules)
    earlier = copy.deepcopy(dict(rules))
    earlier["range_scoring"] = {**rules["range_scoring"], "shape": "scored"}
    old = run_contest(tl.permits, tl.ledger, earlier)
    assert old.shape == "scored" and old.alternative_id == "baseline_shipped_shape_pick"
    assert not ships_centred(old)
    assert (old.skill["coverage_80"] == old.skill["coverage_80_raw"]).all()
    assert old.winner == shipped.alternative and old.alternative == shipped.winner


def test_alternative_pick_is_built_like_the_engine_and_never_typed(tl, rules):
    c = run_contest(tl.permits, tl.ledger, rules)
    alt = alternative_pick(tl.permits, c, tl.ledger, rules, widen=False)
    assert alt["id"] == "baseline_prior_pick" and alt["rule"] == c.alternative
    assert alt["same_as_shipped"] == (c.alternative == c.winner)
    if alt["same_as_shipped"]:
        assert alt["state"] is None and "same rule" in alt["sentence"]
    else:
        assert alt["state"]["p10"] <= alt["state"]["p50"] <= alt["state"]["p90"]
        assert "never subtracted" in alt["sentence"]
    # Force a different alternative: the state record is built from that rule.
    other = next(r.name for r in c.rules if r.name != c.winner)
    forced = dataclasses.replace(c, alternative=other)
    alt2 = alternative_pick(tl.permits, forced, tl.ledger, rules, widen=False)
    assert alt2["rule"] == other and alt2["state"] is not None
    assert alt2["state"]["p10"] <= alt2["state"]["p50"] <= alt2["state"]["p90"]


def test_independent_windows_count_start_years_five_years_apart():
    assert rel.independent_windows(range(2012, 2020), 5) == 2
    assert rel.independent_windows([2012], 5) == 1
    assert rel.independent_windows([], 5) == 0
    assert rel.independent_windows([2000, 2003, 2005, 2010, 2011], 5) == 3


def test_new_label_gives_the_count_the_windows_and_the_county_figure(rules):
    block = rules["range_scoring"]
    counts = {"cases": 8, "covered": 8, "independent": 2}
    assert rel.label(counts, block["label"]) == (
        "range (caught 8 of 8 overlapping past windows, about 2 independent)"
    )
    assert "about 2 independent five-year periods" in rel.sentence(counts, block["sentence"])
    near = rel.beside(counts, {"cases": 996, "covered": 614}, block["county_beside_state"])
    assert near == "County ranges built the same way caught 614 of 996 past county totals."
    assert rel.beside(counts, None, block["county_beside_state"]) is None
    # The older percent label still formats.
    assert rel.label(counts, "range (caught {pct}% of past totals)") == (
        "range (caught 100% of past totals)"
    )


def test_shipped_reliability_results_use_the_shipped_shape(rules):
    doc = yaml.safe_load(rel.RESULTS_PATH.read_text(encoding="utf-8"))
    assert doc["sentence"] == rules["range_scoring"]["sentence"]
    assert doc["range_label"] == rules["range_scoring"]["label"]
    assert doc["preregistration_range_scoring"]["sha256"] == fingerprint(rules["range_scoring"])
    for st in doc["states"].values():
        shape = "raw" if st["bias_correction_kept"] else "centred"
        assert st["county_range_shape"] == shape
        assert st["state_range"]["independent"] <= st["state_range"]["cases"]
        prior = st["prior_record"]
        assert prior["county_range_shape"] == "raw"
        assert prior["county_ranges"]["all"]["cases"] > 0
