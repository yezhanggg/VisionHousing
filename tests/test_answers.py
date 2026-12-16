"""The question box's resolver (``visionhousing.api.answers`` and ``web/js/lib/answers.js``).

What is checked:

- the browser's intent table (``web/js/content/answers.json``) is the YAML, unchanged, and the
  table holds words and templates only (no number);
- the gold questions (PA, VT, MA, WY, over the committed static files) get the expected intent
  and status; every number in an answer appears in the records it cites; every cited run record
  carries exactly the shown values and source ids of the run payload; every cited law record
  carries the payload's dates and sources;
- the browser resolver, run in Node over the same files, gives the same answers;
- Testland, live against static: the in-memory interface and its static export give the same
  answers (apart from the download address), ``POST /api/v1/answer`` gives the live answer,
  and a custom scenario is "not in this run" on the static site instead of a silent default.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from visionhousing.api import create_app
from visionhousing.api.answers import (
    SHARED_PATH,
    LiveReader,
    StaticReader,
    app_caller,
    load_table,
    parse,
    resolve,
    shared_table_text,
)
from visionhousing.export_static import export_static, read_saved

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
NODE_SCRIPT = ROOT / "tests" / "js" / "answers_parity.mjs"
NUM = re.compile(r"\d+(?:[.,]\d+)*")
BENCH = ["adu", "missing_middle", "tod", "parking", "fees"]

# (state on screen, reforms on screen, overrides, question, intent, allowed statuses).
# Statuses that depend on records a later export may fill (law rows, measured transit) allow
# both outcomes; the record checks below hold either way.
GOLD = [
    ("PA", [], {}, "Why does the Pennsylvania baseline look high?", "baseline", {"answered"}),
    ("PA", ["adu"], {}, "How many homes would ADUs add in Pennsylvania?", "result", {"answered"}),
    ("PA", ["adu"], {}, "Is the Pennsylvania ADU bill in place?", "law", {"answered", "unknown"}),
    (
        "PA",
        ["adu"],
        {},
        "Will this reach 5,000 additional homes within our budget?",
        "target",
        {"answered", "out_of_range"},
    ),
    ("PA", ["adu"], {}, "Will ADUs reach 7,500 homes?", "target", {"out_of_range"}),
    (
        "PA",
        ["adu"],
        {},
        "Will ADUs reach 5,000 homes with a $20 million budget?",
        "target",
        {"answered", "out_of_range"},
    ),
    (
        "PA",
        ["missing_middle"],
        {},
        "Will missing middle reach 20,000 homes?",
        "target",
        {"out_of_range"},
    ),
    ("PA", ["adu"], {}, "Can I build a sixplex at 123 Main Street?", "address", {"unsupported"}),
    ("PA", ["adu"], {}, "Can I share the exact number I'm seeing?", "share", {"answered"}),
    (
        "PA",
        ["adu"],
        {"adu.takeup_feasible_annual": "h"},
        "Can I share the exact number I'm seeing?",
        "share",
        {"unavailable"},
    ),
    ("PA", [], {}, "How many homes would all five reforms add?", "result", {"answered"}),
    ("PA", ["adu", "fees"], {}, "How many homes would this add?", "result", {"unavailable"}),
    ("PA", [], {}, "What will rents be in Pittsburgh?", "outside", {"unsupported"}),
    ("PA", ["parking"], {}, "What drives the parking result?", "drivers", {"answered", "unknown"}),
    ("VT", [], {}, "Is the Vermont ADU rule already in place?", "law", {"answered", "unknown"}),
    ("VT", [], {}, "What drives the ADU result in Vermont?", "drivers", {"answered", "unknown"}),
    ("PA", ["adu"], {}, "Why is the range so wide?", "drivers", {"answered", "unknown"}),
    ("VT", [], {}, "How many homes would all five reforms add in Vermont?", "result", {"answered"}),
    ("VT", [], {}, "Why does the Vermont baseline look low?", "baseline", {"answered"}),
    (
        "MA",
        [],
        {},
        "Is the Massachusetts ADU reform already in place?",
        "law",
        {"answered", "unknown"},
    ),
    (
        "MA",
        [],
        {},
        "How many homes would transit-oriented density add in Massachusetts?",
        "result",
        {"answered"},
    ),
    ("MA", ["tod"], {}, "Can I share the exact number I'm seeing?", "share", {"answered"}),
    (
        "MA",
        [],
        {},
        "Will ADUs in Massachusetts reach 1,000 homes?",
        "target",
        {"answered", "out_of_range"},
    ),
    (
        "WY",
        [],
        {},
        "How many homes will Wyoming TOD add?",
        ("coverage", "result"),
        {"unknown", "answered"},
    ),
    ("WY", ["tod"], {}, "What data are missing for Wyoming TOD?", "coverage", {"unknown"}),
    ("WY", [], {}, "Tell me a joke", "unsupported", {"unsupported"}),
    ("WY", [], {}, "Is the Wyoming parking reform law?", "law", {"answered", "unknown"}),
    ("WY", [], {}, "Why does the Wyoming baseline look the way it does?", "baseline", {"answered"}),
    # Questions about the result on screen: scope, reversal, provenance, best reform, cost,
    # completions, on the screens where a reader asks them.
    ("PA", ["adu"], {}, "Does this include conversions?", "scope", {"answered"}),
    ("PA", BENCH, {}, "Does this include conversions?", "scope", {"answered"}),
    ("PA", BENCH, {}, "What would reverse this comparison?", "reversal", {"answered"}),
    ("PA", ["adu"], {}, "What would reverse this comparison?", "reversal", {"answered"}),
    ("PA", ["adu"], {}, "Where did this assumption come from?", "provenance", {"answered"}),
    (
        "PA",
        ["fees"],
        {},
        "Where did the share of a fee cut that reaches the decision to build come from?",
        "provenance",
        {"answered"},
    ),
    ("PA", BENCH, {}, "Where did this assumption come from?", "provenance", {"unknown"}),
    ("PA", BENCH, {}, "Which reform does the most?", "rank", {"answered"}),
    ("PA", BENCH, {}, "Does the fee cut add more than ADUs?", "rank", {"answered"}),
    ("PA", ["fees"], {}, "What does this cost?", "cost", {"answered"}),
    ("PA", ["fees"], {}, "How much fee revenue is given up?", "cost", {"answered"}),
    ("PA", ["adu"], {}, "What does this cost?", "cost", {"answered"}),
    ("PA", BENCH, {}, "What does this cost?", "cost", {"answered"}),
    ("PA", ["adu"], {}, "How many homes will be completed?", "completions", {"unknown"}),
    ("PA", BENCH, {}, "How many homes will be completed?", "completions", {"unknown"}),
    ("VT", ["adu"], {}, "Does this include conversions?", "scope", {"answered"}),
    ("VT", BENCH, {}, "What would reverse this comparison?", "reversal", {"answered"}),
    ("MA", ["adu"], {}, "Where did this assumption come from?", "provenance", {"answered"}),
    ("MA", BENCH, {}, "Which reform does the most?", "rank", {"answered"}),
    ("MA", ["fees"], {}, "What does this cost?", "cost", {"answered"}),
    ("WY", ["parking"], {}, "What does this cost?", "cost", {"answered"}),
    ("WY", [], {}, "How many homes will be completed?", "completions", {"unknown"}),
    ("WY", BENCH, {}, "Which reform does the most?", "rank", {"answered"}),
    # Wyoming transit: "unknown" while it is not measured statewide (never ranked, never
    # replaced by another pair); "answered" once enough stops have measured service. Which one
    # the export holds is checked in test_named_questions_answer_from_their_records.
    (
        "WY",
        BENCH,
        {},
        "Does transit-oriented density add more than fees in Wyoming?",
        "rank",
        {"unknown", "answered"},
    ),
    (
        "WY",
        ["tod"],
        {},
        "What would reverse this comparison?",
        "reversal",
        {"unknown", "answered"},
    ),
]

TL_GOLD = [
    (["adu"], "How many homes would ADUs add?"),
    ([], "Why does the baseline look high?"),
    (["adu"], "What drives the ADU result?"),
    (["adu"], "Will ADUs reach 250 homes?"),
    (["adu"], "Will this reach 99 homes within our budget?"),
    (["adu"], "Will ADUs reach 500 homes with a $20 million budget?"),
    ([], "What data are missing for transit?"),
    (["adu"], "Is the ADU rule already in place?"),
    (["adu"], "Can I share the exact number I'm seeing?"),
    ([], "How many homes would all five reforms add?"),
    (["fees"], "Can I build a fourplex at my address?"),
    ([], "What will prices do?"),
    ([], "Hello"),
    (["adu"], "Does this include conversions?"),
    (BENCH, "What would reverse this comparison?"),
    (["adu"], "Where did this assumption come from?"),
    (BENCH, "Which reform does the most?"),
    (["fees"], "What does this cost?"),
    (["adu"], "How many homes will be completed?"),
]


def ctx(state: str, reforms: list[str], overrides: dict | None = None) -> dict:
    return {"state": state, "reforms": reforms, "overrides": overrides or {}, "route": "state"}


def tokens(text: str) -> set[str]:
    return {m.replace(",", "") for m in NUM.findall(text)}


def template_tokens() -> set[str]:
    """Numbers written in the templates' own words ("P10"), placeholders left out."""
    return tokens(re.sub(r"\{\w+\}", "", json.dumps(load_table()["templates"])))


