"""The context sidecar: where context tables live, how they are written, and the read-only loader.

Plain-language summary
----------------------
Context values are kept beside the state packs, never inside them (a pack
change would move the data fingerprint and every run id). The layout:

::

    data/context/<ST>/context_manifest.json   what was built, from which registry, sizes
    data/context/<ST>/context_county.csv.gz   one row per county value (long table)
    data/context/<ST>/context_tract.csv.gz    one row per tract value (local app only)
    data/context/<ST>/flows_county.csv.gz     flows between counties (local app only)
    data/context/US/context_state.csv.gz      one row per state value, every state
    data/context/US/context_manifest.json

``data/`` is not in git: ``visionhousing context build`` writes these files from
sources fetched by script. Testland's example lives in ``tests/fixtures/context/``
(written by ``scripts/make_context_fixture.py``) so tests run offline.

Files are written the same way every time (sorted rows, fixed number format,
gzip with no time stamp), so a rebuild from the same inputs gives the same bytes.

:func:`open_state` is the read-only loader for the Place screen and the API:
it returns a :class:`ContextSidecar` whose :meth:`~ContextSidecar.records`
gives :class:`~visionhousing.context.records.ContextRecord` objects. A state
with no folder raises :class:`ContextNotBuiltError`, whose message says how to
build it. :func:`payload` and :func:`us_payload` give the compact replies the
API and the static site share (definitions once, then values column by column).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import os
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from visionhousing.context.records import ContextRecord, make_record, ranks
from visionhousing.context.schema import (
    COLUMNS,
    FLOW_COLUMNS,
    ContextError,
    Registry,
    load_registry,
    load_settings,
)
from visionhousing.ledger.loader import ROOT
from visionhousing.paths import UnsafePathError, state_code

__all__ = [
    "DATA_ROOT",
    "FIXTURE_ROOT",
    "MANIFEST",
    "SCHEMA",
    "TABLES",
    "US",
    "ContextNotBuiltError",
    "ContextSidecar",
    "context_root",
    "encode_table",
    "fmt_number",
    "open_state",
    "open_us",
    "payload",
    "read_table",
    "state_dir",
    "us_payload",
    "write_bytes",
    "write_table",
]

SCHEMA = "visionhousing-context-v1"
DATA_ROOT = ROOT / "data" / "context"
"""Where built context lives (git-ignored)."""
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "context"
"""Testland's committed example (synthetic)."""
TESTLAND = "TL"
US = "US"
MANIFEST = "context_manifest.json"
TABLES = {
    "county": "context_county.csv.gz",
    "tract": "context_tract.csv.gz",
    "flows": "flows_county.csv.gz",
    "state": "context_state.csv.gz",
}
"""Table file by level (``state`` lives only under ``US/``; ``flows`` is county to county)."""
VALUE_COLUMNS = tuple(c for c in COLUMNS if c not in ("indicator", "level", "source_ids"))
NUMERIC = ("value", "low", "high", "moe", "coverage")
INTEGER = ("n", "window")


class ContextNotBuiltError(LookupError):
    """No context folder for this state (or for ``US``); the message says how to build it."""

    def __init__(self, state: str, message: str) -> None:
        """Keep the state code and the plain message."""
        super().__init__(message)
        self.state = state
        self.message = message


def context_root(state: str | None = None) -> Path:
    """The folder that holds context for ``state``: Testland's fixture, else ``data/context``."""
    return FIXTURE_ROOT if state == TESTLAND else DATA_ROOT


def state_dir(state: str, root: Path | str | None = None) -> Path:
    """``<root>/<ST>``, with the state code checked (outside input never builds a raw path)."""
    code = US if str(state).upper() == US else state_code(state)
    base = os.path.normpath(os.fspath(root if root is not None else context_root(code)))
    folder = os.path.normpath(os.path.join(base, code))
    # The code is two capital letters, so the folder is always one level below the root;
    # the check makes that visible to readers and scanners alike.
    inside = "" if base == os.curdir else os.path.join(base, "")
    if not folder.startswith(inside):
        raise UnsafePathError(f"the context folder for {code} leads outside its root")
    return Path(folder)


def fmt_number(value: Any, integer: bool = False) -> str:
    """Write a number the same way every time: blank for none, up to 6 decimals."""
    if value is None or value == "":
        return ""
    x = float(value)
    if not math.isfinite(x):
        raise ContextError("numbers in context tables must be finite")
    if integer:
        return str(round(x))
    text = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _cell(column: str, value: Any) -> str:
    if column in NUMERIC:
        return fmt_number(value)
    if column in INTEGER:
        return fmt_number(value, integer=True)
    if column == "thin":
        return "1" if value in (True, 1, "1") else "0"
    return "" if value is None else str(value)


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


def encode_table(rows: list[dict[str, Any]], columns: tuple[str, ...]) -> bytes:
    """Rows as gzip CSV bytes, byte-stable (fixed column order and number format, no time stamp)."""
    text = io.StringIO()
    w = csv.writer(text, lineterminator="\n")
    w.writerow(columns)
    for row in rows:
        w.writerow([_cell(c, row.get(c)) for c in columns])
    return _gzip(text.getvalue().encode("utf-8"), 9)


