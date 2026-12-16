"""The restatement script (scripts/restatement.py): dry run, switches, stages and table on Testland.

Testland runs in about a second, so the whole old -> new path runs here for real: stage
copies with the old switches, the per-draw effects and the table. The real states run
only in the restatement itself (heavy).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DRAWS = 100


def _load():
    spec = importlib.util.spec_from_file_location(
        "restatement", ROOT / "scripts" / "restatement.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["restatement"] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _edition_from_run(summary: dict, folder: Path, state: str = "TL") -> None:
    """A saved static edition (runs/<key>.json) holding one stage run's records."""
    runs = folder / state / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    rows, hashes = summary["rows"], summary["hashes"]
    (runs / "baseline.json").write_text(
        json.dumps({"baseline": rows["baseline"]["value"], "hashes": hashes})
    )
    for key in R.BENCHMARKS:
        body = {"added": rows[key]["value"], "pct_change": rows[key]["pct"]}
        (runs / f"{key}.json").write_text(
            json.dumps({"reform_results": {key: body}, "hashes": hashes})
        )
    pkg = {"combined": rows["package"]["value"], "pct_change": rows["package"]["pct"]}
    (runs / "package.json").write_text(json.dumps({"package": pkg, "hashes": hashes}))


@pytest.fixture(scope="module")
def published(tmp_path_factory) -> Path:
    """Testland's "published" edition: the reproduce stage (every switch old)."""
    base = tmp_path_factory.mktemp("published")
    plan = R.Plan(step="old", work=base / "work", states=("TL",), draws=DRAWS)
    reg = R.load_register()
    R.build_tree(plan, reg, "reproduce", base / "packs")
    assert R.stage_run(plan, reg, "reproduce", "TL") == 0
    summary = json.loads(R.run_file(plan, "reproduce", "TL").read_text())
    _edition_from_run(summary, base / "static")
    return base / "static"


@pytest.fixture(scope="module")
def restated(published, tmp_path_factory) -> tuple[Path, int, int, int]:
    """Steps old, rebuild (Testland: no pack to rebuild) and table, run for real."""
    work = tmp_path_factory.mktemp("work")
    lock = work / "heavy.lock"
    common = ["--states", "TL", "--work", str(work), "--draws", str(DRAWS)]
    rc_old = R.main(["--step", "old", "--static", str(published), "--lock", str(lock), *common])
    rc_rebuild = R.main(["--step", "rebuild", "--lock", str(lock), *common])
    rc_table = R.main(
        [
            "--step",
            "table",
            "--static",
            str(work / "no-export"),
            "--docs-copy",
            str(work / "docs_copy.json"),
            *common,
        ]
    )
    return work, rc_old, rc_rebuild, rc_table


def test_register_lists_every_stage_cause_and_switches_sit_at_their_new_value():
    reg = R.load_register()
    assert [s["id"] for s in reg["stages"]] == list(R.OLD_PACK_STAGES + R.NEW_PACK_STAGES)
    assert R.switch_problems(reg, ROOT / "assumptions") == []
    assert reg["causes"]["headline_scope"]["switch"][0]["old"] == "all_work_types"


def test_register_is_a_words_file():
    from visionhousing.engine.hashes import ASSUMPTION_FILES, WORDS

    assert ASSUMPTION_FILES["restatement_causes.yaml"][0] == WORDS


def test_set_yaml_value_changes_one_scalar_and_keeps_every_other_byte():
    text = (
        '# top\nas_of: "2026-11-30"  # date\ntiming:\n  fees:\n    shapes_total: true\n'
        "  parking:\n    shapes_total: true\nq:\n  0.1: 0.4778\n"
    )
    out = R.set_yaml_value(text, ["timing", "fees", "shapes_total"], False)
    assert yaml.safe_load(out)["timing"] == {
        "fees": {"shapes_total": False},
        "parking": {"shapes_total": True},
    }
    assert out.replace("shapes_total: false", "shapes_total: true", 1) == text
    dated = R.set_yaml_value(text, ["as_of"], "2026-11-24")
    assert 'as_of: "2026-11-24"  # date' in dated
    assert yaml.safe_load(R.set_yaml_value(text, ["q", 0.1], 0.4877))["q"][0.1] == 0.4877
    with pytest.raises(KeyError):
        R.set_yaml_value(text, ["timing", "tod", "shapes_total"], False)


def test_stage_edits_set_later_causes_back_only():
    reg = R.load_register()
    files = {(e["file"], tuple(map(str, e["path"]))) for e in R.edits_for_stage(reg, "reproduce")}
    assert ("outcome.yaml", ("headline_scope", "adu")) in files
    assert ("backtest.yaml", ("range_scoring", "shape")) in files
    late = R.edits_for_stage(reg, "packs")
    assert [tuple(e["path"]) for e in late] == [("headline_scope", "adu")]
    assert R.edits_for_stage(reg, "scope") == []


