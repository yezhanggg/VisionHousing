"""The Methods page's "How sure" card: every figure on it is read from a saved file.

- ``web/public/data/how-sure.json`` is what ``scripts/gen_how_sure.py`` writes today from the
  public methods note, the evidence register and the evidence rule file (not stale, not edited
  by hand);
- its register counts equal a fresh count of ``docs/evidence/register.csv``;
- the card's rows (web/js/lib/how-sure.js, run in Node) carry each state's own back-test
  counts from its ``validation.json`` (``reliability``), and the studies, register and range
  words from ``how-sure.json``; a state without a back-test count says so and shows no figure;
- no fit score (R²) is ever shown as a check of the ranges: the only mention is the note
  saying why none is shown.

Needs Node on the PATH (the web build needs it anyway); no browser.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
NODE_SCRIPT = ROOT / "tests" / "js" / "how_sure.mjs"
GEN = ROOT / "scripts" / "gen_how_sure.py"


def gen():
    spec = importlib.util.spec_from_file_location("gen_how_sure", GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def saved() -> dict:
    path = DATA / "how-sure.json"
    if not path.is_file():
        pytest.skip("no how-sure.json in web/public/data")
    return json.loads(path.read_text(encoding="utf-8"))


def rows(reliability, file) -> dict:
    node = shutil.which("node")
    assert node, "node not found: install Node 22.12+ and run make setup"
    done = subprocess.run(  # noqa: S603 (fixed command)
        [node, str(NODE_SCRIPT)],
        input=json.dumps({"reliability": reliability, "file": file}),
        capture_output=True, text=True, timeout=60, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def reliability_of(st: str) -> dict | None:
    path = DATA / st / "validation.json"
    if not path.is_file():
        pytest.skip(f"no validation.json for {st}")
    return json.loads(path.read_text(encoding="utf-8")).get("reliability")


def test_file_is_the_generators_output():
    assert gen().main(["--check", "--root", str(ROOT)]) == 0, "run python scripts/gen_how_sure.py"


def test_register_counts_are_a_fresh_count():
    reg = saved()["register"]
    with (ROOT / "docs" / "evidence" / "register.csv").open(encoding="utf-8", newline="") as fh:
        table = list(csv.DictReader(fh))
    assert reg["rows"] == len(table)
    assert reg["confirmed"] == sum(r["table"] == "confirmed" for r in table)
    assert reg["not_yet_confirmed"] == sum(r["table"] == "not yet confirmed" for r in table)
    assert reg["unavailable"] == sum(r["table"] == "unavailable" for r in table)
    assert all(r["checked_twice"] == "yes" for r in table if r["table"] == "confirmed")


def test_studies_are_the_notes_own_words():
    s = saved()["studies"]
    note = " ".join((ROOT / s["doc"]).read_text(encoding="utf-8").replace("**", "").split())
    assert f"n = {s['second']['county_cases']:,} county-origins" in note
    lo, hi = s["second"]["test_origins"]
    assert f"origins {lo}-{hi}" in note
    assert "No candidate passed." in note and "no challenger passed it" in note
    assert s["r2_words"] in note


def test_generator_stops_when_the_note_is_reworded(tmp_path):
    for rel in ("docs/methods", "docs/evidence", "assumptions"):
        (tmp_path / rel).mkdir(parents=True)
    mod = gen()
    for rel in (mod.REGISTER, mod.REGISTER_PAGE, mod.CLASSES):
        shutil.copy(ROOT / rel, tmp_path / rel)
    text = (
        (ROOT / mod.STUDY).read_text(encoding="utf-8").replace("No candidate passed", "Two passed")
    )
    (tmp_path / mod.STUDY).write_text(text, encoding="utf-8")
    with pytest.raises(mod.SourceChangedError):
        mod.build(tmp_path)


@pytest.mark.parametrize("st", ["PA", "VT", "MA", "WY"])
def test_back_test_row_is_the_states_own_count(st):
    rel = reliability_of(st)
    if not rel:
        pytest.skip(f"{st} has no back-test count in this export")
    out = rows(rel, saved())
    back = out["rows"][0]
    assert (
        back["id"] == "back-test"
        and back["tag"].lower() == saved()["range_kinds"]["back_tested_range"]["tag"].lower()
    )
    s, c = rel["state_range"], rel["county_ranges"]
    assert f"in {s['covered']} of {s['cases']} overlapping past windows" in back["lines"][0]
    pct = f"{round(c['coverage'] * 100)}%"
    assert f"in {c['covered']:,} of {c['cases']:,} ({pct})" in back["lines"][1]
    assert not back["none"]


def test_pennsylvania_reads_8_of_8_and_614_of_996():
    """The counts the plan quotes, as the saved files give them (not typed in the card)."""
    rel = reliability_of("PA")
    if not rel:
        pytest.skip("PA has no back-test count in this export")
    back = rows(rel, saved())["rows"][0]["lines"]
    assert back[0] == (
        "State ranges caught the real five-year total in 8 of 8 overlapping past windows,"
        " about two independent."
    )
    assert back[1].startswith("County ranges caught it in 614 of 996 (62%)")


def test_state_note_is_shown_as_its_own_line():
    """The engine's note (North Carolina) is a third line, word for word; none when absent."""
    rel = {"state_range": {"cases": 8, "covered": 1, "independent": 2},
           "county_ranges": {"cases": 1500, "covered": 757, "coverage": 0.5047, "independent": 3},
           "state_note": "Why this range missed so often: 7 of 8."}  # fmt: skip
    back = rows(rel, saved())["rows"][0]["lines"]
    assert len(back) == 3 and back[2] == rel["state_note"]
    assert len(rows({**rel, "state_note": None}, saved())["rows"][0]["lines"]) == 2