def write_bytes(path: Path, data: bytes) -> int:
    """Write a file in one step (a temporary name, then a rename); return its size."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return len(data)


def write_table(path: Path, rows: list[dict[str, Any]], columns: tuple[str, ...]) -> int:
    """Write rows as a byte-stable gzip CSV table; return the number of bytes written."""
    return write_bytes(path, encode_table(rows, columns))


def read_table(path: Path) -> list[dict[str, str]]:
    """Read a gzip CSV context table (every cell as text; blank means none)."""
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _manifest(folder: Path, state: str, settings: dict[str, Any]) -> dict[str, Any]:
    path = folder / MANIFEST
    if not path.is_file():
        raise ContextNotBuiltError(state, settings["not_built"].format(state=state))
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ContextError(f"{path}: unknown schema {data.get('schema')!r}")
    return data


def _registry_path(manifest: dict[str, Any]) -> Path:
    rel = Path(str(manifest.get("registry") or ""))
    path = (ROOT / rel).resolve()
    if rel.is_absolute() or ROOT.resolve() not in path.parents:
        raise ContextError("the manifest's registry must be a path inside the repository")
    return path


@dataclass
class ContextSidecar:
    """One built context folder, read-only.

    Attributes:
        state: Two-letter code (or ``US``).
        folder: The folder read.
        manifest: Its ``context_manifest.json``.
        registry: The indicator registry it was built from.
        settings: Context settings.
    """

    state: str
    folder: Path
    manifest: dict[str, Any]
    registry: Registry
    settings: dict[str, Any]

    @property
    def stale(self) -> bool:
        """True when the registry changed after this folder was built (rebuild it)."""
        return self.manifest.get("registry_sha256") != self.registry.sha256

    @property
    def state_fips(self) -> str | None:
        """The state's two-digit Census code, as recorded at build time."""
        return self.manifest.get("state_fips")

    @cached_property
    def _rows(self) -> dict[str, list[dict[str, str]]]:
        out = {}
        for level, name in TABLES.items():
            path = self.folder / name
            out[level] = read_table(path) if path.is_file() else []
        return out

    def rows(self, level: str) -> list[dict[str, str]]:
        """The raw table rows of one level (``state``, ``county``, ``tract``) or ``flows``."""
        if level not in TABLES:
            raise ContextError(f"unknown level {level!r}")
        return self._rows[level]

    def records(
        self,
        level: str = "county",
        *,
        indicator: str | None = None,
        geoid: str | None = None,
        county: str | None = None,
    ) -> list[ContextRecord]:
        """Records of one level, optionally of one indicator, one place or one county's tracts."""
        if level == "flows":
            raise ContextError("flows are rows, not records: use rows('flows')")
        badge = self.settings["badge"]
        out = []
        for row in self.rows(level):
            if indicator and row["indicator"] != indicator:
                continue
            if geoid and row["geoid"] != geoid:
                continue
            if county and not row["geoid"].startswith(county):
                continue
            ind = self.registry.indicators.get(row["indicator"])
            if ind is None:  # removed from the registry after the build: not shown
                continue
            out.append(make_record(row, ind, self.registry.sources, badge))
        return out


def _open(state: str, folder: Path, settings: dict[str, Any] | None) -> ContextSidecar:
    settings = settings if settings is not None else load_settings()
    manifest = _manifest(folder, state, settings)
    registry = load_registry(_registry_path(manifest), settings=settings)
    return ContextSidecar(state, folder, manifest, registry, settings)


def open_state(
    state: str, root: Path | str | None = None, *, settings: dict[str, Any] | None = None
) -> ContextSidecar:
    """Open a state's built context, read-only.

    Raises:
        ContextNotBuiltError: No context folder; the message says to run ``make context STATE=ST``.
    """
    code = state_code(state)
    return _open(code, state_dir(code, root), settings)


def open_us(
    root: Path | str | None = None, *, settings: dict[str, Any] | None = None
) -> ContextSidecar:
    """Open the every-state table (``<root>/US``), read-only."""
    return _open(US, state_dir(US, root), settings)


def _definitions(side: ContextSidecar, ids: list[str]) -> list[dict[str, Any]]:
    out = []
    for ident in ids:
        ind = side.registry.indicators[ident]
        out.append(
            {
                "id": ind.id,
                "title": ind.title,
                "what": ind.what,
                "unit": ind.unit,
                "group": ind.group,
                "levels": list(ind.levels),
                "period": ind.period,
                "formula": ind.formula,
                "denominator": ind.denominator,
                "caveat": ind.caveat,
                "basis": ind.basis,
                "label": ind.label,
                "static": ind.static,
                "feeds_model": False,
                "sources": [
                    {
                        "id": s,
                        "name": side.registry.sources[s].name,
                        "publisher": side.registry.sources[s].publisher,
                        "licence": side.registry.sources[s].licence,
                    }
                    for s in ind.sources
                ],
            }
        )
    return out


