"""Write the census tract outlines the map draws inside a picked county.

Plain-language summary
----------------------
When a reader picks a county on the map, the map draws that county's census tracts as
real outlines, filled by the tract classes of the scenario in view. The outlines come
from the state data pack that ``make data`` builds: ``data/packs/<ST>/boundaries/tracts/
<county>.geojson``, the Census Bureau's cartographic boundary file for tracts (registry
id ``cb_2020_tract``, 1:500,000), already simplified at the pack's own tolerance
(``TRACT_TOLERANCE`` in ``src/visionhousing/data/sources/boundaries.py``, about 40 m).
The pack is git-ignored; this script turns it into small files the site can carry:

    web/public/data/tract-outlines/<ST>/<county>.json   one county's tracts
    web/public/data/tract-outlines/<ST>/index.json      the state's list of counties

They sit beside the state folders, not in them: ``visionhousing export-static`` clears a
state's folder before it writes it, and a state's own size budget counts only that folder.

The browser reads one county's file only when that county is picked, so the outlines
never slow the first load. The outlines are drawing only, never used to measure area.

Homes today
-----------
With no reform on, the map shades each tract by the homes it has today, per square
kilometre of land: the pack's tract table (``data/packs/<ST>/tracts.csv.gz``) gives the
housing units (American Community Survey 2020-2024, ``acs5_summary_file``) and the land
area (2020 Census blocks, ``tiger_2020_tabblock``). This script divides one by the other,
rounds it (three significant figures) and puts each tract in one of five fixed classes
(``DENSITY_BREAKS``, the same in every state, so a colour means the same thing anywhere).
A tract the table leaves out (open water) has no value and no class. It is a background
fact for the map, never an input to any estimate.

Steps
-----
1. **Read** each county file of the pack. Every point is a whole number of 1/100,000
   degree (the pack rounds to 5 decimals), so points match exactly.
2. **Find shared borders.** Two neighbouring tracts usually carry the same border points.
   Each outline is cut where three or more outlines meet (or where two part), and each
   stretch between two such points is kept once, as an "arc". An outline becomes a list
   of arc numbers. A border kept once is simplified once, so two neighbours that shared
   it still share it afterwards.
3. **Simplify** each arc a little more with the Douglas-Peucker method (the same function
   the pack uses), at ``TOLERANCE`` degrees (about 5 m, an eighth of the pack's own
   tolerance): this drops points that sit almost on a straight line and keeps the shapes
   as the pack drew them. Distances are measured with longitude scaled by the cosine of
   the county's latitude. Arc ends are never moved. An outline that would fall below
   three distinct points keeps its arcs unsimplified.
4. **Encode** each point as the change from the point before it (small whole numbers take
   fewer characters) and write one file per county, with sorted keys and no spaces, so a
   second run writes the same bytes. Files of counties no longer in the pack are removed.

How to read a county file (``format: tract-outlines/1``)
--------------------------------------------------------
- ``arcs.n[i]`` is the number of points in arc ``i``. ``arcs.xy`` holds the x, y pairs of
  all arcs in order, each the change from the point before it (the first point of an arc
  follows the last point of the arc before it; the very first starts from 0, 0). Divide
  by ``scale`` (100,000) for longitude and latitude.
- ``tracts.shape[t]`` is tract ``t``'s polygons; a polygon is its rings (the first is the
  outer ring, the rest are holes); a ring is a list of arc numbers. ``i`` means arc ``i``
  as stored and ``~i`` (``-i - 1``) arc ``i`` walked backwards. Join the arcs of a ring,
  dropping the first point of every arc after the first; the ring ends where it starts.
- ``tracts.geoid`` and ``tracts.name`` are the tract codes and names as the pack has them.
  web/js/lib/tract-outlines.js decodes the same way, and ``decode`` below is its twin.

Usage
-----
``uv run python scripts/gen_tract_outlines.py`` writes every state that has a pack;
``--state PA`` (repeatable) picks states; ``--check`` exits 0 when the files on disk equal a
fresh build byte for byte, 1 when any differs, and 2 when no pack has tract outlines.
``make tract-outlines`` runs it for every pack; ``make export-static STATE=PA`` runs it for
that state after the export.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from visionhousing.data.sources.boundaries import TRACT_TOLERANCE, douglas_peucker

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "data" / "packs"
OUT = ROOT / "web" / "public" / "data"
FOLDER = "tract-outlines"
FORMAT = "tract-outlines/1"
SOURCE_ID = "cb_2020_tract"
SCALE = 100_000
TOLERANCE = 0.00005
"""Extra Douglas-Peucker tolerance in degrees (about 5 m; the pack's own is 0.0004)."""
DENSITY_BREAKS = (50, 250, 1000, 2500)
"""Homes per square km where the five "homes today" classes part (drawing only: no estimate
reads them). Over the ten states, about a quarter of tracts are under 50 and a tenth over 2,500."""
DENSITY_SOURCES = ["acs5_summary_file", "tiger_2020_tabblock"]
STATE_GZIP_BUDGET = 700_000
"""Largest compressed size of one state's outline files together (gzip level 6, bytes)."""

Point = tuple[int, int]


# --------------------------------------------------------------------------- read


@dataclass
class Tract:
    """One tract: its code, name and polygons (each a list of open rings of points)."""

    geoid: str
    name: str
    polygons: list[list[tuple[Point, ...]]]


def _open_ring(coords: Sequence[Sequence[float]]) -> tuple[Point, ...]:
    """A ring as whole-number points, without repeats and without its closing point."""
    out: list[Point] = []
    for x, y in coords:
        p = (round(float(x) * SCALE), round(float(y) * SCALE))
        if not out or out[-1] != p:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return tuple(out)


def read_county(path: Path) -> list[Tract]:
    """Read one pack county file (GeoJSON) and return its tracts, sorted by code."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    tracts = []
    for f in doc.get("features", []):
        props = f.get("properties") or {}
        geom = f.get("geometry") or {}
        geoid = str(props.get("geoid", ""))
        if len(geoid) != 11 or geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        polygons = []
        for poly in polys:
            rings = [_open_ring(r) for r in poly]
            rings = [r for r in rings if len(r) >= 3]
            if rings:
                polygons.append(rings)
        if polygons:
            tracts.append(Tract(geoid, str(props.get("name", "")), polygons))
    return sorted(tracts, key=lambda t: t.geoid)


# --------------------------------------------------------------------------- topology


def junctions(rings: Iterable[tuple[Point, ...]]) -> set[Point]:
    """Points where outlines meet or part: their two neighbours differ between rings."""
    seen: dict[Point, tuple[Point, Point]] = {}
    out: set[Point] = set()
    for ring in rings:
        n = len(ring)
        for i, p in enumerate(ring):
            a, b = ring[i - 1], ring[(i + 1) % n]
            pair = (a, b) if a <= b else (b, a)
            if seen.setdefault(p, pair) != pair:
                out.add(p)
    return out


@dataclass
class Topology:
    """Shared arcs (tuples of points) and, per tract, polygons of rings of arc numbers."""

    arcs: list[tuple[Point, ...]]
    shapes: list[list[list[list[int]]]]


def build_topology(tracts: Sequence[Tract]) -> Topology:
    """Cut every ring at the junctions and keep each arc once (``~i``: arc i backwards)."""
    cuts_at = junctions(r for t in tracts for poly in t.polygons for r in poly)
    arcs: list[tuple[Point, ...]] = []
    index: dict[tuple[Point, ...], int] = {}

    def ref(seq: tuple[Point, ...]) -> int:
        at = index.get(seq)
        if at is not None:
            return at
        at = index.get(seq[::-1])
        if at is not None:
            return ~at
        index[seq] = len(arcs)
        arcs.append(seq)
        return len(arcs) - 1

    shapes = []
    for tract in tracts:
        polys = []
        for poly in tract.polygons:
            rings = []
            for ring in poly:
                cuts = [i for i, p in enumerate(ring) if p in cuts_at]
                if not cuts:  # an island, or an outline shared whole: one closed arc
                    k = ring.index(min(ring))
                    seq = ring[k:] + ring[:k]
                    rings.append([ref((*seq, seq[0]))])
                    continue
                rot = ring[cuts[0] :] + ring[: cuts[0]]
                stops = [i - cuts[0] for i in cuts] + [len(rot)]
                refs = []
                for s, e in pairwise(stops):
                    seq = rot[s : e + 1] if e < len(rot) else (*rot[s:], rot[0])
                    refs.append(ref(tuple(seq)))
                rings.append(refs)
            polys.append(rings)
        shapes.append(polys)
    return Topology(arcs, shapes)


# --------------------------------------------------------------------------- simplify


def simplify_arc(pts: tuple[Point, ...], tolerance: float, kx: float) -> tuple[Point, ...]:
    """Simplify one arc; its two ends stay. A closed arc is cut at its farthest point first."""
    if tolerance <= 0 or len(pts) <= 2:
        return pts
    arr = np.asarray(pts, dtype=float)
    arr[:, 0] *= kx

    def open_line(lo: int, hi: int) -> list[int]:
        keep = douglas_peucker(arr[lo : hi + 1], tolerance)
        return [lo + int(i) for i in keep]

    if len(pts) > 3 and pts[0] == pts[-1]:
        far = int(np.argmax(np.hypot(*(arr - arr[0]).T)))
        keep = open_line(0, far) + open_line(far, len(pts) - 1)[1:]
    else:
        keep = open_line(0, len(pts) - 1)
    return tuple(pts[i] for i in keep)


def ring_points(refs: Sequence[int], arcs: Sequence[tuple[Point, ...]]) -> list[Point]:
    """The points of a ring made of arc numbers, closed (its last point is its first)."""
    out: list[Point] = []
    for k, r in enumerate(refs):
        seq = arcs[r] if r >= 0 else arcs[~r][::-1]
        out.extend(seq if k == 0 else seq[1:])
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out


def _ring_ok(pts: Sequence[Point]) -> bool:
    return len(set(pts)) >= 3


def simplify(topo: Topology, tolerance_units: float, kx: float) -> list[tuple[Point, ...]]:
    """Every arc simplified; arcs of a ring that would collapse keep all their points."""
    keep_whole: set[int] = set()
    while True:
        arcs = [
            a if i in keep_whole else simplify_arc(a, tolerance_units, kx)
            for i, a in enumerate(topo.arcs)
        ]
        bad = {
            ~r if r < 0 else r
            for shape in topo.shapes
            for poly in shape
            for ring in poly
            if not _ring_ok(ring_points(ring, arcs))
            for r in ring
        } - keep_whole
        if not bad:
            return arcs
        keep_whole |= bad


# --------------------------------------------------------------------------- write


def read_homes(path: Path) -> dict[str, tuple[int, float]]:
    """The pack's tract table: {geoid: (housing units, land area in square km)}."""
    out: dict[str, tuple[int, float]] = {}
    if not path.is_file():
        return out
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                units = round(float(row["housing_units"]))
                km2 = float(row["land_area_m2"]) / 1e6
            except (KeyError, TypeError, ValueError):
                continue
            out[str(row["geoid"])] = (units, km2)
    return out


def sig3(x: float) -> float | int:
    """A value to three significant figures (whole numbers from 100 up)."""
    if x == 0:
        return 0
    r = float(f"{x:.3g}")
    return int(r) if r >= 100 else r


def homes_today(geoids: Sequence[str], homes: dict[str, tuple[int, float]]) -> dict[str, list]:
    """Per tract: housing units, homes per square km and its class (None where unknown)."""
    units, density, cls = [], [], []
    for g in geoids:
        u, km2 = homes.get(g, (None, 0.0))
        if u is None or not km2 > 0 or u < 0:
            units.append(u)
            density.append(None)
            cls.append(None)
            continue
        d = u / km2
        units.append(u)
        density.append(sig3(d))
        cls.append(sum(d >= b for b in DENSITY_BREAKS))
    return {"units": units, "per_km2": density, "class": cls}


def county_doc(
    state: str,
    county: str,
    tracts: Sequence[Tract],
    tolerance: float = TOLERANCE,
    homes: dict[str, tuple[int, float]] | None = None,
) -> dict[str, Any]:
    """The county file's content (see the module note for how to read it)."""
    topo = build_topology(tracts)
    lat = [p[1] for a in topo.arcs for p in a]
    lat0 = (sum(lat) / len(lat) / SCALE) if lat else 0.0
    kx = math.cos(math.radians(lat0))
    arcs = simplify(topo, tolerance * SCALE, kx)
    n, xy = [], []
    x0 = y0 = 0
    for a in arcs:
        n.append(len(a))
        for x, y in a:
            xy += [x - x0, y - y0]
            x0, y0 = x, y
    return {
        "format": FORMAT,
        "state": state,
        "county": county,
        "scale": SCALE,
        "arcs": {"n": n, "xy": xy},
        "tracts": {
            "geoid": [t.geoid for t in tracts],
            "name": [t.name for t in tracts],
            "shape": topo.shapes,
            "homes": homes_today([t.geoid for t in tracts], homes or {}),
        },
        "homes": {
            "breaks": list(DENSITY_BREAKS),
            "sources": DENSITY_SOURCES,
            "unit": "homes per square km",
            "vintage": "ACS 2020-2024",
        },
    }


def decode(doc: dict[str, Any]) -> dict[str, list[list[list[list[float]]]]]:
    """Each tract's polygons in longitude and latitude (the browser's decoder's twin)."""
    scale = doc["scale"]
    xy = doc["arcs"]["xy"]
    arcs: list[tuple[Point, ...]] = []
    x = y = k = 0
    for count in doc["arcs"]["n"]:
        pts = []
        for _ in range(count):
            x += xy[k]
            y += xy[k + 1]
            k += 2
            pts.append((x, y))
        arcs.append(tuple(pts))
    out = {}
    for geoid, shape in zip(doc["tracts"]["geoid"], doc["tracts"]["shape"], strict=True):
        out[geoid] = [
            [[[px / scale, py / scale] for px, py in ring_points(ring, arcs)] for ring in poly]
            for poly in shape
        ]
    return out


def render(doc: dict[str, Any]) -> str:
    """The file text: sorted keys, no spaces, one trailing newline (the same bytes every run)."""
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def build_state(state: str, packs: Path = PACKS, tolerance: float = TOLERANCE) -> dict[str, str]:
    """Every file of one state's outline folder: {file name: text}. Empty with no pack."""
    folder = packs / state / "boundaries" / "tracts"
    files: dict[str, str] = {}
    counties = []
    count = 0
    homes = read_homes(packs / state / "tracts.csv.gz")
    for path in sorted(folder.glob("*.geojson")) if folder.is_dir() else []:
        tracts = read_county(path)
        if not tracts:
            continue
        county = path.stem
        files[f"{county}.json"] = render(county_doc(state, county, tracts, tolerance, homes))
        counties.append(county)
        count += len(tracts)
    if not files:
        return {}
    files["index.json"] = render(
        {
            "format": FORMAT,
            "state": state,
            "source": SOURCE_ID,
            "pack_tolerance_deg": TRACT_TOLERANCE,
            "tolerance_deg": tolerance,
            "counties": counties,
            "tracts": count,
        }
    )
    return files


def gzip_size(files: dict[str, str]) -> int:
    """The files' compressed size together (each file gzipped at level 6, as the host sends it)."""
    return sum(len(gzip.compress(t.encode("utf-8"), 6, mtime=0)) for t in files.values())


def pack_states(packs: Path = PACKS) -> list[str]:
    """The states whose pack has tract outlines."""
    if not packs.is_dir():
        return []
    return sorted(p.name for p in packs.iterdir() if (p / "boundaries" / "tracts").is_dir())


def main(argv: list[str] | None = None) -> int:
    """Write the outline files (or, with --check, compare them with a fresh build)."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--state", action="append", help="state code (repeatable; default: every pack)")
    ap.add_argument(
        "--packs", type=Path, default=PACKS, help="the packs folder (default data/packs)"
    )
    ap.add_argument(
        "--out", type=Path, default=OUT, help="the site data folder (default web/public/data)"
    )
    ap.add_argument(
        "--check", action="store_true", help="fail if a file differs from a fresh build"
    )
    args = ap.parse_args(argv)
    states = [s.upper() for s in args.state] if args.state else pack_states(args.packs)
    built = {st: build_state(st, args.packs) for st in states}
    built = {st: f for st, f in built.items() if f}
    if not built:
        print(
            f"no pack with tract outlines in {args.packs} ({', '.join(states) or 'none asked'})",
            file=sys.stderr,
        )
        return 2 if args.check else 0
    stale = []
    total_raw = total_gz = 0
    for st, files in built.items():
        folder = args.out / FOLDER / st
        raw = sum(len(t.encode("utf-8")) for t in files.values())
        gz = gzip_size(files)
        total_raw += raw
        total_gz += gz
        if gz > STATE_GZIP_BUDGET:
            print(
                f"{st}: {gz:,} bytes compressed, over the {STATE_GZIP_BUDGET:,} budget",
                file=sys.stderr,
            )
            return 1
        old = {p.name for p in folder.glob("*.json")} if folder.is_dir() else set()
        if args.check:
            for name, text in files.items():
                path = folder / name
                if not path.is_file() or path.read_text(encoding="utf-8") != text:
                    stale.append(f"{FOLDER}/{st}/{name}")
            stale += [
                f"{FOLDER}/{st}/{name} (not in the pack)" for name in sorted(old - set(files))
            ]
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for name in sorted(old - set(files)):
            (folder / name).unlink()
        for name, text in files.items():
            path = folder / name
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8")
        print(f"{st}: {len(files) - 1} counties, {raw:,} bytes ({gz:,} compressed)")
    if args.check:
        if stale:
            print(
                "stale tract outlines (run python scripts/gen_tract_outlines.py):", file=sys.stderr
            )
            for s in stale:
                print(f"  {s}", file=sys.stderr)
            return 1
        return 0
    print(f"all: {total_raw:,} bytes ({total_gz:,} compressed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
