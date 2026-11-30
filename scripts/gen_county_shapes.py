"""Write the national county outlines the map draws: ``web/js/content/us-counties.json``.

Plain-language summary
----------------------
The national map draws every county in the 50 states and the District of Columbia.
Its outlines come from one public file: the Census Bureau's cartographic boundary
file for counties at 1:5,000,000, 2025 edition (registry id ``cb_2025_county_5m``).
These shapes are already generalized by the Census Bureau for small maps. This script
fetches that zip once through the project's network layer, turns it into a small file
the browser can draw without any map library, and writes the zip's SHA-256 checksum
into that file, so anyone can check which download the outlines came from.

Steps
-----
1. **Fetch.** If the zip is not already in ``data/raw/boundaries/`` (git-ignored), it
   is downloaded from the address in the source registry. The zip is kept there, so
   ``--check`` can rebuild from it later.
2. **Read** the shapes with pyshp (a pure-Python shapefile reader). The 50 states and
   the District of Columbia are kept. Puerto Rico and the island areas are left out
   and named in the file's ``left_out`` block.
3. **Find shared borders.** Two neighbouring counties carry the same border points in
   the Census file. Every county outline is cut where three or more outlines meet, or
   where a shared border reaches the coast. Each stretch between two such points is
   kept once, as an "arc", and an outline becomes a list of arc numbers. Because a
   border is stored once, two neighbours can never pull apart when it is simplified.
4. **Project** to a flat map with an equal-area conic projection (Albers, on a sphere
   of radius 6,371 km). The lower 48 states and DC use standard parallels 29.5 and
   45.5 degrees north and centre meridian 96 degrees west. Alaska and Hawaii use their
   own parallels and are drawn as insets in the lower left, Alaska at 35% of the scale
   (see ``REGIONS``). Equal area means a county's drawn size is in proportion to its
   size on the ground (within each of the three parts).
5. **Simplify** each arc with the Douglas-Peucker method in grid units: keep the two
   ends of an arc; find the point farthest from the straight line between them; keep
   it if it is farther than the tolerance and repeat on both halves; drop every point
   that is closer. Arc ends are never moved, so shared borders stay shared.
6. **Round** every point to a whole-number grid (``WIDTH`` by ``HEIGHT``). Outlines
   too small to see (tiny islands and lakes, under ``MIN_RING_AREA`` square grid units)
   are dropped, except each county's largest outline and any hole that another
   county's largest outline fills (a county inside another). Those are redrawn at
   finer detail when needed, so no county ever disappears.
7. **Encode** each point as the change from the point before it (small whole numbers
   take fewer characters) and write the file. It must stay under ``RAW_BUDGET`` bytes
   and ``GZIP_BUDGET`` bytes once compressed (gzip level 6); otherwise nothing is
   written and the script stops with a message.
8. **Centres.** For labels, the file gives each county a point inside it (grid units).
   For distances, each county's centre of area in longitude and latitude goes to the
   side file ``data/context/US/county_centres.csv`` (git-ignored, rebuilt by this
   command); it is computed from the full-detail shapes, not the simplified ones.

How to read the file
--------------------
- ``arcs.points[i]`` is the number of points in arc ``i``. ``arcs.xy`` holds the x, y
  pairs of all arcs in order, each the change from the point before it; the first point
  of an arc follows the last point of the arc before it, and the very first point starts
  from 0, 0. x grows to the east and y grows downward (screen order).
- An arc number ``i`` means arc ``i`` as stored; ``~i`` (that is, ``-i - 1``) means arc
  ``i`` walked backwards. A ring (one closed outline) is a list of arc numbers written
  as the first number, then each next number as its change from the one before (add
  them up to get the numbers). The end of each arc is the start of the next one, so
  drop the first point of every arc after the first.
- A county is a list of rings: its land areas and its holes (a lake, or another county
  inside it). Fill all of a county's rings together with the even-odd rule. Outer rings
  have positive signed area in grid units (clockwise as drawn); holes have negative.
- ``states.rings`` are the state outlines, made from the same arcs and written the
  same way. ``counties.cx`` and ``counties.cy`` are the label points.

Which counties (Connecticut)
----------------------------
The file uses the counties in force on 1 January 2025: the same 3,144 counties and
county equivalents as the Census Bureau's Vintage 2025 population estimates. In
Connecticut that set is the nine planning regions (codes 09110 to 09190), which the
Census Bureau uses in place of the eight old counties (09001 to 09015) since 2022. The
Building Permits Survey county files use the old counties up to 2022 and the planning
regions from 2023, so a Connecticut record before 2023 has no outline here, and a long
Connecticut series needs a bridge from town records. Older permit files also carry
codes with no outline today: Alaska areas renamed or split since 1990, Dade County
(Miami-Dade since 1997), three Virginia cities that became towns, and "balance of
state" rows that are not counties. ``--joins`` prints, for each yearly permit file,
how many of its county codes have an outline and which do not.

Usage
-----
``uv run python scripts/gen_county_shapes.py`` fetches the zip if needed and writes the
two files. ``--check`` exits 0 when the zip's checksum matches the one in the file and a
fresh build equals the file byte for byte, 1 when either differs, and 2 when the zip is
not on disk (``--check --fetch`` downloads it first). ``--joins data/raw/bps`` prints the
join table.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import shapefile

from visionhousing.data.http import HttpClient, sha256_file
from visionhousing.data.registry import REGISTRY_PATH, RegistryError, get_source
from visionhousing.data.sources.boundaries import douglas_peucker

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "cb_2025_county_5m"
OUT_PATH = ROOT / "web" / "js" / "content" / "us-counties.json"
CENTRES_PATH = ROOT / "data" / "context" / "US" / "county_centres.csv"
RAW_DIR = ROOT / "data" / "raw" / "boundaries"
FORMAT = "county-shapes/1"

RAW_BUDGET = 420_000
"""Largest allowed size of the written file, in bytes."""
GZIP_BUDGET = 150_000
"""Largest allowed size of the written file after gzip at ``GZIP_LEVEL``, in bytes."""
GZIP_LEVEL = 6

WIDTH = 2_400
"""Width of the whole-number grid, in grid units."""
HEIGHT = 1_532
"""Height of the whole-number grid, in grid units."""
SCALE = 0.5128
"""Grid units per km in the lower 48 and Hawaii (one grid unit is about 1.95 km)."""
TOLERANCE = 1.0
"""Douglas-Peucker tolerance, in grid units."""
MIN_RING_AREA = 6.0
"""Outlines enclosing less than this many square grid units may be dropped."""
FINER = (0.25, 0.0625, 0.0)
"""Tolerance multipliers tried in turn when an outline that must stay collapses."""
EARTH_RADIUS_KM = 6371.0
KEPT_STATES = frozenset(f"{i:02d}" for i in range(1, 57)) - {"03", "07", "14", "43", "52"}
"""State codes drawn: the 50 states and DC (codes 01 to 56; five codes in that span are unused)."""


@dataclass(frozen=True)
class Region:
    """One part of the map: an Albers equal-area conic and its place on the grid.

    ``lon0`` and ``lat0`` are the centre meridian and the latitude of origin, ``lat1``
    and ``lat2`` the standard parallels (degrees). A projected point (x, y) in km goes
    to grid point ``(dx + scale * x, dy - scale * y)``.
    """

    name: str
    lon0: float
    lat0: float
    lat1: float
    lat2: float
    scale: float
    dx: float
    dy: float

    @property
    def n(self) -> float:
        """The cone constant."""
        return (math.sin(math.radians(self.lat1)) + math.sin(math.radians(self.lat2))) / 2

    @property
    def c(self) -> float:
        """The constant C of the spherical Albers formulas."""
        lat1 = math.radians(self.lat1)
        return math.cos(lat1) ** 2 + 2 * self.n * math.sin(lat1)

    @property
    def rho0(self) -> float:
        """Distance in km from the cone's apex to the latitude of origin."""
        inside = self.c - 2 * self.n * math.sin(math.radians(self.lat0))
        return EARTH_RADIUS_KM * math.sqrt(inside) / self.n


