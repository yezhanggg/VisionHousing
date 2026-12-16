"""OpenStreetMap walking network read from the Overture Maps transportation theme.

Plain-language summary
----------------------
The network walksheds (:mod:`visionhousing.features.walkshed`) need the streets,
sidewalks and paths a person can walk on. Their first source is OpenStreetMap
through the Overpass API (:mod:`visionhousing.data.sources.osm`). The same map
can also be read from the **Overture Maps transportation theme**: road segments
made from OpenStreetMap and published as Parquet files (a column file format)
in a public, keyless cloud bucket, one fixed release at a time. The states
listed under ``overture.states`` in ``assumptions/transit_walk.yaml`` use it.

This module turns Overture road segments into map tiles of the **same shape**
as an Overpass answer (nodes and ways), so the walkshed code reads them with
:func:`visionhousing.data.sources.osm.read_tiles` unchanged.

How it is read
~~~~~~~~~~~~~~
- The release is pinned (``overture.release``).
- Every Parquet file is cut into row groups (blocks of a few thousand road
  segments). The box around each row group is read once from the files' footers
  and kept as an index (``data/raw/overture/<release>/segment_rg_index.csv``).
  A tile reads only the row groups whose box touches it, and only the columns
  needed, so a state is never loaded whole.
- Every read is a plain HTTPS byte-range request through the project's own
  download client (:class:`visionhousing.data.http.HttpClient`): it names this
  tool and keeps the gap between two requests to the bucket that
  ``assumptions/host_policy.yaml`` sets. A file's footer is saved once
  (``footers/``), and each tile is saved once (``tiles_<deg>/``).
- Kept: segments of subtype ``road`` whose every source is OpenStreetMap.
  Dropped, as in the Overpass query: class ``motorway`` (motorways and their
  ramps), parts flagged as under construction, and parts closed to people on
  foot (an access rule that denies everyone or walkers, or allows only private
  users).
- A segment's points become nodes; two segments that end at the same point share
  the node (Overture splits roads where they connect), so a bridge over a street
  stays unconnected, as in OpenStreetMap.

Reading Parquet needs the ``pyarrow`` package, which only this step uses and
which is not installed by ``make setup``: run the step as
``uv run --with pyarrow visionhousing transit-walk --state XX``. Cached tiles
are read without it.

Licence
~~~~~~~
The transportation theme is under the Open Database Licence (ODbL 1.0) and is
made from OpenStreetMap: "© OpenStreetMap contributors, Overture Maps
Foundation". Only segments whose sources are all OpenStreetMap are used. The
tiles stay in the local cache; the pack keeps per-tract acres only.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import itertools
import json
import math
import struct
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from visionhousing.data import manifest as mf
from visionhousing.data.http import FetchError, HttpClient
from visionhousing.data.sources.osm import tile_bbox

__all__ = [
    "SOURCE",
    "RangeFile",
    "bucket_url",
    "closed_ranges",
    "fetch_tiles",
    "list_segment_files",
    "node_id",
    "parse_wkb_line",
    "segment_elements",
]

SOURCE = "overture_transportation_walk"
"""Source registry id of the Overture walking-network tiles."""

COLUMNS = ["id", "subtype", "class", "access_restrictions", "road_flags", "sources", "geometry"]
"""Columns read from the segment files (plus ``bbox``, the segment's box)."""

FOOTER_READ = 64 * 1024
"""Bytes read from a file's end at first: the footer and the tail a Parquet reader asks for."""

PYARROW_NEEDED = (
    "Reading new Overture tiles needs the pyarrow package, which make setup does not "
    "install: run this step as `uv run --with pyarrow visionhousing transit-walk "
    "--state XX`. Tiles already in the cache are read without it."
)


# ---------------------------------------------------------------- segments to ways


def parse_wkb_line(wkb: bytes) -> list[tuple[float, float]]:
    """``(lon, lat)`` points of a 2D WKB LineString (either byte order); else empty."""
    if len(wkb) < 9:
        return []
    order = "<" if wkb[0] == 1 else ">"
    (kind,) = struct.unpack(order + "I", wkb[1:5])
    if kind != 2:
        return []
    (n,) = struct.unpack(order + "I", wkb[5:9])
    vals = struct.unpack(order + f"{2 * n}d", wkb[9 : 9 + 16 * n])
    return list(zip(vals[0::2], vals[1::2], strict=True))


def node_id(lon: float, lat: float) -> int:
    """A node id from the point's position at 1e-7 degree (OpenStreetMap's precision)."""
    la = round(lat * 1e7) + 900_000_000
    lo = round(lon * 1e7) + 1_800_000_000
    return la * 3_600_000_001 + lo


def _way_base(seg_id: str) -> int:
    return int(hashlib.sha1(seg_id.encode(), usedforsecurity=False).hexdigest()[:14], 16) * 16


def _applies_to_walkers(when: Mapping[str, Any] | None, *, private: bool) -> bool:
    """Whether a rule's conditions cover every walker (``private``: only private users)."""
    if not when:
        return not private
    if when.get("heading") or when.get("during") or when.get("using") or when.get("vehicle"):
        return False
    mode = when.get("mode")
    if mode and "foot" not in mode:
        return False
    recognized = when.get("recognized")
    if private:
        return bool(recognized) and list(recognized) == ["as_private"]
    return not recognized


def closed_ranges(
    access: Sequence[Mapping[str, Any]] | None,
    flags: Sequence[Mapping[str, Any]] | None,
    rules: Mapping[str, Any],
) -> list[tuple[float, float]]:
    """Parts of a segment (fractions of its length) that are not walkable.

    Mirrors the Overpass filter: ``foot`` or ``access`` = no or private closes a way
    (a rule that denies everyone or walkers, or allows only private users), and
    ``highway=construction`` is left out (the ``is_under_construction`` flag).
    """
    out: list[tuple[float, float]] = []
    for rule in access or []:
        kind = rule.get("access_type")
        when = rule.get("when")
        if (kind == "denied" and _applies_to_walkers(when, private=False)) or (
            kind == "allowed" and _applies_to_walkers(when, private=True)
        ):
            b = rule.get("between") or [0.0, 1.0]
            out.append((float(b[0]), float(b[1])))
    bad = set(rules.get("exclude_flags", []))
    for f in flags or []:
        if bad & set(f.get("values") or []):
            b = f.get("between") or [0.0, 1.0]
            out.append((float(b[0]), float(b[1])))
    return out


def _open_parts(
    pts: list[tuple[float, float]], closed: list[tuple[float, float]]
) -> list[list[tuple[float, float]]]:
    """The line cut to the parts outside the closed ranges (fractions of planar length)."""
    if not closed:
        return [pts]
    if any(a <= 0.0 and b >= 1.0 for a, b in closed):
        return []
    k = math.cos(math.radians(pts[0][1]))
    seg = [math.hypot((x1 - x0) * k, y1 - y0) for (x0, y0), (x1, y1) in itertools.pairwise(pts)]
    total = sum(seg)
    if total <= 0:
        return []
    # Open intervals = [0, 1] minus the union of the closed ones.
    keep: list[tuple[float, float]] = []
    pos = 0.0
    for a, b in sorted(closed):
        if a > pos:
            keep.append((pos, a))
        pos = max(pos, b)
    if pos < 1.0:
        keep.append((pos, 1.0))
    cum = [0.0]
    for s in seg:
        cum.append(cum[-1] + s / total)

    def at(f: float) -> tuple[float, float]:
        for i in range(len(seg)):
            if cum[i + 1] >= f or i == len(seg) - 1:
                t = 0.0 if seg[i] == 0 else (f - cum[i]) / (cum[i + 1] - cum[i])
                t = min(max(t, 0.0), 1.0)
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]
                return (x0 + t * (x1 - x0), y0 + t * (y1 - y0))
        return pts[-1]

    parts = []
    for a, b in keep:
        if b - a <= 1e-9:
            continue
        inner = [p for p, c in zip(pts, cum, strict=True) if a < c < b]
        part = [at(a), *inner, at(b)]
        if len(part) >= 2:
            parts.append(part)
    return parts


