"""The fifteen inputs of the county model, built from each county's record up to an origin year.

Plain-language summary
----------------------
An **origin** ``o`` is the last year a model may read. For every county and
origin this module writes fifteen numbers (the list and their exact rules are in
the ``features`` part of the fixed rules):

=================  ==============================================================
recent rate        ``lg`` of the mean yearly rate, years ``o-2..o``
five-year rate     the same over ``o-4..o``
earlier rate       the same over ``o-9..o-5``
trend              five-year rate minus earlier rate
swing              standard deviation of ``lg(rate)`` over ``o-9..o``
gap to peak        five-year rate minus ``lg`` of the county's highest yearly rate
apartment share    share of homes in buildings of 5 or more units, ``o-4..o``
2-4 unit share     share in buildings of 2 to 4 units, ``o-4..o``
empty years        share of years with no permits, ``o-9..o``
size               log of residents (the fixed 2020 count)
division rate      ``lg`` of the rest of its Census division's rate, ``o-4..o``
state rate         ``lg`` of the rest of its state's rate (division rate when alone)
national cycle     national rate ``o-2..o`` over national rate ``o-9..o``
distance           log of (1 + km) to the nearest county of 250,000 residents or more
imputed share      share of homes from imputed reports, ``o-4..o``
=================  ==============================================================

Here the yearly rate is homes authorized per 1,000 residents and
``lg(x) = log(x + 0.1)`` (the 0.1 keeps a year with no permits finite).

**No look-ahead.** :func:`features_at` is handed ``panel.until(o)``: the yearly
arrays end at ``o``, so a later year cannot be read even by mistake. The target
(:func:`target_at`) reads only the years ``o+L .. o+L+H-1``. :func:`build_table`
does both for every origin; a test fills every year after an origin with
``NaN`` and checks that the inputs at that origin are unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from .panel import STRUCTURE_TYPES, CountyPanel
from .settings import Plan

__all__ = [
    "FeatureTable",
    "build_table",
    "distance_km",
    "features_at",
    "lg",
    "national_rate_at",
    "shipped_rule_at",
    "size_classes",
    "target_at",
]


def lg(x: np.ndarray | float, offset: float) -> np.ndarray:
    """``log(x + offset)``: the model's log scale for rates (``offset`` is 0.1)."""
    return np.log(np.asarray(x, dtype=float) + offset)


def distance_km(
    lon: np.ndarray, lat: np.ndarray, to_lon: np.ndarray, to_lat: np.ndarray, radius_km: float
) -> np.ndarray:
    """Great-circle distance (haversine) from each point to the nearest of the target points."""
    if to_lon.size == 0:
        raise ValueError("no county reaches the large-county resident count")
    p1, l1 = np.radians(lat)[:, None], np.radians(lon)[:, None]
    p2, l2 = np.radians(to_lat)[None, :], np.radians(to_lon)[None, :]
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin((l2 - l1) / 2) ** 2
    d = 2 * radius_km * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return d.min(axis=1)


def _cols(panel: CountyPanel, origin: int, lo: int, hi: int) -> slice:
    """The year positions of ``origin+lo .. origin+hi`` (inclusive), checked to be inside."""
    i0, i1 = panel.index_of(origin + lo), panel.index_of(origin + hi)
    return slice(i0, i1 + 1)


def _share(num: np.ndarray, den: np.ndarray, empty: float) -> np.ndarray:
    out = np.full(num.shape, float(empty))
    np.divide(num, den, out=out, where=den > 0)
    return out


def features_at(panel: CountyPanel, origin: int, plan: Plan, distance: np.ndarray) -> np.ndarray:
    """The fifteen inputs of every county at ``origin``, shape (n, 15), in the plan's order.

    Args:
        panel: Must end at ``origin`` (pass ``panel.until(origin)``): no later year exists.
        origin: The origin year.
        plan: The fixed rules.
        distance: The distance input of every county (it does not change with the origin).

    Raises:
        ValueError: The panel holds a year after ``origin``.
    """
    if int(panel.years[-1]) != int(origin):
        raise ValueError(f"features at {origin} must be built from years <= {origin} only")
    off = plan.log_offset
    n_res = panel.residents
    tot = panel.totals()
    rate = 1000.0 * tot / n_res[:, None]
    group_codes = {"census_division": panel.division, "state": panel.state}
    out: dict[str, np.ndarray] = {}
    for spec in plan.features:
        fid, kind = str(spec["id"]), str(spec["kind"])
        if kind == "lg_mean_rate":
            s = _cols(panel, origin, *spec["years"])
            out[fid] = lg(rate[:, s].mean(axis=1), off)
        elif kind == "difference":
            a, b = spec["of"]
            out[fid] = out[a] - out[b]
        elif kind == "sd_lg_rate":
            s = _cols(panel, origin, *spec["years"])
            out[fid] = lg(rate[:, s], off).std(axis=1, ddof=int(spec.get("ddof", 0)))
        elif kind == "gap_to_own_peak":
            peak = rate[:, : panel.index_of(origin) + 1].max(axis=1)
            out[fid] = out[str(spec["of"])] - lg(peak, off)
        elif kind == "type_share":
            s = _cols(panel, origin, *spec["years"])
            idx = [STRUCTURE_TYPES.index(t) for t in spec["types"]]
            num = panel.units[:, s, :][:, :, idx].sum(axis=(1, 2))
            out[fid] = _share(num, tot[:, s].sum(axis=1), plan.empty_window_share)
        elif kind == "zero_year_share":
            s = _cols(panel, origin, *spec["years"])
            out[fid] = (tot[:, s] == 0).mean(axis=1)
        elif kind == "log_residents":
            out[fid] = np.log(n_res)
        elif kind == "lg_group_rate_county_left_out":
            s = _cols(panel, origin, *spec["years"])
            years = s.stop - s.start
            own_u = tot[:, s].sum(axis=1)
            codes = np.asarray(group_codes[str(spec["group"])])
            _, inv = np.unique(codes, return_inverse=True)
            g_u = np.bincount(inv, weights=own_u)[inv] - own_u
            g_n = np.bincount(inv, weights=n_res)[inv] - n_res
            val = np.full(n_res.shape, np.nan)
            np.divide(1000.0 * g_u, years * g_n, out=val, where=g_n > 0)
            res = lg(val, off)
            alone = spec.get("when_alone")
            if alone:
                res = np.where(g_n > 0, res, out[str(alone)])
            elif not (g_n > 0).all():
                raise ValueError(f"{fid}: a county is alone in its group")
            out[fid] = res
        elif kind == "national_rate_ratio":
            top = _cols(panel, origin, *spec["top_years"])
            bot = _cols(panel, origin, *spec["bottom_years"])
            a = tot[:, top].sum() / (top.stop - top.start)
            b = tot[:, bot].sum() / (bot.stop - bot.start)
            out[fid] = np.full(n_res.shape, a / b if b > 0 else np.nan)
        elif kind == "log1p_km_to_large_county":
            out[fid] = np.log1p(distance)
        elif kind == "imputed_share":
            s = _cols(panel, origin, *spec["years"])
            t = tot[:, s].sum(axis=1)
            imp = t - panel.reported[:, s].sum(axis=1)
            out[fid] = np.clip(_share(imp, t, plan.empty_window_share), 0.0, 1.0)
        else:
            raise ValueError(f"feature {fid}: unknown kind {kind!r}")
    return np.column_stack([out[f] for f in plan.feature_ids])


