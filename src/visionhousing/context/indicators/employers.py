"""Jobs at large firms: county counts from two public Census Bureau files.

Plain-language summary
----------------------
No public file names the employers in a county. Two Census Bureau files count
them in aggregate, and both are U.S. government works in the public domain:

1. **Business Dynamics Statistics (BDS), county by firm size** (release 2023,
   ``bds2023_st_cty_fzc.csv``, with the all-firms county file
   ``bds2023_st_cty.csv`` for the county total). A *firm* is a whole company,
   counted with all its locations in the country; the file puts each county's
   jobs and establishments into three firm-size classes (1-19, 20-499 and 500
   or more employees). For firms with **500 or more employees** this module
   reads, per county:

   - jobs (employment on March 12, 2023) and the share of all the county's jobs;
   - establishments (locations) of those firms;
   - jobs created and jobs destroyed at their establishments in the latest
     year (March 2022 to March 2023), and summed over the five years to March
     2023 (each year runs from March to March). Created and destroyed are
     always shown as two numbers; their difference (net jobs created) is a
     third indicator with its own formula, never a silent replacement for
     the two;
   - establishment openings and closings over the five years, and the latest
     year's opening and closing rates.

2. **County Business Patterns (CBP), establishment-size columns** (2023 and
   2018 county files). An *establishment* is one location. The all-sector row
   of each county counts establishments by their own mid-March employment, in
   nine classes up to "1,000 or more". This module reads the count of
   establishments with **250 or more**, **500 or more** and **1,000 or more**
   employees in 2023, and the change since 2018.

**Withheld cells stay withheld.** The BDS writes ``D`` for a cell withheld to
protect a firm's data and ``N`` for one it does not publish; they become
``suppressed`` and ``missing`` rows (no number), never zeros. A five-year sum
with any withheld year is withheld too. CBP writes ``N`` in a size class it
withholds; the county's total establishment count still includes those
establishments, so the number hidden in the withheld classes is known
(total minus the published classes). When every withheld class lies inside the
count asked for, or nothing is hidden, the count is exact. Otherwise the count
carries the label ``floor`` with its possible range (published classes up to
published classes plus the hidden ones), and a change between two years that
uses such a count is withheld.

Everything here is descriptive: how many jobs are at large firms and how many
large establishments there are, not why they came or went. Layoff notices
(state notices under the federal law on plant closings) are linked from the
screens, never read here.

Files are fetched by :func:`fetch` (``python -m
visionhousing.context.indicators.employers fetch``) from the addresses in the
source registry into ``data/context/_raw/employers/``. :func:`build` looks in
``<raw>/employers/`` first, then there.
"""

from __future__ import annotations

import argparse
import csv
import io
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows
from visionhousing.context.store import DATA_ROOT, US
from visionhousing.data.sources import STATE_FIPS

__all__ = [
    "BDS_FIRM_SIZE_SOURCE",
    "BDS_SOURCE",
    "BDS_YEAR",
    "CBP_SIZE_SOURCE",
    "CBP_YEARS",
    "RAW_SUBDIR",
    "SIZE_CLASSES",
    "SizeCount",
    "build",
    "fetch",
    "large_count",
    "read_bds",
    "read_cbp_sizes",
    "record_fixture",
]

BDS_FIRM_SIZE_SOURCE = "bds_county_firm_size"
BDS_SOURCE = "bds_county"
CBP_SIZE_SOURCE = "cbp_county_size_classes"
BDS_YEAR = 2023
"""The BDS release read (its last year)."""
BDS_SPAN = 5
"""Years of job flows summed (the five years to March of :data:`BDS_YEAR`)."""
CBP_YEARS = (2018, 2023)
"""CBP years compared, earlier first (2024 was not published when this was written)."""
RAW_SUBDIR = "employers"
FALLBACK_RAW = DATA_ROOT / "_raw"
"""Second place the builder looks for downloads (in the repository, not in git)."""

LARGE_FIRMS = "c) 500+"
"""The BDS firm-size class read (firms with 500 or more employees)."""
SIZE_CLASSES = (
    ("n<5", 0),
    ("n5_9", 5),
    ("n10_19", 10),
    ("n20_49", 20),
    ("n50_99", 50),
    ("n100_249", 100),
    ("n250_499", 250),
    ("n500_999", 500),
    ("n1000", 1000),
)
"""CBP establishment-size columns and the smallest employment in each class."""
THRESHOLDS = (250, 500, 1000)

