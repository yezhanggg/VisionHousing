"""State population estimates for places: the city sizes two states' housing laws name.

Plain-language summary
----------------------
Some state housing laws measure a city's size with the state's own yearly
population estimate, not the 2020 Census. North Carolina lets a city use the
estimate certified by the State Demographer (G.S. 160D-202(a)); Washington's
middle-housing and parking statutes name the Office of Financial Management
(OFM) estimates (RCW 36.70A.635(1), RCW 35.21.994(6)(a)). The benchmark sizes
cities on these estimates in the two states. The named variants
``nc_adu_census_2020_population``, ``wa_missing_middle_census_2020_population``
and ``wa_parking_census_2020_population`` use the 2020 Census count instead.

This module reads the two saved files and writes one small pack table,
``places_state_estimate`` (one row per incorporated place and per county, the
estimate that names it, its date and population). Places are matched to the
pack's 2020 Census places (``places_2020``) by name inside the state, after
removing the word "city", "town" or "village" and the "(part)" marks; a city
split over several counties is summed over its parts. Counties are matched by
name to the pack's ``counties`` table. A name that matches nothing is listed in
the table with an empty place code, so it is visible and never guessed.

North Carolina's publisher disallows scripted downloads in its robots file, so its
file is saved by hand. Washington's publisher allows them, so the build downloads
OFM's file once when no copy is cached (:func:`fetch_copy`). Every copy is checked
against its sha256 before it is read (``EXPECTED_SHA256``): a new edition stops the
step until it is registered. The copies are kept in the download cache
(:data:`SAVED_FILES`), and the full build's
add-on step "state estimates" (:func:`add_state_estimates`) writes the table and
rewrites the pack's data dictionary and manifest, like every other add-on step. The
benchmark's city-size tests in North Carolina and Washington read this table; a pack
without it falls back to the 2020 Census and the run notes say so.

Reading the Excel file needs no extra library: an ``.xlsx`` file is a zip of XML
sheets, and :func:`xlsx_rows` reads its cells with the standard library.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

import pandas as pd

from visionhousing.data import manifest as mf

__all__ = [
    "COLUMNS",
    "COUNTS",
    "EXPECTED_SHA256",
    "PACK_TABLE",
    "SAVED_FILES",
    "TABLE",
    "add_state_estimates",
    "build_table",
    "column_sources",
    "describe",
    "fetch_copy",
    "match_places",
    "parse_nc_certified",
    "parse_wa_ofm",
    "xlsx_rows",
]

TABLE = "places_state_estimate"
"""Pack table name (``data/packs/<ST>/places_state_estimate.csv.gz``)."""

COLUMNS = (
    "geography", "geoid", "name", "count_id", "estimate_date", "population", "parts",
    "population_2020_file", "source_id", "file_sha256",
)  # fmt: skip
"""Columns of the table. ``geography`` is ``place`` or ``county``; ``geoid`` the 5-digit
Census place code (empty when the name matched no 2020 place) or the county code;
``population_2020_file`` the publisher's own 2020 column, for checks."""

COUNTS = {
    "nc_osbm_certified_2025": {
        "state": "NC",
        "source_id": "nc_osbm_certified_estimates",
        "estimate_date": "2025-07-01",
    },
    "wa_ofm_april1_2026": {
        "state": "WA",
        "source_id": "wa_ofm_april1_population",
        "estimate_date": "2026-04-01",
        "fetch": True,
    },
}
"""Each estimate the table can hold: its state, registry source id and date; ``fetch``:
the publisher's robots file allows a scripted download (ofm.wa.gov, read 2026-12-15),
so a build without a cached copy downloads it from the registry address."""

MATCH_SOURCES = {
    "place": ["census_baf_2020_place", "census_place_codes_2020"],
    "county": ["cb_2020_county"],
}
"""Sources of the codes the names are matched to: the pack's ``places_2020`` (place
codes) and ``counties`` (county codes)."""

PACK_TABLE: dict[str, dict[str, object]] = {
    TABLE: {
        "key": ["count_id", "geography", "name"],
        "sources": [
            *(spec["source_id"] for spec in COUNTS.values()),
            *MATCH_SOURCES["place"],
            *MATCH_SOURCES["county"],
        ],
        "description": (
            "The state's own population estimate of each incorporated place (and, for "
            "Washington, each county), matched to the 2020 Census place and county codes. "
            "The city sizes of the North Carolina and Washington state laws in the benchmark "
            "(the count each statute names); the 2020 Census variants do not read it."
        ),
        "tier": "2",
    },
}
"""The table's entry in the pack's table list (``visionhousing.data.pack.TABLES``). The
data dictionary lists only the sources of the estimates a pack holds (see
:func:`table_sources`)."""