def segment_elements(rows: Iterable[Mapping[str, Any]], rules: Mapping[str, Any]) -> dict[str, Any]:
    """Overpass-shaped ``{"elements": [...]}`` from Overture segment rows.

    ``rows`` are dicts with the :data:`COLUMNS` keys (``geometry`` as WKB bytes);
    ``rules`` is the ``overture`` part of ``assumptions/transit_walk.yaml``.
    Returns nodes and ways plus a ``counts`` dict (segments kept and dropped, by reason).
    """
    nodes: dict[int, tuple[float, float]] = {}
    ways: list[dict[str, Any]] = []
    counts = {"segments": 0, "kept": 0, "not_road": 0, "excluded_class": 0,
              "not_osm": 0, "closed": 0, "part_closed": 0}  # fmt: skip
    excluded = set(rules.get("exclude_class", []))
    datasets = set(rules.get("keep_datasets", ["OpenStreetMap"]))
    for r in rows:
        counts["segments"] += 1
        if r.get("subtype") != "road":
            counts["not_road"] += 1
            continue
        if r.get("class") in excluded:
            counts["excluded_class"] += 1
            continue
        src = r.get("sources") or []
        if not src or any(s.get("dataset") not in datasets for s in src):
            counts["not_osm"] += 1
            continue
        pts = parse_wkb_line(r["geometry"])
        if len(pts) < 2:
            continue
        closed = closed_ranges(r.get("access_restrictions"), r.get("road_flags"), rules)
        parts = _open_parts(pts, closed)
        if not parts:
            counts["closed"] += 1
            continue
        if closed:
            counts["part_closed"] += 1
        counts["kept"] += 1
        base = _way_base(str(r["id"]))
        for k, part in enumerate(parts):
            refs = []
            for lon, lat in part:
                nid = node_id(lon, lat)
                nodes.setdefault(nid, (round(lat, 7), round(lon, 7)))
                refs.append(nid)
            ways.append({"type": "way", "id": base + k, "nodes": refs})
    elements: list[dict[str, Any]] = [
        {"type": "node", "id": i, "lat": la, "lon": lo} for i, (la, lo) in nodes.items()
    ]
    elements.extend(ways)
    return {"elements": elements, "counts": counts}


