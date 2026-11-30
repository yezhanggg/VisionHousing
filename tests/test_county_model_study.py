"""The county model end to end on the synthetic example: test, newest fit, reply and command.

One run of ``run_fixture`` (the whole pipeline with the example's smaller
settings) feeds every test here. They check the results file, the measures and
the words rule, the reply's schema and size budget, the banned words, the
comparison with a shipped baseline, the live address and the command line. A
separate small panel with no common shocks checks that the ranges catch about
eight windows in ten when the past is like the future. No real data and no
network.
"""

from __future__ import annotations

import gzip
import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from tests.asgi_client import AsgiClient
from visionhousing.context.county_model import payload as pl
from visionhousing.context.county_model import pipeline, synthetic
from visionhousing.context.county_model.features import build_table
from visionhousing.context.county_model.panel import load_panel
from visionhousing.context.county_model.settings import load_settings, plan_from, with_overrides
from visionhousing.context.county_model.study import fit_at_origin
from visionhousing.context.static import static_files

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "context" / "county_model"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("cm")
    out = pipeline.run_fixture(out_dir)
    return out, yaml.safe_load(out.results.read_text(encoding="utf-8"))


def _fake_static(folder: Path, state: str, p10: float, p50: float, p90: float) -> None:
    d = folder / state
    d.mkdir(parents=True, exist_ok=True)
    summary = {
        "state": state,
        "baseline": {
            "name": "baseline permitted units 2027-2031, state",
            "p10": p10,
            "p50": p50,
            "p90": p90,
        },
        "hashes": {"code": "a" * 64, "data": "b" * 64, "assumptions": "c" * 64},
        "seed": 0,
        "draws": 2000,
    }
    (d / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "baseline-card.json").write_text(
        json.dumps({"forecast_window": [2027, 2031]}), encoding="utf-8"
    )


# ---------------------------------------------------------------- the example itself


def test_the_example_rebuilds_byte_for_byte(tmp_path):
    names = synthetic.make_fixture(tmp_path)
    assert names == ["centres.csv", "permits.csv.gz", "residents.csv", "truth.yaml"]
    for name in names:
        assert (tmp_path / name).read_bytes() == (FIXTURE / name).read_bytes(), name
    assert sum((FIXTURE / n).stat().st_size for n in names) < 120_000


def test_every_county_left_out_is_listed_with_its_reason():
    panel = load_panel(load_settings(), fixture=FIXTURE)
    truth = yaml.safe_load((FIXTURE / "truth.yaml").read_text(encoding="utf-8"))
    assert {r["fips"]: r["reason"] for r in panel.left_out} == truth["left_out"]
    assert panel.n == 180 and panel.synthetic
    assert not set(truth["left_out"]) & set(panel.fips.tolist())


# ---------------------------------------------------------------- results


def test_results_hold_all_four_rows_for_every_holdout(run):
    _, doc = run
    rows = doc["study"]["rows"]
    pairs = set(zip(rows["holdout"], rows["model"], strict=True))
    holdouts = {"out_of_time", "space_and_time", "midwest", "sun_belt", "rust_belt"}
    models = {"poisson", "trees", "shipped_rule", "national_mean"}
    assert pairs == {(h, m) for h in holdouts for m in models}
    assert doc["study"]["named_model"] in ("poisson", "trees")
    assert set(doc["study"]["verdicts"]) == {"poisson", "trees"}
    for v in doc["study"]["verdicts"].values():
        assert v in ("more_accurate", "about_as_accurate", "less_accurate")
    assert doc["edition"]["synthetic"] is True
    assert doc["production"]["edition"]["target_years"] == [2027, 2031]


def test_the_verdicts_follow_the_rows(run):
    _, doc = run
    from visionhousing.context.county_model.measures import named_model, verdict

    rows = doc["study"]["rows"]
    by = {
        (h, m): {k: rows[k][i] for k in rows}
        for i, (h, m) in enumerate(zip(rows["holdout"], rows["model"], strict=True))
    }
    for m in ("poisson", "trees"):
        want = verdict(
            by[("out_of_time", m)], by[("out_of_time", "shipped_rule")], (0.75, 0.85), 0.05
        )
        assert doc["study"]["verdicts"][m] == want
    want = named_model(
        by[("space_and_time", "trees")], by[("space_and_time", "poisson")], (0.75, 0.85), 0.05
    )
    assert doc["study"]["named_model"] == want


