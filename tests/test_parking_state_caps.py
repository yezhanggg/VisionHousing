"""Parking: state caps on the old minimum (variants vt_parking_cap, parking_cap_in_reach)."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from visionhousing.api.alternatives import load_settings
from visionhousing.engine import parking_caps
from visionhousing.engine.adapters import _state_caps
from visionhousing.engine.variants import load_variants
from visionhousing.law.rights import load_rights
from visionhousing.ledger import load_ledger, sample
from visionhousing.scenarios.parking import (
    REQ_ATT,
    REQ_MF,
    SAVING_IDS,
    SPREAD,
    STILL_EL,
    STILL_TR,
    VOLUNTARY_IDS,
    MinimumMix,
    StateCaps,
    binding_share,
    cap_shares,
    parking_saving,
)

N = 60
W = np.array([[0.0, 0.3, 0.3, 0.3], [0.0, 0.0, 0.0, 0.0], [0.0, 1.0, 1.0, 1.0]])


def params(**fixed):
    p = sample(load_ledger(), n=N, seed=7, ids=(*SAVING_IDS, *VOLUNTARY_IDS, SPREAD))
    for k, v in fixed.items():
        p[k] = np.full(N, float(v))
    return p


def caps(c, share, reading="scale", transit_zero=False, small=None):
    row = np.full(4, np.inf)
    row[1:3] = c if small is None else small
    row[3] = c
    cc = np.stack([row, row.copy()])
    if transit_zero:
        cc[0, 1:] = 0.0
    sh = np.full((len(W), 4, 1), float(share))
    return StateCaps(caps=cc[None], tr=sh, el=sh.copy(), reading=reading)


# ------------------------------------------------------------ the capping rule


def test_no_share_under_a_cap_gives_the_benchmark():
    p = params()
    base = parking_saving(p, W)
    for reading in ("scale", "binding"):
        off = parking_saving(p, W, caps=caps(0.5, 0.0, reading))
        for k in ("saving", "avoided", "avoided_share", "required"):
            np.testing.assert_allclose(off[k], base[k], rtol=0, atol=1e-9)


def test_a_cap_above_every_draw_gives_the_benchmark():
    p = params()
    for response in ("share", "provided", "voluntary"):
        base = parking_saving(p, W, response)
        high = parking_saving(p, W, response, caps=caps(9.0, 1.0))
        np.testing.assert_allclose(high["saving"], base["saving"], rtol=1e-12, atol=1e-9)


def test_scale_reading_caps_the_drawn_minimum_draw_by_draw():
    p = params()
    out = parking_saving(p, W, caps=caps(1.0, 1.0))
    m = np.minimum(np.asarray(p[REQ_MF]), 1.0)
    a = np.minimum(np.asarray(p[REQ_ATT]), 1.0)
    # county 1 is all "elsewhere", county 2 all transit-rich
    np.testing.assert_allclose(out["avoided"][1, 3], m * (1 - p[STILL_EL]), atol=1e-12)
    np.testing.assert_allclose(out["avoided"][2, 3], m * (1 - p[STILL_TR]), atol=1e-12)
    np.testing.assert_allclose(out["avoided"][1, 1], a * (1 - p[STILL_EL]), atol=1e-12)
    np.testing.assert_allclose(out["required"][1, 3], m, atol=1e-12)
    # 1-unit buildings stay unreached
    assert not out["avoided"][:, 0].any()
    # the site-yield share is spaces avoided / the default minimum
    np.testing.assert_allclose(
        out["avoided_share"][1, 3], m * (1 - p[STILL_EL]) / p[REQ_MF], atol=1e-12
    )


def test_capped_effect_never_exceeds_the_benchmark():
    p = params()
    base = parking_saving(p, W)["saving"]
    for c in (0.0, 0.5, 1.0, 1.5):
        for reading in ("scale", "binding"):
            assert np.all(parking_saving(p, W, caps=caps(c, 1.0, reading))["saving"] <= base + 1e-9)


def test_shares_mix_linearly():
    p = params()
    base = parking_saving(p, W)["saving"]
    full = parking_saving(p, W, caps=caps(1.0, 1.0))["saving"]
    part = parking_saving(p, W, caps=caps(1.0, 0.3))["saving"]
    np.testing.assert_allclose(part, 0.7 * base + 0.3 * full, rtol=1e-12, atol=1e-6)


def test_binding_reading_a_cap_at_or_below_what_builders_build_avoids_nothing():
    # v = share still built x default minimum >= 0.6 x 1.0 > 0.5: the cap binds nobody
    p = params(**{STILL_TR: 0.6, STILL_EL: 0.9})
    out = parking_saving(p, W, caps=caps(0.5, 1.0, "binding"))
    assert not out["avoided"].any() and not out["saving"].any()
    assert not binding_share(
        p, W, np.ones((len(W), 4)), "share", 1.0, caps=caps(0.5, 1.0, "binding")
    ).any()
    # the scale reading keeps the cap's own share
    scaled = parking_saving(p, W, caps=caps(0.5, 1.0, "scale"))
    np.testing.assert_allclose(scaled["avoided"][1, 3], 0.5 * 0.1, atol=1e-12)


def test_every_home_capped_and_nothing_avoided_is_exactly_zero_not_negative():
    # two groups whose shares sum to 1 in floating point (0.1 + 0.2 + 0.7 style)
    p = params(**{STILL_TR: 0.6, STILL_EL: 0.9})
    row = np.full(4, np.inf)
    row[1:] = 0.5
    cc = np.stack([np.stack([row, row]) for _ in range(3)])
    sh = np.zeros((len(W), 4, 3))
    sh[..., 0], sh[..., 1], sh[..., 2] = 0.1, 0.2, 0.7
    out = parking_saving(p, W, caps=StateCaps(caps=cc, tr=sh, el=sh.copy(), reading="binding"))
    assert (out["saving"] >= 0).all() and (out["avoided"] >= 0).all()


def test_zero_cap_near_transit_removes_the_transit_rich_part_only():
    p = params()
    out = parking_saving(p, W, caps=caps(1.0, 1.0, transit_zero=True))
    assert not out["avoided"][2].any()  # county 2 is all transit-rich
    assert out["avoided"][1, 3].min() > 0


def test_caps_and_verified_minimums_are_not_combined():
    p = params()
    mix = MinimumMix.default_only(len(W))
    with pytest.raises(ValueError, match="not combined"):
        parking_saving(p, W, mix=mix, caps=caps(1.0, 1.0))


def test_bad_caps_are_refused():
    with pytest.raises(ValueError, match="reading"):
        caps(1.0, 1.0, reading="other")
    with pytest.raises(ValueError, match="between 0 and 1"):
        caps(1.0, 1.5)
    with pytest.raises(ValueError, match="negative"):
        caps(-1.0, 1.0)


# ------------------------------------------------------------ shares by county


def _tracts():
    return pd.DataFrame(
        {
            "geoid": ["a1", "a2", "b1"],
            "county": ["001", "001", "002"],
            "housing_units": [100, 300, 50],
            "units_1_detached": [50, 100, 50],
            "units_1_attached": [0, 0, 0],
            "units_2": [10, 30, 0],
            "units_3_4": [0, 0, 0],
            "units_5_9": [40, 0, 0],
            "units_10_19": [0, 0, 0],
            "units_20_plus": [0, 170, 0],
        }
    )


def test_cap_shares_weight_by_homes_of_the_type_within_each_class():
    flags = pd.Series({"a1": True, "a2": False, "b1": False})
    tr, el = cap_shares(_tracts(), flags, ["001", "002"], np.array([[1.0, 0.5, 0.2]]))
    assert tr[0, 3, 0] == pytest.approx(1.0)  # the only transit-rich tract is fully reached
    assert el[0, 3, 0] == pytest.approx(0.5)
    # county 002 has no 2-unit homes: all housing units are used instead
    assert el[1, 1, 0] == pytest.approx(0.2)
    assert tr[1, 3, 0] == 0.0  # no transit-rich tract there


# ------------------------------------------------------------ the state readers


def _state(code):
    return SimpleNamespace(state=code, tracts=_tracts(), derived={}, synthetic=True)


def test_vt_caps_put_every_lot_under_one_of_the_two_caps(monkeypatch):
    infra = pd.DataFrame({"geoid": ["a1", "a2", "b1"], "sewer_share": [1.0, 0.0, 0.5]})
    monkeypatch.setattr(
        "visionhousing.scenarios.extra_common.pack_table",
        lambda state, name: infra if name == "infra_tract" else None,
    )
    monkeypatch.setattr("visionhousing.scenarios.extra_common.table_sources", lambda t: ("sewer",))
    flags = pd.Series({"a1": True, "a2": False, "b1": False})
    led = load_ledger()
    got, _ = parking_caps.vt_caps(_state("VT"), ["001", "002"], led, flags)
    assert got is not None and got.caps.shape == (2, 2, 4)
    assert got.caps[0, 1, 3] == 1.0 and got.caps[1, 1, 3] == 1.5
    assert np.isinf(got.caps[:, :, 0]).all()  # 1-unit buildings untouched
    np.testing.assert_allclose(got.el.sum(-1)[:, 1:], 1.0)  # every reached home is capped
    a = led["missing_middle.floor_water_share_in_sewer_area"].central
    assert got.tr[0, 3, 0] == pytest.approx(a)  # tract a1: fully sewered
    assert "vt_24_vsa_4414" in got.source_ids and "4414(4)" in got.words
    # The caps' inputs (read at central values only) are listed: the window years and
    # the two service shares that set each tract's served share.
    assert got.ids == (
        "baseline.first_year",
        "baseline.horizon_years",
        "missing_middle.floor_water_share_in_sewer_area",
        "missing_middle.floor_served_share_no_sewer_record",
    )
    none, notes = parking_caps.vt_caps(_state("PA"), ["001"], led, flags)
    assert none is None and notes


def test_in_reach_caps_read_the_law_terms(monkeypatch):
    cov = SimpleNamespace(
        mean=np.array([1.0, 0.5, 0.0]), records=("", "", ""), sources=("law",), places=(),
        ids=("baseline.first_year",),
    )  # fmt: skip
    monkeypatch.setattr("visionhousing.engine.place_rights.coverage", lambda *a, **k: cov)
    monkeypatch.setattr("visionhousing.engine.place_rights._common_notes", lambda *a: ["law"])
    flags = pd.Series({"a1": True, "a2": False, "b1": False})
    led = load_ledger()
    got = {}
    for st in ("WA", "ME", "OR"):
        c, _ = parking_caps.in_reach_caps(_state(st), ["001", "002"], led, flags)
        got[st] = c
    assert got["WA"].caps[0, 1, 3] == 0.5 and got["WA"].caps[0, 1, 1] == 0.5
    assert got["ME"].caps[0, 1, 3] == 1.0
    assert got["OR"].caps[0, 1, 3] == 1.0 and not got["OR"].caps[0, 0, 1:].any()
    assert got["WA"].tr[0, 3, 0] == pytest.approx(1.0)
    assert got["WA"].el[1, 3, 0] == 0.0
    assert "parking.wa_state_law_delivered_share" in got["WA"].words
    assert got["WA"].ids == ("baseline.first_year",)  # the coverage's inputs, listed
    none, _ = parking_caps.in_reach_caps(_state("PA"), ["001"], led, flags)
    assert none is None


def test_cap_terms_match_the_statutes():
    rights = load_rights()
    vt = rights["vt_parking_cap"]
    assert vt["caps"]["served"]["apartment"] == 1 and vt["caps"]["unserved"]["apartment"] == 1.5
    assert str(vt["in_force_from"]) == "2024-07-01"
    for key in ("or_application", "wa_application", "me_application"):
        assert rights[key]["parking"]["cap"]["apartment"]


# ------------------------------------------------------------ option and adapter


def test_state_caps_option_off_returns_the_benchmark_reach():
    reach = np.array([0.5, 1.0])
    ctx = SimpleNamespace(state=_state("WA"))
    got = _state_caps(ctx, load_ledger(), pd.Series(dtype=bool), ("001", "002"), {}, reach,
                      ("note",), False)  # fmt: skip
    assert got[0] is None and got[1] is reach and got[2] == ("note",)
    with pytest.raises(ValueError, match="state_caps"):
        _state_caps(ctx, load_ledger(), pd.Series(dtype=bool), (), {"state_caps": "x"}, None,
                    (), False)  # fmt: skip


def test_in_reach_drops_the_fixed_share_but_keeps_a_no_minimum_law(monkeypatch):
    fake = caps(1.0, 1.0)
    monkeypatch.setattr(parking_caps, "in_reach_caps", lambda *a, **k: (fake, ("cap",)))
    ctx = SimpleNamespace(state=_state("WA"))
    reach = np.array([0.5, 1.0])
    opts = {"state_caps": "in_reach"}
    got = _state_caps(
        ctx, load_ledger(), pd.Series(dtype=bool), ("001",), opts, reach, ("q",), False
    )
    assert got[0] is fake and got[1] is None and got[2] == ("cap",)
    kept = _state_caps(
        ctx, load_ledger(), pd.Series(dtype=bool), ("001",), opts, reach, ("nc",), True
    )
    assert kept[0] is None and kept[1] is reach


def test_variants_and_rows():
    known = load_variants()
    assert known["vt_parking_cap"].options == {"state_caps": "vt_4414"}
    assert known["parking_cap_in_reach"].options == {"state_caps": "in_reach"}
    rows = {r.get("variant"): r for r in load_settings()["reforms"]["parking"]["rows"]}
    assert rows["vt_parking_cap"]["states"] == ["VT"]
    assert rows["parking_cap_in_reach"]["states"] == ["ME", "OR", "WA"]


def test_vt_cap_service_shares_are_traced_in_the_ledger():
    """The two shares Vermont's cap reads at central values: users, sources, words.

    Their sources reuse registry ids the Vermont runs already name (the 2026 acts behind
    the § 4412(1)(D) floor and the sewer map), so the benchmark records and grades keep
    the same source list; the citations carry the statute's words.
    """
    from visionhousing.data.registry import load_registry

    led, registry = load_ledger(), load_registry()
    shares = load_rights()["vt_parking_cap"]["service_share"]
    for pid in shares.values():
        p = led[pid]
        assert {"missing_middle", "parking"} <= set(p.used_by), pid
        assert set(p.source_ids) == {"vt_acts_2026", "vt_accd_wastewater_service_areas"}, pid
        assert set(p.source_ids) <= set(registry), pid
        assert all(s.url and s.url.startswith("https://") and s.accessed for s in p.source), pid
        assert "served by municipal sewer and water infrastructure" in p.source[0].citation
        words = " ".join(p.rationale.split())
        assert "vt_parking_cap" in words and "central value only" in words, pid
        assert "Team judgement" in words and p.kind == "judgement", pid