# ---------------------------------------------------------------- reading the bucket


def bucket_url(rules: Mapping[str, Any], key: str = "") -> str:
    """HTTPS address of the bucket, or of one object in it (``key`` may start with the bucket)."""
    bucket = str(rules["bucket"])
    key = key.split("/", 1)[1] if key.startswith(bucket + "/") else key
    return f"https://{bucket}.s3.{rules.get('region', 'us-west-2')}.amazonaws.com/{key}"


def _prefix(rules: Mapping[str, Any]) -> str:
    return f"release/{rules['release']}/theme=transportation/type=segment/"


def list_segment_files(client: Any, rules: Mapping[str, Any]) -> list[tuple[str, int]]:
    """``(bucket/key, size)`` of every segment file of the release (the bucket's own listing)."""
    out: list[tuple[str, int]] = []
    token = None
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    while True:
        params = {"list-type": "2", "prefix": _prefix(rules)}
        if token:
            params["continuation-token"] = token
        root = ET.fromstring(client.get_bytes(bucket_url(rules), params))  # noqa: S314
        for item in root.findall("s3:Contents", ns):
            key = item.findtext("s3:Key", "", ns)
            if key.endswith(".parquet"):
                out.append((f"{rules['bucket']}/{key}", int(item.findtext("s3:Size", "0", ns))))
        if root.findtext("s3:IsTruncated", "false", ns) != "true":
            break
        token = root.findtext("s3:NextContinuationToken", "", ns)
    return sorted(out)


def _read_range(client: Any, url: str, start: int, end: int) -> bytes:
    """Bytes ``[start, end)`` of a remote file (one HTTP range request)."""
    resp = client.open(url, headers={"Range": f"bytes={start}-{end - 1}"}, ok=(206,))
    try:
        data = resp.read()
    finally:
        resp.close()
    if len(data) != end - start:
        raise OSError(f"{url}: asked for {end - start} bytes, got {len(data)}")
    return data


