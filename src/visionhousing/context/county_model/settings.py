"""Read the county model's settings and turn the fixed rules into one plain object.

Plain-language summary
----------------------
All numbers the county model uses live in ``assumptions/context/county_model.yaml``.
The ``scoring`` block holds the rules fixed before any fit on real data (its
fingerprint is checked by :mod:`.prereg`); the rest holds file locations, the
static file's size budget, labels and sentence templates.

:func:`load_settings` reads the file. :func:`plan_from` reads the ``scoring``
block into a :class:`Plan`, a frozen object with one named field per rule, so the
rest of the code never digs through nested dictionaries.
:func:`with_overrides` applies the smaller settings of the synthetic example
(the ``fixture`` block) to a copy of the block; a real run never calls it.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

__all__ = [
    "PREREG_PATH",
    "ROOT",
    "SETTINGS_PATH",
    "Plan",
    "load_settings",
    "plan_from",
    "resolve",
    "with_overrides",
]

ROOT = Path(__file__).resolve().parents[4]
"""The repository folder (``src/visionhousing/context/county_model`` is four levels down)."""
SETTINGS_PATH = ROOT / "assumptions" / "context" / "county_model.yaml"
PREREG_PATH = ROOT / "assumptions" / "context" / "county_model_prereg.yaml"


def load_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Read ``assumptions/context/county_model.yaml`` (or the file given)."""
    p = Path(path) if path is not None else SETTINGS_PATH
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def resolve(path: str | Path, root: Path | None = None) -> Path:
    """A settings path made absolute against the repository folder (or ``root``)."""
    p = Path(path)
    return p if p.is_absolute() else (root or ROOT) / p