REGIONS: dict[str, Region] = {
    "lower48": Region("lower48", -96.0, 23.0, 29.5, 45.5, SCALE, 1225.0, 1650.0),
    "alaska": Region("alaska", -154.0, 50.0, 55.0, 65.0, SCALE * 0.35, 408.0, 1586.0),
    "hawaii": Region("hawaii", -157.0, 3.0, 8.0, 18.0, SCALE, 873.0, 2408.0),
}
"""The three parts of the map. Alaska is drawn at 35% of the lower 48's scale."""


def region_of(state_fips: str) -> Region:
    """The part of the map a state is drawn in."""
    return REGIONS[{"02": "alaska", "15": "hawaii"}.get(state_fips, "lower48")]


# --------------------------------------------------------------------------- geometry


def project(lonlat: np.ndarray, region: Region) -> np.ndarray:
    """Project longitude and latitude (degrees, shape ``(n, 2)``) to km on the region's cone.

    Longitudes are taken relative to the centre meridian and wrapped to -180..180, so
    the Aleutian islands west of the 180th meridian sit next to the rest of Alaska.
    """
    pts = np.asarray(lonlat, dtype=float).reshape(-1, 2)
    dlon = (pts[:, 0] - region.lon0 + 180.0) % 360.0 - 180.0
    theta = region.n * np.radians(dlon)
    rho = EARTH_RADIUS_KM * np.sqrt(region.c - 2 * region.n * np.sin(np.radians(pts[:, 1])))
    rho /= region.n
    return np.column_stack([rho * np.sin(theta), region.rho0 - rho * np.cos(theta)])


def unproject(xy: np.ndarray, region: Region) -> np.ndarray:
    """Turn km on the region's cone back into longitude and latitude (degrees)."""
    pts = np.asarray(xy, dtype=float).reshape(-1, 2)
    x, y = pts[:, 0], region.rho0 - pts[:, 1]
    rho = np.hypot(x, y)
    theta = np.arctan2(x, y)
    sin_lat = (region.c - (rho * region.n / EARTH_RADIUS_KM) ** 2) / (2 * region.n)
    lat = np.degrees(np.arcsin(np.clip(sin_lat, -1.0, 1.0)))
    lon = (region.lon0 + np.degrees(theta / region.n) + 180.0) % 360.0 - 180.0
    return np.column_stack([lon, lat])


