"""Readers for the sunny-yard sample: ground, buildings, lots and trees for one small square of map.

Plain-language summary
----------------------
The sunny-yard sample (:mod:`visionhousing.context.sun_yard`) measures sun on
home yards inside a few hundred sampled squares ("tiles") of about 700 m. For
each tile it needs four layers, all read by script from their publishers and
kept only in memory:

- **ground**: the USGS 3D Elevation Program (3DEP) bare-earth elevation, asked
  from its image service at 1 m for the tile's box (:func:`fetch_ground`);
- **buildings**: footprints, a residential-use flag and, where the publisher
  has one, a height, from USA Structures (Oak Ridge National Laboratory and
  FEMA), through its map service (:func:`fetch_features`);
- **heights the footprints lack**: model heights from Microsoft's Global ML
  Building Footprints (:class:`MicrosoftHeights`); in Massachusetts also the
  storeys on the assessor's parcel record;
- **lots**: MassGIS Level 3 parcels (Massachusetts) and the Philadelphia
  Water Department parcels; elsewhere the sample uses a yard estimate;
- **trees**: canopy height from the Meta and World Resources Institute canopy
  height maps, version 2 (:func:`read_tiff_window`).

**Map frame.** Every layer is placed on a Web Mercator grid (EPSG:3857). Web
Mercator keeps north straight up everywhere and keeps angles, so a shadow cast
toward the north-east on the ground is cast toward the north-east on the grid.
Its scale grows away from the equator by 1 / cos(latitude), so one map metre is
cos(latitude) metres on the ground; over a 700 m tile that factor changes by
less than 0.05%, so each tile uses the factor at its centre (:func:`ground_scale`).

**The canopy reader.** A canopy tile is a 223 MB TIFF image cut into 512 x 512
pixel blocks, each compressed on its own (Deflate). :func:`read_tiff_header`
reads the image's directory with HTTP range requests (only the bytes asked
for), and :func:`read_tiff_window` fetches only the blocks a window touches,
about 200 KB for a tile. It handles classic little- or big-endian TIFF, one
band, 8-bit to 32-bit pixels, tiles or strips, no compression or Deflate, and
no predictor; anything else stops with :class:`TiffWindowError`.

Nothing here keeps a file in the repository. Address and owner fields that some
services carry are never asked for: every query names the fields it reads.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import struct
import time
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from visionhousing.data.http import FetchError, HttpClient
from visionhousing.data.sources.geotiff import read_geotiff

__all__ = [
    "LAYERS",
    "Feature",
    "MicrosoftHeights",
    "NoFineGroundError",
    "TiffHeader",
    "TiffWindowError",
    "build_layers",
    "fetch_canopy",
    "fetch_features",
    "fetch_ground",
    "fine_ground_share",
    "ground_scale",
    "inverse_mercator",
    "mercator",
    "precheck_tiles",
    "quadkey",
    "read_tiff_header",
    "read_tiff_window",
    "run_tiles",
    "source_url",
    "tile_grid",
]

EARTH_RADIUS = 6378137.0
"""Web Mercator sphere radius in metres (EPSG:3857)."""
CANOPY_LEVEL = 10
"""Canopy v2 files are named by their level-10 quadkey."""
MS_LEVEL = 9
"""Microsoft footprint files are named by their level-9 quadkey."""

LAYERS: dict[str, str] = {
    "usa_structures": "OBJECTID,OCC_CLS,PRIM_OCC,HEIGHT",
    "massgis_l3_parcels": "USE_CODE,STORIES,POLY_TYPE",
    "phl_pwd_parcels": "parcelid,bldg_desc",
    "phl_li_footprints": "bin,approx_hgt,max_hgt",
}
"""The map-service layers read (source ids), with the only fields asked for (never owner or
address). Every address comes from the source registry (``data/sources.yaml``)."""
DEM_SOURCE = "usgs_3dep_dem_1m"
CANOPY_SOURCE = "meta_chm_v2"
MS_SOURCE = "ms_global_buildings"


def source_url(source_id: str, **values: Any) -> str:
    """The registered address of a source, with its placeholders filled."""
    from visionhousing.data.registry import get_source

    return get_source(source_id).url(**values)


PAGE = 2000


# ---------------------------------------------------------------- map frame


def mercator(lon: Any, lat: Any) -> tuple[Any, Any]:
    """Longitude and latitude (degrees) to Web Mercator metres."""
    lam = np.radians(np.asarray(lon, dtype=float))
    phi = np.radians(np.asarray(lat, dtype=float))
    return EARTH_RADIUS * lam, EARTH_RADIUS * np.log(np.tan(math.pi / 4 + phi / 2))


def inverse_mercator(x: Any, y: Any) -> tuple[Any, Any]:
    """Web Mercator metres to longitude and latitude (degrees)."""
    lon = np.degrees(np.asarray(x, dtype=float) / EARTH_RADIUS)
    lat = np.degrees(2 * np.arctan(np.exp(np.asarray(y, dtype=float) / EARTH_RADIUS)) - math.pi / 2)
    return lon, lat


def ground_scale(lat: float) -> float:
    """Map metres per ground metre at a latitude (Web Mercator: 1 / cos(latitude))."""
    return 1.0 / math.cos(math.radians(lat))


def quadkey(lon: float, lat: float, level: int) -> str:
    """The web-map tile key (digits 0-3, one per level) holding a point."""
    x = (lon + 180.0) / 360.0
    s = math.sin(math.radians(lat))
    y = 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)
    n = 2**level
    tx, ty = min(int(x * n), n - 1), min(int(y * n), n - 1)
    digits = []
    for i in range(level, 0, -1):
        mask = 1 << (i - 1)
        digits.append(str((1 if tx & mask else 0) + (2 if ty & mask else 0)))
    return "".join(digits)


# ---------------------------------------------------------------- tiled TIFF windows


class TiffWindowError(ValueError):
    """The TIFF uses a feature the window reader does not handle."""


_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 11: 4, 12: 8, 16: 8}
_TYPE_CHAR = {1: "B", 3: "H", 4: "I", 6: "b", 7: "B", 8: "h", 9: "i", 11: "f", 12: "d", 16: "Q"}
_PIXEL = {(8, 1): "u1", (16, 1): "u2", (16, 2): "i2", (32, 1): "u4", (32, 2): "i4", (32, 3): "f4"}


@dataclass(frozen=True)
class TiffHeader:
    """What a window read needs from a TIFF's first directory.

    Attributes:
        width, height: Image size in pixels.
        block_w, block_h: Size of one stored block (a tile, or a strip of rows).
        offsets, counts: Where each block starts in the file and how many bytes it has.
        dtype: Pixel type.
        compressed: True for Deflate blocks.
        x0, y0, dx, dy: Map position of the top-left corner and the pixel size
            (``dy`` positive; rows run south).
        nodata: The "no data" value, or ``None``.
    """

    width: int
    height: int
    block_w: int
    block_h: int
    offsets: tuple[int, ...]
    counts: tuple[int, ...]
    dtype: np.dtype
    compressed: bool
    x0: float
    y0: float
    dx: float
    dy: float
    nodata: float | None = None
    tiled: bool = True


Fetch = Callable[[int, int], bytes]
"""``fetch(start, length)`` returns ``length`` bytes of a file from ``start``."""


def read_tiff_header(fetch: Fetch, *, first: int = 16384) -> TiffHeader:
    """Read a TIFF's first directory through ``fetch``, asking only for the bytes it needs.

    Args:
        fetch: Byte reader (an HTTP range request, or a slice of bytes in a test).
        first: How many bytes to read at the start in one go; arrays outside them
            are fetched on their own.

    Raises:
        TiffWindowError: BigTIFF, several interleaved bands, a predictor, or a
            compression other than none or Deflate.
    """
    head = fetch(0, first)
    order = {b"II": "<", b"MM": ">"}.get(head[:2])
    if order is None:
        raise TiffWindowError("not a TIFF")
    (magic,) = struct.unpack(order + "H", head[2:4])
    if magic != 42:
        raise TiffWindowError(f"TIFF magic {magic} (BigTIFF is not read)")

    def get(start: int, n: int) -> bytes:
        if start + n <= len(head):
            return head[start : start + n]
        return fetch(start, n)

    (ifd,) = struct.unpack(order + "I", head[4:8])
    (count,) = struct.unpack(order + "H", get(ifd, 2))
    block = get(ifd + 2, 12 * count)
    tags: dict[int, tuple] = {}
    for i in range(count):
        tag, kind, n = struct.unpack(order + "HHI", block[12 * i : 12 * i + 8])
        size = _TYPE_SIZE.get(kind, 1) * n
        raw = block[12 * i + 8 : 12 * i + 8 + size] if size <= 4 else None
        if raw is None:
            (where,) = struct.unpack(order + "I", block[12 * i + 8 : 12 * i + 12])
            raw = get(where, size)
        if kind == 2:
            tags[tag] = (raw.rstrip(b"\x00").decode("latin-1"),)
        elif kind in _TYPE_CHAR:
            tags[tag] = struct.unpack(order + _TYPE_CHAR[kind] * n, raw)

    def one(tag: int, default: Any = None) -> Any:
        if tag not in tags:
            if default is None:
                raise TiffWindowError(f"TIFF tag {tag} is missing")
            return default
        return tags[tag][0]

    width, height = int(one(256)), int(one(257))
    bits, compression = int(one(258, 1)), int(one(259, 1))
    if int(one(277, 1)) != 1 and int(one(284, 1)) != 2:
        raise TiffWindowError("several interleaved bands; only one band is read")
    if int(one(317, 1)) != 1:
        raise TiffWindowError(f"TIFF predictor {one(317)} is not read")
    if compression not in (1, 8, 32946):
        raise TiffWindowError(f"TIFF compression {compression} is not read")
    code = _PIXEL.get((bits, int(one(339, 1))))
    if code is None:
        raise TiffWindowError(f"pixel type {bits} bits, format {one(339, 1)} is not read")
    if 322 in tags:
        bw, bh, offsets, counts = int(one(322)), int(one(323)), tags[324], tags[325]
    else:
        bw, bh, offsets, counts = width, int(one(278, height)), tags[273], tags[279]
    if 33922 not in tags or 33550 not in tags:
        raise TiffWindowError("no map placement tags (33922 with 33550)")
    tie, scale = tags[33922], tags[33550]
    dx, dy = float(scale[0]), float(scale[1])
    nodata = None
    if 42113 in tags:
        try:
            nodata = float(str(tags[42113][0]).strip())
        except ValueError:
            nodata = None
    return TiffHeader(
        width=width,
        height=height,
        block_w=bw,
        block_h=bh,
        offsets=tuple(int(v) for v in offsets),
        counts=tuple(int(v) for v in counts),
        dtype=np.dtype(order + code),
        compressed=compression != 1,
        x0=float(tie[3]) - float(tie[0]) * dx,
        y0=float(tie[4]) + float(tie[1]) * dy,
        dx=dx,
        dy=dy,
        nodata=nodata,
        tiled=322 in tags,
    )


def read_tiff_window(
    header: TiffHeader, fetch: Fetch, row0: int, col0: int, rows: int, cols: int, fill: float = 0
) -> np.ndarray:
    """Pixels ``[row0, row0 + rows) x [col0, col0 + cols)``; outside the image reads as ``fill``.

    Only the blocks the window touches are fetched; an empty block (byte count
    0) reads as ``fill``.
    """
    out = np.full((rows, cols), fill, dtype=header.dtype.newbyteorder("="))
    r_lo, r_hi = max(row0, 0), min(row0 + rows, header.height)
    c_lo, c_hi = max(col0, 0), min(col0 + cols, header.width)
    if r_lo >= r_hi or c_lo >= c_hi:
        return out
    bw, bh = header.block_w, header.block_h
    across = -(-header.width // bw)
    for by in range(r_lo // bh, (r_hi - 1) // bh + 1):
        for bx in range(c_lo // bw, (c_hi - 1) // bw + 1):
            k = by * across + bx
            if header.counts[k] == 0:
                continue
            raw = fetch(header.offsets[k], header.counts[k])
            data = zlib.decompress(raw) if header.compressed else raw
            got_rows = bh if header.tiled else min(bh, header.height - by * bh)
            blk = np.frombuffer(data, dtype=header.dtype, count=bw * got_rows).reshape(got_rows, bw)
            ya, yb = max(r_lo, by * bh), min(r_hi, by * bh + got_rows)
            xa, xb = max(c_lo, bx * bw), min(c_hi, bx * bw + bw)
            out[ya - row0 : yb - row0, xa - col0 : xb - col0] = blk[
                ya - by * bh : yb - by * bh, xa - bx * bw : xb - bx * bw
            ]
    return out


@dataclass
class _RemoteFile:
    """Range reads of one remote file, with its header kept for later windows."""

    client: HttpClient
    url: str
    header: TiffHeader | None = None
    fetched: int = 0

    def fetch(self, start: int, length: int) -> bytes:
        data = self.client.read_range(self.url, start, start + length - 1)
        self.fetched += len(data)
        return data


_CANOPY_FILES: dict[str, _RemoteFile] = {}


def fetch_canopy(
    client: HttpClient, x0: float, y0: float, cell: float, rows: int, cols: int
) -> tuple[np.ndarray, int]:
    """Canopy height (metres) on a Web Mercator grid, nearest pixel; and the bytes fetched.

    The grid's top-left corner is ``(x0, y0)`` and its cells are ``cell`` map
    metres. The canopy file for each corner's level-10 quadkey is read; a grid
    across two files reads both. Pixels outside every file read as 0.
    """
    xs = x0 + (np.arange(cols) + 0.5) * cell
    ys = y0 - (np.arange(rows) + 0.5) * cell
    out = np.zeros((rows, cols), dtype=np.float32)
    done = np.zeros((rows, cols), dtype=bool)
    used = 0
    corners = [(xs[0], ys[0]), (xs[-1], ys[0]), (xs[0], ys[-1]), (xs[-1], ys[-1])]
    keys = []
    for cx, cy in corners:
        lon, lat = inverse_mercator(cx, cy)
        key = quadkey(float(lon), float(lat), CANOPY_LEVEL)
        if key not in keys:
            keys.append(key)
    for key in keys:
        remote = _CANOPY_FILES.get(key)
        if remote is None:
            remote = _RemoteFile(client, source_url(CANOPY_SOURCE, quadkey=key))
            remote.header = read_tiff_header(remote.fetch)
            _CANOPY_FILES[key] = remote
        h = remote.header
        if h is None:  # pragma: no cover - set just above
            continue
        cidx = np.floor((xs - h.x0) / h.dx).astype(np.int64)
        ridx = np.floor((h.y0 - ys) / h.dy).astype(np.int64)
        okc = (cidx >= 0) & (cidx < h.width)
        okr = (ridx >= 0) & (ridx < h.height)
        if not okc.any() or not okr.any():
            continue
        c0, c1 = int(cidx[okc].min()), int(cidx[okc].max()) + 1
        r0, r1 = int(ridx[okr].min()), int(ridx[okr].max()) + 1
        before = remote.fetched
        win = read_tiff_window(h, remote.fetch, r0, c0, r1 - r0, c1 - c0)
        used += remote.fetched - before
        mask = okr[:, None] & okc[None, :] & ~done
        rr, cc = np.nonzero(mask)
        vals = win[ridx[rr] - r0, cidx[cc] - c0].astype(np.float32)
        if h.nodata is not None:
            vals[vals == h.nodata] = 0
        out[rr, cc] = vals
        done |= mask
    return out, used


# ---------------------------------------------------------------- ground


def _ground_part(
    client: HttpClient, x0: float, y0: float, cell: float, rows: int, cols: int
) -> np.ndarray:
    params = {
        "bbox": f"{x0},{y0 - rows * cell},{x0 + cols * cell},{y0}",
        "bboxSR": "3857",
        "imageSR": "3857",
        "size": f"{cols},{rows}",
        "format": "tiff",
        "pixelType": "F32",
        "noDataInterpretation": "esriNoDataMatchAny",
        "interpolation": "RSP_BilinearInterpolation",
        "compression": "None",
        "f": "image",
    }
    grid = read_geotiff(client.get_bytes(source_url(DEM_SOURCE), params))
    if grid.shape != (rows, cols):
        raise ValueError(f"3DEP answered {grid.shape}, asked {(rows, cols)}")
    values = grid.values.astype(np.float32)
    if grid.nodata is not None:
        values[values == grid.nodata] = np.nan
    values[values < -1000] = np.nan
    return values


class NoFineGroundError(ValueError):
    """The tile has too little 1 m bare-earth elevation; it is recorded as failed."""


def fine_ground_share(
    client: HttpClient, grid: Any, ground_cell: float, cfg: dict[str, Any]
) -> float:
    """Share of the tile (core and margin) that a 1 m lidar elevation project covers.

    The image service mixes 1 m projects with coarser elevation where none
    exists. This asks the same service for the tile once more, at a coarse
    check cell (``fine_ground.check_cell_m``), limited to the catalog items the
    setting ``fine_ground.where`` names (1 m projects); cells it leaves empty
    have no 1 m elevation.
    """
    fg = cfg["fine_ground"]
    k = grid.cell / ground_cell  # map units per ground metre
    step = float(fg["check_cell_m"]) * k
    width, height = grid.cols * grid.cell, grid.rows * grid.cell
    cols, rows = max(1, round(width / step)), max(1, round(height / step))
    rule = {
        "mosaicMethod": "esriMosaicAttribute",
        "sortField": "Best",
        "sortValue": "0",
        "ascending": True,
        "where": str(fg["where"]),
    }
    params = {
        "bbox": f"{grid.x0},{grid.y0 - height},{grid.x0 + width},{grid.y0}",
        "bboxSR": "3857",
        "imageSR": "3857",
        "size": f"{cols},{rows}",
        "format": "tiff",
        "pixelType": "F32",
        "noDataInterpretation": "esriNoDataMatchAny",
        "compression": "None",
        "mosaicRule": json.dumps(rule),
        "f": "image",
    }
    g = read_geotiff(client.get_bytes(source_url(DEM_SOURCE), params))
    values = g.values.astype(np.float64)
    if g.nodata is not None:
        values[values == g.nodata] = np.nan
    values[values < -1000] = np.nan
    return float(np.isfinite(values).mean())


def fetch_ground(
    client: HttpClient, x0: float, y0: float, cell: float, rows: int, cols: int
) -> np.ndarray:
    """Bare-earth elevation (metres) on a Web Mercator grid from the 3DEP image service.

    Asked uncompressed (the service's LZ77 option answers LZW, which the
    project's reader does not read), bilinear, 32-bit floats. Missing cells are
    NaN. When the service keeps failing on the whole grid (gateway errors on
    busy days), the grid is asked for again in four quarters.
    """
    try:
        return _ground_part(client, x0, y0, cell, rows, cols)
    except FetchError:
        out = np.full((rows, cols), np.nan, dtype=np.float32)
        h, w = rows // 2, cols // 2
        for r0, nr in ((0, h), (h, rows - h)):
            for c0, nc in ((0, w), (w, cols - w)):
                out[r0 : r0 + nr, c0 : c0 + nc] = _ground_part(
                    client, x0 + c0 * cell, y0 - r0 * cell, cell, nr, nc
                )
        return out


# ---------------------------------------------------------------- map-service features


@dataclass
class Feature:
    """One map-service feature: its fields and its outline in Web Mercator metres."""

    props: dict[str, Any]
    rings: list[np.ndarray] = field(default_factory=list)


def _rings(geometry: dict[str, Any] | None) -> list[np.ndarray]:
    if not geometry:
        return []
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    polys = coords if kind == "MultiPolygon" else [coords] if kind == "Polygon" else []
    out = []
    for poly in polys:
        for ring in poly:
            r = np.asarray(ring, dtype=float)[:, :2]
            if len(r) >= 3:
                x, y = mercator(r[:, 0], r[:, 1])
                out.append(np.column_stack([x, y]))
    return out


def fetch_features(
    client: HttpClient,
    layer: str,
    box: tuple[float, float, float, float],
    *,
    where: str = "1=1",
) -> list[Feature]:
    """Every feature of a registered layer touching a Web Mercator box, page by page.

    Only the layer's listed fields are asked for. The box is sent in Web
    Mercator (``inSR=3857``); outlines come back as longitude and latitude and
    are moved to Web Mercator here.
    """
    url = source_url(layer)
    base = {
        "geometry": ",".join(f"{v:.2f}" for v in box),
        "geometryType": "esriGeometryEnvelope",
        "inSR": "3857",
        "spatialRel": "esriSpatialRelIntersects",
        "where": where,
        "outFields": LAYERS[layer],
        "returnGeometry": "true",
        "outSR": "4326",
        "geometryPrecision": "7",
        "f": "geojson",
    }
    out: list[Feature] = []
    offset = 0
    while True:
        data = client.get_bytes(
            url, {**base, "resultOffset": str(offset), "resultRecordCount": str(PAGE)}
        )
        doc = json.loads(data.decode("utf-8"))
        if "error" in doc:
            raise ValueError(f"{layer}: {doc['error']}")
        page = doc.get("features") or []
        out += [Feature(f.get("properties") or {}, _rings(f.get("geometry"))) for f in page]
        offset += len(page)
        more = doc.get("exceededTransferLimit") or (doc.get("properties") or {}).get(
            "exceededTransferLimit"
        )
        if not page or (len(page) < PAGE and not more):
            return out


# ---------------------------------------------------------------- Microsoft model heights


@dataclass
class MicrosoftHeights:
    """Model building heights from Microsoft's Global ML Building Footprints, by point.

    The publisher's files are level-9 quadkey squares of line-delimited GeoJSON
    (gzip). Each needed file is downloaded once into ``folder``, reduced to the
    centre point and height of every building with a height (a NumPy file of
    three columns), and the download is deleted. :meth:`points` returns the
    points inside a box. The footprints themselves are not kept.

    Args:
        client: The project fetcher.
        folder: Download folder outside the repository (or git-ignored).
    """

    client: HttpClient
    folder: Path
    _index: dict[str, list[str]] | None = None
    _cache: dict[str, np.ndarray] = field(default_factory=dict)

    def _links(self) -> dict[str, list[str]]:
        if self._index is None:
            path = self.folder / "ms_dataset_links.csv"
            if not path.exists():
                self.client.download(source_url(MS_SOURCE), path)
            index: dict[str, list[str]] = {}
            with path.open(encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    if row.get("Location") == "UnitedStates":
                        index.setdefault(str(row["QuadKey"]).zfill(MS_LEVEL), []).append(row["Url"])
            self._index = index
        return self._index

    def _points_for(self, key: str) -> np.ndarray:
        if key in self._cache:
            return self._cache[key]
        reduced = self.folder / f"ms_{key}.npy"
        if not reduced.exists():
            parts = []
            for k, url in enumerate(self._links().get(key, [])):
                gz = self.folder / f"ms_{key}_{k}.csv.gz"
                self.client.download(url, gz)
                try:
                    with gzip.open(gz, "rt", encoding="utf-8") as fh:
                        parts.append(reduce_ms_lines(fh))
                finally:
                    gz.unlink(missing_ok=True)
            arr = np.concatenate(parts) if parts else np.zeros((0, 3))
            tmp = self.folder / f"ms_{key}.tmp.npy"
            np.save(tmp, arr.astype(np.float64))
            tmp.replace(reduced)
        arr = np.load(reduced)
        self._cache[key] = arr
        return arr

    def points(self, box: tuple[float, float, float, float]) -> np.ndarray:
        """``(x, y, height)`` rows in Web Mercator metres for buildings centred in a box."""
        xmin, ymin, xmax, ymax = box
        keys = set()
        for x in (xmin, xmax):
            for y in (ymin, ymax):
                lon, lat = inverse_mercator(x, y)
                keys.add(quadkey(float(lon), float(lat), MS_LEVEL))
        rows = []
        for key in sorted(keys):
            arr = self._points_for(key)
            if not len(arr):
                continue
            mx, my = mercator(arr[:, 0], arr[:, 1])
            inside = (mx >= xmin) & (mx <= xmax) & (my >= ymin) & (my <= ymax)
            rows.append(np.column_stack([mx[inside], my[inside], arr[inside, 2]]))
        return np.concatenate(rows) if rows else np.zeros((0, 3))


def reduce_ms_lines(lines: Iterable[str] | io.TextIOBase) -> np.ndarray:
    """Centre point (mean of outer-ring corners) and height of each building that has one.

    Returns ``(lon, lat, height)`` rows; buildings with no height (``null``, or
    ``-1`` in older files) are left out.
    """
    out = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        feat = json.loads(line)
        h = (feat.get("properties") or {}).get("height")
        if h is None or not math.isfinite(float(h)) or float(h) <= 0:
            continue
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        ring = coords[0] if geom.get("type") == "Polygon" else coords[0][0] if coords else []
        if len(ring) < 3:
            continue
        pts = np.asarray(ring, dtype=float)[:-1, :2] if len(ring) > 3 else np.asarray(ring)[:, :2]
        out.append((float(pts[:, 0].mean()), float(pts[:, 1].mean()), float(h)))
    return np.asarray(out, dtype=np.float64).reshape(-1, 3)


# ---------------------------------------------------------------- one tile, end to end


def tile_grid(
    lon: float, lat: float, cfg: dict[str, Any]
) -> tuple[Any, float, tuple[int, int, int, int]]:
    """The tile's Web Mercator grid (core plus margin), ground cell size and core cells."""
    from visionhousing.features.planar import GridSpec

    cell = float(cfg["cell_m"])
    n_core = round(float(cfg["core_m"]) / cell)
    n_buf = round(float(cfg["buffer_m"]) / cell)
    n = n_core + 2 * n_buf
    step = cell * ground_scale(lat)
    cx, cy = (float(v) for v in mercator(lon, lat))
    grid = GridSpec(cx - n / 2 * step, cy + n / 2 * step, step, n, n)
    return grid, cell, (n_buf, n_buf + n_core, n_buf, n_buf + n_core)


def _number(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _per_building(grid: Any, bids: np.ndarray, pts: np.ndarray, n: int) -> np.ndarray:
    """Median of point values per building whose footprint holds the point (NaN if none)."""
    out = np.full(n, np.nan)
    if not len(pts) or not n:
        return out
    r, c, ok = grid.cell_of(pts[:, 0], pts[:, 1])
    k = bids[r[ok], c[ok]]
    v = pts[ok, 2]
    keep = k >= 0
    k, v = k[keep], v[keep]
    for b in np.unique(k):
        out[b] = float(np.median(v[k == b]))
    return out


def build_layers(
    client: HttpClient, tile: dict[str, Any], cfg: dict[str, Any], ms: MicrosoftHeights | None
):
    """Fetch and place every layer of one tile; return ``(TileLayers, info, extra heights)``.

    ``extra`` holds the measured heights (validation county) and the model-only
    heights, per building, for the validation comparison.
    """
    from visionhousing.context.sun_yard import TileLayers, burn_ids
    from visionhousing.features.planar import polygon_area

    grid, cell, core = tile_grid(tile["lon"], tile["lat"], cfg)
    box = grid.bbox
    k = grid.cell / cell
    info: dict[str, Any] = {}
    if cfg.get("fine_ground"):
        known = tile.get("ground_1m_share")
        share = float(known) if known is not None else fine_ground_share(client, grid, cell, cfg)
        info["ground_1m_share"] = round(share, 4)
        if share < float(cfg["fine_ground"]["min_share"]):
            raise NoFineGroundError(share)
    ground = fetch_ground(client, grid.x0, grid.y0, grid.cell, grid.rows, grid.cols)
    canopy, used = fetch_canopy(client, grid.x0, grid.y0, grid.cell, grid.rows, grid.cols)
    info["canopy_bytes"] = used
    feats = [f for f in fetch_features(client, "usa_structures", box) if f.rings]
    shapes = [f.rings for f in feats]
    nb = len(shapes)
    sf = np.array([f.props.get("PRIM_OCC") == "Single Family Dwelling" for f in feats], dtype=bool)
    area = np.array([polygon_area([r]) / k / k for r in shapes]) if nb else np.zeros(0)
    bids = burn_ids(grid, shapes)
    usa = np.array([_number(f.props.get("HEIGHT")) or np.nan for f in feats]) if nb else np.zeros(0)
    model = _per_building(grid, bids, ms.points(box), nb) if ms is not None else np.full(nb, np.nan)
    hcfg = cfg["heights"]
    imputed = np.where(
        area < float(hcfg["small_m2"]),
        hcfg["small_m"],
        np.where(sf, hcfg["house_m"], hcfg["other_m"]),
    )
    stories = np.full(nb, np.nan)
    lots = lot_sf = None
    state = tile["state"]
    lot_layer = cfg["lots"].get(state, {})
    use_lots = lot_layer and (
        not lot_layer.get("counties") or tile["county"] in lot_layer["counties"]
    )
    if use_lots:
        pfeat = [f for f in fetch_features(client, lot_layer["layer"], box) if f.rings]
        if lot_layer["layer"] == "massgis_l3_parcels":
            pfeat = [f for f in pfeat if str(f.props.get("POLY_TYPE") or "FEE") in ("FEE", "TAX")]
            lot_sf = np.array(
                [str(f.props.get("USE_CODE") or "").startswith("101") for f in pfeat], dtype=bool
            )
            lids = burn_ids(grid, [f.rings for f in pfeat])
            # storeys on the parcel record go to the largest building on a single-family parcel
            on = bids >= 0
            pairs = (
                np.unique(np.column_stack([bids[on], lids[on]]), axis=0)
                if on.any()
                else np.zeros((0, 2), int)
            )
            best: dict[int, int] = {}
            for b, lot in pairs:
                if lot < 0 or not lot_sf[lot]:
                    continue
                if lot not in best or area[b] > area[best[lot]]:
                    best[int(lot)] = int(b)
            for lot, b in best.items():
                n_st = _number(pfeat[lot].props.get("STORIES"))
                if n_st is not None and n_st <= 6:
                    stories[b] = n_st * float(hcfg["storey_m"]) + float(hcfg["roof_m"])
        lots = [f.rings for f in pfeat]
        info["lots"] = len(lots)
    # central height and its source, in order of preference
    order = cfg["height_order"][state]
    central = np.full(nb, np.nan)
    source = np.full(nb, "imputed", dtype=object)
    values = {"usa_structures": usa, "parcel_storeys": stories, "ms_model": model}
    for name in order:
        v = values[name]
        take = np.isnan(central) & np.isfinite(v)
        central[take] = v[take]
        source[take] = name
    left = np.isnan(central)
    central[left] = imputed[left]
    spread = np.array([float(hcfg["spread"][s]) for s in source]) if nb else np.zeros(0)
    heights = (
        np.column_stack([central * (1 - spread), central, central * (1 + spread)])
        if nb
        else np.zeros((0, 3))
    )
    info["height_sources"] = {
        s: int((source == s).sum())
        for s in ("usa_structures", "parcel_storeys", "ms_model", "imputed")
    }
    info["buildings"] = nb
    extra: dict[str, Any] = {}
    if tile.get("validation"):
        li = [f for f in fetch_features(client, "phl_li_footprints", box) if f.rings]
        pts = []
        for f in li:
            h = _number(f.props.get("approx_hgt"))
            if h is None:
                continue
            ring = f.rings[0]
            pts.append((float(ring[:, 0].mean()), float(ring[:, 1].mean()), h * 0.3048))
        measured = _per_building(grid, bids, np.asarray(pts).reshape(-1, 3), nb)
        model_only = np.where(np.isfinite(model), model, imputed)
        extra = {
            "measured": measured,
            "usa": usa,
            "model": model,
            "model_only": model_only,
            "central": central,
        }
    layers = TileLayers(
        ground=ground,
        canopy=canopy,
        buildings=shapes,
        heights=heights,
        single_family=sf,
        lots=lots,
        lot_single_family=lot_sf,
        grid=grid,
        cell=cell,
        core=core,
    )
    return layers, info, extra


def _pair(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    ok = np.isfinite(a) & np.isfinite(b)
    d = a[ok] - b[ok]
    return {"n": int(ok.sum()), "sum_diff": float(d.sum()), "sum_abs": float(np.abs(d).sum())}


def _validate(
    layers: Any,
    cfg: dict[str, Any],
    tile: dict[str, Any],
    extra: dict[str, Any],
    prod: dict[str, Any],
) -> dict[str, Any]:
    """Swap the heights for measured ones (and for model-only ones); compare the lot answers."""
    from dataclasses import replace

    from visionhousing.context.sun_yard import DAYS, measure_tile

    out: dict[str, Any] = {
        "heights": {
            "usa_vs_measured": _pair(extra["usa"], extra["measured"]),
            "ms_vs_measured": _pair(extra["model"], extra["measured"]),
        },
        "shares": {"production": {}},
    }
    pflags = prod["_flags"]
    for day in DAYS:
        ok, sunny = pflags[day]
        out["shares"]["production"][day] = {"measured": int(ok.sum()), "sunny": int(sunny.sum())}
    for variant, h in (
        ("measured", np.where(np.isfinite(extra["measured"]), extra["measured"], extra["central"])),
        ("model", extra["model_only"]),
    ):
        lay = replace(layers, heights=np.column_stack([h, h, h]))
        res = measure_tile(
            lay, cfg, tile["lat"], tile["lon"], readings=("central",), keep_flags=True
        )
        out["shares"][variant] = {}
        for day in DAYS:
            ok, sunny = res["_flags"][day]
            pok, psunny = pflags[day]
            both = ok & pok
            out["shares"][variant][day] = {
                "measured": int(both.sum()),
                "sunny": int((sunny & both).sum()),
                "agree": int(((sunny == psunny) & both).sum()),
            }
    return out


def run_tiles(
    tiles: list[dict[str, Any]],
    cfg: dict[str, Any],
    *,
    work: Path,
    raw: Path,
    limit: int | None = None,
    client: HttpClient | None = None,
    max_minutes: float | None = None,
) -> tuple[int, int]:
    """Measure each tile not yet in ``work`` (one JSON of counts per tile); return (done, failed).

    A tile that fails is logged in ``work/errors.jsonl`` and tried again on the
    next run. Downloads (Microsoft heights) go to ``raw``; the fetcher refuses
    to start one below its free-disk floor. With ``max_minutes`` no new tile is
    started after that many minutes (so a run fits a time slot).
    """
    from copy import deepcopy

    from visionhousing.context.sun_yard import measure_tile

    work.mkdir(parents=True, exist_ok=True)
    raw.mkdir(parents=True, exist_ok=True)
    fetch = cfg["fetch"]
    client = client or HttpClient(retries=int(fetch["retries"]), timeout=float(fetch["timeout_s"]))
    ms = MicrosoftHeights(client, raw) if cfg.get("use_ms_heights", True) else None
    done = failed = 0
    start = time.perf_counter()
    checked = _read_checks(work)
    for tile in tiles:
        if limit is not None and done >= limit:
            break
        if max_minutes is not None and time.perf_counter() - start > 60 * max_minutes:
            break
        target = work / f"{tile['id']}.json"
        if target.exists():
            if cfg.get("fine_ground"):
                _check_saved(client, target, cfg)
            continue
        t0 = time.perf_counter()
        if tile["id"] in checked:
            tile = {**tile, "ground_1m_share": checked[tile["id"]]}
        try:
            layers, info, extra = build_layers(client, tile, cfg, ms)
            t1 = time.perf_counter()
            base = deepcopy(layers) if extra else layers
            res = measure_tile(layers, cfg, tile["lat"], tile["lon"], keep_flags=bool(extra))
            if extra:
                base.ground, base.canopy = layers.ground, layers.canopy
                res["validation"] = _validate(base, cfg, tile, extra, res)
            res.pop("_flags", None)
            res["inputs"] = info
            res["seconds_fetch"] = round(t1 - t0, 1)
            res["seconds"] = round(time.perf_counter() - t0, 1)
        except NoFineGroundError as err:
            # Recorded as failed for good (never as zero, never tried again).
            failed += 1
            tile = {k: v for k, v in tile.items() if k != "ground_1m_share"}
            _write(target, {**tile, **_failed_record(float(err.args[0]), cfg)})
            print(f"  {tile['id']}: failed, 1 m ground on {float(err.args[0]):.0%}", flush=True)
            continue
        except Exception as err:
            failed += 1
            with (work / "errors.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps({"id": tile["id"], "error": f"{type(err).__name__}: {err}"[:500]})
                    + "\n"
                )
            continue
        tile = {k: v for k, v in tile.items() if k != "ground_1m_share"}
        _write(target, {**tile, "result": res})
        done += 1
        print(
            f"  {tile['id']}: {res['seconds']} s, lots {info.get('lots', '-')}, "
            f"buildings {info['buildings']}",
            flush=True,
        )
    return done, failed


def _write(target: Path, doc: dict[str, Any]) -> None:
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(target)


def _failed_record(share: float, cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "failed": "no 1 m ground elevation",
        "ground_1m_share": round(share, 4),
        "min_share": float(cfg["fine_ground"]["min_share"]),
    }


def _check_saved(client: HttpClient, target: Path, cfg: dict[str, Any]) -> bool:
    """Add the 1 m ground check to a tile measured before the check existed.

    A tile below the rule becomes a failed record (its counts set aside, not
    kept as a share). Returns True when the file was checked now.
    """
    doc = json.loads(target.read_text(encoding="utf-8"))
    if "result" not in doc or "ground_1m_share" in doc["result"].get("inputs", {}):
        return False
    grid, cell, _ = tile_grid(doc["lon"], doc["lat"], cfg)
    share = fine_ground_share(client, grid, cell, cfg)
    if share < float(cfg["fine_ground"]["min_share"]):
        doc.pop("result")
        doc.update(_failed_record(share, cfg))
    else:
        doc["result"].setdefault("inputs", {})["ground_1m_share"] = round(share, 4)
    _write(target, doc)
    return True


CHECKS_FILE = "fine_ground_checks.jsonl"
"""Per tile folder: 1 m ground shares checked ahead of measuring (one JSON line per tile)."""


def _read_checks(work: Path) -> dict[str, float]:
    path = work / CHECKS_FILE
    out: dict[str, float] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[str(row["id"])] = float(row["ground_1m_share"])
    return out


def precheck_tiles(
    tiles: list[dict[str, Any]], cfg: dict[str, Any], *, work: Path, client: HttpClient
) -> tuple[int, int]:
    """Check 1 m ground for tiles not yet measured, ahead of measuring (network only).

    A tile below the rule is saved as a failed record at once; a tile above it
    has its share noted in ``work/fine_ground_checks.jsonl`` so measuring does
    not ask again. A request that fails on every retry is skipped. Returns
    (checked, failed).
    """
    work.mkdir(parents=True, exist_ok=True)
    known = _read_checks(work)
    checked = failed = 0
    for tile in tiles:
        target = work / f"{tile['id']}.json"
        if target.exists() or tile["id"] in known:
            continue
        grid, cell, _ = tile_grid(tile["lon"], tile["lat"], cfg)
        try:
            share = fine_ground_share(client, grid, cell, cfg)
        except FetchError:
            continue  # asked again on the next run, or when the tile is measured
        checked += 1
        if share < float(cfg["fine_ground"]["min_share"]):
            failed += 1
            _write(target, {**tile, **_failed_record(share, cfg)})
        else:
            with (work / CHECKS_FILE).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"id": tile["id"], "ground_1m_share": round(share, 4)}) + "\n")
    return checked, failed
