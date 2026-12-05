"""Stage C of the robust forecast study: candidate forecasts and the registered scorecard.

Plain language: for each historical origin year we pretend it is December two years
before a five-year window, build a forecast of permitted homes per county from data
that existed then, add them up to the state, and compare with what was later
permitted. The pieces here are small and pure so each can be tested alone:

* ``features`` - the permit-history feature group for one origin (rates per person).
* ``PoissonRidge`` - a county count model (log link, population offset, ridge penalty).
* ``ShallowBoost`` - boosted depth-2 trees with the same Poisson loss and offset.
* ``joint_draws`` - state and county ranges from a shared year shock plus a county residual,
  with P10/P50/P90 taken after summing within each draw.
* ``interval_score`` / ``sign_test_p`` / ``gate`` - the registered metrics and adoption gate.

Only numpy and pandas are used.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

STRUCT = ("units_1", "units_2", "units_3_4", "units_5plus")
FEATURES = (
    "rate1",
    "rate3",
    "rate5",
    "trend",
    "volatility",
    "gap_to_peak",
    "share_1",
    "share_2",
    "share_3_4",
    "share_5plus",
    "zero_years",
    "imputed_share",
)


def wide_units(table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """County x year total units and imputed flags (counties as rows, years as columns)."""
    t = table.copy()
    t["units"] = t[list(STRUCT)].sum(axis=1)
    units = t.pivot_table(index="county", columns="year", values="units", aggfunc="sum")
    imp = t.pivot_table(index="county", columns="year", values="imputed", aggfunc="max")
    return units.sort_index(), imp.reindex_like(units).fillna(0)


def trailing_mean(units: pd.DataFrame, origin: int, k: int) -> pd.Series:
    """Flat mean of the last ``k`` years to the origin, per county."""
    return units.loc[:, origin - k + 1 : origin].mean(axis=1)


def window_total(units: pd.DataFrame, origin: int, lead: int = 2, horizon: int = 5) -> pd.Series:
    """Observed units in the target window origin+lead .. origin+lead+horizon-1."""
    first = origin + lead
    return units.loc[:, first : first + horizon - 1].sum(axis=1)


def features(
    table: pd.DataFrame, origin: int, population: pd.Series, history: int = 5
) -> pd.DataFrame:
    """Permit-history feature group at one origin, one row per county.

    Rates are homes per 1,000 people (log1p scale) so the population offset carries size.
    """
    units, imp = wide_units(table)
    t = table[(table.year > origin - history) & (table.year <= origin)]
    last = units.loc[:, origin - history + 1 : origin]
    pop = population.reindex(units.index).astype(float) / 1000.0
    out = pd.DataFrame(index=units.index)
    for k in (1, 3, 5):
        out[f"rate{k}"] = np.log1p(trailing_mean(units, origin, k) / pop)
    x = np.arange(history, dtype=float) - (history - 1) / 2
    mean5 = last.mean(axis=1)
    slope = (last.to_numpy(float) * x).sum(axis=1) / (x**2).sum()
    out["trend"] = slope / (mean5 + 1.0)
    out["volatility"] = last.std(axis=1, ddof=0) / (mean5 + 1.0)
    out["gap_to_peak"] = np.log1p(units.loc[:, :origin].max(axis=1)) - np.log1p(mean5)
    sums = t.groupby("county")[list(STRUCT)].sum().reindex(units.index).fillna(0)
    tot = sums.sum(axis=1).replace(0, np.nan)
    for s in STRUCT:
        out["share_" + s.removeprefix("units_")] = (sums[s] / tot).fillna(0.25)
    out["zero_years"] = (last == 0).sum(axis=1).astype(float)
    out["imputed_share"] = imp.loc[:, origin - history + 1 : origin].mean(axis=1)
    out["log_pop"] = np.log(pop * 1000.0)
    return out[[*FEATURES, "log_pop"]]


class PoissonRidge:
    """Poisson regression, log link, offset log(population), ridge penalty on standardised features.

    Minimises mean(mu - y * eta) + (penalty / 2) * ||beta||^2 by Newton steps; the
    intercept is not penalised.
    """

    def __init__(self, penalty: float):
        self.penalty = float(penalty)

    def fit(self, x: np.ndarray, y: np.ndarray, offset: np.ndarray) -> PoissonRidge:
        """Fit the coefficients to counts ``y`` with log offset ``offset``; returns self."""
        self.mu_x, self.sd_x = x.mean(axis=0), x.std(axis=0) + 1e-9
        z = np.column_stack([np.ones(len(x)), (x - self.mu_x) / self.sd_x])
        n, p = z.shape
        beta = np.zeros(p)
        beta[0] = math.log((y.sum() + 0.5) / np.exp(offset).sum())
        pen = np.full(p, self.penalty)
        pen[0] = 0.0
        for _ in range(100):
            eta = np.clip(z @ beta + offset, -30, 30)
            mu = np.exp(eta)
            grad = z.T @ (mu - y) / n + pen * beta
            hess = (z * mu[:, None]).T @ z / n + np.diag(pen + 1e-10)
            step = np.linalg.solve(hess, grad)
            beta -= step
            if np.max(np.abs(step)) < 1e-8:
                break
        self.beta = beta
        return self

    def predict(self, x: np.ndarray, offset: np.ndarray) -> np.ndarray:
        """Expected counts for rows ``x`` with log offset ``offset``."""
        z = np.column_stack([np.ones(len(x)), (x - self.mu_x) / self.sd_x])
        return np.exp(np.clip(z @ self.beta + offset, -30, 30))


class ShallowBoost:
    """Gradient boosting of depth-2 trees for Poisson counts with a log offset.

    Each round fits a depth-2 regression tree to the Poisson gradient (y - mu); each leaf
    takes the Newton value log(sum y / sum mu) times the learning rate. Split points are
    the feature's 16 quantiles. ``predict(..., rounds=r)`` gives the model after r rounds.
    """

    def __init__(self, learning_rate: float, rounds: int, depth: int = 2, bins: int = 16):
        self.lr, self.rounds, self.depth, self.bins = float(learning_rate), int(rounds), depth, bins

    def _best_split(self, x: np.ndarray, g: np.ndarray, idx: np.ndarray):
        best = (0.0, None, None)
        gs, n = g[idx].sum(), len(idx)
        if n < 4:
            return best
        for j in range(x.shape[1]):
            xs = x[idx, j]
            for thr in self.cuts[j]:
                left = xs <= thr
                nl = int(left.sum())
                if nl == 0 or nl == n:
                    continue
                gl = g[idx][left].sum()
                gain = gl**2 / nl + (gs - gl) ** 2 / (n - nl) - gs**2 / n
                if gain > best[0] + 1e-12:
                    best = (gain, j, thr)
        return best

    def _leaves(self, x, g, idx, depth, lo=None, hi=None):
        lo = np.full(x.shape[1], -np.inf) if lo is None else lo
        hi = np.full(x.shape[1], np.inf) if hi is None else hi
        if depth == 0:
            return [(idx, lo, hi)], []
        _, j, thr = self._best_split(x, g, idx)
        if j is None:
            return [(idx, lo, hi)], []
        hl, lr_ = hi.copy(), lo.copy()
        hl[j] = min(hl[j], thr)
        lr_[j] = max(lr_[j], thr)
        ll, _ = self._leaves(x, g, idx[x[idx, j] <= thr], depth - 1, lo, hl)
        rl, _ = self._leaves(x, g, idx[x[idx, j] > thr], depth - 1, lr_, hi)
        return ll + rl, []

    def fit(self, x, y, offset):
        """Grow the boosted trees on counts ``y`` with log offset ``offset``; returns self."""
        qs = np.linspace(0, 1, self.bins + 2)[1:-1]
        self.cuts = [np.unique(np.quantile(x[:, j], qs)) for j in range(x.shape[1])]
        self.base = math.log((y.sum() + 0.5) / np.exp(offset).sum())
        f = np.full(len(y), self.base)
        self.trees = []
        all_idx = np.arange(len(y))
        for _ in range(self.rounds):
            mu = np.exp(np.clip(f + offset, -30, 30))
            leaves, _ = self._leaves(x, y - mu, all_idx, self.depth)
            tree = []
            for leaf, lo, hi in leaves:
                val = self.lr * math.log((y[leaf].sum() + 0.5) / (mu[leaf].sum() + 0.5))
                f[leaf] += val
                tree.append(((lo, hi), val))
            self.trees.append(tree)
        return self

    def predict(self, x: np.ndarray, offset: np.ndarray, rounds: int | None = None) -> np.ndarray:
        """Expected counts for rows ``x``, using the first ``rounds`` trees (default: all)."""
        f = np.full(len(x), self.base)
        for tree in self.trees[: rounds or self.rounds]:
            for (lo, hi), val in tree:
                inside = np.all((x > lo) & (x <= hi), axis=1)
                f[inside] += val
        return np.exp(np.clip(f + offset, -30, 30))


def fold_of(counties: Sequence[str], k: int = 5) -> dict[str, int]:
    """Registered inner folds: whole counties, sorted FIPS position modulo k."""
    return {c: i % k for i, c in enumerate(sorted(counties))}


def joint_draws(
    point: np.ndarray,
    size_class: np.ndarray,
    history: pd.DataFrame,
    draws: int = 2000,
    seed: int = 0,
) -> np.ndarray:
    """County x draw forecasts from a shared shock plus a county residual (log1p scale).

    ``history`` has columns origin, size_class, log_err (log1p(obs) - log1p(pred)) from
    out-of-fold forecasts within the training history. Each draw picks one training
    origin's shock (that origin's median error) for every county, then each county adds
    a residual (error minus its origin's shock) drawn from its size class.
    """
    rng = np.random.default_rng(seed)
    h = history.copy()
    h["shock"] = h.groupby("origin")["log_err"].transform("median")
    h["resid"] = h["log_err"] - h["shock"]
    shocks = h.groupby("origin")["shock"].first().to_numpy()
    pick = shocks[rng.integers(0, len(shocks), size=draws)]
    out = np.empty((len(point), draws))
    for i, (p, c) in enumerate(zip(point, size_class, strict=True)):
        pool = h.loc[h.size_class == c, "resid"].to_numpy()
        if pool.size == 0:
            pool = h["resid"].to_numpy()
        r = pool[rng.integers(0, len(pool), size=draws)]
        out[i] = np.maximum(np.expm1(np.log1p(p) + pick + r), 0.0)
    return out


def size_classes(level: np.ndarray, n: int = 3) -> np.ndarray:
    """Size class 0..n-1 by rank of the trailing level within one origin."""
    ranks = pd.Series(level).rank(method="first").to_numpy()
    return np.minimum(((ranks - 1) * n // len(level)).astype(int), n - 1)


def quantiles(draws: np.ndarray, axis: int = -1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """P10, P50 and P90 of the draws along ``axis``."""
    q = np.percentile(draws, [10, 50, 90], axis=axis)
    return q[0], q[1], q[2]


def abs_log_error(pred, obs):
    """Absolute error on the log1p scale between forecast and observed homes."""
    return np.abs(np.log1p(np.asarray(pred, float)) - np.log1p(np.asarray(obs, float)))


def interval_score(p10, p90, y):
    """80% interval score in homes: width plus 10 x any miss beyond P10 or P90."""
    p10, p90, y = (np.asarray(v, float) for v in (p10, p90, y))
    return (p90 - p10) + 10 * np.maximum(0, p10 - y) + 10 * np.maximum(0, y - p90)


def sign_test_p(wins: int, losses: int) -> float:
    """One-sided sign test P(X >= wins) for X ~ Binomial(wins + losses, 0.5); ties dropped."""
    n = wins + losses
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2**n


@dataclass
class GatePart:
    """One part of the adoption gate: its name, status and a plain detail line."""

    name: str
    status: str  # pass / fail / inconclusive
    detail: str


def gate(
    cand: pd.DataFrame,
    ref: pd.DataFrame,
    nonoverlap: Sequence[int],
    county_cand: float,
    county_ref: float,
    transfer: Mapping[str, float] | None,
    min_periods_for_coverage: int = 10,
    independent_periods: int = 4,
) -> tuple[str, list[GatePart]]:
    """Apply the registered adoption gate.

    ``cand``/``ref``: index origin, columns err, is80, covered.

    Overall: fail if any part fails; pass only if every part passes; else inconclusive.
    """
    parts: list[GatePart] = []
    o = cand.index.intersection(ref.index)
    c, r = cand.loc[o], ref.loc[o]
    me_c, me_r = float(c.err.mean()), float(r.err.mean())
    gain = 1 - me_c / me_r if me_r > 0 else float("nan")
    parts.append(
        GatePart(
            "primary >=5% lower",
            "pass" if me_c <= 0.95 * me_r else "fail",
            f"mean abs log1p error {me_c:.4f} vs {me_r:.4f} ({gain:+.1%}); n={len(o)} origins",
        )
    )
    d = (c.err - r.err).round(4)
    wins, losses = int((d < 0).sum()), int((d > 0).sum())
    p = sign_test_p(wins, losses)
    nov = [x for x in nonoverlap if x in o]
    nwin = int(sum(c.err[x] < r.err[x] for x in nov))
    ok = nwin >= 3 and p < 0.10
    parts.append(
        GatePart(
            "paired evidence",
            "pass" if ok else "fail",
            f"lower in {nwin}/{len(nov)} nonoverlapping origins; {wins} wins, {losses} losses, "
            f"{len(o) - wins - losses} ties over {len(o)} origins; sign-test p={p:.3f}",
        )
    )
    cov = float(c.covered.mean())
    status = (
        "inconclusive"
        if independent_periods < min_periods_for_coverage
        else ("pass" if 0.75 <= cov <= 0.85 else "fail")
    )
    parts.append(
        GatePart(
            "state coverage 75-85%",
            status,
            f"{int(c.covered.sum())}/{len(o)} origins covered ({cov:.0%}); "
            f"{independent_periods} independent periods < {min_periods_for_coverage}",
        )
    )
    is_c, is_r = float(c.is80.mean()), float(r.is80.mean())
    parts.append(
        GatePart(
            "interval score <= reference",
            "pass" if is_c <= is_r else "fail",
            f"mean 80% interval score {is_c:,.0f} vs {is_r:,.0f} homes",
        )
    )
    worse = county_cand > 1.05 * county_ref
    parts.append(
        GatePart(
            "county not >5% worse",
            "fail" if worse else "pass",
            f"median county abs log1p error {county_cand:.4f} vs {county_ref:.4f} "
            f"({county_cand / county_ref - 1:+.1%})",
        )
    )
    if not transfer:
        parts.append(
            GatePart("transfer not >5% worse", "inconclusive", "no transfer states scored")
        )
    else:
        tc = float(np.mean([v[0] for v in transfer.values()]))
        tr = float(np.mean([v[1] for v in transfer.values()]))
        st = "fail" if tc > 1.05 * tr else "inconclusive"
        parts.append(
            GatePart(
                "transfer not >5% worse",
                st,
                f"{len(transfer)} of 8 registered transfer states scored "
                f"({', '.join(transfer)}): {tc:.4f} vs {tr:.4f} ({tc / tr - 1:+.1%}); "
                "a pass needs all registered states",
            )
        )
    stats = {p.status for p in parts}
    overall = "fail" if "fail" in stats else ("pass" if stats == {"pass"} else "inconclusive")
    return overall, parts
