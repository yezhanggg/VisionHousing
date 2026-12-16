"""Overture road segments turned into Overpass-shaped walking tiles (offline).

- segments become nodes and ways, and the filters match the Overpass query;
- the same street grid gives the same network from either source;
- the bucket is read by plain byte-range requests: one request per row group, the
  footer read once and cached, the bucket's listing read page by page;
- a missing tile without pyarrow stops with a plain message; a cached tile is reused;
- each state's walkshed tables name the source they were read from, and the build
  check keeps a state whose walk network is far smaller than its circles out.
"""

from __future__ import annotations

import gzip
import io
import json
import struct
import sys
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest

from visionhousing.data import pack
from visionhousing.data.registry import load_registry
from visionhousing.data.sources import osm, overture
from visionhousing.features import transit_walk as walk_fx
from visionhousing.features import walkshed as ws

RULES = {
    "exclude_class": ["motorway"],
    "exclude_flags": ["is_under_construction"],
    "keep_datasets": ["OpenStreetMap"],
    "release": "test",
    "bucket": "overturemaps-us-west-2",
    "region": "us-west-2",
}
OSM_SRC = [{"dataset": "OpenStreetMap", "record_id": "w1@1"}]


def wkb(points: list[tuple[float, float]]) -> bytes:
    """A little-endian 2D WKB LineString of ``(lon, lat)`` points."""
    flat = [c for p in points for c in p]
    return struct.pack(f"<BII{len(flat)}d", 1, 2, len(points), *flat)


def seg(sid: str, pts, cls="residential", access=None, flags=None, sources=None, subtype="road"):
    return {
        "id": sid, "subtype": subtype, "class": cls, "access_restrictions": access,
        "road_flags": flags, "sources": OSM_SRC if sources is None else sources,
        "geometry": wkb(pts),
    }  # fmt: skip


def test_wkb_both_byte_orders() -> None:
    pts = [(-75.1, 40.0), (-75.0, 40.1)]
    assert overture.parse_wkb_line(wkb(pts)) == pts
    big = struct.pack(">BII4d", 0, 2, 2, -75.1, 40.0, -75.0, 40.1)
    assert overture.parse_wkb_line(big) == pts
    point = struct.pack("<BI2d", 1, 1, -75.0, 40.0)
    assert overture.parse_wkb_line(point) == []


def test_segments_meeting_at_a_point_share_a_node() -> None:
    a = seg("a", [(-75.0, 40.0), (-75.001, 40.0)])
    b = seg("b", [(-75.001, 40.0), (-75.002, 40.0)])
    ans = overture.segment_elements([a, b], RULES)
    ways = osm.parse_overpass([ans])
    assert len(ways.node_id) == 3 and len(ways.ways) == 2
    net = ws.build_network(*ws.project(ways.lat, ways.lon, 40.0, -75.0), ways.ways)
    assert net.n_nodes == 3 and len(net.u) == 2
    assert ws.component_lengths(net).max() == pytest.approx(net.length.sum())


def test_filters_match_the_overpass_query() -> None:
    line = [(-75.0, 40.0), (-75.001, 40.0)]
    rows = [
        seg("keep", line),
        seg("motorway", line, cls="motorway"),
        seg("rail", line, subtype="rail"),
        seg("tomtom", line, sources=[{"dataset": "TomTom"}]),
        seg("no", line, access=[{"access_type": "denied", "when": None, "between": None}]),
        seg("private", line, access=[
            {"access_type": "allowed", "when": {"recognized": ["as_private"]}, "between": None}
        ]),
        seg("foot_no", line, access=[
            {"access_type": "denied", "when": {"mode": ["foot", "bicycle"]}, "between": None}
        ]),
        seg("built", line, flags=[{"values": ["is_under_construction"], "between": None}]),
        # Not closed to walkers: one-way for cars, no motor vehicles, customers only.
        seg("oneway", line, access=[
            {"access_type": "denied", "when": {"heading": "backward"}, "between": None}
        ]),
        seg("no_cars", line, access=[
            {"access_type": "denied", "when": {"mode": ["motor_vehicle"]}, "between": None}
        ]),
        seg("customers", line, access=[
            {"access_type": "allowed", "when": {"using": ["as_customer"]}, "between": None}
        ]),
    ]  # fmt: skip
    counts = overture.segment_elements(rows, RULES)["counts"]
    assert counts == {"segments": 11, "kept": 4, "not_road": 1, "excluded_class": 1,
                      "not_osm": 1, "closed": 4, "part_closed": 0}  # fmt: skip