def to_grid(km: np.ndarray, region: Region) -> np.ndarray:
    """Place km on the region's cone onto the grid (floats; y grows downward)."""
    pts = np.asarray(km, dtype=float).reshape(-1, 2)
    return np.column_stack(
        [region.dx + region.scale * pts[:, 0], region.dy - region.scale * pts[:, 1]]
    )


def signed_area(pts: np.ndarray) -> float:
    """Signed area of a closed ring given without its closing point (shoelace formula)."""
    p = np.asarray(pts, dtype=float)
    if len(p) < 3:
        return 0.0
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def centre_of_area(rings: Iterable[np.ndarray]) -> tuple[float, float]:
    """Area-weighted centre of rings whose signs say what they are (holes negative)."""
    total = cx = cy = 0.0
    for ring in rings:
        p = np.asarray(ring, dtype=float)
        if len(p) < 3:
            continue
        x, y = p[:, 0], p[:, 1]
        xn, yn = np.roll(x, -1), np.roll(y, -1)
        cross = x * yn - xn * y
        total += 0.5 * float(cross.sum())
        cx += float(((x + xn) * cross).sum()) / 6.0
        cy += float(((y + yn) * cross).sum()) / 6.0
    if total == 0.0:
        raise ValueError("a county has no area")
    return cx / total, cy / total


def _crossings(rings: Iterable[np.ndarray], y0: float) -> list[float]:
    """The x values where a line across at ``y0`` crosses the rings' edges, sorted."""
    xs: list[float] = []
    for ring in rings:
        a = np.asarray(ring, dtype=float)
        b = np.roll(a, -1, axis=0)
        hit = (a[:, 1] <= y0) != (b[:, 1] <= y0)
        t = (y0 - a[hit, 1]) / (b[hit, 1] - a[hit, 1])
        xs.extend((a[hit, 0] + t * (b[hit, 0] - a[hit, 0])).tolist())
    return sorted(xs)


def _inside(rings: Sequence[np.ndarray], x: float, y: float) -> bool:
    """True when (x, y) is strictly inside the rings by the even-odd rule."""
    xs = _crossings(rings, y)
    return any(a < x < b for a, b in zip(xs[0::2], xs[1::2], strict=False))


def label_point(rings: Sequence[np.ndarray]) -> tuple[int, int]:
    """A whole-number point inside a county for its label (grid units).

    It is the centre of area of the county's largest ring. When that centre falls
    outside the county (a crescent, or a chain of islands), it moves to the middle of
    the widest inside stretch of the horizontal line through it (even-odd rule). The
    point is then rounded to the nearest whole-number point that is inside, looking up
    to two grid units away. A county of only a square grid unit or two (three small
    independent cities in Virginia) may have no whole-number point inside; its label
    point is then the nearest one to its centre, on or next to its outline.
    """
    largest = max(rings, key=lambda r: abs(signed_area(r)))
    x, y = centre_of_area([largest if signed_area(largest) > 0 else largest[::-1]])
    if not _inside(rings, x, y):
        xs = _crossings(rings, y)
        spans = list(zip(xs[0::2], xs[1::2], strict=False))
        if spans:
            a, b = max(spans, key=lambda s: s[1] - s[0])
            x = (a + b) / 2
    near = [(round(x) + i, round(y) + j) for i in range(-2, 3) for j in range(-2, 3)]
    near.sort(key=lambda p: ((p[0] - x) ** 2 + (p[1] - y) ** 2, p))
    return next((p for p in near if _inside(rings, *p)), (round(x), round(y)))


# --------------------------------------------------------------------------- reading

Point = tuple[float, float]


@dataclass
class County:
    """One county as read from the file: codes, names and rings in longitude/latitude.

    ``rings`` are open (no repeated closing point). ``outer[i]`` says whether ring ``i``
    is an outer ring: a shapefile draws outer rings clockwise and holes anticlockwise.
    """

    fips: str
    state_fips: str
    state_abbr: str
    state_name: str
    name: str
    rings: list[tuple[Point, ...]] = field(default_factory=list)
    outer: list[bool] = field(default_factory=list)


def _clean_ring(points: Sequence[Sequence[float]]) -> tuple[Point, ...]:
    out: list[Point] = []
    for x, y in points:
        p = (float(x), float(y))
        if not out or out[-1] != p:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return tuple(out)


def _shapefile_parts(path: Path) -> dict[str, io.BytesIO]:
    parts: dict[str, io.BytesIO] = {}
    with zipfile.ZipFile(path) as zf:
        for info in sorted(zf.infolist(), key=lambda i: i.filename):
            ext = info.filename.rsplit(".", 1)[-1].lower()
            if ext in ("shp", "shx", "dbf") and ext not in parts:
                parts[ext] = io.BytesIO(zf.read(info))
    missing = [e for e in ("shp", "shx", "dbf") if e not in parts]
    if missing:
        raise ValueError(f"{Path(path).name}: the zip lacks a .{', .'.join(missing)} file")
    return parts


