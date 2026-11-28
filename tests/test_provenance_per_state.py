"""Per-state provenance: built from the files each pack really used, never from every known table.

Checks, on a Testland-shaped pack and on a synthetic pack folder written here:
only sources with input rows are listed (a state never lists another state's
sources); read dates come from the download log by checksum, else from a date
the file carries, else from the files an index lists; a hand-saved copy shows
"hand-saved, edition X"; a missing date shows "date not recorded", never a
guess and never "not yet fetched"; the state's provenance reply is the pack's
own record; stale download-log entries are found and moved to ``removed``.
"""

from __future__ import annotations

import gzip
import json

import pytest

from tests.test_pack import make_inputs
from visionhousing.api import service
from visionhousing.data import manifest as mf
from visionhousing.data import pack
from visionhousing.law import zone_build
from visionhousing.law import zone_rules as zr


def _log_entry(source: str, path, accessed: str, vintage: str = "v1") -> mf.ManifestEntry:
    url = f"https://x.test/{path.name}"
    return mf.entry_for_file(source, url, path, vintage, accessed=accessed)


def _write_log(tmp_path, entries) -> object:
    log = tmp_path / "manifest.json"
    mf.save_manifest(entries, log)
    return log


def test_full_build_lists_only_the_sources_its_files_came_from(tmp_path):
    inputs = make_inputs(tmp_path)
    (_sid, extract) = inputs.input_files[0]
    log = _write_log(tmp_path, [_log_entry("tiger_2020_tabblock", extract, "2026-11-20T08:00:00")])
    report = pack.write_pack(inputs, tmp_path / "packs", manifest=log)
    data = json.loads((report.folder / "pack_manifest.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in data["provenance"]] == ["tiger_2020_tabblock"]
    (row,) = data["inputs"]
    assert row["accessed"] == "2026-11-20" and row["vintage"] == "v1"
    assert data["provenance"][0]["access_date"] == "2026-11-20"
    # Without a log the date is not guessed.
    bare = pack.write_pack(make_inputs(tmp_path), tmp_path / "bare", manifest=None)
    prov = json.loads((bare.folder / "pack_manifest.json").read_text(encoding="utf-8"))
    assert prov["provenance"][0]["access_date"] == mf.DATE_NOT_RECORDED


def _synthetic_pack(tmp_path):
    """A built Testland-shaped pack plus a cache holding one file of each kind."""
    inputs = make_inputs(tmp_path)
    report = pack.write_pack(inputs, tmp_path / "packs", manifest=None)
    cache = inputs.cache
    logged = cache / "jobs" / "lodes.csv"
    logged.parent.mkdir(parents=True)
    logged.write_text("geoid,jobs\n1,2\n", encoding="utf-8")
    note = cache / "transit" / "gtfs_1_note.json"
    note.parent.mkdir(parents=True)
    note.write_text(json.dumps({"fetched_on": "2026-11-22", "stops": 3}), encoding="utf-8")
    tile = cache / "osm" / "tile.json.gz"
    tile.parent.mkdir(parents=True)
    with gzip.open(tile, "wt") as fh:
        fh.write("{}")
    index = cache / "osm" / "tiles_index.csv"
    index.write_text(f"file,sha256\nosm/tile.json.gz,{pack.sha256_file(tile)}\n", "utf-8")
    hand = cache / "local" / "ma" / "ma_adu_survey.csv"
    hand.parent.mkdir(parents=True)
    hand.write_text("town,adus\nA,1\n", encoding="utf-8")
    hand.with_name(hand.name + ".source.json").write_text(
        json.dumps({"route": "hand_saved", "as_of": "2026-08-12", "fetched_on": "2026-11-24"}),
        encoding="utf-8",
    )
    undated = cache / "afford" / "chas.csv"
    undated.parent.mkdir(parents=True)
    undated.write_text("geoid,x\n1,2\n", encoding="utf-8")
    log = _write_log(
        tmp_path,
        [
            _log_entry("lodes_wac", logged, "2026-11-21T01:00:00", "LODES 8, 2024"),
            _log_entry("osm_overpass_walk", tile, "2026-11-23T01:00:00"),
            _log_entry("tiger_2020_tabblock", inputs.input_files[0][1], "2026-11-19T01:00:00"),
        ],
    )
    files = {
        "lodes_wac": logged,
        "gtfs_agency_feeds": note,
        "osm_overpass_walk": index,
        "ma_adu_survey_file": hand,
        "hud_chas": undated,
    }
    return report.folder, cache, log, files


def test_add_on_step_dates_every_kind_of_input(tmp_path):
    folder, cache, log, files = _synthetic_pack(tmp_path)
    pack._rewrite(folder, cache, {}, list(files.items()), manifest=log)
    data = json.loads((folder / "pack_manifest.json").read_text(encoding="utf-8"))
    by_source = {r["source"]: r for r in data["inputs"]}
    assert by_source["lodes_wac"]["accessed"] == "2026-11-21"
    assert by_source["lodes_wac"]["vintage"] == "LODES 8, 2024"
    assert by_source["gtfs_agency_feeds"]["accessed"] == "2026-11-22"  # the note's own date
    assert by_source["osm_overpass_walk"]["accessed"] == "2026-11-23"  # from the files listed
    assert by_source["ma_adu_survey_file"]["route"] == mf.HAND_SAVED
    assert by_source["hud_chas"]["accessed"] is None
    # The full build had no log; this step's log fills the older row by its checksum.
    assert by_source["tiger_2020_tabblock"]["accessed"] == "2026-11-19"
    prov = {r["id"]: r["access_date"] for r in data["provenance"]}
    assert prov == {
        "tiger_2020_tabblock": "2026-11-19",
        "lodes_wac": "2026-11-21",
        "hud_chas": mf.DATE_NOT_RECORDED,
        "gtfs_agency_feeds": "2026-11-22",
        "osm_overpass_walk": "2026-11-23",
        "ma_adu_survey_file": "hand-saved, edition 2026-08-12",
    }
    assert set(prov) == {r["source"] for r in data["inputs"]}  # nothing unused is listed
    assert mf.NOT_FETCHED not in prov.values()


def test_the_state_reply_is_the_packs_own_record(tmp_path):
    folder, cache, log, files = _synthetic_pack(tmp_path)
    pack._rewrite(folder, cache, {}, list(files.items()), manifest=log)
    out = service.provenance(folder)
    assert out["basis"] == "pack"
    ids = [r["id"] for r in out["sources"]]
    assert set(ids) == {"tiger_2020_tabblock", *files}
    assert not any(i.startswith(("phl_", "pgh_", "alle_")) for i in ids)
    lodes = next(r for r in out["sources"] if r["id"] == "lodes_wac")
    (f,) = lodes["files"]
    assert f["file"] == "jobs/lodes.csv" and len(f["sha256"]) == 64
    assert f["accessed"] == "2026-11-21"
    assert {"source", "version", "access_date", "licence", "cleaning", "limits"} <= set(lodes)
    assert out["pack"]["pack_hash"]
    # No pack folder (or one without inputs): the machine-wide registry list.
    assert service.provenance(None)["basis"] == "registry"
    assert service.provenance(tmp_path / "none")["basis"] == "registry"


def test_pack_provenance_orders_by_registry_and_keeps_unknown_ids_last():
    rows = mf.pack_provenance(
        [
            {"source": "zz_unknown", "file": "a", "accessed": None},
            {"source": "freddie_pmms", "file": "b", "accessed": "2026-11-01"},
            {"source": "freddie_pmms", "file": "c", "accessed": "2026-11-05T00:00:00"},
            {"source": "hud_chas", "file": "assumptions/x.yaml", "route": mf.HAND_READ},
            {"source": "ma_3a_categories", "file": "d", "route": mf.HAND_SAVED, "edition": ""},
        ],
        with_files=True,
    )
    by = {r["id"]: r for r in rows}
    assert rows[-1]["id"] == "zz_unknown" and by["zz_unknown"]["access_date"] == "date not recorded"
    assert by["freddie_pmms"]["access_date"] == "2026-11-05"
    assert [f["file"] for f in by["freddie_pmms"]["files"]] == ["b", "c"]
    assert by["hud_chas"]["access_date"] == "read by hand; dates in assumptions/x.yaml"
    assert by["ma_3a_categories"]["access_date"] == "hand-saved, edition unknown"


def test_zone_tables_get_input_rows():
    settings = zr.load_settings()
    files = zone_build._input_files(pack.mf.ROOT / "data" / "raw", settings, "42")
    sources = {sid for sid, _ in files}
    assert {"phl_zoning_base", "pgh_zoning", "tiger_2020_tabblock_shapes"} <= sources
    assert "census_baf_2020_mcd" in sources
    assert set(zone_build.TABLES["zone_rule"]["sources"]) <= sources
    assert zr.RULES_PATH.is_relative_to(mf.ROOT / "assumptions")  # so it is marked hand-read


def test_stale_log_entries_are_found_and_moved_to_removed(tmp_path):
    root = tmp_path / "repo"
    raw = root / "data" / "raw" / "local" / "ma"
    raw.mkdir(parents=True)
    kept = raw / "mbta3a_districts.geojson.gz"
    kept.write_bytes(b"atlas")
    gone = raw / "mbta3a_categories.csv"
    gone.write_bytes(b"list")
    log = root / "data" / "manifest.json"
    entries = [
        mf.entry_for_file("massgis_mbta3a_atlas", "https://x.test/a", kept, "v", root=root),
        mf.entry_for_file("ma_3a_categories", "https://x.test/c", gone, "v", root=root),
        mf.entry_for_file("massgis_mbta3a_parcels", "https://x.test/p", kept, "v"),  # bare name
    ]
    mf.save_manifest(entries, log)
    gone.unlink()
    dry = mf.prune_missing(log, root)
    assert [e.id for e in dry] == ["ma_3a_categories"]
    assert len(mf.load_manifest(log)) == 3  # a dry run changes nothing
    mf.prune_missing(log, root, write=True, today="2026-11-27")
    assert {e.id for e in mf.load_manifest(log)} == {
        "massgis_mbta3a_atlas",
        "massgis_mbta3a_parcels",
    }
    (note,) = mf.load_removed(log)
    assert note["id"] == "ma_3a_categories" and note["removed_on"] == "2026-11-27"
    assert note["reason"]
    # Recording a later download keeps the note.
    mf.record(mf.entry_for_file("x_new", "https://x.test/n", kept, "v", root=root), log)
    assert [n["id"] for n in mf.load_removed(log)] == ["ma_3a_categories"]


def test_prune_refuses_without_the_raw_cache(tmp_path):
    with pytest.raises(mf.ManifestError, match="mounted"):
        mf.stale_entries([], tmp_path)


def test_feed_licence_notices_travel_with_the_schedule_source():
    rows = [{"id": "gtfs_agency_feeds"}, {"id": "ntm_stops"}]
    service._feed_notices(rows, "PA")
    notices = rows[0].get("notices") or []
    erie = [n for n in notices if "EMTA" in n["agency"]]
    assert erie and erie[0]["notice"].startswith("Reproduced with permission")
    assert "notices" not in rows[1]