def assert_grounded(answer: dict) -> None:
    """Every number in the answer's text is in its cited records (or its link / run id)."""
    allowed = tokens(json.dumps(answer["records"], ensure_ascii=False))
    allowed |= tokens(" ".join([answer["link"], answer["run_id"], answer["download"]]))
    allowed |= template_tokens()
    stray = tokens(answer["text"]) - allowed
    assert not stray, f"numbers not in the cited records: {sorted(stray)}\n{answer['text']}"


def payload_checks(answer: dict, data: Path) -> None:
    """Cited records equal the payloads they came from: shown values, sources, dates."""
    if not answer["run_id"]:
        return
    st, key = answer["run_id"].split("/")[:2]
    run = read_saved(data / st / "runs" / f"{key}.json")
    numbers = run["explanation"]["numbers"]
    sources = run["explanation"]["sources"]
    impl = (
        read_saved(data / st / "implementation.json")
        if (data / st / "implementation.json").is_file()
        else {}
    )
    by_record = {
        (r["legal"].get("record") or {}).get("record_id") or r["provision_id"]: r
        for r in impl.get("rows") or []
    }
    for rec in answer["records"]:
        if rec["id"].startswith("run:") and rec["id"][4:] in numbers:
            want = numbers[rec["id"][4:]]
            assert rec["shown"] == want["shown"], rec["id"]
            assert rec["source_ids"] == (want.get("source_ids") or []), rec["id"]
            assert rec["p10"] == want["p10"] and rec["p90"] == want["p90"], rec["id"]
            if answer["intent"] in ("result", "share", "baseline"):
                assert (
                    want["shown"]["p10"] in answer["text"]
                    and want["shown"]["p90"] in answer["text"]
                )
        if rec["kind"] == "law" and rec["id"][4:] in by_record:
            row = by_record[rec["id"][4:]]
            record = row["legal"]["record"]
            assert rec["start"] == record.get("start") and rec["verified_on"] == record.get(
                "verified_on"
            )
            assert rec["urls"] == record.get("sources")
            assert rec["shown"] == row["line"] and rec["shown"] in answer["text"]
    for src in answer["sources"]:
        if src["id"] in sources:
            assert src["citation"] == sources[src["id"]]["citation"]
            assert src["url"] == (sources[src["id"]].get("url") or "")


