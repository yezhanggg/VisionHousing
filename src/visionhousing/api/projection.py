"""The projection map's data: county x year ranges for every saved scenario, and paired differences.

Plain-language summary
----------------------
The map's time view ("Projection") shows, for each county and each year 2027-2031, how
many homes would be permitted under a model, how many a reform adds, and how sure we are.
Every number on that view comes from this module; the browser computes nothing.

It reads only a finished engine run (``engine.core.Result``). For one scenario
(:func:`scenario_payload`) it writes, per county and year:

- the P10 / P50 / P90 of **baseline**, **added** (the run's package: one reform alone, or
  the five together) and **total** units, exactly the run's ``annual`` block (same draws,
  same rounding to 0.001 unit);
- at the P50: homes **per 1,000 existing homes** (1,000 x P50 / the county's housing
  units, the same denominator as ``permit-years.json``; the stock is fixed, so this is
  the P50 of the rate) and, for added units, **% of baseline** (the P50 over the draws of
  100 x added / baseline, both from the same draw);
- the **cumulative** count since 2027. Its P10 / P50 / P90 are the percentiles of each
  draw's running sum over the years, never sums of yearly percentiles (those would
  overstate the range). The engine keeps every draw's yearly values
  (``AnnualSeries.county_draws``), so the cumulative range is always available here;
- the fixed class of each per-1,000 value (the same breaks as ``permit-years.json``),
  and the words shown on screen.

For the paired differences (:func:`pairs_payload`) it reads the package run, in which the
five benchmark reforms each ran alone on the same seeded draws (the same baseline
position in each draw). For every pair A, B and every county, over 2027-2031: the share
of draws in which A adds more homes than B (and the share of ties), and the P10 / P50 /
P90 of A minus B, draw by draw. Both orders are stored. The state row's share equals the
one the explanation gives (``explain.payload.pair_share``). A reform whose statewide value
is not measured is left out of the pairs, as in the ranking.

:func:`index_payload` lists the models a reader can pick (plain names), the years, the
law ticks (reform start dates from ``contract.effective_dates`` and the ledger's
``start_delay_years``; enacted laws with a later effective date from the run's policy
vintage), the classes, and the pointer to the observed history (``permit-years.json``).

Called by ``export_static`` (``ST/projection/*.json``). Nothing here runs the engine.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from typing import Any

import numpy as np

from visionhousing.engine.core import PCT, Result
from visionhousing.explain import show
from visionhousing.explain.numbers import TABLE_SIG, count, num

__all__ = [
    "BASELINE_NAME",
    "BENCHMARKS",
    "FOLDER",
    "HISTORY_FILE",
    "PAIRS_FILE",
    "PER_1000",
    "SCHEMA",
    "backtest_coverage",
    "county_ranks",
    "cumulative_percentiles",
    "diff_class",
    "index_payload",
    "model_entry",
    "model_name",
    "pair_cells",
    "pairs_payload",
    "permit_classes",
    "projection_classes",
    "run_id",
    "scenario_payload",
    "scenarios",
]

SCHEMA = 1
"""Version of the projection files' layout (``schema`` in each file)."""
FOLDER = "projection"
"""Folder under ``ST/`` that holds the files."""
PAIRS_FILE = "pairs.json"
"""The paired differences, ``ST/projection/pairs.json``."""
HISTORY_FILE = "permit-years.json"
"""The observed history the time bar starts with (``ST/permit-years.json``)."""
PER_1000 = "per 1,000 homes"
"""Unit of the per-1,000 values (the same words as ``permit-years.json``)."""
BASELINE_NAME = "Today's pace"
"""Plain name of the baseline model."""
DASH = "\u2014"
"""Shown where a value is not defined (no housing-unit count, or no baseline)."""
ROUND = 3
"""Decimals kept, as the run record keeps them (``AnnualTable.to_dict``)."""


# ---------------------------------------------------------------- small helpers


def permit_classes(
    cfg: Mapping[str, Any] | None = None,
) -> tuple[list[float], list[dict[str, str]]]:
    """The fixed per-1,000 classes of ``permit-years.json``: ``(breaks, [{id, label}])``.

    Read from ``permit_years.breaks`` in ``assumptions/decision.yaml``, so the projection
    and the observed years share one colour scale.
    """
    from visionhousing.api.decision import MEASURE_CLASSES, _break_label, load_decision

    spec = (cfg or load_decision())["permit_years"]
    breaks = [float(b) for b in spec["breaks"]]
    edges = [None, *breaks, None]
    classes = [
        {"id": MEASURE_CLASSES[i], "label": _break_label(edges[i], edges[i + 1])}
        for i in range(len(breaks) + 1)
    ]
    return breaks, classes


