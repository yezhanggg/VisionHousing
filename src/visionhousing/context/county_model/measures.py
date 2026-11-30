"""How well the likely ranges and middles did on held-out windows, and the pre-stated words for it.

Plain-language summary
----------------------
For a set of held-out county windows (a county, an origin, the real five-year
rate and the model's range), :func:`window_measures` reports:

- **coverage**: the share of windows whose real rate fell inside the range
  (P10 to P90, edges count). An 80% range should catch about 8 in 10; the fixed
  band is 75% to 85%;
- **middle error**: the median of ``|lg(estimate) - lg(actual)|``, the typical
  miss on the log scale (0.3 is about a 35% miss: ``exp(0.3) - 1``);
- **width**: the mean of ``(P90 - P10) / P50`` over windows with a middle above
  zero (the others are counted);
- the same three **weighted by residents** (a weighted median for the error);
- **independent windows**: windows that start in nearby years overlap, so this
  counts start years at least ``H`` years apart, from the earliest
  (:func:`visionhousing.baseline.reliability.independent_windows`, reused).

:func:`verdict` applies the words rule fixed in advance: a model is "more
accurate than the shipped rule" only when its out-of-time middle error is at
least 5% lower than the shipped rule's **and** its coverage is inside the band;
"less accurate" when its error is at least 5% higher; otherwise "about as
accurate". :func:`named_model` names the trees over the Poisson model only by the
same 5% rule on the space-and-time test; otherwise the simpler model is named.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from visionhousing.baseline.reliability import independent_windows

__all__ = ["band_of", "named_model", "verdict", "weighted_median", "window_measures"]


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """The smallest value whose cumulative weight reaches half the total (``nan`` if empty)."""
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    ok = np.isfinite(v) & (w > 0)
    if not ok.any():
        return float("nan")
    order = np.argsort(v[ok], kind="stable")
    vs, ws = v[ok][order], w[ok][order]
    cum = np.cumsum(ws)
    return float(vs[np.searchsorted(cum, 0.5 * cum[-1], side="left")])


def band_of(coverage: float, band: Sequence[float]) -> str:
    """``inside``, ``under`` or ``over`` the coverage band (edges count as inside)."""
    if not np.isfinite(coverage):
        return "none"
    if coverage < band[0]:
        return "under"
    if coverage > band[1]:
        return "over"
    return "inside"


def window_measures(
    estimate: np.ndarray,
    p10: np.ndarray,
    p90: np.ndarray,
    actual: np.ndarray,
    weights: np.ndarray,
    origins: np.ndarray,
    *,
    horizon: int,
    log_offset: float,
    band: Sequence[float],
) -> dict[str, Any]:
    """Coverage, middle error and width of held-out windows (rates), plain and resident-weighted."""
    est = np.asarray(estimate, dtype=float)
    act = np.asarray(actual, dtype=float)
    ok = np.isfinite(est) & np.isfinite(act)
    est, act = est[ok], act[ok]
    lo, hi = np.asarray(p10, dtype=float)[ok], np.asarray(p90, dtype=float)[ok]
    w = np.asarray(weights, dtype=float)[ok]
    n = int(est.size)
    inside = (act >= lo) & (act <= hi)
    err = np.abs(np.log(est + log_offset) - np.log(act + log_offset))
    pos = est > 0
    width = (hi - lo)[pos] / est[pos]
    cov = float(inside.mean()) if n else float("nan")
    med = float(np.median(err)) if n else float("nan")
    return {
        "windows": n,
        "covered": int(inside.sum()),
        "coverage": cov,
        "independent": independent_windows(np.asarray(origins)[ok].tolist(), horizon) if n else 0,
        "middle_error": med,
        "typical_miss": float(np.expm1(med)) if n else float("nan"),
        "width": float(width.mean()) if width.size else float("nan"),
        "width_left_out": int(n - pos.sum()),
        "w_coverage": float((w * inside).sum() / w.sum()) if n and w.sum() > 0 else float("nan"),
        "w_middle_error": weighted_median(err, w),
        "w_width": float((w[pos] * width).sum() / w[pos].sum()) if width.size else float("nan"),
        "band": band_of(cov, band),
    }


def verdict(
    model: Mapping[str, Any], shipped: Mapping[str, Any], band: Sequence[float], margin: float
) -> str:
    """``more_accurate``, ``about_as_accurate`` or ``less_accurate`` (out-of-time measures)."""
    e, e0 = float(model["middle_error"]), float(shipped["middle_error"])
    if not (np.isfinite(e) and np.isfinite(e0)):
        return "about_as_accurate"
    if e <= (1.0 - margin) * e0 and band_of(float(model["coverage"]), band) == "inside":
        return "more_accurate"
    if e >= (1.0 + margin) * e0:
        return "less_accurate"
    return "about_as_accurate"


def named_model(
    trees: Mapping[str, Any], poisson: Mapping[str, Any], band: Sequence[float], margin: float
) -> str:
    """``trees`` only if, on the space-and-time test, they miss 5% less with coverage in band."""
    e_t, e_p = float(trees["middle_error"]), float(poisson["middle_error"])
    if (
        np.isfinite(e_t)
        and np.isfinite(e_p)
        and e_t <= (1.0 - margin) * e_p
        and band_of(float(trees["coverage"]), band) == "inside"
    ):
        return "trees"
    return "poisson"