_DESCRIBE: dict[str, tuple[str, str]] = {
    "geography": ("category", "place (an incorporated city, town or village) or county"),
    "geoid": (
        "code",
        "Place rows: 2020 Census place code (5 digits, within the state), matched by name "
        "inside the state; empty when the name matched no 2020 place or more than one. "
        "County rows: county code (2-digit state code + 3-digit county code)",
    ),
    "name": ("text", 'Place or county name as the publisher writes it, "(part)" marks removed'),
    "count_id": (
        "category",
        "Which estimate the row comes from: nc_osbm_certified_2025 (North Carolina) or "
        "wa_ofm_april1_2026 (Washington)",
    ),
    "estimate_date": ("date", "Date the estimate refers to (2025-07-01 NC; 2026-04-01 WA)"),
    "population": (
        "persons",
        "The state's population estimate; a place split over counties is the sum of its parts",
    ),
    "parts": ("count", "Rows of the publisher's file summed into this row (county parts)"),
    "population_2020_file": (
        "persons",
        "The publisher's own 2020 Census-base column, summed the same way; kept for checks",
    ),
    "source_id": ("source id", "Registry id of the estimate's source (data/sources.yaml)"),
    "file_sha256": ("code", "sha256 of the hand-saved file the row was read from"),
}


def describe(table: str, name: str) -> tuple[str, str]:
    """Unit and plain description of a column of the table (for the data dictionary)."""
    if table == TABLE and name in _DESCRIBE:
        return _DESCRIBE[name]
    raise ValueError(f"no data-dictionary entry for {table}.{name}")


def table_sources(table: pd.DataFrame) -> list[str]:
    """The source ids of the rows a pack's table holds, then the code-matching sources."""
    srcs = sorted(set(table["source_id"].astype(str))) if "source_id" in table else []
    geos = set(table["geography"].astype(str)) if "geography" in table else set()
    for geo in ("place", "county"):
        if geo in geos:
            srcs += MATCH_SOURCES[geo]
    return srcs


def column_sources(name: str, table: pd.DataFrame) -> list[str]:
    """The source ids behind one column of a pack's table (a state never lists another's)."""
    if name == "geoid":
        return table_sources(table)
    return sorted(set(table["source_id"].astype(str))) if "source_id" in table else []


EXPECTED_SHA256 = {
    "nc_osbm_certified_2025": "1ff3d1a3569b3ef7a2d8cf133347a4884ac628f5389f32931cccb5fff1a4f7bc",
    "wa_ofm_april1_2026": "563516d2b02c11c30a94d0738755a90db49994c0c086e769053f8a566dcb3524",
}
"""sha256 of the hand-saved file each estimate is read from."""

SAVED_FILES = {
    "nc_osbm_certified_2025": "local/state_estimates/2025-certified-population-estimates.csv",
    "wa_ofm_april1_2026": "local/state_estimates/ofm_april1_population_final.xlsx",
}
"""Where the full build looks for each hand-saved file, under the download cache
(``data/raw``). Each copy sits next to its ``<file>.source.json`` note (route
``hand_saved``, the page it was saved from, the date and the estimate's edition)."""

_KIND_WORDS = re.compile(r"\s+(city|town|village)$", re.IGNORECASE)
_LOWER_KIND = re.compile(r"\s+(city|town|village)$")
_ALIAS = re.compile(r"\s*\([^)]*\)\s*$")
_PART = re.compile(r"\s*\((pt\.?|part)\)\s*$", re.IGNORECASE)


def _norm(name: str, *, census: bool = False) -> str:
    """A place name for matching: no part mark, one space, lower case.

    ``census``: a 2020 Census place name, which always ends with its kind ("Wilson
    city", "Elizabeth City city"); only that last word is dropped. The publishers'
    names carry no kind word (or a lower-case one, "Waynesville town"), so a name like
    "Elizabeth City" is kept whole.
    """
    text = _PART.sub("", str(name)).strip()
    if census:
        text = _KIND_WORDS.sub("", text)
        text = _ALIAS.sub("", text)  # "Krupp (Marlin)": the other name in brackets
    else:
        text = _LOWER_KIND.sub("", text)  # "Waynesville town"; "Elizabeth City" is kept
    text = text.replace("\u2019", "'").replace(".", "")
    return " ".join(text.split()).lower()


