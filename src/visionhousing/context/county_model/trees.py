"""The challenger: gradient-boosted shallow trees on the log rate, written in numpy.

Plain-language summary
----------------------
A **tree** of depth 1 asks one yes/no question of one input ("is the recent
rate below 2.4?") and gives each answer its own number; depth 2 asks one more
question on each side. **Boosting** adds many such small trees one after another:
each new tree is fitted to what the trees before it still got wrong (the
residuals), and only a small share of it (the learning rate) is kept. The
outcome here is ``lg(rate) = log(rate + 0.1)`` with squared error, starting from
the training rows' mean.

Plain choices that keep it quick, repeatable and hard to over-fit:

- **Histogram bins.** Each input is cut into at most 32 bins at quantiles of the
  fit's own training rows (:class:`Binner`); a question can only split between
  bins.
- **Minimum leaf.** A question is allowed only if each side holds at least 50
  rows of the round's subsample.
- **Subsample.** Each round fits its tree on a random 70% of the training rows,
  drawn without replacement with a fixed seed (0), so the same data give the
  same trees.

A question is chosen by the largest drop in squared error. Ties go to the first
input in the list, then the lowest bin, so the result never depends on chance
beyond the fixed seed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["Binner", "BoostedTrees", "fit_trees"]


@dataclass(frozen=True)
class Binner:
    """Cut points of each input, learned on the training rows.

    A value's bin is the number of cut points at or below it, so bin ``b`` and
    lower means "below cut point ``b``".
    """

    edges: tuple[np.ndarray, ...]
    bins: int

    @classmethod
    def of(cls, x: np.ndarray, bins: int) -> Binner:
        """Quantile cut points (``1/bins .. (bins-1)/bins``) of each column of ``x``."""
        q = np.arange(1, bins) / bins
        edges = tuple(np.unique(np.quantile(x[:, j], q)) for j in range(x.shape[1]))
        return cls(edges=edges, bins=int(bins))

    def codes(self, x: np.ndarray) -> np.ndarray:
        """Bin of every value, shape like ``x`` (small integers)."""
        out = np.empty(x.shape, dtype=np.int64)
        for j, e in enumerate(self.edges):
            out[:, j] = np.searchsorted(e, x[:, j], side="right")
        return out


def _best(cnt: np.ndarray, sm: np.ndarray, min_leaf: int) -> tuple[int, int] | None:
    """The split (input, bin) with the largest squared-error drop, from one node's histogram."""
    m = cnt[0].sum()
    total = sm[0].sum()
    cl = np.cumsum(cnt, axis=1)[:, :-1]
    sl = np.cumsum(sm, axis=1)[:, :-1]
    cr = m - cl
    sr = total - sl
    ok = (cl >= min_leaf) & (cr >= min_leaf)
    if not ok.any():
        return None
    with np.errstate(divide="ignore", invalid="ignore"):
        gain = np.where(ok, sl * sl / cl + sr * sr / cr, -np.inf) - total * total / m
    flat = int(np.argmax(gain))
    if not np.isfinite(gain.flat[flat]) or gain.flat[flat] <= 0:
        return None
    return divmod(flat, gain.shape[1])  # gain has one column fewer than the histogram


def _hist(flat: np.ndarray, g: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Row counts and residual sums per (input, bin) of one node.

    ``flat`` holds each row's bin numbered across inputs (input ``j``'s bins are
    ``j x bins .. j x bins + bins - 1``), so one count covers every input at once.
    """
    f = flat.shape[1]
    cnt = np.bincount(flat.ravel(), minlength=size).astype(float)
    sm = np.bincount(flat.ravel(), weights=np.repeat(g, f), minlength=size)
    return cnt.reshape(f, -1), sm.reshape(f, -1)


@dataclass(frozen=True)
class BoostedTrees:
    """A fitted boosted-tree model.

    Each tree is stored as three questions (root, left child, right child; input
    ``-1`` means "no question, a leaf") and four leaf values (left-left,
    left-right, right-left, right-right).

    Attributes:
        binner: The training rows' cut points.
        start: The training rows' mean outcome.
        feature: Input of each question, shape (trees, 3).
        cut: Bin of each question, shape (trees, 3).
        value: Leaf values (already times the learning rate), shape (trees, 4).
        rounds, depth, rate: The grid entry used.
    """

    binner: Binner
    start: float
    feature: np.ndarray
    cut: np.ndarray
    value: np.ndarray
    rounds: int
    depth: int
    rate: float

    def _apply(self, codes: np.ndarray, t: int) -> np.ndarray:
        f, c, v = self.feature[t], self.cut[t], self.value[t]
        n = codes.shape[0]
        left = np.where(codes[:, f[1]] > c[1], v[1], v[0]) if f[1] >= 0 else np.full(n, v[0])
        right = np.where(codes[:, f[2]] > c[2], v[3], v[2]) if f[2] >= 0 else np.full(n, v[2])
        if f[0] < 0:
            return left
        return np.where(codes[:, f[0]] > c[0], right, left)

    def predict_codes(self, codes: np.ndarray) -> np.ndarray:
        """The model's log rate for rows already turned into bins."""
        out = np.full(codes.shape[0], self.start)
        for t in range(self.feature.shape[0]):
            out += self._apply(codes, t)
        return out

    def predict(self, x: np.ndarray) -> np.ndarray:
        """The model's ``lg(rate)`` for raw inputs ``x``."""
        return self.predict_codes(self.binner.codes(np.asarray(x, dtype=float)))

    def rate_of(self, x: np.ndarray, log_offset: float) -> np.ndarray:
        """Estimated rate: ``exp(lg) - offset``, never below 0."""
        return np.maximum(np.exp(self.predict(x)) - log_offset, 0.0)