def test_a_state_without_a_count_shows_no_figure():
    back = rows(None, saved())["rows"][0]
    assert (
        back["lines"] == []
        and back["none"] == saved()["range_kinds"]["back_tested_range"]["no_count_words"]
    )


def test_studies_facts_and_reform_rows():
    f = saved()
    out = rows(None, f)
    by = {r["id"]: r for r in out["rows"]}
    assert list(by) == ["back-test", "studies", "facts", "reform"]
    st = " ".join(by["studies"]["lines"])
    sec = f["studies"]["second"]
    assert "Pennsylvania and Vermont study: no challenger passed its pass test." in st
    assert "no candidate passed; both separate rechecks reproduced every figure" in st
    assert (
        f"{sec['county_cases']:,} county cases from start years 2017 to 2019: one independent" in st
    )
    assert by["studies"]["tag"] == "Research only"
    reg = f["register"]
    assert by["facts"]["lines"][0].startswith(
        f"{reg['confirmed']} of {reg['rows']} facts confirmed by two independent reviewers"
    )
    assert by["reform"]["tag"].lower() == f["range_kinds"]["simulation_range"]["tag"]
    assert by["reform"]["lines"] == [f["range_kinds"]["simulation_range"]["words"]]


def test_no_fit_score_is_shown_as_calibration():
    out = rows(reliability_of("PA"), saved())
    text = " ".join(" ".join(r["lines"]) + " " + r["tag"] for r in out["rows"])
    assert not re.search(r"R²|R2\b|r-squared|calibrat", text, re.I), text
    assert out["note"].startswith("No fit score is shown here. R² says nothing about")


def test_card_source_types_no_figure():
    """The card's code holds no figure of its own: every digit comes from the files."""
    for rel in ("web/js/lib/how-sure.js", "web/js/ui/how-sure.js"):
        code = (ROOT / rel).read_text(encoding="utf-8")
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", code, flags=re.S)
        strings = re.findall(r'"[^"\n]*"|`[^`]*`', code)
        typed = [s for s in strings if re.search(r"\b(614|996|681|856|8,943|8943|2017|2019)\b", s)]
        assert typed == [], typed