def sha256(path: Path | str) -> str:
    """sha256 of a file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- North Carolina


def parse_nc_certified(path: Path | str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The NC certified municipal estimates, parts summed: ``(places, counties)``.

    The file (semicolon-separated, one row per municipality part, county and estimate
    type) has ``Estimate Type`` = ``Census Base`` (2020-04-01) or ``Certified Estimate``
    (2025-07-01). Places: municipalities, summed over their county parts. Counties are
    not in the file's municipal rows, so the county table is empty for North Carolina.
    """
    text = Path(path).read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    keep = [r for r in rows if r["Area Type"].strip() == "Municipality"]
    out: dict[str, dict[str, float | int | str]] = {}
    for r in keep:
        key = _norm(r["Municipality"])
        rec = out.setdefault(
            key,
            {"name": _PART.sub("", r["Municipality"]).strip(), "base": 0.0, "est": 0.0,
             "parts": 0},
        )  # fmt: skip
        value = float(r["Value"])
        if r["Estimate Type"].strip() == "Census Base":
            rec["base"] = float(rec["base"]) + value
            rec["parts"] = int(rec["parts"]) + 1
        elif r["Estimate Type"].strip() == "Certified Estimate":
            rec["est"] = float(rec["est"]) + value
    places = pd.DataFrame(
        [
            {"key": k, "name": v["name"], "population": round(float(v["est"])),
             "population_2020_file": round(float(v["base"])), "parts": int(v["parts"])}
            for k, v in out.items()
        ]
    )  # fmt: skip
    return places, pd.DataFrame(columns=["name", "population", "population_2020_file"])


# ---------------------------------------------------------------- Washington

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):  # type: ignore[union-attr]
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_rows(path: Path | str, sheet: str) -> list[list[str]]:
    """Every row of one sheet of an ``.xlsx`` file, as text (standard library only)."""
    z = zipfile.ZipFile(path)
    shared: list[str] = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))  # noqa: S314 (hash-checked saved file)
        shared = [
            "".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t"))
            for si in root.findall("m:si", _NS)
        ]
    wb = ET.fromstring(z.read("xl/workbook.xml"))  # noqa: S314 (hash-checked saved file)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))  # noqa: S314 (hash-checked saved file)
    sheets = wb.find("m:sheets", _NS)
    ids = {s.get("name"): s.get(_REL) for s in (sheets if sheets is not None else [])}
    if sheet not in ids:
        raise KeyError(f"{path}: no sheet {sheet!r}")
    target = {r.get("Id"): r.get("Target") for r in rels}[ids[sheet]] or ""
    target = target.lstrip("/")
    member = target if target.startswith("xl/") else f"xl/{target}"
    root = ET.fromstring(z.read(member))  # noqa: S314 (hash-checked saved file)
    out: list[list[str]] = []
    for row in root.iter(f"{{{_NS['m']}}}row"):
        vals: dict[int, str] = {}
        for c in row.findall("m:c", _NS):
            v, kind = c.find("m:v", _NS), c.get("t")
            if kind == "inlineStr":
                vals[_col(c.get("r", "A"))] = "".join(
                    t.text or "" for t in c.iter(f"{{{_NS['m']}}}t")
                )
            elif v is not None and v.text is not None:
                vals[_col(c.get("r", "A"))] = shared[int(v.text)] if kind == "s" else v.text
        out.append([vals.get(i, "") for i in range(max(vals) + 1)] if vals else [])
    return out