def read_county_file(path: Path) -> tuple[list[County], dict[str, tuple[str, int]]]:
    """Read the national county zip.

    Returns:
        ``(counties, left_out)``: the counties of the 50 states and DC sorted by code,
        and, for every other state code in the file, its name and how many records
        were left out.
    """
    parts = _shapefile_parts(Path(path))
    reader = shapefile.Reader(shp=parts["shp"], shx=parts["shx"], dbf=parts["dbf"])
    counties: list[County] = []
    left_out: dict[str, list[Any]] = {}
    try:
        for item in reader.iterShapeRecords():
            a = item.record.as_dict()
            state = str(a["STATEFP"]).strip()
            if state not in KEPT_STATES:
                entry = left_out.setdefault(state, [str(a.get("STATE_NAME") or "").strip(), 0])
                entry[1] += 1
                continue
            county = County(
                fips=str(a["GEOID"]).strip(),
                state_fips=state,
                state_abbr=str(a.get("STUSPS") or "").strip(),
                state_name=str(a.get("STATE_NAME") or "").strip(),
                name=str(a.get("NAMELSAD") or a.get("NAME") or "").strip(),
            )
            shape = item.shape
            if shape.shapeType not in (shapefile.POLYGON, shapefile.POLYGONZ, shapefile.POLYGONM):
                raise ValueError(f"{county.fips}: expected a polygon shape")
            bounds = [*shape.parts, len(shape.points)]
            for start, end in pairwise(bounds):
                ring = _clean_ring(shape.points[start:end])
                if len(ring) >= 3:
                    county.rings.append(ring)
                    county.outer.append(signed_area(np.array(ring)) < 0)
            if not county.rings:
                raise ValueError(f"{county.fips}: no outline in the file")
            counties.append(county)
    finally:
        reader.close()
    if len({c.fips for c in counties}) != len(counties):
        raise ValueError("the county file repeats a county code")
    counties.sort(key=lambda c: c.fips)
    return counties, {k: (v[0], v[1]) for k, v in sorted(left_out.items())}


# --------------------------------------------------------------------------- shared borders


def arc_id(ref: int) -> int:
    """The arc an arc number points to (``~i`` and ``i`` both give ``i``)."""
    return ref if ref >= 0 else ~ref


@dataclass
class Topology:
    """Shared arcs and the rings made of them.

    ``arcs[i]`` is a tuple of points (longitude, latitude) from one junction to the next
    (a closed arc starts and ends on the same point). ``rings[c][r]`` lists the arc
    numbers of ring ``r`` of county ``c``. ``arc_region[i]`` names the map part.
    """

    arcs: list[tuple[Point, ...]]
    rings: list[list[list[int]]]
    arc_region: list[str]


def _junctions(rings: Iterable[tuple[Point, ...]]) -> set[Point]:
    """Points where outlines meet or part: their two neighbours differ between rings."""
    seen: dict[Point, tuple[Point, Point]] = {}
    junctions: set[Point] = set()
    for ring in rings:
        n = len(ring)
        for i, p in enumerate(ring):
            a, b = ring[i - 1], ring[(i + 1) % n]
            pair = (a, b) if a <= b else (b, a)
            if seen.setdefault(p, pair) != pair:
                junctions.add(p)
    return junctions


def build_topology(counties: Sequence[County]) -> Topology:
    """Cut every ring at the junctions and keep each arc once."""
    junctions = _junctions(r for c in counties for r in c.rings)
    arcs: list[tuple[Point, ...]] = []
    arc_region: list[str] = []
    index: dict[tuple[Point, ...], int] = {}

    def ref(seq: tuple[Point, ...], region: str) -> int:
        at = index.get(seq)
        if at is not None:
            return at
        at = index.get(seq[::-1])
        if at is not None:
            return ~at
        index[seq] = len(arcs)
        arcs.append(seq)
        arc_region.append(region)
        return len(arcs) - 1

    rings: list[list[list[int]]] = []
    for county in counties:
        region = region_of(county.state_fips).name
        county_rings = []
        for ring in county.rings:
            cuts = [i for i, p in enumerate(ring) if p in junctions]
            if not cuts:  # an island, or an outline shared whole: one closed arc
                k = ring.index(min(ring))
                seq = ring[k:] + ring[:k]
                county_rings.append([ref((*seq, seq[0]), region)])
                continue
            rot = ring[cuts[0] :] + ring[: cuts[0]]
            stops = [i - cuts[0] for i in cuts] + [len(rot)]
            refs = []
            for s, e in pairwise(stops):
                seq = rot[s : e + 1] if e < len(rot) else (*rot[s:], rot[0])
                refs.append(ref(tuple(seq), region))
            county_rings.append(refs)
        rings.append(county_rings)
    return Topology(arcs, rings, arc_region)


# --------------------------------------------------------------------------- simplify


