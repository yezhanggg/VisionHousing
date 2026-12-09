"""A small made-up country for the county model's tests: 180 counties, 9 divisions, 36 years.

Plain-language summary
----------------------
The tests must run offline, quickly and on data whose truth is known. This
module writes such data in the same layout as the real files, so the same
readers read both:

- ``permits.csv.gz``: one row per county and year, 1990 to 2025, homes by building
  size and how many were reported (the layout of the national permit table);
- ``residents.csv``: the Census county population file's columns (resident
  count, region, division, names, July populations, domestic migration and
  natural change);
- ``centres.csv``: ``fips, lon, lat``;
- ``truth.yaml``: the generator's settings and seed, marked ``synthetic: true``.

How the numbers are made (all from one seed): each county has its own base
rate, a slow trend of its own, a share of apartments that rises with its size,
and year-to-year noise that carries over from one year to the next; on top sit a
national building cycle (a boom to 2005, a bust to 2011, a slow recovery) and a
smaller cycle per Census division. Homes authorized each year are Poisson
counts of rate x residents / 1,000. Population change 2020 to 2025 follows the
county's own trend, so growing counties also tend to permit more.

Twenty-seven real state codes (three per Census division) are used only so the
named groups (Midwest, Sun Belt, Rust Belt) have members; every county code ends
in ``9xx`` and every name says "Sample", so the data cannot be mistaken for real
places. Four extra counties test the "left out" list: one misses a year, one has
no resident count, one has no permit record and one has no centre. One more
permit row, ``39000``, stands for a balance-of-state code of the permit files
(not a county today), which the reply counts but does not list.

``make_fixture`` is byte-stable: the same seed writes the same bytes, and a test
rebuilds the committed copy in ``tests/fixtures/context/county_model/`` and
compares.
"""

from __future__ import annotations

import csv
import gzip
import io
from pathlib import Path

import numpy as np
import yaml

__all__ = ["SEED", "STATES", "make_fixture"]

SEED = 20261129
"""The generator's seed."""

STATES: tuple[tuple[str, str, int, int, str], ...] = (
    ("ME", "23", 1, 1, "Maine"),
    ("VT", "50", 1, 1, "Vermont"),
    ("MA", "25", 1, 1, "Massachusetts"),
    ("NY", "36", 1, 2, "New York"),
    ("NJ", "34", 1, 2, "New Jersey"),
    ("PA", "42", 1, 2, "Pennsylvania"),
    ("OH", "39", 2, 3, "Ohio"),
    ("IN", "18", 2, 3, "Indiana"),
    ("IL", "17", 2, 3, "Illinois"),
    ("MN", "27", 2, 4, "Minnesota"),
    ("IA", "19", 2, 4, "Iowa"),
    ("MO", "29", 2, 4, "Missouri"),
    ("FL", "12", 3, 5, "Florida"),
    ("GA", "13", 3, 5, "Georgia"),
    ("NC", "37", 3, 5, "North Carolina"),
    ("AL", "01", 3, 6, "Alabama"),
    ("TN", "47", 3, 6, "Tennessee"),
    ("KY", "21", 3, 6, "Kentucky"),
    ("TX", "48", 3, 7, "Texas"),
    ("OK", "40", 3, 7, "Oklahoma"),
    ("AR", "05", 3, 7, "Arkansas"),
    ("AZ", "04", 4, 8, "Arizona"),
    ("CO", "08", 4, 8, "Colorado"),
    ("NV", "32", 4, 8, "Nevada"),
    ("CA", "06", 4, 9, "California"),
    ("OR", "41", 4, 9, "Oregon"),
    ("WA", "53", 4, 9, "Washington"),
)
"""(postal, state code, Census region, Census division, name) of the example's states."""

_CENTRE = {
    1: (-71.0, 43.5),
    2: (-75.5, 41.5),
    3: (-85.0, 40.5),
    4: (-94.0, 42.0),
    5: (-81.5, 32.0),
    6: (-87.0, 35.0),
    7: (-97.0, 32.5),
    8: (-110.0, 37.0),
    9: (-121.0, 42.0),
}
YEARS = tuple(range(1990, 2026))
COUNTIES_PER_DIVISION = 20