def test_dry_run_lists_every_step_on_testland_and_writes_nothing(tmp_path, capsys, published):
    work = tmp_path / "work"
    for step in R.STEPS:
        args = ["--step", step, "--states", "TL", "--work", str(work), "--dry-run"]
        rc = R.main([*args, "--static", str(published)])
        assert rc == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "[todo] stage reproduce TL" in out and "[todo] stage scope TL" in out
    assert "make warm STATE=TL" in out and "make verify" in out
    assert "to come:" in out
    # Testland only: the rule table (real packs) is skipped, said plainly, never run.
    assert "[skip] rule-table: no real state in this run" in out
    assert "baseline-card --rule-table" not in out
    assert not work.exists()


def test_dry_run_names_a_missing_input(tmp_path, capsys):
    rc = R.main(
        ["--step", "old", "--states", "TL", "--work", str(tmp_path / "w"), "--dry-run",
         "--static", str(tmp_path / "nowhere")]
    )  # fmt: skip
    assert rc == R.EXIT_MISSING
    assert "MISSING published static run" in capsys.readouterr().out


def test_a_real_run_refuses_without_the_lock_and_never_removes_a_busy_one(tmp_path, published):
    common = ["--step", "old", "--states", "TL", "--work", str(tmp_path / "w")]
    assert R.main([*common, "--static", str(published)]) == R.EXIT_LOCK
    busy = tmp_path / "lock"
    busy.mkdir()
    (busy / "owner").write_text("someone else")
    assert R.main([*common, "--static", str(published), "--lock", str(busy)]) == R.EXIT_LOCK
    assert (busy / "owner").read_text() == "someone else"


def test_restatement_runs_end_to_end_on_testland(restated):
    work, rc_old, rc_rebuild, rc_table = restated
    assert (rc_old, rc_rebuild, rc_table) == (0, 0, 0)
    report = json.loads((work / "reproduce.json").read_text())
    assert report["unlisted"] == [] and all(r["equal"] for r in report["rows"])
    assert not (work / "heavy.lock").exists()
    # The stage copies changed only their own settings; the repository is untouched.
    reg = R.load_register()
    assert R.switch_problems(reg, ROOT / "assumptions") == []
    tree = yaml.safe_load((work / "trees/reproduce/assumptions/outcome.yaml").read_text())
    assert tree["headline_scope"]["adu"] == "all_work_types"
    assert tree["as_of"] == "2026-11-24" and tree["as_of_tests"] == "in_force"
    back = yaml.safe_load((work / "trees/reproduce/assumptions/backtest.yaml").read_text())
    assert back["range_scoring"]["shape"] == "scored"


def test_final_stage_equals_a_run_of_the_repository(restated):
    from visionhousing.engine.core import run

    work = restated[0]
    final = json.loads((work / "runs/scope/TL.json").read_text())
    live = run("TL", list(R.BENCHMARKS), seed=0, draws=DRAWS, use_cache=False)
    assert final["rows"]["adu"]["value"]["p50"] == pytest.approx(live.reforms["adu"].added.p50)
    assert final["rows"]["package"]["value"]["p50"] == pytest.approx(live.package.combined.p50)
    assert final["hashes"]["code"] == live.hashes.code


def test_table_names_each_cause_with_its_per_draw_effect(restated):
    work = restated[0]
    table = json.loads((work / "table/restatement_table.json").read_text())
    rows = {r["row"]: r for r in table["states"]["TL"]["rows"]}
    adu = rows["adu"]
    assert "ADU headline on the permit survey's scope" in adu["causes"]
    scope = next(e for e in adu["effects"] if e["stage"] == "scope")
    assert "seeded draws" in scope["effect"]["formula"]
    assert scope["effect"]["p50"] < 0
    assert rows["missing_middle"]["causes"] == [] and rows["missing_middle"]["effects"] == []
    assert adu["old_run_id"].startswith("TL/adu/") and adu["new_run_id"].endswith("/draws-100")
    for r in rows.values():  # unrounded record figures beside the printed ones
        for side in ("old", "new"):
            rec = r[f"{side}_value"]
            assert set(rec) == {"p10", "p50", "p90", "unit"}
            assert R.shown(rec) == r[side]
    assert adu["old_value"]["p50"] != adu["new_value"]["p50"]
    assert R.figures(None) is None and R.figures({"value": 3.0, "unit": "x"}) == {
        "value": 3.0,
        "unit": "x",
    }
    md = (work / "table/restatement_table.md").read_text()
    assert "## TL" in md and "ADU headline on the permit survey's scope" in md