def _class(value: float | None, breaks: Sequence[float]) -> str:
    from visionhousing.api.decision import MEASURE_CLASSES

    if value is None or not math.isfinite(value):
        return "nodata"
    return MEASURE_CLASSES[sum(1 for b in breaks if value >= b)]


def projection_classes(cfg: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Every fixed colour scale of the projection view, from ``assumptions/decision.yaml``.

    Returns:
        ``{"classes": {per_1000, units, pct_baseline, diff}: [{id, label}],
        "breaks": {per_1000, units, pct_baseline}: [..], "diff": {strong, lean},
        "ids": {scale: decision id}}``. ``per_1000`` is ``permit_years`` (the observed
        years' scale); the others are ``projection_classes``. None moves with the scenario.
    """
    from visionhousing.api.decision import load_decision

    cfg = cfg or load_decision()
    per_breaks, per_classes = permit_classes(cfg)
    spec = cfg["projection_classes"]
    out: dict[str, Any] = {
        "classes": {"per_1000": per_classes},
        "breaks": {"per_1000": per_breaks},
        "ids": {"per_1000": cfg["permit_years"]["id"]},
    }
    for name in ("units", "pct_baseline"):
        b = [float(x) for x in spec[name]["breaks"]]
        edges = [None, *b, None]
        pct = "%" if name == "pct_baseline" else ""
        out["classes"][name] = [
            {"id": f"q{i + 1}", "label": _label(edges[i], edges[i + 1], pct)}
            for i in range(len(b) + 1)
        ]
        out["breaks"][name] = b
        out["ids"][name] = spec[name]["id"]
    d = spec["diff"]
    strong, lean = float(d["strong"]), float(d["lean"])
    ids = list(d["ids"])
    out["diff"] = {"strong": strong, "lean": lean}
    out["ids"]["diff"] = d["id"]
    out["classes"]["diff"] = [
        {"id": ids[0], "label": f"B adds more in at least {strong:.0%} of paired draws"},
        {"id": ids[1], "label": f"B adds more in over {lean:.0%} of paired draws"},
        {"id": ids[2], "label": "Too close to call"},
        {"id": ids[3], "label": f"A adds more in over {lean:.0%} of paired draws"},
        {"id": ids[4], "label": f"A adds more in at least {strong:.0%} of paired draws"},
    ]
    return out


def _label(lo: float | None, hi: float | None, pct: str) -> str:
    """``under 25``, ``25 to under 75``, ``150 or more`` (with ``%`` after each number)."""
    if lo is None:
        return f"under {num(hi)}{pct}"  # type: ignore[arg-type]
    if hi is None:
        return f"{num(lo)}{pct} or more"
    return f"{num(lo)}{pct} to under {num(hi)}{pct}"


def diff_class(a_more: float, b_more: float, scale: Mapping[str, Any]) -> str:
    """The difference class of one county from both stored shares (A more, B more)."""
    ids = [c["id"] for c in scale["classes"]["diff"]]
    strong, lean = scale["diff"]["strong"], scale["diff"]["lean"]
    if a_more >= strong:
        return ids[4]
    if b_more >= strong:
        return ids[0]
    if a_more > lean:
        return ids[3]
    if b_more > lean:
        return ids[1]
    return ids[2]


def _r(value: float | None) -> float | None:
    if value is None or not math.isfinite(float(value)):
        return None
    return round(float(value), ROUND)


def _grid(a: np.ndarray) -> list[list[float | None]]:
    return [[_r(v) for v in row] for row in np.asarray(a, dtype=float)]


def _stock(facts: Mapping[str, Mapping[str, Any]], geoid: str) -> float | None:
    """The county's housing units (the permit-years denominator), or ``None``."""
    try:
        v = float(facts.get(geoid, {}).get("housing_units"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def run_id(result: Result, scenario: str) -> str:
    """``ST/scenario/code.data.assumptions/seed-N/draws-N`` (12 characters of each hash)."""
    h = result.hashes
    marks = ".".join(str(x)[:12] for x in (h.code, h.data, h.assumptions))
    return f"{result.state}/{scenario}/{marks}/seed-{result.seed}/draws-{result.draws}"


def cumulative_percentiles(by_year: np.ndarray) -> np.ndarray:
    """P10 / P50 / P90 of each draw's running sum over the years.

    Args:
        by_year: ``(counties, draws, years)`` yearly values of one series.

    Returns:
        ``(3, counties, years)``: the percentiles of ``cumsum(by_year, axis=years)`` over
        the draws. Never a sum of yearly percentiles.
    """
    arr = np.asarray(by_year, dtype=float)
    if arr.shape[0] == 0:
        return np.zeros((3, 0, arr.shape[2] if arr.ndim == 3 else 0))
    return np.percentile(np.cumsum(arr, axis=2), [10, 50, 90], axis=1)


def _pct_p50(added: np.ndarray, base: np.ndarray) -> np.ndarray:
    """P50 over the draws of 100 x added / baseline, per county and year (NaN when undefined)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(base > 0, 100.0 * added / np.where(base > 0, base, 1.0), np.nan)
    with warnings.catch_warnings():  # a county-year with no defined ratio stays NaN
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanpercentile(ratio, 50, axis=1)


# ---------------------------------------------------------------- one scenario


def _cells(
    p: np.ndarray, stocks: Sequence[float | None], scales: Mapping[str, Any], *, lean: bool = False
) -> dict[str, Any]:
    """Per county and year: P10 / P50 / P90, per 1,000 at P50, class, and shown words.

    ``shown.units`` reads "P50 (P10 to P90)" in whole homes, ``shown.per_1000`` the rate;
    the unit words are given once (``unit``, ``rate_unit``). ``lean`` leaves ``shown`` out
    (a state short of room); the state rows keep theirs.
    """
    p10, p50, p90 = (np.asarray(x, dtype=float) for x in p)
    rate = [
        [None if s is None else 1000.0 * float(v) / s for v in row]
        for row, s in zip(p50, stocks, strict=True)
    ]
    out: dict[str, Any] = {
        "p10": _grid(p10),
        "p50": _grid(p50),
        "p90": _grid(p90),
        "per_1000": [[_r(v) for v in row] for row in rate],
        "class": [[_class(v, scales["per_1000"]) for v in row] for row in rate],
        "class_units": [[_class(float(v), scales["units"]) for v in row] for row in p50],
    }
    if not lean:
        out["shown"] = {
            "units": [
                [_units_words(m, lo, hi) for m, lo, hi in zip(a, b, c, strict=True)]
                for a, b, c in zip(p50, p10, p90, strict=True)
            ],
            "per_1000": [[DASH if v is None else num(v, TABLE_SIG) for v in row] for row in rate],
        }
    return out


def _pct_words(v: float) -> str:
    return DASH if not math.isfinite(v) else show(float(v), PCT, TABLE_SIG)


def _units_words(p50: float, p10: float, p90: float) -> str:
    """``1,450 (600 to 2,900)``: the P50 and the likely range, in whole homes."""
    return f"{count(p50, TABLE_SIG)} ({count(p10, TABLE_SIG)} to {count(p90, TABLE_SIG)})"


def _state_rows(draws: np.ndarray, years: Sequence[int]) -> dict[str, Any]:
    """State P10 / P50 / P90 per year and cumulative, from ``(draws, years)`` state draws."""
    s = np.asarray(draws, dtype=float)
    year = np.percentile(s, [10, 50, 90], axis=0)
    cum = np.percentile(np.cumsum(s, axis=1), [10, 50, 90], axis=0)

    def rows(p: np.ndarray) -> list[dict[str, Any]]:
        return [
            {
                "year": int(y),
                "p10": _r(p[0, h]),
                "p50": _r(p[1, h]),
                "p90": _r(p[2, h]),
                "shown": {
                    "p50": show(float(p[1, h]), "units", TABLE_SIG),
                    "range": f"{show(float(p[0, h]), 'units', TABLE_SIG)} to "
                    f"{show(float(p[2, h]), 'units', TABLE_SIG)}",
                },
            }
            for h, y in enumerate(years)
        ]

    return {"year": rows(year), "cumulative": rows(cum)}


def _series_block(
    series: Any,
    order: Sequence[int],
    stocks: Sequence[float | None],
    scales: Mapping[str, Any],
    lean: bool = False,
) -> dict[str, Any]:
    """One series (baseline, added or total) for the file.

    Yearly cells from the run's table, cumulative cells from the draws, the state rows,
    and the formula and ids.
    """
    table = series.counties
    year = np.stack([np.asarray(table.p10), np.asarray(table.p50), np.asarray(table.p90)])
    draws = np.asarray(series.county_draws, dtype=float)
    return {
        "label": series.label,
        "formula": table.formula,
        "cumulative_formula": (
            f"P10, P50, P90 over {draws.shape[1]:,} seeded draws of each draw's running sum "
            "of the yearly values since 2027 (never a sum of yearly percentiles)"
        ),
        "assumption_ids": list(series.assumption_ids),
        "source_ids": list(table.source_ids),
        "year": _cells(year[:, order], stocks, scales, lean=lean),
        "cumulative": _cells(cumulative_percentiles(draws[order]), stocks, scales, lean=lean),
        "state": _state_rows(series.state_draws, series.years),
    }


PACKAGE_NAME = "All five benchmark reforms together"
"""Plain name of the package of the five benchmark reforms."""


def model_name(key: str) -> tuple[str, str]:
    """``(kind, plain name)`` of a saved scenario, by its key (no run needed).

    The baseline is "Today's pace", the package "All five benchmark reforms together",
    any other key its reform's registered title (the reform list's ``title``).
    """
    from visionhousing.engine.registry import get_reform

    if key == "baseline":
        return "baseline", BASELINE_NAME
    if key == "package":
        return "package", PACKAGE_NAME
    return "reform", get_reform(key).title


def scenario_payload(
    result: Result,
    scenario: str,
    facts: Mapping[str, Mapping[str, Any]],
    cfg: Mapping[str, Any] | None = None,
    *,
    lean: bool = False,
) -> dict[str, Any]:
    """The projection file of one saved run (``ST/projection/<scenario>.json``).

    Args:
        result: The run (the same seed and draws as the saved ``runs/<scenario>.json``).
        scenario: Its key in the export (``baseline``, ``adu``, ..., ``package``).
        facts: County id to ``{name, housing_units}`` (the pack's county table, as
            ``permit-years.json`` reads it).
        cfg: The decision file (default: ``assumptions/decision.yaml``).
        lean: Leave the per-cell shown words out (a state short of room; the numbers and
            the state rows' words stay).

    Returns:
        JSON-ready dict. Rows are counties in ``counties`` order, columns are ``years``.
        ``series`` holds ``baseline`` and, for a reform or package run, ``added`` and
        ``total``; each with ``year`` and ``cumulative`` cells and ``state`` rows.
        ``added.pct_of_baseline`` holds the P50 of 100 x added / baseline per draw.
    """
    scale = projection_classes(cfg)
    breaks = scale["breaks"]
    base = result.baseline_annual
    if base is None:
        raise ValueError("the run has no yearly results (baseline_annual)")
    geoids = [str(g) for g in base.counties.geoids]
    order = sorted(range(len(geoids)), key=lambda i: geoids[i])
    counties = [geoids[i] for i in order]
    stocks = [_stock(facts, c) for c in counties]
    kind, name = model_name(scenario)
    series: dict[str, Any] = {"baseline": _series_block(base, order, stocks, breaks, lean)}
    added = result.package_annual
    if added is not None:
        if [str(g) for g in added.counties.geoids] != geoids:
            raise ValueError("the package's yearly table is not in the baseline's county order")
        block = _series_block(added, order, stocks, breaks, lean)
        a = np.asarray(added.county_draws, dtype=float)[order]
        b = np.asarray(base.county_draws, dtype=float)[order]
        year = _pct_p50(a, b)
        cum = _pct_p50(np.cumsum(a, axis=2), np.cumsum(b, axis=2))
        block["pct_of_baseline"] = {
            "unit": PCT,
            "formula": "P50 over the draws of 100 x added units / baseline units, both from "
            "the same draw (in the year, and since 2027 for the cumulative values)",
            "year": _grid(year),
            "cumulative": _grid(cum),
            "class": {
                "year": [[_class(float(v), breaks["pct_baseline"]) for v in r] for r in year],
                "cumulative": [[_class(float(v), breaks["pct_baseline"]) for v in r] for r in cum],
            },
        }
        if not lean:
            block["pct_of_baseline"]["shown"] = {
                "year": [[_pct_words(v) for v in r] for r in year],
                "cumulative": [[_pct_words(v) for v in r] for r in cum],
            }
        series["added"] = block
    if result.total_annual is not None:
        series["total"] = _series_block(result.total_annual, order, stocks, breaks, lean)
    names = [str(facts.get(c, {}).get("name") or c) for c in counties]
    ranks = county_ranks(series, counties, names, lean=lean)
    not_measured = {
        k: o.not_measured for k, o in result.reforms.items() if o.not_measured is not None
    }
    sources = sorted({s for blk in series.values() for s in blk["source_ids"]})
    return {
        "schema": SCHEMA,
        "state": result.state,
        "scenario": scenario,
        "kind": kind,
        "name": name,
        "reforms": list(result.reform_ids),
        "run_id": run_id(result, scenario),
        "as_of": result.as_of,
        "seed": result.seed,
        "draws": result.draws,
        "hashes": {
            "code": result.hashes.code,
            "data": result.hashes.data,
            "assumptions": result.hashes.assumptions,
        },
        "years": list(base.years),
        "counties": counties,
        "housing_units": stocks,
        "unit": "units",
        "rate_unit": PER_1000,
        "lean": lean,
        "rate_formula": (
            "1,000 x the P50 / the county's housing units (the same denominator as "
            f"{HISTORY_FILE}; the stock is fixed, so this is the P50 of the rate)"
        ),
        "classes": scale["classes"],
        "class_breaks": breaks,
        "class_ids": scale["ids"],
        "series": series,
        "ranks": ranks,
        "not_measured": not_measured,
        "source_ids": sources,
        "note": (
            "The baseline keeps today's pace, so its yearly values do not change across "
            "the years; the change over time is the reform ramping up and law dates. "
            "2026 is carried at today's pace and not counted."
        ),
    }


BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
"""The five benchmark reforms (the export's ``BENCHMARK_PACKAGE``), in pair order."""


def scenarios(state: str) -> dict[str, tuple[str, ...]]:
    """The scenarios the export saves for ``state``: key -> reforms (no extras).

    The baseline, each benchmark alone, the package of all five, and the state's bills
    (``export_static.STATE_BILLS``); the live address serves the same list.
    """
    from visionhousing.export_static import STATE_BILLS

    out: dict[str, tuple[str, ...]] = {"baseline": ()}
    out.update({k: (k,) for k in BENCHMARKS})
    out["package"] = BENCHMARKS
    out.update({k: (k,) for k in STATE_BILLS.get(state.upper(), ())})
    return out


def model_entry(key: str) -> dict[str, Any]:
    """``{key, kind, name, file}`` of one scenario file, for ``index.json``."""
    kind, name = model_name(key)
    return {"key": key, "kind": kind, "name": name, "file": f"{key}.json"}


RANK_SHOWN = 5
"""Counties named at each end of a ranking (top and bottom), as the State screen lists them."""

RANK_UNITS = {
    "units": ("p50", "Homes (middle estimate)"),
    "per_1000": ("per_1000", "Homes per 1,000 existing homes (middle estimate)"),
    "pct_baseline": (None, "Homes added as a share of today's pace (middle estimate)"),
}
"""Ranking units: the cell field ranked, and its plain title."""


def _order(values: Sequence[float | None], names: Sequence[str]) -> list[int]:
    """County indexes, highest value first, ties by name (as ``views.county_rankings``).

    Counties without a value are left out.
    """
    have = [i for i, v in enumerate(values) if v is not None and math.isfinite(float(v))]
    return sorted(have, key=lambda i: (-float(values[i]), names[i]))  # type: ignore[arg-type]


def county_ranks(
    series: Mapping[str, Any],
    counties: Sequence[str],
    names: Sequence[str],
    *,
    lean: bool = False,
) -> dict[str, Any]:
    """Every county ranking of a scenario file, made here so the browser never sorts.

    For each series (baseline, added, total), view (year, cumulative), unit (homes, per
    1,000; % of baseline for added) and year: ``order`` (county indexes into ``counties``,
    highest middle estimate first, ties by name; counties without a value left out),
    ``count``, and ``top`` / ``bottom`` (the first and last :data:`RANK_SHOWN` FIPS).
    Unless ``lean``: ``title`` and, for the top and bottom counties, ``shown`` rank words
    ("3rd of 67"). ``lean`` keeps every rank and drops only the words.
    """
    from visionhousing.api.views import ordinal

    out: dict[str, Any] = {}
    for skey, blk in series.items():
        for view in ("year", "cumulative"):
            for unit, (field, title) in RANK_UNITS.items():
                if field is None:
                    if "pct_of_baseline" not in blk:
                        continue
                    grid = blk["pct_of_baseline"][view]
                else:
                    grid = blk[view][field]
                years = len(grid[0]) if grid else 0
                orders = [_order([row[h] for row in grid], names) for h in range(years)]
                entry: dict[str, Any] = {
                    "order": orders,
                    "count": [len(o) for o in orders],
                    "top": [[counties[i] for i in o[:RANK_SHOWN]] for o in orders],
                    "bottom": [[counties[i] for i in o[-RANK_SHOWN:][::-1]] for o in orders],
                }
                if not lean:
                    entry["title"] = title
                    entry["shown"] = {
                        "top": [
                            [
                                f"{ordinal(r + 1)} of {len(o)}"
                                for r in range(min(RANK_SHOWN, len(o)))
                            ]
                            for o in orders
                        ],
                        "bottom": [
                            [
                                f"{ordinal(len(o) - r)} of {len(o)}"
                                for r in range(min(RANK_SHOWN, len(o)))
                            ]
                            for o in orders
                        ],
                    }
                out.setdefault(skey, {}).setdefault(view, {})[unit] = entry
    return out


def backtest_coverage(state: str, rule: str | None = None) -> dict[str, Any] | None:
    """How often county ranges caught the real result in the back-test ("Past accuracy").

    Read from ``assumptions/calibration/baseline_reliability.yaml``.

    ``{cases, covered, coverage, independent, rule, source, shown, label}``: the state's
    ``county_ranges.all`` count with the file's own sentence. ``None`` when the state has
    no count (Testland), or the count was made on another rule than ``rule``.
    """
    from visionhousing.baseline import reliability as rel

    entry = rel.reliability_for(state)
    if not entry or (rule is not None and entry.get("rule") != rule):
        return None
    county = (entry.get("county_ranges") or {}).get("all") or {}
    if not county.get("cases"):
        return None
    import yaml

    doc = yaml.safe_load(rel.RESULTS_PATH.read_text(encoding="utf-8")) or {}
    return {
        "cases": int(county["cases"]),
        "covered": int(county["covered"]),
        "coverage": float(county["coverage"]),
        "independent": county.get("independent"),
        "rule": entry.get("rule"),
        "source": {
            "file": "assumptions/calibration/baseline_reliability.yaml",
            "id": doc.get("id"),
            "state": state.upper(),
            "block": "county_ranges.all",
        },
        "shown": rel.sentence(county, str(entry.get("sentence") or "")),
        "label": rel.label(county, str(entry.get("label") or "")),
    }


# ---------------------------------------------------------------- paired differences


def pair_cells(a: np.ndarray, b: np.ndarray) -> dict[str, np.ndarray]:
    """Paired comparison of two ``(..., draws)`` arrays, draw by draw.

    Returns:
        ``a_more`` (share of draws with a > b), ``tie`` (a == b) and ``p10`` / ``p50`` /
        ``p90`` of a - b, each over the last axis. Swapping a and b swaps ``a_more`` with
        ``1 - a_more - tie`` and mirrors the percentiles (``p10(b - a) = -p90(a - b)``).
    """
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    d = x - y
    p10, p50, p90 = np.percentile(d, [10, 50, 90], axis=-1)
    return {
        "a_more": np.mean(x > y, axis=-1),
        "tie": np.mean(x == y, axis=-1),
        "p10": p10,
        "p50": p50,
        "p90": p90,
    }


def pairs_payload(
    result: Result, keys: Sequence[str], scenario: str = "package", *, lean: bool = False
) -> dict[str, Any]:
    """The paired differences of the benchmark reforms (``ST/projection/pairs.json``).

    Args:
        result: The package run: every key in ``keys`` ran alone in it, on the same draws.
        keys: The reforms, in the order the pairs are formed (the benchmark order).
        scenario: The run's key in the export (for its run id).
        lean: Leave the county shown words out (a state short of room).

    Returns:
        ``{pairs: [{a, b, names, paired, state, counties}], counties, years, draws, ...}``
        with **both orders** of each pair (A vs B and B vs A, so the browser never takes
        1 - share). Each county row: ``fips``, ``share`` (draws with A > B), ``tie``,
        ``p10`` / ``p50`` / ``p90`` of A - B over the five-year totals (2027-2031), and
        ``shown.{share, diff_p50, diff_range}``.
    """
    missing = [k for k in keys if k not in result.reforms or result.reforms[k].annual is None]
    if missing:
        raise ValueError(f"the run has no yearly results for {missing}")
    left_out = {k: result.reforms[k].not_measured for k in keys if not result.reforms[k].shown}
    kept = [k for k in keys if k not in left_out]
    first = result.reforms[kept[0]].annual if kept else result.baseline_annual
    geoids = [str(g) for g in first.counties.geoids]  # type: ignore[union-attr]
    order = sorted(range(len(geoids)), key=lambda i: geoids[i])
    five = {k: np.asarray(result.reforms[k].annual.county_draws).sum(axis=2)[order] for k in kept}  # type: ignore[union-attr]
    n = int(result.draws)
    fips = [geoids[i] for i in order]
    scale = projection_classes()
    out = []
    for x, y in combinations(kept, 2):
        for a, b in ((x, y), (y, x)):  # both orders stored: the browser never takes 1 - share
            out.append(_pair(result, a, b, five, fips, n, lean, scale))
    return {
        "schema": SCHEMA,
        "state": result.state,
        "run_id": run_id(result, scenario),
        "as_of": result.as_of,
        "seed": result.seed,
        "draws": n,
        "years": list(first.years),  # type: ignore[union-attr]
        "span": f"{first.years[0]}-{first.years[-1]}",  # type: ignore[union-attr]
        "counties": [geoids[i] for i in order],
        "reforms": kept,
        "not_measured": left_out,
        "lean": lean,
        "paired": True,
        "classes": scale["classes"]["diff"],
        "class_diff": scale["diff"],
        "class_id": scale["ids"]["diff"],
        "formula": (
            f"Over {n:,} paired seeded draws (each reform run alone on the same draws and "
            "the same baseline position): share = share of draws in which A's five-year "
            "county total is larger than B's (share); tie = share in which they are equal; "
            "P10, P50, P90 of A minus B, draw by draw. Both orders are written: B vs A "
            "has share = 1 - share(A vs B) - tie, and its P10 = -P90 of A minus B."
        ),
        "pairs": out,
    }


def _signed(v: float) -> str:
    """``+70 homes`` / ``\u221242 homes`` / ``0 homes``: a paired difference in whole homes."""
    sign = "+" if v > 0 else "\u2212" if v < 0 else ""
    return f"{sign}{count(abs(float(v)), TABLE_SIG)} homes"


def _pair(
    result: Result,
    a: str,
    b: str,
    five: Mapping[str, np.ndarray],
    fips: Sequence[str],
    n: int,
    lean: bool,
    scale: Mapping[str, Any],
) -> dict[str, Any]:
    """One ordered pair: A vs B, state and county rows (field names of the projection view)."""
    from visionhousing.engine.readouts import draw_share_words, mc_standard_error, share_percent

    c = pair_cells(five[a], five[b])
    sa = np.asarray(result.reforms[a].state_draws, dtype=float)
    sb = np.asarray(result.reforms[b].state_draws, dtype=float)
    s = pair_cells(sa, sb)
    b_more = np.mean(five[b] > five[a], axis=-1)
    ta, tb = result.reforms[a].title, result.reforms[b].title
    share = float(s["a_more"])
    state: dict[str, Any] = {
        "share": round(share, 4),
        "se": round(mc_standard_error(share, n), 4),
        "tie": round(float(s["tie"]), 4),
        "class": diff_class(share, float(np.mean(sb > sa)), scale),
        "p10": _r(s["p10"]),
        "p50": _r(s["p50"]),
        "p90": _r(s["p90"]),
        "shown": {
            "share": share_percent(share, n),
            "diff_p50": _signed(float(s["p50"])),
            "diff_range": f"{_signed(float(s['p10']))[:-6]} to {_signed(float(s['p90']))}",
            "text": f"{ta} adds more homes than {tb} {draw_share_words(share, n)}.",
        },
    }
    rows = []
    for i, f in enumerate(fips):
        row: dict[str, Any] = {
            "fips": f,
            "share": round(float(c["a_more"][i]), 4),
            "tie": round(float(c["tie"][i]), 4),
            "class": diff_class(float(c["a_more"][i]), float(b_more[i]), scale),
            "p10": _r(c["p10"][i]),
            "p50": _r(c["p50"][i]),
            "p90": _r(c["p90"][i]),
        }
        if not lean:
            row["shown"] = {
                "share": share_percent(float(c["a_more"][i]), n),
                "diff_p50": _signed(float(c["p50"][i])),
                "diff_range": f"{_signed(float(c['p10'][i]))[:-6]} to "
                f"{_signed(float(c['p90'][i]))}",
            }
        rows.append(row)
    return {"a": a, "b": b, "names": [ta, tb], "paired": True, "state": state, "counties": rows}


# ---------------------------------------------------------------- index


def _law_ticks(result: Result) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(reform starts, enacted laws in force later)`` from the run's contract and ledger."""
    ids = dict((result.contract.get("effective_dates") or {}).get("start_delay_ids") or {})
    ledger = None if result.draws_obj is None else result.draws_obj.ledger
    first = int((result.baseline_annual.years if result.baseline_annual else (2027,))[0])
    starts = []
    for key, pid in ids.items():
        try:
            delay = float(ledger[pid].central) if ledger is not None else None
        except KeyError:
            delay = None
        if delay is None:
            continue
        starts.append(
            {
                "reform": key,
                "ledger_id": pid,
                "start_delay_years": delay,
                "year": first + math.floor(delay),
                "text": f"in force from January 1, {first}"
                if delay == 0
                else f"starts {delay:g} years after January 1, {first}",
            }
        )
    policy = ((result.contract.get("vintages") or {}).get("policy")) or {}
    laws = [
        {
            "provision_id": str(e.get("provision_id")),
            "effective_date": str(e.get("effective_date")),
            "year": int(str(e.get("effective_date"))[:4]),
        }
        for e in policy.get("enacted_future_effective") or []
        if str(e.get("effective_date") or "")[:4].isdigit()
    ]
    return starts, laws


def _rule(result: Result) -> str | None:
    """The baseline rule the run used, when the run says (else no rule check)."""
    rc = getattr(result, "run_context", None)
    return getattr(getattr(rc, "baseline", None), "rule", None)


def index_payload(
    result: Result,
    models: Iterable[Mapping[str, Any]],
    *,
    pairs: bool,
    benchmarks_only: bool,
    cfg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """``ST/projection/index.json``: what the projection view can show.

    Args:
        result: Any saved run of the state (for the years, the contract and the ledger).
        models: ``{key, kind, name, file}`` of each saved scenario file.
        pairs: Whether ``pairs.json`` was saved.
        benchmarks_only: The state saved only the benchmark scenarios (size budget).
        cfg: The decision file (default: ``assumptions/decision.yaml``).
    """
    scale = projection_classes(cfg)
    starts, laws = _law_ticks(result)
    years = list(result.baseline_annual.years) if result.baseline_annual else []
    return {
        "schema": SCHEMA,
        "state": result.state,
        "as_of": result.as_of,
        "seed": result.seed,
        "draws": result.draws,
        "years": years,
        "models": [dict(m) for m in models],
        "views": {
            "baseline": BASELINE_NAME,
            "with": "With {name}",
            "added": "Added by {name}",
            "difference": "{a} vs {b}",
        },
        "pairs": PAIRS_FILE if pairs else None,
        "benchmarks_only": benchmarks_only,
        "starts": starts,
        "law_ticks": laws,
        "effective_rule": (result.contract.get("effective_dates") or {}).get("rule", ""),
        "classes": scale["classes"],
        "class_breaks": scale["breaks"],
        "class_diff": scale["diff"],
        "class_ids": scale["ids"],
        "rate_unit": PER_1000,
        "backtest": backtest_coverage(result.state, _rule(result)),
        "history": {"file": HISTORY_FILE, "carried_year": (years[0] - 1) if years else None},
        "note": (
            "Every number is the engine's (the run's yearly results); the browser computes "
            "none. Cumulative ranges come from each draw's running sum. How often county "
            "ranges caught the real result is the back-test's figure (How sure), not 80%."
        ),
    }