def run_node(data: Path, cases: list[tuple[str, dict]]) -> list[dict]:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    payload = {
        "data": str(data),
        "table": str(SHARED_PATH),
        "cases": [{"question": q, "context": c} for q, c in cases],
    }
    done = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [node, str(NODE_SCRIPT)], input=json.dumps(payload), capture_output=True, text=True,
        check=True, timeout=300, cwd=ROOT,
    )  # fmt: skip
    return json.loads(done.stdout)


def without_download(answer: dict) -> dict:
    return {k: v for k, v in answer.items() if k != "download"}


# ------------------------------------------------------------------ the table


def test_browser_table_is_the_yaml_unchanged():
    assert SHARED_PATH.read_text(encoding="utf-8") == shared_table_text(), (
        "run: uv run python -m visionhousing.api.answers"
    )


def test_table_holds_words_and_templates_only():
    table = load_table()
    for intent in table["intents"]:
        for word in intent.get("words") or []:
            assert not re.search(r"\d", word), word
    for name, text in table["templates"].items():
        if isinstance(text, str):
            words = re.sub(r"\{\w+\}", "", text).replace("P10", "")
            assert not re.search(r"\d", words), name


@pytest.mark.parametrize(
    ("question", "intent", "state", "reforms"),
    [
        ("Why does the Pennsylvania baseline look high?", "baseline", "PA", []),
        ("Is the Massachusetts ADU reform already in place?", "law", "MA", ["adu"]),
        ("How many homes will Wyoming TOD add?", "result", "WY", ["tod"]),
        ("Will this reach 5,000 additional homes within our budget?", "target", "", []),
        ("Can I build a sixplex at this address?", "address", "", ["missing_middle"]),
        ("Can I share the exact number I'm seeing?", "share", "", []),
        ("How many homes would missing middle add?", "result", "", ["missing_middle"]),
        ("What will rents be?", "outside", "", []),
        ("Tell me a joke", "unsupported", "", []),
        ("Does this include conversions?", "scope", "", []),
        ("What would reverse this comparison?", "reversal", "", []),
        ("Where did this assumption come from?", "provenance", "", []),
        ("Which reform does the most?", "rank", "", []),
        ("Does the fee cut add more than ADUs?", "rank", "", ["adu", "fees"]),
        ("What does this cost?", "cost", "", []),
        ("How much fee revenue is given up?", "cost", "", ["fees"]),
        ("How many homes will be completed?", "completions", "", []),
        ("Why is the range so wide?", "drivers", "", []),
        ("Why is the ADU range so wide in Ohio?", "drivers", "OH", ["adu"]),
        ("Will ADUs reach 5,000 homes with a $20 million budget?", "target", "", ["adu"]),
    ],
)
def test_questions_match_one_fixed_intent(question, intent, state, reforms):
    q = parse(question, load_table())
    assert (q["intent"], q["state"], q["reforms"]) == (intent, state, reforms)


