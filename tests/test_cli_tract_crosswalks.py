"""The ``tract-crosswalks`` command's summary lines (``cli.tract_crosswalks``).

A table with a tract column is summarised as tract pieces and distinct tracts; a table
without one (the place list, one row per place) as plain rows; nothing written exits 1
with a message. The pack step itself is replaced here by a stub (its own tests are in
``tests/test_local_addon.py``).
"""

from __future__ import annotations

import pandas as pd

from visionhousing import cli
from visionhousing.data import pack


def test_summary_counts_tract_pieces_and_plain_rows(monkeypatch, tmp_path, capsys):
    written = {
        "tract_town": pd.DataFrame({"tract": ["01", "01", "02"], "town": ["a", "b", "c"]}),
        "places_2020": pd.DataFrame({"place": ["p1", "p2"]}),
    }
    seen = {}

    def stub(folder, raw, **kw):
        seen["folder"] = folder
        return written

    monkeypatch.setattr(pack, "add_tract_crosswalks", stub)
    assert cli.tract_crosswalks("vt", tmp_path / "raw", tmp_path / "packs") == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["tract_town: 3 tract pieces, 2 tracts", "places_2020: 2 rows"]
    assert seen["folder"] == tmp_path / "packs" / "VT"


def test_nothing_written_exits_1_with_a_message(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(pack, "add_tract_crosswalks", lambda folder, raw, **kw: {})
    assert cli.tract_crosswalks("pa", tmp_path, tmp_path) == 1
    err = capsys.readouterr().err
    assert "tract-crosswalks: PA needs no crosswalk; nothing written" in err