class RangeFile(io.RawIOBase):
    """A read-only remote file whose byte ranges are fetched on demand and kept in memory.

    ``hold(start, end)`` fetches a span in one request ahead of a read; a read
    outside every held span fetches just that span. Parquet readers ask for the
    footer and then the column chunks of one row group, so holding the row group's
    span first makes one request per row group.
    """

    def __init__(self, fetch: Callable[[int, int], bytes], size: int) -> None:
        super().__init__()
        self._fetch = fetch
        self._size = int(size)
        self._pos = 0
        self._spans: list[tuple[int, bytes]] = []

    def readable(self) -> bool:
        """Always readable."""
        return True

    def seekable(self) -> bool:
        """Always seekable."""
        return True

    def tell(self) -> int:
        """The current position."""
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        """Move the position (from the start, the current position or the end)."""
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._pos, io.SEEK_END: self._size}[whence]
        self._pos = max(0, base + int(offset))
        return self._pos

    def put(self, start: int, data: bytes) -> None:
        """Keep bytes already read (a saved footer) as a held span."""
        self._spans.append((int(start), bytes(data)))

    def hold(self, start: int, end: int) -> None:
        """Fetch ``[start, end)`` in one request unless a held span covers it."""
        if self._find(start, end) is None:
            self.put(start, self._fetch(start, end))

    def _find(self, start: int, end: int) -> bytes | None:
        for s, b in self._spans:
            if s <= start and end <= s + len(b):
                return b[start - s : end - s]
        return None

    def readinto(self, buffer: Any) -> int:
        """Read into ``buffer`` from the held spans (fetching what is missing)."""
        n = min(len(buffer), self._size - self._pos)
        if n <= 0:
            return 0
        start, end = self._pos, self._pos + n
        data = self._find(start, end)
        if data is None:
            data = self._fetch(start, end)
            self.put(start, data)
        buffer[:n] = data
        self._pos = end
        return n


def _footer(client: Any, cache: Path, rules: Mapping[str, Any], key: str, size: int) -> bytes:
    """The file's last bytes, holding its Parquet footer (read once, then from the cache).

    At least :data:`FOOTER_READ` bytes are kept, the span a Parquet reader asks for first.
    """
    name = key.rsplit("/", 1)[-1] + ".tail"
    path = Path(cache) / "overture" / str(rules["release"]) / "footers" / name
    if path.exists():
        return path.read_bytes()
    url = bucket_url(rules, key)
    want = min(size, FOOTER_READ)
    data = _read_range(client, url, size - want, size)
    if data[-4:] != b"PAR1":
        raise ValueError(f"{key}: not a Parquet file")
    length = struct.unpack("<I", data[-8:-4])[0] + 8
    if length > want:
        data = _read_range(client, url, size - length, size)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return data


def _open_file(client: Any, cache: Path, rules: Mapping[str, Any], key: str, size: int) -> Any:
    """A ``pyarrow.parquet.ParquetFile`` over HTTPS range reads, its footer held."""
    import pyarrow.parquet as pq

    url = bucket_url(rules, key)
    remote = RangeFile(lambda a, b: _read_range(client, url, a, b), size)
    tail = _footer(client, cache, rules, key, size)
    remote.put(size - len(tail), tail)
    return pq.ParquetFile(remote), remote


def _span(md: Any, rg: int, columns: Sequence[str]) -> tuple[int, int]:
    """Byte span of the chosen top-level columns' chunks in one row group."""
    group = md.row_group(rg)
    starts, ends = [], []
    for i in range(group.num_columns):
        col = group.column(i)
        if col.path_in_schema.split(".", 1)[0] not in columns:
            continue
        first = col.data_page_offset
        if col.has_dictionary_page and col.dictionary_page_offset:
            first = min(first, col.dictionary_page_offset)
        starts.append(first)
        ends.append(first + col.total_compressed_size)
    return min(starts), max(ends)


def _index(client: Any, cache: Path, rules: Mapping[str, Any], log: Any) -> list[dict[str, Any]]:
    """Row-group boxes of the release's segment files (read once from the footers, then cached)."""
    release = str(rules["release"])
    path = Path(cache) / "overture" / release / "segment_rg_index.csv"
    if not path.exists():
        files = list_segment_files(client, rules)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["path", "size", "rg", "rows", "xmin", "xmax", "ymin", "ymax"])
            for key, size in files:
                md = _open_file(client, cache, rules, key, size)[0].metadata
                names = [md.schema.column(i).path for i in range(md.num_columns)]
                ix = {n: names.index(f"bbox.{n}") for n in ("xmin", "xmax", "ymin", "ymax")}
                for g in range(md.num_row_groups):
                    rg = md.row_group(g)
                    st = {n: rg.column(i).statistics for n, i in ix.items()}
                    w.writerow([key, size, g, rg.num_rows, st["xmin"].min,
                                st["xmax"].max, st["ymin"].min, st["ymax"].max])  # fmt: skip
                if log:
                    log(f"overture index: {key.rsplit('/', 1)[-1]}, {md.num_row_groups} row groups")
        tmp.replace(path)
    with open(path, encoding="utf-8") as fh:
        return [
            {**r, "size": int(r["size"]), "rg": int(r["rg"]), **_box(r)} for r in csv.DictReader(fh)
        ]