def fit_trees(
    x: np.ndarray,
    t: np.ndarray,
    *,
    rounds: int,
    depth: int,
    rate: float,
    bins: int,
    min_leaf: int,
    subsample: float,
    seed: int,
) -> BoostedTrees:
    """Fit boosted trees of depth 1 or 2 to outcome ``t`` (``lg`` rate) with squared error.

    Args:
        x: Raw inputs of the training rows, shape (rows, inputs).
        t: Outcome, shape (rows,).
        rounds: Number of trees.
        depth: Depth of each tree (1 or 2).
        rate: Learning rate (the share of each tree kept).
        bins: Histogram bins per input.
        min_leaf: Fewest subsample rows on each side of a question.
        subsample: Share of rows each round draws (without replacement).
        seed: Seed of the draws.
    """
    if depth not in (1, 2):
        raise ValueError("depth must be 1 or 2")
    x = np.asarray(x, dtype=float)
    t = np.asarray(t, dtype=float)
    if not (np.isfinite(x).all() and np.isfinite(t).all()):
        raise ValueError("tree fit needs finite inputs and outcome")
    binner = Binner.of(x, bins)
    codes = binner.codes(x)
    n, n_feat = codes.shape
    nb = bins
    size = n_feat * nb
    flat_all = (codes + np.arange(n_feat) * nb).astype(np.int32)
    take = max(1, round(subsample * n))
    rng = np.random.default_rng(seed)
    start = float(t.mean())
    pred = np.full(n, start)
    feat = np.full((rounds, 3), -1, dtype=np.int64)
    cut = np.zeros((rounds, 3), dtype=np.int64)
    val = np.zeros((rounds, 4))
    model = BoostedTrees(binner, start, feat, cut, val, rounds, depth, rate)

    def side_means(cnt: np.ndarray, sm: np.ndarray, j: int, b: int) -> tuple[float, float]:
        """Mean residual left (bin <= b) and right of a question, from a node's histogram."""
        nl, sl = cnt[j, : b + 1].sum(), sm[j, : b + 1].sum()
        return sl / nl, (sm[j].sum() - sl) / (cnt[j].sum() - nl)

    for r in range(rounds):
        g = t - pred
        sub = rng.choice(n, size=take, replace=False)
        fs, gs = flat_all[sub], g[sub]
        cnt, sm = _hist(fs, gs, size)
        root = _best(cnt, sm, min_leaf)
        if root is None:
            val[r, :] = rate * gs.mean()
        else:
            j0, b0 = root
            feat[r, 0], cut[r, 0] = root
            go_left = fs[:, j0] <= j0 * nb + b0
            if depth == 1:
                lo, hi = side_means(cnt, sm, j0, b0)
                val[r, 0] = val[r, 1] = rate * lo
                val[r, 2] = val[r, 3] = rate * hi
            else:
                # Count the smaller child directly; the larger is the parent minus it.
                n_left = int(go_left.sum())
                small = go_left if n_left <= take - n_left else ~go_left
                cnt_s, sm_s = _hist(fs[small], gs[small], size)
                rest = (cnt - cnt_s, sm - sm_s)
                hists = (
                    {1: (cnt_s, sm_s), 2: rest} if small is go_left else {1: rest, 2: (cnt_s, sm_s)}
                )
                for node, slot in ((1, 0), (2, 2)):
                    c_n, s_n = hists[node]
                    split = _best(c_n, s_n, min_leaf)
                    if split is None:
                        val[r, slot] = val[r, slot + 1] = rate * s_n[0].sum() / c_n[0].sum()
                        continue
                    feat[r, node], cut[r, node] = split
                    lo, hi = side_means(c_n, s_n, *split)
                    val[r, slot], val[r, slot + 1] = rate * lo, rate * hi
        pred += model._apply(codes, r)
    return model