def test_part_closed_is_cut_out() -> None:
    # 1 km street, middle half private: two open pieces of about 250 m each.
    pts = [(-75.0, 40.0), (-75.0 + 1000 / (111_320 * np.cos(np.radians(40))), 40.0)]
    row = seg("p", pts, access=[
        {"access_type": "denied", "when": None, "between": [0.25, 0.75]}
    ])  # fmt: skip
    ans = overture.segment_elements([row], RULES)
    ways = osm.parse_overpass([ans])
    assert len(ways.ways) == 2
    net = ws.build_network(*ws.project(ways.lat, ways.lon, 40.0, -75.0), ways.ways)
    assert sorted(net.length.round(0)) == pytest.approx([250, 250], abs=2)


def test_same_streets_same_network_as_overpass() -> None:
    """A small grid as an Overpass answer and as Overture segments gives the same edges."""
    lon = [-75.0 + i * 0.001 for i in range(4)]
    lat = [40.0 + j * 0.001 for j in range(4)]
    nid = {(i, j): 100 + 10 * i + j for i in range(4) for j in range(4)}
    elements = [{"type": "node", "id": nid[i, j], "lat": lat[j], "lon": lon[i]}
                for i in range(4) for j in range(4)]  # fmt: skip
    rows = []
    for j in range(4):  # east-west streets as one OSM way, split at every crossing in Overture
        elements.append({"type": "way", "id": 1 + j, "nodes": [nid[i, j] for i in range(4)]})
        rows += [seg(f"ew{j}{i}", [(lon[i], lat[j]), (lon[i + 1], lat[j])]) for i in range(3)]
    for i in range(4):
        elements.append({"type": "way", "id": 10 + i, "nodes": [nid[i, j] for j in range(4)]})
        rows += [seg(f"ns{i}{j}", [(lon[i], lat[j]), (lon[i], lat[j + 1])]) for j in range(3)]
    a = osm.parse_overpass([{"elements": elements}])
    b = osm.parse_overpass([overture.segment_elements(rows, RULES)])
    na = ws.build_network(*ws.project(a.lat, a.lon, 40.0, -75.0), a.ways)
    nb = ws.build_network(*ws.project(b.lat, b.lon, 40.0, -75.0), b.ways)
    assert (na.n_nodes, len(na.u)) == (nb.n_nodes, len(nb.u)) == (16, 24)
    assert na.length.sum() == pytest.approx(nb.length.sum(), rel=1e-9)


# ---------------------------------------------------------------- reading the bucket


class _Resp(io.BytesIO):
    status = 206
    headers: ClassVar[dict] = {}


class _Bucket:
    """A fake download client over one in-memory file; records every range asked for."""

    def __init__(self, data: bytes, pages: list[bytes] | None = None) -> None:
        self.data = data
        self.pages = list(pages or [])
        self.ranges: list[tuple[int, int]] = []
        self.listings: list[dict] = []

    def open(self, url, params=None, *, method="GET", headers=None, ok=(200,)):
        first, last = headers["Range"].removeprefix("bytes=").split("-")
        self.ranges.append((int(first), int(last) + 1))
        return _Resp(self.data[int(first) : int(last) + 1])

    def get_bytes(self, url, params=None):
        self.listings.append(dict(params or {}))
        return self.pages.pop(0)


def test_range_file_reads_held_spans_without_asking_again() -> None:
    data = bytes(range(256)) * 40
    bucket = _Bucket(data)
    f = overture.RangeFile(lambda a, b: overture._read_range(bucket, "u", a, b), len(data))
    f.hold(1000, 3000)
    f.seek(1500)
    assert f.read(100) == data[1500:1600]
    assert bucket.ranges == [(1000, 3000)]
    f.seek(-10, io.SEEK_END)
    assert f.read() == data[-10:]
    assert bucket.ranges == [(1000, 3000), (len(data) - 10, len(data))]
    assert f.tell() == len(data)


def test_footer_is_read_once_and_kept(tmp_path) -> None:
    body = b"PAR1" + b"x" * 100_000
    meta = b"m" * 70_000  # a footer longer than the first read
    data = body + meta + struct.pack("<I", len(meta)) + b"PAR1"
    bucket = _Bucket(data)
    tail = overture._footer(
        bucket, tmp_path, RULES, "overturemaps-us-west-2/a/f.parquet", len(data)
    )
    assert tail == data[-(len(meta) + 8) :]
    assert len(bucket.ranges) == 2  # the first 64 KB, then the whole footer
    again = overture._footer(_Bucket(b""), tmp_path, RULES, "x/f.parquet", len(data))
    assert again == tail  # from the cache: no request