def _columns(records: list[ContextRecord]) -> dict[str, Any]:
    """One indicator's values column by column, with ranks (a column of only blanks is left out)."""
    rk = ranks(records)
    cols: dict[str, list[Any]] = {c: [] for c in VALUE_COLUMNS}
    cols.update({"source_ids": [], "rank": [], "pct_rank": []})
    for r in records:
        for c in VALUE_COLUMNS:
            cols[c].append(getattr(r, c))
        cols["source_ids"].append(list(r.source_ids))
        cols["rank"].append(rk[r.geoid]["rank"])
        cols["pct_rank"].append(rk[r.geoid]["pct_rank"])
    keep = {
        k: v
        for k, v in cols.items()
        if k in ("geoid", "value_state") or any(x not in (None, "", False) for x in v)
    }
    keep["of"] = next(iter(rk.values()))["of"] if rk else 0
    return keep


def _values(side: ContextSidecar, level: str, county: str | None = None) -> dict[str, Any]:
    by: dict[str, list[ContextRecord]] = {}
    for r in side.records(level, county=county):
        by.setdefault(r.indicator, []).append(r)
    return {k: _columns(v) for k, v in by.items()}


def _built(side: ContextSidecar) -> dict[str, Any]:
    m = side.manifest
    return {
        "built_on": m.get("built_on"),
        "registry": m.get("registry"),
        "registry_sha256": m.get("registry_sha256"),
        "context_hash": m.get("context_hash"),
        "stale": side.stale,
        "bytes": m.get("bytes"),
    }


def _not_built(err: ContextNotBuiltError) -> dict[str, Any]:
    return {"status": "not_built", "state": err.state, "message": err.message}


def payload(
    state: str,
    *,
    level: str = "county",
    county: str | None = None,
    root: Path | str | None = None,
    us_root: Path | str | None = None,
    levels: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """The compact reply for one state: definitions once, then values by level and indicator.

    Args:
        state: Two-letter code.
        level: ``county`` (the default: state and county values) or ``tract``
            (adds one county's tracts; local app only).
        county: The county code whose tracts to add (``level="tract"``).
        root: Context root for the state (default: Testland's fixture or ``data/context``).
        us_root: Context root for the ``US`` table (default: the same as the state's).
        levels: Only these levels (the static site passes ``("state", "county")``).

    Returns:
        ``{"status": "ok", ...}``, or ``{"status": "not_built", "message": ...}``.
    """
    try:
        side = open_state(state, root)
    except ContextNotBuiltError as err:
        return _not_built(err)
    settings = side.settings
    values: dict[str, Any] = {}
    try:
        us = open_us(us_root if us_root is not None else (root or context_root(side.state)))
        fips = side.state_fips
        values["state"] = _values_for(us, "state", lambda r: r["geoid"] == fips) if fips else {}
    except ContextNotBuiltError:
        us = None
        values["state"] = {}
    values["county"] = _values(side, "county")
    if level == "tract":
        values["tract"] = _values(side, "tract", county=county)
    if levels is not None:
        values = {k: v for k, v in values.items() if k in levels}
    ids = sorted({i for lv in values.values() for i in lv})
    defs = _definitions(side, [i for i in side.registry.indicators if i in ids])
    if us is not None:
        extra = [i for i in values.get("state", {}) if i not in side.registry.indicators]
        defs += _definitions(us, extra)
    reply = {
        "status": "ok",
        "state": side.state,
        "state_fips": side.state_fips,
        "badge": settings["badge"],
        "banner": settings.get("banner", ""),
        "feeds_model": False,
        "built": _built(side),
        "missing": side.manifest.get("missing", []),
        "indicators": defs,
        "values": values,
    }
    # The printed texts for the Place screen's panel (context/panel.py); the state's
    # own row also says where it sits among the states.
    from visionhousing.context.panel import decorate

    us_values = _values_for(us, "state", lambda r: True) if us is not None else None
    return decorate(reply, us_values=us_values)


def _values_for(side: ContextSidecar, level: str, keep) -> dict[str, Any]:
    by: dict[str, list[ContextRecord]] = {}
    rows = [r for r in side.rows(level) if keep(r)]
    for row in rows:
        ind = side.registry.indicators.get(row["indicator"])
        if ind is not None:
            rec = make_record(row, ind, side.registry.sources, side.settings["badge"])
            by.setdefault(rec.indicator, []).append(rec)
    return {k: _columns(v) for k, v in by.items()}


def us_payload(root: Path | str | None = None) -> dict[str, Any]:
    """The every-state reply (``/context/us``): each state's values, ranked across states."""
    try:
        side = open_us(root)
    except ContextNotBuiltError as err:
        return _not_built(err)
    values = {"state": _values_for(side, "state", lambda r: True)}
    ids = [i for i in side.registry.indicators if i in values["state"]]
    return {
        "status": "ok",
        "state": US,
        "badge": side.settings["badge"],
        "banner": side.settings.get("banner", ""),
        "feeds_model": False,
        "built": _built(side),
        "missing": side.manifest.get("missing", []),
        "indicators": _definitions(side, ids),
        "values": values,
    }


FLOWS = FLOW_COLUMNS
"""Columns of the flows table (re-exported for builders)."""