def with_overrides(scoring: Mapping[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of the ``scoring`` block with dotted keys replaced (``"models.trees.grid"``)."""
    out = copy.deepcopy(dict(scoring))
    for dotted, value in (overrides or {}).items():
        node = out
        parts = str(dotted).split(".")
        for key in parts[:-1]:
            if key not in node:
                raise KeyError(f"override {dotted}: no key {key!r}")
            node = node[key]
        if parts[-1] not in node:
            raise KeyError(f"override {dotted}: no key {parts[-1]!r}")
        node[parts[-1]] = copy.deepcopy(value)
    return out


@dataclass(frozen=True)
class Plan:
    """The fixed rules of the county model, read from the ``scoring`` block.

    Attributes:
        first_year, last_year: The permit years read (1990 to 2025).
        lead, horizon: Years from an origin to its first target year, and target years.
        log_offset: The 0.1 in ``lg(x) = log(x + 0.1)``.
        first_origin: The first origin with ten years of history (1999).
        features: The feature list, in order (each a mapping with ``id`` and ``kind``).
        empty_window_share: The value of a share whose window holds no homes.
        penalty_grid: Ridge penalties tried for the Poisson model.
        poisson_max_iterations, poisson_tolerance: When IRLS stops.
        tree_grid: (rounds, depth, learning rate) tried for the trees.
        tree_bins, tree_min_leaf, tree_subsample, tree_seed: Tree settings.
        inner_folds, fold_seed: The grid-choice folds (grouped by state).
        oot_from, oot_to: The out-of-time origins (``oot_to`` resolved to a year).
        named: Named hold-out groups: id -> {"label", "census_region" or "states"}.
        levels: The range's two levels (0.1 and 0.9).
        size_classes, min_class_errors: The error pool's split by size.
        band: The coverage band (0.75 to 0.85).
        margin: The words rule's relative margin (0.05).
        trend_cuts, trend_names: The trend classes.
        growth: The growth-types block as read.
        permutation: The permutation-importance block as read.
        dependence: The partial-dependence block as read.
        contributions_top: Contributions listed per county.
        recode: Permit-file county codes read under another code (old code -> new code).
        time_shock: The range pool's time-shock rule (Amendment 1), or ``None``.
        raw: The whole block as read (for the fingerprint and the payload).
    """

    first_year: int
    last_year: int
    lead: int
    horizon: int
    log_offset: float
    first_origin: int
    features: tuple[Mapping[str, Any], ...]
    empty_window_share: float
    penalty_grid: tuple[float, ...]
    poisson_max_iterations: int
    poisson_tolerance: float
    tree_grid: tuple[tuple[int, int, float], ...]
    tree_bins: int
    tree_min_leaf: int
    tree_subsample: float
    tree_seed: int
    inner_folds: int
    fold_seed: int
    oot_from: int
    oot_to: int
    named: Mapping[str, Mapping[str, Any]]
    levels: tuple[float, float]
    size_classes: int
    min_class_errors: int
    band: tuple[float, float]
    margin: float
    trend_cuts: tuple[float, float]
    trend_names: tuple[str, str, str]
    growth: Mapping[str, Any]
    permutation: Mapping[str, Any]
    dependence: Mapping[str, Any]
    contributions_top: int
    recode: Mapping[str, str]
    time_shock: Mapping[str, Any] | None
    raw: Mapping[str, Any]

    @property
    def feature_ids(self) -> tuple[str, ...]:
        """The feature ids, in order."""
        return tuple(str(f["id"]) for f in self.features)

    @property
    def last_matured(self) -> int:
        """The newest origin whose target years have all happened (2019 for 2025, L 2, H 5)."""
        return self.last_year - self.lead - self.horizon + 1

    def matured_by(self, origin: int) -> int:
        """The newest past origin a fit at ``origin`` may learn from (``o - L - H + 1``)."""
        return int(origin) - self.lead - self.horizon + 1

    def oot_origins(self, step: int = 1) -> tuple[int, ...]:
        """The out-of-time origins; ``step = 2`` is the pre-stated fallback (every second one)."""
        return tuple(range(self.oot_from, self.oot_to + 1, int(step)))


def plan_from(scoring: Mapping[str, Any]) -> Plan:
    """Read the ``scoring`` block into a :class:`Plan` (raises ``KeyError`` on a missing rule)."""
    t = scoring["target"]
    feats = scoring["features"]
    models = scoring["models"]
    po, tr, grid = models["poisson"], models["trees"], models["grid_choice"]
    hold = scoring["holdouts"]
    rng = scoring["ranges"]
    first_year, last_year = int(t["first_year"]), int(t["last_year"])
    lead, horizon = int(t["lead_years"]), int(t["horizon_years"])
    oot = hold["out_of_time"]
    to = oot["origins_to"]
    oot_to = last_year - lead - horizon + 1 if to == "last_matured" else int(to)
    trend = scoring["trend_class"]
    return Plan(
        first_year=first_year,
        last_year=last_year,
        lead=lead,
        horizon=horizon,
        log_offset=float(t["log_offset"]),
        first_origin=int(feats["first_origin"]),
        features=tuple(feats["list"]),
        empty_window_share=float(feats["empty_window_share"]),
        penalty_grid=tuple(float(x) for x in po["penalty_grid"]),
        poisson_max_iterations=int(po["max_iterations"]),
        poisson_tolerance=float(po["tolerance"]),
        tree_grid=tuple((int(r), int(d), float(lr)) for r, d, lr in tr["grid"]),
        tree_bins=int(tr["bins"]),
        tree_min_leaf=int(tr["min_leaf"]),
        tree_subsample=float(tr["subsample"]),
        tree_seed=int(tr["seed"]),
        inner_folds=int(grid["folds"]),
        fold_seed=int(grid["seed"]),
        oot_from=int(oot["origins_from"]),
        oot_to=oot_to,
        named=dict(hold["named"]["groups"]),
        levels=(float(rng["levels"][0]), float(rng["levels"][1])),
        size_classes=int(rng["size_classes"]),
        min_class_errors=int(rng["min_class_errors"]),
        band=(float(scoring["measures"]["band"][0]), float(scoring["measures"]["band"][1])),
        margin=float(scoring["words_rule"]["relative_margin"]),
        trend_cuts=(float(trend["cuts"][0]), float(trend["cuts"][1])),
        trend_names=tuple(str(x) for x in trend["names"]),  # type: ignore[arg-type]
        growth=dict(scoring["growth_types"]),
        permutation=dict(scoring["explain"]["permutation"]),
        dependence=dict(scoring["explain"]["dependence"]),
        contributions_top=int(scoring["explain"]["contributions"]["top"]),
        recode={str(k): str(v["to"]) for k, v in (scoring["counties"].get("recode") or {}).items()},
        time_shock=rng.get("time_shock"),
        raw=scoring,
    )