def test_listing_is_read_page_by_page() -> None:
    ns = 'xmlns="http://s3.amazonaws.com/doc/2006-03-01/"'
    page1 = (f"<ListBucketResult {ns}><IsTruncated>true</IsTruncated>"
             "<NextContinuationToken>t2</NextContinuationToken>"
             "<Contents><Key>release/test/theme=transportation/type=segment/b.parquet</Key>"
             "<Size>20</Size></Contents></ListBucketResult>").encode()  # fmt: skip
    page2 = (f"<ListBucketResult {ns}><IsTruncated>false</IsTruncated>"
             "<Contents><Key>release/test/theme=transportation/type=segment/a.parquet</Key>"
             "<Size>10</Size></Contents><Contents><Key>release/test/_SUCCESS</Key>"
             "<Size>0</Size></Contents></ListBucketResult>").encode()  # fmt: skip
    bucket = _Bucket(b"", [page1, page2])
    files = overture.list_segment_files(bucket, RULES)
    prefix = "overturemaps-us-west-2/release/test/theme=transportation/type=segment/"
    assert files == [(prefix + "a.parquet", 10), (prefix + "b.parquet", 20)]
    assert bucket.listings[1]["continuation-token"] == "t2"
    assert overture.bucket_url(RULES, prefix + "a.parquet") == (
        "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
        "release/test/theme=transportation/type=segment/a.parquet"
    )


def test_cached_tile_is_reused_without_reading(tmp_path) -> None:
    path = tmp_path / "overture" / "test" / "tiles_0.1" / "400_-750.json.gz"
    path.parent.mkdir(parents=True)
    with gzip.open(path, "wt") as fh:
        json.dump({"elements": []}, fh)
    got, failed = overture.fetch_tiles([(400, -750)], tmp_path, RULES, manifest=None)
    assert got == [path] and failed == []


def test_a_missing_tile_without_pyarrow_stops_with_a_plain_message(tmp_path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", None)
    with pytest.raises(RuntimeError, match="uv run --with pyarrow"):
        overture.fetch_tiles([(400, -750)], tmp_path, RULES, client=_Bucket(b""), manifest=None)


# ---------------------------------------------------------------- which source, and the check


def test_each_state_names_the_network_it_was_read_from() -> None:
    rules = walk_fx.load_rules()
    listed = set(rules["overture"]["states"])
    assert {"OH", "NC", "MI", "OR", "WA"} <= listed
    assert walk_fx.network_source("OH") == overture.SOURCE
    assert walk_fx.network_source("pa") == osm.SOURCE
    ids = walk_fx.with_network_source(("osm_overpass_walk", "gtfs_agency_feeds"), "OR")
    assert ids == (overture.SOURCE, "gtfs_agency_feeds")
    assert walk_fx.with_network_source(("gtfs_agency_feeds",), "OR") == ("gtfs_agency_feeds",)
    for table in walk_fx.TABLES:
        assert overture.SOURCE in pack._state_column_sources(table, None, "WA")
        assert osm.SOURCE not in pack._state_column_sources(table, None, "WA")
        assert osm.SOURCE in pack._state_column_sources(table, None, "VT")


def test_the_source_is_registered_with_its_licence() -> None:
    src = load_registry()[overture.SOURCE]
    assert "ODbL" in src.licence and "Overture Maps Foundation" in src.licence
    assert src.url_pattern.startswith("https://overturemaps-us-west-2.")
    assert "robots" in str(src.notes).lower()


def _tracts(network: float, straight: float) -> pd.DataFrame:
    return pd.DataFrame(
        {"geoid": ["1", "2"], "network_acres_0_50mi": [network / 2] * 2,
         "straight_acres_0_50mi": [straight / 2] * 2}
    )  # fmt: skip


def test_build_check_keeps_a_thin_network_out() -> None:
    rules = walk_fx.load_rules()
    floor = float(rules["network"]["check"]["min_network_share"])
    share, ok = walk_fx.walk_check(_tracts(70.0, 100.0), rules)
    assert share == pytest.approx(0.7) and ok
    share, ok = walk_fx.walk_check(_tracts(46.0, 100.0), rules)
    assert share == pytest.approx(0.46) and not ok and share < floor
    share, ok = walk_fx.walk_check(_tracts(0.0, 0.0), rules)
    assert ok  # no major stop: nothing to check
    assert "ME" in rules["network"]["check"]["failed"]
