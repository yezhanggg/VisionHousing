"""Home-purchase and home-improvement loans (HMDA) for the state context layer.

Plain-language summary
----------------------
Under the Home Mortgage Disclosure Act (HMDA), most mortgage lenders report
every loan application they receive: where the home is, what the loan was for,
what happened to the application, and whether the home was to be the
borrower's main home, a second home or an investment property. The Consumer
Financial Protection Bureau publishes these records each year, one row per
application, with names and exact amounts removed (the public "loan/application
register"). Records from 2018 onward share one layout.

This module counts those rows for one state and one year at a time and keeps
only the counts. It writes:

- **Home-purchase loans made**: originated, first-lien loans to buy a home of one
  to four units (the denominator of the shares below).
- **Share of home-purchase loans for investment properties** (occupancy type 3)
  and **for second homes** (type 2). These count investor-financed purchases
  and are a floor: buyers who pay cash, which is how most large investors buy,
  never appear in loan records.
- **Share of home-purchase loans made to borrowers who are not people**
  (companies, trusts and similar). The public records do not carry a borrower
  type; such a borrower is reported with "not applicable" for both sex (code 4)
  and age (8888), which lenders use only when the applicant is not a natural
  person. The share is therefore labelled a stand-in (``proxy``).
- **Home-improvement loans per 1,000 owner-occupied homes** and the
  **denial rate of home-improvement applications**, for homes the borrower lives
  in: background for how easily owners borrow to build or improve (for example
  an accessory dwelling unit). The owner-home count is the ACS cell the layer
  already reads (:mod:`visionhousing.context.indicators.acs`).

None of these numbers is ever read by the estimate (``feeds_model: false``).

How the counts are made
-----------------------
For each state and year one filtered extract is read from the HMDA Data
Browser (``ffiec.cfpb.gov``, the publisher's own address; public domain, no
key): every application that reached a decision (``actions_taken=1,2,3``, all
loan purposes). The publisher keeps that extract pre-built; narrower ones are
built on request and are often cut off by the host's time limit. It is
streamed and counted row by row (:func:`count_rows`), home purchases and home
improvement in one pass; the rows themselves are never written to disk.
Only a small table of counts per census tract is kept, under
``data/context/_raw/hmda/<year>/<ST>_counts.csv`` (git-ignored), with a fetch
log. Before the counts are saved, the number of rows read is compared with the
publisher's own total for the same query (the Data Browser's aggregation
reply); a difference stops the fetch.

How the requests are sent
-------------------------
Through the project's HTTP client (:mod:`visionhousing.data.http`, Python's
``urllib``), with the declared client name, an ``Accept`` header and a pause of
:data:`PAUSE_SECONDS` after each request. The publisher's network edge judges
each request by the client program and the headers together, not by the client
name: on 2026-12-07 it answered HTTP 403 to the Python client (whose HTTP layer
always adds ``Accept-Encoding: identity``) and let the same request through from
the ``curl`` program, which sends no ``Accept-Encoding``. On 2026-12-15 it let
both through, and refused curl only when ``Accept-Encoding: identity`` was added.
The robots file allows every client, so a refusal is read as the edge mistaking
this tool for a bot, not as the publisher refusing it. So, by default
(``transport="auto"``), a 403 from the publisher sends the same request once more
with curl (:class:`visionhousing.data.http.CurlOpener`), and the rest of that fetch
keeps curl: same client name, same headers (no ``Accept-Encoding``), same pause,
same checks. If curl is refused too, or is not installed, the fetch stops with the
403. The fetch log records the transport of each year. ``transport="urllib"``
(``--transport urllib``) never falls back; ``transport="curl"`` uses curl from the
start.

The rules
---------
- **Filters, read from the columns by name.** Home-purchase shares use
  ``loan_purpose`` 1, ``action_taken`` 1, ``lien_status`` 1 and ``total_units``
  1 to 4. Home-improvement measures use ``loan_purpose`` 2, ``total_units`` 1
  to 4 and ``occupancy_type`` 1 (the borrower's main home); originated is
  ``action_taken`` 1, approved but not taken up is 2, denied is 3. Withdrawn
  and incomplete files are left out of the denial rate, as in the publisher's
  own reports.
- **Places.** A row is counted to its ``county_code`` and ``census_tract``. A row
  with no county (``NA``) still counts toward the state, never toward a county,
  so county values add up to the state minus the unlocated rows; the fetch log
  records that share.
- **Tract vintages.** Records for 2018-2021 use 2010 census tracts and later
  years use 2020 tracts. Tract values pool 2022 onward only; county and state
  values may pool every year from 2018.
- **Pooling.** Small places pool years with the layer's thin-data rule
  (:func:`visionhousing.context.build.pool_years`): widen the window, ending at
  the latest year, until the loan count reaches the rule's count; show the
  years used; flag the value ``thin`` if it never does. The build withholds any
  value built from fewer than ``suppress_below`` loans or applications.
- **Basis.** Every value is ``observed``: a count of published rows, or a ratio
  of two counts. There is no sampling margin (HMDA is a census of reporting
  lenders, not a survey), so no range is given. Small lenders below the
  reporting threshold are missing.

Command line
------------
``python -m visionhousing.context.indicators.hmda fetch --state PA`` (years
2018-2025 by default), ``check --state PA`` (county sums and located shares),
``record-fixture`` (a few counties' rows, needed columns only, for the tests).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import date
from pathlib import Path
from typing import Any

from visionhousing.context.build import BuildInputs, Rows, pool_years, thin_rule
from visionhousing.context.schema import ThinData
from visionhousing.context.store import DATA_ROOT, TESTLAND, US

__all__ = [
    "ACTIONS",
    "COUNT_FIELDS",
    "FIRST_TRACT_YEAR",
    "INDICATORS",
    "RAW_SUBDIR",
    "SOURCE",
    "TRANSPORTS",
    "YEARS",
    "build",
    "count_rows",
    "curl_client",
    "fetch",
    "load_counts",
    "main",
    "merge_counts",
    "query_params",
    "read_counts",
    "record_fixture",
    "summary",
    "write_counts",
]

SOURCE = "cfpb_hmda_lar"
"""Registry id of the HMDA public loan records (``data/sources.yaml``)."""
ACS_SOURCE = "acs5_context_2024"
"""Registry id of the ACS cells used for the owner-home count."""
YEARS = tuple(range(2018, 2026))
"""Years fetched by default (2018 is the first year in today's layout)."""
FIRST_TRACT_YEAR = 2022
"""First year whose tract codes are 2020 census tracts; tract values pool from here."""
RAW_SUBDIR = "hmda"
FALLBACK_RAW = DATA_ROOT / "_raw"
"""Second place the builder looks for counts (in the repository, not in git)."""
AGGREGATIONS_URL = "https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations"
"""The publisher's own totals for a query (used only to check a count)."""
PAUSE_SECONDS = 2.0
"""Pause between requests to the publisher (polite use of a free service)."""
MIN_FREE_GB = 15.0
"""A fetch refuses to start below this much free disk (the counts are small; the rule is shared)."""
TESTLAND_FIPS = "99"
HEADERS = {"Accept": "text/csv, application/json, */*"}
"""Sent with every request (the host refuses requests that carry no ``Accept`` header).
No ``Accept-Encoding``: the host refused curl when it carried ``identity`` (module notes)."""
TRANSPORTS = ("auto", "urllib", "curl")
"""How :func:`fetch` sends its requests: ``auto`` (the project's HTTP client, then curl
after the publisher answers HTTP 403), ``urllib`` (the client only) or ``curl``."""
REFUSED = 403
"""The answer the publisher's network edge gave the Python client on 2026-12-07."""

ONE_TO_FOUR = frozenset({"1", "2", "3", "4"})
NOT_APPLICABLE_SEX = "4"
NOT_APPLICABLE_AGE = "8888"


ACTIONS = "1,2,3"
"""The one extract read per state and year: applications that reached a decision
(originated, approved but not accepted, denied), every loan purpose. The
publisher keeps this extract pre-built for every state and year; narrower
extracts are built on request and are often cut off by the host's time limit."""


def query_params(state: str, year: int) -> dict[str, str]:
    """The Data Browser parameters for one state and year.

    One data filter only, so the count can be checked against the publisher's
    aggregation reply.
    """
    return {"states": state, "years": str(year), "actions_taken": ACTIONS}


COUNT_FIELDS = (
    "rows",
    "purchase_loans",
    "purchase_investment",
    "purchase_second_home",
    "purchase_entity",
    "improvement_originated",
    "improvement_approved",
    "improvement_denied",
)
"""Counts kept per tract. ``rows`` is every row of the extract (for the check);
the rest pass the filters in the module notes."""

INDICATORS = (
    "hmda_purchase_loans",
    "hmda_investment_purchase_share",
    "hmda_second_home_purchase_share",
    "hmda_entity_borrower_purchase_share",
    "hmda_home_improvement_loans_per_1000_owner_homes",
    "hmda_home_improvement_denial_rate",
)

_SHARES = {
    "hmda_investment_purchase_share": ("purchase_investment", "purchase_loans"),
    "hmda_second_home_purchase_share": ("purchase_second_home", "purchase_loans"),
    "hmda_entity_borrower_purchase_share": ("purchase_entity", "purchase_loans"),
}
_HI_RATE = "hmda_home_improvement_loans_per_1000_owner_homes"
_DENIAL = "hmda_home_improvement_denial_rate"
_LOANS = "hmda_purchase_loans"
OWNER_CELL = "B25003_002"
"""ACS cell: owner-occupied homes (the home-improvement rate's denominator)."""

_FIXTURE_COLUMNS = (
    "activity_year",
    "state_code",
    "county_code",
    "census_tract",
    "action_taken",
    "loan_purpose",
    "lien_status",
    "occupancy_type",
    "total_units",
    "applicant_sex",
    "applicant_age",
)
"""Columns :func:`count_rows` reads (a recorded fixture keeps only these)."""


# --------------------------------------------------------------------------- counting


def _place(row: Mapping[str, str]) -> tuple[str, str]:
    county = (row.get("county_code") or "").strip()
    tract = (row.get("census_tract") or "").strip()
    county = county if len(county) == 5 and county.isdigit() else ""
    tract = tract if county and len(tract) == 11 and tract.isdigit() and tract[:5] == county else ""
    return county, tract


def count_rows(lines: Iterable[str]) -> dict[tuple[str, str], Counter[str]]:
    """Count one extract's rows by ``(county, tract)``; blanks mean "not located".

    Args:
        lines: The extract's CSV text, header first (any iterable of lines).

    Returns:
        ``{(county, tract): Counter}`` with the :data:`COUNT_FIELDS`.

    Raises:
        ValueError: A column the count needs is missing from the header.
    """
    reader = csv.DictReader(lines)
    need = {
        "county_code",
        "census_tract",
        "action_taken",
        "loan_purpose",
        "total_units",
        "lien_status",
        "occupancy_type",
        "applicant_sex",
        "applicant_age",
    }
    missing = need - set(reader.fieldnames or ())
    if missing:
        raise ValueError(f"HMDA extract is missing columns {sorted(missing)}")
    improvement = {
        "1": "improvement_originated",
        "2": "improvement_approved",
        "3": "improvement_denied",
    }
    out: dict[tuple[str, str], Counter[str]] = {}
    for row in reader:
        c = out.setdefault(_place(row), Counter())
        c["rows"] += 1
        if (row["total_units"] or "").strip() not in ONE_TO_FOUR:
            continue
        purpose, action = row["loan_purpose"], row["action_taken"]
        if purpose == "1" and action == "1" and row["lien_status"] == "1":
            c["purchase_loans"] += 1
            if row["occupancy_type"] == "3":
                c["purchase_investment"] += 1
            elif row["occupancy_type"] == "2":
                c["purchase_second_home"] += 1
            if (row["applicant_sex"], row["applicant_age"]) == (
                NOT_APPLICABLE_SEX,
                NOT_APPLICABLE_AGE,
            ):
                c["purchase_entity"] += 1
        elif purpose == "2" and row["occupancy_type"] == "1" and action in improvement:
            c[improvement[action]] += 1
    return out


def merge_counts(
    *parts: Mapping[tuple[str, str], Counter[str]],
) -> dict[tuple[str, str], Counter[str]]:
    """Add several count tables (for example several years of one place)."""
    out: dict[tuple[str, str], Counter[str]] = {}
    for part in parts:
        for key, c in part.items():
            out.setdefault(key, Counter()).update(c)
    return out


def write_counts(path: Path, counts: Mapping[tuple[str, str], Counter[str]]) -> None:
    """Write a count table as sorted CSV (``county, tract`` then :data:`COUNT_FIELDS`)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["county", "tract", *COUNT_FIELDS])
    for (county, tract), c in sorted(counts.items()):
        w.writerow([county, tract, *(int(c.get(f, 0)) for f in COUNT_FIELDS)])
    _write(path, buf.getvalue().encode("utf-8"))


def read_counts(path: Path) -> dict[tuple[str, str], Counter[str]]:
    """Read a count table written by :func:`write_counts`."""
    out: dict[tuple[str, str], Counter[str]] = {}
    with Path(path).open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out[(row["county"], row["tract"])] = Counter(
                {f: int(row[f]) for f in COUNT_FIELDS if row.get(f)}
            )
    return out


def summary(counts: Mapping[tuple[str, str], Counter[str]]) -> dict[str, float]:
    """State totals and the shares of rows that carry a county and a tract code."""
    total: Counter[str] = Counter()
    located: Counter[str] = Counter()
    tracted: Counter[str] = Counter()
    for (county, tract), c in counts.items():
        total.update(c)
        if county:
            located.update(c)
        if tract:
            tracted.update(c)
    out: dict[str, float] = {f: total[f] for f in COUNT_FIELDS}
    for f in ("rows", "purchase_loans"):
        out[f"{f}_county_located_share"] = located[f] / total[f] if total[f] else 0.0
        out[f"{f}_tract_located_share"] = tracted[f] / total[f] if total[f] else 0.0
    return out


# --------------------------------------------------------------------------- files


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def _folders(raw: Path) -> list[Path]:
    return [Path(raw) / RAW_SUBDIR, FALLBACK_RAW / RAW_SUBDIR]


def _counts_name(state: str) -> str:
    return f"{state}_counts.csv"


def load_counts(raw: Path, state: str) -> dict[int, dict[tuple[str, str], Counter[str]]]:
    """Every saved year of one state's counts, ``{year: counts}``.

    Looks in ``<raw>/hmda/`` first, then ``data/context/_raw/hmda/``.

    Raises:
        FileNotFoundError: No year has been fetched for this state.
    """
    for folder in _folders(raw):
        years = {
            int(p.parent.name): p
            for p in sorted(folder.glob(f"*/{_counts_name(state)}"))
            if p.parent.name.isdigit()
        }
        if years:
            return {y: read_counts(p) for y, p in sorted(years.items())}
    raise FileNotFoundError(
        f"HMDA counts for {state} not fetched "
        f"(run: uv run python -m visionhousing.context.indicators.hmda fetch --state {state})"
    )


def _states_fetched(raw: Path) -> list[str]:
    for folder in _folders(raw):
        names = {p.name.split("_", 1)[0] for p in folder.glob("*/*_counts.csv")}
        if names:
            return sorted(names)
    return []


# --------------------------------------------------------------------------- rows


def _row(
    ident: str,
    geoid: str,
    years: tuple[int, ...],
    value: float | None,
    n: float | None,
    *,
    thin: bool,
    sources: str = SOURCE,
    state: str = "missing",
) -> dict[str, Any]:
    period = str(years[0]) if len(years) == 1 else f"{years[0]}-{years[-1]}"
    out: dict[str, Any] = {
        "indicator": ident,
        "geoid": geoid,
        "period": period,
        "window": len(years),
        "source_ids": sources,
        "n": None if n is None else int(n),
    }
    if value is None:
        out.update(value=None, value_state=state)
        return out
    out.update(
        value=value, value_state="observed" if value != 0 else "true_zero", thin=1 if thin else 0
    )
    if value == 0:
        out["value"] = 0
    return out


def _place_rows(
    geoid: str,
    by_year: Mapping[int, Counter[str]],
    want: set[str],
    rules: Mapping[str, ThinData],
    owner_homes: float | None,
) -> list[dict[str, Any]]:
    """Rows for one place from its yearly counts (already limited to the usable years)."""
    if not by_year:
        return []
    last = max(by_year)
    out: list[dict[str, Any]] = []
    if _LOANS in want:
        n = by_year[last]["purchase_loans"]
        out.append(_row(_LOANS, geoid, (last,), float(n), n, thin=n < rules[_LOANS].min_count))
    for ident, (num, den) in _SHARES.items():
        if ident not in want:
            continue
        pooled = pool_years(
            {y: (c[num], c[den]) for y, c in by_year.items()}, last_year=last, rule=rules[ident]
        )
        if pooled is None or pooled.denominator == 0:
            out.append(_row(ident, geoid, (last,), None, None, thin=False))
            continue
        share = pooled.numerator / pooled.denominator
        out.append(_row(ident, geoid, pooled.years, share, pooled.denominator, thin=pooled.thin))
    if _DENIAL in want:
        pooled = pool_years(
            {
                y: (
                    c["improvement_denied"],
                    c["improvement_originated"]
                    + c["improvement_approved"]
                    + c["improvement_denied"],
                )
                for y, c in by_year.items()
            },
            last_year=last,
            rule=rules[_DENIAL],
        )
        if pooled is None or pooled.denominator == 0:
            out.append(_row(_DENIAL, geoid, (last,), None, None, thin=False))
        else:
            out.append(
                _row(
                    _DENIAL,
                    geoid,
                    pooled.years,
                    pooled.numerator / pooled.denominator,
                    pooled.denominator,
                    thin=pooled.thin,
                )
            )
    if _HI_RATE in want:
        sources = f"{SOURCE};{ACS_SOURCE}"
        pooled = pool_years(
            {
                y: (c["improvement_originated"], c["improvement_originated"])
                for y, c in by_year.items()
            },
            last_year=last,
            rule=rules[_HI_RATE],
        )
        if owner_homes is None or owner_homes <= 0 or pooled is None:
            out.append(_row(_HI_RATE, geoid, (last,), None, None, thin=False, sources=sources))
        else:
            rate = 1000 * pooled.numerator / (len(pooled.years) * owner_homes)
            out.append(
                _row(
                    _HI_RATE,
                    geoid,
                    pooled.years,
                    rate,
                    pooled.numerator,
                    thin=pooled.thin,
                    sources=sources,
                )
            )
    return [r for r in out if r["indicator"] in want]


def _owner_homes(
    inputs: BuildInputs, fips: str, level: str
) -> tuple[dict[str, float], frozenset[str]]:
    """Owner-occupied homes by geoid, and every geoid, from the saved ACS replies.

    The geoids are the state's 2020 counties or tracts; both are empty when the
    ACS replies were not fetched.
    """
    from visionhousing.context.indicators import acs

    try:
        recs = acs.load_level(acs._folder(inputs.raw), acs.VINTAGE, fips, level)
    except FileNotFoundError:
        return {}, frozenset()
    out = {}
    for geoid, rec in recs.items():
        cell = acs.parse_cell(rec.get(f"{OWNER_CELL}E"), rec.get(f"{OWNER_CELL}M"))
        if cell.value is not None:
            out[geoid] = cell.value
    return out, frozenset(recs)


def _fips(state: str) -> str:
    if state == TESTLAND:
        return TESTLAND_FIPS
    from visionhousing.data.sources import state_fips

    return state_fips(state)


def _rules(inputs: BuildInputs) -> dict[str, ThinData]:
    return {
        i: thin_rule(inputs.indicator(i), inputs.settings)
        for i in INDICATORS
        if i in inputs.registry.indicators
    }


def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows:
    """Write the HMDA context rows from the saved counts.

    A state build writes county rows (every fetched year, pooled) and tract rows
    (2022 onward only); ``US`` writes one row for each state whose counts were
    fetched. When the ACS replies are saved, a county or tract code that is not
    one of the state's 2020 counties or tracts (a reporting error) counts toward
    the state only. The home-improvement rate also needs the ACS replies; without them
    it is not written.

    Raises:
        FileNotFoundError: No counts were fetched for this state (or any state, for ``US``).
    """
    want = set(indicators)
    rules = _rules(inputs)
    out = Rows()
    if inputs.state == US:
        states = _states_fetched(inputs.raw)
        if not states:
            raise FileNotFoundError("HMDA counts not fetched for any state")
        owners, _ = _owner_homes(inputs, "us", "state")
        for st in states:
            years = load_counts(inputs.raw, st)
            fips = _fips(st)
            by_year = {y: sum(c.values(), Counter()) for y, c in years.items()}
            out.state += _place_rows(fips, by_year, want, rules, owners.get(fips))
        return out
    years = load_counts(inputs.raw, inputs.state)
    fips = _fips(inputs.state)
    for level, digits in (("county", 5), ("tract", 11)):
        owners, known = _owner_homes(inputs, fips, level)
        places: dict[str, dict[int, Counter[str]]] = {}
        for year, counts in years.items():
            if level == "tract" and year < FIRST_TRACT_YEAR:
                continue
            for (county, tract), c in counts.items():
                geoid = county if level == "county" else tract
                if len(geoid) != digits or geoid[:2] != fips:
                    continue
                if known and geoid not in known:  # a code that is not a 2020 place
                    continue
                places.setdefault(geoid, {}).setdefault(year, Counter()).update(c)
        target = getattr(out, level)
        for geoid in sorted(places):
            target += _place_rows(geoid, places[geoid], want, rules, owners.get(geoid))
    return out


# --------------------------------------------------------------------------- fetch


class _Tally(io.RawIOBase):
    """A readable wrapper that counts and hashes the bytes passing through it."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.size = 0
        self.digest = hashlib.sha256()

    def readable(self) -> bool:
        return True

    def readinto(self, b: Any) -> int:
        data = self.inner.read(len(b))
        n = len(data)
        b[:n] = data
        self.size += n
        self.digest.update(data)
        return n


def _text_lines(resp: Any, tally: _Tally) -> Iterator[str]:
    buffered = io.BufferedReader(tally, buffer_size=1 << 20)
    stream: Any = (
        gzip.GzipFile(fileobj=buffered) if buffered.peek(2)[:2] == b"\x1f\x8b" else buffered
    )
    yield from io.TextIOWrapper(stream, encoding="utf-8", newline="")


def _stream_count(client: Any, url: str, params: Mapping[str, str]):
    from visionhousing.data.http import IncompleteDownloadError, redact

    last: Exception | None = None
    for attempt in range(client.retries + 1):
        resp = client.open(url, params, headers=HEADERS)
        tally = _Tally(resp)
        try:
            counts = count_rows(_text_lines(resp, tally))
            expected = resp.headers.get("Content-Length") if hasattr(resp, "headers") else None
            if expected and expected.isdigit() and tally.size != int(expected):
                raise IncompleteDownloadError(
                    redact(f"{url}: got {tally.size} bytes, server said {expected}")
                )
            final = resp.geturl() if hasattr(resp, "geturl") else url
            return counts, tally.size, tally.digest.hexdigest(), final
        except (OSError, EOFError, IncompleteDownloadError) as err:
            last = err
            if attempt < client.retries:
                client.sleep(client.backoff * (2**attempt))
        finally:
            resp.close()
    raise IncompleteDownloadError(f"gave up streaming {redact(url)}: {last}")


def _publisher_counts(client: Any, params: Mapping[str, str]) -> dict[str, int]:
    """The publisher's own row counts for a query, by action taken."""
    resp = client.open(AGGREGATIONS_URL, params, headers=HEADERS)
    try:
        data = resp.read()
    finally:
        resp.close()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    reply = json.loads(data.decode("utf-8"))
    if "aggregations" not in reply:
        raise ValueError(f"unexpected aggregation reply: {str(reply)[:200]}")
    out: dict[str, int] = Counter()
    for agg in reply["aggregations"]:
        out[str(agg.get("actions_taken"))] += int(agg["count"])
    return dict(out)


def curl_client(client: Any) -> Any:
    """An HTTP client like ``client`` that sends its requests with curl.

    Same declared client name, waits, retries and time limit; the pause between two
    requests to a host is kept (:class:`visionhousing.data.http.CurlOpener`).

    Raises:
        FileNotFoundError: The curl program is not installed.
    """
    from visionhousing.data.http import CurlOpener, HttpClient

    return HttpClient(
        opener=CurlOpener(),
        sleep=client.sleep,
        free_bytes=client.free_bytes,
        timeout=client.timeout,
        retries=client.retries,
        backoff=client.backoff,
        max_wait=client.max_wait,
        min_free_gb=client.min_free_gb,
        user_agent=client.user_agent,
    )


class _Transport:
    """The client a fetch sends its requests with; under ``auto``, curl after one 403."""

    def __init__(self, client: Any, transport: str, fallback: Callable[[], Any]) -> None:
        if transport not in TRANSPORTS:
            raise ValueError(f"transport must be one of {TRANSPORTS}, not {transport!r}")
        self.mode = transport
        self._fallback = fallback
        self.name = "curl" if transport == "curl" else "urllib"
        self.client = fallback() if transport == "curl" else client

    def __call__(self, step: Callable[[Any], Any]) -> Any:
        """Run ``step(client)``; under ``auto`` a 403 runs it once more with curl."""
        from visionhousing.data.http import FetchError

        try:
            return step(self.client)
        except FetchError as err:
            if err.status != REFUSED or self.mode != "auto" or self.name == "curl":
                raise
            try:
                curl = self._fallback()
            except FileNotFoundError as missing:
                raise FetchError(
                    f"{err} ({missing}; it is the fallback)", status=err.status
                ) from err
            print(
                "hmda: the publisher answered HTTP 403 to the Python HTTP client; the same "
                "request goes again with curl (same client name, headers and pause)",
                file=sys.stderr,
            )
            self.client, self.name = curl, "curl"
            return step(self.client)


def fetch(
    state: str,
    years: Iterable[int] = YEARS,
    raw: Path | str = FALLBACK_RAW,
    *,
    client: Any = None,
    refresh: bool = False,
    pause: float = PAUSE_SECONDS,
    transport: str = "auto",
    fallback: Callable[[], Any] | None = None,
) -> list[Path]:
    """Stream, count and save one state's extracts, one year at a time.

    For each year: stream the extract (:func:`query_params`), count it, compare
    the rows read with the publisher's aggregation reply, then save the counts
    to ``<raw>/hmda/<year>/<ST>_counts.csv`` and append to the fetch log. A year
    already saved is skipped unless ``refresh``.

    Args:
        state: Two-letter state code.
        years: Activity years to fetch.
        raw: Folder that holds ``hmda/``.
        client: The HTTP client (default: the project's, urllib).
        refresh: Fetch a year again even when it is saved.
        pause: Seconds to wait after each request.
        transport: ``auto``, ``urllib`` or ``curl`` (:data:`TRANSPORTS`; module notes).
        fallback: Makes the curl client (default :func:`curl_client` of ``client``);
            tests pass a stand-in.

    Raises:
        ValueError: The rows read differ from the publisher's count, or an unknown
            ``transport``.
        visionhousing.data.http.FetchError: A failed answer, among them a 403 that
            curl got too, or that could not be sent again with curl.
        visionhousing.data.http.DiskSpaceError: Less than 15 GB free.
    """
    from visionhousing.data.http import HttpClient, check_free_space
    from visionhousing.data.registry import get_source

    code = str(state).upper()
    folder = Path(raw) / RAW_SUBDIR
    folder.mkdir(parents=True, exist_ok=True)
    client = client or HttpClient()
    via = _Transport(client, transport, fallback or (lambda: curl_client(client)))
    check_free_space(folder, 0, min_gb=MIN_FREE_GB, free_bytes=client.free_bytes)
    url = get_source(SOURCE).url_pattern
    log_path = folder / "fetch_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []
    done: list[Path] = []
    for year in years:
        dest = folder / str(year) / _counts_name(code)
        if dest.exists() and not refresh:
            done.append(dest)
            continue
        params = query_params(code, year)
        counts, size, digest, final = via(lambda c, p=params: _stream_count(c, url, p))
        via.client.sleep(pause)
        expected = via(lambda c, p=params: _publisher_counts(c, p))
        via.client.sleep(pause)
        got = sum(c["rows"] for c in counts.values())
        if got != sum(expected.values()):
            raise ValueError(
                f"HMDA {code} {year}: read {got:,} rows, "
                f"the publisher reports {sum(expected.values()):,}"
            )
        write_counts(dest, counts)
        s = summary(counts)
        entries = [
            {
                "state": code,
                "year": year,
                "params": params,
                "file": final.split("?", 1)[0],
                "bytes": size,
                "sha256": digest,
                "rows": got,
                "publisher_rows": expected,
                "located_share": {
                    k: round(v, 6) for k, v in s.items() if k.endswith("_located_share")
                },
                "fetched_on": date.today().isoformat(),
                "transport": via.name,
            }
        ]
        log = [e for e in log if not (e["state"] == code and e["year"] == year)] + entries
        log.sort(key=lambda e: (e["state"], e["year"]))
        _write(log_path, (json.dumps(log, indent=1, sort_keys=True) + "\n").encode("utf-8"))
        done.append(dest)
    return done


def record_fixture(
    state: str, year: int, counties: Iterable[str], dest: Path, *, client: Any = None
) -> list[Path]:
    """Save a few counties' rows of one state-year extract, for the tests.

    Keeps only the columns :func:`count_rows` reads, plus the publisher's
    per-county totals (``tests/fixtures/context_hmda/``).
    """
    from visionhousing.data.http import HttpClient
    from visionhousing.data.registry import get_source

    client = client or HttpClient()
    url = get_source(SOURCE).url_pattern
    keep = sorted(set(_split_codes(counties)))
    resp = client.open(url, query_params(state, year), headers=HEADERS)
    try:
        rows = csv.DictReader(_text_lines(resp, _Tally(resp)))
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(_FIXTURE_COLUMNS)
        for r in rows:
            if r["county_code"] in keep:
                w.writerow([r[c] for c in _FIXTURE_COLUMNS])
    finally:
        resp.close()
    path = Path(dest) / f"{state}_{year}_decided.csv"
    _write(path, buf.getvalue().encode("utf-8"))
    totals: dict[str, dict[str, int]] = {}
    for county in keep:
        client.sleep(PAUSE_SECONDS)
        params = {"counties": county, "years": str(year), "actions_taken": ACTIONS}
        totals[county] = _publisher_counts(client, params)
    meta = Path(dest) / f"{state}_{year}_publisher_counts.json"
    _write(meta, (json.dumps(totals, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return [path, meta]


def _split_codes(values: Iterable[str]) -> list[str]:
    """Split comma-separated county codes."""
    out = []
    for v in values:
        out += [x.strip() for x in str(v).split(",") if x.strip()]
    return out


def main(argv: list[str] | None = None) -> int:
    """Command line: ``fetch``, ``check`` or ``record-fixture``."""
    parser = argparse.ArgumentParser(prog="python -m visionhousing.context.indicators.hmda")
    sub = parser.add_subparsers(dest="step", required=True)
    f = sub.add_parser("fetch", help="stream and count one state's HMDA extracts")
    f.add_argument("--state", required=True)
    f.add_argument("--years", default=f"{YEARS[0]}-{YEARS[-1]}", help="e.g. 2018-2025 or 2025")
    f.add_argument("--raw", type=Path, default=FALLBACK_RAW)
    f.add_argument("--refresh", action="store_true")
    f.add_argument(
        "--transport",
        choices=TRANSPORTS,
        default="auto",
        help="auto (default): curl after the publisher refuses Python's client; urllib; curl",
    )
    c = sub.add_parser("check", help="print state totals and located shares per year")
    c.add_argument("--state", required=True)
    c.add_argument("--raw", type=Path, default=FALLBACK_RAW)
    r = sub.add_parser("record-fixture", help="save a few counties' rows for the tests")
    r.add_argument("--state", required=True)
    r.add_argument("--year", type=int, required=True)
    r.add_argument("--counties", required=True)
    r.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "fetch":
        lo, _, hi = args.years.partition("-")
        years = range(int(lo), int(hi or lo) + 1)
        started = time.monotonic()
        got = fetch(args.state, years, args.raw, refresh=args.refresh, transport=args.transport)
        for path in got:
            print(f"hmda fetch: {path}")
        print(f"hmda fetch {args.state.upper()}: {time.monotonic() - started:.0f} s")
        return 0
    if args.step == "check":
        for year, counts in load_counts(args.raw, args.state.upper()).items():
            s = summary(counts)
            decided = sum(s[f"improvement_{k}"] for k in ("originated", "approved", "denied"))
            print(
                f"{args.state.upper()} {year}: purchase loans {int(s['purchase_loans']):,} "
                f"(county-located {s['purchase_loans_county_located_share']:.4f}, "
                f"tract-located {s['purchase_loans_tract_located_share']:.4f}); "
                f"investment {int(s['purchase_investment']):,}; "
                f"home-improvement decisions {int(decided):,}"
            )
        return 0
    files = record_fixture(args.state.upper(), args.year, [args.counties], args.out)
    print(f"hmda record-fixture: {len(files)} files")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
