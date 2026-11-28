"""Sun geometry for a state: how high the sun gets and how long a building's shadow is.

Plain-language summary
----------------------
Before any map of real yards, a reader can ask a simple question: on the
shortest day, how long is the noon shadow of a one-storey backyard home (an
ADU, accessory dwelling unit) or of a three-storey missing-middle building?
This module answers it from the sun's position alone, for four days (21 Dec,
20 Mar, 21 Jun, 22 Sep), at the latitudes where most of a state's residents
live. It is background context: nothing here enters the estimate.

**Sun position.** :func:`sun_position` follows the equations NOAA publishes for
its solar calculator, which are Meeus's low-accuracy method (*Astronomical
Algorithms*, chapter 25): the sun's mean longitude and anomaly, the equation of
centre, the apparent longitude, the obliquity of the ecliptic, then the
declination (how far north or south of the equator the sun stands) and the
equation of time (how far true solar time runs ahead of clock time). The sun's
altitude (degrees above the horizon) and azimuth (compass bearing, clockwise
from north) follow from the latitude, the declination and the hour angle.
NOAA's standard refraction correction lifts the sun slightly near the horizon,
because air bends its light. The code is written here from those published
equations; the tests check it against published worked examples.

**Solar time.** Every time in the table is local true solar time: 12:00 is the
moment the sun crosses due south. That needs no time zones and no daylight
saving, and it makes the morning and afternoon symmetric.

**Where.** The latitudes come from the state pack's 2020 census blocks (read
only): each block's residents are its housing units times its tract's residents
per housing unit, and :func:`residents_places` takes residents-weighted
quantiles (by default the 10th, 50th and 90th) of block latitude. So "south",
"middle" and "north" span the middle 80% of residents.

**The table** (:func:`build_table`), for each place and day:

- noon sun altitude, and shadow length per metre of height, = 1 / tan(altitude);
- noon shadow length of each prototype building, = height / tan(altitude);
- hours inside the 9:00-15:00 solar window with the sun at least a minimum
  altitude up (counted on one-minute steps);
- hours of that sun lost at a point 3, 6, 10 and 15 m north of each building,
  treating the building as a long east-west wall on flat ground: the sun is
  blocked when tan(altitude) < height x cos(bearing from due south) / distance.

Every value is a record with its formula written out, its inputs and the
settings it used. Days, heights, the window, the thresholds and the distances
are settings in ``assumptions/context/sun.yaml``, not ledger entries.
:func:`write` saves the table to ``data/context/<ST>/sun_geometry.json``; the
command is ``visionhousing context-sun-geometry --state ST``.

Limits: flat ground, clear sky, no trees, no other buildings; a long wall is
the most shade a building could cast; four days only.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from visionhousing.context.store import DATA_ROOT, state_dir
from visionhousing.ledger.loader import ROOT

__all__ = [
    "SETTINGS_PATH",
    "SunPosition",
    "add_parser",
    "build_table",
    "command",
    "day_track",
    "hours_lost",
    "hours_with_sun",
    "julian_day",
    "load_sun_settings",
    "refraction",
    "residents_places",
    "shadow_length",
    "sun_position",
    "weighted_quantile",
    "write",
]

SETTINGS_PATH = ROOT / "assumptions" / "context" / "sun.yaml"
SETTINGS_REL = "assumptions/context/sun.yaml"
CONTEXT_SETTINGS = ROOT / "assumptions" / "context" / "settings.yaml"
PACKS = ROOT / "data" / "packs"
TESTLAND_PACK = ROOT / "tests" / "fixtures" / "testland"
FILE_NAME = "sun_geometry.json"
SCHEMA = "visionhousing-sun-geometry-v1"
BLOCK_SOURCE = "tiger_2020_tabblock"
TRACT_SOURCES = ("acs5_summary_file", "tiger_2020_tabblock")
JD_UNIX_EPOCH = 2440587.5
"""Julian day of 1970-01-01 00:00 UT (a calendar constant)."""
J2000 = 2451545.0
"""Julian day of 2000-01-01 12:00 TT, the epoch of the NOAA/Meeus series."""


# ---------------------------------------------------------------- sun position


def julian_day(when: datetime) -> float:
    """Julian day of a moment; a naive datetime is read as UT."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return JD_UNIX_EPOCH + when.timestamp() / 86400.0


