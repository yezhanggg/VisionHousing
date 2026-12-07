"""Evidence classes (ledger.evidence_class) and where the export carries them.

- the rule file defines six classes, each with a label and a meaning, and every
  rule names a defined class and a known test;
- every ledger entry gets exactly one class in each of the ten shipped states,
  in the synthetic state and in the national ledger;
- the Challenge's benchmark entries are "set by the Challenge" everywhere;
- Pennsylvania's already-legal ADU share is local evidence, the Massachusetts
  and Vermont ones are law readings, and every other state keeps judgement;
- an Oregon-only law share is a law reading in Oregon and nowhere else;
- a borrowed range is local where it was measured and transferred elsewhere;
- a Testland run reply carries the labels and its headline triples equal the
  engine's own run at the same seed and draws (labels never move a number);
- a hidden result is "not measured";
- the rule code holds no state code and no number.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app
from visionhousing.engine.core import run
from visionhousing.ledger import load_ledger
from visionhousing.ledger.evidence_class import (
    check_rules,
    classify,
    classify_with_rule,
    label_run,
    load_facts,
)

ROOT = Path(__file__).resolve().parents[1]
API = "/api/v1"
SHIPPED = ("MA", "ME", "MI", "NC", "OH", "OR", "PA", "VT", "WA", "WY")
CLASSES = {
    "local_evidence",
    "official_law",
    "transferred",
    "judgement",
    "not_measured",
    "challenge_setting",
}
BENCHMARK_REFORMS = ["adu", "missing_middle", "tod", "parking", "fees"]


@pytest.fixture(scope="module")
def ledger():
    return load_ledger()


@pytest.fixture(scope="module")
def facts():
    return load_facts()


def test_rule_file_defines_six_labelled_classes(facts):
    assert set(facts.classes) == CLASSES
    for item in facts.classes.values():
        assert item["label"].strip() and item["meaning"].strip()
    assert check_rules(facts) == []
    assert facts.classes["challenge_setting"]["label"] == "Set by the Challenge"
    assert "not checked against past reforms" in facts.range_kinds["simulation_range"]["tag"]


@pytest.mark.parametrize("state", [*SHIPPED, "TL", None])
def test_every_entry_gets_exactly_one_class(ledger, facts, state):
    seen = {}
    for pid, entry in ledger.items():
        cls, rule = classify_with_rule(pid, entry, state, facts)
        assert cls in CLASSES - {"not_measured"}, (pid, cls)
        assert rule in {r["id"] for r in facts.rules}
        seen[pid] = cls
    assert len(seen) == len(ledger)


def test_benchmark_entries_are_set_by_the_challenge(ledger, facts):
    bench = [pid for pid, p in ledger.items() if p.kind == "benchmark"]
    assert len(bench) == 9
    for state in (*SHIPPED, "TL", None):
        assert {classify(pid, ledger[pid], state, facts) for pid in bench} == {"challenge_setting"}


def test_already_legal_share_by_state(ledger, facts):
    pid = "adu.already_legal_share"
    got = {s: classify(pid, ledger[pid], s, facts) for s in SHIPPED}
    assert got["PA"] == "local_evidence"
    assert got["MA"] == "official_law"
    assert got["VT"] == "official_law"
    assert {got[s] for s in SHIPPED if s not in ("PA", "MA", "VT")} == {"judgement"}


@pytest.mark.parametrize("pid", ["parking.or_state_law_delivered_share", "tod.or_cfa_land_share"])
def test_oregon_only_law_share(ledger, facts, pid):
    assert classify(pid, ledger[pid], "OR", facts) == "official_law"
    for state in (*SHIPPED, "TL", None):
        if state == "OR":
            continue
        assert classify(pid, ledger[pid], state, facts) != "official_law"
        assert pid not in facts.law_ids.get(state or "", frozenset())


def test_borrowed_range_is_local_where_measured(ledger, facts):
    pid = "adu.fit_range_position"
    assert classify(pid, ledger[pid], "PA", facts) == "local_evidence"
    assert classify(pid, ledger[pid], "OH", facts) == "transferred"
    # The synthetic state is never widened (engine.context.transfer_overrides).
    assert classify(pid, ledger[pid], "TL", facts) == "judgement"


@pytest.mark.parametrize(
    "pid", ["adu.conditions_exposure_share", "adu.ma_boston_share_of_suffolk_lots"]
)
def test_id_in_a_law_block_that_is_not_a_law_reading(ledger, facts, pid):
    assert classify(pid, ledger[pid], "MA", facts) == "judgement"


def test_non_ledger_tornado_input_has_a_class(ledger, facts):
    reply = {
        "state": "PA",
        "reform_results": {"fees": {"assumption_ids": []}},
        "explanation": {"drivers": {"fees": {"items": [
            {"rank": 1, "parameter": "fees.passthrough_k"},
            {"rank": 2, "parameter": "engine.baseline_cycle_position"},
        ]}}},
    }  # fmt: skip
    top = label_run(reply, ledger, facts)["evidence"]["reforms"]["fees"]["evidence_mix"][
        "top_inputs"
    ]
    assert [t["evidence_class"] for t in top] == ["judgement", "local_evidence"]


def test_hidden_result_is_not_measured(ledger, facts):
    reply = {
        "state": "WY",
        "baseline": {"formula": "a rule"},
        "reform_results": {
            "tod": {"shown": False, "assumption_ids": ["tod.or_cfa_land_share"], "added": {}},
            "adu": {"shown": True, "assumption_ids": ["adu.units_per_lot", "no.such_id"]},
        },
        "status_views": {"tod": {"shown": False}},
    }
    ev = label_run(reply, ledger, facts)["evidence"]
    assert ev["reforms"]["tod"]["evidence_mix"]["result_class"] == "not_measured"
    adu = ev["reforms"]["adu"]["evidence_mix"]
    assert adu["result_class"] is None
    assert adu["counts"]["challenge_setting"] == 1
    assert adu["unlisted_ids"] == ["no.such_id"]
    assert ev["baseline"]["range_kind"] == "back_tested_range"
    assert ev["baseline"]["range_words"] == "No back-test count for this state yet."
    assert ev["package"] is None
    assert ev["rules"] == "evidence_classes_2026_12"


def triple(rec):
    return [rec["p10"], rec["p50"], rec["p90"]]


def test_testland_run_reply_carries_labels_and_keeps_numbers(tmp_path, ledger, facts):
    client = AsgiClient(create_app(packs_dir=tmp_path))
    body = {"state": "TL", "reforms": BENCHMARK_REFORMS, "seed": 0, "draws": 2000}
    reply = client.post(f"{API}/run", body).json()
    ev = reply["evidence"]
    direct = run("TL", BENCHMARK_REFORMS, seed=0, draws=2000, use_cache=False).to_dict()
    assert triple(reply["baseline"]) == triple(direct["baseline"])
    assert triple(reply["package"]["combined"]) == triple(direct["package"]["combined"])
    for key in BENCHMARK_REFORMS:
        rr = reply["reform_results"][key]
        assert triple(rr["added"]) == triple(direct["reform_results"][key]["added"])
        assert ev["reforms"][key]["range_kind"] == "simulation_range"
        assert "not checked against past reforms" in ev["reforms"][key]["range_tag"]
        mix = ev["reforms"][key]["evidence_mix"]
        listed = [pid for pid in rr["assumption_ids"] if pid in ledger]
        assert sum(mix["counts"].values()) == len(listed)
        assert set(mix["counts"]) <= CLASSES
        assert len(mix["top_inputs"]) <= facts.top_inputs
        for item in mix["top_inputs"]:
            assert item["evidence_class"] in CLASSES
    assert ev["baseline"]["range_kind"] == "back_tested_range"
    assert ev["package"]["range_kind"] == "simulation_range"
    # The engine's own fields are untouched: no label inside a record.
    assert "range_kind" not in reply["baseline"]
    assert "evidence_mix" not in reply["reform_results"]["adu"]


def test_ledger_export_rows_carry_their_class(tmp_path):
    client = AsgiClient(create_app(packs_dir=tmp_path))
    for query in ("", "?state=TL"):
        rows = client.get(f"{API}/ledger{query}").json()["parameters"]
        assert rows
        for row in rows:
            assert row["evidence_class"] in CLASSES
            assert row["evidence_words"]["label"] and row["evidence_words"]["meaning"]
            assert row["evidence_rule"]


def test_rule_code_holds_no_state_code_and_no_number():
    text = (ROOT / "src" / "visionhousing" / "ledger" / "evidence_class.py").read_text("utf-8")
    assert not re.search(r"\d", text)
    for code in (*SHIPPED, "TL"):
        assert not re.search(rf"\b{code}\b", text), code
    assert "Pennsylvania" not in text and "Testland" not in text


def test_parking_limit_names_the_building_types():
    text = (ROOT / "assumptions" / "limits.yaml").read_text("utf-8")
    assert "An upper bound for the building types modeled (apartments and two- to four-unit" in text
    assert "One-unit townhouses are left out. Lenders' response is not measured." in text
