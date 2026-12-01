"""The static site's size limits and the per-state budget of ``export-static``.

A new state is exported with its own budget (``--state-budget-mb``): over it, that state
alone walks the existing drop order, so a state already in the folder loses nothing to
make room for it. The folder-wide limits still apply on top.
"""

from __future__ import annotations

import json

import pytest

import visionhousing.export_static as es
from visionhousing.export_static import (
    GZIP_LIMIT_BYTES,
    SIZE_LIMIT_BYTES,
    export_static,
    folder_size,
    read_saved,
    state_over_budget,
)

DRAWS = 100


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    return tmp_path_factory.mktemp("packs")


def test_folder_limits_are_the_wider_seven_state_limits():
    """128 MiB uncompressed and 20 MiB compressed (seven states; the host is not the limit)."""
    assert SIZE_LIMIT_BYTES == 128 * 1024 * 1024
    assert GZIP_LIMIT_BYTES == 20 * 1024 * 1024


def test_the_new_states_budget_is_a_setting():
    """24 MiB for Ohio, North Carolina and Michigan, read from assumptions/static_site.yaml."""
    assert es.state_budget_for("NC") == es.state_budget_for("oh") == es.state_budget_for("MI") == 24
    for code in ("PA", "VT", "MA", "WY", "TL"):
        assert es.state_budget_for(code) is None, code


def test_state_budget_counts_only_that_state_folder(tmp_path):
    (tmp_path / "XX").mkdir()
    (tmp_path / "XX" / "a.json").write_bytes(b"x" * 3000)
    (tmp_path / "YY").mkdir()
    (tmp_path / "YY" / "b.json").write_bytes(b"y" * 10)
    assert state_over_budget(tmp_path, "YY", None) == ""  # no budget: never over
    assert state_over_budget(tmp_path, "YY", 1000 / 2**20) == ""  # XX's 3,000 B not counted
    assert "YY" in state_over_budget(tmp_path, "YY", 5 / 2**20)


def test_state_budget_words_and_threshold(tmp_path):
    (tmp_path / "YY").mkdir()
    (tmp_path / "YY" / "b.json").write_bytes(b"y" * 2048)
    limit_mb = 2048 / 2**20
    assert state_over_budget(tmp_path, "YY", limit_mb) == ""
    why = state_over_budget(tmp_path, "YY", (2048 - 1) / 2**20)
    assert "YY" in why and "state budget" in why
    assert state_over_budget(tmp_path, "ZZ", 1.0) == ""  # no folder, nothing over


def test_without_a_state_budget_nothing_changes(tmp_path, packs):
    """Default (no state budget): the export behaves exactly as before."""
    out = tmp_path / "data"
    report = export_static("TL", out, packs_dir=packs, draws=DRAWS, tracts="no", explain="no",
                           comparisons=False)  # fmt: skip
    assert not any("state budget" in n for n in report.notes)
    index = read_saved(out / "TL" / "index.json")
    assert "package" in index["hearing_briefs"]


def test_over_its_state_budget_a_state_walks_the_drop_order(tmp_path, packs):
    """Over its own budget the state drops context, then extra briefs; another state keeps all."""
    out = tmp_path / "data"
    other = out / "QQ"
    other.mkdir(parents=True)
    big = json.dumps({"keep": "x" * 200_000}).encode()
    (other / "index.json").write_bytes(big)
    report = export_static("TL", out, packs_dir=packs, draws=DRAWS, tracts="no", explain="no",
                           comparisons=False, law_changes=True, state_budget_mb=1e-3)  # fmt: skip
    notes = report.notes
    ctx = [i for i, n in enumerate(notes) if n.startswith("context left to the local app")]
    briefs = next(i for i, n in enumerate(notes) if n.startswith("hearing briefs kept"))
    assert all(i < briefs for i in ctx)
    assert any("state budget" in n for n in notes)
    index = read_saved(out / "TL" / "index.json")
    assert set(index["hearing_briefs"]) <= {"package", *es.BENCHMARK_PACKAGE}
    assert (other / "index.json").read_bytes() == big  # the other state lost nothing
    assert any("over the state budget limit" in n for n in notes)  # still over: said plainly
    assert report.over_budget and "state budget" in report.over_budget[0]  # and flagged
    assert report.total == folder_size(out) - len(big)


def test_a_state_within_its_budget_keeps_everything(tmp_path, packs):
    out = tmp_path / "data"
    report = export_static("TL", out, packs_dir=packs, draws=DRAWS, tracts="no", explain="no",
                           comparisons=False, state_budget_mb=500.0)  # fmt: skip
    assert not any("state budget" in n for n in report.notes)
    assert report.over_budget == []


def test_cli_exits_non_zero_when_a_state_or_the_folder_is_over(monkeypatch, tmp_path, capsys):
    from visionhousing import cli

    def over(state, out, **kw):
        rep = es.ExportReport(state.upper(), out)
        rep.over_budget.append("NC is 25.0 MB, over its 24 MB state budget")
        return rep

    monkeypatch.setattr(es, "export_static", over)
    rc = cli.main(["export-static", "--state", "NC", "--out", str(tmp_path / "d")])
    assert rc == 3
    assert "over budget" in capsys.readouterr().err

    def fits(state, out, **kw):
        return es.ExportReport(state.upper(), out)

    monkeypatch.setattr(es, "export_static", fits)
    assert cli.main(["export-static", "--state", "NC", "--out", str(tmp_path / "d")]) == 0


def test_cli_passes_the_state_budget(monkeypatch, tmp_path):
    from visionhousing import cli

    seen = {}

    def fake(state, out, **kw):
        seen.update(kw)
        return es.ExportReport(state.upper(), out)

    monkeypatch.setattr(es, "export_static", fake)
    rc = cli.main(["export-static", "--state", "TL", "--out", str(tmp_path / "d"),
                   "--state-budget-mb", "16", "--tracts", "no"])  # fmt: skip
    assert rc == 0
    assert seen["state_budget_mb"] == 16.0
    seen.clear()
    cli.main(["export-static", "--state", "TL", "--out", str(tmp_path / "d")])
    assert seen["state_budget_mb"] is None