@dataclass(frozen=True)
class SunPosition:
    """The sun seen from one place at one moment (degrees, except ``eot_min``).

    ``altitude`` includes refraction when asked; ``altitude_geometric`` never
    does. ``azimuth`` runs clockwise from north (180 = due south).
    """

    apparent_longitude: Any
    obliquity: Any
    right_ascension: Any
    declination: Any
    eot_min: Any
    hour_angle: Any
    altitude_geometric: Any
    altitude: Any
    azimuth: Any


def _sun_core(jd: Any) -> tuple[Any, Any, Any, Any, Any]:
    """Apparent longitude, obliquity, right ascension, declination, equation of time."""
    t = (np.asarray(jd, dtype=float) - J2000) / 36525.0
    l0 = np.mod(280.46646 + t * (36000.76983 + t * 0.0003032), 360.0)
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = np.radians(m)
    centre = (
        np.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + np.sin(2 * mr) * (0.019993 - 0.000101 * t)
        + np.sin(3 * mr) * 0.000289
    )
    omega = np.radians(125.04 - 1934.136 * t)
    lam = l0 + centre - 0.00569 - 0.00478 * np.sin(omega)
    eps0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    eps = eps0 + 0.00256 * np.cos(omega)
    lr, er = np.radians(lam), np.radians(eps)
    ra = np.mod(np.degrees(np.arctan2(np.cos(er) * np.sin(lr), np.cos(lr))), 360.0)
    dec = np.degrees(np.arcsin(np.sin(er) * np.sin(lr)))
    y = np.tan(er / 2) ** 2
    l0r = np.radians(l0)
    eot = 4.0 * np.degrees(
        y * np.sin(2 * l0r)
        - 2 * ecc * np.sin(mr)
        + 4 * ecc * y * np.sin(mr) * np.cos(2 * l0r)
        - 0.5 * y * y * np.sin(4 * l0r)
        - 1.25 * ecc * ecc * np.sin(2 * mr)
    )
    return lam, eps, ra, dec, eot


def refraction(altitude_deg: Any) -> Any:
    """NOAA's standard atmospheric refraction, in degrees, for a geometric altitude."""
    e = np.asarray(altitude_deg, dtype=float)
    te = np.tan(np.radians(np.where(np.abs(e) < 1e-9, 1e-9, e)))
    high = 58.1 / te - 0.07 / te**3 + 0.000086 / te**5
    low = 1735.0 + e * (-518.2 + e * (103.4 + e * (-12.79 + e * 0.711)))
    below = -20.772 / te
    arcsec = np.where(e > 85.0, 0.0, np.where(e > 5.0, high, np.where(e > -0.575, low, below)))
    return arcsec / 3600.0


def _alt_az(lat: Any, dec: Any, hour_angle: Any, refract: bool) -> tuple[Any, Any, Any]:
    phi, d, h = np.radians(lat), np.radians(dec), np.radians(hour_angle)
    sin_alt = np.sin(phi) * np.sin(d) + np.cos(phi) * np.cos(d) * np.cos(h)
    geo = np.degrees(np.arcsin(np.clip(sin_alt, -1.0, 1.0)))
    az = np.mod(
        np.degrees(np.arctan2(np.sin(h), np.cos(h) * np.sin(phi) - np.tan(d) * np.cos(phi)))
        + 180.0,
        360.0,
    )
    alt = geo + refraction(geo) if refract else geo
    return geo, alt, az


def sun_position(jd: Any, lat: float, lon: float, *, refract: bool = True) -> SunPosition:
    """Sun position at Julian day(s) ``jd`` (UT) at ``lat``, ``lon`` (degrees, east positive)."""
    lam, eps, ra, dec, eot = _sun_core(jd)
    minutes_ut = np.mod(np.asarray(jd, dtype=float) - 0.5, 1.0) * 1440.0
    true_solar = np.mod(minutes_ut + eot + 4.0 * lon, 1440.0)
    hour_angle = true_solar / 4.0 - 180.0
    geo, alt, az = _alt_az(lat, dec, hour_angle, refract)
    return SunPosition(lam, eps, ra, dec, eot, hour_angle, geo, alt, az)


