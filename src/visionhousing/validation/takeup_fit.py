"""Take-up fitted to real places: California's ADU permits and six reformed cities.

Plain-language summary
----------------------
Two of the tool's most important numbers are judgement: the share of feasible
lots that add an ADU each year (ledger ``adu.takeup_feasible_annual``) and the
share of feasible lots redeveloped as 2-6 unit buildings each year
(``missing_middle.redevelopment_hazard_annual``). This module asks what those
numbers would be if they followed what real places did. The ADU fit becomes one
**new** ledger entry, used only by a named variant (``assumptions/variants.yaml``),
so it sits beside the benchmark as an alternative (an upper reference), never in
its place. The missing-middle fit is kept as evidence only (``use`` in the
settings): no ledger entry and no variant, because as registered its range would
show more missing middle than the benchmark while the record shows no rise. The
benchmark entries are never edited.

ADUs, from California's annual progress reports. For every California city
with at least 5,000 one-unit detached homes and a report in every year from
2022 to 2025 (years 3 to 6 after the 2020 state ADU laws), the rate ``r`` is
its mean yearly ADU permits per detached home. The reports count permits per
**home**; the ledger entry is take-up per **feasible lot** (legal, room on the
lot, and the numbers work). California's feasible share ``phi`` is not
measured, so it is **bounded**: at the top every lot is feasible (``phi = 1``,
the lowest take-up); at the bottom ``phi`` is the tool's own feasible share in
the Pennsylvania benchmark (the 10th percentile of its draws); the middle is
the geometric mean of the two. Then take-up = ``r / phi``:
low = 10th percentile of ``r`` / 1, middle = median ``r`` / middle ``phi``,
high = 90th percentile of ``r`` / bottom ``phi``. The percentiles are weighted
by detached homes (a lot in Los Angeles counts as much as a lot in a small
city). The range is a PERT shape, like the ledger's judgement entries.

A second, optional ADU variant adjusts for home values: across the same cities
it fits ``log r = a + b x log(median home value)`` by ridge regression (one
predictor; closed form in numpy), chooses the penalty by five folds grouped by
county (a spatial split), and applies the fit to a target state's own median
home value; a state below California's 5th percentile is refused ("outside
California's range").

Missing middle, from the six-city panel. The pre-registered retrospective
panel (Minneapolis, Saint Paul, Portland, Raleigh, Spokane, Arlington County)
gives the pooled change in permits for 2-4 unit buildings per 1,000 homes a
year after the reforms, against comparison cities: about zero, with a 90%
interval that includes zero. The bridge to a yearly rate per feasible lot is
``rate = D / (1000 x s x m)``: ``D`` the change per 1,000 homes, ``s`` the
feasible single-family lots per existing home (bounded the same way: 1 at the
top; the tool's own Pennsylvania urban tracts at the bottom) and ``m`` the
homes per 2-4 unit building (3 for the middle, 2 for the top). The low is 0
(a reform cannot unbuild homes). A pooled effect of about zero gives a middle
of about zero; the page says why the benchmark stays the headline.

Safeguards:

- Both rule blocks of ``assumptions/validation_takeup.yaml``
  (``takeup_fit_adu``, ``takeup_fit_mm``) are pre-registered: their
  fingerprints are in ``assumptions/preregistration.yaml`` and the study
  refuses to fit on a mismatch (:func:`check_preregistration`).
- Every bridge assumption is a printed line in the output file and on the page.
- The ledger entries in ``assumptions/parameters.yaml`` (the ADU entry in this
  edition) are written by this command between two marker lines
  (:func:`write_ledger_block`) and a test checks that the ledger equals the study
  output (:func:`ledger_mismatches`), so no number is typed by hand.
- Fitting uses numpy only.

Inputs: the California APR Table A2 and the Census lot counts already used by
the California study (:mod:`visionhousing.validation.apr_data`), one benchmark
run of the Pennsylvania ADU and missing-middle reforms (seed 0, 2,000 draws;
heavy: run it under the project's lock), and the retrospective panel's results
files (``assumptions/evidence/``). Output:
``assumptions/calibration/takeup_fit.yaml``.

Command: ``visionhousing validate-takeup`` (``--check`` compares the ledger
with the saved output and writes nothing).
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from visionhousing.ledger.loader import ROOT

__all__ = [
    "ADU_BLOCK",
    "LEDGER_PATH",
    "MARK_BEGIN",
    "MARK_END",
    "MM_BLOCK",
    "OUT_PATH",
    "SETTINGS_PATH",
    "add_parser",
    "adu_entry",
    "adu_share_draws",
    "build_document",
    "check_preregistration",
    "command",
    "cv_ridge",
    "engine_bounds",
    "entry_fields",
    "grouped_folds",
    "jurisdiction_rates",
    "ledger_block_text",
    "ledger_entries",
    "ledger_mismatches",
    "load_settings",
    "mm_entry",
    "mm_lots_per_home_draws",
    "outcome_space",
    "per_city_effects",
    "pooled_effect",
    "price_adjusted_entry",
    "price_adjusted_fit",
    "read_adu_rows",
    "ridge_fit",
    "significant",
    "weighted_quantile",
    "write_ledger_block",
    "write_results",
]

SETTINGS_PATH = ROOT / "assumptions" / "validation_takeup.yaml"
"""The study's settings (words class); holds the two pre-registered blocks."""

OUT_PATH = ROOT / "assumptions" / "calibration" / "takeup_fit.yaml"
"""The generated results file."""

LEDGER_PATH = ROOT / "assumptions" / "parameters.yaml"
"""The Assumption Ledger; the generated entries live between the markers below."""

ADU_BLOCK = "takeup_fit_adu"
MM_BLOCK = "takeup_fit_mm"
"""Names of the two pre-registered blocks (in the settings and the registry)."""

MARK_BEGIN = "  # >>> generated: takeup_fit (visionhousing validate-takeup; do not edit by hand)"
MARK_END = "  # <<< generated: takeup_fit"
"""Marker lines around the generated ledger entries (inside ``parameters:``)."""

ADU_VARIANT = "adu_takeup_ca_fit"
PRICE_VARIANT = "adu_takeup_ca_fit_price_adjusted"
MM_VARIANT = "missing_middle_takeup_retro_fit"
"""The named variants that swap the entries in (``assumptions/variants.yaml``)."""

STATEWIDE = "CALIFORNIA"

HEADER = (
    "Take-up fitted to real places (generated; do not edit).\n"
    "Written by `visionhousing validate-takeup` from the pre-registered blocks in\n"
    "assumptions/validation_takeup.yaml. Entries are used only by named variants; the\n"
    "missing-middle fit is evidence only (no entry, no variant). The benchmark\n"
    "entries adu.takeup_feasible_annual and missing_middle.redevelopment_hazard_annual\n"
    "are not changed. Method: docs/methods/takeup_fit.md."
)