# ------------------------------------------------------------------ gold questions


@pytest.fixture(scope="module")
def gold_answers():
    if not (DATA / "PA" / "index.json").is_file():
        pytest.skip("no static export in web/public/data")
    reader = StaticReader.from_folder(DATA)
    return [resolve(q, ctx(st, r, o), reader) for st, r, o, q, _i, _s in GOLD]


def test_gold_set_spans_the_four_states_and_cases():
    assert len(GOLD) >= 20
    assert {g[0] for g in GOLD} == {"PA", "VT", "MA", "WY"}
    intents = {i for g in GOLD for i in ([g[4]] if isinstance(g[4], str) else g[4])}
    assert {
        "baseline",
        "result",
        "law",
        "target",
        "coverage",
        "address",
        "share",
        "unsupported",
        "scope",
        "reversal",
        "provenance",
        "rank",
        "cost",
        "completions",
    } <= intents


@pytest.mark.parametrize("n", range(len(GOLD)), ids=[g[3][:40] for g in GOLD])
def test_gold_question(gold_answers, n):
    st, _reforms, _overrides, _question, intent, statuses = GOLD[n]
    answer = gold_answers[n]
    want = (intent,) if isinstance(intent, str) else intent
    assert answer["intent"] in want, answer["text"]
    assert answer["status"] in statuses, answer["text"]
    assert answer["state"] == st
    assert answer["text"] and answer["title"]
    assert_grounded(answer)
    payload_checks(answer, DATA)
    if answer["status"] == "answered" and answer["intent"] in (
        "result",
        "baseline",
        "share",
        "drivers",
    ):
        assert answer["run_id"].startswith(f"{st}/") and answer["period"] == "2027-2031"
        assert answer["records"]