def target_at(panel: CountyPanel, origin: int, plan: Plan) -> np.ndarray:
    """Homes authorized in ``origin+L .. origin+L+H-1`` per county (``NaN`` past the record)."""
    first = origin + plan.lead
    last = first + plan.horizon - 1
    if last > int(panel.years[-1]):
        return np.full(panel.n, np.nan)
    s = slice(panel.index_of(first), panel.index_of(last) + 1)
    return panel.totals()[:, s].sum(axis=1)


def shipped_rule_at(panel: CountyPanel, origin: int) -> np.ndarray:
    """The shipped fallback rule as a rate: mean yearly rate of ``o-2..o``, held flat."""
    s = _cols(panel, origin, -2, 0)
    return (1000.0 * panel.totals()[:, s] / panel.residents[:, None]).mean(axis=1)


def national_rate_at(panel: CountyPanel, origin: int) -> float:
    """National mean rate of ``o-4..o``: all kept counties' homes over all their residents."""
    s = _cols(panel, origin, -4, 0)
    return float(1000.0 * panel.totals()[:, s].sum() / (5 * panel.residents.sum()))


@dataclass(frozen=True)
class FeatureTable:
    """Inputs, targets and the two reference rules for every county and origin.

    Attributes:
        panel: The panel the table was built from.
        origins: Origins, ascending (first origin to the last year).
        inputs: Inputs by origin, each shape (n, 15).
        counts: Target counts by origin, shape (n,) (``NaN`` when the window is not over).
        shipped_rule: The shipped rule's rate by origin, shape (n,).
        national: The national mean rate by origin (one number).
        distance: The distance input in km before the log, shape (n,).
        size_class: Size class of each county (0 smallest to ``size_classes - 1``).
        size_breaks: The resident counts that split the size classes.
        horizon: Target years per window (``H``).
    """

    panel: CountyPanel
    origins: tuple[int, ...]
    inputs: Mapping[int, np.ndarray]
    counts: Mapping[int, np.ndarray]
    shipped_rule: Mapping[int, np.ndarray]
    national: Mapping[int, float]
    distance: np.ndarray
    size_class: np.ndarray
    size_breaks: tuple[float, ...]
    horizon: int

    def rate(self, origin: int) -> np.ndarray:
        """The real target rate ``1000 x Y / (H x N)`` at ``origin`` (``NaN`` if not over)."""
        return 1000.0 * self.counts[origin] / (self.horizon * self.panel.residents)


def size_classes(residents: np.ndarray, k: int) -> tuple[np.ndarray, tuple[float, ...]]:
    """Split counties into ``k`` classes at the quantiles of residents (class 0 = smallest)."""
    breaks = tuple(float(b) for b in np.quantile(residents, np.arange(1, k) / k))
    return np.searchsorted(np.asarray(breaks), residents, side="right"), breaks


def build_table(
    panel: CountyPanel,
    plan: Plan,
    *,
    origins: Sequence[int] | None = None,
    distance_spec: Mapping[str, object] | None = None,
) -> FeatureTable:
    """Inputs and targets for every origin, each built from years <= its origin only."""
    spec = distance_spec or next(
        f for f in plan.features if f["kind"] == "log1p_km_to_large_county"
    )
    dist = distance_km(
        panel.lon,
        panel.lat,
        panel.large_lon,
        panel.large_lat,
        float(spec["earth_radius_km"]),  # type: ignore[arg-type]
    )
    origins = tuple(origins or range(plan.first_origin, int(panel.years[-1]) + 1))
    inputs, counts, sr, nat = {}, {}, {}, {}
    for o in origins:
        cut = panel.until(o)
        inputs[o] = features_at(cut, o, plan, dist)
        sr[o] = shipped_rule_at(cut, o)
        nat[o] = national_rate_at(cut, o)
        counts[o] = target_at(panel, o, plan)
    classes, breaks = size_classes(panel.residents, plan.size_classes)
    return FeatureTable(
        panel, origins, inputs, counts, sr, nat, dist, classes, breaks, plan.horizon
    )