def test_results_file_stays_small_and_sidecars_are_written(run):
    out, doc = run
    assert out.results.stat().st_size < 80_000
    w = gzip.decompress(out.windows().read_bytes()).decode()
    assert w.startswith("origin,holdout,group,model,fips,")
    prod = gzip.decompress(out.production().read_bytes()).decode().splitlines()
    assert len(prod) == 181
    assert (
        doc["study"]["importance"]["poisson"]["feature"][0]
        in doc["production"]["coefficients"]["feature"]
    )
    assert len(doc["production"]["dependence"]) == 6


def test_groups_cover_every_grouping(run):
    _, doc = run
    kinds = set(doc["study"]["groups"]["kind"])
    assert kinds == {
        "census_region",
        "census_division",
        "size_class",
        "trend_class",
        "growth_type_today",
    }


def test_ranges_catch_about_eight_in_ten_when_the_past_is_like_the_future():
    """A stationary panel (no common shocks): out-of-time coverage near 80% for every model."""
    settings = load_settings()
    plan = plan_from(
        with_overrides(
            settings["scoring"],
            {**settings["fixture"]["scoring_overrides"], "models.trees.grid": [[30, 1, 0.1]]},
        )
    )
    panel = load_panel(settings, fixture=FIXTURE)
    rng = np.random.default_rng(11)
    n, y = panel.units.shape[:2]
    base = np.exp(rng.normal(np.log(4.0), 0.5, n))[:, None]
    lam = base * np.exp(rng.normal(0, 0.35, (n, y))) * panel.residents[:, None] / 1000.0
    units = np.zeros_like(panel.units)
    units[:, :, 0] = rng.poisson(lam)
    steady = replace(panel, units=units, reported=units.sum(axis=2))
    table = build_table(steady, plan)
    every = np.ones(n, dtype=bool)
    inside = {m: [] for m in ("poisson", "trees", "shipped_rule", "national_mean")}
    for o in range(2010, 2020):
        fit = fit_at_origin(table, plan, o, every, every, holdout="out_of_time", spatial=False)
        actual = table.rate(o)
        for m, mf in fit.models.items():
            inside[m].append((actual >= mf.p10) & (actual <= mf.p90))
    for m, v in inside.items():
        cov = float(np.concatenate(v).mean())
        assert 0.70 <= cov <= 0.90, (m, cov)


# ---------------------------------------------------------------- the reply


@pytest.fixture(scope="module")
def reply(run, tmp_path_factory):
    out, _ = run
    static = tmp_path_factory.mktemp("static")
    totals = pl.build_payload(results=out.results, sidecar=out.sidecar, static_data=static)
    codes = totals["states"]["code"]
    i = codes.index("OH")
    p10, p50, p90 = (totals["states"][k][i] for k in ("p10", "p50", "p90"))
    _fake_static(static, "OH", p10 * 0.9, p50, p90 * 1.1)  # overlaps, middle inside
    _fake_static(static, "GA", 1.0, 2.0, 3.0)  # far below: no overlap
    _fake_static(static, "PA", 1.0, 2.0, 3.0)  # a county of PA is left out
    return pl.build_payload(
        results=out.results, sidecar=out.sidecar, static_data=static, static=True
    )


def test_reply_schema_columns_and_order(reply):
    assert reply["schema"] == "county_model.v1" and reply["status"] == "ok"
    assert reply["feeds_model"] is False and reply["static"] is True
    for block in ("states", "counties", "groups", "coefficients"):
        cols = reply[block]
        lengths = {len(v) for v in cols.values()}
        assert len(lengths) == 1, block
    c = reply["counties"]
    assert len(c["fips"]) == 180
    assert all(lo <= mid <= hi for lo, mid, hi in zip(c["p10"], c["p50"], c["p90"], strict=True))
    assert [m["id"] for m in reply["models"]] == [
        "poisson",
        "trees",
        "shipped_rule",
        "national_mean",
    ]
    assert len(reply["scores"]["rows"]["holdout"]) == 20
    named = [h for h in reply["holdouts"] if "official" in h.get("note", "")]
    assert [h["id"] for h in named] == ["midwest", "sun_belt", "rust_belt"]
    assert reply["left_out"]["count"] == 3
    assert reply["prereg"]["sha256"] and reply["edition"]["synthetic"] is True
    # The outlines and centres come from a boundary file not registered yet, so no
    # boundary source is named until it is (never the wrong file).
    assert {s["id"] for s in reply["sources"]} == {
        "bps_county_annual",
        "census_popest_county_components",
    }
    assert len(reply["classes"]["p50"]["labels"]) == 5


def test_reply_has_no_banned_word_and_fits_its_budget(reply):
    assert pl.banned_words(reply) == []
    # The size is measured with the size block itself included, so it is the file's size.
    raw, gz = pl.payload_size(reply)
    assert raw <= 260_000 and gz <= 90_000
    assert reply["size"]["raw_bytes"] == raw
    assert gz <= reply["size"]["gzip_bytes"] <= gz + 8


