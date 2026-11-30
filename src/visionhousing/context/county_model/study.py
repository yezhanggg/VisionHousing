"""Run the county model's test and its newest fit: four models, three kinds of hold-out.

Plain-language summary
----------------------
:func:`fit_at_origin` is one fit. Given an origin ``o``, the counties it may
learn from and the counties it must estimate, it:

1. takes the training rows: every allowed county at every origin whose five
   target years had all happened by ``o`` (:mod:`.folds`, which refuses any
   other row);
2. for the Poisson model and for the trees, tries every grid entry with five
   state-grouped folds of the training rows and keeps the one with the lowest
   median miss on the left-out folds (ties: the earlier entry);
3. refits that entry on all training rows and estimates the target counties;
4. builds the likely ranges from the chosen entry's out-of-fold errors
   (:mod:`.ranges`), by size class, and the state totals and their ranges;
5. does the same for the two reference rules (the shipped rule and the national
   average), whose "errors" are simply their misses on the training rows.

It never reads a target value of a target county. :func:`run_study` calls it
for every out-of-time origin (2010 to 2019) three ways: all counties (out of
time), each Census division held out in turn (space and time), and each named
group held out. :func:`summarise` turns the held-out windows into the measures
of :mod:`.measures`, overall and by group, applies the words rule and names the
model the map shows. :func:`production_fit` is the same fit at the newest
origin (2025), for the years 2027 to 2031.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .features import FeatureTable, lg
from .folds import (
    TrainingRows,
    check_training,
    division_masks,
    named_masks,
    state_folds,
    training_rows,
)
from .measures import named_model, verdict, window_measures
from .poisson import PoissonFit, fit_poisson
from .ranges import ClassEnds, apply_ends, class_ends, pool_ends, recentre
from .settings import Plan
from .trees import BoostedTrees, fit_trees

__all__ = [
    "MODELS",
    "ModelFit",
    "OriginFit",
    "Study",
    "fit_at_origin",
    "group_labels",
    "production_fit",
    "run_study",
    "study_jobs",
    "summarise",
]

MODELS: tuple[str, ...] = ("poisson", "trees", "shipped_rule", "national_mean")
"""The four models, always in this order."""
FITTED = ("poisson", "trees")


@dataclass
class ModelFit:
    """One model's estimates from one fit.

    Attributes:
        rate, p10, p90: Middle and range of every target county (rate per 1,000 a year).
        ends: The error pool's ends by size class.
        state_codes: States whose every kept county was a target.
        state_p50, state_p10, state_p90: State totals (homes over the window).
        state_ends: The state-total error pool's (low, high) and its size.
        p10_first, p90_first: The range from the unmoved errors ("as first
            registered"); equal to ``p10``, ``p90`` for the reference rules.
        state_p10_first, state_p90_first: The same for the state totals.
        chosen: The grid entry kept (penalty, or rounds/depth/rate), or ``None``.
        fitted: The fitted model (Poisson or trees), or ``None`` for a reference rule.
        criterion: The kept entry's out-of-fold median miss (fitted models only).
    """

    rate: np.ndarray
    p10: np.ndarray
    p90: np.ndarray
    ends: ClassEnds
    state_codes: np.ndarray
    state_p50: np.ndarray
    state_p10: np.ndarray
    state_p90: np.ndarray
    state_ends: tuple[float, float, int]
    p10_first: np.ndarray
    p90_first: np.ndarray
    state_p10_first: np.ndarray
    state_p90_first: np.ndarray
    chosen: Any = None
    fitted: PoissonFit | BoostedTrees | None = None
    criterion: float = float("nan")


@dataclass
class OriginFit:
    """One fit: its origin, hold-out, target counties, training rows and four models."""

    origin: int
    holdout: str
    group: str
    target: np.ndarray
    rows: TrainingRows
    models: dict[str, ModelFit] = field(default_factory=dict)
    seconds: float = 0.0


def _stack(table: FeatureTable, rows: TrainingRows, what: Mapping[int, np.ndarray]) -> np.ndarray:
    parts = [what[int(o)][rows.county[rows.origin == o]] for o in np.unique(rows.origin)]
    return np.concatenate(parts, axis=0)


def _median_miss(est_rate: np.ndarray, lg_actual: np.ndarray, off: float) -> float:
    return float(np.median(np.abs(lg(est_rate, off) - lg_actual)))


def _choose(
    entries: Sequence[Any],
    fit_one: Callable[[Any, np.ndarray], Callable[[np.ndarray], np.ndarray]],
    folds: np.ndarray,
    k: int,
    lg_train: np.ndarray,
    off: float,
) -> tuple[Any, np.ndarray, float]:
    """Try each grid entry by state-grouped folds; keep the lowest median miss (ties: earlier)."""
    best: tuple[Any, np.ndarray, float] | None = None
    for entry in entries:
        oof = np.full(lg_train.size, np.nan)
        for f in range(k):
            te = folds == f
            if not te.any():
                continue
            estimate = fit_one(entry, ~te)
            oof[te] = estimate(te)
        crit = _median_miss(oof, lg_train, off)
        if best is None or crit < best[2]:
            best = (entry, oof, crit)
    if best is None:
        raise ValueError("the search grid is empty")
    return best


def fit_at_origin(
    table: FeatureTable,
    plan: Plan,
    origin: int,
    train_mask: np.ndarray,
    target_mask: np.ndarray,
    *,
    holdout: str,
    group: str = "",
    spatial: bool,
    models: Sequence[str] = MODELS,
) -> OriginFit:
    """Fit the four models at ``origin`` and estimate the target counties (see the module text).

    Args:
        table: Inputs and targets of every county and origin.
        plan: The fixed rules.
        origin: The fit's origin (the last year it may read).
        train_mask: Counties it may learn from.
        target_mask: Counties it estimates.
        holdout: Name of the hold-out (``out_of_time``, ``space_and_time``, a named
            group, or ``production``).
        group: The held-out group (a division number or a named group id).
        spatial: True when the target counties must not be among the training counties.
        models: Which models to fit.
    """
    t0 = time.perf_counter()
    panel = table.panel
    off, h = plan.log_offset, plan.horizon
    if spatial and (train_mask & target_mask).any():
        raise ValueError("a spatial hold-out must not train on its target counties")
    rows = training_rows(plan, origin, train_mask, table.origins)
    check_training(rows, plan, target_mask if spatial else None)
    x = _stack(table, rows, table.inputs)
    counts = _stack(table, rows, table.counts)
    if not np.isfinite(counts).all():
        raise ValueError(f"fit at {origin}: a training target is missing (look-ahead or a gap)")
    n_res = panel.residents[rows.county]
    rate_train = 1000.0 * counts / (h * n_res)
    lg_train = lg(rate_train, off)
    offset = np.log(h * n_res / 1000.0)
    folds = state_folds(panel.state[rows.county], plan.inner_folds, plan.fold_seed)
    cls_train = table.size_class[rows.county]
    tgt = np.flatnonzero(target_mask)
    x_target = table.inputs[origin][tgt]
    cls_t = table.size_class[tgt]
    out = OriginFit(origin=int(origin), holdout=holdout, group=str(group), target=tgt, rows=rows)
    # The shipped rule's errors on the training rows: the time shocks of Amendment 1.
    ship_train = _stack(table, rows, table.shipped_rule)
    ship_errors = lg_train - lg(ship_train, off)
    ship_state = _state_errors(table, plan, rows, counts, ship_train)
    shock = plan.time_shock or {}
    moved = set(shock.get("applies_to") or ())

    def ranges_of(errors: np.ndarray, mid: np.ndarray) -> tuple[ClassEnds, np.ndarray, np.ndarray]:
        ends = class_ends(errors, cls_train, plan.size_classes, plan.min_class_errors, plan.levels)
        p10, p90 = apply_ends(mid, ends.lo[cls_t], ends.hi[cls_t], off)
        return ends, p10, p90

    def finish(
        name: str,
        mid: np.ndarray,
        train_est: np.ndarray,
        chosen: Any = None,
        fitted: Any = None,
        crit: float = float("nan"),
    ) -> ModelFit:
        errors = lg_train - lg(train_est, off)
        st_err, st_origin = _state_errors(table, plan, rows, counts, train_est)
        first = ranges_of(errors, mid)
        st_first = _state_totals(table, plan, st_err, tgt, mid)
        if name in moved:
            errors = recentre(errors, rows.origin, ship_errors)
            st_err = recentre(st_err, st_origin, ship_state[0])
        ends, p10, p90 = ranges_of(errors, mid) if name in moved else first
        st = _state_totals(table, plan, st_err, tgt, mid) if name in moved else st_first
        return ModelFit(
            mid, p10, p90, ends, *st,
            p10_first=first[1], p90_first=first[2],
            state_p10_first=st_first[2], state_p90_first=st_first[3],
            chosen=chosen, fitted=fitted, criterion=crit,
        )  # fmt: skip

    if "poisson" in models:

        def fit_p(pen: float, use: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
            m = fit_poisson(
                x[use],
                counts[use],
                offset[use],
                pen,
                max_iterations=plan.poisson_max_iterations,
                tolerance=plan.poisson_tolerance,
            )
            return lambda te: m.rate(x[te])

        pen, oof, crit = _choose(plan.penalty_grid, fit_p, folds, plan.inner_folds, lg_train, off)
        final = fit_poisson(
            x,
            counts,
            offset,
            pen,
            max_iterations=plan.poisson_max_iterations,
            tolerance=plan.poisson_tolerance,
        )
        out.models["poisson"] = finish("poisson", final.rate(x_target), oof, pen, final, crit)

    if "trees" in models:

        def tree_of(entry: tuple[int, int, float], use: np.ndarray) -> BoostedTrees:
            r, d, lr = entry
            return fit_trees(
                x[use],
                lg_train[use],
                rounds=r,
                depth=d,
                rate=lr,
                bins=plan.tree_bins,
                min_leaf=plan.tree_min_leaf,
                subsample=plan.tree_subsample,
                seed=plan.tree_seed,
            )

        def fit_t(
            entry: tuple[int, int, float], use: np.ndarray
        ) -> Callable[[np.ndarray], np.ndarray]:
            m = tree_of(entry, use)
            return lambda te: m.rate_of(x[te], off)

        entry, oof, crit = _choose(plan.tree_grid, fit_t, folds, plan.inner_folds, lg_train, off)
        final_t = tree_of(entry, np.ones(counts.size, dtype=bool))
        out.models["trees"] = finish(
            "trees", final_t.rate_of(x_target, off), oof, list(entry), final_t, crit
        )

    if "shipped_rule" in models:
        out.models["shipped_rule"] = finish(
            "shipped_rule", table.shipped_rule[origin][tgt], ship_train
        )

    if "national_mean" in models:
        nat = {o: np.full(panel.n, table.national[o]) for o in table.origins}
        train_est = _stack(table, rows, nat)
        out.models["national_mean"] = finish("national_mean", nat[origin][tgt], train_est)
    out.seconds = time.perf_counter() - t0
    return out


def _state_errors(
    table: FeatureTable,
    plan: Plan,
    rows: TrainingRows,
    counts: np.ndarray,
    train_est: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """State-total errors of the training rows (every state and origin) and their origins.

    Rows are sorted by state, then origin, so two models' errors line up row for row.
    """
    panel, h, off = table.panel, plan.horizon, plan.log_offset
    n_res = panel.residents
    key = pd.DataFrame(
        {
            "state": panel.state[rows.county],
            "origin": rows.origin,
            "actual": counts,
            "est": train_est * h * n_res[rows.county] / 1000.0,
            "res": n_res[rows.county],
        }
    )
    g = key.groupby(["state", "origin"], sort=True)[["actual", "est", "res"]].sum()
    to_rate = 1000.0 / (h * g["res"].to_numpy())
    errors = lg(g["actual"].to_numpy() * to_rate, off) - lg(g["est"].to_numpy() * to_rate, off)
    return errors, g.index.get_level_values("origin").to_numpy()


def _state_totals(
    table: FeatureTable,
    plan: Plan,
    errors: np.ndarray,
    tgt: np.ndarray,
    mid: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, tuple[float, float, int]]:
    """State totals of the target counties and their range from past state-total errors."""
    panel, h, off = table.panel, plan.horizon, plan.log_offset
    n_res = panel.residents
    lo, hi = pool_ends(errors, plan.levels)
    # Totals: only states whose every kept county is a target.
    st_all = panel.state
    in_tgt = np.zeros(panel.n, dtype=bool)
    in_tgt[tgt] = True
    codes = np.array(sorted({str(s) for s in st_all[tgt]}), dtype=object)
    whole = np.array([in_tgt[st_all == s].all() for s in codes], dtype=bool)
    codes = codes[whole]
    count = np.zeros(panel.n)
    count[tgt] = mid * h * n_res[tgt] / 1000.0
    p50 = np.array([count[st_all == s].sum() for s in codes])
    res = np.array([n_res[st_all == s].sum() for s in codes])
    rate = 1000.0 * p50 / (h * res) if codes.size else np.zeros(0)
    r10, r90 = apply_ends(rate, np.full(rate.size, lo), np.full(rate.size, hi), off)
    scale = h * res / 1000.0
    return codes, p50, r10 * scale, r90 * scale, (float(lo), float(hi), int(errors.size))


@dataclass
class Study:
    """Everything the test produced.

    Attributes:
        windows: One row per held-out county window and model (origin, holdout,
            group, model, county position, estimate, P10, P90, actual rate).
        states: One row per held-out state window and model (state totals, homes).
        fits: Per fit: origin, hold-out, group, training rows, chosen entries, seconds.
        oot_fits: The out-of-time fits (kept for the importance step).
        origins: The out-of-time origins used.
    """

    windows: pd.DataFrame
    states: pd.DataFrame
    fits: list[dict[str, Any]]
    oot_fits: list[OriginFit]
    origins: tuple[int, ...]


def _records(fit: OriginFit, table: FeatureTable, plan: Plan) -> tuple[pd.DataFrame, pd.DataFrame]:
    actual = table.rate(fit.origin)[fit.target]
    w, s = [], []
    for mid, mf in fit.models.items():
        w.append(
            pd.DataFrame(
                {
                    "origin": fit.origin,
                    "holdout": fit.holdout,
                    "group": fit.group,
                    "model": mid,
                    "county": fit.target,
                    "estimate": mf.rate,
                    "p10": mf.p10,
                    "p90": mf.p90,
                    "actual": actual,
                    "p10_first": mf.p10_first,
                    "p90_first": mf.p90_first,
                }
            )
        )
        if mf.state_codes.size:
            panel = table.panel
            act = np.array(
                [np.nansum(table.counts[fit.origin][panel.state == c]) for c in mf.state_codes]
            )
            res = np.array([panel.residents[panel.state == c].sum() for c in mf.state_codes])
            s.append(
                pd.DataFrame(
                    {
                        "origin": fit.origin,
                        "holdout": fit.holdout,
                        "group": fit.group,
                        "model": mid,
                        "state": mf.state_codes,
                        "estimate": mf.state_p50,
                        "p10": mf.state_p10,
                        "p90": mf.state_p90,
                        "actual": act if np.isfinite(table.counts[fit.origin]).all() else np.nan,
                        "residents": res,
                        "p10_first": mf.state_p10_first,
                        "p90_first": mf.state_p90_first,
                    }
                )
            )
    return pd.concat(w, ignore_index=True), (
        pd.concat(s, ignore_index=True) if s else pd.DataFrame()
    )


def _fit_info(fit: OriginFit) -> dict[str, Any]:
    return {
        "origin": fit.origin,
        "holdout": fit.holdout,
        "group": fit.group,
        "training_rows": int(fit.rows.county.size),
        "training_origins": [int(fit.rows.origin.min()), int(fit.rows.origin.max())],
        "poisson_penalty": fit.models["poisson"].chosen if "poisson" in fit.models else None,
        "trees_entry": fit.models["trees"].chosen if "trees" in fit.models else None,
        "seconds": round(fit.seconds, 2),
    }


_WORKER: dict[str, Any] = {}
"""The table and plan of a worker process (set once by :func:`_worker_start`)."""


def _worker_start(table: FeatureTable, plan: Plan) -> None:
    _WORKER["table"], _WORKER["plan"] = table, plan


def _worker_fit(job: tuple[int, str, str, np.ndarray, np.ndarray, bool]) -> OriginFit:
    o, holdout, group, train, target, spatial = job
    return fit_at_origin(
        _WORKER["table"],
        _WORKER["plan"],
        o,
        train,
        target,
        holdout=holdout,
        group=group,
        spatial=spatial,
    )


def study_jobs(
    table: FeatureTable, plan: Plan, origins: Sequence[int]
) -> list[tuple[int, str, str, np.ndarray, np.ndarray, bool]]:
    """Every fit of the test, in a fixed order: per origin, out of time, divisions, named groups."""
    panel = table.panel
    every = np.ones(panel.n, dtype=bool)
    divisions = division_masks(panel)
    named = named_masks(panel, plan.named)
    jobs: list[tuple[int, str, str, np.ndarray, np.ndarray, bool]] = []
    for o in origins:
        jobs.append((int(o), "out_of_time", "", every, every, False))
        jobs += [
            (int(o), "space_and_time", d, ~m, m, True) for d, m in divisions.items() if m.any()
        ]
        jobs += [(int(o), g, g, ~m, m, True) for g, m in named.items() if m.any()]
    return jobs


def run_study(
    table: FeatureTable,
    plan: Plan,
    *,
    origin_step: int = 1,
    workers: int = 1,
    progress: Callable[[str], None] | None = None,
) -> Study:
    """Every out-of-time origin, three ways: out of time, each division held out, each named group.

    ``workers`` above 1 runs the fits in that many processes. Each fit is fixed by
    its inputs and seeds, and the results are gathered in the fixed job order, so
    the numbers are the same for any number of workers.
    """
    origins = plan.oot_origins(origin_step)
    jobs = study_jobs(table, plan, origins)
    t0 = time.perf_counter()
    fits: list[OriginFit] = []
    if workers > 1:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(
            max_workers=int(workers),
            mp_context=mp.get_context("spawn"),
            initializer=_worker_start,
            initargs=(table, plan),
        ) as pool:
            for i, fit in enumerate(pool.map(_worker_fit, jobs)):
                fits.append(fit)
                if progress and (i + 1) % 13 == 0:
                    progress(f"{i + 1} of {len(jobs)} fits, {time.perf_counter() - t0:.0f} s")
    else:
        for i, job in enumerate(jobs):
            o, holdout, group, train, target, spatial = job
            fits.append(
                fit_at_origin(
                    table, plan, o, train, target, holdout=holdout, group=group, spatial=spatial
                )
            )
            if progress and (i + 1) % 13 == 0:
                progress(f"{i + 1} of {len(jobs)} fits, {time.perf_counter() - t0:.0f} s")
    windows, states, info, oot = [], [], [], []
    for fit in fits:
        w, s = _records(fit, table, plan)
        windows.append(w)
        states.append(s)
        info.append(_fit_info(fit))
        if fit.holdout == "out_of_time":
            oot.append(fit)
    return Study(
        windows=pd.concat(windows, ignore_index=True),
        states=pd.concat([s for s in states if not s.empty], ignore_index=True),
        fits=info,
        oot_fits=oot,
        origins=tuple(origins),
    )


def production_fit(table: FeatureTable, plan: Plan) -> OriginFit:
    """The newest fit: origin = the last year, every county, all four models."""
    every = np.ones(table.panel.n, dtype=bool)
    return fit_at_origin(
        table, plan, plan.last_year, every, every, holdout="production", spatial=False
    )


def trend_class(trend: np.ndarray, plan: Plan) -> np.ndarray:
    """``falling`` below the low cut, ``rising`` above the high cut, else ``flat``."""
    lo, hi = plan.trend_cuts
    names = plan.trend_names
    return np.where(trend < lo, names[0], np.where(trend > hi, names[2], names[1]))


def group_labels(
    table: FeatureTable,
    plan: Plan,
    types: np.ndarray | None,
    origin: np.ndarray,
    county: np.ndarray,
) -> dict[str, np.ndarray]:
    """The group of each window under every grouping (trend class at the window's own origin)."""
    panel = table.panel
    trend_col = plan.feature_ids.index("trend")
    trend = np.array(
        [table.inputs[int(o)][int(c), trend_col] for o, c in zip(origin, county, strict=True)]
    )
    out = {
        "census_region": panel.region[county].astype(str),
        "census_division": panel.division[county].astype(str),
        "size_class": table.size_class[county].astype(str),
        "trend_class": trend_class(trend, plan),
    }
    if types is not None:
        out["growth_type_today"] = np.asarray(types)[county].astype(str)
    return out


def _first(
    df: pd.DataFrame, weights: np.ndarray, plan: Plan, scale: np.ndarray | float = 1.0
) -> dict[str, Any]:
    """Coverage, width and band of the ranges as first registered (before Amendment 1)."""
    m = window_measures(
        df["estimate"].to_numpy() * scale,
        df["p10_first"].to_numpy() * scale,
        df["p90_first"].to_numpy() * scale,
        df["actual"].to_numpy() * scale,
        weights,
        df["origin"].to_numpy(),
        horizon=plan.horizon,
        log_offset=plan.log_offset,
        band=plan.band,
    )
    return {"coverage_first": m["coverage"], "width_first": m["width"], "band_first": m["band"]}


def _measure(df: pd.DataFrame, table: FeatureTable, plan: Plan) -> dict[str, Any]:
    county = df["county"].to_numpy(dtype=int)
    w = table.panel.residents[county]
    m = window_measures(
        df["estimate"].to_numpy(),
        df["p10"].to_numpy(),
        df["p90"].to_numpy(),
        df["actual"].to_numpy(),
        w,
        df["origin"].to_numpy(),
        horizon=plan.horizon,
        log_offset=plan.log_offset,
        band=plan.band,
    )
    return {**m, **_first(df, w, plan)}


def _state_measure(df: pd.DataFrame, plan: Plan) -> dict[str, Any]:
    if df.empty:
        return {
            "windows": 0,
            "covered": 0,
            "coverage": float("nan"),
            "middle_error": float("nan"),
            "width": float("nan"),
        }
    to_rate = 1000.0 / (plan.horizon * df["residents"].to_numpy())
    m = window_measures(
        df["estimate"].to_numpy() * to_rate,
        df["p10"].to_numpy() * to_rate,
        df["p90"].to_numpy() * to_rate,
        df["actual"].to_numpy() * to_rate,
        df["residents"].to_numpy(),
        df["origin"].to_numpy(),
        horizon=plan.horizon,
        log_offset=plan.log_offset,
        band=plan.band,
    )
    keep = ("windows", "covered", "coverage", "independent", "middle_error", "width")
    first = _first(df, df["residents"].to_numpy(), plan, to_rate)
    return {**{k: m[k] for k in keep}, **first}


def summarise(
    study: Study, table: FeatureTable, plan: Plan, types: np.ndarray | None = None
) -> dict[str, Any]:
    """Measures for every hold-out and model, by group, the verdicts and the named model."""
    w, s = study.windows, study.states
    holdouts = ["out_of_time", "space_and_time", *plan.named.keys()]
    rows = []
    for h in holdouts:
        for m in MODELS:
            part = w[(w["holdout"] == h) & (w["model"] == m)]
            if part.empty:
                continue
            row = {"holdout": h, "model": m, **_measure(part, table, plan)}
            st = (
                _state_measure(s[(s["holdout"] == h) & (s["model"] == m)], plan)
                if not s.empty
                else {}
            )
            row.update({f"state_{k}": v for k, v in st.items()})
            rows.append(row)
    by = {(r["holdout"], r["model"]): r for r in rows}
    verdicts = {
        m: verdict(
            by[("out_of_time", m)], by[("out_of_time", "shipped_rule")], plan.band, plan.margin
        )
        for m in FITTED
        if ("out_of_time", m) in by
    }
    named = (
        named_model(
            by[("space_and_time", "trees")],
            by[("space_and_time", "poisson")],
            plan.band,
            plan.margin,
        )
        if ("space_and_time", "trees") in by and ("space_and_time", "poisson") in by
        else "poisson"
    )
    groups = []
    for h in ("out_of_time", "space_and_time"):
        part = w[w["holdout"] == h]
        if part.empty:
            continue
        labels = group_labels(
            table, plan, types, part["origin"].to_numpy(), part["county"].to_numpy(dtype=int)
        )
        for kind, lab in labels.items():
            for gval in sorted(set(lab.tolist())):
                sel = lab == gval
                for m in MODELS:
                    sub = part[sel & (part["model"] == m).to_numpy()]
                    if sub.empty:
                        continue
                    groups.append(
                        {
                            "kind": kind,
                            "group": str(gval),
                            "holdout": h,
                            "model": m,
                            **_measure(sub, table, plan),
                        }
                    )
    return {"rows": rows, "groups": groups, "verdicts": verdicts, "named_model": named}
