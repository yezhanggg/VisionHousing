"""Build the hazards and land tables for a state pack, one county at a time.

Plain-language summary
----------------------
``visionhousing hazards --state PA`` runs :func:`add_hazards`. For each county:

1. project its tract outlines and its 2020 Census block points to the 30 m
   Albers grid (:mod:`visionhousing.features.hazards`);
2. read the county's box from the three public services
   (:mod:`visionhousing.data.sources.hazards`): land cover and impervious
   surface for the configured year, elevation, FEMA flood-zone polygons and
   FEMA's map-availability polygons (where FEMA's host is not read, a state
   agency's public copy of the same flood map when
   ``assumptions/flood_sources.yaml`` lists one);
3. work out slope, burn the polygons onto the grid, and add up cells and homes
   per tract;
4. save only those per-tract counts, plus a note of what was read (each
   answer's checksum and size), in ``data/raw/hazards/<state code>/``.

A county already saved with the same rules is reused, so a run that stops can
be started again and picks up where it left off. When a county was saved
without a flood map and its state's copy is now listed, only the flood part
is read again (land cover and the state's polygons): the other counts stay as
saved, and the new flood counts are the ones a full read would give. A county
whose impervious or slope grid covers less than :data:`MIN_READ_SHARE` of its
land cells came back cut off (a short answer from the service): it is read
again, saved or not, and the build stops if it is still short (:func:`short_read`).
When every county is done,
the counts become ``hazard_tract`` and ``hazard_county``, and the pack's data
dictionary and manifest are rewritten (the same retrofit the other added
tables use). Memory stays small: one county's grids at a time (well under
100 MB for the largest Pennsylvania county).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.data import pack as pk
from visionhousing.data.http import FetchError, HttpClient, host_refused
from visionhousing.data.sources import hazards as src
from visionhousing.data.sources import state_fips as to_state_fips
from visionhousing.features import hazards as hz
from visionhousing.features import planar

__all__ = [
    "FLOOD_COUNT_COLUMNS",
    "add_hazards",
    "county_counts",
    "expected_flood_source",
    "hazards_cmd",
    "refresh_flood",
    "rules_hash",
    "short_read",
    "whole_county_counts",
]

FOLDER = "hazards"

MIN_READ_SHARE = 0.95
"""Least share of a county's land cells that must come back with an impervious
value and with a slope value. This checks that a download is whole; it is not a
model setting. Every whole county read so far covers all of its land cells; a
grid cut off by the service covers much less (one county once came back at 61%)."""

READ_TRIES = 2
"""Times a county is read in full before a cut-off answer stops the build."""


def rules_hash(rules: dict[str, Any]) -> str:
    """A short fingerprint of the rules, so a saved county is reused only under the same rules."""
    text = json.dumps(rules, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def county_counts(
    county: str,
    shapes: list[tuple[str, dict[str, Any]]],
    blocks: pd.DataFrame,
    client: HttpClient,
    rules: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read one county's grids and polygons and count cells and homes per tract.

    Args:
        county: County code.
        shapes: ``(tract code, GeoJSON geometry in lon/lat)`` for the county's tracts.
        blocks: The county's blocks with ``tract``, ``housing_units``, ``lat``, ``lon``.
        client: HTTP client.
        rules: ``assumptions/hazards.yaml``.

    Returns:
        The per-tract counts and a note of what was read.
    """
    started = time.time()
    grid, labels = _county_grid(shapes, rules)
    reads = src.Reads()
    year = int(rules["landcover"]["year"])
    landcover = src.nlcd_grid(client, "landcover", year, grid, reads).values
    impervious = src.nlcd_grid(client, "impervious", year, grid, reads).values
    dem = src.dem_grid(client, grid, reads)
    slope = hz.slope_percent(dem.values, grid.cell, dem.nodata)
    del dem
    flood = _read_flood(county, grid, client, rules, reads)
    counts = hz.tract_counts(
        labels,
        [t for t, _ in shapes],
        landcover,
        impervious,
        slope,
        flood["sfha"],
        flood["nfhl"],
        rules,
        blocks=_albers_blocks(blocks),
        grid=grid,
    )
    note = {
        "county": county,
        "grid": {
            "x0": grid.x0,
            "y0": grid.y0,
            "cell": grid.cell,
            "rows": grid.rows,
            "cols": grid.cols,
        },
        "nlcd_year": year,
        **flood["note"],
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()),
        "seconds": round(time.time() - started, 1),
        "rules": rules_hash(rules),
        "reads": reads.rows,
    }
    return counts, note


