"""Packages: turning on several reforms at once without double counting.

Plain-language summary
----------------------
A package is not simply the sum of its reforms. The engine builds it in four
steps, the same four the Compare screen shows as a waterfall:

1. **Sum of individual effects.** Each reform run alone, added draw by draw.
2. **Overlap removed.** A lot can be used once. ADUs and missing-middle
   buildings compete for the same single-family lots. When both are on, the
   lots that the ADU reform (run alone) builds on are handed to the
   missing-middle funnel, which takes a share of them out of its own pool
   (``missing_middle.adu_lot_overlap_share``, a ledger parameter). Missing
   middle is rerun with the same seed; the overlap is the missing-middle units
   lost, draw by draw (:func:`lot_overlap`). ADUs keep their lots: an ADU is
   cheaper and faster than a rebuild, so it usually comes first.
3. **Interaction added.** Savings from one reform feed another reform's pro
   forma. The saving is read from the partner reform as it runs in the
   package: its own ledger (scenario, variant and user ranges) and its own
   options, **draw by draw**, never one central value
   (:func:`interaction_options`).

   - Fee cut on: in each draw, the ADU pro forma's own fee lines (local
     permit fees and utility connection fees) are cut by the fee reform's cut
     share in that draw (``fees.fee_cut_share``). The 2-6 unit pro forma's fee
     line (``fees.fee_total_per_unit``) is cut by the cut share times the fee
     reform's pass-through share ``k`` in that draw (``fees.passthrough_k``),
     the same share of the saving the fee reform itself lets reach the
     decision to build: a missing-middle builder buys the lot, so part of a
     fee cut goes to the seller as a higher land price, as in the fee
     reform. An ADU is built by the owner on a lot already owned, so no
     seller takes a part (:data:`PASSTHROUGH_FAMILIES`). A fee reform that
     cuts no fee (the deferral variant, ``view: deferral``) gives no fee
     interaction: it is zero.
   - Parking reform on: in each draw, the ADU's required parking spaces and
     the 2-6 unit building's spaces per unit are multiplied by the parking
     reform's share of spaces still built outside transit-rich tracts in that
     draw (``parking.share_still_built_elsewhere``; most such lots are outside
     them), never below the share of the old minimum the parking reform
     leaves in force (option ``minimum_share_kept``). A parking variant that
     keeps every space (``parking_no_response``) gives a zero interaction.

   The reform is then run again with those changes (missing middle with the
   ADU lots already removed), with the same seed, and the interaction is the
   difference, draw by draw. The benchmark ADU needs no added parking, so the
   parking -> ADU interaction is zero under the benchmark. The parking
   variants that change how spaces are counted (``response: provided`` or
   ``voluntary``, verified local minimums) still pass the share-still-built
   line; the fee cut's start delay and ramp are not applied to the
   interaction (the partner reform's own ramp is). Both are stated limits.
4. **Combined** = sum - overlap + interaction.

So the package is never more than the sum of the parts plus the stated
interactions, which the tests check draw by draw.

What the package leaves out: the fee cut and parking reform act on baseline
production through the same cost formula and are simply added (each is a small
share of the value of a home, so the cross term is negligible and is not
modelled).

Transit-oriented density (a separate rule at the end of this file, switched by
the flag ``TOD_WINS_OVER_MIDDLE``): lots inside transit areas count under the
denser reform, TOD, so missing-middle units there are removed
(:func:`tod_package`). TOD and the parking reform never count the same unit:
the TOD pro forma already has reduced parking, and the parking reform acts only
on baseline production.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.engine import adapters as _adapters
from visionhousing.engine import records as rec
from visionhousing.engine.adapters import OPTION_FEE_CUT, OPTION_MIN_KEPT, OPTION_PARKING_KEPT
from visionhousing.engine.records import Record
from visionhousing.engine.registry import Draws, RunContext, get_reform
from visionhousing.engine.variants import expand_options
from visionhousing.ledger import Ledger
from visionhousing.ledger.sampling import sample

__all__ = [
    "FEE_CUT_ID",
    "FEE_K_ID",
    "LOT_FAMILIES",
    "PARKING_KEPT_ID",
    "PASSTHROUGH_FAMILIES",
    "TOD_FEE_FAMILY",
    "TOD_WINS_OVER_MIDDLE",
    "TodPackage",
    "changes_nothing",
    "interaction_options",
    "lot_overlap",
    "overlap_pair",
    "partner_ledger",
    "tod_middle_overlap",
    "tod_middle_rows",
    "tod_package",
]

FEE_CUT_ID = "fees.fee_cut_share"
"""Share of every fee category the fee reform cuts."""

FEE_K_ID = "fees.passthrough_k"
"""Share of a fee cut that reaches the decision to build (the fee reform's ``k``)."""

PARKING_KEPT_ID = "parking.share_still_built_elsewhere"
"""Share of formerly required spaces still built outside transit-rich tracts."""

LOT_FAMILIES = ("adu", "missing_middle")
"""Reform families that compete for the same single-family lots."""

PASSTHROUGH_FAMILIES = ("missing_middle",)
"""Lot families whose pro forma takes the fee cut times the fee reform's ``k``.

A missing-middle builder buys the lot, so part of a fee cut goes to the seller
as a higher land price, exactly as the fee reform assumes for baseline homes.
An ADU owner already owns the lot, so the whole cut reaches the pro forma."""

NO_CUT_VIEWS = ("deferral",)
"""Fee-reform views that cut no fee (the fee is paid later, not lowered)."""

TOD_FEE_FAMILY = "tod"
"""Family that takes the fee cut only under the package run option ``fee_into_tod``
(variant spec ``package_fee_into_tod``; off in the benchmark package, so "All five
together" does not move). The TOD builder buys its site, so, as for missing middle,
the cut reaches the mid-rise pro forma's fee line times the fee reform's ``k``; no
parking change is passed (the TOD pro forma already has reduced parking)."""


def partner_ledger(
    run_context: RunContext, draws: Draws, key: str, options: Mapping[str, Any]
) -> Ledger:
    """The ledger a partner reform runs with in the package (scenario, variant, user ranges).

    Args:
        run_context: The run context.
        draws: The run's draws (holds the user's overrides).
        key: The partner reform's registry key.
        options: The partner reform's options in the package.

    Returns:
        The same ledger its adapter builds (``engine.adapters.reform_ledger``).
    """
    spec = get_reform(key)
    scenarios = run_context.state.scenarios
    scenario = key if key in scenarios else spec.family
    if scenario not in scenarios and options.get(_adapters.OPTION_REPLACE) is None:
        return draws.ledger
    return _adapters.reform_ledger(run_context, draws, scenario, options, family=spec.family)


def interaction_options(
    key: str,
    active: Sequence[str],
    run_context: RunContext,
    draws: Draws,
    options: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    fee_into_tod: bool = False,
) -> dict[str, dict[str, Any]]:
    """Return the package changes one reform needs, by interaction name.

    The ADU and missing-middle families have interactions: the fee cut and the
    parking reform feed their pro formas. Each change is read from the partner
    reform's own ledger and options and sampled with the run's seed, so it is
    the partner's value **in each draw** (the module summary gives the rules).

    Args:
        key: The reform being adjusted.
        active: Every reform key in the package.
        run_context: The run context.
        draws: The run's draws (seed, number of draws, the user's overrides).
        options: Reform key to its options in the package (default: none).
        fee_into_tod: Package run option (default off, the benchmark): the fee cut
            also reaches the TOD pro forma's fee line (``fees -> tod``), times ``k``.

    Returns:
        Interaction name (for example ``"fees -> adu"``) to the adapter options
        that switch it on, in the order they are applied: a share per draw,
        shape ``(draws,)``. Empty when none apply.
    """
    family = get_reform(key).family
    tod_fee = bool(fee_into_tod) and family == TOD_FEE_FAMILY
    if family not in LOT_FAMILIES and not tod_fee:
        return {}
    opts = options or {}
    partners: dict[str, str] = {}
    for k in active:
        if k != key:
            partners.setdefault(get_reform(k).family, k)
    out: dict[str, dict[str, Any]] = {}
    n, seed = draws.n, draws.seed
    if "fees" in partners:
        pk = partners["fees"]
        popts = expand_options("fees", opts.get(pk) or {})
        if str(popts.get("view", "benchmark")) in NO_CUT_VIEWS:
            cut = np.zeros(n)
        else:
            ledger = partner_ledger(run_context, draws, pk, popts)
            passes = family in PASSTHROUGH_FAMILIES or tod_fee
            ids = [FEE_CUT_ID, *([FEE_K_ID] if passes else [])]
            d = sample(ledger, n=n, seed=seed, ids=ids)
            cut = np.clip(np.prod([d[i] for i in ids], axis=0), 0.0, 1.0)
        out[f"fees -> {key}"] = {OPTION_FEE_CUT: cut}
    if "parking" in partners and not tod_fee:
        pk = partners["parking"]
        popts = expand_options("parking", opts.get(pk) or {})
        ledger = partner_ledger(run_context, draws, pk, popts)
        kept = sample(ledger, n=n, seed=seed, ids=[PARKING_KEPT_ID])[PARKING_KEPT_ID]
        floor = float(popts.get(OPTION_MIN_KEPT, 0.0))
        out[f"parking -> {key}"] = {OPTION_PARKING_KEPT: np.clip(np.maximum(kept, floor), 0, 1)}
    return out


def changes_nothing(family: str, ledger: Ledger, change: Mapping[str, Any]) -> bool:
    """Whether a package change leaves every input of the reform as it was.

    True when each line it scales is zero in every draw (the benchmark ADU adds
    no parking) or is multiplied by 1 in every draw (a fee reform that cuts
    no fee, a parking reform that keeps every space). Then the rerun would give
    the same draws and the interaction is 0.

    Args:
        family: Reform family of the adjusted reform.
        ledger: The ledger that reform ran with.
        change: The adapter options of one interaction.
    """
    edits = _adapters.package_changes(family, ledger, change)
    for pid, fields in edits.items():
        if any(getattr(ledger[pid], f) != v for f, v in fields.items() if f != "shape"):
            return False
    n = next((np.size(v) for v in change.values() if np.ndim(v) == 1), 0)
    for pid, factor in _adapters.package_factors(family, change, n).items() if n else ():
        p = ledger[pid]
        zero = p.low == p.central == p.high == 0
        if not zero and not np.all(factor == 1.0):
            return False
    return True


def overlap_pair(keys: Sequence[str]) -> tuple[str, str] | None:
    """Return ``(ADU key, missing-middle key)`` when both compete in the package.

    Args:
        keys: Reform keys in the package.

    Returns:
        The pair, or ``None`` when the package does not hold both.
    """
    by_family = {get_reform(k).family: k for k in keys}
    if all(f in by_family for f in LOT_FAMILIES):
        return by_family["adu"], by_family["missing_middle"]
    return None


def lot_overlap(alone: np.ndarray, with_adu_lots: np.ndarray) -> np.ndarray:
    """Missing-middle units lost because ADUs used some of the same lots.

    Args:
        alone: Missing-middle added units run alone, ``(counties, draws)``.
        with_adu_lots: The same run with the ADU lots taken out of its pool.

    Returns:
        Units to remove, ``(counties, draws)``.

    Raises:
        ValueError: Taking lots out raised units somewhere (it never should).
    """
    out = np.asarray(alone, dtype=float) - np.asarray(with_adu_lots, dtype=float)
    if np.any(out < -1e-9):
        raise ValueError("removing lots used by ADUs cannot add missing-middle units")
    return np.clip(out, 0.0, None)


# ================================================================= TOD over missing middle
#
# A rule switched by a flag. ``engine.core`` and the comparisons bench apply it
# tract by tract through :func:`tod_middle_rows`: the removed units join the
# package's "overlap removed" step (restatement 2026-12, cause ``package``:
# before this fix the rule was written but never called, so a package holding
# TOD and missing middle counted the in-area missing-middle units twice).
# :func:`tod_package` reports the same rule on a state total.
#
# Rule: a single-family lot inside a transit area counts under the denser
# reform, TOD. Missing middle's net units in each tract are split by the share
# of the tract's homes within the TOD distance (``in_area_units_share``, 2020
# blocks); the in-area part is removed from the package. When ADUs are in the
# package too, missing middle has already lost lots to ADUs; the removal applies
# to what is left (state share, per draw), so a lot is never removed twice.
#
# Parking: the TOD pro forma already builds parking at the transit-rich
# still-built share, and the parking reform acts only on baseline production, so TOD and
# parking never count the same unit; no parking -> TOD interaction is added.

TOD_FAMILY = "tod"
"""Registry family of the transit-oriented density reform."""

TOD_WINS_OVER_MIDDLE = True
"""Flag: when on, missing-middle lots inside transit areas count under TOD only."""


def tod_middle_overlap(middle: Any, tod: Any) -> np.ndarray:
    """Missing-middle units, by draw, on lots inside the TOD transit area.

    Args:
        middle: The missing-middle ``ReformResult`` (run alone; tract level, its
            ``detail.stages["authorized"]``, its headline, is draws x tracts).
        tod: The TOD ``ReformResult`` (its ``detail.in_area_units_share`` is the
            share of each tract's homes within the TOD distance).

    Returns:
        Units by draw, shape ``(draws,)``, never negative and never above
        missing middle's own total in that draw.
    """
    net = np.asarray(middle.detail.stages["authorized"], dtype=float)  # draws x tracts
    share = pd.Series(
        np.asarray(tod.detail.in_area_units_share, dtype=float),
        index=[str(g) for g in tod.detail.geoids],
    )
    geoids = [str(g) for g in middle.detail.geoids]
    s = share.reindex(geoids).fillna(0.0).clip(0.0, 1.0).to_numpy()
    return np.clip((net * s[None, :]).sum(axis=1), 0.0, None)


def tod_middle_rows(
    middle: Any,
    tod: Any,
    left: np.ndarray | None = None,
    *,
    tod_wins: bool | None = None,
) -> np.ndarray | None:
    """Missing-middle units inside transit areas, tract by tract (the units removed).

    Args:
        middle: Missing middle's ``ReformResult`` run alone (tract level).
        tod: TOD's ``ReformResult`` (tract level, ``detail.in_area_units_share``).
        left: Missing middle's units per tract and draw after the ADU lots are
            taken out (``middle.added`` minus the lot overlap); ``None`` uses
            ``middle.added``.
        tod_wins: The flag; ``None`` uses :data:`TOD_WINS_OVER_MIDDLE`.

    Returns:
        Units removed, shape ``(tracts, draws)`` in ``middle.geoids`` order, never
        negative and never above ``left``; ``None`` when the flag is off or
        either result is not tract level with the shares it needs.
    """
    flag = TOD_WINS_OVER_MIDDLE if tod_wins is None else bool(tod_wins)
    detail = getattr(tod, "detail", None)
    shares = getattr(detail, "in_area_units_share", None)
    if not flag or middle.level != "tract" or tod.level != "tract" or shares is None:
        return None
    share = pd.Series(np.asarray(shares, dtype=float), index=[str(g) for g in detail.geoids])
    s = share.reindex([str(g) for g in middle.geoids]).fillna(0.0).clip(0.0, 1.0).to_numpy()
    base = np.asarray(middle.added if left is None else left, dtype=float)
    return np.clip(base, 0.0, None) * s[:, None]


@dataclass(frozen=True)
class TodPackage:
    """The package after the TOD-over-missing-middle rule.

    Attributes:
        applied: Whether the rule changed anything (flag on and both reforms in).
        overlap_draws: Units removed, by draw.
        state_draws: Combined added units after the rule, by draw.
        overlap: Record of the units removed.
        combined: Record of the combined added units after the rule.
    """

    applied: bool
    overlap_draws: np.ndarray
    state_draws: np.ndarray
    overlap: Record
    combined: Record


def tod_package(result: Any, *, tod_wins: bool | None = None) -> TodPackage:
    """The TOD-over-missing-middle rule as applied in an engine result's package.

    ``engine.core`` applies the rule inside the package (its "overlap removed"
    step); this reports it. With the flag on, ``state_draws`` equals the
    package's own and ``overlap_draws`` is the part of its overlap that is the
    TOD rule. With the flag off it gives the package as it was before the fix
    (the removal added back), for the restatement.

    Args:
        result: An ``engine.core.Result`` with a package.
        tod_wins: The flag; ``None`` uses :data:`TOD_WINS_OVER_MIDDLE`.

    Returns:
        The adjusted package. Without both reforms at tract level, the removal
        is 0 and the combined draws equal the package's own.
    """
    flag = TOD_WINS_OVER_MIDDLE if tod_wins is None else bool(tod_wins)
    pkg = result.package
    by_family = {get_reform(k).family: k for k in result.reform_ids}
    in_pkg = getattr(pkg, "tod_overlap_draws", None)
    removed = (
        np.zeros_like(np.asarray(pkg.state_draws, dtype=float))
        if in_pkg is None
        else np.asarray(in_pkg, dtype=float)
    )
    ids = set(pkg.combined.assumption_ids)
    applied = bool(flag and in_pkg is not None)
    if in_pkg is not None:
        ids |= set(result.reforms[by_family["missing_middle"]].assumption_ids)
        ids |= set(result.reforms[by_family[TOD_FAMILY]].assumption_ids)
    with_rule = np.asarray(pkg.state_draws, dtype=float)
    base = with_rule if applied else with_rule + removed
    if not applied:
        removed = np.zeros_like(base)
    combined = base if applied else base - removed
    span = "2027-2031"
    common = {"assumption_ids": sorted(ids), "source_ids": pkg.combined.source_ids, "tier": 0}
    overlap = rec.from_draws(
        f"missing-middle units inside transit areas, counted under TOD {span}, state",
        removed,
        "units",
        expression=(
            "missing-middle net units x share of the tract's homes within the TOD distance, "
            "summed over tracts, applied to what missing middle keeps after ADU lots"
        ),
        **common,
    )
    total = rec.from_draws(
        f"combined added units with TOD over missing middle {span}, state",
        combined,
        "units",
        expression="package combined added units - missing-middle units inside transit areas",
        **common,
    )
    return TodPackage(applied, removed, combined, overlap, total)
