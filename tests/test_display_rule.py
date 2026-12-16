"""One rounding per record: every text field of a Testland run, its brief and its answers.

The display rule (``explain.numbers.DISPLAY_SIG``) says a record prints at three
significant figures everywhere: the headline, the slides, the brief, the question box,
Compare, the funnel and the appendix. This test walks every cited text of a Testland
package run (the explanation, which holds the headline, verdicts, funnels, readouts and
slides), every cited text of its brief, and the question box's answers on the same run,
and checks that each record field is written one way only, and that the way is the
rule's. Shares of draws keep their own rule and are left out here (checked in
``tests/test_readouts.py``).
"""

from __future__ import annotations

import pytest

from visionhousing.engine import run
from visionhousing.explain import cited_texts, explain
from visionhousing.explain.numbers import DISPLAY_SIG, count, normalise, num, numbers_in

REFORMS = ["adu", "fees", "parking"]
FIELDS = ("p10", "p50", "p90", "value")
OWN_RULE = (".readouts.chance_at_least", "_se")
"""Shares of draws and their standard errors keep their own rule."""


@pytest.fixture(scope="module")
def result():
    return run("TL", REFORMS, seed=0)


@pytest.fixture(scope="module")
def explained(result):
    return explain(result)


def _rule_forms(value: float) -> set[str]:
    """The ways the rule may write one record value (a count, a number, a percent)."""
    v = abs(float(value))
    written = (num(v, DISPLAY_SIG), count(v, DISPLAY_SIG), num(100.0 * v, DISPLAY_SIG))
    # A count under one is written "under 1": its number token is "1".
    return {normalise(tok) for w in written for tok in (numbers_in(w) or [w])}


def _record_cites(texts):
    """``(ref, field) -> {written token}`` for every cite of a record value."""
    seen: dict[tuple[str, str], set[str]] = {}
    for t in texts:
        for c in t["cites"]:
            if c["field"] not in FIELDS or isinstance(c["value"], str):
                continue
            ref = c["ref"]
            if ":" in ref.split(".")[0] or ref.endswith(OWN_RULE) or OWN_RULE[0] in ref:
                continue  # ledger, pair, source and county cites; shares of draws
            tokens = numbers_in(c["shown"])
            assert len(tokens) == 1, c
            assert tokens[0] in _rule_forms(c["value"]), c
            seen.setdefault((ref, c["field"]), set()).add(tokens[0])
    return seen


def _brief_texts(result, e):
    from visionhousing.report.brief import brief_blocks

    return list(cited_texts(brief_blocks(result, e, run_date=None)))


def test_every_explanation_text_rounds_each_record_one_way(explained):
    seen = _record_cites(cited_texts(explained))
    assert seen, "no record cites found"
    many = {k: v for k, v in seen.items() if len(v) > 1}
    assert not many, many


def test_texts_and_the_numbers_payload_agree(explained):
    """What a sentence writes is what "explain this number" and the screens show."""
    numbers = explained["numbers"]
    for (ref, field), tokens in _record_cites(cited_texts(explained)).items():
        if ref not in numbers:
            continue
        shown = numbers[ref]["shown"].get(field)
        if shown is None:
            continue
        assert numbers_in(shown) == list(tokens), (ref, field, shown, tokens)


def test_the_brief_rounds_each_record_like_the_explanation(result, explained):
    texts = list(cited_texts(explained)) + _brief_texts(result, explained)
    seen = _record_cites(texts)
    many = {k: v for k, v in seen.items() if len(v) > 1}
    assert not many, many


def test_headline_and_tables_print_the_same_text(explained):
    """The headline sentence and the headline numbers: the same record, the same text."""
    sentence = explained["headline"]["sentence"]["text"]
    added = next(n for n in explained["headline"]["numbers"] if n["key"] == "added")
    for q in ("p10", "p90"):
        assert numbers_in(added["shown"][q])[0] in numbers_in(sentence)


def test_question_box_answers_copy_the_same_text(result, explained):
    """The question box's run answers carry the run's own shown text (one rounding)."""
    from visionhousing.api import create_app
    from visionhousing.api.answers import LiveReader, app_caller, resolve

    app = create_app()
    live = LiveReader(app_caller(app))
    ctx = {"state": "TL", "reforms": ["adu"], "overrides": {}, "route": "state"}
    answer = resolve("How many homes would ADUs add?", ctx, live)
    one = run("TL", ["adu"], seed=0)
    numbers = explain(one)["numbers"]
    checked = 0
    for rec in answer["records"]:
        ref = rec["id"][4:] if rec["id"].startswith("run:") else ""
        if ref in numbers and rec.get("shown"):
            assert rec["shown"] == numbers[ref]["shown"], ref
            for q in ("p10", "p90"):
                if rec.get(q) is not None:
                    assert numbers_in(rec["shown"][q])[0] in _rule_forms(rec[q]), (ref, q)
            checked += 1
    assert checked, answer


# ------------------------------------------------------------------ the generated documents


def _doc_tables():
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "scripts"))
    import gen_docs_tables as g
    from visionhousing.export_static import read_saved

    saved = root / "web" / "public" / "data" / "PA" / "comparisons" / "ranking.json"
    ranking = read_saved(saved)["ranking"]
    return root, g, ranking


def test_generated_tables_print_each_result_like_the_screens():
    """The documents' result tables print the text the screens print (``shown``).

    That is the display rule's three figures, never whole homes.
    """
    root, g, ranking = _doc_tables()
    ranges = ranking["benchmark"]["ranges"]
    titles = ranking["titles"]
    table = g.headline_table("PA", bills=False)(root)
    rows = {r.split(" | ")[0].lstrip("| "): r for r in table.splitlines() if r.startswith("| ")}
    for key, rec in ranges.items():
        sh = rec["shown"]
        want = f"{sh['p10']} to {sh['p90']} (middle {sh['p50']})"
        assert want in rows[titles[key]], (key, rows[titles[key]])
    sparse = g.sparse_state_comparison(root)
    sh = ranges["adu"]["shown"]
    assert f"{sh['p10']} to {sh['p90']}, middle {sh['p50']}" in sparse
    for doc in ("README.md", "docs/POLICY_SCENARIO_COMPARISON.md"):
        text = (root / doc).read_text()
        for key, rec in ranges.items():
            sh = rec["shown"]
            assert f"{sh['p10']} to {sh['p90']} (middle {sh['p50']})" in text, (doc, key)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (92.52, "93"),  # was 92: rounded to 92.5 first, then half to even
        (34.52, "35"),
        (22.54, "23"),
        (93.46, "93"),  # was 94: 93.5 first, then half to even
        (34.22, "34"),
        (2.5, "3"),
        (-92.52, "\u221293"),
        (1235.0, "1,240"),
        (41903.9, "41,900"),
        (999.6, "1,000"),
        (0.587, "under 1"),  # homes are written whole: under one is "under 1", never 0.587
        (-0.587, "\u2212under 1"),
        (0.0, "0"),
    ],
)
def test_count_rounds_the_exact_value_once_halves_away_from_zero(value, text):
    """A count is rounded once, on the exact value, with halves away from zero."""
    assert count(value) == text