_WITHHELD = {"D": "suppressed", "S": "suppressed", "X": "not_applicable", "N": "missing"}
"""BDS cell codes and the value state each becomes (BDS codebook)."""


# ----------------------------------------------------------------- files


def _source(ident: str):
    from visionhousing.data.registry import get_source

    return get_source(ident)


def _urls() -> dict[str, str]:
    """Download address by local file name, from the source registry."""
    urls = {}
    for ident in (BDS_FIRM_SIZE_SOURCE, BDS_SOURCE):
        url = _source(ident).url(year=BDS_YEAR)
        urls[url.rsplit("/", 1)[1]] = url
    for year in CBP_YEARS:
        url = _source(CBP_SIZE_SOURCE).url(year=year, yy=f"{year % 100:02d}")
        urls[url.rsplit("/", 1)[1]] = url
    return urls


def _bds_names() -> tuple[str, str]:
    names = list(_urls())
    return names[0], names[1]


def _cbp_name(year: int) -> str:
    return f"cbp{year % 100:02d}co.zip"


def _find(raw: Path, name: str) -> Path | None:
    for folder in (Path(raw) / RAW_SUBDIR, FALLBACK_RAW / RAW_SUBDIR):
        if (folder / name).is_file():
            return folder / name
    return None


def fetch(raw: Path | str = FALLBACK_RAW, *, refresh: bool = False, client=None) -> list[Path]:
    """Download the two BDS files and the two CBP county zips into ``<raw>/employers/``.

    About 100 MB in all. Uses the project fetcher
    (:class:`visionhousing.data.http.HttpClient`); files already there are kept
    unless ``refresh``.
    """
    from visionhousing.data.http import HttpClient

    client = client or HttpClient()
    folder = Path(raw) / RAW_SUBDIR
    folder.mkdir(parents=True, exist_ok=True)
    done = []
    for name, url in _urls().items():
        dest = folder / name
        if refresh or not dest.is_file():
            client.download(url, dest)
        done.append(dest)
    return done


# ----------------------------------------------------------------- BDS


@dataclass(frozen=True)
class BdsCell:
    """One BDS cell: a number, or ``None`` with the value state of the publisher's code."""

    value: float | None
    state: str = "observed"


def _bds_cell(text: str) -> BdsCell:
    text = text.strip()
    if text in _WITHHELD:
        return BdsCell(None, _WITHHELD[text])
    if text == "":
        return BdsCell(None, "missing")
    return BdsCell(float(text))


def read_bds(
    path: Path, state_fips: str, *, firm_size: str | None = LARGE_FIRMS, first_year: int = 0
) -> dict[tuple[str, int], dict[str, BdsCell]]:
    """Read a BDS county file into cells by (county, year).

    Args:
        path: ``bds2023_st_cty_fzc.csv`` (with ``firm_size``) or ``bds2023_st_cty.csv``
            (``firm_size=None``).
        state_fips: Keep this state's counties only.
        firm_size: The ``fsizecoarse`` class to keep, or ``None`` for a file without it.
        first_year: Drop earlier years.

    Columns are read by name. Withheld codes stay withheld (never zero).
    """
    out: dict[tuple[str, int], dict[str, BdsCell]] = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["st"].zfill(2) != state_fips or int(r["year"]) < first_year:
                continue
            if firm_size is not None and r["fsizecoarse"].strip() != firm_size:
                continue
            if r["cty"].zfill(3) == "999":  # statewide, no county
                continue
            key = (r["st"].zfill(2) + r["cty"].zfill(3), int(r["year"]))
            skip = {"year", "st", "cty", "fsizecoarse"}
            out[key] = {k: _bds_cell(v) for k, v in r.items() if k not in skip}
    return out


# ----------------------------------------------------------------- CBP


def _cbp_lines(path: Path) -> Iterator[dict[str, str]]:
    """Rows of a CBP county zip (its one ``.txt`` member), streamed."""
    with zipfile.ZipFile(path) as zf:
        member = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
        with zf.open(member) as raw:
            text = io.TextIOWrapper(raw, encoding="latin-1", newline="")
            yield from csv.DictReader(text)