def test_static_file_size_is_the_size_on_disk(run, tmp_path):
    out, _ = run
    target = tmp_path / "US" / "county_model.json"
    res = pl.write_static(target, results=out.results, sidecar=out.sidecar, static_data=tmp_path)
    assert res["written"], res
    data = target.read_bytes()
    body = json.loads(data)
    assert body["size"]["raw_bytes"] == len(data) == res["raw_bytes"]
    gz = len(gzip.compress(data, compresslevel=6, mtime=0))
    # Exact, or a few bytes over where compression has no size that holds still.
    assert gz <= body["size"]["gzip_bytes"] <= gz + 8


def test_static_file_leaves_out_the_grid_choice_of_each_fit(run, reply, tmp_path):
    out, _ = run
    assert "chosen" not in reply["folds"]
    assert reply["folds"]["origins"] and "production" in reply["folds"]
    live = pl.build_payload(results=out.results, sidecar=out.sidecar, static_data=tmp_path)
    assert live["folds"]["chosen"]["origin"]


def _with_rows(doc: dict, **cols) -> dict:
    rows = {k: list(v) for k, v in doc["study"]["rows"].items()}
    for k, v in cols.items():
        rows[k] = v(rows)
    return {**doc, "study": {**doc["study"], "rows": rows}}


def test_coverage_sentence_names_its_model_and_its_band(run, tmp_path):
    out, doc = run
    w = load_settings()["words"]
    # Large counts get thousands separators.
    doc = _with_rows(
        doc,
        windows=lambda r: [29_120] * len(r["windows"]),
        covered=lambda r: [21_592] * len(r["covered"]),
    )
    res = tmp_path / "results.yaml"
    res.write_text(yaml.safe_dump(doc), encoding="utf-8")
    body = pl.build_payload(results=res, sidecar=out.sidecar, static_data=tmp_path)
    named = body["named_model"]
    rows = body["scores"]["rows"]
    lo, hi = (f"{round(100 * b)}%" for b in body["scores"]["band"])
    for m in ("poisson", "trees"):
        i = next(
            j
            for j, (h, x) in enumerate(zip(rows["holdout"], rows["model"], strict=True))
            if h == "out_of_time" and x == m
        )
        text = body["scores"]["verdicts"][m]["coverage"]
        assert not text.startswith("Its ")
        assert w["models_in_sentence"][m] in text
        assert w["band_words"][rows["band"][i]] in text
        assert f"{lo} to {hi}" in text
        assert "21,592 of 29,120" in text
    # The named model's sentence is the one the map's lede prints.
    assert body["scores"]["sentences"][0] == body["scores"]["verdicts"][named]["coverage"]
    assert f"{lo} to {hi}" in body["scores"]["band_text"]


def test_coverage_band_is_not_typed_in_the_template():
    w = load_settings()["words"]
    assert "75%" not in w["coverage_sentence"] and "85%" not in w["coverage_sentence"]


def test_reply_says_what_the_shipped_rule_row_tests(reply):
    note = reply["scores"]["shipped_rule_note"]
    assert "does not test the shipped baseline's own ranges" in note
    assert pl.banned_words({"note": note}) == []


def test_groups_carry_their_band_word(reply):
    g = reply["groups"]
    assert len(g["band"]) == len(g["coverage"])
    assert set(g["band"]) <= {"inside", "under", "over"}


def test_banned_words_are_caught():
    assert pl.banned_words({"a": "This model predicts permits"})
    assert pl.banned_words({"a": ["the forecast says"]})
    assert pl.banned_words({"a": "It causes growth"})
    assert pl.banned_words({"caveat": "the likely range"}) == []


def test_over_budget_drops_dependence_first(reply):
    settings = load_settings()
    pay = {**settings["payload"], "budget_raw_bytes": reply["size"]["raw_bytes"] - 100}
    small = pl._fit_budget(json.loads(json.dumps({**reply, "dropped": []})), pay)
    assert small["dropped"][0] == "dependence" and small["dependence"] == []


def test_beside_says_only_the_two_sentences(reply):
    beside = {b["state"]: b for b in reply["beside"]}
    assert beside["OH"]["overlap"] is True and beside["OH"]["middle_inside"] is True
    assert beside["OH"]["sentences"] == [
        "The two ranges overlap.",
        "The county model's middle is inside the shipped range.",
    ]
    assert beside["GA"]["overlap"] is False and beside["GA"]["middle_inside"] is False
    assert beside["PA"]["overlap"] is None and beside["PA"]["sentences"][0].startswith(
        "Not compared"
    )
    assert (
        beside["OH"]["run_id"]
        == "OH/baseline/aaaaaaaaaaaa.bbbbbbbbbbbb.cccccccccccc/seed-0/draws-2000"
    )
    assert next(s for s in reply["states"]["has_pack"] if s) is True