def test_gold_specifics(gold_answers):
    by_q = {g[3]: a for g, a in zip(GOLD, gold_answers, strict=True)}
    # A custom scenario on the static site: its own status, never the default run's number.
    custom = next(a for g, a in zip(GOLD, gold_answers, strict=True) if g[2])
    assert custom["records"] == [] and "changed assumptions" in custom["text"]
    # A target that is not a precomputed cell is out of range, and says which cells exist.
    assert "precomputed targets" in by_q["Will ADUs reach 7,500 homes?"]["text"]
    # Budget: the committed export holds no budget grid yet, and the answer says so (with the
    # grid exported, the answer reads its cells: tests/test_budget_target.py).
    for q in (
        "Will this reach 5,000 additional homes within our budget?",
        "Will ADUs reach 5,000 homes with a $20 million budget?",
    ):
        a = by_q[q]
        assert "budget-and-target grid" in a["text"], q
        if "budget-and-target grid is not in this build" not in a["text"]:
            assert any(r["kind"] == "budget-grid" for r in a["records"]), q
    # Address: no parcel decision.
    assert (
        "no decision about what may be built"
        in by_q["Can I build a sixplex at 123 Main Street?"]["text"]
    )
    # Unsupported questions offer what the box can answer.
    assert by_q["Tell me a joke"]["offers"]
    # The PA baseline names each past year its rule reads, with that year's permits.
    pa = by_q["Why does the Pennsylvania baseline look high?"]
    assert "Homes permitted in the past years it reads:" in pa["text"]
    assert re.search(r"\b20\d\d: [\d,]+ homes", pa["text"]), pa["text"]


def test_named_questions_answer_from_their_records(gold_answers):
    """The analyst's questions about the result on screen are answered from the right records."""
    pairs = list(zip(GOLD, gold_answers, strict=True))

    def get(st, reforms, q):
        return next(a for g, a in pairs if (g[0], g[1], g[3]) == (st, reforms, q))

    # Scope: the ADU headline against the survey-definition count and the conversions.
    a = get("PA", ["adu"], "Does this include conversions?")
    ids = {r["id"] for r in a["records"]}
    assert "run:reform_results.adu.accounting.records.comparable" in ids
    assert "run:reform_results.adu.accounting.records.work_conversion" in ids
    assert "conversions" in a["text"] and "authorized by building permits" in a["text"]
    # Reversal: names each input setting that flips the order, or says none does.
    a = get("PA", BENCH, "What would reverse this comparison?")
    assert "so the order flips" in a["text"] or "No tested setting flips it" in a["text"]
    assert any(r["id"].startswith("ranking:PA:pairs.") for r in a["records"])
    assert "simulated draws, not observed outcomes" in a["text"]
    # Provenance: the ledger entry with its id, range, kind and rationale.
    a = get("PA", ["adu"], "Where did this assumption come from?")
    led = next(r for r in a["records"] if r["kind"] == "ledger")
    assert f"ledger id {led['id'][7:]}" in a["text"] and "Kind:" in a["text"]
    assert led["rationale"] and led["rationale"] in a["text"]
    a = get(
        "PA",
        ["fees"],
        "Where did the share of a fee cut that reaches the decision to build come from?",
    )
    assert "fees.passthrough_k" in a["text"] and "The question names no" not in a["text"]
    # Best reform: paired win share with the simulated-share wording.
    a = get("PA", BENCH, "Which reform does the most?")
    assert "of the modeled draws" in a["text"] and "simulated draws" in a["text"]
    assert "authorized by building permits" in a["text"]
    # Cost: the fiscal records, copied.
    a = get("PA", ["fees"], "How much fee revenue is given up?")
    assert any(r["id"].endswith("readouts.revenue_given_up") for r in a["records"])
    assert "Not split by recipient" in a["text"]
    assert "No direct public cost" in get("PA", ["adu"], "What does this cost?")["text"]
    # Completions: permits are not completions, and only the records' numbers are given.
    for st, rf in (("PA", ["adu"]), ("PA", BENCH), ("WY", [])):
        a = get(st, rf, "How many homes will be completed?")
        assert "not homes completed" in a["text"], st
        assert "authorized by building permits" in a["text"], st
    # A reform not measured statewide (Wyoming transit, while too few of its stops have measured
    # service) is named with its mark and status, never with a range and never in the order or
    # a pair. Once measured, it is ranked like any other reform. The export decides which.
    a = get("WY", BENCH, "Which reform does the most?")
    order = next(r for r in a["records"] if r["id"] == "ranking:WY:benchmark")["order"]
    wy_tod_not_measured = any(r["id"] == "ranking:WY:not_measured.tod" for r in a["records"])
    tod_questions = (
        (BENCH, "Does transit-oriented density add more than fees in Wyoming?"),
        (["tod"], "What would reverse this comparison?"),
    )
    if wy_tod_not_measured:
        assert "Transit-oriented density: not measured statewide" in a["text"]
        assert any(r["kind"] == "status" for r in a["records"])
        assert "tod" not in order
        assert not any(r["id"].startswith("ranking:WY:pairs.tod") for r in a["records"])
        assert not any(r["id"].endswith(".tod") and ":pairs." in r["id"] for r in a["records"])
        # A question about Wyoming transit gets the mark, never the top two reforms' pair.
        for reforms, q in tod_questions:
            b = get("WY", reforms, q)
            assert b["status"] == "unknown", q
            assert "not measured" in b["text"] and "adds more homes than" not in b["text"], q
            assert not any(":pairs." in r["id"] for r in b["records"]), q
    else:
        assert "tod" in order and "not measured statewide" not in a["text"]
        for reforms, q in tod_questions:
            b = get("WY", reforms, q)
            assert b["status"] == "answered", q
            assert "Transit-oriented density" in b["text"], q
            assert any(":pairs." in r["id"] for r in b["records"]), q
    # Every homes-added answer says what is counted.
    for g, a in pairs:
        if a["intent"] == "result" and a["status"] == "answered" and g[1]:
            assert "authorized by building permits" in a["text"], g[3]


