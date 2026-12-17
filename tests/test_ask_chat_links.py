"""The Ask chat panel's pure helpers (web/js/lib/ask-links.js), run in Node.

They decide what an assistant's answer may link to (only screens of this page, built from the
server's tool steps, never from the answer's words), how the answer's text is split, which
earlier turns go back to the server (within its limits), and the plain words for a cut-short
answer and for each error.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests" / "js" / "ask_links.mjs"
KNOWN = {"states": ["PA", "TL", "VT"], "reforms": ["adu", "fees", "missing_middle"]}
CTX = {"state": "TL", "reforms": ["adu"], "overrides": {"adu.loan_share": "h"}, "preset": "central"}


def call(*calls: tuple[str, list]) -> list:
    exe = shutil.which("node")
    if not exe:
        pytest.fail("node not found: install Node 22.12+ and run make setup")
    payload = [{"fn": fn, "args": args} for fn, args in calls]
    done = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [exe, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True,
        check=True, timeout=60, cwd=ROOT,
    )  # fmt: skip
    return json.loads(done.stdout)


def links(steps: list[dict], ctx: dict = CTX) -> list[dict]:
    return call(("screenLinks", [steps, ctx, KNOWN]))[0]


def step(tool: str, status: str = "ok", **input_) -> dict:
    return {"tool": tool, "input": input_, "status": status, "sources": [], "run_id": None}


def test_reform_steps_link_to_the_reform_screen_with_the_view_kept():
    got = links([step("get_reform_result", reform="fees", state="TL")])
    assert len(got) == 1
    link = got[0]
    assert (link["route"], link["param"], link["label"]) == ("reform", "fees", "FEES")
    assert link["scenario"] == {
        "state": "TL",
        "reforms": ["adu", "fees"],
        "overrides": {"adu.loan_share": "h"},
        "preset": "central",
    }


def test_links_are_unique_and_only_for_good_steps():
    got = links(
        [
            step("get_reform_result", reform="adu"),
            step("get_drivers", reform="adu"),  # same screen: one chip
            step("get_reform_result", "not_found", reform="fees"),  # not read: no chip
            step("search_docs", query="x"),  # no screen
            step("list_states_and_reforms"),
        ]
    )
    assert [(g["route"], g["param"]) for g in got] == [("reform", "adu")]


def test_unknown_ids_are_dropped_never_guessed():
    got = links(
        [
            step("get_reform_result", reform="nope"),
            step("get_reform_result", reform="<script>"),
            step("get_place_profile", place="12"),
            step("get_place_profile", place="javascript:alert(1)"),
            step("get_place_profile", place="Harbor County"),  # a name: no code, no chip
            step("get_place_profile", geoid="42003"),  # not the tool's input name
            step("get_baseline", state="ZZ"),  # unknown state falls back to the view's state
        ]
    )
    assert [(g["route"], g["scenario"]["state"]) for g in got] == [("state", "TL")]


def test_other_state_place_compare_and_method_links():
    got = links(
        [
            step("get_baseline", state="PA"),
            step("get_place_profile", place="42003"),
            step("compare_reforms", reforms=["adu", "fees", "bad id"]),
            step("get_data_sources"),
            step("get_adu_budget"),
        ]
    )
    by_route = {(g["route"], g["section"]): g for g in got}
    pa = by_route[("state", "")]
    assert pa["scenario"]["state"] == "PA" and pa["scenario"]["overrides"] == {}
    assert pa["label"].endswith("(PA)")
    assert by_route[("place", "")]["param"] == "42003"
    assert by_route[("compare", "")]["scenario"]["reforms"] == ["adu", "fees"]
    assert by_route[("method", "provenance")]["label"] == "Methods & GitHub: Sources"
    assert by_route[("reform", "")]["param"] == "adu"


def test_source_chips_classify_ids_and_never_make_web_links():
    steps = [
        {
            "tool": "a",
            "status": "ok",
            "sources": ["bps_county_annual", "docs/methods/ask.md", "README.md"],
        },
        {
            "tool": "b",
            "status": "ok",
            "sources": ["bps_county_annual", "https://example.org/x", "a b c"],
        },
    ]
    got = call(("sourceChips", [steps]))[0]
    assert got == [
        {"id": "bps_county_annual", "kind": "source"},
        {"id": "docs/methods/ask.md", "kind": "doc"},
        {"id": "README.md", "kind": "doc"},
        {"id": "https://example.org/x", "kind": "text"},
        {"id": "a b c", "kind": "text"},
    ]


def test_paragraphs_are_plain_text():
    got = call(
        ("paragraphs", ["## Result\n\n**ADUs** add <b>homes</b>.\r\n\r\nSecond line\nkept"])
    )[0]
    assert got == ["Result", "ADUs add <b>homes</b>.", "Second line\nkept"]


def test_messages_keep_the_server_limits():
    turns = [{"q": f"q{i}", "reply": {"answer": "a" * 5000}} for i in range(10)]
    turns.append({"q": "failed", "reply": None, "error": {"error": "ask_failed"}})
    got = call(("messagesFor", [turns, "new"]))[0]
    assert len(got) == 13
    assert got[-1] == {"role": "user", "text": "new"}
    assert got[0] == {"role": "user", "text": "q4"}
    assert all(len(m["text"]) <= 4000 for m in got)
    assert [m["role"] for m in got[:-1]] == ["user", "assistant"] * 6


def test_cut_short_and_error_words():
    cut, whole, rounds, rate, cap, net, off, bad, gone, failed, plain_off, foreign = call(
        ("cutWords", ["max_tokens"]),
        ("cutWords", ["end_turn"]),
        ("cutWords", ["round_limit"]),
        (
            "errorWords",
            [{"error": "rate_limited", "message": "Too many questions.", "retryAfter": 240}],
        ),
        ("errorWords", [{"error": "daily_cap", "retryAfter": 30000}]),
        ("errorWords", [{"error": "network", "status": 0}]),
        ("errorWords", [{"error": "ask_unavailable", "message": "Off."}]),
        ("errorWords", [{"error": "invalid_request"}]),
        ("errorWords", [{"error": "not_found", "status": 404}]),
        ("errorWords", [{"error": "ask_failed", "status": 503}]),
        ("errorWords", [{"error": "ask_unavailable", "status": 503}]),
        ("errorWords", [{"error": "failed", "status": 501}]),
    )
    assert cut.startswith("Cut short") and whole == "" and rounds.startswith("Cut short")
    assert rate["text"] == "Too many questions." and rate["wait"] == "Try again in about 4 minutes."
    assert rate["retry"] is True and rate["off"] is False
    assert cap["retry"] is False and cap["wait"] == "Try again in about 8 hours."
    assert cap["off"] is False
    # Off or out of reach (switched off, no connection, no assistant address): the box shows
    # its one "not available" line instead of an error card.
    assert net["text"].startswith("Could not reach the server") and net["off"] is True
    assert off["off"] is True and off["text"] == "Off."
    assert gone["off"] is True and foreign["off"] is True  # a 404, or a reply with no code
    assert plain_off["text"] == "The assistant is not available right now."
    assert failed["off"] is False and failed["retry"] is True
    assert bad["retry"] is False and bad["off"] is False and "500 characters" in bad["text"]


def test_short_run_and_tool_words():
    run = "TL/adu/0123456789ab.cdef.0123/seed-0/draws-2000"
    short, known, unknown = call(
        ("shortRun", [run]), ("toolWords", ["get_baseline"]), ("toolWords", ["get_new_thing"])
    )
    assert short == "TL/adu · 01234567"
    assert known == "Read the baseline"
    assert unknown == "Used new thing"
