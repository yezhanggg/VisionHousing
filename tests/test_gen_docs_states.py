"""Generated document words about the seven states, each read from saved data.

- the county model's "beside" sentence names a state that could not be compared apart, with
  the payload's own reason (not as an overlap, never with a range it does not have);
- the baseline reconciliation table says in words when a state's saved baseline middle does
  not match its state check, with both values, and adds nothing when they match.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import gen_docs_tables as g

ROOT = Path(__file__).resolve().parent.parent
COUNTY_MODEL = ROOT / "web/public/data/US/county_model.json"


def test_a_state_not_compared_is_named_apart_with_its_own_reason():
    if not COUNTY_MODEL.is_file():
        pytest.fail("web/public/data/US/county_model.json is missing: run `make county-model`")
    d = json.loads(COUNTY_MODEL.read_text("utf-8"))
    compared = next(b for b in d["beside"] if b.get("county_model"))
    code = next(c for c in d["states"]["code"] if c != compared["state"])
    name = g._cm_state_name(d, code)
    apart = {
        "state": code,
        "county_model": None,
        "sentences": ["Not compared: 3 of the state's 50 counties are left out of the model."],
    }
    d2 = copy.deepcopy(d)
    d2["beside"] = [compared, apart]
    text = g._cm_sentences(ROOT, d2)["beside"]
    assert (
        f"; {name} is not set beside it (not compared: 3 of the state's 50 counties are left "
        "out of the model)." in text
    )
    assert text.count(name) == 1  # named once, apart, never in the overlap clause
    # Only states that cannot be compared: no overlap clause at all.
    d3 = copy.deepcopy(d)
    d3["beside"] = [apart]
    assert g._cm_sentences(ROOT, d3)["beside"] == "No state with saved runs was set beside it."


def _card(tmp: Path, state: str, comp: int, p50: float, matched: bool) -> None:
    folder = tmp / "web/public/data" / state
    folder.mkdir(parents=True)
    rec = {"role": "reconciled", "state_component": comp, "baseline_p50": p50, "matched": matched}
    (folder / "baseline-card.json").write_text(json.dumps({"view": {"reconciliation": rec}}))


def test_a_state_whose_baseline_does_not_match_says_so_with_both_values(tmp_path):
    _card(tmp_path, "XA", 108929, 108462.0, matched=False)
    _card(tmp_path, "XB", 126398, 126398.333, matched=True)
    words = g._recon_mismatch(tmp_path, "XA")
    assert words == (
        "; baseline middle in the saved run: **108,462**, does NOT match "
        "(467 homes below the state check)"
    )
    assert g._recon_mismatch(tmp_path, "XB") == ""
    assert g._recon_mismatch(tmp_path, "XC") == ""  # no saved card: nothing claimed


def test_the_reconciliation_block_reads_the_saved_cards():
    """The real block: every saved card that does not match is named in its row."""
    block = g.baseline_reconciliation(ROOT)
    for row in block.splitlines():
        if not row.startswith("| ") or "state component" not in row:
            continue  # the state check table only (the nowcast table follows it)
        state = row.split("|")[1].strip()
        card = g._saved_json(ROOT, f"{state}/baseline-card.json")
        rec = ((card or {}).get("view") or {}).get("reconciliation") or {}
        assert ("does NOT match" in row) == (rec.get("matched") is False), state


def test_the_appendix_has_a_headline_table_for_every_state_beyond_pennsylvania():
    """Every state in appendix G has its own section and generated headline table.

    Pennsylvania's table is in the Overview and Vermont's section uses the sparse-state
    inputs table instead, so both are skipped (review finding 31).
    """
    blocks = g.DOCUMENTS["docs/TECHNICAL_APPENDIX.md"]
    text = (ROOT / "docs/TECHNICAL_APPENDIX.md").read_text(encoding="utf-8")
    for code, name in g._STATE_NAMES.items():
        if code in ("PA", "VT"):  # PA: the Overview's table; VT: the sparse-state inputs table
            continue
        key = f"headline_table_{code.lower()}"
        assert key in blocks, code
        assert g.block_pattern(key).search(text), code
        assert f"{name}:" in text, name
