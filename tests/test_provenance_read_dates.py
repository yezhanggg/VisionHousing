"""The machine-wide source list dates a source from the built packs and context layers.

A source the download log has no line for can still have been read: the pack's own
manifest records each input's read date, and a context layer's manifest lists the
sources it was built from. The all-sources list then shows that date instead of
"not yet fetched". A source no build used stays "not yet fetched". No network.
"""

from __future__ import annotations

import json

from visionhousing.data import manifest as m
from visionhousing.data.registry import load_registry


def _write(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_built_read_dates_come_from_pack_inputs_and_context_manifests(tmp_path):
    _write(
        tmp_path / "packs" / "AA" / "pack_manifest.json",
        {
            "inputs": [
                {"source": "fema_nfhl", "file": "a", "accessed": "2026-11-20"},
                {"source": "fema_nfhl", "file": "b", "accessed": "2026-11-24T03:00:00+00:00"},
                {"source": "ma_hand", "file": "c", "route": m.HAND_SAVED, "edition": "x"},
            ]
        },
    )
    _write(
        tmp_path / "context" / "AA" / "context_manifest.json",
        {"built_on": "2026-11-28", "sources": ["usa_structures", "fema_nfhl"]},
    )
    dates = m.built_read_dates(tmp_path / "packs", tmp_path / "context")
    assert dates["fema_nfhl"] == "2026-11-24"  # the pack's own read date wins
    assert dates["usa_structures"] == (
        "used in the context build of 2026-11-28 (read date not recorded)"
    )
    assert "ma_hand" not in dates  # a hand-saved copy lends no read date
    assert m.built_read_dates(tmp_path / "none", tmp_path / "none") == {}


def test_the_all_sources_list_uses_them_only_when_the_log_has_no_line(tmp_path):
    sources = load_registry()
    first, second, third = list(sources)[:3]
    f = tmp_path / "x.txt"
    f.write_bytes(b"x")
    log = [
        m.entry_for_file(first, "https://x.test/1", f, "1", accessed="2026-11-22T01:00:00+00:00")
    ]
    rows = m.provenance_rows(sources, log, read_dates={first: "2026-11-01", second: "2026-11-25"})
    by_id = {r.id: r.access_date for r in rows}
    assert by_id[first] == "2026-11-22"  # the download log comes first
    assert by_id[second] == "2026-11-25"
    assert by_id[third] == m.NOT_FETCHED
    # With an explicit log and no dates given, nothing is read from the machine.
    assert {r.id: r.access_date for r in m.provenance_rows(sources, log)}[second] == m.NOT_FETCHED


def test_a_checked_source_with_no_download_says_so_instead_of_not_yet_fetched(monkeypatch):
    sources = load_registry()
    checked = next(s for s in sources.values() if s.checked_on is not None)
    unchecked = [s.id for s in sources.values() if s.checked_on is None]
    monkeypatch.setattr(m, "load_manifest", lambda *a, **k: [])
    monkeypatch.setattr(m, "built_read_dates", lambda *a, **k: {})
    by_id = {r.id: r.access_date for r in m.provenance_rows(sources)}
    assert by_id[checked.id] == m.CHECKED_ONLY.format(checked.checked_on.isoformat())
    assert all(by_id[i] == m.NOT_FETCHED for i in unchecked)
    # A build's own read date still wins over the check date.
    monkeypatch.setattr(m, "built_read_dates", lambda *a, **k: {checked.id: "2026-11-24"})
    assert {r.id: r.access_date for r in m.provenance_rows(sources)}[checked.id] == "2026-11-24"
