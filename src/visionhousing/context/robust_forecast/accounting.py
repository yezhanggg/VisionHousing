"""Draw-level accounting: spread county totals to towns and check that every draw adds up.

Plain-language summary
----------------------
A likely range comes from many simulated draws. Two sums must hold inside
every single draw, not just for the middle value: counties add up to the
state, and the five years add up to the five-year total. Ranges (P10, P50,
P90) are worked out only after that sum, never by adding the ranges of parts.

:func:`allocate` splits each county's total, draw by draw, over the parts of
towns inside it by fixed weights, then adds a town's parts across counties, so
a town that spans two counties gets units from both and no unit is counted
twice. :func:`check_draws` checks the two sums and that nothing is negative.
:func:`summarise` gives P10, P50 and P90 of a total computed inside each draw.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = ["AccountingError", "allocate", "check_draws", "summarise"]


class AccountingError(ValueError):
    """A draw where parts do not add to the whole, or a negative count."""


def allocate(
    county_draws: np.ndarray, counties: list[str], parts: pd.DataFrame
) -> tuple[np.ndarray, list[str]]:
    """Spread county draws to towns.

    Args:
        county_draws: Shape (draws, counties), units per county per draw.
        counties: County codes in column order.
        parts: One row per town part: ``town, county, weight`` (weights need not
            sum to one; they are normalised within each county). A county with
            no part keeps its units in a town named ``"<county>:remainder"``.

    Returns:
        (town_draws of shape (draws, towns), town names in column order).
    """
    towns = sorted(parts["town"].unique().tolist())
    extra = [f"{c}:remainder" for c in counties if c not in set(parts["county"])]
    names = towns + extra
    col = {t: i for i, t in enumerate(names)}
    out = np.zeros((county_draws.shape[0], len(names)))
    for j, county in enumerate(counties):
        grp = parts[parts["county"] == county]
        if grp.empty:
            out[:, col[f"{county}:remainder"]] += county_draws[:, j]
            continue
        w = grp["weight"].to_numpy(dtype=float)
        if w.sum() <= 0:
            w = np.ones_like(w)
        w = w / w.sum()
        for town, share in zip(grp["town"], w, strict=True):
            out[:, col[town]] += county_draws[:, j] * share
    return out, names


def check_draws(by_county_year: np.ndarray, state_total: np.ndarray, tol: float = 1e-6) -> None:
    """Check sums inside every draw.

    Args:
        by_county_year: Shape (draws, counties, years).
        state_total: Shape (draws,), the five-year state total each draw reports.
        tol: Largest gap in units allowed for rounding.
    """
    if np.any(by_county_year < -tol):
        raise AccountingError("negative units in a draw")
    by_years = by_county_year.sum(axis=1).sum(axis=1)
    by_counties = by_county_year.sum(axis=2).sum(axis=1)
    if not np.allclose(by_years, state_total, atol=tol) or not np.allclose(
        by_counties, state_total, atol=tol
    ):
        worst = float(np.max(np.abs(by_years - state_total)))
        raise AccountingError(f"draws do not add up (largest gap {worst:.6g} units)")


def summarise(total_draws: np.ndarray) -> dict[str, float]:
    """P10, P50 and P90 of a total already summed inside each draw."""
    p10, p50, p90 = np.percentile(total_draws, [10, 50, 90])
    return {"p10": float(p10), "p50": float(p50), "p90": float(p90)}