def read_cbp_sizes(path: Path, state_fips: str) -> dict[str, dict[str, str]]:
    """Each county's all-sector row: total establishments and the nine size columns, as text.

    Statewide rows (county ``999``) are left out. ``N`` cells are kept as written.
    """
    out = {}
    for r in _cbp_lines(path):
        if r["fipstate"].zfill(2) != state_fips or r["naics"].strip() != "------":
            continue
        if r["fipscty"] == "999":
            continue
        cells = {"est": r["est"].strip()}
        cells.update({col: r[col].strip() for col, _ in SIZE_CLASSES})
        out[r["fipstate"].zfill(2) + r["fipscty"].zfill(3)] = cells
    return out


@dataclass(frozen=True)
class SizeCount:
    """A count of establishments at or above a size, with its possible range.

    ``low == high`` when the count is exact; otherwise part of it sits in
    withheld size classes and the true count lies between the two.
    """

    low: int
    high: int

    @property
    def exact(self) -> bool:
        """True when no withheld class could change the count."""
        return self.low == self.high


def large_count(cells: dict[str, str], threshold: int) -> SizeCount:
    """Establishments with ``threshold`` or more employees from one CBP all-sector row.

    ``hidden`` = total establishments minus every published class (the
    establishments in withheld ``N`` classes). If every withheld class is at or
    above the threshold, they all count; if none is, none does; if they straddle
    it, the count is a range.
    """
    published_above = 0
    published_all = 0
    withheld_above = withheld_below = False
    for col, low in SIZE_CLASSES:
        text = cells[col]
        if text == "N":
            if low >= threshold:
                withheld_above = True
            else:
                withheld_below = True
            continue
        published_all += int(text)
        if low >= threshold:
            published_above += int(text)
    hidden = int(cells["est"]) - published_all
    if hidden < 0:
        raise ValueError(
            f"size classes add to more than the total ({published_all} > {cells['est']})"
        )
    if hidden == 0 or not withheld_above:
        return SizeCount(published_above, published_above)
    if not withheld_below:
        return SizeCount(published_above + hidden, published_above + hidden)
    return SizeCount(published_above, published_above + hidden)


# ----------------------------------------------------------------- rows


