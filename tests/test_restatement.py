"""The restatement script (scripts/restatement.py): dry run, switches, stages and table on Testland.

Testland runs in about a second, so the whole old -> new path runs here for real: stage
copies with the old switches, the per-draw effects and the table. The real states run
only in the restatement itself (heavy).
"""

from __future__ import annotations

import importlib.util
import json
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
    report = R.reproduce_check(plan, R.load_register(), changed)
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