def _gzip(data: bytes, level: int = 9) -> bytes:
    """Gzip bytes that are the same on every machine.

    ``gzip.compress(..., mtime=0)`` lets zlib write the header, and zlib puts the build
    machine's OS code in it (3 on Linux, 19 on macOS), so a file made on a laptop and the
    same file made in CI differ in one byte. ``GzipFile`` writes a fixed header instead
    (no name, time 0, OS code 255 "unknown"); the compressed data are unchanged.
    """
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", compresslevel=level, mtime=0) as gz:
        gz.write(data)
    return buf.getvalue()


def _csv_bytes(header: list[str], rows: list[list[object]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _cycle(years: np.ndarray) -> np.ndarray:
    """The national cycle on the log scale: boom to 2005, bust to 2011, slow recovery."""
    y = years.astype(float)
    boom = 0.5 * np.exp(-(((y - 2005.0) / 4.0) ** 2))
    bust = -0.9 * np.exp(-(((y - 2011.0) / 3.0) ** 2))
    return 0.15 * np.sin(2 * np.pi * (y - 1990.0) / 18.0) + boom + bust


def make_fixture(folder: Path | str) -> list[str]:
    """Write the example into ``folder``; return the file names written (byte-stable)."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    years = np.array(YEARS)
    nat = _cycle(years)
    permits: list[list[object]] = []
    residents: list[list[object]] = []
    centres: list[list[object]] = []
    by_division: dict[int, list[tuple[str, str, int, str]]] = {}
    for postal, st, region, division, sname in STATES:
        by_division.setdefault(division, []).append((postal, st, region, sname))
    state_rows: dict[str, list[object]] = {}
    for division in sorted(by_division):
        states = by_division[division]
        phase = rng.uniform(0, 2 * np.pi)
        div_cycle = 0.2 * np.sin(2 * np.pi * (years - 1990) / 12.0 + phase)
        div_level = rng.normal(0.0, 0.25)
        for i in range(COUNTIES_PER_DIVISION):
            postal, st, region, sname = states[i % len(states)]
            code = f"{st}9{i + 1:02d}"
            n_res = int(np.clip(np.exp(rng.normal(10.6, 1.3)), 2_000, 3_000_000))
            base = rng.normal(np.log(3.5), 0.55) + div_level
            trend = rng.normal(0.0, 0.025)
            noise = np.zeros(years.size)
            for t in range(years.size):
                prev = noise[t - 1] if t else 0.0
                noise[t] = 0.6 * prev + rng.normal(0.0, 0.25)
            log_rate = base + trend * (years - 2008) + nat + div_cycle + noise
            total = rng.poisson(np.exp(log_rate) * n_res / 1000.0)
            share5 = float(np.clip(0.04 + 0.08 * np.log(n_res / 50_000.0), 0.0, 0.6))
            share24 = float(np.clip(rng.normal(0.05, 0.02), 0.0, 0.2))
            split = np.array(
                [
                    rng.multinomial(k, [1 - share5 - share24, share24 * 0.4, share24 * 0.6, share5])
                    for k in total
                ]
            )
            rep_share = float(
                np.clip(0.95 - 0.1 * (n_res < 20_000) + rng.normal(0, 0.03), 0.5, 1.0)
            )
            reported = np.array([rng.binomial(k, rep_share) for k in total])
            for t, y in enumerate(years):
                u = split[t]
                permits.append(
                    [
                        code,
                        postal,
                        int(y),
                        *(int(v) for v in u),
                        int(reported[t]),
                        int(reported[t] != total[t]),
                    ]
                )
            growth = float(np.clip(0.01 + 1.5 * trend + rng.normal(0, 0.02), -0.15, 0.3))
            pop20 = int(n_res * (1 + rng.normal(0, 0.002)))
            pop25 = int(pop20 * (1 + growth))
            pops = np.linspace(pop20, pop25, 6).round().astype(int)
            natural = int(pop20 * rng.normal(-0.002 + 0.02 * (n_res > 200_000), 0.01))
            domestic = (pop25 - pop20) - natural
            nat_y = np.diff(np.linspace(0, natural, 6).round().astype(int))
            dom_y = np.diff(np.linspace(0, domestic, 6).round().astype(int))
            residents.append(
                [
                    "050",
                    region,
                    division,
                    st,
                    code[2:],
                    sname,
                    f"Sample County {code[2:]}",
                    n_res,
                    *(int(p) for p in pops),
                    *(int(v) for v in nat_y),
                    *(int(v) for v in dom_y),
                ]
            )
            lon0, lat0 = _CENTRE[division]
            centres.append(
                [code, round(lon0 + rng.normal(0, 2.0), 4), round(lat0 + rng.normal(0, 1.5), 4)]
            )
            state_rows.setdefault(
                st, ["040", region, division, st, "000", sname, sname, 0, *([0] * 16)]
            )
    # Four counties that must be left out, each for its own reason.
    extra = rng.poisson(30, size=(years.size, 4))
    extra_rows = (
        ("42950", "PA", 2005),
        ("36950", "NY", None),
        ("06950", "CA", None),
        ("39000", "OH", None),  # a balance-of-state row
    )
    for code, postal, skip in extra_rows:
        for t, y in enumerate(years):
            if y == skip:
                continue
            u = extra[t]
            permits.append([code, postal, int(y), *(int(v) for v in u), int(u.sum()), 0])
    for code, st, region, division, sname in (
        ("42950", "42", 1, 2, "Pennsylvania"),
        ("06950", "06", 4, 9, "California"),
        ("48950", "48", 3, 7, "Texas"),
    ):
        residents.append(
            [
                "050",
                region,
                division,
                st,
                code[2:],
                sname,
                f"Sample County {code[2:]}",
                40_000,
                *([40_000] * 6),
                *([0] * 5),
                *([0] * 5),
            ]
        )
    centres.append(["42950", -77.0, 41.0])
    centres.append(["36950", -75.0, 42.5])
    centres.append(["48950", -98.0, 31.0])
    permits.sort(key=lambda r: (str(r[0]), int(r[2])))  # type: ignore[arg-type]
    head_p = [
        "county",
        "state",
        "year",
        "units_1",
        "units_2",
        "units_3_4",
        "units_5plus",
        "units_reported",
        "imputed",
    ]
    head_r = (
        [
            "SUMLEV",
            "REGION",
            "DIVISION",
            "STATE",
            "COUNTY",
            "STNAME",
            "CTYNAME",
            "ESTIMATESBASE2020",
        ]
        + [f"POPESTIMATE{y}" for y in range(2020, 2026)]
        + [f"NATURALCHG{y}" for y in range(2021, 2026)]
        + [f"DOMESTICMIG{y}" for y in range(2021, 2026)]
    )
    rows_r = [state_rows[k] for k in sorted(state_rows)] + sorted(
        residents, key=lambda r: (str(r[3]), str(r[4]))
    )
    files = {
        "permits.csv.gz": _gzip(_csv_bytes(head_p, permits), 9),
        "residents.csv": _csv_bytes(head_r, rows_r),
        "centres.csv": _csv_bytes(["fips", "lon", "lat"], sorted(centres, key=lambda r: str(r[0]))),
        "truth.yaml": yaml.safe_dump(
            {
                "synthetic": True,
                "seed": SEED,
                "years": [YEARS[0], YEARS[-1]],
                "divisions": 9,
                "counties_per_division": COUNTIES_PER_DIVISION,
                "left_out": {
                    "42950": "no_continuous_record",
                    "36950": "no_residents_count",
                    "48950": "no_permit_office",
                    "06950": "no_centre",
                    "39000": "no_residents_count",
                },
                "rate": (
                    "exp(base + trend x (year - 2008) + national cycle + division cycle"
                    " + carried-over noise)"
                ),
                "noise_carry_over": 0.6,
                "noise_sd": 0.25,
                "base_rate_median": 3.5,
            },
            sort_keys=True,
        ).encode("utf-8"),
    }
    # The county without a centre: drop it from the centres file.
    files["centres.csv"] = b"\n".join(
        line for line in files["centres.csv"].split(b"\n") if not line.startswith(b"06950,")
    )
    for name, data in files.items():
        (out / name).write_bytes(data)
    return sorted(files)
