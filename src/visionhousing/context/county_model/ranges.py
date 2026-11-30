"""Likely ranges from the errors a model made on rows it did not see.

Plain-language summary
----------------------
A middle estimate alone hides how wrong it may be. For every fit, the rows it
learned from are also predicted **out of fold** (each fold by a model trained
without that fold's states, :mod:`.folds`). The differences

    error = lg(actual rate) - lg(estimated rate)

form an **error pool**. The pool is split into four size classes of residents
(a small county's rate swings more than a large one's); a class with fewer than
200 errors uses the whole pool.

The range's two ends are order statistics of the pool, the same finite-sample
("conformal") rule as the baseline's calibration: with ``n`` errors sorted from
smallest, the low end is the ``k``-th smallest with ``k = max(1, floor(0.1 (n + 1)))``
and the high end the ``k``-th smallest with ``k = min(n, ceil(0.9 (n + 1)))``
(:func:`visionhousing.baseline.calibrate.conformal_ends`, reused). Then

    P10 = max(0, exp(lg(estimate) + low end) - 0.1)
    P90 = exp(lg(estimate) + high end) - 0.1

and the middle (P50) is the estimate itself; each end is moved to the middle if
it would fall on the wrong side of it.

**Amendment 1 (time shock).** The folds hold out states, not years, so a fitted
model (Poisson or trees) has already seen each past year's national swing and its
out-of-fold errors understate it. Before its ends are taken, each past origin's
errors are moved so that their median equals the shipped rule's median error at
that origin (:func:`recentre`); the shipped rule fits nothing, so its errors carry
each year's swing in full. The two reference rules are unchanged. The ends from
the unmoved errors are still computed and reported as "ranges as first registered".

**State totals** are the counties' middle counts added up. Their range is not
made by adding county ends (that would be far too wide or too narrow); it comes
from a second pool: the state-total errors of the same out-of-fold training rows,
every state and every matured origin, with the same order-statistic rule.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from visionhousing.baseline.calibrate import conformal_ends

__all__ = ["ClassEnds", "apply_ends", "class_ends", "group_sum", "pool_ends", "recentre"]


def recentre(errors: np.ndarray, origins: np.ndarray, shipped: np.ndarray) -> np.ndarray:
    """Each origin's errors moved so their median is the shipped rule's median at that origin.

    ``e* = e - median(e at o') + median(shipped errors at o')`` (Amendment 1: the folds
    hold out states, not years, so a fitted model's own errors understate each year's
    national swing; the shipped rule fits nothing, so its errors carry the swing in full).
    """
    e = np.asarray(errors, dtype=float)
    s = np.asarray(shipped, dtype=float)
    o = np.asarray(origins)
    out = e.copy()
    for year in np.unique(o):
        at = o == year
        out[at] = e[at] - np.median(e[at]) + np.median(s[at])
    return out


def pool_ends(errors: np.ndarray, levels: Sequence[float]) -> tuple[float, float]:
    """Low and high ends of an error pool (``(nan, nan)`` for an empty pool)."""
    ends = conformal_ends(np.asarray(errors, dtype=float), levels)
    return (np.nan, np.nan) if ends is None else ends


class ClassEnds:
    """Range ends by size class, with the whole-pool fallback.

    Attributes:
        lo, hi: Ends per class, shape (classes,).
        n: Errors per class, shape (classes,).
        pooled: True for a class that used the whole pool.
        whole: (low, high) of the whole pool.
    """

    def __init__(
        self,
        errors: np.ndarray,
        classes: np.ndarray,
        n_classes: int,
        min_errors: int,
        levels: Sequence[float],
    ) -> None:
        errors = np.asarray(errors, dtype=float)
        ok = np.isfinite(errors)
        self.whole = pool_ends(errors[ok], levels)
        self.lo = np.full(n_classes, self.whole[0])
        self.hi = np.full(n_classes, self.whole[1])
        self.n = np.zeros(n_classes, dtype=int)
        self.pooled = np.ones(n_classes, dtype=bool)
        for c in range(n_classes):
            e = errors[ok & (classes == c)]
            self.n[c] = e.size
            if e.size >= min_errors:
                self.lo[c], self.hi[c] = pool_ends(e, levels)
                self.pooled[c] = False


def class_ends(
    errors: np.ndarray,
    classes: np.ndarray,
    n_classes: int,
    min_errors: int,
    levels: Sequence[float],
) -> ClassEnds:
    """Build :class:`ClassEnds` from one fit's out-of-fold errors."""
    return ClassEnds(errors, classes, n_classes, min_errors, levels)


def apply_ends(
    estimate: np.ndarray, lo: np.ndarray, hi: np.ndarray, log_offset: float
) -> tuple[np.ndarray, np.ndarray]:
    """P10 and P90 of rate estimates shifted on the log scale by the pool's ends."""
    est = np.asarray(estimate, dtype=float)
    base = np.log(est + log_offset)
    p10 = np.maximum(np.exp(base + lo) - log_offset, 0.0)
    p90 = np.exp(base + hi) - log_offset
    return np.minimum(p10, est), np.maximum(p90, est)


def group_sum(values: np.ndarray, groups: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Sum of ``values`` within each group: (group labels sorted, sums)."""
    labels, inv = np.unique(np.asarray(groups), return_inverse=True)
    return labels, np.bincount(inv, weights=np.asarray(values, dtype=float))