def test_housing_cycle_preset_is_not_replaced_by_the_default():
    if not (DATA / "PA" / "index.json").is_file():
        pytest.skip("no static export in web/public/data")
    reader = StaticReader.from_folder(DATA)
    c = {**ctx("PA", ["fees"]), "preset": "high"}
    a = resolve("How many homes would this add?", c, reader)
    assert a["status"] == "unavailable" and a["records"] == []
    assert "housing cycle" in a["text"] and "preset=high" in a["link"]
    js = run_node(DATA, [("How many homes would this add?", c)])
    assert js[0] == a


def test_browser_resolver_matches_python_on_the_gold_set(gold_answers):
    js = run_node(DATA, [(q, ctx(st, r, o)) for st, r, o, q, _i, _s in GOLD])
    for g, py, browser in zip(GOLD, gold_answers, js, strict=True):
        assert browser == py, g[3]


# ------------------------------------------------------------------ Testland: live and static


@pytest.fixture(scope="module")
def testland(tmp_path_factory):
    """The in-memory interface and a static export of Testland made from it."""
    from visionhousing.api.budget_grid import grid_payload
    from visionhousing.api.budget_view import write_static
    from visionhousing.engine.context import load_context

    folder = tmp_path_factory.mktemp("tl-data")
    export_static("TL", folder, packs_dir=tmp_path_factory.mktemp("tl-packs"))
    # The budget grid, as the static exporter writes it (the live app works out the same one).
    write_static(grid_payload(load_context("TL")), folder / "TL")
    app = create_app(web_dir=folder / ".no-web")
    call = app_caller(app)
    return folder, call


def test_testland_live_and_static_answers_are_the_same(testland):
    folder, call = testland
    live, static = LiveReader(call), StaticReader.from_folder(folder)
    for reforms, question in TL_GOLD:
        a = resolve(question, ctx("TL", reforms), live)
        b = resolve(question, ctx("TL", reforms), static)
        assert without_download(a) == without_download(b), question
        assert_grounded(a)
        payload_checks(b, folder)


