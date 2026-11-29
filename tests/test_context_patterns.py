"""Patterns (state context layer): declared pairs, fixed words, seeded figures, every pair shown.

Made-up counties only: a stand-in for a built context folder and a saved run, so the tests
need no fetched data. The last test also reads the real built states when present.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from visionhousing.context import patterns as pat
from visionhousing.context import store
from visionhousing.context.indicators import screen
from visionhousing.context.schema import ContextError
from visionhousing.context.wording import banned_hits, scan_payload

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "web" / "js" / "ui" / "patterns.js"
N = 30
GEO = [f"99{i:03d}" for i in range(N)]


# ---------------------------------------------------------------- a stand-in state


def _indicator(ident: str) -> SimpleNamespace:
    return SimpleNamespace(
        title=f"Title of {ident}", unit="u", period="2020-2024", basis="observed",
        formula=f"formula of {ident}", sources=("src",),
    )  # fmt: skip


def _side(values: dict[str, dict[str, float | None]], homes: float = 2000.0) -> SimpleNamespace:
    """A built context folder holding ``values`` (indicator -> county -> value)."""
    block = pat.check()
    ids = {i for p in block["pairs"] for i in (p["x"], p["y"]) if not i.startswith(pat.RUN_PREFIX)}
    ids |= {"scr_permits_per_1000_homes"}
    registry = SimpleNamespace(indicators={i: _indicator(i) for i in ids})

    def records(level: str = "county", *, indicator: str | None = None, **_):
        by = values.get(indicator or "", {})
        return [SimpleNamespace(geoid=g, value=v, n=homes) for g, v in by.items()]

    return SimpleNamespace(state="ZZ", state_fips="99", registry=registry, records=records)


def _values(rng: np.random.Generator, *, skip: str = "") -> dict[str, dict[str, float]]:
    block = pat.check()
    ids = {i for p in block["pairs"] for i in (p["x"], p["y"]) if not i.startswith(pat.RUN_PREFIX)}
    out = {i: dict(zip(GEO, rng.random(N), strict=True)) for i in ids if i != skip}
    base = out["scr_permits_per_1000_homes"]
    out["mig_domestic_rate_5y"] = {g: v + 0.05 * rng.random() for g, v in base.items()}
    return out


def _saved(tmp: Path, p50: dict[str, float]) -> Path:
    """A saved static export with one accessory dwelling run."""
    folder = tmp / "data"
    (folder / "ZZ" / "runs").mkdir(parents=True)
    index = {"seed": 0, "runs": ["baseline", "adu"], "package": []}
    (folder / "ZZ" / "index.json").write_text(json.dumps(index), encoding="utf-8")
    counties = {
        g: {"p10": v / 2, "p50": v, "p90": v * 2, "source_ids": ["bps"], "assumption_ids": ["a"]}
        for g, v in p50.items()
    }
    run = {"seed": 0, "draws": 2000, "hashes": {"code": "c0de"},
           "reform_results": {"adu": {"counties": counties}}}  # fmt: skip
    (folder / "ZZ" / "runs" / "adu.json").write_text(json.dumps(run), encoding="utf-8")
    return folder


@pytest.fixture
def zz(monkeypatch, tmp_path):
    """Patterns over 30 made-up counties, with a saved run; returns (reply, side, saved)."""
    rng = np.random.default_rng(11)
    side = _side(_values(rng, skip="hmda_investment_purchase_share"))
    monkeypatch.setattr(store, "open_state", lambda st, root=None, **_: side)
    monkeypatch.setattr(screen, "_county_names", lambda st: {g: f"County {g}" for g in GEO})
    saved = _saved(tmp_path, {g: float(v) for g, v in zip(GEO, rng.random(N) * 40, strict=True)})
    return pat.state_patterns("ZZ", saved=saved), side, saved


# ---------------------------------------------------------------- declared first


def test_the_real_declaration_is_fingerprinted_and_small():
    block = pat.check()
    raw = yaml.safe_load(pat.PREREGISTRATION_PATH.read_text(encoding="utf-8"))
    assert raw["sha256"] == pat.fingerprint(raw) == block["sha256"]
    s = pat.load_settings()
    assert 1 <= len(block["pairs"]) <= int(s["max_pairs"])
    for p in block["pairs"]:
        assert p["question"].endswith("?") and p["why"], p["id"]


def test_changing_any_declared_pair_stops_every_pattern(tmp_path, monkeypatch):
    text = pat.PREREGISTRATION_PATH.read_text(encoding="utf-8")
    copy = tmp_path / "preregistration.yaml"
    copy.write_text(text.replace("mig_domestic_rate_5y", "mig_domestic_rate_latest"), "utf-8")
    with pytest.raises(pat.NotDeclaredError, match="no longer match"):
        pat.check(copy)
    reply = pat.state_patterns("ZZ", path=copy)
    assert reply["status"] == "not_declared" and reply["pairs"] == []
    # A justification is fingerprinted too.
    copy.write_text(text.replace("two sides of local", "two halves of local"), "utf-8")
    with pytest.raises(pat.NotDeclaredError):
        pat.check(copy)


FIRST_SHA = "423b456c017425f2c56b4626f032a55a0838aef71d5a3795ed48d5a94f457444"


def test_the_decision_rule_has_its_own_fingerprint_and_the_first_is_unchanged():
    raw = yaml.safe_load(pat.PREREGISTRATION_PATH.read_text(encoding="utf-8"))
    assert raw["sha256"] == FIRST_SHA == pat.fingerprint(raw)  # pairs block untouched
    assert raw["rule_sha256"] == pat.rule_fingerprint(raw)
    assert str(raw["rule_declared_on"]) == "2026-11-29" and "stricter" in raw["rule_note"]
    block = pat.check()
    assert block["rule"]["verdict"] == pat.RULE_VERDICT
    # The settings the figures use are the declared ones.
    s = pat.load_settings()
    for k, v in block["rule"].items():
        if k != "verdict":
            assert s[k] == v, k


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("interval_level: 0.90", "interval_level: 0.80"),
        ("critical_alpha: 0.05", "critical_alpha: 0.10"),
        ("min_counties: 8", "min_counties: 5"),
        ("verdict: interval_excludes_zero_and_rho_at_least_critical", "verdict: interval_only"),
        ("only made stricter", "made stricter"),
    ],
)
def test_changing_a_rule_setting_stops_every_pattern(tmp_path, old, new):
    text = pat.PREREGISTRATION_PATH.read_text(encoding="utf-8")
    assert old in text
    copy = tmp_path / "preregistration.yaml"
    copy.write_text(text.replace(old, new), "utf-8")
    assert pat.fingerprint(yaml.safe_load(copy.read_text("utf-8"))) == FIRST_SHA
    with pytest.raises(pat.NotDeclaredError, match="rule"):
        pat.check(copy)
    reply = pat.state_patterns("ZZ", path=copy)
    assert reply["status"] == "not_declared" and reply["pairs"] == []


def test_a_declaration_without_its_rule_block_shows_nothing(tmp_path):
    raw = yaml.safe_load(pat.PREREGISTRATION_PATH.read_text(encoding="utf-8"))
    for key in ("rule", "rule_sha256"):
        copy = tmp_path / f"no_{key}.yaml"
        copy.write_text(yaml.safe_dump({k: v for k, v in raw.items() if k != key}), "utf-8")
        with pytest.raises(pat.NotDeclaredError, match="rule"):
            pat.check(copy)


def test_moves_with_needs_rho_to_reach_the_critical_value():
    rng = np.random.default_rng(3)
    x = rng.random(N)
    y = x + 0.3 * rng.random(N)
    pair = {"id": "p", "x": "a", "y": "b", "question": "Q?"}
    xs, ys = dict(zip(GEO, x, strict=True)), dict(zip(GEO, y, strict=True))
    loose = pat.describe(pair, xs, ys, critical=lambda n: 0.0)
    assert loose["interval"][0] > 0 and loose["verdict"] == "moves with"
    strict = pat.describe(pair, xs, ys, critical=lambda n: 0.999)
    assert strict["rho"] == loose["rho"] and strict["interval"] == loose["interval"]
    assert strict["verdict"] == "no clear pattern" and strict["direction"] == ""
    assert strict["critical_value"] == 0.999


def test_reply_carries_the_rule_and_its_fingerprint(zz):
    reply, _, _ = zz
    block = pat.check()
    assert reply["rule_sha256"] == block["rule_sha256"]
    assert reply["rule_declared_on"] == "2026-11-29" and reply["rule_note"] == block["rule_note"]
    for k, v in block["rule"].items():
        if k != "verdict":
            assert reply["settings"][k] == v


def test_computed_pairs_are_exactly_the_declared_pairs(zz):
    reply, _, _ = zz
    block = pat.check()
    assert reply["status"] == "ok" and pat.matches_declared(reply, block)
    assert [p["id"] for p in reply["patterns"]] == [p["id"] for p in block["pairs"]]
    assert reply["sha256"] == block["sha256"] and reply["declared_on"] == block["declared_on"]
    # Every declared pair is a cell of the matrix, once; no undeclared pair is computed.
    cells = [c for row in reply["matrix"]["cells"] for c in row if c]
    assert sorted(cells) == sorted(p["id"] for p in block["pairs"])
    tampered = {**reply, "patterns": reply["patterns"][1:]}
    assert not pat.matches_declared(tampered, block)
    extra = {**reply, "patterns": [*reply["patterns"], {"id": "undeclared"}]}
    assert not pat.matches_declared(extra, block)


def test_a_pair_whose_measure_is_not_built_is_shown_not_hidden(zz):
    reply, _, _ = zz
    (loans,) = [p for p in reply["patterns"] if p["y"] == "hmda_investment_purchase_share"]
    assert loans["status"] == "not_built" and "rho" not in loans
    assert "investment" in loans["message"] and loans["message"].startswith("Not built yet")


def test_modeled_side_and_pair_validation(tmp_path):
    s = pat.load_settings()
    bad = {"id": "p", "x": "run:adu_added_per_1000_homes", "y": "a", "question": "Q?"}
    with pytest.raises(ContextError, match="x_modeled"):
        pat._check_pairs([bad], s)
    with pytest.raises(ContextError, match="modeled_measures"):
        pat._check_pairs([{**bad, "x": "run:nothing", "x_modeled": True}], s)
    with pytest.raises(ContextError, match="banned"):
        pat._check_pairs([{"id": "p", "x": "a", "y": "b", "question": "Q?",
                           "why": "Jobs lead to permits."}], s)  # fmt: skip


# ---------------------------------------------------------------- the figures


def test_interval_is_reproducible_with_its_seed():
    rng = np.random.default_rng(5)
    x, y = rng.random(20), rng.random(20)
    a = pat.rank_interval(x, y, level=0.9, draws=500, seed=7)
    assert a == pat.rank_interval(x, y, level=0.9, draws=500, seed=7)
    assert a != pat.rank_interval(x, y, level=0.9, draws=500, seed=8)
    pair = {"id": "p", "x": "a", "y": "b", "question": "Q?"}
    xs, ys = dict(zip(GEO[:20], x, strict=True)), dict(zip(GEO[:20], y, strict=True))
    one, two = pat.describe(pair, xs, ys), pat.describe(pair, xs, ys)
    assert one["interval"] == two["interval"] and one["seed"] == two["seed"]
    assert one["interval_level"] == 0.9


def test_critical_value_is_computed_for_n_and_never_typed(zz):
    reply, _, _ = zz
    s = pat.load_settings()
    ok = [p for p in reply["patterns"] if p["status"] == "ok"]
    assert ok and {p["n"] for p in ok} == {N}
    expect = pat.critical_value(
        N, alpha=s["critical_alpha"], draws=s["permutation_draws"], seed=s["seed"] + N
    )
    assert {p["critical_value"] for p in ok} == {expect}  # one figure per n, recomputable
    assert all(p["critical_seed"] == s["seed"] + N for p in ok)
    # Smaller places need a larger rho; the plan's illustrations are typed nowhere.
    assert pat.critical_value(14, alpha=0.05, draws=20000, seed=1) > expect
    for path in (pat.PATTERNS_PATH, pat.PREREGISTRATION_PATH, JS):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"0\.(53|41|24)\d*", text), path.name


def test_card_carries_rho_interval_n_critical_and_the_county_left_out(zz):
    reply, _, _ = zz
    (p,) = [q for q in reply["patterns"] if q["id"] == "permits_vs_domestic_migration"]
    assert p["rho"] > 0.9 and p["interval"][0] > 0 and p["verdict"] == "moves with"
    assert p["direction"] == "in the same direction"
    loo = p["leave_one_out"]
    assert loo["geoid"] in GEO and loo["name"] == f"County {loo['geoid']}"
    assert loo["name"] in loo["sentence"] and f"{loo['rho']:.2f}" in loo["sentence"]
    caption = f"A pattern across {N} counties is a prompt for a question, not a finding."
    assert p["caption"] == caption
    assert p["sentence"].startswith(f"Across {N} counties, Title of scr_permits_per_1000_homes")
    assert len(p["points"]) == N and {"rx", "ry"} <= set(p["points"][0])


def test_modeled_pair_reads_the_saved_run_and_says_modeled(zz):
    reply, side, saved = zz
    (p,) = [q for q in reply["patterns"] if q["id"] == "adu_modeled_vs_renter_one_unit"]
    assert p["status"] == "ok" and p["modeled"] is True
    assert p["modeled_note"] == "modeled result, not an observation"
    m = reply["measures"]["run:adu_added_per_1000_homes"]
    assert m["modeled"] and m["basis"] == "modeled" and m["run"]["hashes"] == {"code": "c0de"}
    values, _, missing = pat.modeled_side(
        "ZZ", "run:adu_added_per_1000_homes", side, settings=pat.load_settings(), saved=saved
    )
    run = json.loads((saved / "ZZ" / "runs" / "adu.json").read_text())
    g = GEO[3]
    assert missing == "" and values[g] == pytest.approx(
        run["reform_results"]["adu"]["counties"][g]["p50"] * 1000 / 2000.0
    )
    head = {c["id"]: c for c in reply["matrix"]["columns"]}
    assert head["run:adu_added_per_1000_homes"]["modeled"] is True
    observed = [q for q in reply["patterns"] if q["status"] == "ok" and not q["modeled"]]
    assert observed and all(q["modeled_note"] == "" for q in observed)


def test_no_saved_run_means_the_modeled_pair_is_not_built(monkeypatch, tmp_path):
    side = _side(_values(np.random.default_rng(2)))
    monkeypatch.setattr(store, "open_state", lambda st, root=None, **_: side)
    monkeypatch.setattr(screen, "_county_names", lambda st: {})
    reply = pat.state_patterns("ZZ", saved=tmp_path / "nothing")
    (p,) = [q for q in reply["patterns"] if q["id"] == "adu_modeled_vs_renter_one_unit"]
    assert p["status"] == "not_built" and "make export-static" in p["message"]


# ---------------------------------------------------------------- words and the chart


def test_no_banned_words_anywhere_a_pattern_is_put_into_words(zz):
    reply, _, _ = zz
    assert scan_payload(reply, pattern=True) == []
    s = pat.load_settings()
    assert scan_payload({k: s[k] for k in ("words", "sentences", "view", "caption",
                                          "modeled_note", "modeled_measures")},
                        pattern=True) == []  # fmt: skip
    for p in pat.check()["pairs"]:
        assert banned_hits(p["question"] + " " + p["why"], pattern=True) == [], p["id"]
    strings = re.findall(r'"([^"\n]*)"|`([^`]*)`', JS.read_text(encoding="utf-8"))
    text = " ".join(a or b for a, b in strings)
    assert banned_hits(text, pattern=True) == []


def test_only_the_fixed_words_are_used(zz):
    reply, _, _ = zz
    s = pat.load_settings()
    for p in reply["patterns"]:
        if p["status"] != "ok":
            continue
        assert p["verdict"] in (s["words"]["moves_with"], s["words"]["none"])
        assert p["direction"] in ("", s["words"]["same"], s["words"]["opposite"])
        if p["verdict"] == s["words"]["none"]:
            assert (
                p["rho"] is None
                or p["interval"][0] <= 0 <= p["interval"][1]
                or abs(p["rho"]) < p["critical_value"]
            )
        else:  # "moves with": the interval leaves out zero and rho reaches the printed value
            assert not p["interval"][0] <= 0 <= p["interval"][1]
            assert abs(p["rho"]) >= p["critical_value"]


def test_no_fitted_line(zz):
    reply, _, _ = zz
    flat = json.dumps(reply).lower()
    for word in ("slope", "intercept", "regression", "fitted_line", "trend"):
        assert f'"{word}' not in flat
    js = JS.read_text(encoding="utf-8")
    assert not re.search(r"<(line|path|polyline)\b", js)
    assert "No line is fitted" in pat.load_settings()["view"]["chart_note"]


# ---------------------------------------------------------------- static file and the API


def test_static_file_is_the_reply_and_small(zz, tmp_path):
    reply, _, saved = zz
    info = pat.write_static_patterns("ZZ", tmp_path / "web", saved=saved)
    assert info["written"]
    data = json.loads(Path(info["path"]).read_text(encoding="utf-8"))
    assert data == json.loads(json.dumps(reply))
    assert Path(info["path"]).name == pat.STATIC_FILE
    assert info["gzip_bytes"] < 20_000  # one state's share of the context allowance


def test_api_route_serves_the_same_reply(zz, monkeypatch, tmp_path):
    from tests.asgi_client import AsgiClient
    from visionhousing.api.app import create_app
    from visionhousing.context import routes

    reply, _, saved = zz
    real = pat.state_patterns
    monkeypatch.setattr(routes.pat, "state_patterns", lambda st: real(st, saved=saved))
    client = AsgiClient(create_app(packs_dir=tmp_path / "packs"))
    body = client.get("/api/v1/context/patterns?state=ZZ").json()
    assert body["patterns"] == json.loads(json.dumps(reply["patterns"]))


def test_real_states_when_built():
    """On a computer with built context folders: every declared pair shown, clean words."""
    block = pat.check()
    for st in ("PA", "VT", "MA", "WY"):
        try:
            store.open_state(st)
        except store.ContextNotBuiltError:
            continue
        reply = pat.state_patterns(st)
        assert reply["status"] == "ok" and pat.matches_declared(reply, block), st
        assert scan_payload(reply, pattern=True) == [], st
        crit = {p["n"]: p["critical_value"] for p in reply["patterns"] if p.get("rho") is not None}
        for p in reply["patterns"]:  # the words follow the printed test
            if p.get("verdict") == "moves with":
                assert abs(p["rho"]) >= p["critical_value"], (st, p["id"])
        s = pat.load_settings()
        for n, c in crit.items():
            assert c == pat.critical_value(
                n, alpha=s["critical_alpha"], draws=s["permutation_draws"], seed=s["seed"] + n
            )
