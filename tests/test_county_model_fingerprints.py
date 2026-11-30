"""The county model moves no run fingerprint, and its pre-registration is in place.

- Its code (``context/county_model/``) is outside the code fingerprint: changing a
  file there leaves ``code_hash`` unchanged, while changing an engine file moves it.
- Its settings, pre-registration and results files are in the ``context`` class,
  outside every run's assumptions fingerprint and the cache stamps.
- Its pre-registered block matches its recorded fingerprint, and every earlier
  pre-registration fingerprint (the baseline studies, the retro panel, the context
  Patterns pairs) still matches its block and is the same string as before.
"""

from __future__ import annotations

import shutil

import yaml

from visionhousing.context import patterns as pat
from visionhousing.context.county_model import prereg
from visionhousing.context.county_model.settings import PREREG_PATH, SETTINGS_PATH, load_settings
from visionhousing.engine import hashes as h
from visionhousing.validation.preregistration import block_of, fingerprint, load_registry

ROOT = h.ASSUMPTIONS_DIR.parent
REPO_PKG = h.PACKAGE_DIR

# The fingerprints recorded before the county model was added (wave of 2026-11-29).
EARLIER = {
    "assumptions/preregistration.yaml": None,  # every block checked against its own file
    "assumptions/context/preregistration.yaml": (
        "423b456c017425f2c56b4626f032a55a0838aef71d5a3795ed48d5a94f457444",
        "740326779e35e97c28137199c8f03b386a0f95f4a905385daf2c201dfc368da8",
    ),
}


def test_a_change_inside_the_county_model_never_moves_the_code_fingerprint(tmp_path):
    pkg = tmp_path / "visionhousing"
    shutil.copytree(REPO_PKG, pkg, ignore=shutil.ignore_patterns("__pycache__"))
    target = pkg / "context" / "county_model"
    target.mkdir(parents=True, exist_ok=True)
    (target / "__init__.py").write_text('"""Example."""\n', encoding="utf-8")
    h._code_hash.cache_clear()
    before = h.code_hash(pkg)
    (target / "study.py").write_text("X = 1  # changed\n", encoding="utf-8")
    (target / "new_part.py").write_text('"""New."""\n', encoding="utf-8")
    h._code_hash.cache_clear()
    assert h.code_hash(pkg) == before
    (pkg / "engine" / "core.py").write_text(
        (pkg / "engine" / "core.py").read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8"
    )
    h._code_hash.cache_clear()
    assert h.code_hash(pkg) != before
    h._code_hash.cache_clear()


def test_county_model_files_are_context_class_and_move_no_assumption_stamp(tmp_path):
    for rel in (
        "context/county_model.yaml",
        "context/county_model_prereg.yaml",
        "context/county_model_results.yaml",
    ):
        assert h.assumption_class(rel) == h.CONTEXT, rel
    folder = tmp_path / "assumptions"
    shutil.copytree(ROOT / "assumptions", folder)
    engine_before = h.engine_files_hash(folder)
    words_before = h.files_stamp((h.ENGINE, h.WORDS), folder)
    (folder / "context" / "county_model_results.yaml").write_text("x: 1\n", encoding="utf-8")
    (folder / "context" / "county_model.yaml").write_text(
        SETTINGS_PATH.read_text(encoding="utf-8") + "\n# edit\n", encoding="utf-8"
    )
    shutil.copy(PREREG_PATH, folder / "context" / "county_model_prereg.yaml")
    assert h.engine_files_hash(folder) == engine_before
    assert h.files_stamp((h.ENGINE, h.WORDS), folder) == words_before
    assert h.unclassified(folder) == []


def test_the_county_model_block_matches_its_recorded_fingerprint():
    res = prereg.check()
    assert res["verified"], res
    rec = prereg.load_record()
    entry = rec["blocks"][prereg.BLOCK]
    assert entry["key"] == "scoring" and entry["logged_before_first_fit"] is True
    assert rec["method"] == load_registry()["method"]


def test_a_changed_rule_is_refused_before_anything_runs():
    settings = load_settings()
    settings["scoring"]["models"]["poisson"]["penalty_grid"] = [1.0]
    res = prereg.check(settings)
    assert not res["verified"]
    try:
        prereg.require(settings)
    except prereg.PreregistrationMismatchError as err:
        assert "Refusing" in str(err)
    else:  # pragma: no cover
        raise AssertionError("a changed rule must be refused")


def test_every_earlier_preregistration_fingerprint_is_unchanged():
    reg = load_registry()
    for name, entry in reg["blocks"].items():
        data = yaml.safe_load((ROOT / entry["file"]).read_text(encoding="utf-8"))
        assert fingerprint(block_of(entry, data)) == entry["sha256"], name
    ctx = yaml.safe_load(
        (ROOT / "assumptions" / "context" / "preregistration.yaml").read_text(encoding="utf-8")
    )
    want_pairs, want_rule = EARLIER["assumptions/context/preregistration.yaml"]
    assert ctx["sha256"] == want_pairs and ctx["rule_sha256"] == want_rule
    assert pat.fingerprint(ctx) == want_pairs
    assert pat.rule_fingerprint(ctx) == want_rule


def test_the_dependence_count_agrees_with_the_registered_words():
    settings = load_settings()
    registered = settings["scoring"]["explain"]["dependence"]["features"]
    words = {"six": 6}
    assert words[registered.split("_")[0]] == settings["explain_settings"]["dependence_features"]


def test_the_first_fingerprint_is_kept_in_history_with_no_real_fit_under_it():
    rec = prereg.load_record()
    assert rec["version"] == 2 and rec["blocks"][prereg.BLOCK]["amendment"] == 1
    old = rec["history"][0]
    assert old["sha256"].startswith("c09564caf476")
    assert old["fits_on_real_data_under_it"] == "none"
    assert rec["blocks"][prereg.BLOCK]["sha256"] != old["sha256"]
