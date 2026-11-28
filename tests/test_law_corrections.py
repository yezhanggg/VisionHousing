"""The "This rule changed here" path (api/law_changes.py correction) on Testland.

A correction is a proposal, never applied.

Uses the hand-made municipal rules of ``tests/test_law_changes.py``. Checks: the draft row has
the rules file's fields and the status "proposed — not verified", so the law layer would not
count it; the what-if is the named sensitivity, its change is the percentiles of the per-draw
difference against the benchmark run (same seed and draws); a rule not yet in force on the
as-of date and a county under the coverage bar change nothing and say so; the benchmark run is
the same before and after; bad fields are refused by name; the interface answers on Testland.
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from tests.asgi_client import AsgiClient
from tests.test_law_changes import AS_OF, HOOKS, RULES, SETTINGS, TABLES, replace_law
from visionhousing.api import create_app
from visionhousing.api import law_changes as lc
from visionhousing.engine.context import load_context
from visionhousing.law.inforce import read_flags
from visionhousing.law.tables import COLUMNS

CORR = lc.load_corrections()
OAK = {
    "geoid": "9900300900",
    "citation": "Oak Township Zoning Ordinance § 402.3",
    "effective_date": "2026-03-01",
    "answer": "by_right",
    "quote": "One accessory dwelling unit is permitted by right on any lot.",
    "extras": {"adu_detached": "1", "adu_owner_occupancy": "0"},
}
TODAY = date(2026, 11, 27)


@pytest.fixture(scope="module")
def ctx():
    return replace_law(load_context("TL"), RULES)


@pytest.fixture(autouse=True)
def _outside(monkeypatch):
    from visionhousing.law import state as law_state

    monkeypatch.setattr(
        law_state, "load_provisions", lambda: {"state": "TL", "outside_mpc": ["9900100700"]}
    )


def _fake_run(base, alt):
    """A run_fn whose statewide draws are ``alt`` once the context's law changes Maple County."""

    def run_fn(c, key):
        law = c.local_law
        moved = law is not None and "99003" in law.adu_coefficients()
        draws = np.asarray(alt if moved else base, dtype=float)
        p10, p50, p90 = np.percentile(draws, [10, 50, 90])
        rec = SimpleNamespace(name="x", unit="units", p10=p10, p50=p50, p90=p90,
                              formula="fake", source_ids=("s",), assumption_ids=("a",))  # fmt: skip
        return SimpleNamespace(reforms={key: SimpleNamespace(added=rec, state_draws=draws)})

    return run_fn


BASE = np.array([0.0, 10.0, 20.0, 30.0, 100.0])
ALT = np.array([50.0, 10.0, 20.0, 30.0, 0.0])


def fix(ctx, body, run_fn=None, key="adu"):
    return lc.correction(
        ctx, key, TABLES, body, run_fn or _fake_run(BASE, ALT), settings=SETTINGS, hooks=HOOKS,
        as_of=AS_OF, today=TODAY,
    )  # fmt: skip


def test_draft_has_the_rules_file_fields_and_is_never_verified(ctx):
    out = fix(ctx, OAK)
    row = out["draft"]["row"]
    assert set(row) <= set(lc.DRAFT_FIELDS)
    assert set(row) - {"doc_id", "binding_conditions", "adopted_on", "in_force_by"} <= set(COLUMNS)
    assert row["status"] == "proposed — not verified" == out["draft"]["status"]
    assert row["adu_status"] == "by_right" and row["adu_detached"] is True
    assert row["adu_owner_occupancy"] is False
    assert row["section_cite"] == OAK["citation"] and row["evidence_quote"] == OAK["quote"]
    assert row["effective_date"] == "2026-03-01"
    assert row["evidence_offset"] is None and row["reviewed_on"] is None
    doc = yaml.safe_load(out["draft"]["yaml"])
    assert doc["rules"][0] == row and doc["proposal"]["benchmark_changed"] is False
    assert out["draft"]["yaml"].startswith("# Proposed correction")
    assert out["draft"]["file_name"] == "correction_TL_9900300900_adu.yaml"
    # Pasted in as it is, the law layer still counts it as unread.
    one = RULES[RULES["geoid"] == OAK["geoid"]].copy()
    for k, v in row.items():
        one[k] = "" if v is None else str(v)
    read, _ = read_flags(one, AS_OF, HOOKS)
    assert not read.any()


def test_what_if_is_the_per_draw_difference_and_names_the_sensitivity(ctx):
    w = fix(ctx, OAK)["what_if"]
    assert w["id"] == CORR["sensitivity"]["id"] == "planner_correction"
    assert w["ran"] is True and w["benchmark_changed"] is False
    diff = ALT - BASE
    assert w["change"]["p50"] == pytest.approx(np.percentile(diff, 50))
    assert w["change"]["p10"] == pytest.approx(np.percentile(diff, 10))
    assert w["change"]["p90"] == pytest.approx(np.percentile(diff, 90))
    assert "in the same draw" in w["change"]["formula"]
    assert w["share_above_zero"]["value"] == pytest.approx(np.mean(diff > 0))
    assert w["benchmark"]["p50"] == pytest.approx(np.percentile(BASE, 50))
    # Oak (8,000 of Maple's 10,000 residents) puts the county over the bar.
    assert w["county_coverage"]["before"]["value"] == pytest.approx(0.0)
    assert w["county_coverage"]["after"]["value"] == pytest.approx(0.8)
    assert w["engine_uses_county"] == {"before": False, "after": True}
    assert w["text"].startswith(CORR["sensitivity"]["label"]) and w["notes"] == []