def day_track(
    day: date, lat: float, lon: float, solar_hours: Any, *, refract: bool = True
) -> SunPosition:
    """Sun position on ``day`` at local true solar times ``solar_hours`` (12.0 = solar noon).

    The hour angle is exactly 15 degrees per hour from solar noon; the
    declination is taken at the matching moment in UT (found with the equation
    of time, one refinement step).
    """
    hours = np.asarray(solar_hours, dtype=float)
    jd0 = julian_day(datetime(day.year, day.month, day.day))
    ut = hours - lon / 15.0
    eot = _sun_core(jd0 + ut / 24.0)[4]
    jd = jd0 + (ut - eot / 60.0) / 24.0
    lam, eps, ra, dec, eot = _sun_core(jd)
    hour_angle = 15.0 * (hours - 12.0)
    geo, alt, az = _alt_az(lat, dec, hour_angle, refract)
    return SunPosition(lam, eps, ra, dec, eot, hour_angle, geo, alt, az)


# ---------------------------------------------------------------- shadows


def shadow_length(height_m: Any, altitude_deg: Any) -> Any:
    """Shadow on flat ground = height / tan(altitude); infinite with the sun at or below 0."""
    alt = np.asarray(altitude_deg, dtype=float)
    with np.errstate(divide="ignore"):
        out = np.where(
            alt > 0.0, height_m / np.tan(np.radians(np.where(alt > 0, alt, 1.0))), np.inf
        )
    return out if out.ndim else float(out)


def _steps(window: dict[str, float], step_minutes: float) -> np.ndarray:
    n = round((window["end"] - window["start"]) * 60.0 / step_minutes)
    return window["start"] + (np.arange(n) + 0.5) * step_minutes / 60.0


def _blocked(alt: Any, az: Any, height_m: float, distance_m: float) -> Any:
    """Sun behind a long east-west wall of ``height_m`` that stands ``distance_m`` to the south."""
    gamma = np.radians(np.asarray(az) - 180.0)
    toward_wall = np.cos(gamma) > 0.0
    return toward_wall & (np.tan(np.radians(alt)) < height_m * np.cos(gamma) / distance_m)


def hours_with_sun(track: SunPosition, min_altitude: float, step_minutes: float) -> float:
    """Hours (step midpoints x step length) with the sun at least ``min_altitude`` up."""
    return float(np.count_nonzero(track.altitude >= min_altitude)) * step_minutes / 60.0


def hours_lost(
    track: SunPosition, min_altitude: float, step_minutes: float, height_m: float, distance_m: float
) -> float:
    """Hours of that sun blocked at a point ``distance_m`` north of a wall ``height_m`` high."""
    on = track.altitude >= min_altitude
    lost = on & _blocked(track.altitude, track.azimuth, height_m, distance_m)
    return float(np.count_nonzero(lost)) * step_minutes / 60.0


# ---------------------------------------------------------------- where people live