def simplify_arc(pts: np.ndarray, tolerance: float) -> np.ndarray:
    """Simplify one arc (grid floats); its two ends are always kept.

    A closed arc is cut at the point farthest from its start and each half is
    simplified on its own, so it keeps at least three points.
    """

    def open_line(p: np.ndarray) -> np.ndarray:
        return p if tolerance <= 0 or len(p) <= 2 else p[douglas_peucker(p, tolerance)]

    if len(pts) > 3 and np.array_equal(pts[0], pts[-1]):
        far = int(np.argmax(np.hypot(*(pts - pts[0]).T)))
        return np.vstack([open_line(pts[: far + 1]), open_line(pts[far:])[1:]])
    return open_line(pts)


def _round(pts: np.ndarray) -> np.ndarray:
    """Round to whole grid units and drop repeated points (an arc keeps two points)."""
    q = np.rint(pts).astype(np.int64)
    keep = np.ones(len(q), dtype=bool)
    keep[1:] = np.any(q[1:] != q[:-1], axis=1)
    q = q[keep]
    return np.vstack([q, q]) if len(q) == 1 else q


def ring_points(refs: Sequence[int], arcs: Sequence[np.ndarray]) -> np.ndarray:
    """The points of a ring made of arc numbers, without its closing point."""
    out = []
    for k, r in enumerate(refs):
        pts = arcs[r] if r >= 0 else arcs[~r][::-1]
        out.append(pts if k == 0 else pts[1:])
    pts = np.vstack(out)
    if len(pts) > 1 and np.array_equal(pts[0], pts[-1]):
        pts = pts[:-1]
    return pts


def ring_ok(pts: np.ndarray, min_area: float = 0.0) -> bool:
    """True when a ring has three or more distinct points and encloses some area."""
    if len(pts) < 3 or len({(int(x), int(y)) for x, y in pts}) < 3:
        return False
    area = abs(signed_area(pts))
    return area > 0 and area >= min_area


@dataclass
class Drawn:
    """The simplified, rounded map: grid arcs and, per county, the ring numbers kept."""

    arcs: list[np.ndarray]
    kept: list[list[int]]
    dropped: int


def draw(counties: Sequence[County], topo: Topology, tolerance: float = TOLERANCE) -> Drawn:
    """Project, simplify and round the arcs; choose which rings to keep.

    Each county keeps its largest ring, and a county keeps a hole when another
    county's largest ring fills it (a county inside another). These rings are redrawn
    at finer tolerances (``FINER``) until they have three or more points and some area.
    Every other ring (small islands, lakes, small pieces of a county inside another)
    is kept only when it still encloses at least ``MIN_RING_AREA``.

    Raises:
        ValueError: If a ring that must stay collapses even with no simplification
            (the grid is too coarse for that county).
    """
    full = [
        to_grid(project(np.array(a), REGIONS[r]), REGIONS[r])
        for a, r in zip(topo.arcs, topo.arc_region, strict=True)
    ]
    largest: list[int] = []
    filled_by: dict[int, set[int]] = defaultdict(set)
    for c, rings in enumerate(topo.rings):
        areas = [abs(signed_area(ring_points(refs, full))) for refs in rings]
        largest.append(max(range(len(rings)), key=lambda i: (areas[i], -i)))
        for r in rings[largest[c]]:
            filled_by[arc_id(r)].add(c)
    must = [
        [
            i == largest[c]
            or (not counties[c].outer[i] and any(filled_by[arc_id(r)] - {c} for r in refs))
            for i, refs in enumerate(rings)
        ]
        for c, rings in enumerate(topo.rings)
    ]
    level = [0] * len(full)
    grid = [_round(simplify_arc(p, tolerance)) for p in full]
    while True:
        bad: set[int] = set()
        for c, rings in enumerate(topo.rings):
            for i, refs in enumerate(rings):
                if must[c][i] and not ring_ok(ring_points(refs, grid)):
                    if all(level[arc_id(r)] >= len(FINER) for r in refs):
                        raise ValueError(
                            f"{counties[c].fips}: an outline collapses even unsimplified; "
                            "use a finer grid"
                        )
                    bad.update(arc_id(r) for r in refs)
        if not bad:
            break
        for a in sorted(bad):
            if level[a] < len(FINER):
                grid[a] = _round(simplify_arc(full[a], tolerance * FINER[level[a]]))
                level[a] += 1
    kept: list[list[int]] = []
    dropped = 0
    for c, rings in enumerate(topo.rings):
        mine = [
            i
            for i, refs in enumerate(rings)
            if must[c][i] or ring_ok(ring_points(refs, grid), MIN_RING_AREA)
        ]
        dropped += len(rings) - len(mine)
        kept.append(mine)
    return Drawn(grid, kept, dropped)


# --------------------------------------------------------------------------- states


def _ends(ref: int, arcs: Sequence[np.ndarray]) -> tuple[tuple[int, int], tuple[int, int]]:
    pts = arcs[ref] if ref >= 0 else arcs[~ref][::-1]
    return (int(pts[0][0]), int(pts[0][1])), (int(pts[-1][0]), int(pts[-1][1]))