def test_static_file_is_written_and_not_counted_in_the_context_budget(run, tmp_path):
    out, _ = run
    target = tmp_path / "US" / "county_model.json"
    res = pl.write_static(target, results=out.results, sidecar=out.sidecar, static_data=tmp_path)
    assert res["written"], res
    body = json.loads(target.read_text(encoding="utf-8"))
    assert body["status"] == "ok" and body["static"] is True
    assert target not in static_files(tmp_path)


def test_not_built_is_a_plain_message(tmp_path):
    body = pl.build_payload(results=tmp_path / "none.yaml", sidecar=tmp_path, static_data=tmp_path)
    assert body["status"] == "not_built" and body["feeds_model"] is False
    assert "county-model" in body["message"]


# ---------------------------------------------------------------- the live address and the command


@pytest.fixture(scope="module")
def live_root(run, tmp_path_factory):
    out, _ = run
    root = tmp_path_factory.mktemp("root")
    settings = load_settings()
    res = root / settings["paths"]["results"]
    side = root / settings["paths"]["sidecar"]
    res.parent.mkdir(parents=True)
    shutil.copy(out.results, res)
    shutil.copytree(out.sidecar, side)
    return root


def test_live_address_serves_the_reply_and_one_county(live_root, monkeypatch, tmp_path):
    from visionhousing.api.app import create_app

    monkeypatch.setattr(pl, "ROOT", live_root)
    pl._cached.cache_clear()
    client = AsgiClient(create_app(packs_dir=tmp_path))
    body = client.get("/api/v1/context/county-model").json()
    assert body["status"] == "ok" and "county_detail" not in body
    fips = body["counties"]["fips"][0]
    one = client.get(f"/api/v1/context/county-model?county={fips}").json()
    d = one["county_detail"]
    assert d["fips"] == fips and len(d["contributions"]) == 3 and d["past"]["origin"]
    assert client.get("/api/v1/context/county-model?county=abc").status == 400
    assert client.get("/api/v1/context/county-model?county=00000").status == 404
    pl._cached.cache_clear()


def test_live_address_says_not_built(monkeypatch, tmp_path):
    from visionhousing.api.app import create_app

    monkeypatch.setattr(pl, "ROOT", tmp_path)
    pl._cached.cache_clear()
    client = AsgiClient(create_app(packs_dir=tmp_path))
    body = client.get("/api/v1/context/county-model").json()
    assert body["status"] == "not_built"
    pl._cached.cache_clear()


