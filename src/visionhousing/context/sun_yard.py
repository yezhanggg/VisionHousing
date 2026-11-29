"""Sunny yards: the share of single-family lots whose yard gets a few hours of direct sun.

Plain-language summary
----------------------
The question: of the single-family lots in a state, how many have a yard where
at least half of the open ground gets two hours or more of direct sun on the
equinox? That is the garden test in BRE BR 209, *Site layout planning for
daylight and sunlight* (third edition, 2022): at least half of a garden should
get at least two hours of sun on 21 March. The same test is shown for
21 December (the hardest day, our choice) and a six-hour test for 21 June
("full sun" for lawns and planting). The equinox is shown twice, because the
sun is the same on 20 March and 22 September but the trees are not: bare in
March ("leaves off"), in leaf in September ("leaves on").

This is background context. Nothing here enters the estimate.

**How one tile is measured** (:func:`measure_tile`). A tile is a square of
ground about 400 m across (the *core*) with a 150 m margin around it, on a
1 m grid. The readers in :mod:`visionhousing.context.sun_sources` give the
bare ground, the building footprints with heights, the lots (where open lot
lines exist) and tree heights. Four surfaces are built: ground plus buildings
(no trees); the same with tree crowns solid; buildings at the high end of
their height range with crowns solid; buildings at the low end with no trees.
For every 30-minute step of each day with the sun at least 3 degrees up, the
shadow of each surface is cast on the ground (:func:`shadow_mask`), and each
ground cell's hours of direct sun are added up.

**The shadow sweep.** A cell is in shadow when something between it and the
sun stands above the line to the sun. :func:`shadow_mask` answers that for
every cell at once: it walks the grid in lines that point at the sun, and
along each line keeps a running maximum of ``height + distance x tan(sun
altitude)``. A cell is shaded when that running maximum, over the cells on
the sun's side, is above its own ``height + distance x tan(altitude)``. Lines
are drawn on the grid by rounding (one cell sideways at most per step), and
:func:`march_mask`, a slow cell-by-cell walk along the same lines, gives the
same answer exactly; the tests check it.

**Yards.** Where lot lines are open (MassGIS parcels in Massachusetts; the
Philadelphia Water Department parcels in Philadelphia), a yard is the lot's
open ground: lot cells not under a building. A lot counts as single-family
when its assessor use code says so (Massachusetts, codes 101x) or when most of
its building area is in buildings that USA Structures calls "Single Family
Dwelling" (Philadelphia). Elsewhere the yard is estimated
(:func:`proxy_yards`): the open ground within 15 m of a single-family building
that is nearer to it than to any other building. Lots and buildings count when
their single-family building's centre is inside the core. A lot is
**attached** when its building touches a building on another lot (row and
twin houses), else detached.

**Per lot, per day:** the yard is sunny when at least half of its cells get at
least the day's threshold of hours. Three readings give a range:

- *central*: buildings at their central height; a tree crown lets through a
  set share of the sun (more with leaves off, less in leaf);
- *low*: buildings at the high end, crowns solid, and sun lower than
  atan(20 m / margin) counted as blocked by something beyond the margin;
- *high*: buildings at the low end and no trees.

Only counts leave a tile: lots, lots with a measurable yard, sunny lots under
each reading, by day and attached or detached. No lot-level value is kept.

**Sample and scale-up** (:func:`plan_sample`, :func:`aggregate`). Tiles are
drawn with a fixed seed, in proportion to single-family homes, within strata
of area type (urban, suburban, rural, as in the state pack) and the tract's
main single-family type (detached or attached). A stratum's share is the mean
of its tiles' shares; the range is the 5th percentile of a tile bootstrap of
the low reading to the 95th percentile of the high reading. In tiles with
estimated yards the range is widened by the gap between the estimate and real
lots, measured where both exist. A tract's share is modelled: its detached
and attached homes (American Community Survey, in the state pack) times the
share for its area type and building type. Counties and the state add tracts
up by single-family homes.

Settings live in ``assumptions/context/sun.yaml`` (section ``yard``). The
command ``visionhousing context-sun-yard sample --state ST`` measures tiles
(resumable: each tile's counts are saved under ``data/context/_raw/sun/ST``),
and ``... aggregate --state ST`` writes ``data/context/ST/sun_yard.json``,
which :mod:`visionhousing.context.indicators.sun` turns into context records.

Limits, largest first: trees (their heights are an imagery model, and the
share of sun a crown lets through is a setting); building heights (measured
in few places, modelled or imputed elsewhere); lot lines (real only where
open); clear sky; four days; far hills beyond the margin are not seen.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.context.store import DATA_ROOT, state_dir, write_bytes
from visionhousing.context.sun_geometry import SETTINGS_PATH, day_track, load_sun_settings
from visionhousing.features.planar import GridSpec, fill_rings, rings_bounds
from visionhousing.ledger.loader import ROOT

__all__ = [
    "DAYS",
    "FILE_NAME",
    "TileLayers",
    "add_parser",
    "aggregate",
    "command",
    "day_steps",
    "hours_grid",
    "lot_counts",
    "march_mask",
    "measure_tile",
    "plan_sample",
    "proxy_yards",
    "shadow_mask",
    "thin_first",
    "tiles_per_stratum",
    "yard_settings",
]

FILE_NAME = "sun_yard.json"
SCHEMA = "visionhousing-sun-yard-v1"
DAYS = ("dec21", "mar20", "jun21", "sep22")
READINGS = ("low", "central", "high")
TYPES = ("detached", "attached")
WORK_ROOT = DATA_ROOT / "_raw" / "sun"
"""Per-tile counts (git-ignored); one JSON file per tile, so a run resumes."""
PACKS = ROOT / "data" / "packs"


def yard_settings(path: Path | str | None = None) -> dict[str, Any]:
    """The ``yard`` section of ``assumptions/context/sun.yaml``, with the year and days."""
    data = load_sun_settings(path)
    out = dict(data["yard"])
    out["year"] = int(data["year"])
    out["days"] = data["days"]
    return out


def tiles_per_stratum(settings: dict[str, Any], state: str) -> int:
    """Planned tiles per stratum for a state.

    ``tiles_per_stratum`` is one number or a mapping by state with a ``default``.
    """
    value = settings["tiles_per_stratum"]
    if isinstance(value, dict):
        return int(value.get(state, value["default"]))
    return int(value)


def thin_first(tiles: list[dict[str, Any]], done: set[str]) -> list[dict[str, Any]]:
    """The tile list in the order to measure it: the thinnest strata first.

    Round by round, each stratum's next tile in the seeded order; inside a
    round the strata with the fewest tiles already measured go first. Only the
    order of measuring changes: the tiles (and so the sample) are the seeded
    list, and a stratum's first tiles are always measured before its later
    ones.
    """
    have: dict[str, int] = {}
    for t in tiles:
        have.setdefault(str(t["stratum"]), 0)
        if t["id"] in done:
            have[str(t["stratum"])] += 1
    rank: dict[str, int] = {}
    keyed = []
    for pos, t in enumerate(tiles):
        s = str(t["stratum"])
        k = rank.get(s, 0)
        rank[s] = k + 1
        keyed.append(((0 if t.get("validation") else 1, k, have[s], s, pos), t))
    return [t for _, t in sorted(keyed, key=lambda kv: kv[0])]


# ---------------------------------------------------------------- the shadow sweep


def _frame(shape: tuple[int, int], az_deg: float) -> tuple[bool, bool, bool, float]:
    """How to turn the grid so the sweep runs along rows, away from the sun.

    Returns ``(transpose, flip_rows, flip_cols, u)``: in the turned grid,
    moving one row away from the sun moves ``u`` columns (0 <= u <= 1).
    """
    a = math.radians(az_deg)
    # toward the sun: north = -row, east = +col
    to_r, to_c = -math.cos(a), math.sin(a)
    transpose = abs(to_c) > abs(to_r)
    if transpose:
        to_r, to_c = to_c, to_r
    away_r, away_c = -to_r, -to_c
    flip_rows = away_r < 0
    u = away_c / abs(away_r) if away_r != 0 else 0.0
    flip_cols = u < 0
    return transpose, flip_rows, flip_cols, abs(u)


def _turn(a: np.ndarray, transpose: bool, flip_rows: bool, flip_cols: bool) -> np.ndarray:
    if transpose:
        a = a.T
    if flip_rows:
        a = a[::-1]
    if flip_cols:
        a = a[:, ::-1]
    return a


def _unturn(a: np.ndarray, transpose: bool, flip_rows: bool, flip_cols: bool) -> np.ndarray:
    if flip_cols:
        a = a[:, ::-1]
    if flip_rows:
        a = a[::-1]
    if transpose:
        a = a.T
    return a


def _lines(n: int, u: float) -> np.ndarray:
    """Sideways offset of the sweep line at each step (rounded to whole cells)."""
    return np.rint(np.arange(n) * u).astype(np.int64)


def shadow_mask(
    surface: np.ndarray,
    receiver: np.ndarray,
    cell: float,
    altitude_deg: float,
    azimuth_deg: float,
) -> np.ndarray:
    """Cells in shadow (True) for one sun position, by a sheared running-maximum sweep.

    Args:
        surface: Height of everything that can block the sun (metres), row 0 north.
        receiver: Height of the point that receives sun in each cell (for a yard,
            the ground).
        cell: Cell size on the ground (metres).
        altitude_deg: Sun altitude (degrees above the horizon); at or below 0
            every cell is in shadow.
        azimuth_deg: Sun bearing, clockwise from north.

    Nothing outside the grid blocks the sun.
    """
    if altitude_deg <= 0:
        return np.ones(surface.shape, dtype=bool)
    tr, fr, fc, u = _frame(surface.shape, azimuth_deg)
    h = _turn(np.asarray(surface, dtype=np.float64), tr, fr, fc)
    r = _turn(np.asarray(receiver, dtype=np.float64), tr, fr, fc)
    n, m = h.shape
    off = _lines(n, u)
    widest = int(off[-1]) if n else 0
    dk = cell * math.hypot(1.0, u) * math.tan(math.radians(altitude_deg))
    rise = (np.arange(n, dtype=np.float64) * dk)[:, None]
    j = np.arange(m)[None, :] - off[:, None] + widest
    rows = np.broadcast_to(np.arange(n)[:, None], (n, m))
    sheared = np.full((n, m + widest), -np.inf)
    sheared[rows, j] = h + rise
    best = np.maximum.accumulate(sheared, axis=0)
    before = np.vstack([np.full((1, m + widest), -np.inf), best[:-1]])
    shaded = before[rows, j] > r + rise
    return np.ascontiguousarray(_unturn(shaded, tr, fr, fc))


def march_mask(
    surface: np.ndarray,
    receiver: np.ndarray,
    cell: float,
    altitude_deg: float,
    azimuth_deg: float,
) -> np.ndarray:
    """The same answer as :func:`shadow_mask`, by walking from each cell toward the sun.

    Slow (cells x steps); kept as the reference the tests compare the sweep with.
    """
    if altitude_deg <= 0:
        return np.ones(surface.shape, dtype=bool)
    tr, fr, fc, u = _frame(surface.shape, azimuth_deg)
    h = _turn(np.asarray(surface, dtype=np.float64), tr, fr, fc)
    r = _turn(np.asarray(receiver, dtype=np.float64), tr, fr, fc)
    n, m = h.shape
    off = _lines(n, u)
    dk = cell * math.hypot(1.0, u) * math.tan(math.radians(altitude_deg))
    out = np.zeros((n, m), dtype=bool)
    for i in range(n):
        for c in range(m):
            for k in range(1, i + 1):
                ii = i - k
                cc = c - int(off[i]) + int(off[ii])
                if not 0 <= cc < m:
                    break
                if h[ii, cc] > r[i, c] + k * dk:
                    out[i, c] = True
                    break
    return np.ascontiguousarray(_unturn(out, tr, fr, fc))


# ---------------------------------------------------------------- sun steps and hours


def day_steps(
    day: date, lat: float, lon: float, step_minutes: float, min_altitude: float
) -> list[tuple[float, float, float]]:
    """``(solar hour, altitude, azimuth)`` at the middle of each step with the sun high enough."""
    n = round(24 * 60 / step_minutes)
    hours = (np.arange(n) + 0.5) * step_minutes / 60.0
    track = day_track(day, lat, lon, hours)
    keep = np.asarray(track.altitude) >= min_altitude
    return [
        (float(h), float(a), float(z))
        for h, a, z in zip(
            hours[keep],
            np.asarray(track.altitude)[keep],
            np.asarray(track.azimuth)[keep],
            strict=True,
        )
    ]


def hours_grid(
    surface: np.ndarray,
    receiver: np.ndarray,
    cell: float,
    steps: list[tuple[float, float, float]],
    step_minutes: float,
    *,
    blocked_below: float | None = None,
) -> np.ndarray:
    """Hours of direct sun per cell over the steps (each step counts ``step_minutes``).

    ``blocked_below``: steps with the sun lower than this altitude count as
    blocked everywhere (the low reading's "something beyond the margin").
    """
    lit = np.zeros(surface.shape, dtype=np.float32)
    for _, alt, az in steps:
        if blocked_below is not None and alt < blocked_below:
            continue
        lit += ~shadow_mask(surface, receiver, cell, alt, az)
    return lit * (step_minutes / 60.0)


# ---------------------------------------------------------------- burning layers


def burn_ids(
    grid: GridSpec, shapes: list[list[np.ndarray]], order: np.ndarray | None = None
) -> np.ndarray:
    """Grid of shape ids (-1 = none); a cell takes the last shape (in ``order``) over it."""
    out = np.full((grid.rows, grid.cols), -1, dtype=np.int32)
    idx = range(len(shapes)) if order is None else order
    x0, y0, x1, y1 = grid.bbox
    for k in idx:
        rings = shapes[k]
        if not rings:
            continue
        bx0, by0, bx1, by1 = rings_bounds(rings)
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        rows, cols = grid.window(bx0, by0, bx1, by1)
        if rows.stop <= rows.start or cols.stop <= cols.start:
            continue
        inside = fill_rings(grid.sub(rows, cols), rings)
        part = out[rows, cols]
        part[inside] = k
    return out


def touching(ids: np.ndarray, n: int | None = None) -> np.ndarray:
    """Per id (``n`` ids): True when one of its cells shares an edge with another id's cell."""
    top = int(ids.max()) + 1 if ids.size and ids.max() >= 0 else 0
    out = np.zeros(max(top, n or 0), dtype=bool)
    for a, b in ((ids[:, :-1], ids[:, 1:]), (ids[:-1, :], ids[1:, :])):
        hit = (a >= 0) & (b >= 0) & (a != b)
        out[a[hit]] = True
        out[b[hit]] = True
    return out


def proxy_yards(building_ids: np.ndarray, distance_cells: int) -> np.ndarray:
    """Open ground given to the nearest building within a distance (cells): an id grid.

    The ids spread from every building one ring of cells at a time (the 8
    neighbours of a cell), for ``distance_cells`` rings; a cell reached by two
    buildings in the same ring goes to the lower id. Building cells hold -1 in
    the result.
    """
    label = building_ids.astype(np.int64, copy=True)
    rows, cols = label.shape
    big = np.iinfo(np.int64).max
    for _ in range(int(distance_cells)):
        cand = np.full(label.shape, big, dtype=np.int64)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                src = np.full(label.shape, -1, dtype=np.int64)
                src[max(-dr, 0) : rows - max(dr, 0), max(-dc, 0) : cols - max(dc, 0)] = label[
                    max(dr, 0) : rows - max(-dr, 0), max(dc, 0) : cols - max(-dc, 0)
                ]
                cand = np.where(src >= 0, np.minimum(cand, src), cand)
        label = np.where((label < 0) & (cand < big), cand, label)
    label[building_ids >= 0] = -1
    return label.astype(np.int32)


# ---------------------------------------------------------------- lots


def lot_counts(
    lot_ids: np.ndarray,
    yard: np.ndarray,
    hours: np.ndarray,
    threshold_h: float,
    lots: np.ndarray,
    *,
    min_cells: int,
    half: float,
) -> tuple[np.ndarray, np.ndarray]:
    """For each lot in ``lots``: (has a measurable yard, yard is sunny).

    A yard is measurable with at least ``min_cells`` cells; it is sunny when at
    least ``half`` of its cells get ``threshold_h`` hours or more.
    """
    n = int(max(lot_ids.max(), lots.max() if len(lots) else -1)) + 1
    sel = yard & (lot_ids >= 0)
    cells = np.bincount(lot_ids[sel], minlength=n)
    sunny = np.bincount(lot_ids[sel], weights=(hours[sel] >= threshold_h - 1e-6), minlength=n)
    c = cells[lots]
    ok = c >= min_cells
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(c > 0, sunny[lots] / np.maximum(c, 1), 0.0)
    return ok, ok & (share >= half)


# ---------------------------------------------------------------- one tile


@dataclass
class TileLayers:
    """Everything one tile needs, on its own grid (row 0 north, ``cell`` metres on the ground).

    Attributes:
        ground: Bare-earth elevation (m); NaN where missing.
        canopy: Tree height above ground (m); 0 where no tree.
        buildings: Footprints, each a list of rings in grid map units.
        heights: ``(n, 3)`` low, central, high height per building (m).
        single_family: Per building, True for a single-family dwelling.
        lots: Lot outlines (rings), or ``None`` to estimate yards.
        lot_single_family: Per lot, True when the lot is single-family by its
            use code; ``None`` to decide by building area.
        grid: The grid in map units (Web Mercator metres).
        cell: Cell size on the ground (m).
        core: ``(row0, row1, col0, col1)`` of the core inside the grid.
    """

    ground: np.ndarray
    canopy: np.ndarray
    buildings: list[list[np.ndarray]]
    heights: np.ndarray
    single_family: np.ndarray
    lots: list[list[np.ndarray]] | None
    lot_single_family: np.ndarray | None
    grid: GridSpec
    cell: float
    core: tuple[int, int, int, int]
    centres: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))