def parse_wa_ofm(path: Path | str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """OFM April 1 estimates: ``(places, counties)``, the latest year column.

    Sheet ``Population``; the header row starts with ``Line``. ``Filter`` = 4 rows are
    cities and towns (``(part)`` rows summed by name), ``Filter`` = 1 rows are counties.
    """
    rows = xlsx_rows(path, "Population")
    head_at = next(i for i, r in enumerate(rows) if r and r[0].strip() == "Line")
    head = [h.strip() for h in rows[head_at]]
    latest = max(
        (i for i, h in enumerate(head) if re.match(r"^20\d\d Population Estimate", h)),
        key=lambda i: head[i][:4],
    )
    census = next(i for i, h in enumerate(head) if h.startswith("2020 Population Census"))
    fi, ji = head.index("Filter"), head.index("Jurisdiction")
    places: dict[str, dict[str, float | int | str]] = {}
    counties: list[dict[str, object]] = []
    for r in rows[head_at + 1 :]:
        if len(r) <= latest or not r[fi].strip():
            continue
        name = r[ji].strip()
        if r[fi].strip() == "4":
            rec = places.setdefault(
                _norm(name),
                {"name": _PART.sub("", name).strip(), "est": 0.0, "base": 0.0, "parts": 0},
            )
            rec["est"] = float(rec["est"]) + float(r[latest])
            rec["base"] = float(rec["base"]) + float(r[census])
            rec["parts"] = int(rec["parts"]) + 1
        elif r[fi].strip() == "1":
            counties.append(
                {"name": name, "population": round(float(r[latest])),
                 "population_2020_file": round(float(r[census]))}
            )  # fmt: skip
    pl = pd.DataFrame(
        [
            {"key": k, "name": v["name"], "population": round(float(v["est"])),
             "population_2020_file": round(float(v["base"])), "parts": int(v["parts"])}
            for k, v in places.items()
        ]
    )  # fmt: skip
    return pl, pd.DataFrame(counties)


# ---------------------------------------------------------------- the pack table


def match_places(parsed: pd.DataFrame, places_2020: pd.DataFrame) -> pd.DataFrame:
    """Add the 2020 Census place code (``geoid``) to each parsed place, matched by name.

    Only incorporated places of the pack are candidates. A name with no match, or with
    two, keeps an empty ``geoid`` (never guessed).
    """
    pl = places_2020.loc[places_2020["place_type"].astype(str) == "incorporated"].copy()
    pl["key"] = pl["name"].map(lambda n: _norm(n, census=True))
    counts = pl["key"].value_counts()
    unique = pl.loc[pl["key"].map(counts) == 1].set_index("key")["place"].astype(str)
    out = parsed.copy()
    out["geoid"] = out["key"].map(unique).fillna("").astype(str).str.zfill(5)
    out.loc[~out["key"].isin(unique.index), "geoid"] = ""
    return out


def build_table(
    count_id: str,
    path: Path | str,
    places_2020: pd.DataFrame,
    counties: pd.DataFrame,
    *,
    check_hash: bool = True,
) -> pd.DataFrame:
    """The ``places_state_estimate`` rows of one estimate (places and counties).

    Raises:
        ValueError: the file's sha256 is not the expected one (``check_hash``).
    """
    spec = COUNTS[count_id]
    digest = sha256(path)
    if check_hash and digest != EXPECTED_SHA256[count_id]:
        raise ValueError(f"{path}: sha256 {digest} is not the saved file's")
    parser = parse_nc_certified if spec["state"] == "NC" else parse_wa_ofm
    pl, cty = parser(path)
    pl = match_places(pl, places_2020)
    pl = pl.assign(geography="place")
    if not cty.empty:
        names = {
            " ".join(str(n).split()).lower(): str(g).zfill(5)
            for g, n in zip(counties["geoid"], counties["name"], strict=True)
        }
        cty = cty.assign(
            geography="county",
            geoid=cty["name"].map(lambda n: names.get(" ".join(str(n).split()).lower(), "")),
            parts=1,
        )
    table = pd.concat([pl, cty], ignore_index=True)
    table = table.assign(
        count_id=count_id,
        estimate_date=spec["estimate_date"],
        source_id=spec["source_id"],
        file_sha256=digest,
    )
    table["parts"] = table["parts"].fillna(1).astype(int)
    return table[list(COLUMNS)].sort_values(["geography", "name"]).reset_index(drop=True)


def read_table(folder: Path | str) -> pd.DataFrame | None:
    """The pack's table, or ``None`` when the pack has none."""
    for cand in (Path(folder) / f"{TABLE}.csv.gz", Path(folder) / f"{TABLE}.csv"):
        if cand.is_file():
            return pd.read_csv(cand, dtype={"geoid": str}, keep_default_na=False)
    return None


def write_table(table: pd.DataFrame, folder: Path | str) -> Path:
    """Write the table into a pack folder, replacing the rows of the same ``count_id``."""
    folder = Path(folder)
    old = read_table(folder)
    if old is not None:
        old = old.loc[~old["count_id"].isin(set(table["count_id"]))]
        table = pd.concat([old, table], ignore_index=True)
    path = folder / f"{TABLE}.csv.gz"
    buf = table.to_csv(index=False).encode("utf-8")
    with path.open("wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
        gz.write(buf)
    return path


def fetch_copy(
    count_id: str,
    cache: Path | str,
    client: object,
    *,
    manifest: Path | None = mf.MANIFEST_PATH,
) -> Path | None:
    """Download an estimate's file into the cache when its publisher allows it (Washington).

    Nothing is fetched for an estimate without ``fetch`` (North Carolina: saved by hand)
    or when a copy is already cached. The file is read once from the registry address
    through ``client`` (the project's :class:`~visionhousing.data.http.HttpClient`: one
    request, size and sha256 checked before the file takes its name) and logged in the
    download manifest.

    Returns:
        The cached copy's path, or ``None`` when the estimate is not fetched by script.

    Raises:
        visionhousing.data.http.FetchError: the download failed or the file is not the
            registered edition (its sha256 differs).
    """
    from visionhousing.data.registry import get_source

    spec = COUNTS[count_id]
    if not spec.get("fetch"):
        return None
    dest = Path(cache) / SAVED_FILES[count_id]
    if dest.is_file():
        return dest
    src = get_source(str(spec["source_id"]))
    url = src.url()
    client.download(  # type: ignore[attr-defined]
        url, dest, expected_size=src.expected_size, sha256=EXPECTED_SHA256[count_id]
    )
    if manifest is not None:
        mf.record(mf.entry_for_file(src.id, url, dest, src.vintage, root=mf.ROOT), manifest)
    return dest


def add_state_estimates(
    folder: Path | str,
    cache: Path | str,
    *,
    manifest: Path | None = mf.MANIFEST_PATH,
    client: object | None = None,
) -> dict[str, pd.DataFrame]:
    """Add ``places_state_estimate`` to a built pack from the cached files (add-on step).

    Reads, for the pack's state, each estimate whose copy is in the download cache
    (:data:`SAVED_FILES`), checks its sha256, writes the table and rewrites the pack's
    data dictionary and manifest (the copies become input rows). With ``client``, an
    estimate whose publisher allows scripts (Washington) is first downloaded when no
    copy is cached (:func:`fetch_copy`). A state with no estimate, or with no copy,
    gets nothing.

    Args:
        folder: The pack folder (``data/packs/{STATE}``), rewritten in place.
        cache: The download cache (``data/raw``) holding the copies.
        manifest: The download log the input rows are dated from (default: the
            project's ``data/manifest.json``; ``None`` reads none).
        client: The HTTP client for a scripted download (``None``: no download).

    Returns:
        ``{TABLE: rows written}``, or ``{}`` when nothing was written.
    """
    from visionhousing.data import pack as pack_mod

    folder, cache = Path(folder), Path(cache)
    state = folder.name.upper()
    if client is not None:
        for cid, spec in sorted(COUNTS.items()):
            if spec["state"] == state:
                fetch_copy(cid, cache, client, manifest=manifest)
    found = [
        (cid, cache / SAVED_FILES[cid])
        for cid, spec in sorted(COUNTS.items())
        if spec["state"] == state and (cache / SAVED_FILES[cid]).is_file()
    ]
    if not found:
        return {}
    places = pd.read_csv(folder / "places_2020.csv.gz", dtype={"place": str})
    counties = pd.read_csv(folder / "counties.csv.gz", dtype={"geoid": str})
    tables = [build_table(cid, path, places, counties) for cid, path in found]
    table = pd.concat(tables, ignore_index=True)
    write_table(table, folder)
    inputs = [(COUNTS[cid]["source_id"], path) for cid, path in found]
    pack_mod._rewrite(folder, cache, {}, inputs, manifest=manifest)
    return {TABLE: table}


def main(argv: Sequence[str] | Iterable[str] | None = None) -> int:
    """``python -m visionhousing.data.sources.state_estimates COUNT_ID FILE PACK_FOLDER``.

    After writing the table, the pack's data dictionary and manifest are rewritten
    from every table in the folder, as every other add-on step does, so the pack
    stays consistent and later add-on steps can rebuild the dictionary.
    """
    from visionhousing.data import pack as pack_mod

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    ap.add_argument("count_id", choices=sorted(COUNTS))
    ap.add_argument("file", type=Path)
    ap.add_argument("pack", type=Path)
    ap.add_argument("--raw", type=Path, default=Path("data/raw"), help="download cache folder")
    args = ap.parse_args(list(argv) if argv is not None else None)
    places = pd.read_csv(args.pack / "places_2020.csv.gz", dtype={"place": str})
    counties = pd.read_csv(args.pack / "counties.csv.gz", dtype={"geoid": str})
    table = build_table(args.count_id, args.file, places, counties)
    path = write_table(table, args.pack)
    if (args.pack / "pack_manifest.json").is_file():
        source_id = COUNTS[args.count_id]["source_id"]
        pack_mod._rewrite(args.pack, args.raw, {}, [(source_id, args.file)])
    unmatched = table.loc[(table["geography"] == "place") & (table["geoid"] == ""), "name"]
    print(f"{path}: {len(table)} rows; places with no 2020 match: {len(unmatched)}")
    for n in unmatched:
        print(f"  unmatched: {n}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