def test_testland_browser_resolver_matches_python(testland):
    folder, _call = testland
    static = StaticReader.from_folder(folder)
    cases = [(q, ctx("TL", r)) for r, q in TL_GOLD]
    js = run_node(folder, cases)
    for (q, c), browser in zip(cases, js, strict=True):
        assert browser == resolve(q, c, static), q


def _mark_tod_not_measured(src: Path, dst: Path) -> None:
    """A copy of a Testland export in which transit is not measured.

    In the payload's own fields (``comparisons.ranking.not_measured``,
    ``reform_results.tod.not_measured``); the ranking leaves it out of the order, ranges,
    pairs and cases, as the engine does.
    """
    shutil.copytree(src, dst)
    rank_path = dst / "TL" / "comparisons" / "ranking.json"
    held = read_saved(rank_path)
    rk = held["ranking"]
    mark = {"label": "not measured", "reason": "a test footprint", "text": "Transit-oriented "
            "density: not measured statewide (a test footprint). It is left out of rankings "
            "and win shares; it is never counted as zero."}  # fmt: skip
    rk["not_measured"] = [{"reform": "tod", "title": rk["titles"]["tod"], **mark}]
    rk["benchmark"]["order"] = [r for r in rk["benchmark"]["order"] if r != "tod"]
    rk["benchmark"]["ranges"].pop("tod", None)
    rk["pairs"] = [p for p in rk["pairs"] if "tod" not in (p["higher"], p["lower"])]
    for c in rk["cases"]:
        c["order"] = [r for r in c["order"] if r != "tod"]
    rank_path.write_text(json.dumps(held), encoding="utf-8")
    run_path = dst / "TL" / "runs" / "package.json"
    run = read_saved(run_path)
    run["reform_results"]["tod"]["not_measured"] = mark
    run["reform_results"]["tod"]["shown"] = False
    run_path.write_text(json.dumps(run), encoding="utf-8")


def test_not_measured_reform_is_never_ranked_or_replaced(testland, tmp_path):
    folder, _call = testland
    if not (folder / "TL" / "comparisons" / "ranking.json").is_file():
        pytest.skip("this Testland export holds no ranking")
    _mark_tod_not_measured(folder, tmp_path / "data")
    reader = StaticReader.from_folder(tmp_path / "data")
    cases = [
        ("Does TOD add more than ADUs?", ctx("TL", BENCH)),
        ("What would reverse this comparison?", ctx("TL", ["tod"])),
        ("Which reform does the most?", ctx("TL", BENCH)),
    ]
    answers = [resolve(q, c, reader) for q, c in cases]
    for a in answers[:2]:
        assert a["status"] == "unknown" and "not measured statewide" in a["text"], a["text"]
        assert not any(":pairs." in r["id"] for r in a["records"]), a["text"]
        assert "adds more homes than" not in a["text"]
    top = answers[2]
    assert top["status"] == "answered" and "not measured statewide" in top["text"]
    assert "tod" not in next(r for r in top["records"] if r["kind"] == "ranking")["order"]
    for a in answers:
        assert_grounded(a)
    assert run_node(tmp_path / "data", cases) == answers


def test_scope_and_rank_follow_the_one_scope_contract(testland):
    """Scope words, not ids; companions beside a comparable headline; pairs on every scope."""
    folder, _call = testland
    reader = StaticReader.from_folder(folder)
    run = reader.run({"state": "TL", "reforms": ["adu"], "overrides": {}, "preset": "central"})
    head = run["reform_results"]["adu"]["accounting"]["headline"]
    a = resolve("Does this include conversions?", ctx("TL", ["adu"]), reader)
    assert f"(headline scope: {head['scope_label']})" in a["text"]
    ids = {r["id"] for r in a["records"]}
    if head["is_comparable"]:
        for c in head["companions"]:
            assert f"run:reform_results.adu.accounting.records.{c['record']}" in ids
            assert c["label"] in a["text"]
        assert "Of the headline, conversions" not in a["text"]
    assert_grounded(a)
    rank = reader.ranking("TL")["ranking"]
    a = resolve("Does the fee cut add more than ADUs?", ctx("TL", BENCH), reader)
    pair = next(p for p in rank["pairs"] if {p["higher"], p["lower"]} == {"adu", "fees"})
    assert pair["text"] in a["text"]
    for scope, entry in (pair.get("by_scope") or {}).items():
        assert entry["text"] in a["text"]
        assert any(r["id"].endswith(f".by_scope.{scope}") for r in a["records"])
    assert_grounded(a)