def _centres(grid: GridSpec, ids: np.ndarray, n: int) -> np.ndarray:
    """Row and column of each id's mean cell (NaN when it has no cell)."""
    rr, cc = np.nonzero(ids >= 0)
    k = ids[rr, cc]
    cnt = np.bincount(k, minlength=n).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.bincount(k, weights=rr, minlength=n) / cnt
        c = np.bincount(k, weights=cc, minlength=n) / cnt
    return np.column_stack([r, c])


def _surfaces(layers: TileLayers, bids: np.ndarray, which: int) -> tuple[np.ndarray, np.ndarray]:
    """(buildings only, buildings and solid trees) for height column ``which``."""
    g = layers.ground
    h = np.zeros_like(g)
    on = bids >= 0
    h[on] = layers.heights[bids[on], which]
    built = g + h
    trees = np.where(on, 0.0, layers.canopy)
    return built, np.maximum(built, g + trees)


def measure_tile(
    layers: TileLayers,
    settings: dict[str, Any],
    lat: float,
    lon: float,
    *,
    readings: tuple[str, ...] = READINGS,
    keep_flags: bool = False,
) -> dict[str, Any]:
    """Count lots, measurable yards and sunny yards in one tile, by day, type and reading.

    ``readings`` limits the work to some readings (the validation runs only
    ``central``). With ``keep_flags`` the result also holds, under ``_flags``,
    each lot's central answer by day, in memory only, for the validation
    comparison; it is never written.
    """
    cfg = settings
    g = layers.ground
    missing = ~np.isfinite(g)
    if missing.all():
        raise ValueError("no ground elevation in the tile")
    fill = float(np.nanmedian(g))
    layers.ground = np.where(missing, fill, g).astype(np.float64)
    canopy = np.where(layers.canopy >= float(cfg["tree_min_height_m"]), layers.canopy, 0.0)
    layers.canopy = canopy.astype(np.float64)
    nb = len(layers.buildings)
    order = np.argsort(layers.heights[:, 1], kind="stable") if nb else np.zeros(0, dtype=int)
    bids = burn_ids(layers.grid, layers.buildings, order)
    layers.canopy[bids >= 0] = 0.0
    centres = _centres(layers.grid, bids, nb)
    r0, r1, c0, c1 = layers.core
    in_core = (
        np.isfinite(centres[:, 0])
        & (centres[:, 0] >= r0)
        & (centres[:, 0] < r1)
        & (centres[:, 1] >= c0)
        & (centres[:, 1] < c1)
    )
    sf_b = np.asarray(layers.single_family, dtype=bool) & in_core
    open_ground = (bids < 0) & ~missing
    # Yards: real lots, or the estimate.
    homes: dict[str, Any] = {}
    proxy = proxy_yards(bids, round(float(cfg["proxy_distance_m"]) / layers.cell))
    proxy_sf = np.flatnonzero(sf_b)
    att_b = touching(bids, nb)
    homes["proxy"] = (proxy, open_ground & (proxy >= 0), proxy_sf, att_b[proxy_sf])
    lot_source = "estimate"
    if layers.lots is not None:
        lot_source = "lots"
        lids = burn_ids(layers.grid, layers.lots)
        nl = len(layers.lots)
        bcell = bids >= 0
        build_cells = np.bincount(lids[bcell & (lids >= 0)], minlength=nl)
        sf_cells = np.bincount(
            lids[bcell & (lids >= 0)],
            weights=np.asarray(layers.single_family, bool)[bids[bcell & (lids >= 0)]],
            minlength=nl,
        )
        if layers.lot_single_family is not None:
            is_sf = np.asarray(layers.lot_single_family, bool) & (build_cells > 0)
        else:
            is_sf = (build_cells > 0) & (sf_cells >= 0.5 * np.maximum(build_cells, 1))
        # a lot is in the core when the centre of its building cells is
        lot_bc = _centres(layers.grid, np.where(bcell, lids, -1), nl)
        lot_core = (
            np.isfinite(lot_bc[:, 0])
            & (lot_bc[:, 0] >= r0)
            & (lot_bc[:, 0] < r1)
            & (lot_bc[:, 1] >= c0)
            & (lot_bc[:, 1] < c1)
        )
        sel = np.flatnonzero(is_sf & lot_core)
        att = touching(np.where(bcell, lids, -1), nl)[sel]
        homes["lots"] = (lids, open_ground & (lids >= 0), sel, att)
    # Hours per reading and day.
    cell = layers.cell
    step = float(cfg["step_minutes"])
    far = math.degrees(math.atan(float(cfg["far_obstruction_m"]) / float(cfg["buffer_m"])))
    built_c, trees_c = _surfaces(layers, bids, 1)
    built_lo, _ = _surfaces(layers, bids, 0)
    _, trees_hi = _surfaces(layers, bids, 2)
    rec = layers.ground
    year = int(cfg["year"])
    out: dict[str, Any] = {"lot_source": lot_source, "days": {}}
    main = "lots" if "lots" in homes else "proxy"
    flags: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    t0 = time.perf_counter()
    for day in DAYS:
        d = cfg["days"][day]
        steps = day_steps(
            date(year, int(d["month"]), int(d["day"])),
            lat,
            lon,
            step,
            float(cfg["min_altitude_deg"]),
        )
        hours: dict[str, np.ndarray] = {}
        if "central" in readings:
            a = hours_grid(built_c, rec, cell, steps, step)
            b = hours_grid(trees_c, rec, cell, steps, step)
            tau = float(cfg["transmissivity"][cfg["leaves"][day]])
            hours["central"] = b + tau * (a - b)
        if "low" in readings:
            hours["low"] = hours_grid(trees_hi, rec, cell, steps, step, blocked_below=far)
        if "high" in readings:
            hours["high"] = hours_grid(built_lo, rec, cell, steps, step)
        thr = float(cfg["thresholds_h"][day])
        day_out: dict[str, Any] = {"steps": len(steps)}
        for kind, (ids, yard, sel, att) in homes.items():
            per: dict[str, Any] = {}
            for reading in readings:
                ok, sunny = lot_counts(
                    ids,
                    yard,
                    hours[reading],
                    thr,
                    sel,
                    min_cells=round(float(cfg["min_yard_m2"]) / cell**2),
                    half=float(cfg["half_share"]),
                )
                if keep_flags and reading == "central" and kind == main:
                    flags[day] = (ok, sunny)
                for t in TYPES:
                    m = att if t == "attached" else ~att
                    row = per.setdefault(t, {"lots": int(m.sum()), "measured": int((ok & m).sum())})
                    row[reading] = int((sunny & m).sum())
            day_out[kind] = per
        out["days"][day] = day_out
    out["seconds_sweep"] = round(time.perf_counter() - t0, 1)
    core = (slice(r0, r1), slice(c0, c1))
    out["canopy_share_core"] = round(float((layers.canopy[core] > 0).mean()), 4)
    out["buildings_core"] = int(in_core.sum())
    out["single_family_buildings_core"] = int(sf_b.sum())
    if keep_flags:
        out["_flags"] = flags
    return out