def state_rings(
    counties: Sequence[County],
    rings: Sequence[Sequence[Sequence[int]]],
    arcs: Sequence[np.ndarray],
) -> tuple[list[str], list[list[list[int]]], int]:
    """Join each state's edge arcs (used by one of its rings only) into closed rings.

    The arcs keep the direction their county walks them, so state rings come out with
    outer rings positive and holes negative. Returns ``(state codes, rings per state,
    chains left open)``. An open chain could only come from a tiny island split between
    two counties where one part was dropped; it is left out of the state outline.
    """
    by_state: dict[str, list[int]] = defaultdict(list)
    for c, county in enumerate(counties):
        by_state[county.state_fips].append(c)
    codes = sorted(by_state)
    out: list[list[list[int]]] = []
    open_chains = 0
    for code in codes:
        refs = [r for c in by_state[code] for ring in rings[c] for r in ring]
        count = Counter(arc_id(r) for r in refs)
        edge = [r for r in refs if count[arc_id(r)] == 1]
        starts: dict[tuple[int, int], list[int]] = defaultdict(list)
        for r in edge:
            starts[_ends(r, arcs)[0]].append(r)
        used: set[int] = set()
        state = []
        for first in edge:
            if first in used:
                continue
            chain = [first]
            used.add(first)
            begin, end = _ends(first, arcs)
            while end != begin:
                nxt = next((r for r in starts[end] if r not in used), None)
                if nxt is None:
                    break
                chain.append(nxt)
                used.add(nxt)
                end = _ends(nxt, arcs)[1]
            if end == begin:
                state.append(chain)
            else:
                open_chains += 1
        out.append(state)
    return codes, out, open_chains


# --------------------------------------------------------------------------- encode


def delta_refs(refs: Sequence[int]) -> list[int]:
    """Write a ring's arc numbers as the first one, then each one's change from the last."""
    return [refs[0], *(b - a for a, b in pairwise(refs))] if refs else []


def undelta_refs(coded: Sequence[int]) -> list[int]:
    """Undo :func:`delta_refs`."""
    return [int(v) for v in np.cumsum(coded)] if len(coded) else []


def decode(
    doc: dict[str, Any],
) -> tuple[list[np.ndarray], list[list[list[int]]], list[list[list[int]]]]:
    """Read a written file back: ``(grid arcs, county rings, state rings)`` as plain numbers."""
    xy = np.asarray(doc["arcs"]["xy"], dtype=np.int64).reshape(-1, 2)
    pts = np.cumsum(xy, axis=0)
    arcs = np.split(pts, np.cumsum(doc["arcs"]["points"])[:-1])
    county = [[undelta_refs(r) for r in rings] for rings in doc["counties"]["rings"]]
    state = [[undelta_refs(r) for r in rings] for rings in doc["states"]["rings"]]
    return arcs, county, state


def render(doc: dict[str, Any]) -> str:
    """The file text: compact JSON with one top-level key per line (stable byte for byte)."""
    lines = [
        f"{json.dumps(k)}:{json.dumps(v, separators=(',', ':'), ensure_ascii=False)}"
        for k, v in doc.items()
    ]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def gzip_size(text: str) -> int:
    """Bytes after gzip at :data:`GZIP_LEVEL` with no time stamp."""
    return len(gzip.compress(text.encode("utf-8"), compresslevel=GZIP_LEVEL, mtime=0))


def over_budget(text: str) -> list[str]:
    """Plain sentences for every budget the text breaks (empty when it fits)."""
    raw, packed = len(text.encode("utf-8")), gzip_size(text)
    problems = []
    if raw > RAW_BUDGET:
        problems.append(f"{raw:,} bytes, over the {RAW_BUDGET:,} byte budget")
    if packed > GZIP_BUDGET:
        problems.append(f"{packed:,} bytes after gzip, over the {GZIP_BUDGET:,} byte budget")
    return problems


# --------------------------------------------------------------------------- build


@dataclass
class Built:
    """What one build produced: the file text, the centre rows and a few counts."""

    text: str
    centres: list[dict[str, str]]
    stats: dict[str, Any]


def _orient(refs: list[int], arcs: Sequence[np.ndarray], outer: bool) -> list[int]:
    """Walk a ring so outer rings have positive signed area and holes negative."""
    if (signed_area(ring_points(refs, arcs)) > 0) == outer:
        return refs
    return [~r for r in reversed(refs)]