def load_sun_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/sun.yaml`` (or another file of the same shape)."""
    with Path(path or SETTINGS_PATH).open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _read_csv(folder: Path, name: str) -> list[dict[str, str]]:
    gz, plain = folder / f"{name}.csv.gz", folder / f"{name}.csv"
    if gz.exists():
        with gzip.open(gz, "rt", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    if plain.exists():
        with plain.open(encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    raise FileNotFoundError(f"{folder}: no {name} table; build the state pack first")


def weighted_quantile(values: Any, weights: Any, q: float) -> float:
    """Weighted quantile: the value below which a share ``q`` of the weight lies (interpolated)."""
    v, w = np.asarray(values, dtype=float), np.asarray(weights, dtype=float)
    keep = w > 0
    v, w = v[keep], w[keep]
    order = np.argsort(v, kind="stable")
    v, w = v[order], w[order]
    cum = (np.cumsum(w) - 0.5 * w) / w.sum()
    return float(np.interp(q, cum, v))


def pack_folder(state: str) -> Path:
    """The state pack read for block points (Testland's fixture for ``TL``)."""
    return TESTLAND_PACK if state == "TL" else PACKS / state


def residents_places(pack: Path, quantiles: dict[str, float]) -> dict[str, Any]:
    """Residents-weighted latitude quantiles and median longitude from a pack's blocks.

    A block's residents = its housing units x its tract's residents per housing
    unit (tracts with no housing units give their blocks no weight).
    """
    tracts = _read_csv(pack, "tracts")
    per_unit = {}
    for t in tracts:
        units, pop = float(t["housing_units"] or 0), float(t["population"] or 0)
        per_unit[t["geoid"]] = pop / units if units > 0 else 0.0
    blocks = _read_csv(pack, "blocks")
    lat = np.array([float(b["lat"]) for b in blocks])
    lon = np.array([float(b["lon"]) for b in blocks])
    w = np.array([float(b["housing_units"] or 0) * per_unit.get(b["tract"], 0.0) for b in blocks])
    if not np.any(w > 0):
        raise ValueError(f"{pack}: no block has residents")
    places = {
        name: {"quantile": q, "lat": weighted_quantile(lat, w, q)} for name, q in quantiles.items()
    }
    return {
        "places": places,
        "lon": weighted_quantile(lon, w, 0.5),
        "residents": float(w.sum()),
        "blocks": int(np.count_nonzero(w > 0)),
    }


# ---------------------------------------------------------------- the table


def _r(x: float, nd: int = 4) -> float | None:
    return None if not math.isfinite(x) else round(float(x), nd)


def _rec(ident: str, value: float | None, unit: str, formula: str, **extra: Any) -> dict:
    return {"id": ident, "value": value, "unit": unit, "formula": formula, **extra}


def build_table(
    state: str,
    *,
    pack: Path | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Every sun-geometry record for one state, as one JSON-ready dictionary."""
    state = state.upper()
    s = settings or load_sun_settings()
    folder = pack or pack_folder(state)
    where = residents_places(folder, s["places"]["quantiles"])
    lon = where["lon"]
    step = float(s["step_minutes"])
    window = s["window_solar_hours"]
    times = _steps(window, step)
    refract = bool(s.get("refraction", True))
    badge = "Context — not used in the estimate"
    if CONTEXT_SETTINGS.exists():
        with CONTEXT_SETTINGS.open(encoding="utf-8") as fh:
            badge = (yaml.safe_load(fh) or {}).get("badge", badge)
    places_out = {}
    records: list[dict[str, Any]] = []
    for pname, p in where["places"].items():
        lat = p["lat"]
        pid = f"context.sun.{state}.{pname}"
        places_out[pname] = {
            "lat": _r(lat),
            "lon": _r(lon),
            "quantile": p["quantile"],
            "record": _rec(
                f"{pid}.lat",
                _r(lat),
                "degrees north",
                f"residents-weighted {p['quantile']:.2f} quantile of block latitude "
                f"({where['blocks']:,} blocks, {where['residents']:,.0f} residents)",
                source_ids=[BLOCK_SOURCE, *TRACT_SOURCES[:1]],
                settings=[f"places.quantiles.{pname}"],
            ),
        }
        for dname, d in s["days"].items():
            day = date(int(s["year"]), int(d["month"]), int(d["day"]))
            did = f"{pid}.{dname}"
            noon = day_track(day, lat, lon, [12.0], refract=refract)
            alt = float(noon.altitude[0])
            dec = float(noon.declination[0])
            per_m = float(shadow_length(1.0, alt))
            inputs = {"lat": _r(lat), "lon": _r(lon), "day": day.isoformat()}
            records.append(
                _rec(
                    f"{did}.noon_altitude",
                    _r(alt),
                    "degrees",
                    f"asin(sin({lat:.3f}°) sin({dec:.3f}°) + cos({lat:.3f}°) cos({dec:.3f}°))"
                    f"{' + refraction' if refract else ''} = {alt:.2f}°",
                    inputs={**inputs, "declination": _r(dec)},
                    settings=["year", f"days.{dname}", "refraction"],
                    place=pname,
                    day=dname,
                    measure="noon_altitude",
                )
            )
            records.append(
                _rec(
                    f"{did}.shadow_per_m",
                    _r(per_m),
                    "metres of shadow per metre of height",
                    f"1 / tan({alt:.2f}°) = {per_m:.3f}",
                    inputs={**inputs, "noon_altitude": _r(alt)},
                    settings=["year", f"days.{dname}"],
                    place=pname,
                    day=dname,
                    measure="shadow_per_m",
                )
            )
            for bname, b in s["buildings"].items():
                h = float(b["height_m"])
                length = float(shadow_length(h, alt))
                records.append(
                    _rec(
                        f"{did}.{bname}.noon_shadow",
                        _r(length, 2),
                        "metres",
                        f"{h:g} m / tan({alt:.2f}°) = {length:.2f} m",
                        inputs={**inputs, "noon_altitude": _r(alt), "height_m": h},
                        settings=["year", f"days.{dname}", f"buildings.{bname}.height_m"],
                        place=pname,
                        day=dname,
                        building=bname,
                        measure="noon_shadow",
                    )
                )
            track = day_track(day, lat, lon, times, refract=refract)
            for thr in s["min_altitudes_deg"]:
                hrs = hours_with_sun(track, float(thr), step)
                records.append(
                    _rec(
                        f"{did}.hours_above_{thr:g}",
                        _r(hrs, 3),
                        "hours",
                        f"{step:g}-minute steps, {window['start']:g}:00 to {window['end']:g}:00 "
                        f"solar time with sun altitude ≥ {thr:g}°, each {step:g} min = {hrs:.2f} h",
                        inputs=inputs,
                        settings=["window_solar_hours", "min_altitudes_deg", "step_minutes"],
                        place=pname,
                        day=dname,
                        min_altitude=thr,
                        measure="hours_above",
                    )
                )
                for bname, b in s["buildings"].items():
                    h = float(b["height_m"])
                    for dist in s["north_distances_m"]:
                        lost = hours_lost(track, float(thr), step, h, float(dist))
                        records.append(
                            _rec(
                                f"{did}.hours_above_{thr:g}.{bname}.lost_at_{dist:g}m",
                                _r(lost, 3),
                                "hours",
                                f"steps with altitude ≥ {thr:g}° and tan(altitude) < {h:g} m x "
                                f"cos(bearing from south) / {dist:g} m, each {step:g} min "
                                f"= {lost:.2f} h",
                                inputs={**inputs, "height_m": h, "distance_m": float(dist)},
                                settings=[
                                    "window_solar_hours",
                                    "min_altitudes_deg",
                                    "step_minutes",
                                    f"buildings.{bname}.height_m",
                                    "north_distances_m",
                                ],
                                place=pname,
                                day=dname,
                                building=bname,
                                min_altitude=thr,
                                distance_m=dist,
                                measure="hours_lost",
                            )
                        )
    return {
        "schema": SCHEMA,
        "state": state,
        "title": s["title"],
        "badge": badge,
        "feeds_model": False,
        "basis": "modeled",
        "method": s["method_source"],
        "caveat": " ".join(str(s["caveat"]).split()),
        "settings_file": SETTINGS_REL,
        "source_ids": [BLOCK_SOURCE, TRACT_SOURCES[0]],
        "time": "local true solar time (12:00 = solar noon)",
        "days": {
            k: {**v, "date": f"{s['year']}-{v['month']:02d}-{v['day']:02d}"}
            for k, v in s["days"].items()
        },
        "buildings": {
            k: {"label": v["label"], "height_m": v["height_m"]} for k, v in s["buildings"].items()
        },
        "places": places_out,
        "records": records,
    }


def write(state: str, root: Path | str | None = None, *, pack: Path | None = None) -> Path:
    """Build the table; save it as ``<root>/<ST>/sun_geometry.json`` (root ``data/context``)."""
    table = build_table(state, pack=pack)
    folder = state_dir(state, Path(root) if root is not None else DATA_ROOT)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / FILE_NAME
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    tmp.replace(path)
    return path


# ---------------------------------------------------------------- command


def add_parser(sub: argparse._SubParsersAction) -> None:
    """Add ``context-sun-geometry`` to the main parser."""
    p = sub.add_parser(
        "context-sun-geometry",
        help="Write the sun height and shadow table for a state (context, not in the estimate)",
    )
    p.add_argument("--state", default="PA", help="two-letter state code (default PA)")
    p.add_argument("--root", type=Path, default=None, help="context folder (default data/context)")


def command(args: argparse.Namespace) -> int:
    """Run ``context-sun-geometry``; print a short summary of the noon table."""
    state = str(args.state).upper()
    try:
        path = write(state, args.root)
    except FileNotFoundError as err:
        print(f"context-sun-geometry {state}: {err}")
        return 1
    table = json.loads(path.read_text(encoding="utf-8"))
    print(f"context-sun-geometry {state}: {len(table['records'])} records -> {path}")
    by_id = {r["id"]: r for r in table["records"]}
    for pname, p in table["places"].items():
        cells = []
        for dname in table["days"]:
            rec = by_id[f"context.sun.{state}.{pname}.{dname}.noon_altitude"]
            per = by_id[f"context.sun.{state}.{pname}.{dname}.shadow_per_m"]
            cells.append(f"{dname} {rec['value']:.1f}° ({per['value']:.2f} m/m)")
        print(f"  {pname} {p['lat']:.2f}°N: " + ", ".join(cells))
    return 0
