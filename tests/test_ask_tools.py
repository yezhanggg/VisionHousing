"""The Ask assistant's engine tools, on Testland, through the app's own addresses in memory.

Each tool is checked four ways: its result is a valid envelope within the size limit; its
facts are the very records the screen's address returns (same percentiles, same text); its
sources and run id are the run's own; and a bad or unknown input gives ``not_found`` with the
exact words the assistant must say. Law rows are read from the project's law files (no
engine run); no test reaches the network or a model.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from visionhousing.api import create_app
from visionhousing.api.answers import app_caller, run_id
from visionhousing.ask.settings import load_settings
from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import NOT_FOUND_TEXT, check_envelope, size
from visionhousing.ask.tools.registry import ToolContext, load_registry, load_tool_words
from visionhousing.explain.numbers import DISPLAY_SIG, show
from visionhousing.ledger.loader import ROOT

CTX = {
    "state": "TL",
    "reforms": ["adu"],
    "overrides": {},
    "preset": "central",
    "route": "state",
    "param": "",
    "county": "",
}
COUNTY = "99001"


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture(scope="module")
def call(app):
    return app_caller(app.fastapi if hasattr(app, "fastapi") else app)


@pytest.fixture(scope="module")
def registry():
    return load_registry()


@pytest.fixture(scope="module")
def settings():
    return load_settings()


def _tc(call, settings, **context):
    return ToolContext(call=call, api="/api/v1", context={**CTX, **context}, settings=settings)


def _ask(registry, call, settings, name, args=None, **context):
    """Run one tool as the loop does (state filled, result checked and trimmed)."""
    _, result = registry.run(name, dict(args or {}), _tc(call, settings, **context))
    return result


def _get(call, path, body=None):
    status, raw = call("POST" if body is not None else "GET", f"/api/v1{path}", body)
    assert status == 200, (path, status, raw[:200])
    return json.loads(raw)


def _fact(result, record_id):
    hits = [f for f in result["facts"] if f["record_id"] == record_id]
    assert hits, (record_id, [f["record_id"] for f in result["facts"]])
    return hits[0]


def _range_shown(shown):
    return c.word("range", p10=shown["p10"], p50=shown["p50"], p90=shown["p90"])


def _same_range(f, rec):
    assert (f["p10"], f["p50"], f["p90"]) == (rec["p10"], rec["p50"], rec["p90"])


TL_CALLS = [
    ("list_states_and_reforms", {}),
    ("get_reform_result", {"reform": "adu"}),
    ("get_reform_result", {"reform": "package"}),
    ("get_reform_result", {"reform": "baseline"}),
    ("get_reform_result", {"reform": "adu", "county": COUNTY}),
    ("get_baseline", {}),
    ("get_baseline", {"county": COUNTY}),
    ("compare_reforms", {"reforms": ["adu", "fees", "parking"]}),
    ("get_drivers", {"reform": "adu"}),
    ("get_drivers", {"reform": "adu", "record_id": "reform_results.adu.added"}),
    ("get_alternatives", {"reform": "adu"}),
    ("get_alternatives", {"reform": "adu", "row": "adu_takeup_ca_fit"}),
    ("get_lever_card", {"reform": "adu"}),
    ("get_adu_budget", {}),
    ("get_adu_budget", {"target": 500, "budget": 20000000}),
    ("get_limits", {"reform": "adu"}),
    ("get_confidence", {}),
    ("get_state_evidence", {"state": "PA", "policy_type": "adu"}),
    ("get_place_profile", {"place": "Harbor County"}),
    ("get_place_profile", {"place": COUNTY, "section": "people"}),
    ("get_place_context", {}),
    ("get_place_context", {"county": COUNTY}),
    ("get_takeup_fit", {}),
    ("get_assumption", {"id": "adu.loan_share"}),
    ("get_assumption", {"words": "loan"}),
    ("get_data_sources", {"words": "building permits"}),
    ("ping_context", {}),
]


# ------------------------------------------------------------------ registry and words


def test_every_tool_has_words_and_an_executor(registry):
    words = load_tool_words()
    assert set(registry.missing) <= {"search_docs"}  # the document search ships its own executor
    for name in words:
        if name != "search_docs":
            assert name in registry.tools, name
    assert len(registry.tools) >= 19
    assert registry.names()[-1] == "ping_context"
    assert registry.names()[0] == "list_states_and_reforms"


def test_every_word_a_tool_uses_is_in_the_file():
    import re

    used = set()
    folder = Path(c.__file__).parent
    for path in folder.glob("*.py"):
        used |= set(re.findall(r'word\(\s*"([a-z0-9_]+)"', path.read_text(encoding="utf-8")))
    missing = sorted(used - set(c.words()))
    assert not missing, missing
    assert c.limit("budget_rows") >= 1 and c.limit("title_chars") >= 40


def test_no_tool_module_does_arithmetic_on_percentiles():
    """Tools copy records: no ``p50 -``, ``+ p10`` and the like in any tool module."""
    import re

    pattern = re.compile(
        r"\[\s*[\"']p(10|50|90)[\"']\s*\]\s*[-+*/]|[-+*/]\s*\w+\[\s*[\"']p(10|50|90)"
    )
    for path in Path(c.__file__).parent.glob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name


# ------------------------------------------------------------------ every tool: the envelope


@pytest.mark.parametrize(
    ("name", "args"), TL_CALLS, ids=[f"{n}-{i}" for i, (n, _) in enumerate(TL_CALLS)]
)
def test_each_tool_gives_a_valid_envelope_within_the_size_limit(
    registry, call, settings, name, args
):
    result = _ask(registry, call, settings, name, args)
    # a malformed result would have come back "unavailable" from the registry
    assert result["status"] == "ok", (name, result["notes"])
    assert check_envelope(result) == []
    assert size(result) <= settings.max_result_chars
    assert result["facts"], name
    for f in result["facts"]:
        assert f["label"]
        if f["p50"] is not None:  # a range always carries its shown text
            assert isinstance(f["shown"], str) and " to " in f["shown"]
    for s in result["sources"]:
        assert s["id"] and s["title"] and len(s["title"]) <= c.limit("title_chars")
    if result["run"] is not None:
        assert result["run"]["run_id"].startswith("TL/") or name == "get_state_evidence"
        assert result["run"]["seed"] == 0 and result["run"]["draws"] == 2000


# ------------------------------------------------------------------ facts equal the screen


def test_reform_result_is_the_run_the_screen_reads(registry, call, settings):
    result = _ask(registry, call, settings, "get_reform_result", {"reform": "adu"})
    run = _get(call, "/run", {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0})
    numbers = run["explanation"]["numbers"]
    for rid in ("reform_results.adu.added", "reform_results.adu.pct_change", "baseline"):
        f, rec = _fact(result, rid), numbers[rid]
        _same_range(f, rec)
        assert f["shown"] == _range_shown(rec["shown"])
    added = _fact(result, "reform_results.adu.added")
    rec = numbers["reform_results.adu.added"]
    assert added["formula"] == rec["formula"]
    assert added["assumption_ids"] == [a["id"] for a in rec["assumptions"]]
    assert added["source_ids"] == rec["source_ids"]
    head = _fact(result, "explanation.headline.sentence")
    assert head["value"] == run["explanation"]["headline"]["sentence"]["text"]
    assert result["run"]["run_id"] == run_id(run, "adu")
    table = run["explanation"]["sources"]
    for s in result["sources"]:
        assert s["id"] in rec["source_ids"] and s["url"] == (table[s["id"]]["url"] or None)
    assert any("P10 to P90" in h for h in result["how_to_answer"])


def test_a_reform_not_measured_statewide_is_said_so(registry, call, settings):
    """The run's "not measured" mark reaches the assistant as a rule, with the run's own words.

    (The Ask box has no rule-based answer of its own any more; this is the assistant's side of
    what the screens show for such a reform.)
    """
    mark = {"label": "Not measured", "reason": "no_stops", "text": "No major transit stop here."}
    seen = {}

    def marked(method, path, body):
        status, raw = call(method, path, body)
        if path == "/api/v1/run" and status == 200:
            run = json.loads(raw)
            rr = run["reform_results"]["tod"]
            rr["not_measured"] = mark
            seen["title"] = rr.get("title") or "tod"
            raw = json.dumps(run).encode("utf-8")
        return status, raw

    tc = ToolContext(
        call=marked, api="/api/v1", context={**CTX, "reforms": ["tod"]}, settings=settings
    )
    _, result = registry.run("get_reform_result", {"reform": "tod"}, tc)
    assert result["status"] == "ok" and check_envelope(result) == []
    rule = c.word("not_measured", title=seen["title"], text=mark["text"])
    assert rule in result["how_to_answer"]
    assert "Do not give it as a statewide number." in rule


def test_package_and_baseline_keys(registry, call, settings):
    pkg = _ask(registry, call, settings, "get_reform_result", {"reform": "package"})
    run = _get(
        call, "/run", {"state": "TL", "reforms": list(c.BENCHMARKS), "overrides": {}, "seed": 0}
    )
    _same_range(_fact(pkg, "package.combined"), run["explanation"]["numbers"]["package.combined"])
    assert pkg["run"]["run_id"] == run_id(run, "package")
    base = _ask(registry, call, settings, "get_reform_result", {"reform": "baseline"})
    assert base["run"]["run_id"].startswith("TL/baseline/")
    assert any("baseline under current law" in h for h in base["how_to_answer"])


def test_county_result_is_the_county_address(registry, call, settings):
    result = _ask(
        registry, call, settings, "get_reform_result", {"reform": "adu", "county": COUNTY}
    )
    body = _get(call, f"/states/TL/counties/{COUNTY}?v=1&s=TL&r=adu")
    f = _fact(result, f"counties.{COUNTY}.reforms.adu.added")
    rec = body["reforms"]["adu"]["added"]
    _same_range(f, rec)
    assert f["shown"] == _range_shown(
        {q: show(rec[q], rec["unit"], DISPLAY_SIG) for q in ("p10", "p50", "p90")}
    )
    _same_range(_fact(result, f"counties.{COUNTY}.baseline"), body["baseline"])


def test_a_county_may_be_named(registry, call, settings):
    by_code = _ask(registry, call, settings, "get_baseline", {"county": COUNTY})
    by_name = _ask(registry, call, settings, "get_baseline", {"county": "Harbor County"})
    short = _ask(
        registry, call, settings, "get_reform_result", {"reform": "adu", "county": "harbor"}
    )
    assert by_name["facts"] == by_code["facts"]
    assert _fact(short, f"counties.{COUNTY}.reforms.adu.added")
    many = _ask(registry, call, settings, "get_baseline", {"county": "County"})
    assert many["status"] == "not_found" and "Ask which one" in many["notes"][0]


def test_screen_overrides_and_preset_reach_the_run(registry, call, settings):
    result = _ask(
        registry,
        call,
        settings,
        "get_reform_result",
        {"reform": "adu"},
        overrides={"adu.loan_share": "h"},
        preset="high",
    )
    assert result["run"]["run_id"].startswith("TL/custom/")
    run = _get(
        call,
        "/run",
        {
            "state": "TL",
            "reforms": ["adu"],
            "seed": 0,
            "preset": "high",
            "overrides": {"adu.loan_share": "h"},
        },
    )
    _same_range(
        _fact(result, "reform_results.adu.added"),
        run["explanation"]["numbers"]["reform_results.adu.added"],
    )
    assert any("adu.loan_share" in n for n in result["notes"])


def test_baseline_tool_copies_summary_permits_and_validation(registry, call, settings):
    result = _ask(registry, call, settings, "get_baseline", {"county": COUNTY})
    summary = _get(call, "/states/TL/summary")
    _same_range(_fact(result, "baseline"), summary["baseline"])
    county = next(x for x in summary["counties"] if x["fips"] == COUNTY)
    _same_range(_fact(result, f"baseline_counties.{COUNTY}"), county["baseline"])
    years = _get(call, "/states/TL/permit-years")
    last = years["state_past"][-1]
    assert _fact(result, f"permit_years.state_past.{last['year']}")["value"] == last["shown"]
    view = _get(call, "/validation?state=TL")["contest_view"]
    assert _fact(result, "validation.contest_view.used")["value"] == view["used_name"]
    assert any("made-up test state" in h for h in result["how_to_answer"])
    assert any("not homes finished" in h for h in result["how_to_answer"])


def test_compare_copies_each_column_and_the_paired_shares(registry, call, settings):
    keys = ["adu", "fees", "parking"]
    result = _ask(registry, call, settings, "compare_reforms", {"reforms": keys})
    col = _get(call, "/compare", {"state": "TL", "reforms": keys, "overrides": {}, "seed": 0})[
        "columns"
    ][0]
    for k in keys:
        _same_range(_fact(result, f"compare.{k}.added"), col["reform_results"][k]["added"])
    pairs = _get(call, "/states/TL/comparisons?part=ranking")["ranking"]["pairs"]
    texts = {f["value"] for f in result["facts"] if f["record_id"].startswith("comparisons.")}
    want = {p["text"] for p in pairs if p["higher"] in keys and p["lower"] in keys}
    assert texts == want and want


def test_drivers_are_the_screen_sentences(registry, call, settings):
    result = _ask(registry, call, settings, "get_drivers", {"reform": "adu"})
    run = _get(
        call,
        "/run",
        {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0, "drivers": True},
    )
    items = run["explanation"]["drivers"]["adu"]["items"]
    got = [f for f in result["facts"] if f["record_id"].startswith("drivers.")]
    assert [f["value"] for f in got] == [i["text"]["text"] for i in items][: len(got)]
    assert got[0]["assumption_ids"] == [items[0]["parameter"]]
    assert any("not likely ranges" in h for h in result["how_to_answer"])


def test_drivers_fall_back_to_the_switch_when_the_run_is_busy(registry, call, settings):
    def busy_run(method, path, body):
        if path.startswith("/api/v1/run"):
            return 503, b'{"error":"busy","message":"The queue is full."}'
        return call(method, path, body)

    tc = ToolContext(call=busy_run, api="/api/v1", context=CTX, settings=settings)
    _, result = registry.run("get_drivers", {"reform": "adu"}, tc)
    switch = _get(call, "/switch/TL?r=adu")["reforms"]["adu"]["drivers"]
    got = [f for f in result["facts"] if f["record_id"].startswith("switch.")]
    assert len(got) == len(switch) and got[0]["assumption_ids"] == [switch[0]["parameter"]]
    assert any("still working" in n for n in result["notes"])


def test_trace_steps_are_the_trace_address(registry, call, settings):
    result = _ask(
        registry,
        call,
        settings,
        "get_drivers",
        {"reform": "adu", "record_id": "reform_results.adu.added"},
    )
    trace = _get(call, "/trace/TL?r=adu&id=reform_results.adu.added")
    first = trace["steps"][0]
    f = (
        _fact(result, first["record_id"])
        if any(x["record_id"] == first["record_id"] for x in result["facts"])
        else None
    )
    if f is not None:  # the trim may drop late rows; the first step is early
        _same_range(f, first)
        assert f["formula"] == first["formula"]


def test_alternatives_rows_and_the_fitted_tag(registry, call, settings):
    result = _ask(registry, call, settings, "get_alternatives", {"reform": "adu"})
    body = _get(call, "/states/TL/alternatives?r=adu")
    head = _fact(result, body["headline"]["ref"])
    _same_range(head, body["headline"])
    assert result["facts"][0] is not None and result["facts"][0]["record_id"] == head["record_id"]
    row = body["rows"][0]
    f = _fact(result, f"alternatives.{row['id']}.added")
    _same_range(f, row["added"])
    assert row["diff"]["range"] in f["shown"] and row["above"]["text"] in f["shown"]
    if row.get("basis") == "fitted":
        assert any(row["basis_text"] in n for n in result["notes"])
        assert any("upper reference" in h for h in result["how_to_answer"])
    one = _ask(registry, call, settings, "get_alternatives", {"reform": "adu", "row": row["id"]})
    _same_range(_fact(one, f"alternatives.{row['id']}.diff"), row["diff"])


def test_lever_card_effects_are_the_card(registry, call, settings):
    result = _ask(registry, call, settings, "get_lever_card", {"reform": "adu"})
    card = _get(call, "/lever/TL?r=adu")
    e = card["effects"][0]
    f = _fact(result, f"lever.effects.{e['variant']}")
    _same_range(f, e["effect"])
    assert f["shown"] == _range_shown(e["effect"]["shown"])
    assert _fact(result, card["binding"]["id"])["value"] == card["binding"]["name"]


def test_budget_grid_reads_tested_cells_only(registry, call, settings):
    none = _ask(registry, call, settings, "get_adu_budget", {})
    grid = _get(call, "/states/TL/adu-budget-grid")
    ref = grid["view"]["reference"]["benchmark_linear"]
    f = _fact(none, "adu_budget_grid.reference.benchmark_linear")
    _same_range(f, ref)
    assert f["shown"] == _range_shown(ref["shown"])
    assert any("Tested targets" in n for n in none["notes"])
    hit = _ask(registry, call, settings, "get_adu_budget", {"target": 500, "budget": 20000000})
    body = _get(call, "/states/TL/adu-budget-grid?target=500&budget=20000000")
    cells = {x["key"]: x for x in body["view"]["cells"]}
    shares = [f for f in hit["facts"] if f["record_id"].endswith(".targets.500")]
    assert shares
    for f in shares:
        key = f["record_id"].split(".")[1]
        assert f["value"] == cells[key]["targets"]["500"]["text"]
    off = _ask(registry, call, settings, "get_adu_budget", {"target": 50})
    assert any("tested" in n.lower() for n in off["notes"])
    assert not any(f["record_id"].endswith(".targets.50") for f in off["facts"])


def test_limits_and_grades_are_the_explanation(registry, call, settings):
    result = _ask(registry, call, settings, "get_limits", {"reform": "adu"})
    run = _get(call, "/run", {"state": "TL", "reforms": ["adu"], "overrides": {}, "seed": 0})
    own = run["explanation"]["limits"]["reforms"]["adu"]["items"]
    assert result["facts"][0]["value"] == own[0]["text"]
    grades = _get(call, "/grades/TL?r=adu")["grades"]
    assert _fact(result, "grades.adu.grade")["value"] == grades["adu"]["grade"]


def test_confidence_keeps_two_signals(registry, call, settings):
    result = _ask(registry, call, settings, "get_confidence", {})
    body = _get(call, "/confidence/TL")
    f = _fact(result, "confidence.baseline_performance.grade")
    assert f["value"] == body["baseline_performance"]["grade"]
    assert f["shown"] == body["baseline_performance"]["sentence"]
    adu = _fact(result, "confidence.reform_evidence.adu")
    assert adu["value"] == body["reform_evidence"]["by_reform_type"]["adu"]["grade"]
    assert any("never merge" in h.lower() for h in result["how_to_answer"])


def test_takeup_fit_puts_the_benchmark_first(registry, call, settings):
    result = _ask(registry, call, settings, "get_takeup_fit", {})
    alt = _get(call, "/states/TL/alternatives?r=adu")
    assert result["facts"][0]["record_id"] == alt["headline"]["ref"]
    card = _get(call, "/validation?state=TL")["takeup_fit"]
    assert _fact(result, "validation.takeup_fit.adu.result")["value"] == card["rows"][0]["result"]
    assert any("upper reference" in h for h in result["how_to_answer"])


def test_place_profile_and_the_same_name_rule(registry, call, settings):
    result = _ask(registry, call, settings, "get_place_profile", {"place": "Harbor County"})
    prof = _get(call, f"/profile/TL/{COUNTY}")
    first = prof["sections"][0]
    assert _fact(result, f"profile.{COUNTY}.{first['key']}")["value"] == first["summary"]
    one = _ask(
        registry, call, settings, "get_place_profile", {"place": COUNTY, "section": first["key"]}
    )
    fact0 = first["facts"][0]
    f = _fact(one, f"profile.{COUNTY}.{fact0['id']}")
    assert f["value"] == fact0["text"] and f["source_ids"] == [fact0["source"]]
    many = _ask(registry, call, settings, "get_place_profile", {"place": "County"})
    assert len(many["facts"]) > 1 and any("ask which" in h.lower() for h in many["how_to_answer"])


def test_place_context_is_the_context_layer(registry, call, settings):
    result = _ask(registry, call, settings, "get_place_context", {"county": COUNTY})
    body = _get(call, "/states/TL/context")
    ind = body["indicators"][0]["id"]
    col = body["values"]["county"][ind]
    at = col["geoid"].index(COUNTY)
    f = _fact(result, f"context.county.{COUNTY}.{ind}")
    assert f["value"] == col["text"][at]
    assert any("never part of the estimate" in h.lower() for h in result["how_to_answer"])


def test_assumption_entry_is_the_ledger(registry, call, settings):
    result = _ask(registry, call, settings, "get_assumption", {"id": "adu.loan_share"})
    entry = next(
        p
        for p in _get(call, "/ledger?state=TL&q=adu.loan_share")["parameters"]
        if p["id"] == "adu.loan_share"
    )
    f = _fact(result, "ledger.adu.loan_share")
    assert f["value"] == entry["central"] and f["assumption_ids"] == ["adu.loan_share"]
    assert show(entry["low"], entry["unit"], DISPLAY_SIG) in f["shown"]


def test_data_sources_and_reproduce(registry, call, settings):
    result = _ask(
        registry,
        call,
        settings,
        "get_data_sources",
        {
            "words": "building permits survey county",
            "record_id": "reform_results.adu.added",
            "run": "adu",
        },
    )
    assert "bps_county_annual" in {s["id"] for s in result["sources"]}
    rep = _get(call, "/reproduce?id=TL:adu:reform_results.adu.added")
    assert any(f["value"] == rep["command"] for f in result["facts"])
    card = _get(call, "/report-card?state=TL")
    k, v = next(iter(card["counts"].items()))
    assert _fact(result, f"report_card.TL.counts.{k}")["value"] == v


def test_catalogue_names_every_state_and_scenario(registry, call, settings):
    result = _ask(registry, call, settings, "list_states_and_reforms", {})
    states = _fact(result, "states")["value"]
    for row in _get(call, "/states")["states"]:
        assert row["code"] in states
        if row["thin"]:
            assert f"{row['code']} {row['name']} (thin data" in states
    text = " ".join(f["value"] for f in result["facts"] if f["record_id"].startswith("scenarios"))
    for s in _get(call, "/scenarios")["scenarios"]:
        assert f"{s['id']}: " in text


# ------------------------------------------------------------------ law and evidence (law files)


def test_a_bill_is_reported_as_a_bill(registry, call, settings):
    result = _ask(registry, call, settings, "get_law_status", {"state": "PA", "reform": "HB 2186"})
    rows = _get(call, "/implementation/PA?r=adu")["rows"]
    row = next(r for r in rows if r["provision_id"] == "pa_hb2186")
    f = _fact(result, "implementation.pa_hb2186")
    assert "bill" in f["label"] and "not law" in f["label"] and f["value"] == row["line"]
    rec = row["legal"]["record"]
    assert _fact(result, "implementation.pa_hb2186.status")["value"] == rec["status"]
    assert _fact(result, "implementation.pa_hb2186.start")["value"] == rec["start"]
    src = next(s for s in result["sources"] if s["id"] == "pa_hb2186")
    assert src["url"] == rec["sources"][0] and src["date"] == rec["verified_on"]
    assert any("not legal advice" in h for h in result["how_to_answer"])
    same = _ask(registry, call, settings, "get_law_status", {"state": "PA", "reform": "pa_hb2186"})
    assert _fact(same, "implementation.pa_hb2186")["value"] == row["line"]


def test_a_session_law_keeps_its_dates(registry, call, settings):
    result = _ask(registry, call, settings, "get_law_status", {"state": "NC", "reform": "adu"})
    rows = _get(call, "/implementation/NC?r=adu")["rows"]
    assert rows
    for row in rows:
        pid = row["provision_id"]
        f = _fact(result, f"implementation.{pid}")
        assert "law or local rule" in f["label"] or "bill" in f["label"]
        for i, old in enumerate(row["history"]):
            if old.get("start"):
                assert (
                    _fact(result, f"implementation.{pid}.history.{i}.start")["value"]
                    == old["start"]
                )


def test_state_evidence_records(registry, call, settings):
    result = _ask(
        registry, call, settings, "get_state_evidence", {"state": "PA", "policy_type": "adu"}
    )
    body = _get(call, "/evidence/states?state=PA")
    types, row = body["matrix"]["types"], body["matrix"]["rows"]["PA"]
    mark = row[types.index("adu")]
    assert _fact(result, "evidence.matrix.PA.adu")["value"] == body["matrix"]["key"][mark]
    rec = next(r for r in body["records"] if "adu" in r["policy_types"])
    assert _fact(result, f"evidence.{rec['id']}")["value"] == rec["implementation_status"]


# ------------------------------------------------------------------ the county model


def test_county_model_not_built_or_not_in_it_says_so(registry, call, settings):
    result = _ask(registry, call, settings, "get_county_model", {})
    assert result["status"] == "not_found" and result["say_exactly"] == NOT_FOUND_TEXT
    assert any("never the estimate" in h for h in result["how_to_answer"])


def test_county_model_copies_the_payload(registry, call, settings, monkeypatch):
    path = ROOT / "web" / "public" / "data" / "US" / "county_model.json"
    payload = {
        k: v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if k != "static"
    }
    from visionhousing.context.county_model import payload as cm

    monkeypatch.setattr(cm, "live_payload", lambda root=None: payload)
    monkeypatch.setattr(cm, "county_detail", lambda fips, root=None: {"fips": fips})
    result = _ask(registry, call, settings, "get_county_model", {"state": "PA"})
    i = payload["states"]["code"].index("PA")
    f = _fact(result, "county_model.states.PA")
    assert (f["p10"], f["p50"], f["p90"]) == tuple(
        payload["states"][q][i] for q in ("p10", "p50", "p90")
    )
    beside = next(b for b in payload["beside"] if b["state"] == "PA")
    _same_range(_fact(result, "county_model.beside.PA.shipped"), beside["shipped"])
    assert any("never the estimate" in h for h in result["how_to_answer"])
    fips = payload["counties"]["fips"][0]
    one = _ask(registry, call, settings, "get_county_model", {"state": "PA", "county": fips})
    _same_range(
        _fact(one, f"county_model.counties.{fips}"),
        {q: payload["counties"][q][0] for q in ("p10", "p50", "p90")},
    )
    # the tool writes what the payload and the engine say, never its own unit or rounding
    from visionhousing.context.county_model.settings import load_settings as cm_settings
    from visionhousing.engine.outcome import load_rules

    digits = int(cm_settings()["payload"]["rate_decimals"])
    assert f["unit"] == load_rules()["measure"]["unit"]
    rate = _fact(result, "county_model.states.PA.rate")
    assert rate["unit"] == payload["unit"] and payload["target_label"] in rate["label"]
    assert rate["shown"] == c.range_text(
        {q: f"{payload['states'][f'rate_{q}'][i]:,.{digits}f}" for q in ("p10", "p50", "p90")}
    )
    assert rate["period"] == f["period"] and f["period"]
    cf = _fact(one, f"county_model.counties.{fips}")
    assert cf["unit"] == payload["unit"] and payload["target_label"] in cf["label"]
    assert cf["shown"] == c.range_text(
        {q: f"{payload['counties'][q][0]:,.{digits}f}" for q in ("p10", "p50", "p90")}
    )


def test_every_range_fact_carries_the_engine_period(registry, call, settings):
    from visionhousing.engine.core import SPAN

    calls = [
        ("get_baseline", {"county": COUNTY}),
        ("compare_reforms", {"reforms": ["adu", "fees"]}),
        ("get_reform_result", {"reform": "adu", "county": COUNTY}),
        ("get_reform_result", {"reform": "adu"}),
    ]
    for name, args in calls:
        result = _ask(registry, call, settings, name, args)
        ranged = [f for f in result["facts"] if f.get("p10") is not None]
        assert ranged, name
        for f in ranged:
            assert f["period"] and f["period"].replace("\u2013", "-") == SPAN, (name, f)
    listing = _ask(registry, call, settings, "list_states_and_reforms", {})
    assert _fact(listing, "period")["value"] == SPAN


def test_no_typed_years_in_the_prompt_or_tool_descriptions():
    import re

    import yaml

    folder = ROOT / "assumptions" / "ask"
    tools = yaml.safe_load((folder / "tools.yaml").read_text(encoding="utf-8"))["tools"]
    text = json.dumps([t.get("description") for t in tools.values()]) + json.dumps(
        [t.get("input_schema") for t in tools.values()]
    )
    text += yaml.safe_load((folder / "prompt.yaml").read_text(encoding="utf-8"))["system"]
    assert not re.search(r"\b20\d\d\s*[-\u2013]\s*20\d\d\b", text)


# ------------------------------------------------------------------ not found and busy


NOT_FOUND = [
    ("get_reform_result", {"reform": "no_such_reform"}),
    ("get_reform_result", {"reform": "adu", "county": "12"}),
    ("get_reform_result", {"reform": "adu", "state": "ZZ"}),
    ("get_reform_result", {"reform": "adu", "state": "P!"}),
    ("get_baseline", {"county": "99999"}),
    ("compare_reforms", {"reforms": ["adu"]}),
    ("compare_reforms", {"reforms": ["adu", "nope"]}),
    ("get_drivers", {"reform": "nope"}),
    ("get_alternatives", {"reform": "pa_hb2186"}),
    ("get_alternatives", {"reform": "adu", "row": "no_such_row"}),
    ("get_lever_card", {"reform": "adu", "county": "12"}),
    ("get_reform_result", {"reform": "adu", "county": "Atlantis County"}),
    ("get_baseline", {"county": "County"}),
    ("get_adu_budget", {"target": "lots"}),
    ("get_limits", {"reform": ""}),
    ("get_law_status", {"reform": "adu"}),
    ("get_law_status", {"state": "PA", "reform": "HB 999999"}),
    ("get_place_profile", {"place": "Atlantis"}),
    ("get_place_profile", {"place": COUNTY, "section": "no_such_section"}),
    ("get_place_context", {"county": "99999"}),
    ("get_county_model", {"county": "00000"}),
    ("get_assumption", {"id": "no.such_entry_anywhere"}),
    ("get_assumption", {}),
]


@pytest.mark.parametrize(
    ("name", "args"), NOT_FOUND, ids=[f"{n}-{i}" for i, (n, _) in enumerate(NOT_FOUND)]
)
def test_not_found_carries_the_exact_words(registry, call, settings, name, args):
    result = _ask(registry, call, settings, name, args)
    assert result["status"] == "not_found", (name, args, result["status"], result["notes"])
    assert result["say_exactly"] == NOT_FOUND_TEXT
    assert check_envelope(result) == []
    assert result["facts"] == []


def test_busy_and_failing_addresses(registry, settings):
    def replies(status):
        def fake(method, path, body):
            return status, b'{"error":"x","message":"The run is still working."}'

        return fake

    for status, want in ((503, "busy"), (504, "busy"), (500, "unavailable"), (404, "not_found")):
        tc = ToolContext(call=replies(status), api="/api/v1", context=CTX, settings=settings)
        for name in ("get_reform_result", "get_baseline", "get_alternatives", "get_confidence"):
            _, result = registry.run(name, {"reform": "adu"}, tc)
            assert result["status"] == want, (name, status, result)
            assert check_envelope(result) == []


def test_tools_send_the_screen_state_when_the_model_leaves_it_out(registry, settings):
    seen = []

    def fake(method, path, body):
        seen.append(path)
        return 404, b'{"error":"not_found","message":"nothing here"}'

    tc = ToolContext(call=fake, api="/api/v1", context={**CTX, "state": "VT"}, settings=settings)
    registry.run("get_confidence", {}, tc)
    assert seen == ["/api/v1/confidence/VT"]