def test_docs_copy_renders_the_same_table_and_labels_causes_without_a_switch(restated, tmp_path):
    import gen_docs_tables as g

    work = restated[0]
    copy = json.loads((work / "docs_copy.json").read_text())
    reg = R.load_register()
    assert (
        copy["states"] == json.loads((work / "table/restatement_table.json").read_text())["states"]
    )
    assert "headline_scope" in copy["causes"]
    root = tmp_path
    (root / "docs").mkdir()
    (root / "assumptions").mkdir()
    shutil.copy2(work / "docs_copy.json", root / g.RESTATEMENT_TABLE)
    shutil.copy2(R.REGISTER, root / "assumptions/restatement_causes.yaml")
    body = g.restatement_table(root)
    assert body.startswith("## Restatement") and "### TL" in body
    causes = g.restatement_causes(root)
    assert "**ADU headline on the permit survey's scope.**" in causes
    assert "Measured in this run" in causes
    free = {"causes": [c for c, v in reg["causes"].items() if v["switch"] == "none"][:1]}
    one = R.causes_markdown({"states": {}, **free}, reg)
    assert one == "- No cause moved a published number."  # only causes the table names
    assert g.restatement_table(tmp_path / "empty") == g.RESTATEMENT_PENDING


def test_reproduce_check_stops_on_an_unlisted_difference(restated, published, tmp_path):
    work = restated[0]
    changed = tmp_path / "static"
    shutil.copytree(published, changed)
    f = changed / "TL" / "runs" / "adu.json"
    body = json.loads(f.read_text())
    body["reform_results"]["adu"]["added"]["p50"] += 1.0
    f.write_text(json.dumps(body))
    plan = R.Plan(step="old", work=work, states=("TL",), draws=DRAWS)
    # Testland stands in for every state, so a cause without a switch that reaches the ADU row
    # anywhere (state_population_counts, NC and WA) would explain the change; this check is of
    # a change that no cause explains, so those causes are left out of its register.
    reg = R.load_register()
    unexplained = {
        **reg,
        "causes": {
            c: v
            for c, v in reg["causes"].items()
            if not (v["switch"] == "none" and "adu" in v["reaches"]["records"])
        },
    }
    report = R.reproduce_check(plan, unexplained, changed)
    assert [(u["row"], u["explained_by"]) for u in report["unlisted"]] == [("adu", [])]
    body["reform_results"]["adu"]["added"]["p50"] -= 1.0
    f.write_text(json.dumps(body))
    pkg = changed / "TL" / "runs" / "package.json"
    p = json.loads(pkg.read_text())
    p["package"]["combined"]["p50"] += 1.0
    pkg.write_text(json.dumps(p))
    report = R.reproduce_check(plan, R.load_register(), changed)
    assert report["unlisted"] == []
    row = next(r for r in report["rows"] if r["row"] == "package")
    assert "package_interactions" in row["explained_by"]


def test_size_report_counts_patterns_in_the_context_budget(tmp_path):
    (tmp_path / "PA").mkdir()
    (tmp_path / "PA" / "context.json").write_text("{}" * 10)
    (tmp_path / "PA" / "context_patterns.json").write_text("{}" * 10)
    rep = R.size_report(tmp_path)
    assert rep["context_files"] == 2 and rep["ok"]


def test_duplicate_copies_finds_synced_names(tmp_path):
    (tmp_path / "PA 3").mkdir()
    (tmp_path / "index 2.json").write_text("")
    (tmp_path / "ok.json").write_text("")
    assert R.duplicate_copies(tmp_path) == ["PA 3", "index 2.json"]


# ----------------------------------------------------------------- the committed table
# These read the repository copy (docs/restatement_2026-12.json) and the committed export
# (web/public/data), so they run offline on a clean checkout.

COPY = ROOT / "docs" / "restatement_2026-12.json"
EXPORT = ROOT / "web" / "public" / "data"


def _copy() -> dict:
    return json.loads(COPY.read_text(encoding="utf-8"))


def test_committed_table_names_the_old_editions_commit():
    table = _copy()
    assert table["published_commit"] == R.load_register()["published_commit"] == "744ec57"
    md = (ROOT / "docs" / "restatement_2026-12.md").read_text(encoding="utf-8")
    assert "744ec57" in md


def test_committed_budget_cell_old_is_the_first_editions_own():
    budget = {b["record"]: b for b in _copy()["states"]["PA"]["budget_grid"]}
    cost = budget["cost_per_added_comparable"]
    assert cost["old_value"]["p50"] < 10_000
    assert cost["old_value"]["p50"] != cost["new_value"]["p50"]
    assert budget["added"]["old_value"]["p50"] != budget["added"]["new_value"]["p50"]
    # A record the first edition did not have prints "not published".
    assert budget["program_added_comparable"]["old"] == "not published"