def test_answer_address_gives_the_live_answer(testland):
    _folder, call = testland
    body = {"question": "How many homes would ADUs add?", "context": ctx("TL", ["adu"])}
    status, raw = call("POST", "/api/v1/answer", body)
    assert status == 200
    assert json.loads(raw) == resolve(body["question"], body["context"], LiveReader(call))


@pytest.mark.parametrize(
    "body",
    [
        {"question": "", "context": {"state": "TL"}},
        {"question": "x" * 501, "context": {"state": "TL"}},
        {"question": "Why?", "context": {"state": "Testland"}},
        {"question": "Why?", "context": {"state": "TL", "reforms": ["../etc"]}},
        {"question": "Why?", "context": []},
    ],
)
def test_answer_address_refuses_bad_input(testland, body):
    _folder, call = testland
    status, raw = call("POST", "/api/v1/answer", body)
    assert status == 400
    assert json.loads(raw)["error"] == "invalid_request"


def test_live_preset_runs_the_chosen_housing_cycle(testland):
    folder, call = testland
    q = "How many homes would ADUs add?"
    c = {**ctx("TL", ["adu"]), "preset": "low"}
    live = resolve(q, c, LiveReader(call))
    assert live["status"] == "answered" and "preset=low" in live["link"]
    assert resolve(q, c, StaticReader.from_folder(folder))["status"] == "unavailable"
    status, raw = call("POST", "/api/v1/answer", {"question": q, "context": c})
    assert status == 200 and json.loads(raw) == live
    status, _raw = call("POST", "/api/v1/answer", {"question": q, "context": {**c, "preset": "x"}})
    assert status == 400


def test_custom_scenario_is_not_replaced_by_the_default(testland):
    folder, call = testland
    c = ctx("TL", ["adu"], {"adu.takeup_feasible_annual": "h"})
    q = "How many homes would ADUs add?"
    static = resolve(q, c, StaticReader.from_folder(folder))
    assert static["status"] == "unavailable" and static["records"] == []
    live = resolve(q, c, LiveReader(call))
    default = resolve(q, ctx("TL", ["adu"]), LiveReader(call))
    assert live["status"] == "answered" and "a=adu.takeup_feasible_annual~h" in live["link"]
    assert live["records"][0]["shown"] != default["records"][0]["shown"]


def _set_fee_adu_pair(src: Path, dst: Path, share: float, near_tie: bool) -> None:
    """A copy of a Testland export whose fee/ADU pair has overlapping ranges and ``share``."""
    shutil.copytree(src, dst)
    rank_path = dst / "TL" / "comparisons" / "ranking.json"
    held = read_saved(rank_path)
    pair = next(p for p in held["ranking"]["pairs"] if {p["higher"], p["lower"]} == {"adu", "fees"})
    pair.update(ranges_overlap=True, share_draws_higher_adds_more=share, near_tie=near_tie)
    pair["by_scope"] = {}
    rank_path.write_text(json.dumps(held), encoding="utf-8")


@pytest.mark.parametrize(("share", "tie", "said"), [(0.94, False, False), (0.51, True, True)])
def test_not_settled_is_said_only_for_a_near_tie(testland, tmp_path, share, tie, said):
    """Overlapping ranges alone are not "not settled": only a pair inside the near-tie band."""
    folder, _call = testland
    if not (folder / "TL" / "comparisons" / "ranking.json").is_file():
        pytest.skip("this Testland export holds no ranking")
    _set_fee_adu_pair(folder, tmp_path / "data", share, tie)
    reader = StaticReader.from_folder(tmp_path / "data")
    case = ("Does the fee cut add more than ADUs?", ctx("TL", BENCH))
    a = resolve(*case, reader)
    words = load_table()["templates"]["rank_overlap"]
    assert (words in a["text"]) is said, a["text"]
    assert run_node(tmp_path / "data", [case]) == [a]
