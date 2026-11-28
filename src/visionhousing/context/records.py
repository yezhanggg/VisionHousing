"""Context records: one background fact with everything a reader needs to judge it.

Plain-language summary
----------------------
A table row in ``data/context/<ST>/`` holds the number and its state; the
indicator registry holds what the number means. :func:`make_record` joins the
two into a :class:`ContextRecord`, the only form in which a context value leaves
the layer (to the API, the static site, the brief appendix). A record carries:

- the value, or a range (low, high), or no value with the reason (its value
  state: withheld by the publisher, not reported, source failed, ...); a gap is
  never shown as zero;
- unit, place (level and Census code), period (vintage), the count it is built
  from and the years pooled to reach it, the share of the place it covers;
- the formula and denominator in words, the caveat, the source ids and each
  source's licence;
- ``basis``: observed (the publisher measured it) or modeled (worked out here),
  and a label (proxy, floor, at least, assumed) when the value is not what it
  might seem;
- ``thin``: the count stayed under the thin-data rule even after pooling;
- ``feeds_model: false`` and the badge "Context — not used in the estimate".

:func:`ranks` places each county's value within its state for the colour
scale: rank 1 is the highest; only values that carry a number are ranked, so a
withheld or missing value is grey, never "last".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from visionhousing.context.schema import STATES_WITH_VALUE, Indicator, SourceInfo

__all__ = ["ContextRecord", "make_record", "ranks"]


def _float(value: Any) -> float | None:
    return None if value is None or value == "" else float(value)


def _int(value: Any) -> int | None:
    return None if value is None or value == "" else int(float(value))


@dataclass(frozen=True)
class ContextRecord:
    """One context value. Field meanings are in :mod:`visionhousing.context.schema`."""

    id: str
    indicator: str
    title: str
    unit: str
    group: str
    level: str
    geoid: str
    period: str
    value: float | None
    low: float | None
    high: float | None
    moe: float | None
    value_state: str
    label: str
    basis: str
    n: int | None
    window: int | None
    coverage: float | None
    thin: bool
    formula: str
    denominator: str
    caveat: str
    source_ids: tuple[str, ...]
    licences: tuple[str, ...]
    badge: str
    feeds_model: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Plain JSON-ready dictionary."""
        out = asdict(self)
        out["source_ids"] = list(self.source_ids)
        out["licences"] = list(self.licences)
        return out


def make_record(
    row: dict[str, Any],
    indicator: Indicator,
    sources: dict[str, SourceInfo],
    badge: str,
) -> ContextRecord:
    """Join one table row and its registry entry into a record."""
    ids = tuple(s for s in str(row.get("source_ids") or "").split(";") if s)
    level, geoid, period = row["level"], str(row["geoid"]), str(row["period"])
    return ContextRecord(
        id=f"context.{indicator.id}.{level}.{geoid}.{period}",
        indicator=indicator.id,
        title=indicator.title,
        unit=indicator.unit,
        group=indicator.group,
        level=level,
        geoid=geoid,
        period=period,
        value=_float(row.get("value")),
        low=_float(row.get("low")),
        high=_float(row.get("high")),
        moe=_float(row.get("moe")),
        value_state=row["value_state"],
        label=row.get("label") or indicator.label,
        basis=row.get("basis") or indicator.basis,
        n=_int(row.get("n")),
        window=_int(row.get("window")),
        coverage=_float(row.get("coverage")),
        thin=str(row.get("thin") or "0") == "1",
        formula=indicator.formula,
        denominator=indicator.denominator,
        caveat=indicator.caveat,
        source_ids=ids,
        licences=tuple(dict.fromkeys(sources[s].licence for s in ids if s in sources)),
        badge=badge,
    )


def ranks(records: list[ContextRecord]) -> dict[str, dict[str, Any]]:
    """Rank one indicator's values within a state, by place code.

    Returns ``{geoid: {"rank": r, "of": n, "pct_rank": p}}`` for every place with
    a number (rank 1 = highest; ties share the better rank; ``pct_rank`` runs from
    0 for the lowest to 1 for the highest, the colour scale). Places without a
    number get ``{"rank": None, "of": n, "pct_rank": None}`` (grey on the map).
    """
    valued = [r for r in records if r.value_state in STATES_WITH_VALUE and r.value is not None]
    n = len(valued)
    order = sorted(valued, key=lambda r: -r.value)  # type: ignore[operator]
    out: dict[str, dict[str, Any]] = {}
    for r in records:
        if r in valued:
            above = sum(1 for o in order if o.value > r.value)  # type: ignore[operator]
            below = sum(1 for o in order if o.value < r.value)  # type: ignore[operator]
            pct = below / (n - 1) if n > 1 else 0.5
            out[r.geoid] = {"rank": above + 1, "of": n, "pct_rank": pct}
        else:
            out[r.geoid] = {"rank": None, "of": n, "pct_rank": None}
    return out