def short_read(counts: pd.DataFrame) -> str:
    """Why a county's counts look cut off, or ``""`` when they look whole.

    Land cells come from the land-cover grid. The impervious and slope grids
    cover the same box, so each should have a value on (nearly) every land cell;
    a share under :data:`MIN_READ_SHARE` means that grid came back short.
    """
    land = float(pd.to_numeric(counts["land_cells"]).sum())
    if land <= 0:
        return ""
    gaps = []
    for column, what in (("impervious_cells", "impervious cover"), ("slope_cells", "slope")):
        share = float(pd.to_numeric(counts[column]).sum()) / land
        if share < MIN_READ_SHARE:
            gaps.append(f"{what} has a value on {share:.0%} of land cells")
    return "; ".join(gaps)


def whole_county_counts(
    county: str,
    shapes: list[tuple[str, dict[str, Any]]],
    blocks: pd.DataFrame,
    client: HttpClient,
    rules: dict[str, Any],
    log: Callable[[str], None] = print,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """:func:`county_counts`, read again when the answer is cut off.

    Raises:
        FetchError: Still cut off after :data:`READ_TRIES` reads.
    """
    why = ""
    for attempt in range(1, READ_TRIES + 1):
        counts, note = county_counts(county, shapes, blocks, client, rules)
        why = short_read(counts)
        if not why:
            return counts, note
        log(f"hazards {county}: answer looks cut off ({why}); read {attempt} of {READ_TRIES}")
    raise FetchError(f"hazards {county}: grids still cut off after {READ_TRIES} reads ({why})")


FLOOD_COUNT_COLUMNS: tuple[str, ...] = (
    "nfhl_cells",
    "sfha_cells",
    "sfha_developed_cells",
    "nfhl_developed_cells",
    "sfha_homes",
    "nfhl_homes",
)
"""The count columns that depend on the flood map (the rest do not)."""


def _county_grid(
    shapes: list[tuple[str, dict[str, Any]]], rules: dict[str, Any]
) -> tuple[hz.GridSpec, np.ndarray]:
    """The county's aligned 30 m grid (its tracts' box plus the pad) and the tract labels."""
    g = rules["grid"]
    projected = [hz.project_geometry(geom) for _, geom in shapes]
    xmin, ymin, xmax, ymax = planar.rings_bounds([r for rings in projected for r in rings])
    grid = hz.grid_for_bounds(
        xmin,
        ymin,
        xmax,
        ymax,
        float(g["cell_m"]),
        (float(g["origin"][0]), float(g["origin"][1])),
        pad=float(g["pad_m"]),
    )
    return grid, hz.label_tracts(grid, projected)


def _albers_blocks(blocks: pd.DataFrame) -> pd.DataFrame:
    b = blocks.copy()
    b["x"], b["y"] = hz.to_albers(pd.to_numeric(b["lon"]), pd.to_numeric(b["lat"]))
    return b


def _state_of(county: str) -> str:
    from visionhousing.data.sources import STATE_FIPS

    return next((k for k, v in STATE_FIPS.items() if v == str(county)[:2]), "")


def expected_flood_source(state: str) -> str:
    """The flood map a county of ``state`` is read from now: its registry id, or "" (none).

    FEMA's own service where the host policy reads it for the state, else the state's
    public copy listed in ``assumptions/flood_sources.yaml``, else nothing.
    """
    from urllib.parse import urlsplit

    from visionhousing.data.host_policy import refusal

    if not refusal(urlsplit(src.NFHL_URL).hostname or "", state):
        return src.SOURCE_NFHL
    entry = src.state_flood_source(state)
    return str(entry["source"]) if entry else ""


def _saved_flood_source(note: dict[str, Any]) -> str:
    """The flood map a saved county note was read from ("" when none was read).

    Notes saved before the source was written down read FEMA's service when
    their flood map was read at all.
    """
    if "flood_source" in note:
        return str(note["flood_source"] or "")
    return src.SOURCE_NFHL if str(note.get("flood_read", "read")) == "read" else ""


def _read_flood(
    county: str,
    grid: hz.GridSpec,
    client: HttpClient,
    rules: dict[str, Any],
    reads: src.Reads,
) -> dict[str, Any]:
    """The county's flood-zone and digital-map grids, from FEMA, a state copy, or neither.

    Returns ``sfha`` and ``nfhl`` (``uint8`` grids) and ``note`` (what to keep in the
    county note: polygons read, whether and where the flood map was read, how its
    coverage was judged).
    """
    blank = np.zeros((grid.rows, grid.cols), dtype=np.uint8)
    try:
        _flood_allowed(county)
        flood = src.flood_zones(client, grid, rules, reads)
        available = src.nfhl_availability(client, grid, reads)
    except FetchError as err:
        if not host_refused(err):
            raise
        entry = src.state_flood_source(_state_of(county))
        if entry is None:
            # The flood map host refuses scripts and no state copy is listed: no polygons,
            # so the availability share is 0 and every flood share stays blank.
            return {
                "sfha": blank,
                "nfhl": blank.copy(),
                "note": {
                    "sfha_polygons": 0,
                    "nfhl_availability_polygons": 0,
                    "flood_read": "not read: the host refuses scripts",
                    "flood_source": "",
                },
            }
        cover, cover_count = src.state_flood_coverage(client, grid, entry, county, reads)
        if cover is not None and not cover:
            # The state's copy holds no digital map of this county: nothing is measured
            # (not "no map"), so the county's flood columns stay blank too.
            return {
                "sfha": blank,
                "nfhl": blank.copy(),
                "note": {
                    "sfha_polygons": 0,
                    "nfhl_availability_polygons": 0,
                    "flood_read": "not read: the state's copy has no digital map of this county",
                    "flood_source": str(entry["source"]),
                    "flood_coverage": str(entry["coverage"]),
                },
            }
        zones = src.state_flood_zones(client, grid, entry, rules, reads)
        nfhl = np.ones_like(blank) if cover is None else hz.burn_rings(grid, cover)
        return {
            "sfha": hz.burn_rings(grid, zones),
            "nfhl": nfhl,
            "note": {
                "sfha_polygons": len(zones),
                "nfhl_availability_polygons": cover_count,
                "flood_read": "read",
                "flood_source": str(entry["source"]),
                "flood_coverage": str(entry["coverage"]),
            },
        }
    return {
        "sfha": hz.burn_rings(grid, flood),
        "nfhl": hz.burn_rings(grid, available),
        "note": {
            "sfha_polygons": len(flood),
            "nfhl_availability_polygons": len(available),
            "flood_read": "read",
            "flood_source": src.SOURCE_NFHL,
            "flood_coverage": "nfhl_availability",
        },
    }


def refresh_flood(
    county: str,
    shapes: list[tuple[str, dict[str, Any]]],
    blocks: pd.DataFrame,
    client: HttpClient,
    rules: dict[str, Any],
    saved: pd.DataFrame,
    note: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read only the flood part of a saved county again and put it into the saved counts.

    Land cover (which cells are land and developed) and the flood map are read; the
    flood columns (:data:`FLOOD_COUNT_COLUMNS`) are counted exactly as
    :func:`county_counts` counts them, and the other columns stay as saved. The new
    land and home counts must equal the saved ones (same grid, same land cover, same
    blocks); otherwise this raises and the county should be read in full.

    Raises:
        ValueError: The re-read land or home counts differ from the saved ones.
    """
    started = time.time()
    grid, labels = _county_grid(shapes, rules)
    reads = src.Reads()
    year = int(rules["landcover"]["year"])
    landcover = src.nlcd_grid(client, "landcover", year, grid, reads).values
    flood = _read_flood(county, grid, client, rules, reads)
    zeros = np.zeros((grid.rows, grid.cols), dtype=np.float64)
    fresh = hz.tract_counts(
        labels,
        [t for t, _ in shapes],
        landcover,
        zeros,
        zeros,
        flood["sfha"],
        flood["nfhl"],
        rules,
        blocks=_albers_blocks(blocks),
        grid=grid,
    ).set_index("geoid")
    out = saved.copy()
    out["geoid"] = out["geoid"].astype(str)
    out = out.set_index("geoid")
    for col in ("land_cells", "developed_cells", "homes"):
        old = pd.to_numeric(out[col], errors="coerce").reindex(fresh.index)
        if not np.array_equal(old.to_numpy(), fresh[col].to_numpy()):
            raise ValueError(f"county {county}: re-read {col} differ from the saved counts")
    for col in FLOOD_COUNT_COLUMNS:
        out.loc[fresh.index, col] = fresh[col].to_numpy()
    out = out.reset_index()[list(saved.columns)]
    new_note = {
        **note,
        **flood["note"],
        "read_on": time.strftime("%Y-%m-%d", time.gmtime()),
        "flood_refresh_seconds": round(time.time() - started, 1),
        "reads": [*note.get("reads", []), *reads.rows],
    }
    return out, new_note


def _flood_allowed(county: str) -> None:
    """Raise the host policy's refusal (status 451) when the flood map host is not read here."""
    from urllib.parse import urlsplit

    from visionhousing.data.host_policy import refused_error

    err = refused_error(urlsplit(src.NFHL_URL).hostname or "", _state_of(county))
    if err is not None:
        raise err


def _paths(cache: Path, fips: str, county: str) -> tuple[Path, Path]:
    folder = cache / FOLDER / fips
    return folder / f"{county}_counts.csv", folder / f"{county}_note.json"


def add_hazards(
    folder: Path,
    cache: Path,
    *,
    client: HttpClient | None = None,
    counties: list[str] | None = None,
    workers: int = 2,
    rules: dict[str, Any] | None = None,
    write: bool = True,
    log: Callable[[str], None] = print,
) -> dict[str, pd.DataFrame]:
    """Add (or refresh) ``hazard_tract`` and ``hazard_county`` in a built pack.

    Args:
        folder: The pack folder (``data/packs/{STATE}``), rewritten in place.
        cache: The raw-file cache (``data/raw``); county counts are saved under
            ``hazards/<state code>/``.
        client: HTTP client (default: a new one).
        counties: Only these counties (a partial table, for checks).
        workers: Counties read at the same time.
        rules: The rules (default: ``assumptions/hazards.yaml``).
        write: Write the tables into the pack (``False``: only fill the cache).
        log: Function that prints progress.

    Returns:
        The two tables.
    """
    folder, cache = Path(folder), Path(cache)
    rules = rules or hz.load_rules()
    client = client or HttpClient(timeout=180)
    old = json.loads((folder / "pack_manifest.json").read_text(encoding="utf-8"))
    fips = str(old.get("state_fips") or to_state_fips(folder.name.upper()))
    tables = pk.load_pack(folder)
    tract_ids = set(tables["tracts"]["geoid"].astype(str))
    shapes = [(t, s) for t, s in pk._tract_shapes(folder, cache, fips) if t in tract_ids]
    by_county: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for tract, geom in sorted(shapes):
        by_county.setdefault(tract[:5], []).append((tract, geom))
    wanted = sorted(by_county) if not counties else sorted(set(counties) & set(by_county))
    blocks = tables["blocks"].copy()
    blocks["tract"] = blocks["tract"].astype(str)
    blocks["county"] = blocks["tract"].str[:5]
    fingerprint = rules_hash(rules)
    want_flood = expected_flood_source(folder.name.upper())

    def one(county: str) -> tuple[pd.DataFrame, dict[str, Any]]:
        counts_path, note_path = _paths(cache, fips, county)
        mine = blocks[blocks["county"] == county]
        counts = None
        if counts_path.exists() and note_path.exists():
            note = json.loads(note_path.read_text(encoding="utf-8"))
            if note.get("rules") == fingerprint:
                saved = pd.read_csv(counts_path, dtype={"geoid": str})
                cut = short_read(saved) if set(hz.COUNT_COLUMNS) <= set(saved.columns) else ""
                if cut:
                    log(f"hazards {county}: saved answer looks cut off ({cut}); reading it again")
                elif set(hz.COUNT_COLUMNS) <= set(saved.columns):
                    if _saved_flood_source(note) == want_flood:
                        return saved, note
                    try:  # the flood map changed: read only the flood part again
                        counts, note = refresh_flood(
                            county, by_county[county], mine, client, rules, saved, note
                        )
                    except ValueError as err:
                        log(f"hazards {county}: {err}; reading the county in full")
        if counts is None:
            counts, note = whole_county_counts(
                county, by_county[county], mine, client, rules, log=log
            )
        counts_path.parent.mkdir(parents=True, exist_ok=True)
        counts.to_csv(counts_path, index=False, lineterminator="\n")
        note_path.write_text(json.dumps(note, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        took = note.get("flood_refresh_seconds", note["seconds"])
        log(
            f"hazards {county}: {len(counts)} tracts, {note['sfha_polygons']} flood polygons, "
            f"{took} s"
        )
        return counts, note

    results: dict[str, tuple[pd.DataFrame, dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for county, result in zip(wanted, pool.map(one, wanted), strict=True):
            results[county] = result
    counts = pd.concat([results[c][0] for c in wanted], ignore_index=True)
    notes = {c: results[c][1] for c in wanted}
    tract = hz.tract_table(counts, rules)
    county_tab = hz.county_table(counts, notes, rules)
    index = cache / FOLDER / fips / "reads_index.csv"
    rows = [
        {"county": c, "read_on": notes[c].get("read_on", ""), **r}
        for c in wanted
        for r in notes[c].get("reads", [])
    ]  # read_on: the day the county's reads were made, for the pack's provenance
    columns = ["county", "read_on", "source", "request", "sha256", "bytes"]
    pd.DataFrame(rows, columns=columns).to_csv(index, index=False, lineterminator="\n")
    written = {"hazard_tract": tract, "hazard_county": county_tab}
    if write:
        # The flood map is an input only where it is read (hz.sources_for): FEMA's service,
        # or the state's own copy of it.
        read = set(hz.sources_for(folder.name))
        flood_ids = (src.SOURCE_NFHL, *hz.state_flood_sources())
        new_inputs = [(s, index) for s in (*flood_ids, src.SOURCE_NLCD, src.SOURCE_DEM)
                      if s in read]  # fmt: skip
        dropped = [s for s in flood_ids if s not in read]
        pk._rewrite(folder, cache, written, new_inputs, dropped=dropped)
    return written


def hazards_cmd(
    state: str, raw: Path, packs: Path, counties: list[str] | None = None, workers: int = 2
) -> int:
    """``visionhousing hazards``: add the hazard tables to a built pack and print sizes."""
    folder = Path(packs) / state.upper()
    if not (folder / "tracts.csv.gz").is_file():
        print(f"hazards: {folder} has no tracts table; build the pack first", file=sys.stderr)
        return 1
    written = add_hazards(folder, Path(raw), counties=counties, workers=workers)
    for name, frame in written.items():
        path = folder / f"{name}.csv.gz"
        print(f"{name}: {len(frame):,} rows, {path.stat().st_size:,} bytes")
    tract = written["hazard_tract"]
    blank = int(tract["sfha_share"].isna().sum())
    print(f"tracts: {len(tract):,}; flood shares blank (no digital FEMA map): {blank:,}")
    total = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    print(
        f"pack total: {total:,} of {pk.PACK_BUDGET_BYTES:,} bytes "
        f"({total / pk.PACK_BUDGET_BYTES:.1%})"
    )
    share = pd.to_numeric(tract["sfha_share"], errors="coerce")
    print(f"median tract SFHA home share: {np.nanmedian(share.to_numpy()):.3f}")
    return 0