def _row(
    ident: str,
    county: str,
    period: str,
    value: float | None,
    *,
    source: str,
    value_state: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    state = value_state or ("observed" if value is not None else "missing")
    if value_state is None and value == 0 and "low" not in extra:
        state = "true_zero"  # an exact zero; a floor of zero keeps its range
    has = state in ("observed", "true_zero", "imputed")
    return {
        "indicator": ident,
        "level": "county",
        "geoid": county,
        "period": period,
        "value": value if has else None,
        "value_state": state,
        "source_ids": source,
        **(extra if has else {}),
    }


def _first_gap(cells: Iterable[BdsCell | None]) -> str | None:
    """The value state of the first unusable cell (absent rows are ``missing``), else None."""
    for c in cells:
        if c is None:
            return "missing"
        if c.value is None:
            return c.state
    return None


def _bds_rows(
    large: dict[tuple[str, int], dict[str, BdsCell]],
    total: dict[tuple[str, int], dict[str, BdsCell]],
    counties: list[str],
    want: set[str],
) -> list[dict[str, Any]]:
    src, both = BDS_FIRM_SIZE_SOURCE, f"{BDS_FIRM_SIZE_SOURCE};{BDS_SOURCE}"
    last = BDS_YEAR
    years = range(last - BDS_SPAN + 1, last + 1)
    span = f"{last - BDS_SPAN}-{last}"
    out: list[dict[str, Any]] = []

    def cell(county: str, year: int, col: str) -> BdsCell | None:
        return large.get((county, year), {}).get(col)

    for county in counties:
        # Stock on March 12 of the last year.
        for ident, col in (
            ("emp_bds_large_firm_jobs", "emp"),
            ("emp_bds_large_firm_establishments", "estabs"),
        ):
            if ident in want:
                c = cell(county, last, col)
                gap = _first_gap([c])
                out.append(
                    _row(
                        ident,
                        county,
                        str(last),
                        None if gap else c.value,
                        source=src,
                        value_state=gap,
                    )  # type: ignore[union-attr]
                )
        ident = "emp_bds_large_firm_jobs_share"
        if ident in want:
            a = cell(county, last, "emp")
            b = total.get((county, last), {}).get("emp")
            gap = _first_gap([a, b])
            if gap is None and not b.value:  # type: ignore[union-attr]
                gap = "missing"
            value = None if gap else a.value / b.value  # type: ignore[union-attr,operator]
            out.append(
                _row(
                    ident,
                    county,
                    str(last),
                    value,
                    source=both,
                    value_state=gap,
                    n=None if gap else round(b.value),
                )  # type: ignore[union-attr,arg-type]
            )
        # The latest year's flows (March 2022 to March 2023). One period per place and
        # indicator, because the layer ranks values by place code; every year is read
        # (the five-year sums use them) and the yearly series can be written once the
        # layer ranks per period.
        for ident, col in (
            ("emp_bds_large_firm_jobs_created", "job_creation"),
            ("emp_bds_large_firm_jobs_destroyed", "job_destruction"),
        ):
            if ident not in want:
                continue
            for y in (last,):
                c = cell(county, y, col)
                gap = _first_gap([c])
                out.append(
                    _row(
                        ident,
                        county,
                        f"{y - 1}-{y}",
                        None if gap else c.value,
                        source=src,
                        value_state=gap,
                    )  # type: ignore[union-attr]
                )
        # Five-year sums; one withheld year withholds the sum.
        for ident, col in (
            ("emp_bds_large_firm_jobs_created_5y", "job_creation"),
            ("emp_bds_large_firm_jobs_destroyed_5y", "job_destruction"),
            ("emp_bds_large_firm_net_jobs_created_5y", "net_job_creation"),
            ("emp_bds_large_firm_openings_5y", "estabs_entry"),
            ("emp_bds_large_firm_closings_5y", "estabs_exit"),
        ):
            if ident not in want:
                continue
            cells = [cell(county, y, col) for y in years]
            gap = _first_gap(cells)
            value = None if gap else sum(c.value for c in cells)  # type: ignore[union-attr,misc]
            out.append(
                _row(ident, county, span, value, source=src, value_state=gap, window=BDS_SPAN)
            )
        # Latest year's opening and closing rates (the publisher's, in percent).
        for ident, col in (
            ("emp_bds_large_firm_opening_rate", "estabs_entry_rate"),
            ("emp_bds_large_firm_closing_rate", "estabs_exit_rate"),
        ):
            if ident not in want:
                continue
            c, n = cell(county, last, col), cell(county, last, "estabs")
            gap = _first_gap([c, n])
            out.append(
                _row(
                    ident,
                    county,
                    f"{last - 1}-{last}",
                    None if gap else c.value / 100,  # type: ignore[union-attr,operator]
                    source=src,
                    value_state=gap,
                    n=None if gap else round(n.value),
                )  # type: ignore[union-attr,arg-type]
            )
    return out


def _cbp_rows(
    sizes: dict[int, dict[str, dict[str, str]]], counties: list[str], want: set[str]
) -> list[dict[str, Any]]:
    first, last = CBP_YEARS
    src = CBP_SIZE_SOURCE
    out: list[dict[str, Any]] = []
    for county in counties:
        for t in THRESHOLDS:
            now = sizes[last].get(county)
            before = sizes[first].get(county)
            count_now = large_count(now, t) if now else None
            ident = f"emp_cbp_establishments_{t}plus"
            if ident in want:
                if count_now is None:
                    out.append(_row(ident, county, str(last), None, source=src))
                elif count_now.exact:
                    out.append(_row(ident, county, str(last), count_now.low, source=src))
                else:
                    out.append(
                        _row(
                            ident,
                            county,
                            str(last),
                            count_now.low,
                            source=src,
                            label="floor",
                            low=count_now.low,
                            high=count_now.high,
                        )
                    )
            ident = f"emp_cbp_establishments_{t}plus_change"
            if ident in want:
                period = f"{first}-{last}"
                count_before = large_count(before, t) if before else None
                if count_now is None or count_before is None:
                    out.append(_row(ident, county, period, None, source=src))
                elif not (count_now.exact and count_before.exact):
                    out.append(
                        _row(ident, county, period, None, source=src, value_state="suppressed")
                    )
                else:
                    out.append(
                        _row(
                            ident,
                            county,
                            period,
                            count_now.low - count_before.low,
                            source=src,
                        )
                    )
    return out


# ----------------------------------------------------------------- builder


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Fill the large-firm indicators for one state's counties (no state or tract rows).

    Raises:
        FileNotFoundError: Neither the BDS files nor the CBP files have been fetched.
    """
    out = Rows()
    if inputs.state == US:
        return out
    want = set(indicators)
    fips = STATE_FIPS[inputs.state]
    fzc_name, cty_name = _bds_names()
    fzc, cty = _find(inputs.raw, fzc_name), _find(inputs.raw, cty_name)
    cbp = {y: _find(inputs.raw, _cbp_name(y)) for y in CBP_YEARS}
    have_bds = fzc is not None and cty is not None
    have_cbp = all(cbp.values())
    if not have_bds and not have_cbp:
        raise FileNotFoundError(
            f"{fzc_name} and {_cbp_name(CBP_YEARS[-1])}: "
            "run `python -m visionhousing.context.indicators.employers fetch`"
        )
    first = BDS_YEAR - BDS_SPAN + 1
    large = read_bds(fzc, fips, first_year=first) if have_bds else {}
    total = read_bds(cty, fips, firm_size=None, first_year=BDS_YEAR) if have_bds else {}
    sizes = {y: read_cbp_sizes(p, fips) for y, p in cbp.items()} if have_cbp else {}
    counties = sorted(
        {c for c, _ in large} | {c for c, _ in total} | {c for s in sizes.values() for c in s}
    )
    if have_bds:
        out.county += _bds_rows(large, total, counties, want)
    if have_cbp:
        out.county += _cbp_rows(sizes, counties, want)
    return out


def record_fixture(raw: Path | str, dest: Path | str, counties: Iterable[str]) -> list[Path]:
    """Copy the rows of a few counties from the fetched files into small files of the same layout.

    Used once to record the test fixture in ``tests/fixtures/context_employers/``
    (published public-domain rows, a few kilobytes). The zips are written with a
    fixed time stamp so the bytes do not change between recordings.
    """
    keep = set(counties)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    fzc_name, cty_name = _bds_names()
    for name in (fzc_name, cty_name):
        src = _find(Path(raw), name)
        if src is None:
            raise FileNotFoundError(name)
        lines = src.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        body = [
            ln
            for ln in lines[1:]
            if ln.split(",")[1].zfill(2) + ln.split(",")[2].zfill(3) in keep
            and int(ln.split(",")[0]) >= BDS_YEAR - BDS_SPAN - 1
        ]
        (dest / name).write_text(lines[0] + "".join(body), encoding="utf-8")
        written.append(dest / name)
    for year in CBP_YEARS:
        src = _find(Path(raw), _cbp_name(year))
        if src is None:
            raise FileNotFoundError(_cbp_name(year))
        with zipfile.ZipFile(src) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
            text = zf.read(member).decode("latin-1").splitlines(keepends=True)
        body = []
        for ln in text[1:]:
            parts = ln.replace('"', "").split(",")
            if parts[0] + parts[1] in keep and parts[2] in ("------", "23----"):
                body.append(ln)
        info = zipfile.ZipInfo(member, date_time=(2020, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        out = dest / _cbp_name(year)
        with zipfile.ZipFile(out, "w") as zf:
            zf.writestr(info, (text[0] + "".join(body)).encode("latin-1"))
        written.append(out)
    return written


def main(argv: list[str] | None = None) -> int:
    """``python -m visionhousing.context.indicators.employers fetch [--raw DIR] [--refresh]``."""
    parser = argparse.ArgumentParser(description="Fetch the large-firm context sources")
    parser.add_argument("step", choices=["fetch", "record-fixture"])
    parser.add_argument("--raw", type=Path, default=FALLBACK_RAW, help="download folder")
    parser.add_argument("--refresh", action="store_true", help="download again")
    parser.add_argument("--out", type=Path, help="record-fixture: folder to write")
    parser.add_argument(
        "--counties", default="", help="record-fixture: county codes, comma-separated"
    )
    args = parser.parse_args(argv)
    if args.step == "record-fixture":
        for path in record_fixture(args.raw, args.out, args.counties.split(",")):
            print(f"employers fixture: {path} ({path.stat().st_size:,} bytes)")
        return 0
    for path in fetch(args.raw, refresh=args.refresh):
        print(f"employers fetch: {path} ({path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
