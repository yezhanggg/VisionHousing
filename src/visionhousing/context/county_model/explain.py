"""Explain the fits in plain sentences: coefficients, input importance and partial dependence.

Plain-language summary
----------------------
Four views, each written as numbers and one generated sentence (templates in
the ``words`` part of ``assumptions/context/county_model.yaml``):

- **Coefficients** (:func:`coefficients`) of the Poisson model on scaled inputs.
  A rate-like input reads "a county whose recent rate is twice as high gets an
  estimate about x% higher, other things equal"; other inputs read "one standard
  deviation higher". The doubling is worked out at the median county, because
  ``lg`` adds 0.1 before the log.
- **Permutation importance** (:func:`permutation_importance`): shuffle one input
  across the held-out rows of every out-of-time origin (each row keeps its own
  origin's fit) and see how much the median miss rises. An input the model does
  not use rises by about zero. Twenty shuffles from seed 0; the spread is their
  standard deviation.
- **Partial dependence** (:func:`partial_dependence`): set one input to 20 values
  from its 5th to its 95th percentile for every county at the newest origin,
  keep the other inputs as they are, and average the estimated rate.
- **Contributions** (:func:`contributions`): for one county, the Poisson
  coefficient times the county's scaled value, largest three by size.

These describe the fitted model, not the world: "the model gives a higher
estimate when..." never means "this input makes permits rise".
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from .features import FeatureTable, lg
from .poisson import PoissonFit
from .settings import Plan
from .study import OriginFit
from .trees import BoostedTrees

__all__ = [
    "coefficients",
    "contributions",
    "display_text",
    "display_value",
    "estimate_with",
    "fmt_pct",
    "partial_dependence",
    "permutation_importance",
    "permutation_rises",
]


def fmt_pct(x: float) -> str:
    """A share as words-ready percent text: ``0.124 -> "12%"``, under 1% -> ``"less than 1%"``."""
    v = abs(float(x)) * 100.0
    if not np.isfinite(v):
        return "not known"
    if v < 1.0:
        return "less than 1%"
    return f"{v:.0f}%"


def _num(x: float) -> str:
    v = float(x)
    if abs(v) >= 100:
        return f"{v:,.0f}"
    if abs(v) >= 10:
        return f"{v:.1f}"
    return f"{v:.2f}"


def display_value(kind: str, x: float, log_offset: float) -> float:
    """An input's value in the unit it is written in (a rate, a ratio, residents, km, a share)."""
    if kind == "rate":
        return max(float(np.exp(x)) - log_offset, 0.0)
    if kind in ("ratio", "peak_share"):
        return float(np.exp(x))
    if kind == "residents":
        return float(np.exp(x))
    if kind == "km":
        return float(np.expm1(x))
    return float(x)


def display_text(kind: str, x: float, log_offset: float, units: Mapping[str, str]) -> str:
    """An input's value as words, from the ``display_units`` templates."""
    v = display_value(kind, x, log_offset)
    if kind in ("share", "peak_share"):
        num = f"{100.0 * v:.0f}%"
    elif kind == "residents":
        num = f"{v:,.0f}"
    else:
        num = _num(v)
    return str(units.get(kind, "{v}")).format(v=num)


def estimate_with(model: PoissonFit | BoostedTrees, x: np.ndarray, log_offset: float) -> np.ndarray:
    """A fitted model's estimated rate for raw inputs ``x``."""
    if isinstance(model, PoissonFit):
        return model.rate(x)
    return model.rate_of(x, log_offset)


def coefficients(
    fit: PoissonFit,
    rows_x: np.ndarray,
    plan: Plan,
    words: Mapping[str, Any],
    feature_words: Mapping[str, Mapping[str, Any]],
) -> dict[str, list[Any]]:
    """The Poisson coefficients, one sentence each (columns: feature, label, value, sentence)."""
    off = plan.log_offset
    out: dict[str, list[Any]] = {"feature": [], "label": [], "value": [], "sentence": []}
    for j, fid in enumerate(plan.feature_ids):
        fw = feature_words.get(fid, {})
        label = str(fw.get("label", fid))
        b, sd = float(fit.coef[j]), float(fit.scaler.sd[j])
        if fw.get("sentence") == "doubling" and sd > 0:
            if fw.get("doubling_of") == "lg_rate":
                m = float(np.median(np.maximum(np.exp(rows_x[:, j]) - off, 0.0)))
                step = float(lg(2.0 * m, off) - lg(m, off))
            else:
                step = float(np.log(2.0))
            change = float(np.expm1(b / sd * step))
            text = str(words["coefficient_doubling"])
        else:
            change = float(np.expm1(b))
            text = str(words["coefficient_sd"])
        direction = words["direction_up"] if change >= 0 else words["direction_down"]
        sentence = text.format(
            label=label, pct=fmt_pct(change), direction=direction, sd_words="one standard deviation"
        )
        out["feature"].append(fid)
        out["label"].append(label)
        out["value"].append(b)
        out["sentence"].append(sentence)
    return out


def _miss(est: np.ndarray, lg_actual: np.ndarray, off: float) -> float:
    return float(np.median(np.abs(lg(est, off) - lg_actual)))