# ---------------------------------------------------------------- sample design


def _tracts(state: str, pack: Path | None = None) -> pd.DataFrame:
    folder = pack or PACKS / state
    t = pd.read_csv(
        folder / "tracts.csv.gz",
        dtype={"geoid": str, "county": str},
        usecols=["geoid", "county", "area_type", "units_1_detached", "units_1_attached"],
    )
    t["building_type"] = np.where(t.units_1_attached > t.units_1_detached, "attached", "detached")
    t["stratum"] = t.area_type + "-" + t.building_type
    return t


def plan_sample(
    state: str,
    settings: dict[str, Any],
    *,
    pack: Path | None = None,
    per_stratum: int | None = None,
) -> list[dict[str, Any]]:
    """The seeded tile list: per stratum, block points drawn in proportion to single-family homes.

    Blocks are drawn without replacement (key ``u ** (1 / weight)``, largest
    first; a block's weight is its housing units times its tract's
    single-family share); a block closer than one core width to a tile already
    chosen is skipped, so tiles do not overlap. The order is fixed by the seed,
    so asking for more tiles later keeps the earlier ones.
    """
    folder = pack or PACKS / state
    n_want = int(per_stratum) if per_stratum is not None else tiles_per_stratum(settings, state)
    tracts = _tracts(state, folder).set_index("geoid")
    blocks = pd.read_csv(folder / "blocks.csv.gz", dtype={"geoid": str, "tract": str})
    blocks = blocks[blocks.tract.isin(tracts.index)].copy()
    hu = pd.read_csv(
        folder / "tracts.csv.gz", dtype={"geoid": str}, usecols=["geoid", "housing_units"]
    ).set_index("geoid")
    tr = tracts.join(hu)
    sf_share = (
        ((tr.units_1_detached + tr.units_1_attached) / tr.housing_units.where(tr.housing_units > 0))
        .fillna(0)
        .clip(0, 1)
    )
    blocks["w"] = blocks.housing_units.fillna(0) * blocks.tract.map(sf_share).fillna(0)
    blocks["stratum"] = blocks.tract.map(tr.stratum)
    blocks = blocks[blocks.w > 0]
    seed = int(hashlib.sha256(f"{settings['seed']}-{state}".encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    blocks["key"] = np.log(rng.random(len(blocks))) / blocks.w.to_numpy()
    blocks = blocks.sort_values(["stratum", "key"], ascending=[True, False])
    core = float(settings["core_m"])
    tiles: list[dict[str, Any]] = []
    for stratum, group in blocks.groupby("stratum", sort=True):
        chosen: list[tuple[float, float]] = []
        for b in group.itertuples():
            if len(chosen) >= n_want:
                break
            kx = 111320.0 * math.cos(math.radians(b.lat))
            if any(
                abs((b.lon - x) * kx) < core and abs((b.lat - y) * 110574.0) < core
                for x, y in chosen
            ):
                continue
            chosen.append((b.lon, b.lat))
            tiles.append(
                {
                    "id": f"{state}-{stratum}-{len(chosen):03d}",
                    "state": state,
                    "stratum": stratum,
                    "block": b.geoid,
                    "tract": b.tract,
                    "county": b.tract[:5],
                    "lon": round(float(b.lon), 6),
                    "lat": round(float(b.lat), 6),
                }
            )
    return tiles


def validation_tiles(
    state: str, settings: dict[str, Any], *, pack: Path | None = None
) -> list[dict[str, Any]]:
    """Extra seeded tiles inside the validation county (where measured heights exist)."""
    v = settings.get("validation") or {}
    if v.get("state") != state:
        return []
    folder = pack or PACKS / state
    blocks = pd.read_csv(folder / "blocks.csv.gz", dtype={"geoid": str, "tract": str})
    blocks = blocks[blocks.tract.str.startswith(str(v["county"])) & (blocks.housing_units > 0)]
    rng = np.random.default_rng(int(settings["seed"]) + 7)
    blocks = blocks.assign(key=np.log(rng.random(len(blocks))) / blocks.housing_units.to_numpy())
    blocks = blocks.sort_values("key", ascending=False)
    tracts = _tracts(state, folder).set_index("geoid")
    out: list[dict[str, Any]] = []
    for b in blocks.itertuples():
        if len(out) >= int(v["tiles"]):
            break
        out.append(
            {
                "id": f"{state}-validation-{len(out) + 1:03d}",
                "state": state,
                "stratum": tracts.stratum.get(b.tract, ""),
                "block": b.geoid,
                "tract": b.tract,
                "county": b.tract[:5],
                "lon": round(float(b.lon), 6),
                "lat": round(float(b.lat), 6),
                "validation": True,
            }
        )
    return out


# ---------------------------------------------------------------- aggregation


def _tile_share(
    tile: dict[str, Any], day: str, btype: str, reading: str, min_lots: int
) -> float | None:
    rows = tile["result"]["days"][day]
    kind = "lots" if "lots" in rows else "proxy"
    row = rows[kind][btype]
    if row["measured"] < min_lots:
        return None
    return row[reading] / row["measured"]


def _proxy_gaps(tiles: list[dict[str, Any]], min_lots: int) -> dict[str, dict[str, Any]]:
    """Estimated-yard share minus real-lot share (central reading) in tiles with both.

    By area type (the first word of the stratum) and pooled over all area types
    (``all``); each day gives the number of tiles, the mean gap and its 10th and
    90th percentiles.
    """
    found: dict[str, dict[str, list[float]]] = {}
    for t in tiles:
        area = str(t.get("stratum", "")).split("-")[0] or "all"
        for day in DAYS:
            rows = t["result"]["days"][day]
            if "lots" not in rows:
                continue
            real = sum(rows["lots"][b]["measured"] for b in TYPES)
            est = sum(rows["proxy"][b]["measured"] for b in TYPES)
            if real < min_lots or est < min_lots:
                continue
            gap = sum(rows["proxy"][b]["central"] for b in TYPES) / est - (
                sum(rows["lots"][b]["central"] for b in TYPES) / real
            )
            for key in (area, "all"):
                found.setdefault(key, {}).setdefault(day, []).append(gap)
    out: dict[str, dict[str, Any]] = {}
    for key, days in found.items():
        for day, gaps in days.items():
            g = np.asarray(gaps)
            out.setdefault(key, {})[day] = {
                "n": len(gaps),
                "mean": round(float(g.mean()), 4),
                "p10": round(float(np.quantile(g, 0.1)), 4),
                "p90": round(float(np.quantile(g, 0.9)), 4),
            }
    return out


def _gap_for(gaps: dict[str, dict[str, Any]], area: str, day: str, min_tiles: int) -> dict | None:
    """The area type's gap when enough tiles measured it, else the pooled one."""
    own = gaps.get(area, {}).get(day)
    if own and own["n"] >= min_tiles:
        return own
    return gaps.get("all", {}).get(day)


def aggregate(
    state: str,
    *,
    settings: dict[str, Any] | None = None,
    work: Path | None = None,
    pack: Path | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Stratum shares from the measured tiles, then modelled tract, county and state shares.

    Writes ``<root>/<ST>/sun_yard.json`` and returns its content.
    """
    cfg = settings or yard_settings()
    folder = (work or WORK_ROOT) / state / "tiles"
    tiles = [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]
    sample = [t for t in tiles if not t.get("validation") and "result" in t]
    min_report = int(cfg["min_tiles_to_report"])
    if not sample:
        raise FileNotFoundError(f"no measured sun tiles for {state} in {folder}")
    min_lots = int(cfg["min_lots_per_tile"])
    calib = [
        json.loads(p.read_text())
        for p in sorted((work or WORK_ROOT).glob("*/tiles/*.json"))
        if p.parent.parent.name in cfg["yard_calibration_states"]
    ]
    gaps = _proxy_gaps([t for t in calib if "result" in t], min_lots)
    min_gap_tiles = int(cfg["yard_calibration_min_tiles"])
    tr = _tracts(state, pack)
    w = tr.groupby("stratum")[["units_1_detached", "units_1_attached"]].sum()
    by_stratum: dict[str, list[dict[str, Any]]] = {}
    for t in sample:
        by_stratum.setdefault(t["stratum"], []).append(t)
    rng = np.random.default_rng(int(cfg["seed"]))
    reps = int(cfg["bootstrap"]["draws"])
    lo_q, hi_q = (float(q) for q in cfg["bootstrap"]["band"])
    area_types = sorted(set(tr.area_type))

    def shares(day: str, btype: str, reading: str, s: str) -> np.ndarray:
        vals = []
        for t in by_stratum.get(s, []):
            v = _tile_share(t, day, btype, reading, min_lots)
            if v is None:
                continue
            gap = _gap_for(gaps, s.split("-")[0], day, min_gap_tiles)
            if t["result"]["lot_source"] == "estimate" and gap is not None:
                v -= {"low": gap["p90"], "central": gap["mean"], "high": gap["p10"]}[reading]
            vals.append(min(max(v, 0.0), 1.0))
        return np.asarray(vals)

    cells: dict[str, Any] = {}
    for area in area_types:
        for btype in TYPES:
            col = "units_1_detached" if btype == "detached" else "units_1_attached"
            strata = [s for s in w.index if s.startswith(area + "-")]
            entry: dict[str, Any] = {
                "homes": int(w.loc[strata, col].sum()) if strata else 0,
                "days": {},
            }
            for day in DAYS:
                per_reading: dict[str, Any] = {}
                tiles_used = 0
                for reading in READINGS:
                    parts = [(s, shares(day, btype, reading, s)) for s in strata]
                    parts = [(s, v) for s, v in parts if len(v)]
                    if not parts:
                        continue
                    weights = np.array([float(w.loc[s, col]) for s, _ in parts])
                    if weights.sum() <= 0:
                        continue
                    weights = weights / weights.sum()
                    point = float(
                        sum(wt * v.mean() for wt, (_, v) in zip(weights, parts, strict=True))
                    )
                    boot = np.zeros(reps)
                    for wt, (_, v) in zip(weights, parts, strict=True):
                        pick = rng.integers(0, len(v), size=(reps, len(v)))
                        boot += wt * v[pick].mean(axis=1)
                    per_reading[reading] = {
                        "point": point,
                        "boot_lo": float(np.quantile(boot, lo_q)),
                        "boot_hi": float(np.quantile(boot, hi_q)),
                    }
                    tiles_used = max(tiles_used, sum(len(v) for _, v in parts))
                if len(per_reading) == len(READINGS) and tiles_used < min_report:
                    entry.setdefault("too_few_tiles", {})[day] = tiles_used
                elif len(per_reading) == len(READINGS):
                    central = per_reading["central"]["point"]
                    low = min(per_reading["low"]["boot_lo"], central)
                    high = max(per_reading["high"]["boot_hi"], central)
                    entry["days"][day] = {
                        "value": round(central, 4),
                        "low": round(low, 4),
                        "high": round(high, 4),
                        "sampling_low": round(per_reading["central"]["boot_lo"], 4),
                        "sampling_high": round(per_reading["central"]["boot_hi"], 4),
                        "tiles": tiles_used,
                        "basis": "measured in sampled tiles",
                    }
            cells[f"{area}-{btype}"] = entry
    # Fill a cell with no tiles, or too few to report (``min_tiles_to_report``), from the
    # other building type of the same area type when that one is reported; else leave it
    # out (the place's coverage then says how many homes have no share).
    for area in area_types:
        for btype in TYPES:
            key, other = (
                f"{area}-{btype}",
                f"{area}-{'attached' if btype == 'detached' else 'detached'}",
            )
            for day in DAYS:
                if day in cells[key]["days"] or cells[other]["days"].get(day, {}).get("filled"):
                    continue
                if day not in cells[other]["days"]:
                    continue
                few = cells[key].get("too_few_tiles", {}).get(day)
                why = f"too few tiles ({few})" if few else "no tiles"
                cells[key]["days"][day] = {
                    **cells[other]["days"][day],
                    "tiles": 0,
                    "filled": True,
                    "basis": f"{why}; the {other} share is used",
                }

    def mix(df: pd.DataFrame) -> dict[str, Any]:
        out: dict[str, Any] = {}
        homes = float((df.units_1_detached + df.units_1_attached).sum())
        for day in DAYS:
            num = {k: 0.0 for k in ("value", "low", "high")}
            den = filled = 0.0
            for row in df.itertuples():
                for btype, n in (
                    ("detached", row.units_1_detached),
                    ("attached", row.units_1_attached),
                ):
                    c = cells.get(f"{row.area_type}-{btype}", {}).get("days", {}).get(day)
                    if c is None or not n:
                        continue
                    for k in num:
                        num[k] += float(n) * c[k]
                    den += float(n)
                    filled += float(n) if c.get("filled") else 0.0
            if den > 0:
                out[day] = {k: round(v / den, 4) for k, v in num.items()}
                out[day]["coverage"] = round(den / homes, 4) if homes else 0.0
                out[day]["filled_share"] = round(filled / den, 4)
        out["homes"] = int(homes)
        return out

    tracts_out = {g: mix(df) for g, df in tr.groupby("geoid")}
    counties_out = {c: mix(df) for c, df in tr.groupby("county")}
    state_out = mix(tr)
    borrowed = state not in cfg["yard_calibration_states"]
    result = {
        "schema": SCHEMA,
        "state": state,
        "feeds_model": False,
        "badge": "Context — not used in the estimate",
        "measure": cfg["measure_words"],
        "settings_sha256": hashlib.sha256(Path(SETTINGS_PATH).read_bytes()).hexdigest(),
        "sample": {
            "tiles": len(sample),
            "by_stratum": {s: len(v) for s, v in sorted(by_stratum.items())},
            "lot_source": {
                k: sum(1 for t in sample if t["result"]["lot_source"] == k)
                for k in ("lots", "estimate")
            },
            "seed": cfg["seed"],
            "tiles_per_stratum_planned": tiles_per_stratum(cfg, state),
            "per_stratum": _per_stratum_report(state, cfg, tiles, folder, pack),
        },
        "thin_rule": {
            "min_tiles_to_report": min_report,
            "thin_row_share": float(cfg["thin_row_share"]),
            "min_coverage_to_report": float(cfg["min_coverage_to_report"]),
            "words": str(cfg["thin_words"]).format(
                min_tiles_to_report=min_report,
                min_lots_per_tile=min_lots,
                thin_row_pct=f"{float(cfg['thin_row_share']):.0%}",
                min_coverage_pct=f"{float(cfg['min_coverage_to_report']):.0%}",
            ),
        },
        "yard_estimate_gap": gaps,
        "yard_estimate_correction": {
            "from_states": list(cfg["yard_calibration_states"]),
            "borrowed": borrowed,
            "words": (cfg["borrowed_words"] if borrowed else cfg.get("own_correction_words", "")),
        },
        "cells": cells,
        "state_share": state_out,
        "counties": counties_out,
        "tracts": tracts_out,
        "checks": _checks(cells),
        "validation": _validation_summary(tiles),
        "covariates": _covariates(sample),
        "sources": cfg["sources"][state],
        "limits": cfg["limits"],
    }
    target = state_dir(state, root) / FILE_NAME
    write_bytes(
        target,
        (json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"),
    )
    return result


def _per_stratum_report(
    state: str,
    cfg: dict[str, Any],
    tiles: list[dict[str, Any]],
    folder: Path,
    pack: Path | None,
) -> dict[str, dict[str, int]]:
    """Tiles per stratum: planned, measured, failed and not yet tried.

    Failed means no 1 m ground (a saved failed record) or a fetch that failed
    on every retry (still listed in ``errors.jsonl``).
    """
    try:
        plan = plan_sample(state, cfg, pack=pack)
    except FileNotFoundError:
        plan = []
    by_id = {t["id"]: t for t in tiles}
    errored: set[str] = set()
    log = folder / "errors.jsonl"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            if line.strip():
                errored.add(json.loads(line)["id"])
    out: dict[str, dict[str, int]] = {}
    for t in plan:
        row = out.setdefault(
            t["stratum"],
            {
                "planned": 0,
                "measured": 0,
                "failed_no_1m_ground": 0,
                "failed_fetch": 0,
                "not_tried": 0,
            },
        )
        row["planned"] += 1
        saved = by_id.get(t["id"])
        if saved is not None and "result" in saved:
            row["measured"] += 1
        elif saved is not None and saved.get("failed"):
            row["failed_no_1m_ground"] += 1
        elif t["id"] in errored:
            row["failed_fetch"] += 1
        else:
            row["not_tried"] += 1
    return dict(sorted(out.items()))


def _checks(cells: dict[str, Any]) -> list[dict[str, Any]]:
    """Plausibility checks on the central shares: each is a statement and whether it holds."""
    out = []

    def val(key: str, day: str) -> float | None:
        c = cells.get(key, {}).get("days", {}).get(day)
        return None if c is None or not c.get("tiles") else c["value"]

    for key in sorted(cells):
        d, m, sp = val(key, "dec21"), val(key, "mar20"), val(key, "sep22")
        if d is not None and m is not None:
            out.append({"check": f"{key}: December at or below March", "holds": d <= m + 1e-9})
        if m is not None and sp is not None:
            out.append(
                {
                    "check": f"{key}: September (leaves on) at or below March",
                    "holds": sp <= m + 1e-9,
                }
            )
    for area in sorted({k.split("-")[0] for k in cells}):
        a, b = val(f"{area}-attached", "mar20"), val(f"{area}-detached", "mar20")
        if a is not None and b is not None:
            out.append(
                {"check": f"{area}: attached at or below detached (March)", "holds": a <= b + 1e-9}
            )
    return out


def _covariates(tiles: list[dict[str, Any]]) -> dict[str, Any]:
    """How the tile share (central, March) moves with the tile's tree canopy share."""
    xs, ys = [], []
    for t in tiles:
        rows = t["result"]["days"]["mar20"]
        kind = "lots" if "lots" in rows else "proxy"
        m = sum(rows[kind][b]["measured"] for b in TYPES)
        if m >= 5:
            xs.append(t["result"]["canopy_share_core"])
            ys.append(sum(rows[kind][b]["central"] for b in TYPES) / m)
    if len(xs) < 3:
        return {"n": len(xs)}
    x, y = np.asarray(xs), np.asarray(ys)
    r = float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else float("nan")
    return {
        "n": len(xs),
        "canopy_share_mean": round(float(x.mean()), 3),
        "correlation_canopy_vs_share_mar20": round(r, 3),
    }


def _validation_summary(tiles: list[dict[str, Any]]) -> dict[str, Any]:
    vals = [
        t["result"]["validation"] for t in tiles if "result" in t and t["result"].get("validation")
    ]
    if not vals:
        return {"tiles": 0}
    out: dict[str, Any] = {"tiles": len(vals), "heights": {}, "shares": {}}
    for pair in ("usa_vs_measured", "ms_vs_measured"):
        n = sum(v["heights"].get(pair, {}).get("n", 0) for v in vals)
        if n:
            s = sum(v["heights"][pair]["sum_diff"] for v in vals if pair in v["heights"])
            a = sum(v["heights"][pair]["sum_abs"] for v in vals if pair in v["heights"])
            out["heights"][pair] = {
                "n": n,
                "mean_diff_m": round(s / n, 2),
                "mean_abs_diff_m": round(a / n, 2),
            }
    for variant in ("measured", "model"):
        for day in DAYS:
            lots = sum(v["shares"][variant][day]["measured"] for v in vals)
            if not lots:
                continue
            sunny = sum(v["shares"][variant][day]["sunny"] for v in vals)
            agree = sum(v["shares"][variant][day]["agree"] for v in vals)
            out["shares"].setdefault(variant, {})[day] = {
                "lots": lots,
                "share": round(sunny / lots, 4),
                "same_answer_as_production": round(agree / lots, 4),
            }
    prod = {}
    for day in DAYS:
        lots = sum(v["shares"]["production"][day]["measured"] for v in vals)
        if lots:
            prod[day] = {
                "lots": lots,
                "share": round(
                    sum(v["shares"]["production"][day]["sunny"] for v in vals) / lots, 4
                ),
            }
    out["shares"]["production"] = prod
    return out


# ---------------------------------------------------------------- the command


def add_parser(sub: argparse._SubParsersAction) -> None:
    """Add ``context-sun-yard`` to the main parser."""
    p = sub.add_parser(
        "context-sun-yard",
        help="Sunny-yard sample: measure tiles, write data/context/ST/sun_yard.json (context only)",
    )
    p.add_argument("step", choices=("plan", "precheck", "sample", "aggregate"))
    p.add_argument("--state", default="PA")
    p.add_argument(
        "--per-stratum", type=int, default=None, help="tiles per stratum (default: settings)"
    )
    p.add_argument(
        "--max-tiles", type=int, default=None, help="measure at most this many new tiles"
    )
    p.add_argument(
        "--raw", type=Path, default=WORK_ROOT / "raw", help="download folder (Microsoft heights)"
    )
    p.add_argument("--work", type=Path, default=WORK_ROOT, help="per-tile counts folder")
    p.add_argument(
        "--max-minutes", type=float, default=None, help="start no new tile after this many minutes"
    )
    p.add_argument("--validation", action="store_true", help="also measure the validation tiles")


def command(args: argparse.Namespace) -> int:
    """Run one ``context-sun-yard`` step."""
    state = str(args.state).upper()
    cfg = yard_settings()
    if args.step == "plan":
        tiles = plan_sample(state, cfg, per_stratum=args.per_stratum)
        by: dict[str, int] = {}
        for t in tiles:
            by[t["stratum"]] = by.get(t["stratum"], 0) + 1
        print(
            f"context-sun-yard plan {state}: {len(tiles)} tiles "
            + ", ".join(f"{k} {v}" for k, v in sorted(by.items()))
        )
        return 0
    if args.step == "aggregate":
        res = aggregate(state, settings=cfg, work=args.work)
        s = res["state_share"]
        print(f"context-sun-yard aggregate {state}: {res['sample']['tiles']} tiles")
        for day in DAYS:
            if day in s:
                print(
                    f"  {day}: {s[day]['value']:.3f} ({s[day]['low']:.3f} to {s[day]['high']:.3f})"
                )
        return 0
    from visionhousing.context.sun_sources import precheck_tiles, run_tiles

    tiles = plan_sample(state, cfg, per_stratum=args.per_stratum)
    if args.step == "precheck":
        from visionhousing.data.http import HttpClient

        n, bad = precheck_tiles(
            tiles,
            cfg,
            work=args.work / state / "tiles",
            client=HttpClient(
                retries=int(cfg["fetch"]["retries"]), timeout=float(cfg["fetch"]["timeout_s"])
            ),
        )
        print(f"context-sun-yard precheck {state}: {n} tiles checked, {bad} without 1 m ground")
        return 0
    if args.validation:
        tiles = validation_tiles(state, cfg) + tiles
    work = args.work / state / "tiles"
    tiles = thin_first(tiles, {p.stem for p in work.glob("*.json")} if work.exists() else set())
    done, failed = run_tiles(
        tiles, cfg, work=work, raw=args.raw, limit=args.max_tiles, max_minutes=args.max_minutes
    )
    print(f"context-sun-yard sample {state}: {done} tiles measured this run, {failed} failed")
    return 0 if not failed else 1
