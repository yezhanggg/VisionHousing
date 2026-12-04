"""The rolling-origin plan: what a forecast made in a past year could see, and what it forecasts.

Plain-language summary
----------------------
To test a forecast fairly on past years, each test pretends to stand at a past
moment. The *origin* is the last year of permits the forecast may read. The
shipped tool reads permits up to 2025, is dated December 2026 and forecasts
2027-2031: a one-year gap (the "lead" of two years from the origin to the first
forecast year) and a five-year window. Every past test mirrors that: origin
``o``, decision date in December of ``o + 1``, forecast years ``o + 2`` to
``o + 6``.

A fitted model may learn only from earlier origins whose five forecast years
had all been published by the decision date (:func:`matured_origins`). An input
counts only if it was published by the decision date (:func:`input_cutoff_violations`).
:func:`split_manifest` writes one row per origin with all of this, and
:func:`check_no_leak` refuses a manifest where any later year slips in.

Towns that span two counties go whole into one fold (:func:`assign_whole_folds`,
:func:`check_whole_folds`), so the same town is never on both sides of a test.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

import pandas as pd

__all__ = [
    "LeakError",
    "SplitPlan",
    "assign_whole_folds",
    "check_no_leak",
    "check_whole_folds",
    "input_cutoff_violations",
    "latest_vintage",
    "matured_origins",
    "split_manifest",
]


class LeakError(ValueError):
    """A training row, input or target would use information from after the decision date."""


@dataclass(frozen=True)
class SplitPlan:
    """The mirrored lead and window, and the data span.

    Attributes:
        lead: Years from the origin to the first forecast year (2: origin 2025, first year 2027).
        horizon: Forecast years (5).
        first_data_year: First year of the permit record.
        last_data_year: Last published year.
        history_years: Years of history an origin needs (trailing five-year mean: 5).
        decision_month_day: Month and day of the decision date in year ``origin + 1``.
        release_month_day: Assumed publication month and day of year ``y``'s annual
            file, in year ``y + 1`` (a revised-history convention, not an archive date).
        min_training_origins: Fewest matured origins a fitted model needs to be scored.
    """

    lead: int = 2
    horizon: int = 5
    first_data_year: int = 1990
    last_data_year: int = 2025
    history_years: int = 5
    decision_month_day: tuple[int, int] = (12, 2)
    release_month_day: tuple[int, int] = (5, 31)
    min_training_origins: int = 5

    @property
    def first_origin(self) -> int:
        """First origin with a full history behind it."""
        return self.first_data_year + self.history_years - 1

    @property
    def last_scored_origin(self) -> int:
        """Last origin whose whole window is published."""
        return self.last_data_year - self.lead - self.horizon + 1

    def decision_date(self, origin: int) -> date:
        """The date a forecast at ``origin`` is made (mirrors the shipped as-of date)."""
        return date(origin + 1, *self.decision_month_day)

    def release_date(self, year: int) -> date:
        """Assumed publication date of the annual file for ``year``."""
        return date(year + 1, *self.release_month_day)

    def target_years(self, origin: int) -> list[int]:
        """The five forecast years of ``origin``."""
        start = origin + self.lead
        return list(range(start, start + self.horizon))


def matured_origins(plan: SplitPlan, origin: int) -> list[int]:
    """Earlier origins whose whole window was published by ``origin``'s decision date."""
    cutoff = plan.decision_date(origin)
    out = []
    for o in range(plan.first_origin, origin):
        if plan.release_date(plan.target_years(o)[-1]) <= cutoff:
            out.append(o)
    return out


def latest_vintage(vintages: Mapping[str, date], cutoff: date) -> str | None:
    """The newest vintage published by ``cutoff`` (``None`` if none was)."""
    ok = [(d, v) for v, d in vintages.items() if d <= cutoff]
    return max(ok)[1] if ok else None


def split_manifest(
    plan: SplitPlan,
    origins: Iterable[int],
    population_vintages: Mapping[str, date] | None = None,
    population_used: str | None = None,
) -> pd.DataFrame:
    """One row per outer origin: dates, inputs, training origins, forecast years, eligibility.

    ``population_vintages`` maps a population vintage name to its publication
    date; ``population_used`` names the vintage a feature reads at every origin
    (for example a fixed 2020 base). The row says which vintage was really
    available and whether the fixed one is a look-ahead (``population_strict``).
    """
    rows = []
    for o in origins:
        decision = plan.decision_date(o)
        train = matured_origins(plan, o)
        targets = plan.target_years(o)
        row = {
            "origin": o,
            "decision_date": decision.isoformat(),
            "inputs_first_year": plan.first_data_year,
            "inputs_last_year": o,
            "inputs_last_release": plan.release_date(o).isoformat(),
            "training_origins": f"{train[0]}-{train[-1]}" if train else "",
            "n_training_origins": len(train),
            "training_outcome_last_year": plan.target_years(train[-1])[-1] if train else None,
            "target_first_year": targets[0],
            "target_last_year": targets[-1],
            "outcome_published": plan.release_date(targets[-1]).isoformat(),
            "scorable": targets[-1] <= plan.last_data_year,
            "fitted_eligible": len(train) >= plan.min_training_origins,
        }
        if population_vintages is not None:
            avail = latest_vintage(population_vintages, decision)
            row["population_available"] = avail or ""
            if population_used is not None:
                used_date = population_vintages.get(population_used)
                row["population_strict"] = bool(used_date and used_date <= decision)
        rows.append(row)
    return pd.DataFrame(rows)


def check_no_leak(plan: SplitPlan, manifest: pd.DataFrame) -> None:
    """Raise :class:`LeakError` if any row reads or learns from after its decision date."""
    for row in manifest.to_dict("records"):
        o = int(row["origin"])
        decision = plan.decision_date(o)
        if plan.release_date(int(row["inputs_last_year"])) > decision:
            raise LeakError(f"origin {o}: inputs to {row['inputs_last_year']} not yet published")
        if int(row["target_first_year"]) <= o:
            raise LeakError(f"origin {o}: forecast years start at or before the origin")
        last = row.get("training_outcome_last_year")
        known = last is not None and not pd.isna(last)
        if known and plan.release_date(int(last)) > decision:
            raise LeakError(f"origin {o}: training outcomes to {int(last)} not yet published")


def input_cutoff_violations(inputs: pd.DataFrame, decision: date) -> pd.DataFrame:
    """Inputs published after ``decision`` (columns ``field, release_date``; empty when clean)."""
    released = pd.to_datetime(inputs["release_date"]).dt.date
    return inputs[released > decision]


def assign_whole_folds(parts: pd.DataFrame, fold_of_county: Mapping[str, int]) -> dict[str, int]:
    """Put each town in one fold: the fold of the county holding most of its weight.

    ``parts`` has one row per town part: ``town, county, weight``. Ties go to
    the lowest county code, so the assignment is repeatable.
    """
    out = {}
    for town, grp in parts.groupby("town", sort=True):
        top = grp.sort_values(["weight", "county"], ascending=[False, True]).iloc[0]
        out[town] = int(fold_of_county[top["county"]])
    return out


def check_whole_folds(rows: pd.DataFrame) -> None:
    """Raise :class:`LeakError` if a town's rows sit in several folds (columns ``town, fold``)."""
    spread = rows.groupby("town")["fold"].nunique()
    bad = sorted(spread[spread > 1].index)
    if bad:
        raise LeakError(f"towns split across folds: {bad}")