def permutation_rises(
    estimators: Sequence[Callable[[np.ndarray], np.ndarray]],
    blocks: Sequence[np.ndarray],
    lg_actual: np.ndarray,
    *,
    repeats: int,
    seed: int,
    log_offset: float,
) -> np.ndarray:
    """Rise in the pooled median miss when each input is shuffled, shape (repeats, inputs).

    ``blocks[i]`` are the raw inputs of the rows that ``estimators[i]`` estimates (one
    block per origin); an input is shuffled across the pooled rows of every block,
    and each row keeps its own block's estimator.
    """
    x_all = np.concatenate(list(blocks), axis=0)
    cuts = np.cumsum([0, *[b.shape[0] for b in blocks]])

    def pooled(x_perm: np.ndarray) -> np.ndarray:
        return np.concatenate(
            [est(x_perm[cuts[i] : cuts[i + 1]]) for i, est in enumerate(estimators)]
        )

    rng = np.random.default_rng(seed)
    base = _miss(pooled(x_all), lg_actual, log_offset)
    rises = np.zeros((repeats, x_all.shape[1]))
    for r in range(repeats):
        for j in range(x_all.shape[1]):
            x_perm = x_all.copy()
            x_perm[:, j] = x_all[rng.permutation(x_all.shape[0]), j]
            rises[r, j] = _miss(pooled(x_perm), lg_actual, log_offset) - base
    return rises


def permutation_importance(
    fits: Sequence[OriginFit],
    table: FeatureTable,
    plan: Plan,
    model_id: str,
    words: Mapping[str, Any],
    feature_words: Mapping[str, Mapping[str, Any]],
) -> dict[str, list[Any]]:
    """Permutation importance of one model over the out-of-time fits (see the module text).

    Returns columns ``feature, label, rise, sd, sentence``, largest rise first.
    """
    off = plan.log_offset
    spec = plan.permutation
    use = [f for f in fits if model_id in f.models and f.models[model_id].fitted is not None]
    out: dict[str, list[Any]] = {"feature": [], "label": [], "rise": [], "sd": [], "sentence": []}
    if not use:
        return out

    def estimator(model: PoissonFit | BoostedTrees) -> Callable[[np.ndarray], np.ndarray]:
        return lambda x: estimate_with(model, x, off)

    rises = permutation_rises(
        [estimator(f.models[model_id].fitted) for f in use],  # type: ignore[arg-type]
        [table.inputs[f.origin][f.target] for f in use],
        np.concatenate([lg(table.rate(f.origin)[f.target], off) for f in use]),
        repeats=int(spec["repeats"]),
        seed=int(spec["seed"]),
        log_offset=off,
    )
    mean, sd = rises.mean(axis=0), rises.std(axis=0)
    for j in np.argsort(-mean, kind="stable"):
        fid = plan.feature_ids[j]
        label = str(feature_words.get(fid, {}).get("label", fid))
        out["feature"].append(fid)
        out["label"].append(label)
        out["rise"].append(float(mean[j]))
        out["sd"].append(float(sd[j]))
        out["sentence"].append(
            str(words["importance_sentence"]).format(
                label=label, rise=f"{mean[j]:.3f}", sd=f"{sd[j]:.3f}"
            )
        )
    return out


def partial_dependence(
    model: PoissonFit | BoostedTrees,
    rows_x: np.ndarray,
    features: Sequence[str],
    plan: Plan,
    words: Mapping[str, Any],
    feature_words: Mapping[str, Mapping[str, Any]],
    units: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Mean estimated rate as one input moves from its 5th to its 95th percentile.

    Each entry: ``feature``, ``label``, ``x`` (the input as the model reads it),
    ``x_shown`` (the same in its own unit, for example a rate rather than its log),
    ``y`` (mean estimated rate) and the sentence.
    """
    units = units or {}
    spec = plan.dependence
    points = int(spec["points"])
    lo_p, hi_p = float(spec["from_percentile"]), float(spec["to_percentile"])
    off = plan.log_offset
    out = []
    for fid in features:
        j = plan.feature_ids.index(fid)
        lo, hi = np.percentile(rows_x[:, j], [lo_p, hi_p])
        grid = np.linspace(lo, hi, points)
        ys = []
        for v in grid:
            x_set = rows_x.copy()
            x_set[:, j] = v
            ys.append(float(estimate_with(model, x_set, off).mean()))
        fw = feature_words.get(fid, {})
        label = str(fw.get("label", fid))
        kind = str(fw.get("display", "plain"))
        out.append(
            {
                "feature": fid,
                "label": label,
                "x": [float(v) for v in grid],
                "x_shown": [display_value(kind, v, off) for v in grid],
                "x_unit": kind,
                "y": ys,
                "sentence": str(words["dependence_sentence"]).format(
                    label=label,
                    lo=display_text(kind, grid[0], off, units),
                    hi=display_text(kind, grid[-1], off, units),
                    y0=_num(ys[0]),
                    y1=_num(ys[-1]),
                ),
            }
        )
    return out


def contributions(fit: PoissonFit, rows_x: np.ndarray, top: int) -> tuple[np.ndarray, np.ndarray]:
    """Each row's ``top`` largest contributions: (input positions, values), shape (rows, top)."""
    c = fit.contributions(rows_x)
    order = np.argsort(-np.abs(c), axis=1, kind="stable")[:, :top]
    return order, np.take_along_axis(c, order, axis=1)