# --------------------------------------------------------------------------- settings


def load_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/validation_takeup.yaml`` (or another file)."""
    p = Path(path) if path is not None else SETTINGS_PATH
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def check_preregistration(
    settings: Mapping[str, Any], registry: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Verify both rule blocks against their recorded fingerprints, before anything is fitted.

    Raises:
        visionhousing.validation.preregistration.PreregistrationError: a block is
            not registered or has changed.
    """
    from visionhousing.validation import preregistration as pr

    reg = registry if registry is not None else pr.load_registry(pr.REGISTRY_PATH)
    return [pr.verify(name, settings, reg) for name in (ADU_BLOCK, MM_BLOCK)]


# --------------------------------------------------------------------------- small helpers


def significant(value: float, digits: int) -> float:
    """``value`` rounded to ``digits`` significant digits (0 stays 0)."""
    v = float(value)
    if v == 0 or not math.isfinite(v):
        return v
    return float(f"{v:.{int(digits)}g}")


def weighted_quantile(values: Sequence[float], weights: Sequence[float], q: float) -> float:
    """The weighted lower inverse-CDF quantile.

    Sort the values; the ``q`` quantile is the smallest value whose cumulative
    share of the weights is at least ``q``. With equal weights it is the
    ordinary lower quantile (no interpolation).

    Raises:
        ValueError: No values, a negative weight, weights that sum to zero, or
            ``q`` outside 0..1.
    """
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    if v.size == 0 or v.shape != w.shape:
        raise ValueError("weighted_quantile needs values and weights of the same, non-zero length")
    if not 0.0 <= float(q) <= 1.0:
        raise ValueError(f"q must be between 0 and 1, got {q}")
    if np.any(w < 0) or not np.all(np.isfinite(w)) or float(w.sum()) <= 0:
        raise ValueError("weights must be finite, non-negative and not all zero")
    order = np.argsort(v, kind="stable")
    v, w = v[order], w[order]
    share = np.cumsum(w) / float(w.sum())
    i = int(np.searchsorted(share, float(q) - 1e-12, side="left"))
    return float(v[min(i, v.size - 1)])


def _dig(data: Any, path: Sequence[str]) -> Any:
    for key in path:
        data = data[key]
    return data


def _read_yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def entry_fields(
    low: float, central: float, high: float, *, digits: int, cap: float | None = None
) -> dict[str, Any]:
    """Round a fitted range and give it a ledger shape.

    PERT when ``low < high`` after rounding; ``fixed`` when they are equal.
    The rounded values keep ``low <= central <= high``.
    """
    vals = [float(low), float(central), float(high)]
    if cap is not None:
        vals = [min(v, float(cap)) for v in vals]
    lo, mid, hi = (significant(v, digits) for v in vals)
    mid = min(max(mid, lo), hi)
    if lo == hi:
        return {"central": lo, "low": lo, "high": lo, "shape": "fixed"}
    return {"central": mid, "low": lo, "high": hi, "shape": "pert"}


# --------------------------------------------------------------------------- ADU: the record


def read_adu_rows(path: Path | str, apr: Any) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Stream Table A2 once; keep ADU rows and the list of jurisdiction-years that reported.

    Only six columns are read. Returns ``(adu, reported)``:

    - ``adu``: one row per ADU row of the table, columns ``juris, year,
      unit_cat, bp_date, bp_units`` (the frame
      :func:`visionhousing.validation.california.adu_rates` counts);
    - ``reported``: one row per jurisdiction and year with at least one row of
      any unit category, with the jurisdiction's county (``juris, year,
      county``).
    """
    from visionhousing.validation.apr_data import _chunks, _dates, _ints, _text

    cols = ["JURIS_NAME", "CNTY_NAME", "YEAR", "UNIT_CAT", "BP_ISSUE_DT1", "NO_BUILDING_PERMITS"]
    adu_parts, seen = [], []
    for chunk in _chunks(path, cols, int(apr["chunk_rows"])):
        juris = _text(chunk["JURIS_NAME"]).str.upper()
        year = pd.to_numeric(chunk["YEAR"], errors="coerce")
        keep = year.between(apr.first_year, apr.last_year)
        county = _text(chunk.get("CNTY_NAME", pd.Series("", index=chunk.index))).str.upper()
        seen.append(
            pd.DataFrame(
                {"juris": juris[keep], "year": year[keep], "county": county[keep]}
            ).drop_duplicates()
        )
        cat = _text(chunk["UNIT_CAT"])
        is_adu = keep & (cat == "ADU")
        if is_adu.any():
            part = chunk[is_adu]
            adu_parts.append(
                pd.DataFrame(
                    {
                        "juris": juris[is_adu],
                        "year": year[is_adu].astype("int16"),
                        "unit_cat": cat[is_adu],
                        "bp_date": _dates(part["BP_ISSUE_DT1"], apr),
                        "bp_units": _ints(part["NO_BUILDING_PERMITS"]),
                    }
                )
            )
    adu = (
        pd.concat(adu_parts, ignore_index=True)
        if adu_parts
        else pd.DataFrame(columns=["juris", "year", "unit_cat", "bp_date", "bp_units"])
    )
    reported = (
        pd.concat(seen, ignore_index=True).drop_duplicates()
        if seen
        else pd.DataFrame(columns=["juris", "year", "county"])
    )
    reported["year"] = reported["year"].astype(int)
    return adu, reported


def jurisdiction_rates(
    adu: pd.DataFrame,
    reported: pd.DataFrame,
    lots: pd.DataFrame,
    apr: Any,
    block: Mapping[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """One row per jurisdiction kept by the block's rules, with its rate ``r`` per home.

    Counts use the California study's own rule (:func:`california.adu_rates`).
    A city with no ADU row in the years but a report in every year has rate 0.

    Returns:
        ``(table, counts)``: columns ``juris, county, lots, permits_<year>...,
        rate`` (ADU permits per detached home per year, a share), and how many
        jurisdictions each rule kept or dropped.
    """
    from visionhousing.validation.california import adu_rates

    years = [int(y) for y in block["years"]]
    rule = block["jurisdictions"]
    per_year = adu_rates(adu, lots, apr)
    per_year = per_year[per_year["year"].isin(years)]
    den = lots[lots["incorporated"] & (lots["level"] == "place")].drop_duplicates(
        "juris", keep=False
    )
    excluded = {str(x).upper() for x in rule.get("exclude", [])}
    den = den[~den["juris"].isin(excluded)]
    big = den[den["lots"] >= float(rule["min_detached_homes"])][["juris", "lots"]]
    rep = reported[reported["year"].isin(years)]
    n_years = rep.groupby("juris")["year"].nunique()
    full = set(n_years[n_years >= len(years)].index)
    county = (
        reported.assign(county=reported["county"].astype(str))
        .groupby("juris")["county"]
        .agg(lambda s: s.value_counts().index[0] if len(s) else "")
    )
    counts = {
        "places_with_lots": len(den),
        "with_min_detached_homes": len(big),
        "dropped_missing_report": len(big[~big["juris"].isin(full)]),
    }
    big = big[big["juris"].isin(full)].copy()
    wide = per_year.pivot_table(
        index="juris", columns="year", values="adu_permits", aggfunc="sum", fill_value=0
    )
    for y in years:
        col = f"permits_{y}"
        big[col] = big["juris"].map(wide[y] if y in wide.columns else {}).fillna(0).astype(int)
    permits = big[[f"permits_{y}" for y in years]].to_numpy(dtype=float)
    big["rate"] = permits.mean(axis=1) / big["lots"].to_numpy(dtype=float)
    big["county"] = big["juris"].map(county).fillna("")
    counts["kept"] = len(big)
    counts["zero_rate"] = int((big["rate"] <= 0).sum())
    out = big.sort_values("lots", ascending=False).reset_index(drop=True)
    return out, counts


def statewide_rates(adu: pd.DataFrame, lots: pd.DataFrame, apr: Any) -> dict[int, float]:
    """California's statewide ADU permits per 1,000 detached homes by year (the check row)."""
    from visionhousing.validation.california import adu_rates

    r = adu_rates(adu, lots, apr)
    r = r[r["juris"] == STATEWIDE]
    return {int(y): round(float(v), 3) for y, v in zip(r["year"], r["per_1000_lots"], strict=True)}