def _box(row: Mapping[str, Any]) -> dict[str, float]:
    return {k: float(row[k]) for k in ("xmin", "xmax", "ymin", "ymax")}


def _tile_path(cache: Path, release: str, tile: tuple[int, int], deg: float) -> Path:
    return Path(cache) / "overture" / release / f"tiles_{deg:g}" / f"{tile[0]}_{tile[1]}.json.gz"


def _road_rows(table: Any, rules: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Rows of a row group that are roads outside the excluded classes."""
    import pyarrow as pa
    import pyarrow.compute as pc

    excluded = pa.array(list(rules.get("exclude_class", [])), type=pa.string())
    keep = pc.and_(
        pc.equal(table["subtype"], "road"),
        pc.invert(pc.is_in(table["class"], value_set=excluded)),
    )
    return table.filter(pc.fill_null(keep, False)).to_pylist()


def fetch_tiles(
    tiles: Sequence[tuple[int, int]],
    cache: Path,
    rules: Mapping[str, Any],
    *,
    deg: float = 0.1,
    client: Any = None,
    manifest: Path | None = mf.MANIFEST_PATH,
    log: Any = None,
) -> tuple[list[Path], list[tuple[int, int]]]:
    """Make (or reuse) every tile from the Overture release; return files and failed tiles.

    Same contract as :func:`visionhousing.data.sources.osm.fetch_tiles`. Row groups
    are read one at a time, only those touching the tile, and a few are kept in
    memory so neighbouring tiles do not read them twice.

    Raises:
        RuntimeError: A tile is not cached and pyarrow is not installed.
    """
    release = str(rules["release"])
    got: list[Path] = []
    failed: list[tuple[int, int]] = []
    index: list[dict[str, Any]] | None = None
    files: dict[str, tuple[Any, RangeFile]] = {}
    held: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for tile in tiles:
        path = _tile_path(cache, release, tile, deg)
        if path.exists():
            got.append(path)
            continue
        try:
            import pyarrow.parquet  # noqa: F401 - only to fail early with a plain message
        except ImportError as err:
            raise RuntimeError(PYARROW_NEEDED) from err
        client = client or HttpClient()
        try:
            index = index if index is not None else _index(client, cache, rules, log)
            s, w, n, e = tile_bbox(tile, deg)
            hits = [
                r for r in index
                if r["xmin"] <= e and r["xmax"] >= w and r["ymin"] <= n and r["ymax"] >= s
            ]  # fmt: skip
            rows: list[dict[str, Any]] = []
            for r in hits:
                key = (r["path"], r["rg"])
                if key not in held:
                    if r["path"] not in files:
                        files.clear()  # one open file at a time: its spans are freed
                        files[r["path"]] = _open_file(client, cache, rules, r["path"], r["size"])
                    pf, remote = files[r["path"]]
                    remote.hold(*_span(pf.metadata, r["rg"], [*COLUMNS, "bbox"]))
                    table = pf.read_row_group(r["rg"], columns=[*COLUMNS, "bbox"])
                    held[key] = _road_rows(table, rules)
                    while len(held) > int(rules.get("row_groups_held", 24)):
                        held.pop(next(iter(held)))
                for row in held[key]:
                    b = row["bbox"]
                    if b["xmin"] <= e and b["xmax"] >= w and b["ymin"] <= n and b["ymax"] >= s:
                        rows.append(row)
            answer = segment_elements(rows, rules)
        except (FetchError, OSError, ValueError) as err:
            if log:
                log(f"overture tile {tile}: {type(err).__name__}: {str(err)[:120]}")
            failed.append(tile)
            continue
        counts = answer.pop("counts")
        answer["overture"] = {"release": release, "tile": list(tile), "counts": counts,
                              "row_groups": len(hits)}  # fmt: skip
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
            fh.write(json.dumps(answer, separators=(",", ":")).encode())
        tmp.replace(path)
        got.append(path)
        if manifest is not None:
            mf.record(
                mf.entry_for_file(
                    SOURCE, f"{bucket_url(rules, _prefix(rules))}?bbox={tile_bbox(tile, deg)}",
                    path, release, root=mf.ROOT,
                ),
                manifest,
            )  # fmt: skip
        if log:
            log(f"overture tile {tile}: {counts['kept']:,} segments kept, "
                f"{path.stat().st_size / 1e6:.1f} MB")  # fmt: skip
    return got, failed
