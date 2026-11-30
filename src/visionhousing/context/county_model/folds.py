"""Which rows a fit may learn from, and how the test rows are held out.

Plain-language summary
----------------------
A test is only honest if the model never saw what it is tested on. Three rules
do that here:

- **Matured windows only.** A fit at origin ``o`` learns from past windows whose
  five target years had all happened by ``o``: origin ``o'`` with
  ``o' + L + H - 1 <= o`` (the same rule as the baseline's back-test,
  ``past_rule`` in ``assumptions/backtest.yaml``). :func:`training_rows` builds
  that list and :func:`check_training` refuses any row that breaks it.
- **Held-out places.** For the space-and-time test one Census division is left
  out of training at each origin and tested; for the named groups (Midwest, Sun
  Belt, Rust Belt) the whole group is left out. No county of the tested group
  may appear in the training rows, at any origin.
- **Grid-choice folds.** The penalty and the tree settings are chosen inside the
  training rows by five folds **grouped by state** (:func:`state_folds`): every
  county of a state sits in the same fold, so a fold's error is measured on
  states the fit did not see. The same folds give the out-of-fold errors that
  set the likely ranges.

Nothing here reads a target value; it only decides which rows go where.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from .panel import CountyPanel
from .settings import Plan

__all__ = [
    "LeakError",
    "TrainingRows",
    "check_training",
    "division_masks",
    "named_masks",
    "state_folds",
    "training_rows",
]


class LeakError(RuntimeError):
    """A training row breaks the no-look-ahead or the held-out rule."""


@dataclass(frozen=True)
class TrainingRows:
    """The rows one fit learns from.

    Attributes:
        county: County position of each row, shape (rows,).
        origin: Origin of each row, shape (rows,).
        fit_origin: The origin the fit is made at.
    """

    county: np.ndarray
    origin: np.ndarray
    fit_origin: int


def training_rows(
    plan: Plan, fit_origin: int, train_mask: np.ndarray, origins: Sequence[int]
) -> TrainingRows:
    """Every (county, origin) with the county in ``train_mask`` and the origin matured by then."""
    last = plan.matured_by(fit_origin)
    past = [o for o in origins if plan.first_origin <= o <= last]
    idx = np.flatnonzero(train_mask)
    county = np.tile(idx, len(past))
    origin = np.repeat(np.asarray(past, dtype=int), idx.size)
    return TrainingRows(county=county, origin=origin, fit_origin=int(fit_origin))


def check_training(rows: TrainingRows, plan: Plan, held_out: np.ndarray | None) -> None:
    """Raise :class:`LeakError` if a row is unmatured or belongs to a held-out county."""
    if rows.origin.size == 0:
        raise LeakError(f"no matured training rows at origin {rows.fit_origin}")
    late = rows.origin + plan.lead + plan.horizon - 1 > rows.fit_origin
    if late.any():
        raise LeakError(
            f"fit at {rows.fit_origin} would learn from unmatured origins "
            f"{sorted(set(rows.origin[late].tolist()))}"
        )
    if held_out is not None and held_out[rows.county].any():
        raise LeakError(f"fit at {rows.fit_origin} would learn from a held-out county")


def state_folds(states: np.ndarray, k: int, seed: int) -> np.ndarray:
    """Fold (0..k-1) of each row: states sorted, shuffled with ``seed``, dealt round-robin."""
    names = np.array(sorted({str(s) for s in states}), dtype=object)
    order = np.random.default_rng(seed).permutation(names.size)
    fold_of = {str(names[j]): i % k for i, j in enumerate(order)}
    return np.array([fold_of[str(s)] for s in states], dtype=int)


def division_masks(panel: CountyPanel) -> dict[str, np.ndarray]:
    """One mask per Census division present (key: the division number as text)."""
    return {str(d): panel.division == d for d in sorted(set(panel.division.tolist()))}


def named_masks(
    panel: CountyPanel, named: Mapping[str, Mapping[str, object]]
) -> dict[str, np.ndarray]:
    """One mask per named group: by Census region number or by a list of state codes."""
    out = {}
    for gid, spec in named.items():
        if "census_region" in spec:
            out[gid] = panel.region == int(spec["census_region"])  # type: ignore[arg-type]
        else:
            states = {str(s) for s in spec["states"]}  # type: ignore[union-attr]
            out[gid] = np.array([str(s) in states for s in panel.state], dtype=bool)
    return out