# --------------------------------------------------------------------------- engine bounds


def adu_share_draws(outcome: Any) -> np.ndarray:
    """Per draw: the state's feasible ADU lots / eligible lots (sums over tracts)."""
    stages = outcome.result.detail.stages
    eligible = np.asarray(stages["eligible"], dtype=float).sum(axis=1)
    feasible = np.asarray(stages["feasible"], dtype=float).sum(axis=1)
    return np.where(eligible > 0, feasible / np.where(eligible > 0, eligible, 1.0), 0.0)


def mm_lots_per_home_draws(outcome: Any, tracts: pd.DataFrame, area_type: str) -> np.ndarray:
    """Per draw: feasible missing-middle lots in ``area_type`` tracts / all homes there.

    Raises:
        ValueError: No tract of that area type, or no homes in them.
    """
    detail = outcome.result.detail
    geo = pd.Index(tracts["geoid"].astype(str))
    idx = geo.get_indexer(np.asarray(detail.geoids).astype(str))
    if np.any(idx < 0):
        raise ValueError("the run's tracts are not all in the tract table")
    kind = tracts["area_type"].astype(str).to_numpy()[idx]
    mask = kind == str(area_type)
    homes = float(np.nansum(tracts["housing_units"].to_numpy(dtype=float)[idx][mask]))
    if not mask.any() or homes <= 0:
        raise ValueError(f"no {area_type} tracts with homes in this state")
    feasible = np.asarray(detail.stages["feasible"], dtype=float)[:, mask].sum(axis=1)
    return feasible / homes


def _quantiles(draws: np.ndarray) -> dict[str, float]:
    return {f"p{int(q)}": float(np.percentile(draws, q)) for q in (10, 50, 90)}


