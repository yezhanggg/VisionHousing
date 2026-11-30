"""Read the national permit panel, the 2020 resident counts and the county centres into one table.

Plain-language summary
----------------------
The county model needs three things for every county:

- **permits**: homes authorized by building permit each year, 1990 to 2025, by
  building size (1, 2, 3-4, 5+ units), and how many of them permit offices
  reported themselves (the rest the Census Bureau imputed). These come from
  the Building Permits Survey county files, read by the same reader the
  baseline studies use (:func:`visionhousing.validation.donor_pool.build_national_panel`;
  its saved national table is reused when it is on disk);
- **residents**: one fixed count per county, the 2020 estimates base from the
  Census county population file (``co-est2025-alldata.csv``), with the county's
  name, Census region and division, and its 2020 to 2025 population change,
  net domestic migration and natural change (used only for the growth types);
- **a centre**: longitude and latitude, written by the county outline script
  (``data/context/US/county_centres.csv``: columns ``fips, lon, lat``), used only
  for the distance input.

:func:`assemble` keeps a county only when it is in every yearly permit file,
has a resident count above zero and has a centre. Every county left out is
listed with its reason (``no_continuous_record``, ``no_residents_count``,
``no_permit_office``, ``no_centre``); nothing is dropped silently. Connecticut's
counties became planning regions in the permit files after 2022, so they have
no continuous record and are listed that way. One renumbering is undone before
that test (:func:`recode_permits`, the fixed rules' ``recode`` list): Miami-Dade
is 12025 in the permit files up to 1998 and 12086 after, the same county
renumbered by the Census Bureau in 1997. Codes that are not current counties
(retired codes, balance-of-state rows) are marked ``current: False``.

A :class:`CountyPanel` is plain arrays. :meth:`CountyPanel.until` cuts every
yearly array at an origin, which is how the feature builder is handed only the
years a model may read.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "STRUCTURE_TYPES",
    "CountyPanel",
    "assemble",
    "input_paths",
    "load_panel",
    "missing_inputs",
    "read_centres",
    "read_permits",
    "read_residents",
    "recode_permits",
]

STRUCTURE_TYPES: tuple[str, ...] = ("units_1", "units_2", "units_3_4", "units_5plus")
"""The four building-size columns, in the order of the last axis of ``units``."""


@dataclass(frozen=True)
class CountyPanel:
    """Kept counties, their permits by year and building size, and their fixed facts.

    Attributes:
        fips: 5-digit county codes, sorted, shape (n,).
        name: Census county names, shape (n,).
        state: Postal codes, shape (n,).
        division: Census division (1 to 9), shape (n,).
        region: Census region (1 to 4), shape (n,).
        residents: The 2020 estimates base, shape (n,).
        lon, lat: The county centre in degrees, shape (n,).
        years: Calendar years, ascending and consecutive, shape (Y,).
        units: Homes authorized by building size, shape (n, Y, 4).
        reported: Homes reported by permit offices (not imputed), shape (n, Y).
        components: ``pop_first``, ``pop_last`` (July populations of the first and
            last estimate years), ``domestic`` and ``natural`` (summed over the years
            after the first), shape (n,) each; used only for the growth types.
        large_lon, large_lat: Centres of every county (kept or not) with at least
            the distance input's resident count.
        left_out: One mapping per county not kept: ``fips``, ``state``, ``name``, ``reason``
            and ``current`` (True when the code is a county in the population file; old,
            retired and balance-of-state codes of the permit files are False).
        synthetic: True for the synthetic example.
        component_years: (first, last) estimate years of ``components``.
        division_names, region_names: Census names by number (labels only).
        state_info: Per postal code: ``fips``, ``name``, ``region``, ``division``.
    """

    fips: np.ndarray
    name: np.ndarray
    state: np.ndarray
    division: np.ndarray
    region: np.ndarray
    residents: np.ndarray
    lon: np.ndarray
    lat: np.ndarray
    years: np.ndarray
    units: np.ndarray
    reported: np.ndarray
    components: Mapping[str, np.ndarray]
    large_lon: np.ndarray
    large_lat: np.ndarray
    left_out: tuple[Mapping[str, str], ...] = ()
    synthetic: bool = False
    component_years: tuple[int, int] = (2020, 2025)
    division_names: Mapping[int, str] = field(default_factory=dict)
    region_names: Mapping[int, str] = field(default_factory=dict)
    state_info: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    @property
    def n(self) -> int:
        """Number of kept counties."""
        return int(self.fips.size)

    def totals(self) -> np.ndarray:
        """Homes authorized, all building sizes, shape (n, Y).

        A plain sum, so a missing (``NaN``) size makes the year ``NaN``: a gap is
        never read as zero.
        """
        return self.units.sum(axis=2)

    def index_of(self, year: int) -> int:
        """Position of a calendar year on the year axis (raises ``IndexError`` outside it)."""
        i = int(year) - int(self.years[0])
        if not 0 <= i < self.years.size:
            raise IndexError(f"year {year} is outside {self.years[0]}-{self.years[-1]}")
        return i

    def until(self, origin: int) -> CountyPanel:
        """The same panel with every yearly array cut after ``origin`` (years <= origin only)."""
        stop = self.index_of(origin) + 1
        return replace(
            self,
            years=self.years[:stop],
            units=self.units[:, :stop, :],
            reported=self.reported[:, :stop],
        )


def _text(path: Path) -> str:
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:  # some Census files are Latin-1 (names such as Doña Ana)
        return data.decode("latin-1")


def read_permits(
    path: Path | str | None = None,
    *,
    files: Sequence[Path] | None = None,
    states: Sequence[str] | None = None,
) -> pd.DataFrame:
    """The county-year permit table: ``county, state, year``, the four sizes, ``units_reported``.

    Reads the national table the baseline studies saved (``path``, a gzip CSV) when
    it exists; otherwise reads the yearly files ``files`` for ``states`` with the
    same reader (:func:`visionhousing.validation.donor_pool.build_national_panel`),
    without saving anything.
    """
    from visionhousing.validation.donor_pool import build_national_panel

    if path is not None and Path(path).exists():
        table = build_national_panel([], {"states": list(states or [])}, cache=Path(path))
    else:
        if not files:
            raise FileNotFoundError(
                f"no permit table at {path} and no yearly county files given; "
                "run `visionhousing validate-donor-pool` or fetch the county files first"
            )
        table = build_national_panel(list(files), {"states": list(states or [])}, cache=None)
    table = table.copy()
    table["county"] = table["county"].astype(str).str.zfill(5)
    table["year"] = table["year"].astype(int)
    return table


def read_residents(path: Path | str) -> dict[str, Any]:
    """Read the Census county population file (``co-est2025-alldata.csv`` layout).

    Columns are read by name. Returns ``counties`` (one row per county: ``fips``,
    ``state_fips``, ``name``, ``region``, ``division``, ``residents``, ``pop_first``,
    ``pop_last``, ``domestic``, ``natural``), ``states`` (state code to name),
    ``years`` (first and last estimate years) and the region and division of each
    state.
    """
    rows = list(csv.DictReader(io.StringIO(_text(Path(path)))))
    if not rows:
        raise ValueError(f"{path}: no rows")
    head = {k.strip().upper(): k for k in rows[0]}
    years = sorted(int(k[len("POPESTIMATE") :]) for k in head if k.startswith("POPESTIMATE"))
    if len(years) < 2:
        raise ValueError(f"{path}: needs at least two POPESTIMATE years")
    first, last = years[0], years[-1]
    later = [y for y in years if y > first]

    def get(r: Mapping[str, str], col: str) -> str:
        return (r.get(head[col]) or "").strip()

    out, states = [], {}
    for r in rows:
        level = get(r, "SUMLEV")
        st = get(r, "STATE").zfill(2)
        if level == "040":
            states[st] = {
                "name": get(r, "STNAME"),
                "region": int(get(r, "REGION") or 0),
                "division": int(get(r, "DIVISION") or 0),
            }
            continue
        if level != "050":
            continue
        base = get(r, "ESTIMATESBASE2020")
        out.append(
            {
                "fips": st + get(r, "COUNTY").zfill(3),
                "state_fips": st,
                "name": get(r, "CTYNAME"),
                "region": int(get(r, "REGION") or 0),
                "division": int(get(r, "DIVISION") or 0),
                "residents": float(base) if base else np.nan,
                "pop_first": float(get(r, f"POPESTIMATE{first}") or "nan"),
                "pop_last": float(get(r, f"POPESTIMATE{last}") or "nan"),
                "domestic": float(sum(float(get(r, f"DOMESTICMIG{y}") or 0) for y in later)),
                "natural": float(sum(float(get(r, f"NATURALCHG{y}") or 0) for y in later)),
            }
        )
    return {"counties": pd.DataFrame(out), "states": states, "years": (first, last)}


def read_centres(path: Path | str) -> pd.DataFrame:
    """County centres: ``fips, lon, lat`` (degrees), as written by the county outline script."""
    table = pd.read_csv(path, dtype={"fips": str}, keep_default_na=False, na_values=[""])
    missing = [c for c in ("fips", "lon", "lat") if c not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    table["fips"] = table["fips"].str.zfill(5)
    return table[["fips", "lon", "lat"]]


def assemble(
    permits: pd.DataFrame,
    residents: Mapping[str, Any],
    centres: pd.DataFrame,
    *,
    first_year: int,
    last_year: int,
    min_large_residents: float,
    division_names: Mapping[int, str] | None = None,
    region_names: Mapping[int, str] | None = None,
    state_fips: Mapping[str, str] | None = None,
    synthetic: bool = False,
) -> CountyPanel:
    """Join the three inputs, keep the counties with a full record, list the rest.

    Args:
        permits: From :func:`read_permits`.
        residents: From :func:`read_residents`.
        centres: From :func:`read_centres`.
        first_year: The first year every kept county must have (1990).
        last_year: The last year every kept county must have (2025).
        min_large_residents: The resident count of a "large" county (distance input).
        division_names: Census division names by number (labels only).
        region_names: Census region names by number (labels only).
        state_fips: Postal code -> 2-digit state code.
        synthetic: True for the synthetic example.

    Returns:
        The panel of kept counties, with ``left_out`` filled.
    """
    years = np.arange(int(first_year), int(last_year) + 1)
    p = permits[(permits["year"] >= first_year) & (permits["year"] <= last_year)].copy()
    p["county"] = p["county"].astype(str).str.zfill(5)
    if p.duplicated(["county", "year"]).any():
        raise ValueError("permit table lists a county-year more than once")
    res = residents["counties"].set_index("fips")
    cen = centres.set_index("fips")
    fips_to_state = {v: k for k, v in (state_fips or {}).items()}
    left: list[dict[str, str]] = []
    keep: list[str] = []
    state_of: dict[str, str] = {}
    for county, part in p.groupby("county", sort=True):
        st = str(part["state"].iloc[0]) if "state" in part else fips_to_state.get(county[:2], "")
        state_of[county] = st
        name = str(res.at[county, "name"]) if county in res.index else ""
        vals = part[list(STRUCTURE_TYPES)].to_numpy(dtype=float)
        complete = part["year"].nunique() == years.size and not np.isnan(vals).any()
        if not complete:
            reason = "no_continuous_record"
        elif county not in res.index or not res.at[county, "residents"] > 0:
            reason = "no_residents_count"
        elif county not in cen.index:
            reason = "no_centre"
        else:
            keep.append(county)
            continue
        left.append(
            {
                "fips": county,
                "state": st,
                "name": name,
                "reason": reason,
                "current": county in res.index,
            }
        )
    in_permits = set(p["county"])
    for county in sorted(set(res.index) - in_permits):
        left.append(
            {
                "fips": county,
                "state": fips_to_state.get(county[:2], ""),
                "name": str(res.at[county, "name"]),
                "reason": "no_permit_office",
                "current": True,
            }
        )
    left.sort(key=lambda r: r["fips"])
    keep_index = pd.Index(keep)
    q = p[p["county"].isin(keep_index)].sort_values(["county", "year"])
    n, y = len(keep), years.size
    units = q[list(STRUCTURE_TYPES)].to_numpy(dtype=float).reshape(n, y, len(STRUCTURE_TYPES))
    reported = q["units_reported"].to_numpy(dtype=float).reshape(n, y)
    sub = res.loc[keep_index]
    big = res[res["residents"] >= float(min_large_residents)].index.intersection(cen.index)
    states = residents.get("states") or {}
    return CountyPanel(
        fips=np.array(keep, dtype=object),
        name=sub["name"].to_numpy(dtype=object),
        state=np.array([state_of[c] for c in keep], dtype=object),
        division=sub["division"].to_numpy(dtype=int),
        region=sub["region"].to_numpy(dtype=int),
        residents=sub["residents"].to_numpy(dtype=float),
        lon=cen.loc[keep_index, "lon"].to_numpy(dtype=float),
        lat=cen.loc[keep_index, "lat"].to_numpy(dtype=float),
        years=years,
        units=units,
        reported=reported,
        components={
            k: sub[k].to_numpy(dtype=float)
            for k in ("pop_first", "pop_last", "domestic", "natural")
        },
        large_lon=cen.loc[big, "lon"].to_numpy(dtype=float),
        large_lat=cen.loc[big, "lat"].to_numpy(dtype=float),
        left_out=tuple(left),
        synthetic=synthetic,
        component_years=tuple(residents.get("years") or (2020, 2025)),  # type: ignore[arg-type]
        division_names=dict(division_names or {}),
        region_names=dict(region_names or {}),
        state_info={
            fips_to_state[k]: {"fips": k, **v} for k, v in states.items() if k in fips_to_state
        },
    )


def recode_permits(permits: pd.DataFrame, recode: Mapping[str, str]) -> pd.DataFrame:
    """Read old permit-file county codes under their new code (the fixed rules' ``recode`` list).

    Only listed renumberings of one and the same county are undone (Miami-Dade: 12025 became
    12086 in 1997). A year that holds both codes is refused rather than added up.
    """
    if not recode:
        return permits
    out = permits.copy()
    out["county"] = out["county"].astype(str).str.zfill(5)
    for old, new in recode.items():
        old_years = set(out.loc[out["county"] == old, "year"])
        both = old_years & set(out.loc[out["county"] == new, "year"])
        if both:
            raise ValueError(f"recode {old} -> {new}: both codes in {sorted(both)}")
        out.loc[out["county"] == old, "county"] = new
    return out


def _large_threshold(scoring: Mapping[str, Any]) -> float:
    spec = next(f for f in scoring["features"]["list"] if f["kind"] == "log1p_km_to_large_county")
    return float(spec["min_residents"])


def input_paths(settings: Mapping[str, Any], root: Path | None = None) -> dict[str, Path]:
    """Where the real inputs are read from (made absolute against the repository)."""
    from .settings import resolve

    paths = settings["paths"]
    return {
        k: resolve(paths[k], root)
        for k in ("permits_panel", "permits_files", "states_list", "residents", "centres")
    }


def missing_inputs(settings: Mapping[str, Any], root: Path | None = None) -> list[str]:
    """The real inputs not on disk yet, each with the command that makes it."""
    p = input_paths(settings, root)
    out = []
    files = sorted(p["permits_files"].glob("co????a.txt")) if p["permits_files"].is_dir() else []
    if not p["permits_panel"].exists() and not files:
        out.append(f"permit table {p['permits_panel']} (run `visionhousing validate-donor-pool`)")
    if not p["residents"].exists():
        out.append(f"resident counts {p['residents']} (run `make context STATE=US`)")
    if not p["centres"].exists():
        out.append(f"county centres {p['centres']} (run `python scripts/gen_county_shapes.py`)")
    return out


def load_panel(
    settings: Mapping[str, Any], *, fixture: Path | None = None, root: Path | None = None
) -> CountyPanel:
    """Read and join the inputs: the synthetic example's files, or the real ones.

    Args:
        settings: The whole settings file (``paths``, ``census_names``, ``scoring``).
        fixture: Folder of the synthetic example (``permits.csv.gz``, ``residents.csv``,
            ``centres.csv``); ``None`` reads the real files.
        root: Repository folder the settings paths are relative to.
    """
    import yaml

    from visionhousing.data.sources import STATE_FIPS

    scoring = settings["scoring"]
    t = scoring["target"]
    names = settings.get("census_names") or {}
    if fixture is not None:
        f = Path(fixture)
        permits = read_permits(f / "permits.csv.gz")
        residents = read_residents(f / "residents.csv")
        centres = read_centres(f / "centres.csv")
    else:
        miss = missing_inputs(settings, root)
        if miss:
            raise FileNotFoundError("county model inputs not on disk: " + "; ".join(miss))
        p = input_paths(settings, root)
        states = yaml.safe_load(p["states_list"].read_text(encoding="utf-8"))["states"]
        files = sorted(p["permits_files"].glob("co????a.txt"))
        permits = read_permits(p["permits_panel"], files=files, states=states)
        residents = read_residents(p["residents"])
        centres = read_centres(p["centres"])
    recode = {str(k): str(v["to"]) for k, v in (scoring["counties"].get("recode") or {}).items()}
    return assemble(
        recode_permits(permits, recode),
        residents,
        centres,
        first_year=int(t["first_year"]),
        last_year=int(t["last_year"]),
        min_large_residents=_large_threshold(scoring),
        division_names={int(k): str(v) for k, v in (names.get("divisions") or {}).items()},
        region_names={int(k): str(v) for k, v in (names.get("regions") or {}).items()},
        state_fips=dict(STATE_FIPS),
        synthetic=fixture is not None,
    )
