"""Building a state's context folder: run each builder, check every row, write the sidecar.

Plain-language summary
----------------------
``visionhousing context build --state ST`` (``make context STATE=ST``) runs
:func:`build`:

1. read and check the indicator registry (``assumptions/context/indicators.yaml``;
   Testland uses its synthetic example in ``tests/fixtures/context/``);
2. call each builder module it names (:mod:`visionhousing.context.indicators`)
   with the state, the download folder and the pack folder (read-only);
3. apply the privacy rule: a value built from fewer than ``suppress_below``
   units (settings) is withheld, shown as "withheld by the publisher or by this
   tool", never as a number;
4. check every row against the contract (:func:`~visionhousing.context.schema.check_row`);
5. refuse to write if the folder would pass the per-state size limit;
6. write the tables and a manifest (registry fingerprint, sizes, which
   indicators were built and which were not, and why).

A builder whose source has not been fetched raises ``FileNotFoundError``; its
indicators are listed under ``missing`` with the reason, and nothing is
written for them (unknown is never zero).

:func:`pool_years` is the thin-data rule every builder that pools years uses:
widen the window, ending at the latest year, until the count reaches the
threshold; show the window; flag the value "thin" if it never does.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from visionhousing.context.schema import (
    COLUMNS,
    FLOW_COLUMNS,
    REGISTRY_PATH,
    SETTINGS_PATH,
    STATES_WITH_VALUE,
    ContextError,
    Indicator,
    Registry,
    ThinData,
    check_flow,
    check_row,
    load_registry,
    load_settings,
)
from visionhousing.context.store import (
    FIXTURE_ROOT,
    MANIFEST,
    SCHEMA,
    TABLES,
    TESTLAND,
    US,
    context_root,
    encode_table,
    state_dir,
    write_bytes,
)
from visionhousing.ledger.loader import ROOT

__all__ = [
    "BuildInputs",
    "Pooled",
    "Rows",
    "build",
    "pool_years",
    "registry_path_for",
    "thin_rule",
]

PACKS = ROOT / "data" / "packs"
TESTLAND_PACK = ROOT / "tests" / "fixtures" / "testland"


@dataclass
class Rows:
    """What a builder returns: rows by table (plain dictionaries with the schema's columns)."""

    state: list[dict[str, Any]] = field(default_factory=list)
    county: list[dict[str, Any]] = field(default_factory=list)
    tract: list[dict[str, Any]] = field(default_factory=list)
    flows: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class BuildInputs:
    """What a builder may read.

    Attributes:
        state: Two-letter code, or ``US`` for the every-state table.
        raw: The download folder (``data/raw``); builders read fetched files here.
        pack: The state's pack folder (read-only; Testland's fixture for ``TL``).
        settings: Context settings.
        registry: The checked indicator registry.
    """

    state: str
    raw: Path
    pack: Path | None
    settings: dict[str, Any]
    registry: Registry

    def indicator(self, ident: str) -> Indicator:
        """One registry entry by id."""
        return self.registry.indicators[ident]


@dataclass(frozen=True)
class Pooled:
    """The result of :func:`pool_years`: pooled counts, the years used and the thin flag."""

    numerator: float
    denominator: float
    window: int
    years: tuple[int, ...]
    thin: bool


def thin_rule(indicator: Indicator, settings: dict[str, Any]) -> ThinData:
    """The indicator's own thin-data rule, else the one in settings."""
    return indicator.thin_data or ThinData.model_validate(settings["thin_data"])


def pool_years(
    by_year: dict[int, tuple[float, float]], *, last_year: int, rule: ThinData
) -> Pooled | None:
    """Pool years, ending at ``last_year``, until the denominator reaches ``rule.min_count``.

    Args:
        by_year: ``{year: (numerator, denominator)}`` counts (for example loans for
            investment properties, all home-purchase loans).
        last_year: The latest year to use.
        rule: Windows to try, smallest first, and the count to reach.

    Returns:
        The first window that reaches the count, or the widest window flagged
        ``thin``; ``None`` when no year in any window has data.
    """
    best: Pooled | None = None
    for w in rule.windows:
        years = tuple(y for y in range(last_year - w + 1, last_year + 1) if y in by_year)
        if not years:
            continue
        num = sum(by_year[y][0] for y in years)
        den = sum(by_year[y][1] for y in years)
        best = Pooled(num, den, w, years, den < rule.min_count)
        if not best.thin:
            return best
    return best


def registry_path_for(state: str) -> Path:
    """The registry a state is built from: Testland's synthetic example, else the real one."""
    return FIXTURE_ROOT / "indicators.yaml" if state == TESTLAND else REGISTRY_PATH


def _pack_for(state: str) -> Path | None:
    if state == TESTLAND:
        return TESTLAND_PACK
    if state == US:
        return None
    folder = PACKS / state
    return folder if folder.is_dir() else None


def _suppress(row: dict[str, Any], below: int) -> dict[str, Any]:
    n = row.get("n")
    if n in (None, "") or row.get("value_state") not in STATES_WITH_VALUE:
        return row
    if float(n) < below:
        return {
            **row,
            "value_state": "suppressed",
            "value": None,
            "low": None,
            "high": None,
            "moe": None,
            "n": None,
        }
    return row


def _expected(indicator: Indicator, code: str) -> bool:
    """Whether a build of ``code`` should write this indicator (US: state rows; else the rest)."""
    if code == US:
        return "state" in indicator.levels
    return any(lv in indicator.levels for lv in ("county", "tract"))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _repo_relative(err: Exception) -> str:
    """A builder's "not fetched" message with the repository folder left out.

    The reason is printed on the screen and saved in the static files, which must
    name no home folder, so ``/.../VisionHousing/data/context/OH/x.json`` becomes
    ``data/context/OH/x.json``.
    """
    text = str(err)
    for root in {str(ROOT), str(ROOT.resolve())}:
        text = text.replace(root.rstrip("/") + "/", "")
    return text


def build(
    state: str,
    *,
    raw: Path | str = Path("data/raw"),
    root: Path | str | None = None,
    registry_path: Path | str | None = None,
    built_on: str | None = None,
) -> dict[str, Any]:
    """Build one state's context folder (or ``US``) and return its manifest.

    Args:
        state: Two-letter code, or ``US`` for the every-state table.
        raw: The download folder.
        root: Where to write (default: Testland's fixture folder for ``TL``,
            else ``data/context``).
        registry_path: The registry to build from (default: :func:`registry_path_for`).
        built_on: Date to record (default today; Testland records none, so its
            fixture stays byte-stable).

    Raises:
        ContextError: A row breaks the contract, a builder fills an indicator it
            does not own, or the folder would pass the per-state size limit.
    """
    code = US if str(state).upper() == US else state_dir(state, root).name
    settings = load_settings()
    reg_path = Path(registry_path) if registry_path is not None else registry_path_for(code)
    registry = load_registry(reg_path, settings=settings)
    folder = state_dir(code, root if root is not None else context_root(code))
    inputs = BuildInputs(code, Path(raw), _pack_for(code), settings, registry)
    below = int(settings["suppress_below"])
    tables: dict[str, list[dict[str, Any]]] = {k: [] for k in TABLES}
    missing: list[dict[str, str]] = []
    for module_name, ids in registry.by_module.items():
        module = importlib.import_module(module_name)
        try:
            out: Rows = module.build(inputs, ids)
        except FileNotFoundError as err:
            missing += [
                {
                    "id": i,
                    "title": registry.indicators[i].title,
                    "reason": f"{settings.get('not_built_indicator', 'Not built')} "
                    f"({_repo_relative(err)})",
                }
                for i in ids
            ]
            continue
        for level in ("state", "county", "tract", "flows"):
            for row in getattr(out, level):
                ident = row.get("indicator")
                if ident not in ids:
                    raise ContextError(f"{module_name} wrote {ident!r}, which it does not own")
                ind = registry.indicators[ident]
                if level == "flows":
                    row = _suppress(row, below)
                    check_flow(row, ind)
                    tables["flows"].append(row)
                    continue
                if (level == "state") != (code == US):
                    raise ContextError(
                        f"{ident}: state rows go in the US table; county and tract rows in a state"
                    )
                row = _suppress({**row, "level": level}, below)
                row.setdefault("basis", ind.basis)
                row.setdefault("label", ind.label)
                check_row(row, ind)
                tables[level].append(row)
        built = {r["indicator"] for lv in tables.values() for r in lv}
        missing += [
            {"id": i, "title": registry.indicators[i].title, "reason": "the builder wrote no rows"}
            for i in ids
            if i not in built and _expected(registry.indicators[i], code)
        ]
    encoded: dict[str, bytes] = {}
    for level, rows in tables.items():
        if not rows:
            continue
        if level == "flows":
            rows.sort(key=lambda r: (r["indicator"], r["origin"], r["destination"], r["period"]))
            encoded[TABLES[level]] = encode_table(rows, FLOW_COLUMNS)
        else:
            rows.sort(key=lambda r: (r["indicator"], r["geoid"], str(r["period"])))
            encoded[TABLES[level]] = encode_table(rows, COLUMNS)
    total = sum(len(b) for b in encoded.values())
    budget = int(settings["state_budget_bytes"])
    if total > budget:
        raise ContextError(f"{code}: context tables are {total:,} bytes, over {budget:,}")
    counties = sorted({r["geoid"] for r in tables["county"]})
    fips = sorted({g[:2] for g in counties})
    context_hash = None
    if not registry.synthetic:
        from visionhousing.engine.hashes import context_hash as _context_hash

        context_hash = _context_hash()
    manifest = {
        "schema": SCHEMA,
        "state": code,
        "state_fips": fips[0] if len(fips) == 1 else None,
        "built_on": None if registry.synthetic else (built_on or date.today().isoformat()),
        "registry": _rel(reg_path),
        "registry_sha256": registry.sha256,
        "settings_sha256": _sha(SETTINGS_PATH.read_bytes()),
        "context_hash": context_hash,
        "feeds_model": False,
        "tables": {
            name: {
                "rows": len(tables[lv]),
                "bytes": len(encoded[name]),
                "sha256": _sha(encoded[name]),
            }
            for lv, name in TABLES.items()
            if name in encoded
        },
        "bytes": total,
        "indicators": sorted({r["indicator"] for lv in tables.values() for r in lv}),
        "missing": sorted(missing, key=lambda m: m["id"]),
        "sources": sorted(registry.sources),
    }
    for name, data in encoded.items():
        write_bytes(folder / name, data)
    for name in TABLES.values():
        if name not in encoded:
            (folder / name).unlink(missing_ok=True)
    text = json.dumps(manifest, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    write_bytes(folder / MANIFEST, text.encode("utf-8"))
    return manifest