def test_municipality_answer_before_and_after(ctx):
    p = fix(ctx, OAK)["proposed"]
    assert p["before"]["answer"] == "unresolved"
    assert p["after"]["answer"] == "already_allowed"
    assert p["fields"] == {
        "adu_status": "by_right",
        "adu_detached": "1",
        "adu_owner_occupancy": "0",
    }


def test_rule_not_yet_in_force_changes_nothing_and_says_so(ctx):
    w = fix(ctx, {**OAK, "effective_date": "2027-06-01"})["what_if"]
    assert w["in_force_on_as_of"] is False
    assert w["change"]["p10"] == w["change"]["p90"] == 0.0
    assert any("after the run's as-of date" in n for n in w["notes"])
    assert "do not change in any of the 5 draws" in w["text"]


def test_county_under_the_bar_says_so(ctx):
    # Sand township (1,000 of Harbor's 10,000) is not addressed today; Harbor already uses
    # its readings, so take Maple's small Elm borough instead: 2,000 of 10,000 residents.
    body = {**OAK, "geoid": "9900300800"}
    w = fix(ctx, body)["what_if"]
    assert w["engine_uses_county"] == {"before": False, "after": False}
    assert w["change"]["p50"] == 0.0
    assert any("below the coverage bar" in n for n in w["notes"])


def test_the_benchmark_context_is_unchanged(ctx):
    before = ctx.local_law.adu_coefficients()
    fix(ctx, OAK)
    assert ctx.local_law.adu_coefficients() == before
    assert (TABLES["muni_zoning_rules"] == RULES).all().all()


def test_real_engine_run_pairs_draws(ctx):
    """With the engine itself: same seed and draws, the change is the per-draw difference."""
    run_fn = lc.default_run_fn(0, 80)
    out = fix(ctx, OAK, run_fn)
    w = out["what_if"]
    assert w["draws"] == 80
    assert w["change"]["p10"] <= w["change"]["p50"] <= w["change"]["p90"]
    again = run_fn(ctx, "adu").reforms["adu"].added
    assert w["benchmark"]["p50"] == pytest.approx(float(again.p50))


def test_parking_number_and_choice_lists(ctx):
    out = fix(ctx, {**OAK, "answer": "0", "extras": {}}, key="parking")
    assert out["proposed"]["fields"] == {
        "parking_min_per_unit_sf": "0",
        "parking_min_per_unit_mf": "0",
    }
    assert out["draft"]["row"]["parking_min_per_unit_sf"] == 0
    form = lc.correction_form(ctx, "adu", TABLES, county="99003", settings=SETTINGS)
    assert [m["name"] for m in form["municipalities"]] == ["Elm borough", "Oak township"]
    assert form["answer"]["kind"] == "choice" and form["note"] is None
    assert lc.correction_form(ctx, "tod", TABLES, settings=SETTINGS)["note"]
    assert lc.correction_form(ctx, "missing_middle", TABLES, settings=SETTINGS)["note"]


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"citation": ""}, "citation"),
        ({"quote": "x" * 301}, "quote"),
        ({"effective_date": "March 2026"}, "effective_date"),
        ({"answer": "maybe"}, "answer"),
        ({"geoid": "4200000000"}, "geoid"),
        ({"extras": {"adu_detached": "perhaps"}}, "adu_detached"),
    ],
)
def test_bad_fields_are_refused_by_name(ctx, change, word):
    with pytest.raises(ValueError, match=word):
        fix(ctx, {**OAK, **change})


def test_no_table_writes_the_draft_without_a_run(ctx):
    calls = []
    out = lc.correction(
        ctx, "adu", {}, {**OAK, "geoid": "", "name": "Oak township", "county": "99003"},
        lambda c, k: calls.append(k), settings=SETTINGS, hooks=HOOKS, as_of=AS_OF, today=TODAY,
    )  # fmt: skip
    assert calls == [] and out["what_if"]["ran"] is False
    assert "no municipal law table" in out["what_if"]["notes"][0]
    assert out["draft"]["row"]["status"] == "proposed — not verified"
    assert "geoid" in out["draft"]["row"] and out["draft"]["row"]["geoid"] is None


def test_interface_on_testland(tmp_path, monkeypatch):
    monkeypatch.setenv("VISIONHOUSING_COMPARISONS_DIR", "none")
    client = AsgiClient(create_app(packs_dir=tmp_path))
    r = client.get("/api/v1/states/TL/law-changes/correction?r=adu&county=99001")
    assert r.status == 200
    form = r.json()["form"]
    assert form["answer"]["kind"] == "choice" and form["municipalities"] == []
    assert "no municipal law table" in form["note"]
    assert client.get("/api/v1/states/TL/law-changes/correction?r=adu&county=x").status == 400
    body = {**OAK, "geoid": "", "name": "Harbor city", "county": "99001"}
    r = client.post("/api/v1/states/TL/law-changes/correction?r=adu", body)
    assert r.status == 200
    c = r.json()["correction"]
    assert c["draft"]["status"] == "proposed — not verified" and c["what_if"]["ran"] is False
    bad = client.post("/api/v1/states/TL/law-changes/correction?r=adu", {**body, "quote": ""})
    assert bad.status == 400 and bad.json()["error"] == "invalid_correction"
