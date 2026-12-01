"""Baseline card: state reconciliation fixture, PA window sensitivity, 2026 bridge, API card."""

from __future__ import annotations

import email.message
import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from visionhousing.baseline import card
from visionhousing.baseline.contest import all_rules
from visionhousing.baseline.places import load_place_rules
from visionhousing.data.http import HttpClient
from visionhousing.data.sources import bps, bps_monthly
from visionhousing.ledger import load_ledger

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# Release fixture: the state components of the shipped middle values, checked
# independently against the Census state annual files (2021-2025). Since the
# contest scores the range each rule ships (range_scoring, 2026-11-27) every
# state ships the three-year mean: 5 x mean(2023-2025). Vermont reconciles too
# (it was an outside control while it shipped county shrinkage).
EXPECTED = {"PA": 126_398, "MA": 66_715, "WY": 10_090, "VT": 12_340}
# The dated prior record: the middle values published before that change
# (Pennsylvania then shipped the top-down share, 5 x mean(2021-2025); Vermont
# shrinkage toward place-type rates, not reproducible from state totals).
PRIOR = {"PA": 151_882, "MA": 66_715, "WY": 10_090, "VT": 12_243}


@pytest.fixture(scope="module")
def doc():
    return yaml.safe_load(card.RESULTS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def rules_by_name():
    return {r.name: r for r in all_rules(load_ledger(), load_place_rules())}


# ----------------------------------------------------------------- reconciliation


@pytest.mark.parametrize("state", sorted(EXPECTED))
def test_shipped_rule_on_state_totals_reproduces_the_midpoint(doc, rules_by_name, state):
    entry = doc["states"][state]
    assert entry["role"] == "reconciled"
    assert entry["rule"] == card.shipped_rules()[state]
    annual = {int(y): v for y, v in entry["annual"].items()}
    comp = card.rule_state_component(
        rules_by_name[entry["rule"]], annual, 2025, list(range(2027, 2032))
    )
    assert round(comp) == EXPECTED[state] == entry["state_component"]
    assert entry["sources"] == ["bps_state_annual"]
    assert "baseline.horizon_years" in entry["assumption_ids"]
    assert f"{EXPECTED[state]:,}" in entry["formula"]


def test_every_component_is_five_times_the_three_year_mean(doc):
    pa = doc["states"]["PA"]["annual"]
    assert sum(pa.values()) == PRIOR["PA"]  # the earlier pick: the 2021-2025 sum
    for s in ("PA", "MA", "WY", "VT"):
        a = doc["states"][s]["annual"]
        assert round(5 * (a[2023] + a[2024] + a[2025]) / 3) == EXPECTED[s]


def test_vermont_now_reconciles_and_no_state_is_a_control(doc):
    settings = card.load_settings()
    assert settings["controls"] == []
    assert set(settings["reconcile"]) == set(settings["states"])
    vt = doc["states"]["VT"]
    assert vt["role"] == "reconciled" and vt["rule"] == "last_3_mean"
    assert "shrinkage" not in " ".join(doc["provenance"]["limits"])


def test_shipped_export_middle_values_match_the_fixture(doc):
    """The five benchmark headline runs rest on these baselines; they must not move."""
    for s, want in EXPECTED.items():
        path = ROOT / "web" / "public" / "data" / s / "summary.json"
        if not path.is_file():
            pytest.skip(f"no static export for {s}")
        p50 = json.loads(path.read_text(encoding="utf-8"))["baseline"]["p50"]
        # An export made before the shipped-shape scoring carries the prior
        # record; the restatement export carries the new value.
        val = path.parent / "validation.json"
        contest = (json.loads(val.read_text(encoding="utf-8")) if val.is_file() else {}).get(
            "contest"
        ) or {}
        assert round(p50) == (want if "range_scoring" in contest else PRIOR[s])


@pytest.mark.realdata  # reads data/raw (Census state files); deselected by make test
@pytest.mark.skipif(
    not (RAW / "bps" / "st2025a.txt").is_file(), reason="Census state files not fetched"
)
def test_card_rebuilt_from_the_census_files_matches_the_saved_card(doc):
    fresh = card.run_card(bridge=False, annual_release=doc["card"]["data_release"]["release_date"])
    assert fresh["states"] == doc["states"]
    assert fresh["diagnostics"] == doc["diagnostics"]
    assert fresh["card"] == doc["card"]


# ----------------------------------------------------------------- card fields


def test_card_names_years_columns_release_cutoff_and_gap(doc):
    c = doc["card"]
    assert c["unit_fields"] == ["est_1_units", "est_2_units", "est_3-4_units", "est_5+_units"]
    assert c["data_release"]["last_full_year"] == 2025
    assert c["data_release"]["release_date"]
    assert c["information_cutoff"] == card.information_cutoff()
    assert c["forecast_window"] == [2027, 2031]
    assert c["forecast_gap"] == [2026]
    assert doc["states"]["PA"]["historical_years"]["level_years"] == [2023, 2025]
    assert "share_years" not in doc["states"]["PA"]["historical_years"]  # no county shares
    assert doc["states"]["MA"]["historical_years"]["level_years"] == [2023, 2025]


def test_card_for_api():
    pa = card.card_for("PA")
    assert pa["state"] == "PA" and pa["forecast_gap"] == [2026]
    assert "baseline_pa_window_2022_2025" in pa["diagnostics"]
    assert pa["bridge"]["method"] == "carry_annual"
    assert card.card_for("MA")["diagnostics"] == {}
    assert card.card_for("TL") is None
    assert card.card_for(None) is None


def test_api_adds_the_card_for_real_states_only():
    from visionhousing.api.service import _baseline_card

    assert _baseline_card(SimpleNamespace(synthetic=True, state="TL")) is None
    got = _baseline_card(SimpleNamespace(synthetic=False, state="WY"))
    assert got["state_component"] == EXPECTED["WY"]


# ----------------------------------------------------------------- PA window sensitivity


def test_window_diagnostic_by_hand():
    d = card.window_diagnostic({2020: 10, 2021: 20, 2022: 30}, 2021, 2022, 5, 100)
    assert d["annual_mean"] == 25 and d["five_year"] == 125
    assert d["difference"] == 25 and d["difference_pct"] == 0.25
    with pytest.raises(ValueError):
        card.window_diagnostic({2021: 1}, 2020, 2021, 5, 10)


def test_pa_window_sensitivity_is_recorded_only(doc):
    d = doc["diagnostics"]["baseline_pa_window_2022_2025"]
    assert (d["annual_mean"], d["five_year"], d["difference"]) == (25_997, 129_985, 3_587)
    assert d["difference_pct"] == pytest.approx(0.0284, abs=5e-4)
    assert d["shipped_state_component"] == EXPECTED["PA"]
    assert d["use"] == "record_only"
    assert "not pre-registered" in d["status"]
    spec = card.load_settings()["window_diagnostics"]
    s = spec["baseline_pa_window_2022_2025"]
    assert {k for k in ("first_year", "last_year", "kind", "source", "rationale")} <= set(s)
    assert {"low", "central", "high"} <= set(s["first_year"])


# ----------------------------------------------------------------- 2026 bridge


def test_nowcast_by_hand():
    r = card.nowcast(50, {2020: 60, 2021: 80}, {2020: 100, 2021: 100})
    assert r["shares"] == {2020: 0.6, 2021: 0.8}
    assert r["low"] == pytest.approx(62.5)
    assert r["mid"] == pytest.approx(50 / 0.7)
    assert r["high"] == pytest.approx(50 / 0.6)
    with pytest.raises(ValueError):
        card.nowcast(1, {2020: 1}, {})


def test_nowcast_never_treats_year_to_date_as_a_full_year(doc):
    nc = doc["bridge"]["nowcast"]
    assert doc["bridge"]["method"] == "carry_annual"
    if nc["status"] != "available":
        pytest.skip("no monthly file was posted by the cutoff")
    assert nc["release_date"] <= doc["card"]["information_cutoff"]
    assert nc["next_release_date"] is None or nc["next_release_date"] > nc["release_date"]
    for v in nc["states"].values():
        assert v["low"] <= v["mid"] <= v["high"]
        assert v["low"] > v["ytd"]  # every history share is below one
        assert v["assumption_ids"][0] == "baseline_bridge_nowcast_2026"


HEAD = (
    "Survey,FIPS,Region,Division,State,,1-unit,,,2-units,,,3-4 units,,,5+ units,,,"
    "1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep\n"
    "Date,State,Code,Code,Name,Bldgs,Units,Value,Bldgs,Units,Value,Bldgs,Units,Value,"
    "Bldgs,Units,Value,Bldgs,Units,Value,Bldgs,Units,Value,Bldgs,Units,Value,Bldgs,Units,Value\n"
    " \n"
)


def _file(code: str, units: int) -> bytes:
    row = [code, "42", "1", "2", "Pennsylvania"]
    for _ in range(8):
        row += ["1", str(units), "10"]
    return (HEAD + ",".join(row) + "\n").encode()


def _msg(**values: str) -> email.message.Message:
    m = email.message.Message()
    for k, v in values.items():
        m[k.replace("_", "-")] = v
    return m


class _Resp:
    def __init__(self, body: bytes, modified: str | None):
        self.status = 200
        self._buf = io.BytesIO(body)
        self.headers = _msg(Content_Length=str(len(body)))
        if modified:
            self.headers["Last-Modified"] = modified

    def read(self, n=-1):
        return self._buf.read(n)

    def close(self):
        pass


class _Server:
    """Serves {file name: (body, Last-Modified)}; anything else is a 404."""

    def __init__(self, files):
        self.files = files
        self.gets: list[str] = []

    def open(self, req, data=None, timeout=None):
        name = req.full_url.rsplit("/", 1)[-1]
        if name not in self.files:
            raise urllib.error.HTTPError(req.full_url, 404, "nf", _msg(), io.BytesIO(b""))
        body, modified = self.files[name]
        if req.get_method() == "GET":
            self.gets.append(name)
        return _Resp(body if req.get_method() == "GET" else b"", modified)


def _client(server):
    return HttpClient(opener=server, sleep=lambda _s: None, free_bytes=lambda _p: 10**12)


def test_parse_monthly_checks_the_month():
    text = _file("202609", 7).decode()
    wide = bps_monthly.parse_state_ytd(text, 2026, 9)
    assert bps_monthly.state_ytd_units(wide, "42") == 28
    with pytest.raises(ValueError):
        bps_monthly.parse_state_ytd(text, 2026, 8)
    with pytest.raises(ValueError):
        bps.parse_state_annual(text, 2026)


def test_file_posted_after_the_cutoff_is_not_downloaded(tmp_path):
    server = _Server(
        {
            "st2609y.txt": (_file("202609", 5), "Tue, 27 Oct 2026 11:45:26 GMT"),
            "st2610y.txt": (_file("202610", 6), "Wed, 25 Nov 2026 12:45:26 GMT"),
        }
    )
    got = bps_monthly.fetch_ytd(
        [(2026, 9), (2026, 10), (2026, 11)],
        tmp_path,
        client=_client(server),
        manifest=None,
        released_by="2026-11-24",
    )
    assert got[(2026, 9)]["release_date"] == "2026-10-27" and got[(2026, 9)]["path"]
    assert got[(2026, 10)]["release_date"] == "2026-11-25" and got[(2026, 10)]["path"] is None
    assert got[(2026, 11)]["release_date"] is None
    assert server.gets == ["st2609y.txt"]


def test_bridge_nowcast_from_fake_files(tmp_path):
    files = {"st2609y.txt": (_file("202609", 10), "Tue, 27 Oct 2026 11:45:26 GMT")}
    for y in range(2021, 2026):
        files[f"st{y % 100:02d}09y.txt"] = (_file(f"{y}09", 15), "Mon, 01 Nov 2021 00:00:00 GMT")
    settings = card.load_settings()
    annual = {"PA": {y: 80 for y in range(2021, 2026)}}  # 4 x 15 = 60 of 80: s = 0.75
    out = card._bridge(
        settings, ["PA"], annual, {"PA": 90.0}, {"PA": "x"}, [2026], "2026-11-24",
        tmp_path, _client(_Server(files)), manifest=None,
    )  # fmt: skip
    nc = out["nowcast"]
    assert nc["status"] == "available" and nc["through_month"] == 9
    assert nc["next_file"] == "st2610y.txt" and nc["next_release_date"] is None
    pa = nc["states"]["PA"]
    assert pa["ytd"] == 40 and pa["mid"] == round(40 / 0.75) == pa["low"] == pa["high"]
    assert pa["carried_annual"] == 90


def test_bridge_unavailable_when_no_monthly_file(tmp_path):
    settings = card.load_settings()
    out = card._bridge(
        settings, ["PA"], {"PA": {}}, {"PA": 1.0}, {"PA": "x"}, [2026], "2026-11-24",
        tmp_path, _client(_Server({})), manifest=None,
    )  # fmt: skip
    assert out["method"] == "carry_annual"
    assert out["nowcast"]["status"] == "unavailable"
    assert "no monthly" in out["nowcast"]["reason"]


# ----------------------------------------------------------------- nowcast check (written rule)

SPEC = {
    "id": "chk",
    "label": "warning",
    "low": "low",
    "high": "high",
    "margin": 0.0,
    "sensitivity": {"id": "sens", "label": "s", "level": "mid", "ends": ["low", "high"]},
}


def test_nowcast_check_by_hand():
    nc = {"low": 80, "mid": 90, "high": 100, "carried_annual": 120}
    got = card.nowcast_check(nc, SPEC, 5, 600.0, 2026)
    assert got["status"] == "below"  # the year runs below the carried level
    assert "running below" in got["warning"]
    s = got["sensitivity"]
    assert (s["p10"], s["p50"], s["p90"]) == (400, 450, 500)
    assert s["difference"] == -150 and s["difference_pct"] == -0.25
    assert "never subtracted" in s["formula"]
    up = card.nowcast_check({**nc, "carried_annual": 70}, SPEC, 5, 350.0, 2026)
    assert up["status"] == "above" and "running above" in up["warning"]
    inside = card.nowcast_check({**nc, "carried_annual": 95}, SPEC, 5, 475.0, 2026)
    assert inside["status"] == "inside" and "sensitivity" not in inside
    edge = card.nowcast_check({**nc, "carried_annual": 100}, SPEC, 5, 500.0, 2026)
    assert edge["status"] == "inside"  # on the end is inside
    wide = card.nowcast_check(nc, {**SPEC, "margin": 0.25}, 5, 600.0, 2026)
    assert wide["status"] == "inside"  # 120 - 30 = 90 <= 100


def test_saved_card_warns_where_the_carried_level_is_outside_the_nowcast(doc):
    nc = doc["bridge"]["nowcast"]
    if nc["status"] != "available":
        pytest.skip("no monthly file was posted by the cutoff")
    for s, v in nc["states"].items():
        chk = v["check"]
        outside = v["carried_annual"] > v["high"] or v["carried_annual"] < v["low"]
        assert (chk["status"] != "inside") == outside
        if outside:
            sens = chk["sensitivity"]
            assert sens["p50"] == round(5 * v["mid"])
            assert sens["shipped_state_component"] == doc["states"][s]["state_component"]
            assert sens["use"] == "record_only"


def test_window_rationale_no_longer_claims_the_shipped_window_holds_2021(doc):
    d = doc["diagnostics"]["baseline_pa_window_2022_2025"]
    assert "includes it" not in d["rationale"]
    assert "no longer removes the 2021 spike" in d["rationale"]
    spec = card.load_settings()["window_diagnostics"]["baseline_pa_window_2022_2025"]
    assert "%" not in spec["rationale"]  # the size is computed, never typed
    assert f"{100 * d['difference_pct']:.1f}%" in d["formula"]


# ----------------------------------------------------------------- rule table


def test_rule_table_reuses_the_engine_baseline_on_testland():
    from visionhousing.baseline.contest import (
        alternative_pick,
        place_info_for_context,
        rule_baselines,
        run_contest,
    )
    from visionhousing.baseline.project import baseline_from_ledger
    from visionhousing.engine.context import load_context

    ctx = load_context("TL")
    rules = load_place_rules()
    info = place_info_for_context(ctx)
    contest = run_contest(ctx.permits, ctx.ledger, rules, info)
    rows = rule_baselines(ctx.permits, contest, ctx.ledger, rules, widen=False, state="TL")
    assert [r["rule"] for r in rows] == [r.name for r in contest.rules]
    assert sum(r["chosen"] for r in rows) == 1
    shipped = next(r for r in rows if r["chosen"])
    base, _ = baseline_from_ledger(ctx.permits, ctx.ledger, widen=False, places=info)
    assert shipped["rule"] == base.rule
    assert shipped["state"]["p50"] == pytest.approx(base.state.p50)
    assert shipped["state"]["p10"] == pytest.approx(base.state.p10)
    for r in rows:
        assert r["state"]["p10"] <= r["state"]["p50"] <= r["state"]["p90"]
    alt = alternative_pick(ctx.permits, contest, ctx.ledger, rules, widen=False, state="TL")
    if alt["state"] is not None:
        row = next(r for r in rows if r["rule"] == alt["rule"])
        assert row["state"]["p50"] == pytest.approx(alt["state"]["p50"])


def test_rule_table_file_names_the_fallback_openly():
    path = card.RULE_TABLE_PATH
    if not path.is_file():
        pytest.skip("rule table not generated yet")
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    for s, e in doc["states"].items():
        assert len(e["rules"]) == 7
        assert sum(r["chosen"] for r in e["rules"]) == 1
        assert (e["winner_reason"] == "in band") == bool(e["rules_in_band"])
        assert card.rule_table_for(s)["winner"] == e["winner"] == card.shipped_rules()[s]


def test_shipped_rule_falls_back_to_the_rule_table_winner(tmp_path):
    """A state with no reliability-study entry ships its own rule-contest winner.

    The engine picks every state's rule by the same contest; the reliability study records it
    only for the states it covered, and the rule table (the same contest on the state's
    context) names it for the rest.
    """
    rel = tmp_path / "rel.yaml"
    rel.write_text(yaml.safe_dump({"states": {"PA": {"rule": "last_3_mean"}}}), encoding="utf-8")
    table = tmp_path / "table.yaml"
    table.write_text(
        yaml.safe_dump({"states": {"PA": {"winner": "other"}, "OH": {"winner": "top_down_share"}}}),
        encoding="utf-8",
    )
    got = card.shipped_rules(rel, rule_table=table)
    assert got == {"PA": "last_3_mean", "OH": "top_down_share"}  # the study wins where it ran


def test_every_card_state_has_a_shipped_rule():
    settings = card.load_settings()
    assert set(settings["states"]) <= set(card.shipped_rules())