def test_committed_table_prints_no_python_object():
    import gen_docs_tables as g

    lines = [
        *g.restatement_table(ROOT).splitlines(),
        *g.restatement_causes(ROOT).splitlines(),
        *(ROOT / "docs" / "restatement_2026-12.md").read_text(encoding="utf-8").splitlines(),
    ]
    bad = [x for x in lines if "None" in x or "{'" in x]
    assert bad == []


def test_committed_ranking_row_carries_each_scopes_share():
    rows = _copy()["states"]["PA"]["ranking"]
    pair = next(r for r in rows if {r.get("higher"), r.get("lower")} == {"fees", "adu"})
    assert len(pair["new_shares"]) == 3
    assert all(isinstance(v, float) for v in pair["new_shares"].values())
    assert all(isinstance(t, str) and t for t in pair["new_by_scope"].values())


def test_committed_new_run_ids_are_the_exports_own():
    table = _copy()
    n = 0
    for st, body in table["states"].items():
        export = R.edition_rows(EXPORT, st)
        for r in body["rows"]:
            want = R.run_id(st, r["row"], export[r["row"]]["hashes"], 0, 2000)
            assert r["new_run_id"] == want, (st, r["row"])
            n += 1
    assert n == 28


def test_committed_new_values_are_the_exports_own():
    """The new column is the shipped record, even when a fix without a switch moved it.

    package_tod_middle moved the export after the stage runs were made (and, in Pennsylvania,
    pa_transit_feed_refused moved its transit rows); every such row names a cause without a
    switch that reaches it.
    """
    table = _copy()
    reg = R.load_register()
    free = {c: v for c, v in reg["causes"].items() if v["switch"] == "none"}
    n = 0
    for st, body in table["states"].items():
        export = R.edition_rows(EXPORT, st)
        for r in body["rows"]:
            got = export[r["row"]]["value"]
            for q in ("p10", "p50", "p90"):
                assert r["new_value"][q] == pytest.approx(float(got[q])), (st, r["row"], q)
            if r["export_matches"] is False:
                named = [c for c, v in free.items() if v["title"] in r["causes"]]
                assert named and all(R.reaches(free[c], st, r["row"]) for c in named), (
                    st,
                    r["row"],
                )
            n += 1
    assert n == 28


def test_committed_effects_under_half_a_home_are_not_listed():
    for body in _copy()["states"].values():
        for r in body["rows"]:
            for e in r["effects"]:
                size = max(abs(e["effect"][k]) for k in ("p10", "p50", "p90"))
                assert size >= R.load_register()["effect_floor"]
    md = (ROOT / "docs" / "restatement_2026-12.md").read_text(encoding="utf-8")
    assert "e-0" not in md


def test_committed_variant_rows_name_moving_causes_and_now_the_headline():
    table = _copy()
    rounding = R.load_register()["causes"]["range_text"]["title"]
    for st, body in table["states"].items():
        for v in body["variants"]:
            if v["id"] == "census_comparable":
                assert v["new"] == "now the headline", st
        wy = {(v["family"], v["id"]): v for v in body["variants"]} if st == "WY" else {}
        if wy:
            assert wy[("tod", "tod_network_half_mile")]["causes"] == [rounding]
    pa = {(v["family"], v["id"]): v for v in table["states"]["PA"]["variants"]}
    # A row names the causes measured on its benchmark, not every cause that can reach it.
    fin = pa[("adu", "adu_financing_easy")]["causes"]
    assert "ADU headline on the permit survey's scope" in fin
    assert "municipal ADU readings by tract (named variant)" not in fin


def test_committed_wy_transit_density_names_its_status_change():
    row = next(r for r in _copy()["states"]["WY"]["rows"] if r["row"] == "tod")
    assert row["status_change"] and row["status_change"]["old"] == "not measured"
    assert row["status_change"]["new"] == "measured"
    assert row["causes"] == ["newly paired transit schedules"]


def test_cause_words_carry_no_typed_estimate():
    from visionhousing.explain.numbers import numbers_in

    date = re.compile(r"\d{4}-\d{2}-\d{2}")
    for cid, c in R.load_register()["causes"].items():
        for key in ("title", "what", "documented"):
            text = date.sub("", str(c.get(key, "")))
            text = text.replace("Act 179", "")
            assert numbers_in(text) == [], (cid, key, numbers_in(text))


def test_a_row_tag_added_later_is_not_a_cause():
    """The fitted / team-judgement tag on an Alternatives row moves no number.

    A row equal to the old one apart from that tag lists no cause, as before the tag existed.
    """
    reg = R.load_register()
    old = {"id": "capacity_screen", "added": {"p50": 1.0, "mid": "1", "range": "0 to 2"}}
    new = {**old, "basis": "judgement", "basis_text": "team judgement"}
    assert R.variant_causes(reg, "PA", "missing_middle", "capacity_screen", old, new, {}) == (
        [],
        "",
    )
