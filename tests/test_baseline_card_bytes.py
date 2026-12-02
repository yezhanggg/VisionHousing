"""The exporter writes ``ST/baseline-card.json`` with the same bytes as ``api.baseline_view``.

The exporter once left out the final newline, so every export changed the committed
files until ``python -m visionhousing.api.baseline_view`` put it back.
"""

from __future__ import annotations

import json

import pytest

from visionhousing.export_static import baseline_card_bytes, read_saved
from visionhousing.ledger.loader import ROOT

DATA = ROOT / "web" / "public" / "data"
STATES = sorted(
    p.name
    for p in DATA.iterdir()
    if (p / "baseline-card.json").is_file() and (p / "summary.json").is_file()
)


def test_bytes_end_with_one_newline_and_round_trip():
    card = {"view": {"rows": [1, 2]}, "name": "Bâton"}
    raw = baseline_card_bytes(card)
    assert raw.endswith(b"}\n") and not raw.endswith(b"\n\n")
    assert json.loads(raw) == card
    assert "Bâton" in raw.decode("utf-8")  # not escaped, as the view writer


def test_there_are_saved_cards():
    assert STATES


@pytest.mark.parametrize("state", STATES)
def test_export_bytes_equal_the_saved_card(state):
    summary = read_saved(DATA / state / "summary.json")
    assert (
        baseline_card_bytes(summary["baseline_card"])
        == (DATA / state / "baseline-card.json").read_bytes()
    )
