"""Growth types: K-means sorts counties into growing, steady and shrinking from five recent facts.

Plain-language summary
----------------------
The question asked is "which counties are growing, which are steady, which are
shrinking?", so the number of types is fixed at three. **K-means** puts each
county in the type whose centre is nearest, then moves each centre to the mean of
its counties, and repeats until nothing changes. The five inputs, each turned
into a z-score over the kept counties so none outweighs the others by its unit:

1. ``lg`` of the county's mean permit rate, 2021 to 2025;
2. its permit trend at origin 2025 (five-year rate against the earlier rate);
3. population change 2020 to 2025, percent of July 2020;
4. net domestic migration 2021 to 2025 per 1,000 residents of July 2020;
5. natural change (births minus deaths) 2021 to 2025 per 1,000 residents.

Start points are chosen by **k-means++** (each new start is drawn with
probability rising with its distance from the starts already chosen). The whole
run is repeated 20 times from one fixed seed (0) and the run with the lowest
within-type sum of squares is kept, so the same data always give the same types.
Types are named by their centre's population change: highest "growing", middle
"steady", lowest "shrinking".

The types are **today's** (2020 to 2025). They are used only to group past
errors and to colour the map, never as an input to any fit (the population
change overlaps the only target window it could explain). The page also prints
the within-type sum of squares for 2 to 6 types and says plainly that three is the
question asked, not a finding.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

__all__ = ["GrowthTypes", "growth_inputs", "growth_types", "kmeans"]


def _plus_plus(z: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    n = z.shape[0]
    centres = [z[int(rng.integers(n))]]
    d2 = ((z - centres[0]) ** 2).sum(axis=1)
    for _ in range(1, k):
        total = d2.sum()
        pick = int(rng.integers(n)) if total <= 0 else int(rng.choice(n, p=d2 / total))
        centres.append(z[pick])
        d2 = np.minimum(d2, ((z - z[pick]) ** 2).sum(axis=1))
    return np.array(centres)


def _lloyd(
    z: np.ndarray, centres: np.ndarray, max_iterations: int
) -> tuple[np.ndarray, np.ndarray, float]:
    labels = np.full(z.shape[0], -1)
    for _ in range(max_iterations):
        d2 = ((z[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        new = d2.argmin(axis=1)
        if (new == labels).all():
            break
        labels = new
        for j in range(centres.shape[0]):
            members = z[labels == j]
            if members.size:
                centres[j] = members.mean(axis=0)
            else:  # an empty type takes the point farthest from its centre
                far = int(d2[np.arange(z.shape[0]), labels].argmax())
                centres[j] = z[far]
    d2 = ((z[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
    labels = d2.argmin(axis=1)
    wcss = float(d2[np.arange(z.shape[0]), labels].sum())
    return labels, centres, wcss


def kmeans(
    z: np.ndarray, k: int, *, restarts: int, seed: int, max_iterations: int
) -> tuple[np.ndarray, np.ndarray, float]:
    """K-means with k-means++ starts, ``restarts`` runs from one seed; lowest sum of squares kept.

    Returns:
        (labels, centres, within-type sum of squares).
    """
    rng = np.random.default_rng(seed)
    best: tuple[np.ndarray, np.ndarray, float] | None = None
    for _ in range(restarts):
        res = _lloyd(z, _plus_plus(z, k, rng).copy(), max_iterations)
        if best is None or res[2] < best[2]:
            best = res
    if best is None:
        raise ValueError("restarts must be at least 1")
    return best


def growth_inputs(
    five_year_lg: np.ndarray, trend: np.ndarray, components: Mapping[str, np.ndarray]
) -> np.ndarray:
    """The five inputs (before z-scores), shape (counties, 5)."""
    first = components["pop_first"]
    return np.column_stack(
        [
            five_year_lg,
            trend,
            100.0 * (components["pop_last"] - first) / first,
            1000.0 * components["domestic"] / first,
            1000.0 * components["natural"] / first,
        ]
    )


@dataclass(frozen=True)
class GrowthTypes:
    """Growth types of the kept counties.

    Attributes:
        type: Type index of each county (0 growing, 1 steady, 2 shrinking).
        names: Type names, in index order.
        centres: Centre of each type in the inputs' own units, shape (3, 5).
        counts: Counties per type.
        wcss: Within-type sum of squares (z units) for each k reported.
    """

    type: np.ndarray
    names: tuple[str, ...]
    centres: np.ndarray
    counts: np.ndarray
    wcss: Mapping[int, float]


def growth_types(raw: np.ndarray, settings: Mapping[str, Any]) -> GrowthTypes:
    """Sort counties into the fixed number of types and name them (see the module text)."""
    ok = np.isfinite(raw).all(axis=1)
    if not ok.all():
        raise ValueError("growth types need every input for every kept county")
    mean, sd = raw.mean(axis=0), raw.std(axis=0)
    z = (raw - mean) / np.where(sd > 0, sd, 1.0)
    k = int(settings["k"])
    kw = {
        "restarts": int(settings["restarts"]),
        "seed": int(settings["seed"]),
        "max_iterations": int(settings["max_iterations"]),
    }
    labels, centres_z, _ = kmeans(z, k, **kw)
    report: Sequence[int] = settings.get("also_report_k") or ()
    wcss = {int(j): kmeans(z, int(j), **kw)[2] for j in report}
    # Name by the centre's population change (input 3), highest first.
    order = np.argsort(-centres_z[:, 2], kind="stable")
    remap = np.empty(k, dtype=int)
    remap[order] = np.arange(k)
    names = tuple(str(x) for x in settings["names"])
    centres = centres_z[order] * np.where(sd > 0, sd, 1.0) + mean
    typ = remap[labels]
    return GrowthTypes(
        type=typ,
        names=names,
        centres=centres,
        counts=np.bincount(typ, minlength=k),
        wcss=wcss,
    )
