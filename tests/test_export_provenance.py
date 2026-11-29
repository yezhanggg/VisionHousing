"""The static site's source list: a cut-out file is named by its publisher's file name.

A download step that keeps only part of a publisher's file (one state's rows, the rows of
the tables used) saves it as the publisher's name plus a suffix. The saved
``provenance.json`` writes the publisher's name and the suffix as ``part``, keeps the
checksum, and the export refuses a source list the secret scan would flag.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from visionhousing import export_static as ex
from visionhousing.data.registry import load_registry

# Built in pieces so this file never holds the joined names the secret scan flags.
SHELLS = "ACS20245YR_" + "Table_Shells"
JOINED = "acs/2024/" + SHELLS + "_profile" + "_subset.txt"
SUBSET = "acs/2024/" + SHELLS + "_subset.txt"
PUBLISHED = "acs/2024/" + SHELLS + ".txt"


def reply(files: list[dict], source: str = "acs5_table_shells") -> bytes:
    """A pack-basis ``/provenance`` reply with one source row."""
    body = {"basis": "pack", "sources": [{"id": source, "source": "x", "files": files}]}
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


def files_of(data: bytes) -> list[dict]:
    return json.loads(data)["sources"][0]["files"]


def test_a_cut_out_file_is_named_by_the_publishers_file_and_part():
    entry = {"file": JOINED, "sha256": "ab" * 32, "accessed": "2026-11-24", "vintage": "2024"}
    out = files_of(ex.published_provenance(reply([entry, {**entry, "file": SUBSET}])))
    assert out[0] == {"file": PUBLISHED, "part": "profile_subset", **{
        k: v for k, v in entry.items() if k != "file"
    }}  # fmt: skip
    assert out[1]["file"] == PUBLISHED and out[1]["part"] == "subset"
    # The original name is the publisher's stem, "_", the part and the extension.
    stem, ext = PUBLISHED.rsplit(".", 1)
    assert f"{stem}_{out[0]['part']}.{ext}" == JOINED


def test_state_subsets_of_other_sources_follow_the_same_rule():
    registry = load_registry()
    out = files_of(ex.published_provenance(reply([{"file": "prices/hpi_at_tract_42.csv"}],
                                                 "fhfa_hpi_tract"), registry))  # fmt: skip
    assert out == [{"file": "prices/hpi_at_tract.csv", "part": "42"}]


def test_other_files_and_lists_without_files_are_unchanged_byte_for_byte():
    plain = reply([{"file": PUBLISHED, "sha256": "cd" * 32}])
    assert ex.published_provenance(plain) == plain
    other = reply([{"file": "permits/co2024a.txt"}], "bps_county_annual")
    assert ex.published_provenance(other) == other
    unknown = reply([{"file": JOINED}], "not_a_registered_source")
    assert ex.published_provenance(unknown) == unknown
    registry_basis = json.dumps({"basis": "registry", "sources": [{"id": "x"}]}).encode()
    assert ex.published_provenance(registry_basis) == registry_basis


def test_the_rule_is_idempotent():
    once = ex.published_provenance(reply([{"file": JOINED}]))
    assert ex.published_provenance(once) == once


def test_the_joined_name_trips_the_scan_and_the_published_form_does_not():
    with pytest.raises(ex.ExportError, match="secret scan"):
        ex.check_secret_scan("PA/provenance.json", reply([{"file": JOINED}]))
    ex.check_secret_scan("PA/provenance.json", ex.published_provenance(reply([{"file": JOINED}])))


def test_a_planted_key_in_a_file_value_still_fails():
    key = "AKIA" + "Q" * 16
    with pytest.raises(ex.ExportError, match="cloud access key id"):
        ex.check_secret_scan("PA/provenance.json", reply([{"file": f"acs/{key}.txt"}]))


def test_rewrite_provenance_changes_only_that_file(tmp_path: Path):
    folder = tmp_path / "PA"
    folder.mkdir()
    (folder / "provenance.json").write_bytes(reply([{"file": JOINED, "sha256": "ef" * 32}]))
    (folder / "index.json").write_text("{}", encoding="utf-8")
    assert ex.rewrite_provenance(tmp_path, "pa") is True
    out = files_of((folder / "provenance.json").read_bytes())
    assert out == [{"file": PUBLISHED, "part": "profile_subset", "sha256": "ef" * 32}]
    assert (folder / "index.json").read_text(encoding="utf-8") == "{}"
    assert sorted(p.name for p in folder.iterdir()) == ["index.json", "provenance.json"]
    assert ex.rewrite_provenance(tmp_path, "PA") is False


def test_rewrite_provenance_refuses_a_list_the_scan_flags(tmp_path: Path):
    folder = tmp_path / "PA"
    folder.mkdir()
    bad = reply([{"file": "acs/" + "AKIA" + "Q" * 16 + ".txt"}])
    (folder / "provenance.json").write_bytes(bad)
    with pytest.raises(ex.ExportError):
        ex.rewrite_provenance(tmp_path, "PA")
    assert (folder / "provenance.json").read_bytes() == bad


def test_the_export_stops_before_removing_an_earlier_export(tmp_path: Path, monkeypatch):
    out = tmp_path / "data"
    earlier = out / "TL"
    earlier.mkdir(parents=True)
    (earlier / "index.json").write_text('{"earlier": true}', encoding="utf-8")
    planted = reply([{"file": "acs/" + "AKIA" + "Q" * 16 + ".txt"}])
    monkeypatch.setattr(ex, "published_provenance", lambda data, sources=None: planted)
    with pytest.raises(ex.ExportError, match="nothing was written"):
        ex.export_static("TL", out, packs_dir=tmp_path / "packs", draws=10)
    assert (earlier / "index.json").read_text(encoding="utf-8") == '{"earlier": true}'
    assert not (out / "provenance.json").exists()


@pytest.mark.parametrize("state", ["PA", "VT", "MA", "WY"])
def test_the_saved_source_lists_use_the_published_form(state: str):
    path = Path(__file__).resolve().parent.parent / "web" / "public" / "data" / state
    data = (path / "provenance.json").read_bytes()
    assert ex.published_provenance(data) == data
    ex.check_secret_scan(f"{state}/provenance.json", data)