def build(zip_path: Path, source: Any, *, tolerance: float = TOLERANCE) -> Built:
    """Build the file text and the centre rows from the county zip.

    Args:
        zip_path: The downloaded zip.
        source: The registry entry (``id``, ``name``, ``publisher``, ``vintage``,
            ``licence`` and ``url()`` are read).
        tolerance: Douglas-Peucker tolerance in grid units.
    """
    zip_path = Path(zip_path)
    counties, left_out = read_county_file(zip_path)
    topo = build_topology(counties)
    drawn = draw(counties, topo, tolerance)

    # Orient the kept rings, then number the arcs in order of first use; each arc is
    # stored in the direction the first county to use it walks it.
    order: dict[int, int] = {}
    flip: dict[int, bool] = {}
    walked: list[list[list[int]]] = []
    for c, county in enumerate(counties):
        mine = [_orient(list(topo.rings[c][i]), drawn.arcs, county.outer[i]) for i in drawn.kept[c]]
        for refs in mine:
            for r in refs:
                if arc_id(r) not in order:
                    order[arc_id(r)] = len(order)
                    flip[arc_id(r)] = r < 0
        walked.append(mine)
    first_use = sorted(order, key=order.__getitem__)
    arcs = [drawn.arcs[a][::-1] if flip[a] else drawn.arcs[a] for a in first_use]

    def renumber(r: int) -> int:
        a = arc_id(r)
        return order[a] if (r >= 0) != flip[a] else ~order[a]

    county_rings = [[[renumber(r) for r in refs] for refs in rings] for rings in walked]
    codes, s_rings, open_chains = state_rings(counties, county_rings, arcs)

    xy: list[int] = []
    prev = np.zeros((1, 2), dtype=np.int64)
    for pts in arcs:
        xy.extend(np.diff(np.vstack([prev, pts]), axis=0).ravel().tolist())
        prev = pts[-1:]

    cx: list[int] = []
    cy: list[int] = []
    centres: list[dict[str, str]] = []
    for c, county in enumerate(counties):
        gx, gy = label_point([ring_points(refs, arcs) for refs in county_rings[c]])
        cx.append(gx)
        cy.append(gy)
        region = region_of(county.state_fips)
        km = [project(np.array(r), region) for r in county.rings]
        signed = [
            p if (signed_area(p) > 0) == outer else p[::-1]
            for p, outer in zip(km, county.outer, strict=True)
        ]
        lon, lat = unproject(np.array([centre_of_area(signed)]), region)[0]
        centres.append(
            {
                "fips": county.fips,
                "state": county.state_abbr,
                "name": county.name,
                "lon": f"{lon:.5f}",
                "lat": f"{lat:.5f}",
            }
        )

    state_info = {c.state_fips: (c.state_abbr, c.state_name) for c in counties}
    insets: dict[str, list[int]] = {}
    for part in ("alaska", "hawaii"):
        pts = [arcs[order[a]] for a in first_use if topo.arc_region[a] == part]
        if pts:
            allp = np.vstack(pts)
            insets[part] = [int(v) for v in (*allp.min(axis=0), *allp.max(axis=0))]
    doc: dict[str, Any] = {
        "format": FORMAT,
        "about": (
            "County outlines for the national map, written by scripts/gen_county_shapes.py "
            "from the source below; do not edit by hand. That script's notes say how to "
            "read this file."
        ),
        "source": {
            "id": source.id,
            "name": source.name,
            "publisher": source.publisher,
            "url": source.url(),
            "vintage": source.vintage,
            "licence": source.licence,
            "sha256": sha256_file(zip_path),
            "bytes": zip_path.stat().st_size,
        },
        "frame": {
            "width": WIDTH,
            "height": HEIGHT,
            "y": "down",
            "projection": (
                "Albers equal-area conic on a sphere of radius 6,371 km. Lower 48 and DC: "
                "standard parallels 29.5 and 45.5 N, centre 96 W, origin 23 N. Alaska: 55 "
                "and 65 N, 154 W, 50 N, drawn at 35% scale. Hawaii: 8 and 18 N, 157 W, 3 N."
            ),
            "km_per_unit": {k: round(1.0 / r.scale, 3) for k, r in REGIONS.items()},
            "insets": insets,
        },
        "simplify": {
            "tolerance": tolerance,
            "min_ring_area": MIN_RING_AREA,
            "rings_dropped": drawn.dropped,
        },
        "arcs": {"points": [len(p) for p in arcs], "xy": xy},
        "counties": {
            "fips": [c.fips for c in counties],
            "name": [c.name for c in counties],
            "rings": [[delta_refs(refs) for refs in rings] for rings in county_rings],
            "cx": cx,
            "cy": cy,
        },
        "states": {
            "fips": codes,
            "abbr": [state_info[s][0] for s in codes],
            "name": [state_info[s][1] for s in codes],
            "rings": [[delta_refs(refs) for refs in rings] for rings in s_rings],
        },
        "left_out": {
            "reason": "The map covers the 50 states and DC; Puerto Rico and the island "
            "areas are not drawn.",
            "states": {k: {"name": v[0], "records": v[1]} for k, v in left_out.items()},
        },
    }
    text = render(doc)
    stats = {
        "counties": len(counties),
        "states": len(codes),
        "arcs": len(arcs),
        "points": int(sum(len(p) for p in arcs)),
        "source_points": int(sum(len(r) for c in counties for r in c.rings)),
        "rings_dropped": drawn.dropped,
        "open_state_chains": open_chains,
        "raw_bytes": len(text.encode("utf-8")),
        "gzip_bytes": gzip_size(text),
    }
    return Built(text, centres, stats)