def engine_bounds(
    settings: Mapping[str, Any],
    *,
    context: Any = None,
    run_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run the named benchmark once and read both low bounds from its draws.

    The ADU low bound is the block's quantile (10th percentile) of the per-draw
    feasible share; the missing-middle low bound is the same quantile of the
    per-draw feasible lots per home in the block's area type. Both blocks must
    name the same state, seed and draws (one run).

    Heavy for a real state (one benchmark run of two reforms): run under the lock.
    """
    from visionhousing.engine.context import load_context

    a = settings[ADU_BLOCK]["feasible_share"]["low_bound"]
    m = settings[MM_BLOCK]["lots_per_home"]["low_bound"]
    run_key = (str(a["state"]), int(a["seed"]), int(a["draws"]))
    if run_key != (str(m["state"]), int(m["seed"]), int(m["draws"])):
        raise ValueError("both low bounds must come from the same benchmark run")
    state, seed, draws = run_key
    if run_fn is None:
        from visionhousing.engine import run as run_fn  # type: ignore[no-redef]
    ctx = context if context is not None else load_context(state)
    res = run_fn(
        state,
        [a["reform"], m["reform"]],
        None,
        seed=seed,
        draws=draws,
        context=ctx,
        use_cache=False,
    )
    adu = adu_share_draws(res.reforms[a["reform"]])
    mm = mm_lots_per_home_draws(res.reforms[m["reform"]], ctx.tracts, str(m["area_type"]))
    return {
        "run": {
            "state": state,
            "seed": seed,
            "draws": draws,
            "reforms": [a["reform"], m["reform"]],
            "hashes": {k: str(getattr(res.hashes, k, "")) for k in ("code", "data", "assumptions")},
        },
        "adu_feasible_share": {
            **_quantiles(adu),
            "used": float(np.quantile(adu, float(a["quantile"]))),
            "quantile": float(a["quantile"]),
            "formula": "per draw: state feasible lots / state eligible lots; then the quantile",
        },
        "mm_lots_per_home": {
            **_quantiles(mm),
            "used": float(np.quantile(mm, float(m["quantile"]))),
            "quantile": float(m["quantile"]),
            "area_type": str(m["area_type"]),
            "formula": f"per draw: feasible lots in {m['area_type']} tracts / all homes in "
            f"{m['area_type']} tracts; then the quantile",
        },
        "outcome_space": outcome_space(
            res.reforms[a["reform"]], res.reforms[m["reform"]], ctx.tracts, str(m["area_type"])
        ),
    }


def outcome_space(adu: Any, mm: Any, tracts: pd.DataFrame, area_type: str) -> dict[str, Any]:
    """The benchmark's own pace in the records' units (descriptive; not part of any fit).

    Per draw, then the 10th, 50th and 90th percentiles: new homes in 2-6 unit buildings
    per 1,000 existing homes a year (statewide and in ``area_type`` tracts), to set
    beside the six cities' change in 2-4 unit permits per 1,000 homes a year; and ADU
    homes authorized per 1,000 eligible lots a year, to set beside California's
    permits per 1,000 detached homes.
    """
    det_m, det_a = mm.result.detail, adu.result.detail
    geo = pd.Index(tracts["geoid"].astype(str))
    idx = geo.get_indexer(np.asarray(det_m.geoids).astype(str))
    homes = tracts["housing_units"].to_numpy(dtype=float)[idx]
    here = tracts["area_type"].astype(str).to_numpy()[idx] == area_type
    units = np.asarray(det_m.stages["units"], dtype=float)
    years_m, years_a = len(det_m.years), len(det_a.years)
    built = np.asarray(det_a.stages["built"], dtype=float).sum(axis=1)
    eligible = np.asarray(det_a.stages["eligible"], dtype=float).sum(axis=1)
    return {
        "mm_units_2_6_per_1000_homes_per_year_state": _quantiles(
            units.sum(axis=1) / float(np.nansum(homes)) * 1000 / years_m
        ),
        f"mm_units_2_6_per_1000_homes_per_year_{area_type}": _quantiles(
            units[:, here].sum(axis=1) / float(np.nansum(homes[here])) * 1000 / years_m
        ),
        "adu_built_per_1000_eligible_lots_per_year": _quantiles(
            built / np.where(eligible > 0, eligible, 1.0) * 1000 / years_a
        ),
        "note": "descriptive: the benchmark in the records' units; not used by any fit",
    }


# --------------------------------------------------------------------------- ADU: the fit


def adu_entry(rates: pd.DataFrame, phi_low: float, block: Mapping[str, Any]) -> dict[str, Any]:
    """The fitted ADU take-up entry from the jurisdiction rates and the bounded feasible share.

    Returns:
        ``{"rate_quantiles", "rate_quantiles_unweighted", "feasible_share",
        "entry", "formula"}``.
    """
    if rates.empty:
        raise ValueError("no jurisdiction passed the rules; nothing to fit")
    phi_high = float(block["feasible_share"]["high_bound"])
    phi_low = float(phi_low)
    if not 0 < phi_low <= phi_high:
        raise ValueError(f"need 0 < low feasible share <= high bound, got {phi_low}, {phi_high}")
    phi_mid = math.sqrt(phi_low * phi_high)
    r = rates["rate"].to_numpy(dtype=float)
    w = rates["lots"].to_numpy(dtype=float)
    qs = {k: float(v) for k, v in block["quantiles"].items()}
    q = {k: weighted_quantile(r, w, v) for k, v in qs.items()}
    plain = {k: float(np.quantile(r, v)) for k, v in qs.items()}
    raw = {
        "low": q["low"] / phi_high,
        "central": q["central"] / phi_mid,
        "high": q["high"] / phi_low,
    }
    cap = block["entry"].get("cap")
    fields = entry_fields(
        raw["low"], raw["central"], raw["high"], digits=int(block["significant_digits"]), cap=cap
    )
    return {
        "rate_quantiles": q,
        "rate_quantiles_unweighted": plain,
        "feasible_share": {"low": phi_low, "middle": phi_mid, "high": phi_high},
        "unrounded": raw,
        "entry": fields,
        "formula": "low = weighted 10th percentile of r / 1; central = weighted median of r / "
        "geometric mean of the bounds; high = weighted 90th percentile of r / low bound",
    }


# --------------------------------------------------------------------------- ADU: price-adjusted


def grouped_folds(groups: Sequence[str], k: int, seed: int) -> np.ndarray:
    """Fold number of each row: whole groups are dealt to ``k`` folds by a seeded shuffle.

    The sorted distinct groups are shuffled with
    ``numpy.random.default_rng(seed).permutation``; the i-th group of the
    shuffle goes to fold ``i mod k``.
    """
    g = np.asarray([str(x) for x in groups])
    names = np.array(sorted(set(g.tolist())))
    order = np.random.default_rng(int(seed)).permutation(len(names))
    fold_of = {str(names[j]): i % int(k) for i, j in enumerate(order)}
    return np.array([fold_of[x] for x in g], dtype=int)


def ridge_fit(x: np.ndarray, y: np.ndarray, lam: float) -> tuple[float, float, float, float]:
    """Ridge regression of ``y`` on one standardised predictor; the intercept is not penalised.

    Minimises ``sum (y - a - b z)^2 + lam b^2`` with ``z = (x - mean) / sd``.
    Closed form: ``b = sum(z y_c) / (sum z^2 + lam)``, ``a = mean y``.

    Returns:
        ``(a, b, mean x, sd x)``; predict with ``a + b (x - mean) / sd``.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mu, sd = float(x.mean()), float(x.std())
    if sd <= 0:
        return float(y.mean()), 0.0, mu, 1.0
    z = (x - mu) / sd
    b = float(z @ (y - y.mean())) / (float(z @ z) + float(lam))
    return float(y.mean()), b, mu, sd


def _predict(model: tuple[float, float, float, float], x: np.ndarray) -> np.ndarray:
    a, b, mu, sd = model
    return a + b * (np.asarray(x, dtype=float) - mu) / sd


def cv_ridge(
    x: np.ndarray, y: np.ndarray, groups: Sequence[str], grid: Sequence[float], k: int, seed: int
) -> dict[str, Any]:
    """Choose the ridge penalty by ``k`` group folds; return the scores and out-of-fold residuals.

    The predictor is standardised inside each training fold (no peeking at the
    held-out fold). The lowest mean squared out-of-fold error wins; a tie goes
    to the larger penalty.
    """
    folds = grouped_folds(groups, k, seed)
    scores, resid = {}, {}
    for lam in grid:
        e = np.empty(len(y))
        for f in range(int(k)):
            test = folds == f
            if not test.any():
                continue
            model = ridge_fit(x[~test], y[~test], lam)
            e[test] = y[test] - _predict(model, x[test])
        scores[float(lam)] = float(np.mean(e**2))
        resid[float(lam)] = e
    best = min(scores.values())
    chosen = max(lam for lam, s in scores.items() if s <= best + 1e-12)
    return {"scores": scores, "lambda": chosen, "residuals": resid[chosen], "folds": folds}


def price_adjusted_fit(
    rates: pd.DataFrame, values: Mapping[str, float], block: Mapping[str, Any]
) -> dict[str, Any]:
    """Fit ``log r`` on ``log(median home value)`` across the kept cities.

    Args:
        rates: The table from :func:`jurisdiction_rates` (needs ``juris``,
            ``county``, ``rate``).
        values: Median value of owner-occupied homes by jurisdiction (APR spelling).
        block: ``takeup_fit_adu["price_adjusted"]``.
    """
    df = rates.assign(value=rates["juris"].map(values))
    df = df[(df["rate"] > 0) & (df["value"] > 0)]
    if len(df) < 2 * int(block["folds"]):
        raise ValueError("too few cities with a rate and a home value to fit")
    x = np.log(df["value"].to_numpy(dtype=float))
    y = np.log(df["rate"].to_numpy(dtype=float))
    cv = cv_ridge(
        x, y, df["county"].tolist(), block["lambda_grid"], block["folds"], block["fold_seed"]
    )
    model = ridge_fit(x, y, cv["lambda"])
    return {
        "places": len(df),
        "left_out_zero_rate": int((rates["rate"] <= 0).sum()),
        "left_out_no_value": int(rates["juris"].map(values).isna().sum()),
        "lambda": cv["lambda"],
        "cv_mse": cv["scores"],
        "intercept": model[0],
        "slope_per_sd": model[1],
        "x_mean": model[2],
        "x_sd": model[3],
        "slope_per_log_value": model[1] / model[3],
        "residual_q10": float(np.quantile(cv["residuals"], 0.10)),
        "residual_q90": float(np.quantile(cv["residuals"], 0.90)),
        "refuse_below_value": float(np.exp(np.quantile(x, float(block["refuse_below"])))),
        "value_range": [float(np.exp(x.min())), float(np.exp(x.max()))],
    }


def price_adjusted_entry(
    fit: Mapping[str, Any], state_value: float, phi: Mapping[str, float], block: Mapping[str, Any]
) -> dict[str, Any]:
    """The price-adjusted entry for one state, or a refusal below California's range."""
    if float(state_value) < float(fit["refuse_below_value"]):
        return {
            "status": "refused",
            "state_value": float(state_value),
            "text": "outside California's range",
        }
    model = (fit["intercept"], fit["slope_per_sd"], fit["x_mean"], fit["x_sd"])
    pred = float(_predict(model, np.array([math.log(float(state_value))]))[0])
    raw = {
        "low": math.exp(pred + fit["residual_q10"]) / phi["high"],
        "central": math.exp(pred) / phi["middle"],
        "high": math.exp(pred + fit["residual_q90"]) / phi["low"],
    }
    entry = entry_fields(
        raw["low"],
        raw["central"],
        raw["high"],
        digits=int(block["significant_digits"]),
        cap=block["entry"].get("cap"),
    )
    return {
        "status": "fitted",
        "state_value": float(state_value),
        "predicted_rate": math.exp(pred),
        "unrounded": raw,
        "entry": entry,
    }


# --------------------------------------------------------------------------- missing middle


def pooled_effect(root: Path, spec: Mapping[str, Any], fields: Mapping[str, str]) -> dict[str, Any]:
    """The pooled 2-4 unit effect named by ``spec`` (point and 90% interval)."""
    data = _dig(_read_yaml(Path(root) / spec["file"]), spec["path"])
    point = float(data[fields["point"]])
    lo, hi = (float(v) for v in data[fields["interval"]])
    return {
        "label": spec["label"],
        "file": spec["file"],
        "point": point,
        "interval": [lo, hi],
        "comparisons": data.get("comparisons"),
        "treated": data.get("treated"),
        "includes_zero": lo <= 0 <= hi,
    }


def per_city_effects(root: Path, spec: Mapping[str, Any], outcome: str) -> list[dict[str, Any]]:
    """Each case's own effect on the outcome (point and interval), with its city name."""
    cases = _dig(_read_yaml(Path(root) / spec["file"]), spec["path"])
    design = _read_yaml(Path(root) / "assumptions" / "evidence" / "retro_design.yaml")
    names = {c["record"]: c["name"] for c in design.get("cases", [])}
    out = []
    for record, by_outcome in cases.items():
        e = by_outcome.get(outcome)
        if not e:
            continue
        out.append(
            {
                "record": record,
                "name": names.get(record, record),
                "g": e.get("g"),
                "post_years": e.get("post_years"),
                "point": float(e["att"]),
                "interval": [float(v) for v in e["ci"]],
                "identification": e.get("identification"),
            }
        )
    return out


def _mm_raw(point: float, top: float, s: Mapping[str, float], m: Mapping[str, float]) -> dict:
    return {
        "low": 0.0,
        "central": max(0.0, point) / (1000.0 * s["middle"] * float(m["central"])),
        "high": max(0.0, top) / (1000.0 * s["low"] * float(m["high"])),
    }


def mm_entry(
    primary: Mapping[str, Any],
    sensitivity: Mapping[str, Any] | None,
    cities: Sequence[Mapping[str, Any]],
    s_low: float,
    block: Mapping[str, Any],
) -> dict[str, Any]:
    """The fitted missing-middle entry, the sensitivity pool and the per-city table."""
    s_high = float(block["lots_per_home"]["high_bound"])
    s_low = float(s_low)
    if not 0 < s_low <= s_high:
        raise ValueError(f"need 0 < low lots per home <= high bound, got {s_low}, {s_high}")
    s = {"low": s_low, "middle": math.sqrt(s_low * s_high), "high": s_high}
    m = block["homes_per_project"]
    digits = int(block["significant_digits"])

    def fit(effect: Mapping[str, Any]) -> dict[str, Any]:
        raw = _mm_raw(effect["point"], effect["interval"][1], s, m)
        return {
            "unrounded": raw,
            "entry": entry_fields(raw["low"], raw["central"], raw["high"], digits=digits),
        }

    main = fit(primary)
    table = []
    for c in cities:
        r = _mm_raw(c["point"], c["interval"][1], s, m)
        table.append(
            {
                "name": c["name"],
                "record": c["record"],
                "point": c["point"],
                "interval": c["interval"],
                "implied_central": significant(r["central"], digits),
                "implied_high": significant(r["high"], digits),
            }
        )
    return {
        "lots_per_home": s,
        "homes_per_project": dict(m),
        "primary": {**dict(primary), **main},
        "sensitivity": None if sensitivity is None else {**dict(sensitivity), **fit(sensitivity)},
        "per_city": table,
        "entry": main["entry"],
        "formula": "rate = max(0, change per 1,000 homes) / (1000 x lots per home x homes per "
        "building); low 0; central uses the middle lots per home and 3 homes; high uses the "
        "interval top, the low lots per home and 2 homes",
    }


# --------------------------------------------------------------------------- document


def _fmt_share(x: float) -> str:
    return f"{significant(x, 3):g}"


def _source(source_id: str, *, manifest: Mapping[str, str] | None = None, **url: Any) -> dict:
    from visionhousing.data.registry import get_source

    src = get_source(source_id)
    try:
        link = src.url(**url)
    except (KeyError, ValueError, TypeError):
        # A per-file pattern (for example one file per region and year): cite its folder.
        link = src.url_pattern.split("{", 1)[0].rsplit("/", 1)[0] + "/"
    out = {"id": src.id, "citation": f"{src.publisher}, {src.name}", "url": link}
    if manifest and manifest.get(source_id):
        out["accessed"] = manifest[source_id]
    return out


def manifest_dates(path: Path | None = None) -> dict[str, str]:
    """Earliest access date (YYYY-MM-DD) of each source id in ``data/manifest.json``."""
    import json

    p = Path(path) if path is not None else ROOT / "data" / "manifest.json"
    if not p.is_file():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for e in data.get("entries", []):
        day = str(e.get("accessed", ""))[:10]
        if e.get("id") and day and (e["id"] not in out or day < out[e["id"]]):
            out[e["id"]] = day
    return out


def uses_variant(settings: Mapping[str, Any], fit: str) -> bool:
    """Does the fit ``adu`` or ``mm`` become a ledger entry and a variant (``use`` in the settings)?

    Without a ``use`` block both do (the registered default). This edition's settings keep
    the missing-middle fit as evidence only.
    """
    return str((settings.get("use") or {}).get(fit, "variant")) == "variant"


def _outcome_line(settings: Mapping[str, Any], bounds: Mapping[str, Any], mm: Mapping[str, Any]):
    """The record in its own units beside the benchmark's pace (words from the settings)."""
    template = (settings.get("words", {}).get("mm") or {}).get("outcome_space")
    space = (bounds.get("outcome_space") or {}).get("mm_units_2_6_per_1000_homes_per_year_state")
    primary = mm.get("primary") or {}
    if not template or not space or "point" not in primary:
        return None
    lo, hi = (float(v) for v in primary["interval"])
    inside = lo <= space["p10"] and space["p90"] <= hi
    where = "inside" if inside else ("partly inside" if space["p50"] <= hi else "above")
    # "Inside" alone reads as support: when the interval holds zero too, say how wide it is.
    wide = ""
    wide_words = (settings.get("words", {}).get("mm") or {}).get("outcome_wide")
    if wide_words and lo <= 0.0 <= hi and float(space["p50"]) > 0:
        wide = str(wide_words).format(times=f"{hi / float(space['p50']):.0f}")
    return str(template).format(
        bench_p50=_fmt_share(space["p50"]),
        bench_p10=_fmt_share(space["p10"]),
        bench_p90=_fmt_share(space["p90"]),
        point=f"{float(primary['point']):+.4f}",
        low=f"{lo:+.3f}",
        high=f"{hi:+.3f}",
        where=where,
        wide=wide,
    )


def build_document(
    settings: Mapping[str, Any],
    *,
    prereg: Sequence[Mapping[str, Any]],
    bounds: Mapping[str, Any],
    adu_rates_table: pd.DataFrame,
    adu_counts: Mapping[str, Any],
    statewide: Mapping[int, float],
    mm: Mapping[str, Any],
    price: Mapping[str, Any] | None = None,
    as_of: str | None = None,
    sources: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Put every part of the study into the one generated file."""
    a = settings[ADU_BLOCK]
    b = settings[MM_BLOCK]
    words = settings.get("words", {})
    adu = adu_entry(adu_rates_table, bounds["adu_feasible_share"]["used"], a)
    phi = adu["feasible_share"]
    s = mm.get("lots_per_home") or {"low": float("nan"), "middle": float("nan")}
    mm_variant = uses_variant(settings, "mm") and "entry" in mm
    mm_top = (mm.get("entry") or {}).get("high")
    fill = {
        "n": adu_counts["kept"],
        "min_homes": f"{int(a['jurisdictions']['min_detached_homes']):,}",
        "phi_low": _fmt_share(phi["low"]),
        "phi_mid": _fmt_share(phi["middle"]),
        "s_low": _fmt_share(s["low"]),
        "s_mid": _fmt_share(s["middle"]),
        "mm_top": _fmt_share(mm_top) if mm_top is not None else "not computed",
        # a tiny share in words: "1 in 940,000" (two significant digits)
        "s_low_inv": f"{significant(1.0 / s['low'], 2):,.0f}" if s["low"] > 0 else "none",
    }
    top = adu_rates_table.head(10)
    doc: dict[str, Any] = {
        "version": 1,
        "id": "takeup_fit_2026_12",
        "label": "Take-up fitted to real places: California ADU permits and six reformed cities",
        "status": "fitted; the ADU entry is used only by a named variant; the missing-middle "
        "fit is evidence only; the benchmark entries are unchanged",
        "parameters": [a["ledger_id"]]
        + ([b["ledger_id"]] if mm_variant else [])
        + ([a["price_adjusted"]["ledger_id"]] if price else []),
        "provenance": {
            "summary": "ADU take-up per feasible lot from California permits per detached home "
            "(2022-2025) over a bounded feasible share; missing-middle redevelopment rate from "
            "the six-city panel's pooled 2-4 unit effect over bounded lots per home.",
            "measured_on": as_of or date.today().isoformat(),
            "generated_by": "visionhousing validate-takeup",
            "method": "docs/methods/takeup_fit.md",
            "settings": "assumptions/validation_takeup.yaml",
            "sources": list(sources),
        },
        "preregistration": [dict(p) for p in prereg],
        "engine_bounds": dict(bounds),
        "adu": {
            "ledger_id": a["ledger_id"],
            "variant": ADU_VARIANT,
            "years": [int(y) for y in a["years"]],
            "jurisdictions": dict(adu_counts),
            "statewide_per_1000_by_year": {int(k): v for k, v in statewide.items()},
            "largest_cities": [
                {"juris": r.juris, "detached_homes": int(r.lots), "rate": float(r.rate)}
                for r in top.itertuples()
            ],
            **adu,
            "bridge": [str(t).format(**fill) for t in words.get("adu", {}).get("bridge", [])],
        },
        "missing_middle": {
            "ledger_id": b["ledger_id"] if mm_variant else None,
            "variant": MM_VARIANT if mm_variant else None,
            "use": "variant" if mm_variant else "evidence only",
            "use_reason": None
            if mm_variant
            else " ".join(
                str((settings.get("use") or {}).get("mm_reason") or "").format(**fill).split()
            )
            or None,
            "outcome": b["outcome"],
            "outcome_space": _outcome_line(settings, bounds, mm),
            **dict(mm),
            "bridge": [str(t).format(**fill) for t in words.get("mm", {}).get("bridge", [])],
            "reasons": list(words.get("mm", {}).get("reasons", [])),
        },
        "price_adjusted": dict(price) if price else {"status": "not fitted"},
        "entries": {a["ledger_id"]: adu["entry"]},
    }
    if mm_variant:
        doc["entries"][b["ledger_id"]] = mm["entry"]
    if price and price.get("pooled_entry"):
        doc["entries"][a["price_adjusted"]["ledger_id"]] = price["pooled_entry"]
    return doc


class _Dumper(yaml.SafeDumper):
    """Block style, keys in insertion order."""


def write_results(doc: Mapping[str, Any], path: Path | None = None) -> Path:
    """Write the generated file with its header (temporary name, then one rename)."""
    p = Path(path) if path is not None else OUT_PATH
    text = "\n".join(f"# {line}" if line else "#" for line in HEADER.splitlines()) + "\n\n"
    text += yaml.dump(_plain(doc), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)
    return p


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k) if not isinstance(k, int) else k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, float):
        return float(f"{value:.6g}")
    return value


# --------------------------------------------------------------------------- ledger block


def ledger_entries(doc: Mapping[str, Any], settings: Mapping[str, Any]) -> dict[str, dict]:
    """The full ledger entries (label, range, source, rationale...) the study writes."""
    words = settings.get("words", {})
    a, b = settings[ADU_BLOCK], settings[MM_BLOCK]
    srcs = {s["id"]: s for s in doc["provenance"]["sources"]}
    adu, mm = doc["adu"], doc["missing_middle"]
    q, phi = adu["rate_quantiles"], adu["feasible_share"]
    out: dict[str, dict] = {}
    out[a["ledger_id"]] = {
        "label": words["adu"]["label"],
        "unit": "share per year",
        **adu["entry"],
        "kind": "calibrated",
        "source": [srcs[k] for k in ("hcd_apr_table_a2", "acs5_profile_tables") if k in srcs],
        "rationale": (
            f"Fitted by visionhousing validate-takeup (assumptions/calibration/takeup_fit.yaml). "
            f"California cities with at least {int(a['jurisdictions']['min_detached_homes']):,} "
            f"one-unit detached homes and a report in every year ({adu['jurisdictions']['kept']} "
            f"cities) issued ADU permits at {_fmt_share(q['low'])}, {_fmt_share(q['central'])} "
            f"and {_fmt_share(q['high'])} a year per detached home in 2022-2025 (10th, 50th and "
            f"90th percentiles, weighted by detached homes). Take-up per feasible lot = that rate "
            f"/ the feasible share, which is bounded, not measured: 1 for the low, "
            f"{_fmt_share(phi['middle'])} for the middle and {_fmt_share(phi['low'])} (the tool's "
            f"own Pennsylvania share, 10th percentile of its draws) for the high. California pairs "
            f"strong state law with very high rents, so this is an upper reference. Used only by "
            f"the variant '{ADU_VARIANT}'."
        ),
        "used_by": ["adu"],
        "revisit": "Re-run visionhousing validate-takeup when the reports add a year.",
        "status": "sourced",
    }
    if b["ledger_id"] not in doc.get("entries", {}):
        return out  # the missing-middle fit is evidence only: no ledger entry
    p = mm["primary"]
    s = mm["lots_per_home"]
    out[b["ledger_id"]] = {
        "label": words["mm"]["label"],
        "unit": "share per year",
        **mm["entry"],
        "kind": "calibrated",
        "source": [srcs[k] for k in ("bps_place_annual", "acs5_summary_file") if k in srcs],
        "rationale": (
            f"Fitted by visionhousing validate-takeup (assumptions/calibration/takeup_fit.yaml) "
            f"from the pre-registered six-city panel (assumptions/evidence/"
            f"retro_audit_results.yaml, {p['label']}): permits for 2-4 unit buildings changed by "
            f"{p['point']:+.3f} per 1,000 homes a year (90% interval {p['interval'][0]:+.2f} to "
            f"{p['interval'][1]:+.2f}). Rate = change / (1,000 x feasible single-family lots per "
            f"home x homes per building); lots per home bounded between {_fmt_share(s['low'])} "
            f"(the tool's own Pennsylvania urban tracts, 10th percentile of its draws) and 1; 3 "
            f"homes per building for the middle, 2 for the high; never below 0. Used only by the "
            f"variant '{MM_VARIANT}'."
        ),
        "used_by": ["missing_middle"],
        "revisit": "Re-run visionhousing validate-takeup when the panel adds a year or a city.",
        "status": "sourced",
    }
    price_id = a["price_adjusted"]["ledger_id"]
    if price_id in doc.get("entries", {}):
        out[price_id] = {
            **out[a["ledger_id"]],
            **doc["entries"][price_id],
            "label": words["adu"]["label"].replace(
                "(variant)", "adjusted for home values (variant)"
            ),
            "rationale": (
                "Fitted by visionhousing validate-takeup: California's ADU permit rate predicted "
                "from the median home value by ridge regression (five county-grouped folds), "
                "over the same bounded feasible share. The national entry holds the pooled fit; "
                f"each state's own value is in assumptions/calibration/takeup_fit.yaml. Used only "
                f"by the variant '{PRICE_VARIANT}'."
            ),
        }
    return out


def _yaml_entry(pid: str, e: Mapping[str, Any]) -> str:
    def q(text: str) -> str:
        return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = [f"  {pid}:", f"    label: {q(e['label'])}", f"    unit: {q(e['unit'])}"]
    for k in ("central", "low", "high"):
        # Positional notation, so YAML always reads a number (PyYAML reads "4e-05" as text).
        lines.append(f"    {k}: {np.format_float_positional(float(e[k]), trim='-')}")
    lines += [f"    shape: {e['shape']}", f"    kind: {e['kind']}"]
    if e["source"]:
        lines.append("    source:")
        for s in e["source"]:
            lines.append(f"      - id: {s['id']}")
            lines.append(f"        citation: {q(s['citation'])}")
            lines.append(f"        url: {s['url']}")
            if s.get("accessed"):
                lines.append(f"        accessed: {s['accessed']}")
    else:
        lines.append("    source: []")
    lines.append("    rationale: >-")
    words, row = str(e["rationale"]).split(), "     "
    for w in words:
        if len(row) + 1 + len(w) > 92:
            lines.append(row)
            row = "     "
        row += " " + w
    lines.append(row)
    lines.append(f"    used_by: [{', '.join(e['used_by'])}]")
    lines.append(f"    revisit: {q(e['revisit'])}")
    lines.append(f"    status: {e['status']}")
    return "\n".join(lines)


def ledger_block_text(entries: Mapping[str, Mapping[str, Any]]) -> str:
    """The generated block, marker lines included."""
    body = "\n\n".join(_yaml_entry(pid, e) for pid, e in entries.items())
    return f"{MARK_BEGIN}\n\n{body}\n\n{MARK_END}\n"


def write_ledger_block(text: str, path: Path | None = None) -> Path:
    """Put the block between the markers of the ledger file (append it at the end the first time).

    The file must end inside the ``parameters:`` mapping (it does: every
    entry is indented under it), so an appended block stays inside it.
    """
    p = Path(path) if path is not None else LEDGER_PATH
    old = p.read_text(encoding="utf-8")
    if MARK_BEGIN in old:
        head, rest = old.split(MARK_BEGIN, 1)
        if MARK_END not in rest:
            raise ValueError(f"{p}: begin marker without end marker")
        tail = rest.split(MARK_END, 1)[1].lstrip("\n")
        new = head + text + (("\n" + tail) if tail else "")
    else:
        new = old.rstrip("\n") + "\n\n" + text
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(new, encoding="utf-8")
    tmp.replace(p)
    return p


def ledger_mismatches(ledger: Any, doc: Mapping[str, Any]) -> list[str]:
    """Entries whose range differs from the study output (empty when the ledger agrees)."""
    out = []
    for pid, want in (doc.get("entries") or {}).items():
        if pid not in ledger:
            out.append(f"{pid}: not in the ledger")
            continue
        p = ledger[pid]
        for k in ("central", "low", "high", "shape"):
            got = getattr(p, k)
            if (float(got) != float(want[k])) if k != "shape" else (got != want[k]):
                out.append(f"{pid}.{k}: ledger {got}, study {want[k]}")
    return out


# --------------------------------------------------------------------------- command


def add_parser(sub: Any) -> None:
    """Add ``validate-takeup`` to the command line."""
    p = sub.add_parser(
        "validate-takeup",
        help="Fit ADU and missing-middle take-up to real places (new entries; variants only)",
    )
    p.add_argument("--raw", type=Path, default=Path("data/raw"), help="download cache folder")
    p.add_argument("--out", type=Path, default=OUT_PATH, help="results file")
    p.add_argument("--ledger", type=Path, default=LEDGER_PATH, help="ledger file to update")
    p.add_argument("--check", action="store_true", help="compare the ledger with the saved output")


def run_study(
    raw: Path,
    *,
    settings: Mapping[str, Any] | None = None,
    registry: Mapping[str, Any] | None = None,
    context: Any = None,
    run_fn: Callable[..., Any] | None = None,
    root: Path = ROOT,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Check the pre-registration, read the records, run the benchmark once, fit; return the doc."""
    from visionhousing.validation import apr_data

    s = settings if settings is not None else load_settings()
    prereg = check_preregistration(s, registry)  # before anything is read or fitted
    apr = apr_data.load_settings()
    folder = Path(raw) / "hcd_apr"
    lots = apr_data.parse_place_lots(
        folder / f"acs_{apr['acs_table_name']}_{apr['state_fips']}.dat",
        folder / f"acs_geos_{apr['state_fips']}.txt",
        apr["acs_lots_cell"],
    )
    adu_rows, reported = read_adu_rows(folder / f"{apr['sources']['table_a2']}.csv", apr)
    rates, counts = jurisdiction_rates(adu_rows, reported, lots, apr, s[ADU_BLOCK])
    statewide = statewide_rates(adu_rows, lots, apr)
    bounds = engine_bounds(s, context=context, run_fn=run_fn)
    b = s[MM_BLOCK]
    primary = pooled_effect(root, b["pooled"]["primary"], b["fields"])
    sens = pooled_effect(root, b["pooled"]["sensitivity"], b["fields"])
    cities = per_city_effects(root, b["per_city"], b["outcome"])
    try:
        mm = mm_entry(primary, sens, cities, bounds["mm_lots_per_home"]["used"], b)
    except ValueError as err:
        if uses_variant(s, "mm"):
            raise
        # Evidence only: a registered rule that gives no value is recorded, not fatal.
        mm = {"primary": dict(primary), "sensitivity": dict(sens), "per_city": cities,
              "status": f"no value under the registered rule: {err}"}  # fmt: skip
    dates = manifest_dates(root / "data" / "manifest.json")
    sources = [
        _source("hcd_apr_table_a2", manifest=dates),
        _source("acs5_profile_tables", manifest=dates, table=apr["acs_table_name"]),
        _source("bps_place_annual", manifest=dates),
        _source("acs5_summary_file", manifest=dates, table="b25001"),
    ]
    # Two inputs are fetched by their own studies without a manifest record (the CA lot
    # file, the BPS place files of the retro panel): their access date is the file date.
    unrecorded = {
        "acs5_profile_tables": [folder / f"acs_{apr['acs_table_name']}_{apr['state_fips']}.dat"],
        "bps_place_annual": sorted((Path(raw) / "bps_place").glob("*")),
    }
    for src in sources:
        files = [f for f in unrecorded.get(src["id"], []) if f.is_file()]
        if "accessed" not in src and files:
            src["accessed"] = min(date.fromtimestamp(f.stat().st_mtime) for f in files).isoformat()
    return build_document(
        s,
        prereg=prereg,
        bounds=bounds,
        adu_rates_table=rates,
        adu_counts=counts,
        statewide=statewide,
        mm=mm,
        as_of=as_of,
        sources=sources,
    )


def command(args: argparse.Namespace) -> int:
    """Run the study (or ``--check``), print the ledger entries, write the files."""
    from visionhousing.ledger import load_ledger

    if args.check:
        doc = _read_yaml(args.out)
        bad = ledger_mismatches(load_ledger(args.ledger), doc)
        for line in bad:
            print(line)
        print("ledger equals the study output" if not bad else f"{len(bad)} mismatches")
        return 1 if bad else 0
    settings = load_settings()
    doc = run_study(args.raw, settings=settings)
    for pid, e in doc["entries"].items():
        print(f"{pid}: {e['low']} / {e['central']} / {e['high']} ({e['shape']})")
    print(f"wrote {write_results(doc, args.out)}")
    print(
        f"wrote {write_ledger_block(ledger_block_text(ledger_entries(doc, settings)), args.ledger)}"
    )
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    """``python -m visionhousing.validation.takeup_fit``: the same as the command."""
    parser = argparse.ArgumentParser(prog="validate-takeup")
    sub = parser.add_subparsers(dest="command", required=True)
    add_parser(sub)
    return command(parser.parse_args(["validate-takeup", *(argv or [])]))


if __name__ == "__main__":
    raise SystemExit(main())