def test_command_line_check_and_fixture(tmp_path, capsys):
    from visionhousing.cli import main

    main(["context", "county-model", "check"])
    text = capsys.readouterr().out
    assert "pre-registration matches" in text and "lead 2, horizon 5" in text
    rc = main(["context", "county-model", "fixture", "--out", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "county_model_results.yaml").exists()


def test_score_refuses_a_changed_rule_before_reading_data(monkeypatch):
    settings = load_settings()
    settings["scoring"]["holdouts"]["out_of_time"]["origins_from"] = 2011

    def boom(*a, **k):  # pragma: no cover - must never be reached
        raise AssertionError("data read before the pre-registration check")

    monkeypatch.setattr(pipeline, "load_panel", boom)
    with pytest.raises(pipeline.prereg.PreregistrationMismatchError):
        pipeline.score(settings)
    with pytest.raises(pipeline.prereg.PreregistrationMismatchError):
        pipeline.fit(settings)


def test_score_refuses_a_ledger_that_moved(monkeypatch):
    from visionhousing.context.county_model.pipeline import LedgerMismatchError, check_ledger

    plan = plan_from(load_settings()["scoring"])
    assert check_ledger(plan) == {"lead": 2, "horizon": 5}
    with pytest.raises(LedgerMismatchError):
        check_ledger(replace(plan, horizon=4))


def test_miami_dade_is_read_under_one_code_and_a_clash_is_refused():
    import pandas as pd

    from visionhousing.context.county_model.panel import recode_permits

    rule = load_settings()["scoring"]["counties"]["recode"]
    assert {k: v["to"] for k, v in rule.items()} == {"12025": "12086"}
    rows = [["12025", "FL", y, 1, 0, 0, 0, 1, 0] for y in (1997, 1998)]
    rows += [["12086", "FL", y, 2, 0, 0, 0, 2, 0] for y in (1999, 2000)]
    cols = ["county", "state", "year", "units_1", "units_2", "units_3_4", "units_5plus"]
    table = pd.DataFrame(rows, columns=[*cols, "units_reported", "imputed"])
    out = recode_permits(table, {"12025": "12086"})
    assert set(out["county"]) == {"12086"} and sorted(out["year"]) == [1997, 1998, 1999, 2000]
    clash = pd.concat([table, table.iloc[[0]].assign(county="12086")], ignore_index=True)
    with pytest.raises(ValueError, match="both codes"):
        recode_permits(clash, {"12025": "12086"})


def test_reference_rules_keep_their_ranges_and_the_fitted_ones_are_moved(run):
    out, _ = run
    w = pd_read(out.windows())
    ref = w[w["model"].isin(["shipped_rule", "national_mean"])]
    assert (ref["p10"] == ref["p10_first"]).all() and (ref["p90"] == ref["p90_first"]).all()
    fitted = w[w["model"].isin(["poisson", "trees"])]
    assert not (fitted["p90"] == fitted["p90_first"]).all()


SHOCK_SEED = 1
"""The review's random-walk panel, seed 1. Not a law: with seed 3 the trees' moved ranges
catch fewer windows (1,242 against 1,313), because a few past years cannot pin down the
spread of national swings. The test guards the direction on the reviewed panel only."""


def test_on_a_common_shock_the_amended_coverage_is_not_below_the_first():
    """A random-walk national level (fixed seed): moved ranges catch at least as many windows."""
    settings = load_settings()
    plan = plan_from(
        with_overrides(
            settings["scoring"],
            {**settings["fixture"]["scoring_overrides"], "models.trees.grid": [[30, 1, 0.1]]},
        )
    )
    panel = load_panel(settings, fixture=FIXTURE)
    rng = np.random.default_rng(SHOCK_SEED)
    n, y = panel.units.shape[:2]
    base = np.exp(rng.normal(np.log(4.0), 0.5, n))[:, None]
    noise, e = np.zeros((n, y)), rng.normal(0, 0.25, (n, y))
    for t in range(y):
        noise[:, t] = (0.6 * noise[:, t - 1] if t else 0.0) + e[:, t]
    level = np.cumsum(rng.normal(0, 0.12, y))  # the national level: a random walk
    lam = base * np.exp(level[None, :] - level.mean() + noise) * panel.residents[:, None] / 1e3
    units = np.zeros_like(panel.units)
    units[:, :, 0] = rng.poisson(lam)
    table = build_table(replace(panel, units=units, reported=units.sum(axis=2)), plan)
    every = np.ones(n, dtype=bool)
    hits = {m: [0, 0] for m in ("poisson", "trees")}
    for o in range(2010, 2020):
        fit = fit_at_origin(table, plan, o, every, every, holdout="out_of_time", spatial=False)
        actual = table.rate(o)
        for m in hits:
            mf = fit.models[m]
            hits[m][0] += int(((actual >= mf.p10) & (actual <= mf.p90)).sum())
            hits[m][1] += int(((actual >= mf.p10_first) & (actual <= mf.p90_first)).sum())
    for m, (amended, first) in hits.items():
        assert amended >= first, (m, amended, first)


def test_reply_lists_current_counties_and_counts_the_other_codes(reply):
    lo = reply["left_out"]
    assert lo["count"] == 3 and set(lo["fips"]) == {"42950", "48950", "06950"}
    assert lo["other_codes"]["count"] == 2 and lo["other_codes"]["text"]
    sp = next(h for h in reply["holdouts"] if h["id"] == "space_and_time")
    assert "only its outcomes are hidden" in sp["note"]
    rows = reply["scores"]["rows"]
    assert {"coverage_first", "width_first", "band_first"} <= set(rows)
    assert {"coverage_first", "width_first", "band_first"} <= set(reply["groups"])
    assert reply["folds"]["origin_step"] == 1 and reply["folds"]["origins"] == [2018, 2019]


def test_reply_says_when_every_second_origin_was_used(run, tmp_path):
    out, doc = run
    doc = {**doc, "study": {**doc["study"], "origin_step": 2}}
    res = tmp_path / "results.yaml"
    res.write_text(yaml.safe_dump(doc), encoding="utf-8")
    body = pl.build_payload(results=res, sidecar=out.sidecar, static_data=tmp_path)
    assert body["folds"]["origin_step"] == 2
    assert "every second start year" in body["scores"]["sentences"][0]


def pd_read(path):
    import pandas as pd

    return pd.read_csv(path, dtype={"fips": str})