def write_centres(rows: Sequence[dict[str, str]], path: Path) -> None:
    """Write the centres side file (one row per county, sorted by code)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=["fips", "state", "name", "lon", "lat"], lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)
    part = path.with_name(path.name + ".part")
    part.write_text(buf.getvalue(), encoding="utf-8")
    part.replace(path)


# --------------------------------------------------------------------------- fetch and check


def raw_path(source: Any, raw_dir: Path = RAW_DIR) -> Path:
    """Where the zip is kept: the registry address's file name in the raw folder."""
    return Path(raw_dir) / source.url().rsplit("/", 1)[-1]


def fetch(source: Any, raw_dir: Path = RAW_DIR, client: HttpClient | None = None) -> Path:
    """Download the zip into the raw folder unless it is already there; return its path."""
    dest = raw_path(source, raw_dir)
    if not dest.is_file():
        (client or HttpClient()).download(source.url(), dest)
    return dest


def check(out: Path, zip_path: Path, source: Any) -> tuple[int, str]:
    """Compare the written file with a fresh build from the zip: ``(exit code, message)``."""
    out, zip_path = Path(out), Path(zip_path)
    if not out.is_file():
        return 1, f"{out.name} is missing"
    recorded = json.loads(out.read_text(encoding="utf-8")).get("source", {})
    if recorded.get("url") != source.url():
        return (
            1,
            f"{out.name} was built from {recorded.get('url')}, the registry says {source.url()}",
        )
    if not zip_path.is_file():
        return 2, f"{zip_path.name} is not on disk; run with --check --fetch to download it"
    digest = sha256_file(zip_path)
    if digest != recorded.get("sha256"):
        return 1, (
            f"{zip_path.name} has checksum {digest[:12]}..., the file records "
            f"{str(recorded.get('sha256'))[:12]}..."
        )
    built = build(zip_path, source)
    if built.text != out.read_text(encoding="utf-8"):
        return 1, f"{out.name} is out of date: a fresh build differs"
    problems = over_budget(built.text)
    return (1, "; ".join(problems)) if problems else (0, "up to date")


# --------------------------------------------------------------------------- joins


def join_table(fips: Iterable[str], bps_dir: Path) -> list[dict[str, Any]]:
    """For each Building Permits Survey county file, its codes with and without an outline."""
    from visionhousing.data.sources.bps import parse_county_annual

    have = set(fips)
    rows = []
    for path in sorted(Path(bps_dir).glob("co[12][0-9][0-9][0-9]a.txt")):
        year = int(re.findall(r"\d{4}", path.name)[0])
        table = parse_county_annual(path.read_bytes().decode("latin-1"), year)
        names = dict(zip(table["geoid"].astype(str), table["name"].astype(str), strict=True))
        missing = [f"{c} {names[c].strip()}" for c in sorted(names) if c not in have]
        rows.append(
            {
                "year": year,
                "codes": len(names),
                "joined": len(names) - len(missing),
                "not_joined": missing,
            }
        )
    return rows


# --------------------------------------------------------------------------- command


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT_PATH, help="the outlines file")
    p.add_argument("--centres", type=Path, default=CENTRES_PATH, help="the centres side file")
    p.add_argument("--raw", type=Path, default=RAW_DIR, help="folder that keeps the zip")
    p.add_argument("--registry", type=Path, default=REGISTRY_PATH, help="source registry file")
    p.add_argument("--check", action="store_true", help="fail if the file is out of date")
    p.add_argument("--fetch", action="store_true", help="with --check: download the zip if missing")
    p.add_argument("--joins", type=Path, metavar="BPS_DIR", help="print the permit-file join table")
    args = p.parse_args(argv)
    try:
        source = get_source(SOURCE_ID, args.registry)
    except RegistryError as err:
        print(f"{err}; add the {SOURCE_ID} entry to the source registry first")
        return 1
    if args.joins:
        if not args.out.is_file():
            print(f"{args.out.name} is missing; write it first")
            return 1
        fips = json.loads(args.out.read_text(encoding="utf-8"))["counties"]["fips"]
        for row in join_table(fips, args.joins):
            without = "; ".join(row["not_joined"]) or "none"
            print(
                f"{row['year']}: {row['joined']} of {row['codes']} codes joined; without: {without}"
            )
        return 0
    if args.check:
        zip_path = fetch(source, args.raw) if args.fetch else raw_path(source, args.raw)
        code, message = check(args.out, zip_path, source)
        print(message)
        return code
    zip_path = fetch(source, args.raw)
    built = build(zip_path, source)
    problems = over_budget(built.text)
    if problems:
        print("not written: " + "; ".join(problems) + "; raise TOLERANCE or shrink the grid")
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    part = args.out.with_name(args.out.name + ".part")
    part.write_text(built.text, encoding="utf-8")
    part.replace(args.out)
    write_centres(built.centres, args.centres)
    s = built.stats
    print(
        f"{args.out.name}: {s['counties']:,} counties ({s['states']} states, DC counted as one), "
        f"{s['arcs']:,} arcs, {s['points']:,} points (from {s['source_points']:,}); "
        f"{s['raw_bytes']:,} bytes, {s['gzip_bytes']:,} after gzip; "
        f"{s['rings_dropped']} small rings dropped"
    )
    print(f"{args.centres.name}: {len(built.centres):,} centres")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
