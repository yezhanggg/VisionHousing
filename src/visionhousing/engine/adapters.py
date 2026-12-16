"""Thin adapters that put each reform module behind the registry's common signature.

Plain-language summary
----------------------
Each adapter takes the run context, the run's draws and the reform's options,
calls the reform module in ``scenarios/`` exactly as that module documents, and
repackages its output as a :class:`~visionhousing.engine.registry.ReformResult`.
No reform arithmetic happens here; the modules are not changed.

Which ledger a reform sees, in order:

1. the base ledger, with the state's calibration (``StateContext.ledger``);
2. the reform's scenario overrides from ``assumptions/scenarios.yaml``
   (for example SB 1346 sets the ADU utility connection fee to 0);
3. the user's overrides for this run (they win over the scenario);
4. for the ADU reform inside a package: the fee cut and the parking reform
   applied to the ADU's own fee and parking lines (see ``engine.packages``).

Registered reforms:

- ``adu``: benchmark reform 1 (``scenarios.adu``), by tract.
- ``pa_hb2186`` and ``pa_sb1346``: the two Pennsylvania ADU bills (same module,
  their own scope); same family as ``adu``, so only one of the three can be in a
  package.
- ``fees``: benchmark reform 5 (``scenarios.fees``), by county. Option ``view``:
  ``"benchmark"`` (default) or ``"state"``.
- ``parking``: benchmark reform 4 (``scenarios.parking``), by county. Where
  verified municipal rules cover enough of a county's residents, the county's
  estimate is scaled by the share of residents where a parking minimum above
  zero applies (``StateContext.local_law``).
- the ADU reforms use each such county's already-legal share from read local
  law (``a + b x`` the statewide draw) and cite the readings in the county's
  record.
- ``missing_middle``: benchmark reform 2 (``scenarios.missing_middle``), by
  tract. Option ``adu_lots`` (draws x tracts): lots already used by ADUs, set
  by the package when an ADU reform is on too. No measured Tier-2 fit shares
  exist yet, so the funnel's ``fit`` is ``None`` (lot-size proxy or ledger).
  Option ``rivals`` (project choice, ``engine.market``): the ADU and the
  conventional rebuild compete for each lot; the ADU adapters' option
  ``lot_detail`` keeps the per-lot shares that choice reads.

- ``tod``: benchmark reform 3 (``scenarios.tod``), by tract. Option
  ``distance``: ``0.25``, ``0.5``, ``0.75`` (miles from any major stop) or
  ``"d07"`` (default: 1/2 mile rail, 1/4 mile frequent bus). The absorption cap
  is the county's baseline 5+ unit permits, by draw. Tract transit columns come
  from the state pack; where the pack has none (Testland), they are worked out
  from blocks and stops once per run context.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.engine import outcome as _outcome
from visionhousing.engine import records as rec
from visionhousing.engine.law_floor import middle_floor_for
from visionhousing.engine.place_scope import measured_scope
from visionhousing.engine.records import Record
from visionhousing.engine.registry import Draws, ReformResult, RunContext, register
from visionhousing.engine.state_rights import NOTE_PREFIXES as STATE_RIGHTS_NOTE_PREFIXES
from visionhousing.engine.variants import OPTION_VARIANT, expand_options, variant_overrides
from visionhousing.features.transit_walk import with_network_source
from visionhousing.ledger import Ledger, apply_overrides, scenario_ledger
from visionhousing.ledger.sampling import scaled_draws
from visionhousing.ledger.schema import Parameter
from visionhousing.scenarios.adu import adu_funnel, scope_from_scenario
from visionhousing.scenarios.fees import VIEWS, ChannelBResult, fee_reform, window_factor
from visionhousing.scenarios.missing_middle import HEADLINE_STAGE as MIDDLE_HEADLINE
from visionhousing.scenarios.missing_middle import NET_STOCK_STAGE as MIDDLE_STOCK
from visionhousing.scenarios.missing_middle import missing_middle_funnel
from visionhousing.scenarios.missing_middle import scope_from_scenario as middle_scope
from visionhousing.scenarios.parking import (
    TRANSIT_IDS,
    MinimumMix,
    bar_minimums,
    minimum_mix,
    parking_reform,
    transit_rich_tracts,
)
from visionhousing.scenarios.tod import (
    DEFAULT_DISTANCE,
    EXISTING_METHODS,
    EXISTING_SOURCES,
    EXISTING_SUBTRACT,
    NETWORK_DISTANCE,
    NETWORK_SOURCES,
    by_right_words,
    decomposition_verdict,
    distance_words,
    existing_capacity,
    network_columns,
    tod_funnel,
    zero_decomposition,
    zoned_land_m2,
)
from visionhousing.scenarios.tod import HEADLINE_STAGE as TOD_HEADLINE
from visionhousing.scenarios.tod import NET_STOCK_STAGE as TOD_STOCK
from visionhousing.scenarios.tod import scope_from_scenario as tod_scope

__all__ = [
    "ADU_FEE_IDS",
    "ADU_PARKING_ID",
    "NO_WALKSHED_LEAD",
    "adu_package_changes",
    "has_walksheds",
    "package_changes",
    "package_factors",
    "package_scaled",
    "reform_ledger",
    "scaled_entry",
]

ADU_FEE_IDS: tuple[str, ...] = ("adu.permit_fee", "adu.utility_connection_fee")
"""The ADU pro forma's fee lines. A fee cut in the same package scales both."""

ADU_PARKING_ID = "adu.added_parking_spaces"
"""The ADU pro forma's parking line. A parking reform in the same package scales it."""

NO_WALKSHED_LEAD = "Straight-line distance only: this state's pack has no walkshed table"
"""Opening words of the TOD run note given when the pack has no network walkshed table.
The transit status view (``api.status_view``) finds the note by these words and shows it on
the TOD screen, its funnel "Explain" and the county page."""

MIDDLE_FEE_IDS: tuple[str, ...] = ("fees.fee_total_per_unit",)
"""The 2-6 unit pro forma's fee line (the $50,000 benchmark). A fee cut scales it."""

MIDDLE_PARKING_IDS: tuple[str, ...] = ("parking.required_spaces_per_unit_attached",)
"""The 2-6 unit pro forma's parking line. A parking reform scales it by the share still built."""

OPTION_ADU_LOTS = "adu_lots"

OPTION_LOT_REACH = "lot_reach"
"""ADU option: share of each tract's eligible lots the rule reaches (a number for
every tract, ``"owner_occupied"`` for the tract's owner-occupied share of
households, or ``None``/1 for all; used by the ADU policy dials)."""

OPTION_ADU_LEGAL = "legal"
"""ADU option: ``"statewide"`` (the benchmark: the state's labelled already-legal range)
or ``"ma_state_floor"`` (variant ``ma_adu_state_floor``: each tract's share from the
Massachusetts ADU law, :func:`visionhousing.law.ma_adu.state_floor_rule`, in place of
the range), or ``"zoning_districts"`` / ``"zoning_districts_guidance"`` (variants
``adu_zoning_districts`` and ``adu_zoning_districts_guidance``: in the Pennsylvania
zoning-district sample each tract's share from the pack's ``rule_area_weights``
classes, :func:`visionhousing.engine.zone_scope.district_rule`; the benchmark's share
elsewhere), or ``"municipal_readings"`` (variant ``adu_readings_by_municipality``: every
verified, in-force municipal ADU reading on its own tracts by 2020 housing-unit share,
no county bar, :func:`visionhousing.engine.municipal_scope.municipal_rule`)."""
ZONE_LEGAL_OPTIONS = ("zoning_districts", "zoning_districts_guidance")

OPTION_MIN_KEPT = "minimum_share_kept"
OPTION_MINIMUMS = "minimums"
"""Parking option: ``default`` (the benchmark: the ledger default minimum, verified
zeros through the county reach factor), ``verified`` (variant
``parking_verified_minimums``: every verified, in-force local minimum) or
``verified_bar`` (variant ``parking_verified_minimums_bar``: verified non-zero
minimums only in the counties that pass the hooks' 50% resident bar, zeros
through the reach factor as in the benchmark)."""
MINIMUMS_CHOICES = ("default", "verified", "verified_bar", "local_readings")
"""``local_readings`` (variants ``vt_parking_town_bylaws``, ``wy_parking_local``,
``oh_parking_local``, ``me_parking_local``, ``nc_parking_local``): verified,
in-force minimums of ``assumptions/law/local_readings.yaml`` for the state named
by option ``readings_state`` (:func:`engine.law_floor.local_parking_minimums`);
the county reach factor and any state parking law stay as in the benchmark."""
OPTION_READINGS_STATE = "readings_state"
OPTION_LOCAL_RIGHTS = "local_rights"
"""Missing-middle option: ``none`` (benchmark) or ``town_bylaws`` (variant
``vt_missing_middle_town_bylaws``, :func:`engine.law_floor.middle_floor_for`)."""
OPTION_SF_ONLY = "sf_only_share"
"""Missing-middle option: ``statewide`` (benchmark: every lot keeps
``missing_middle.sf_only_zoned_share``) or ``state_floor`` (variant
``sf_only_state_floor``: where a state floor covers a lot, the share of lots at or
below the floor, ``missing_middle.floor_states_local_at_floor_share``, replaces it;
:class:`scenarios.missing_middle.MiddleFloor` ``at_floor_share``)."""
SF_ONLY_CHOICES = ("statewide", "state_floor")
OPTION_WINDOW = "baseline_window"
"""Fee and parking option: re-run under a named baseline-window sensitivity
(``assumptions/cost_reforms.yaml``, ``baseline_windows``)."""
OPTION_CAPACITY_CASE = "capacity_case"
"""Fee option: ``none`` (benchmark) or ``delayed`` (variant ``fees_delayed_capacity``)."""
"""Parking option: share of the old minimum that stays in force (0 = removed)."""

OPTION_LOT_DETAIL = "lot_detail"
"""ADU option (project choice, ``engine.market``): keep the per-lot shares; no stage changes."""
OPTION_RIVALS = "rivals"
"""Missing-middle option (project choice): a ``MiddleRivals``; the lot goes to the best use."""
OPTION_POPULATION = "population_count"
"""ADU, missing-middle and parking option (named variants only): the count a state law's
city-size test uses in place of the block's default (``census_2020``: the 2020 Census
count, in place of North Carolina's certified estimate and Washington's OFM estimates;
the names are keys of the state's block in ``assumptions/law/statutory_rights.yaml``).
Absent in the benchmark, which uses the count each statute names."""
OPTION_STATE_CAPS = "state_caps"
"""Parking option (named variants only): ``none`` (the benchmark), ``in_reach`` (variant
``parking_cap_in_reach``: in the places an Oregon, Washington or Maine parking law
reaches, the drawn old minimum is capped at the law's own number, in place of the
fixed delivered share) or ``vt_4414`` (variant ``vt_parking_cap``: Vermont's
24 V.S.A. § 4414(4) caps on every lot), :mod:`visionhousing.engine.parking_caps`."""
OPTION_CAP_READING = "cap_reading"
"""Parking option with ``state_caps``: ``scale`` (default) or ``binding``
(:data:`visionhousing.scenarios.parking.CAP_READINGS`)."""
OPTION_FEE_CUT = "package_fee_cut_share"
OPTION_PARKING_KEPT = "package_parking_share_still_built"
OPTION_LEDGER = "ledger_overrides"
OPTION_REPLACE = "ledger_replace"


def scaled_entry(param: Parameter, factor: float) -> dict[str, Any]:
    """Return the override that multiplies a parameter's whole range by ``factor``.

    Scaling ``central``, ``low`` and ``high`` together keeps the shape of the
    range, so with the same seed every draw is scaled by exactly ``factor``.

    Args:
        param: The ledger entry.
        factor: Multiplier, at least 0.

    Returns:
        Fields to replace (``shape`` becomes ``fixed`` if the range collapses).
    """
    if factor < 0:
        raise ValueError("a scaling factor cannot be negative")
    entry: dict[str, Any] = {
        "central": param.central * factor,
        "low": param.low * factor,
        "high": param.high * factor,
    }
    if entry["low"] == entry["high"]:
        entry["shape"] = "fixed"
    return entry


def reform_ledger(
    context: RunContext,
    draws: Draws,
    scenario_id: str,
    options: Mapping[str, Any],
    family: str | None = None,
) -> Ledger:
    """Return the ledger one reform sees (base, scenario, variant, user, package changes).

    Args:
        context: The run context.
        draws: The run's draws (holds the user's overrides).
        scenario_id: Scenario id in ``assumptions/scenarios.yaml``.
        options: Reform options; may hold extra ledger overrides and a named
            ``variant`` (``assumptions/variants.yaml``).
        family: Reform family, to check a named variant belongs to it
            (defaults to the scenario id).

    Returns:
        The ledger. When ``options`` holds ``ledger_replace`` (a whole ledger,
        used by the tornado with every input pinned), that ledger is returned
        as is.

    Raises:
        KeyError: The scenario is not in the scenario file.
    """
    if options.get(OPTION_REPLACE) is not None:
        return options[OPTION_REPLACE]
    scenarios = context.state.scenarios
    if scenario_id not in scenarios:
        raise KeyError(f"scenario '{scenario_id}' is not in scenarios.yaml")
    ledger = scenario_ledger(context.state.ledger, scenarios[scenario_id])
    # Variant swaps and user ranges are paired with the benchmark entry they replace,
    # so their draws fall in the benchmark's order (``ledger.sampling``).
    swaps = variant_overrides(family or scenario_id, options, ledger)
    ledger = apply_overrides(ledger, swaps, paired=True)
    ledger = apply_overrides(ledger, draws.overrides, paired=True)
    return apply_overrides(ledger, options.get(OPTION_LEDGER), paired=True)


PACKAGE_LINES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "adu": (ADU_FEE_IDS, (ADU_PARKING_ID,)),
    "missing_middle": (MIDDLE_FEE_IDS, MIDDLE_PARKING_IDS),
    # Read only under the package run option ``fee_into_tod`` (off in the benchmark
    # package): ``engine.packages.interaction_options`` passes TOD a fee cut only then.
    # No parking line: the TOD pro forma already builds reduced parking.
    "tod": (("fees.fee_total_per_unit",), ()),
}
"""Reform family to (fee lines, parking lines) of its pro forma that a package scales."""


def package_changes(family: str, ledger: Ledger, options: Mapping[str, Any]) -> dict[str, Any]:
    """Return the ledger changes a package makes to a reform's fee and parking lines.

    Only a single number (one share for every draw) changes the ledger. A share
    given draw by draw (an array, the way ``engine.packages`` passes the
    partner reform's own draws) is applied to the drawn values instead
    (:func:`package_factors`), so the ledger is left as it is.

    Args:
        family: Reform family (``"adu"`` or ``"missing_middle"``).
        ledger: The ledger the reform uses.
        options: Adapter options (the package's fee cut and parking share).

    Returns:
        Parameter id to the fields to replace (empty when nothing applies).
    """
    fee_ids, parking_ids = PACKAGE_LINES.get(family, ((), ()))
    changes: dict[str, Any] = {}
    cut = options.get(OPTION_FEE_CUT)
    if cut is not None and np.ndim(cut) == 0:
        for pid in fee_ids:
            changes[pid] = scaled_entry(ledger[pid], 1.0 - float(cut))
    kept = options.get(OPTION_PARKING_KEPT)
    if kept is not None and np.ndim(kept) == 0:
        for pid in parking_ids:
            changes[pid] = scaled_entry(ledger[pid], float(kept))
    return changes


def package_factors(family: str, options: Mapping[str, Any], n: int) -> dict[str, np.ndarray]:
    """Return the per-draw multipliers a package puts on a reform's fee and parking lines.

    The package passes the partner reform's fee cut (share of the fee line cut
    and passed on) and parking share (share of the spaces still built) draw by
    draw. Each fee line's draw is multiplied by ``1 - cut`` and each parking
    line's draw by ``kept``, in the same draw (``ledger.sampling.scaled_draws``).

    Args:
        family: Reform family (``"adu"`` or ``"missing_middle"``).
        options: Adapter options.
        n: The run's number of draws.

    Returns:
        Parameter id to its multipliers, shape ``(n,)``; empty when the options
        hold no per-draw share.

    Raises:
        ValueError: A share is not of shape ``(n,)`` or lies outside 0-1.
    """
    fee_ids, parking_ids = PACKAGE_LINES.get(family, ((), ()))
    out: dict[str, np.ndarray] = {}
    lines = ((OPTION_FEE_CUT, fee_ids, True), (OPTION_PARKING_KEPT, parking_ids, False))
    for option, ids, flip in lines:
        share = options.get(option)
        if share is None or np.ndim(share) == 0:
            continue
        arr = np.asarray(share, dtype=float)
        if arr.shape != (n,):
            raise ValueError(f"package option {option} must have one value per draw ({n})")
        if np.any((arr < 0) | (arr > 1)):
            raise ValueError(f"package option {option} must be a share between 0 and 1")
        for pid in ids:
            out[pid] = 1.0 - arr if flip else arr
    return out


def package_scaled(family: str, adapter: Any) -> Any:
    """Wrap a lot-family adapter so per-draw package shares reach its drawn fee and parking lines.

    Without per-draw shares in the options the adapter runs unchanged.
    """

    def run(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
        factors = package_factors(family, options, draws.n)
        if not factors:
            return adapter(context, draws, options)
        with scaled_draws(draws.seed, draws.n, factors):
            return adapter(context, draws, options)

    run.__doc__ = adapter.__doc__
    run.__name__ = getattr(adapter, "__name__", "adapter")
    return run


def adu_package_changes(ledger: Ledger, options: Mapping[str, Any]) -> dict[str, Any]:
    """Return the ledger changes a package makes to the ADU's fee and parking lines."""
    return package_changes("adu", ledger, options)


def adu_lot_categories(
    law: Any, qualifying: Mapping[str, Any] | None = None
) -> dict[str, dict[str, float]]:
    """Lot-weighted ADU legal-status shares for the counties that use read local law.

    Feature-detected: a county is listed only when the law hooks give its
    category shares weighted by single-family lots (``weight == "sf_lots"``)
    and the county passes the hooks' coverage rule (it is in ``qualifying``,
    the counties with ADU coefficients). Otherwise the county keeps the
    resident-weighted ``a + b x s`` rule, unchanged.

    Args:
        law: ``StateContext.local_law`` (or ``None``).
        qualifying: Counties that use read local law (``LocalLaw.adu_coefficients``).

    Returns:
        County to ``{category: share of single-family lots}``.
    """
    cats = getattr(law, "categories", None)
    if law is None or cats is None or getattr(cats, "empty", True) or not qualifying:
        return {}
    if "weight" not in cats.columns:
        return {}
    out: dict[str, dict[str, float]] = {}
    for row in cats.itertuples(index=False):
        county = str(row.county)
        if county not in qualifying or getattr(row, "weight", "") != "sf_lots":
            continue
        shares = law.adu_categories(county)
        if not shares or any(v is None for v in shares.values()):
            continue
        out[county] = {k: float(v) for k, v in shares.items()}
    return out


def lot_reach(tracts: pd.DataFrame, reach: Any) -> np.ndarray | None:
    """Share of each tract's eligible ADU lots a rule reaches, or ``None`` (all of them).

    Args:
        tracts: The tract table.
        reach: ``None`` (all lots), a share for every tract, or
            ``"owner_occupied"``: the tract's owner-occupied households divided
            by all occupied households (ACS tenure), a proxy for the lots left
            open by an owner-occupancy rule; a tract with no households gets the
            state's share.

    Returns:
        One share per tract (between 0 and 1), or ``None``.
    """
    if reach is None:
        return None
    if isinstance(reach, str):
        if reach != "owner_occupied":
            raise ValueError(f"lot_reach must be a share or 'owner_occupied', got {reach!r}")
        own = pd.to_numeric(tracts["households_owner"], errors="coerce").to_numpy(dtype=float)
        rent = pd.to_numeric(tracts["households_renter"], errors="coerce").to_numpy(dtype=float)
        total = own + rent
        state = np.nansum(own) / np.nansum(total) if np.nansum(total) > 0 else 1.0
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.where(total > 0, own / np.where(total > 0, total, 1.0), state)
        return np.clip(np.nan_to_num(share, nan=state), 0.0, 1.0)
    value = float(reach)
    if not 0.0 <= value <= 1.0:
        raise ValueError("lot_reach must be a share between 0 and 1")
    return np.full(len(tracts), value)


def _draft_note(draft: list[str], ledger: Ledger) -> str:
    """The "Draft inputs" note: each draft input's plain ledger label, not its id."""
    return (
        "Draft inputs (team judgement, wide ranges): "
        + "; ".join(ledger[i].label for i in draft)
        + "."
    )


def _variant_notes(family: str, options: Mapping[str, Any]) -> list[str]:
    """A plain note naming the variant a run used (empty for the benchmark preset)."""
    name = options.get(OPTION_VARIANT)
    if not name:
        return []
    from visionhousing.engine.variants import load_variants

    v = load_variants().get(str(name))
    if v is None:
        return []
    swaps = ", ".join(f"{t} takes the range of {s}" for t, s in v.overrides.items())
    opts = ", ".join(f"{k} = {val}" for k, val in v.options.items())
    parts = [p for p in (swaps, opts) if p]
    return [
        f"Variant '{v.name}' ({v.title}), not the benchmark preset: {v.question} "
        + ("Changes: " + "; ".join(parts) + "." if parts else "")
    ]


def _adu_legal_rule(
    state: Any, ledger: Ledger, options: Mapping[str, Any], scope: Any = None
) -> Any:
    """The already-legal rule an ADU option asks for, or ``None`` (the benchmark range).

    With the statewide range (the benchmark), a state whose own law gives an ADU right
    in the window (:mod:`visionhousing.engine.state_rights`: North Carolina;
    :mod:`visionhousing.engine.place_rights`: Oregon, Washington, Maine) gets that
    right as a per-tract rule over the same range; every other state gets ``None``.
    """
    which = str(options.get(OPTION_ADU_LEGAL) or "statewide")
    if which == "statewide":
        from visionhousing.engine import place_rights
        from visionhousing.engine.state_rights import adu_rule

        types = tuple(getattr(scope, "building_types", ("sf_detached",)))
        count = options.get(OPTION_POPULATION)
        if count:
            # A named variant (nc_adu_census_2020_population): the state ADU law's city
            # test on another count. Only a state whose block names it accepts it.
            return adu_rule(state, ledger, types, population_count=str(count))
        rule = adu_rule(state, ledger, types)
        return rule if rule is not None else place_rights.adu_rule(state, ledger, types)
    if which in ZONE_LEGAL_OPTIONS:
        from visionhousing.engine.zone_scope import district_rule

        types = tuple(getattr(scope, "building_types", ("sf_detached",)))
        return district_rule(state, option=which, building_types=types, ledger=ledger)
    if which == "municipal_readings":
        from visionhousing.engine.municipal_scope import municipal_rule

        return municipal_rule(state)
    if which != "ma_state_floor":
        raise ValueError(
            "ADU option legal must be 'statewide', 'ma_state_floor', 'municipal_readings', "
            f"{' or '.join(repr(o) for o in ZONE_LEGAL_OPTIONS)}, got {which!r}"
        )
    from visionhousing.law.ma_adu import state_floor_rule
    from visionhousing.scenarios.adu import YEAR_PARAMS

    return state_floor_rule(state, ledger, year=int(ledger[YEAR_PARAMS[0]].central))


def _count_sources(state: Any, count: Any, part: str) -> tuple[str, ...]:
    """Registry ids of the state estimate the city sizes of ``part`` read (or ``()``).

    The count is the option ``population_count`` (a named variant) or, without it, the
    block's default in ``assumptions/law/statutory_rights.yaml`` (North Carolina:
    ``adu.city_population_rule``; Washington: ``population_count``). Its ``source_id``
    is cited only when the count is a state estimate the pack holds and the part tests
    a city size (Washington's ADU and station-area rules test county sizes only).
    """
    from visionhousing.engine.place_rights import count_rule
    from visionhousing.engine.state_rights import city_rule, uses_estimate
    from visionhousing.law.place_rights import application as place_application
    from visionhousing.law.place_rights import part_tests_sizes
    from visionhousing.law.state_rights import application as rights_application

    opt = str(count) if count else None
    rules: list[dict[str, Any]] = []
    block = rights_application(state.state) or {}
    adu = block.get("adu") or {}
    if (
        part == "adu"
        and adu
        and (opt is None or opt in (adu.get("city_population_rule_variants") or {}))
    ):
        rules.append(city_rule(state, block, opt))
    app = place_application(state.state) or {}
    sub = app.get(part) or {}
    known = app.get("population_count_variants") or {}
    if sub and part_tests_sizes(app, sub) and (opt is None or opt in known):
        rules.append(count_rule(app, opt, state))
    ids = [str(r["source_id"]) for r in rules if uses_estimate(r) and r.get("source_id")]
    return tuple(dict.fromkeys(ids))


def _with_sources(out: ReformResult, extra: tuple[str, ...]) -> ReformResult:
    """``out`` with ``extra`` source ids added to its headline record (values unchanged).

    A run whose city sizes read a state estimate (the benchmark's default count in North
    Carolina and Washington) cites it on the number it changes, so the estimate is listed
    among the headline's sources.
    """
    head = out.headline
    if head is None or not extra or set(extra) <= set(head.source_ids):
        return out
    new = head.model_copy(update={"source_ids": tuple(dict.fromkeys((*head.source_ids, *extra)))})
    records = {k: (new if v is head else v) for k, v in out.records.items()}
    return replace(out, headline=new, records=records)


def _with_ids(out: ReformResult, extra: Sequence[str]) -> ReformResult:
    """``out`` with ``extra`` ledger ids added to every record's ``assumption_ids``.

    Values are unchanged.

    For inputs that shape every number of a reform from outside its funnel (the
    transit rule that builds the station-area land when the pack has no such columns).
    """
    extra = tuple(extra)
    if not extra:
        return out

    def one(r: Any) -> Any:
        ids = getattr(r, "assumption_ids", None)
        if ids is None or set(extra) <= set(ids):
            return r
        return r.model_copy(update={"assumption_ids": tuple(dict.fromkeys((*ids, *extra)))})

    head = one(out.headline) if out.headline is not None else None
    records = {k: (head if v is out.headline else one(v)) for k, v in out.records.items()}
    return replace(
        out,
        headline=head,
        records=records,
        steps=tuple(one(s) for s in out.steps),
        assumption_ids=tuple(dict.fromkeys((*out.assumption_ids, *extra))),
    )


def _transit_rule_ids(state: Any) -> tuple[str, ...]:
    """The transit-rule ledger ids, when the TOD land is built from blocks (no pack columns)."""
    from visionhousing.features.transit import TransitRule

    return () if "transit_land_m2_0_50mi" in state.tracts else tuple(TransitRule.LEDGER_IDS)


def _adu_adapter(scenario_id: str):
    def adapter(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
        state = context.state
        scenario = state.scenarios[scenario_id]
        options = expand_options("adu", options)
        ledger = reform_ledger(context, draws, scenario_id, options, family="adu")
        ledger = apply_overrides(ledger, adu_package_changes(ledger, options))
        scope = scope_from_scenario(scenario_id, scenario, state.legal)
        scope, place_notes = measured_scope(state, scope)
        law = state.local_law
        local = law.adu_coefficients() if law is not None else {}
        categories = adu_lot_categories(law, local) if options.get("categories", True) else {}
        legal_rule = _adu_legal_rule(state, ledger, options, scope)
        if getattr(legal_rule, "replaces_county_rule", False):
            # Municipal readings stand in for the county bar's rule (no stacking).
            local, categories = {}, {}
        # The headline's permit scope (headline_scope.adu in assumptions/outcome.yaml).
        head_scope = _outcome.headline_scope("adu")
        res = adu_funnel(
            state.tracts,
            ledger,
            state.fit,
            scope,
            draws=draws.n,
            seed=draws.seed,
            local_legal=local or None,
            local_categories=categories or None,
            lot_reach=lot_reach(state.tracts, options.get(OPTION_LOT_REACH)),
            lot_detail=bool(options.get(OPTION_LOT_DETAIL, False)),
            legal_rule=legal_rule,
            headline_scope=head_scope,
            scope_types=_outcome.scope_work_types(head_scope),
        )
        stage = res.headline_stage
        head = res.records[stage]
        rule_notes = list(legal_rule.notes) if legal_rule is not None else []
        # A state law already in force (North Carolina's ADU right) is said first.
        first = [n for n in rule_notes if str(n).startswith(STATE_RIGHTS_NOTE_PREFIXES)]
        notes = [*first, *scenario.notes, *place_notes]
        notes += _variant_notes("adu", options)
        notes += [n for n in rule_notes if n not in first]
        county_notes = {}
        if law is not None and local:
            for c in sorted(local):
                text = str(law.adu_note(c))
                if c in categories:
                    sh = categories[c]
                    text += (
                        "; refined by lot-weighted legal-status categories: already permitted "
                        f"{sh['already_permitted']:.0%}, by right with conditions "
                        f"{sh['by_right_conditions']:.0%}, discretionary "
                        f"{sh['discretionary']:.0%}, "
                        f"prohibited {sh['prohibited']:.0%}, unknown {sh['unknown']:.0%} of "
                        "single-family lots, so share = already permitted + (1 - "
                        "adu.conditions_exposure_share) x by right with conditions + unknown x "
                        "statewide share"
                    )
                county_notes[c] = (text, (law.source_id,))
            notes.append(
                "In counties where verified municipal rules cover enough residents ("
                + ", ".join(sorted(local))
                + "), the already-legal ADU share comes from read local law "
                "(assumptions/law/hooks.yaml); each county's number cites the readings."
            )
            if categories:
                notes.append(
                    "There, lots count by legal-status category, weighted by single-family "
                    "lots: only lots where the benchmark changes the status quo (discretionary, "
                    "prohibited, and a ledger share of 'by right with conditions') stay "
                    "exposed; lots with an unknown status keep the statewide range."
                )
        draft = sorted(
            i for i in head.assumption_ids if i in ledger and ledger[i].status == "draft"
        )
        if draft:
            notes.append(_draft_note(draft, ledger))
        out = ReformResult(
            reform=scenario_id,
            title=scenario.title,
            level="tract",
            geoids=tuple(str(g) for g in res.geoids),
            county_of=tuple(str(c) for c in res.counties),
            added=_by_tract(res.stages[stage]),
            headline=head,
            steps=tuple(res.funnel()),
            records=dict(res.records),
            assumption_ids=head.assumption_ids,
            notes=tuple(notes),
            detail=res,
            ledger=ledger,
            county_notes=county_notes,
            year_share=res.year_share,
        )
        # A run whose city sizes read a state estimate (North Carolina's certified
        # estimate, the benchmark's count) cites it on its headline.
        return _with_sources(out, _count_sources(state, options.get(OPTION_POPULATION), "adu"))

    return adapter


def _channel_b_inputs(
    context: RunContext, draws: Draws
) -> tuple[pd.DataFrame, np.ndarray, tuple[str, ...]]:
    """Baseline rows and per-draw scale for the counties that have tracts."""
    with_tracts = set(context.state.tracts["county"].astype(str))
    counties = tuple(c for c in context.county_ids if c in with_tracts)
    rows = [context.county_ids.index(c) for c in counties]
    frame = context.baseline_types.reindex(list(counties)).fillna(0.0)
    return frame, draws.baseline_scale[rows], counties


def _channel_b_result(
    key: str, title: str, res: ChannelBResult, ledger: Ledger, notes: tuple[str, ...]
) -> ReformResult:
    county_ids = tuple(str(c) for c in res.county_ids)
    records = {"state": res.state, "crosscheck_share": res.crosscheck_share}
    if "state" in res.crosscheck:
        records["crosscheck_state"] = res.crosscheck["state"]
    records.update({f"type_{t}": r for t, r in res.by_type.items()})
    records.update(getattr(res, "records", None) or {})
    return ReformResult(
        reform=key,
        title=title,
        level="county",
        geoids=county_ids,
        county_of=county_ids,
        added=np.ascontiguousarray(res.added.sum(axis=1)),
        headline=res.state,
        steps=tuple(s.record for s in res.steps),
        records=records,
        assumption_ids=res.state.assumption_ids,
        notes=notes,
        detail=res,
        ledger=ledger,
    )


@register("fees", "Development fee reduction")
def fees_adapter(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
    """Benchmark reform 5 (fee cut) through ``scenarios.fees.fee_reform``.

    Args:
        context: The run context.
        draws: The run's draws; the baseline scale carries baseline uncertainty.
        options: ``view``: ``"benchmark"`` (default), ``"state"`` or
            ``"deferral"``; ``variant``: a named fee variant.

    Returns:
        Added units by county and draw.
    """
    options = expand_options("fees", options)
    view = str(options.get("view", "benchmark"))
    if view not in VIEWS:
        raise ValueError(f"fees view must be one of {VIEWS}, got {view!r}")
    ledger = reform_ledger(context, draws, "fees", options, family="fees")
    baseline, scale, _ = _channel_b_inputs(context, draws)
    baseline, window = _baseline_window(context, baseline, options)
    res = fee_reform(
        baseline,
        context.state.tracts,
        ledger,
        view=view,
        n_draws=draws.n,
        seed=draws.seed,
        baseline_scale=scale,
        capacity_case=str(options.get(OPTION_CAPACITY_CASE, "none")),
    )
    title = context.state.scenarios["fees"].title
    notes = (*res.notes, *_variant_notes("fees", options), *window[1])
    out = _channel_b_result("fees", title, res, ledger, notes)
    return _with_window(out, window[0])


def _baseline_window(
    context: RunContext, baseline: pd.DataFrame, options: Mapping[str, Any]
) -> tuple[pd.DataFrame, tuple[dict[str, Record], tuple[str, ...]]]:
    """Scale the county baseline by a named baseline-window sensitivity (``baseline_window``).

    The fee and parking estimates are linear in the baseline, so scaling it by
    the window's factor (``scenarios.fees.window_factor``) re-runs them under
    that window. Shown beside the headline as a sensitivity; never subtracted.
    """
    name = options.get(OPTION_WINDOW)
    if not name:
        return baseline, ({}, ())
    factor, entry = window_factor(str(name), context.state.state)
    record = rec.quantity(
        f"baseline factor of the window sensitivity {name}",
        factor,
        "ratio",
        formula=(
            f"five-year baseline under the window {entry['five_year']:,.0f} / shipped state "
            f"baseline {entry['shipped_state_component']:,.0f} = {factor:.4f} "
            "(assumptions/calibration/baseline_reconciliation.yaml)"
        ),
        assumption_ids=tuple(entry.get("assumption_ids") or (str(name),)),
        source_ids=tuple(entry.get("sources") or ()),
    )
    note = (
        f"Baseline-window sensitivity '{name}' (not the benchmark preset): every county's "
        f"baseline is scaled by {factor:.4f} ({entry.get('label', name)}). Shown beside the "
        "headline as a sensitivity; it is never subtracted from any result.",
    )
    return baseline * factor, ({"baseline_window_factor": record}, note)


def _with_window(out: ReformResult, records: Mapping[str, Record]) -> ReformResult:
    return replace(out, records={**out.records, **records}) if records else out


def _transit_flags(context: RunContext, ledger: Ledger) -> pd.Series:
    """Transit-rich tract flags, worked out once per state and reused.

    The flags depend only on the state's blocks, stops and outlines and on the
    fixed major-stop values, so they are kept on the state context (keyed by
    those values) and every later run of the same state reads them back.
    """
    key = ("transit_rich", tuple(ledger[i].central for i in TRANSIT_IDS))
    store = context.state.derived
    if key not in store:
        state = context.state
        store[key] = transit_rich_tracts(
            state.blocks, state.stops, ledger, boundaries=state.boundaries
        )
    return store[key]


@register("parking", "Parking requirement reduction")
def parking_adapter(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
    """Benchmark reform 4 (parking minimums removed) through ``scenarios.parking``.

    The transit-rich tract flags depend only on fixed ledger values (the
    major-stop rule), so they are worked out once per run context and reused.

    Args:
        context: The run context.
        draws: The run's draws; the baseline scale carries baseline uncertainty.
        options: ``response``: ``"share"`` (default: the benchmark parking rule,
            about 60% of the old minimum still built in transit-rich tracts,
            85-100% elsewhere) or
            ``"provided"``; ``variant``: a named parking variant;
            ``minimum_share_kept``: share of the old minimum left in force
            (0, the benchmark; used by the policy dial ``parking_minimum``).

    Returns:
        Added units by county and draw.
    """
    options = expand_options("parking", options)
    ledger = reform_ledger(context, draws, "parking", options, family="parking")
    baseline, scale, _ = _channel_b_inputs(context, draws)
    baseline, window = _baseline_window(context, baseline, options)
    state = context.state
    flags = _transit_flags(context, ledger)
    which = str(options.get(OPTION_MINIMUMS, "default"))
    if which not in MINIMUMS_CHOICES:
        raise ValueError(
            f"parking option minimums must be one of {MINIMUMS_CHOICES}, got {which!r}"
        )
    counties = tuple(str(c) for c in baseline.index)
    from visionhousing.engine import place_rights
    from visionhousing.engine.state_rights import parking_reach

    # State law that already bars parking minimums (North Carolina from 2027) holds in
    # every parking run: its county factor multiplies any read-local-law reach. Oregon,
    # Washington and Maine cap minimums by state law (engine.place_rights) the same way.
    count = options.get(OPTION_POPULATION)
    if count:
        # A named variant (wa_parking_census_2020_population): place sizes from another
        # count of the state's block.
        state_reach, state_notes, reach_ids = place_rights.parking_reach(
            state, counties, ledger, population_count=str(count), with_ids=True
        )
    else:
        state_reach, state_notes, reach_ids = parking_reach(state, counties, ledger, with_ids=True)
    nc_style = state_reach is not None and not count
    if state_reach is None and not count:
        state_reach, state_notes, reach_ids = place_rights.parking_reach(
            state, counties, ledger, with_ids=True
        )
    caps, state_reach, state_notes = _state_caps(
        context, ledger, flags, counties, options, state_reach, state_notes, nc_style
    )
    # The state-law reach's inputs (the delivered share, the window, the growth-area
    # shares) are listed on the records it scales; a cap variant that drops it lists
    # its own inputs instead (StateCaps.ids: the window, the growth-area shares).
    reach_ids = reach_ids if state_reach is not None else ()
    local_notes: tuple[str, ...] = ()
    if which == "local_readings":
        mix, local_notes = _local_minimums(
            state, counties, flags, str(options.get(OPTION_READINGS_STATE, ""))
        )
    elif which != "default":
        mix = _verified_minimums(state, counties, flags, bar=which == "verified_bar")
    else:
        mix = None
    res = parking_reform(
        baseline,
        state.tracts,
        state.blocks,
        state.stops,
        ledger,
        n_draws=draws.n,
        seed=draws.seed,
        baseline_scale=scale,
        transit_rich=flags,
        reach=_times(
            None if which == "verified" else _parking_reach(state, baseline.index), state_reach
        ),
        response=str(options.get("response", "share")),
        min_share_kept=float(options.get(OPTION_MIN_KEPT, 0.0)),
        minimums=mix,
        caps=caps,
        reach_ids=reach_ids,
    )
    title = state.scenarios["parking"].title
    # A state law already in force (North Carolina's parking law) is said first.
    notes = (*state_notes, *res.notes, *local_notes, *_variant_notes("parking", options),
             *window[1])  # fmt: skip
    out = _with_window(_channel_b_result("parking", title, res, ledger, notes), window[0])
    # A run whose city sizes read a state estimate (Washington's OFM estimates, the
    # benchmark's count) cites it on its headline.
    out = _with_sources(out, _count_sources(state, count, "parking"))
    law = state.local_law
    if law is None or law.parking.empty:
        return out
    county_notes = {
        c: (str(law.parking_note(c)), (law.source_id,))
        for c in sorted(law.parking_factors())
        if c in out.geoids
    }
    return replace(out, county_notes=county_notes)


def _state_caps(
    context: RunContext,
    ledger: Ledger,
    flags: pd.Series,
    counties: tuple[str, ...],
    options: Mapping[str, Any],
    state_reach: np.ndarray | None,
    state_notes: tuple[str, ...],
    nc_style: bool,
) -> tuple[Any, np.ndarray | None, tuple[str, ...]]:
    """State caps on the old minimum (option ``state_caps``); the benchmark returns no caps.

    ``in_reach`` drops the place-rights reach factor of Oregon, Washington and
    Maine (the fixed delivered share) and caps the drawn minimum there instead;
    a state-rights reach (North Carolina's no-minimum law) is kept as it is.
    """
    from visionhousing.engine.parking_caps import CAP_CHOICES, in_reach_caps, vt_caps

    choice = str(options.get(OPTION_STATE_CAPS, "none"))
    if choice not in CAP_CHOICES:
        raise ValueError(f"parking option {OPTION_STATE_CAPS} must be one of {CAP_CHOICES}, "
                         f"got {choice!r}")  # fmt: skip
    if choice == "none":
        return None, state_reach, state_notes
    reading = str(options.get(OPTION_CAP_READING, "scale"))
    state = context.state
    if choice == "vt_4414":
        caps, notes = vt_caps(state, counties, ledger, flags, reading=reading)
        return caps, state_reach, (*state_notes, *notes)
    if nc_style:
        return None, state_reach, state_notes
    count = options.get(OPTION_POPULATION)
    caps, notes = in_reach_caps(
        state, counties, ledger, flags, reading=reading,
        population_count=str(count) if count else None,
    )  # fmt: skip
    if caps is None:
        return None, state_reach, state_notes
    return caps, None, notes


_MIN_TABLES = {
    "muni_zoning_rules": {"geoid": str},
    "tract_municipalities": {"tract": str, "county": str, "cousub": str},
    "tract_places": {"tract": str, "county": str, "place": str},
    "places_2020": {"place": str, "place_type": str, "counties": str},
    "law_documents": {"doc_id": str, "source_id": str},
}


def _law_table(state: Any, name: str) -> pd.DataFrame | None:
    """A law table of the state's pack, read once; ``None`` when absent.

    A table placed in ``state.derived[("parking_law_table", name)]`` (tests)
    is used as is.
    """
    from visionhousing.scenarios.extra_common import _folder

    key = ("parking_law_table", name)
    if key in state.derived:
        return state.derived[key]
    table = None
    folder = _folder(state) if not getattr(state, "synthetic", False) else None
    if folder is not None:
        for cand in (folder / f"{name}.csv.gz", folder / f"{name}.csv"):
            if cand.is_file():
                table = pd.read_csv(cand, dtype=_MIN_TABLES[name])
                break
    state.derived[key] = table
    return table


def _verified_minimums(
    state: Any, counties: tuple[str, ...], flags: pd.Series, *, bar: bool = False
) -> MinimumMix:
    """Verified, in-force local parking minimums mixed into each county (option ``minimums``).

    Reads ``muni_zoning_rules`` and ``tract_municipalities`` from the state's
    pack (read-only, through :mod:`visionhousing.law.parking_rules`); the
    fields and words come from ``verified_minimums`` in
    ``assumptions/cost_reforms.yaml``. With no tables every home keeps the
    ledger default. With ``bar`` only the non-zero minimums of the counties
    the parking hook qualifies (``state.local_law.parking``, the 50% resident
    bar of ``assumptions/law/hooks.yaml``) are kept (:func:`bar_minimums`).
    """
    from visionhousing.law.parking_rules import verified_parking_minimums
    from visionhousing.scenarios.fees import load_cost_settings

    cfg = load_cost_settings()["verified_minimums"]
    rules = _law_table(state, "muni_zoning_rules")
    table = verified_parking_minimums(
        rules,
        apartment_fields=tuple(cfg["apartment_fields"]),
        small_fields=tuple(cfg["small_building_fields"]),
    )
    bar_counties: tuple[str, ...] | None = None
    if bar:
        law = state.local_law
        qual = () if law is None or law.parking.empty else law.parking["county"].astype(str)
        bar_counties = tuple(sorted(c for c in set(qual) if c in set(counties)))
        table = bar_minimums(table, bar_counties)
    docs = _law_table(state, "law_documents")
    sources: set[str] = set()
    if docs is not None and len(table):
        by_doc = dict(zip(docs["doc_id"], docs["source_id"], strict=False))
        sources = {str(by_doc[d]) for d in table["doc_id"] if d in by_doc}
    if not sources and len(table):
        law = state.local_law
        sources = {law.source_id if law is not None else "pa_municipal_ordinances"}
    return minimum_mix(
        state.tracts,
        _law_table(state, "tract_municipalities"),
        flags,
        table,
        counties,
        source_ids=tuple(sorted(sources)),
        assumption_id=str(cfg["id"]),
        weight_words=" ".join(str(cfg.get("weight", "")).split()),
        bar_counties=bar_counties,
    )


def _local_minimums(
    state: Any, counties: tuple[str, ...], flags: pd.Series, readings_state: str
) -> tuple[MinimumMix, tuple[str, ...]]:
    """Verified local-reading minimums (Vermont, Wyoming, Ohio, Maine, North Carolina) by county.

    Only for the state the variant names (``readings_state``); in any other
    state, or with no ``tract_municipalities`` (county subdivisions) or
    ``tract_places`` (Census places, :func:`_place_readings`; a county's own
    rule also needs ``places_2020``, :func:`_county_readings`) table to place
    the places on tracts, every home keeps the ledger default and the run equals the
    benchmark draw for draw. Zero minimums are blanked where the county reach
    factor already takes them out (as :func:`bar_minimums` does).
    """
    from visionhousing.data.sources.munstats import PLACE_CODES_SOURCE
    from visionhousing.engine.law_floor import load_local_settings, local_parking_minimums
    from visionhousing.law.places import COUNTY_GEOID_DIGITS

    cfg = load_local_settings()
    code = str(state.state).upper()
    words = " ".join(str(cfg.get("weight", "")).split())
    kw = {"assumption_id": str(cfg["id"]), "weight_words": words}
    if readings_state.upper() != code:
        return MinimumMix.default_only(len(counties), **kw, words=(
            f"Local readings variant for {readings_state or 'no state'}; this run is {code}, so "
            "every home keeps the labelled default (equal to the benchmark)."
        )), ()  # fmt: skip
    table, notes = local_parking_minimums(code, settings=cfg)
    # a county's own rule is placed with the place code list (incorporated or not)
    codes = (PLACE_CODES_SOURCE,) if (
        table["geoid"].astype(str).str.len() == COUNTY_GEOID_DIGITS).any() else ()  # fmt: skip
    table, tm, place_notes, xwalk = _place_readings(
        state, table, _law_table(state, "tract_municipalities"), str(cfg["crosswalk_source_id"])
    )
    notes = (*notes, *place_notes)
    reach = _parking_reach(state, pd.Index(counties))
    if reach is not None and len(table):
        table = bar_minimums(table, sorted({str(g)[:5] for g in table["geoid"]}))
    by_cousub = xwalk == str(cfg["crosswalk_source_id"])
    if len(table) and tm is None and by_cousub:
        notes = (*notes, "The pack has no tract_municipalities table, so these places cannot be "
                 "placed on tracts: every home keeps the labelled default (equal to the "
                 "benchmark) until the pack has it.")  # fmt: skip
    mix = minimum_mix(
        state.tracts,
        tm,
        flags,
        table,
        counties,
        source_ids=(str(cfg["source_id"]), xwalk, *codes) if len(table) else (),
        **kw,
        words=(
            f"The old minimum is the verified local minimum from the {code} local readings "
            "wherever a place's parking fact is verified and in force on the run's as-of date "
            "(records parking_verified_share and parking_default_share give the split of "
            "baseline homes), and the ledger default (labelled as a default) everywhere else. "
            "Spaces avoided = max(v, m) - max(v, m left), with v from the default minimum, so "
            "a verified minimum at or below v (or zero) avoids nothing."
        ),
    )
    if len(table) and mix.munis == 0 and tm is not None and by_cousub:
        notes = (*notes, "None of these places is a county subdivision found in "
                 "tract_municipalities (a city that is a Census place needs a place crosswalk): "
                 "every home keeps the labelled default.")  # fmt: skip
    return mix, tuple(notes)


def _place_readings(
    state: Any, table: pd.DataFrame, tract_munis: pd.DataFrame | None, by_cousub: str
) -> tuple[pd.DataFrame, pd.DataFrame | None, tuple[str, ...], str]:
    """Put place-level readings (7-digit ``geoid``, a Census place) on the pack's place pieces.

    A Wyoming city is a Census place, not a county subdivision, so it is
    placed through ``tract_places`` (:func:`visionhousing.law.places.place_pieces`,
    :func:`visionhousing.law.places.readings_on_places`) instead of
    ``tract_municipalities``. The two tables are never mixed: when a state's
    readings in force are all places, the place pieces are used; when they
    mix places and county subdivisions, the subdivisions are used and the
    places keep the default (noted). Rows are unchanged when there is no
    place reading.

    Returns:
        ``(rows, pieces, notes, source id)``: the source id is the crosswalk's,
        ``by_cousub`` (the settings' ``crosswalk_source_id``) or the place
        block assignment file (``census_baf_2020_place``).
    """
    from visionhousing.data.sources.munstats import BAF_PLACE_SOURCE
    from visionhousing.law.places import (
        COUNTY_GEOID_DIGITS,
        PLACE_GEOID_DIGITS,
        place_pieces,
        readings_on_places,
    )

    by_place = BAF_PLACE_SOURCE
    if table.empty:
        return table, tract_munis, (), by_cousub
    if (table["geoid"].astype(str).str.len() == COUNTY_GEOID_DIGITS).any():
        return _county_readings(state, table, tract_munis, by_cousub)
    is_place = table["geoid"].astype(str).str.len() == PLACE_GEOID_DIGITS
    if not is_place.any():
        return table, tract_munis, (), by_cousub
    names = ", ".join(table.loc[is_place, "name"].astype(str))
    if not is_place.all():
        return table[~is_place].reset_index(drop=True), tract_munis, (
            f"{names}: Census places read with county subdivisions in one state; the places "
            "keep the labelled default (the two crosswalks are not mixed).",
        ), by_cousub  # fmt: skip
    tp = _law_table(state, "tract_places")
    if tp is None:
        return table, None, (
            f"{names}: a Census place, and the pack has no tract_places table to place it on "
            "tracts: every home keeps the labelled default (equal to the benchmark).",
        ), by_place  # fmt: skip
    return readings_on_places(table, tp), place_pieces(tp), (
        f"{names}: a Census place, placed on tracts by 2020 housing units in tract_places "
        "(2020 block assignment, places).",
    ), by_place  # fmt: skip


def _county_readings(
    state: Any, table: pd.DataFrame, tract_munis: pd.DataFrame | None, by_cousub: str
) -> tuple[pd.DataFrame, pd.DataFrame | None, tuple[str, ...], str]:
    """Put a county's own reading (5-digit ``geoid``) on the county's unincorporated area.

    A North Carolina county zones only outside its towns, so its reading covers
    the county's pieces of ``tract_places`` outside every incorporated place
    (census-designated places are not governments and count as unincorporated),
    told apart by ``places_2020.place_type``
    (:func:`visionhousing.law.places.place_pieces` with ``incorporated``). A
    city reading (7-digit ``geoid``) in the same state is placed on the same
    pieces. County subdivision readings are never mixed with them: with any in
    the table, the county and place readings keep the default (noted). With no
    ``tract_places`` or ``places_2020`` table every home keeps the default and
    the run equals the benchmark. Land a town plans outside its limits is not on
    the Census place map, so it counts as the county's (stated in the note).

    Returns:
        As :func:`_place_readings`.
    """
    from visionhousing.data.sources.munstats import BAF_PLACE_SOURCE
    from visionhousing.law.places import (
        COUNTY_GEOID_DIGITS,
        PLACE_GEOID_DIGITS,
        place_pieces,
        readings_on_places,
    )
    from visionhousing.law.state_rights import INCORPORATED

    digits = table["geoid"].astype(str).str.len()
    on_places = digits.isin([COUNTY_GEOID_DIGITS, PLACE_GEOID_DIGITS])
    names = ", ".join(table.loc[on_places, "name"].astype(str))
    if not on_places.all():
        return table[~on_places].reset_index(drop=True), tract_munis, (
            f"{names}: county and place readings read with county subdivisions in one state; "
            "they keep the labelled default (the crosswalks are not mixed).",
        ), by_cousub  # fmt: skip
    tp = _law_table(state, "tract_places")
    pl = _law_table(state, "places_2020")
    if tp is None or pl is None:
        missing = "tract_places" if tp is None else "places_2020"
        return table, None, (
            f"{names}: a county's own rule covers only its unincorporated area, and the pack "
            f"has no {missing} table to find it: every home keeps the labelled default (equal "
            "to the benchmark).",
        ), BAF_PLACE_SOURCE  # fmt: skip
    towns = pl.loc[pl["place_type"].astype(str) == INCORPORATED, "place"]
    return readings_on_places(table, tp), place_pieces(tp, incorporated=towns), (
        f"{names}: placed on tracts by 2020 housing units in tract_places; a county's own "
        "rule covers its pieces outside every incorporated place (places_2020; "
        "census-designated places count as unincorporated). Land a town plans outside its "
        "limits is not on the Census place map, so it counts under the county's rule here.",
    ), BAF_PLACE_SOURCE  # fmt: skip


def _times(a: np.ndarray | None, b: np.ndarray | None) -> np.ndarray | None:
    """Two optional county factors multiplied (``None`` when neither is set)."""
    if a is None or b is None:
        return b if a is None else a
    return np.asarray(a, dtype=float) * np.asarray(b, dtype=float)


def _parking_reach(state: Any, counties: pd.Index) -> np.ndarray | None:
    """County parking reach from read local law (1 where nothing is read), or ``None``."""
    law = state.local_law
    if law is None or law.parking.empty:
        return None
    factors = law.parking_factors()
    return np.array([factors.get(str(c), 1.0) for c in counties], dtype=float)


def _sf_only_floor(
    floor: Any, options: Mapping[str, Any], state: str
) -> tuple[Any, tuple[str, ...]]:
    """Apply option ``sf_only_share`` to a missing-middle floor (variant ``sf_only_state_floor``).

    ``statewide`` (or absent, the benchmark) returns the floor unchanged. ``state_floor``
    sets the floor's ``at_floor_share``; a state with no floor in force (or a method the
    floor does not apply to) is left as it is, with a note.
    """
    choice = str(options.get(OPTION_SF_ONLY) or "statewide")
    if choice not in SF_ONLY_CHOICES:
        raise ValueError(f"sf_only_share must be one of {SF_ONLY_CHOICES}, got {choice!r}")
    if choice == "statewide":
        return floor, ()
    if floor is None:
        return None, (
            f"Single-family-only share: no state middle-housing floor applies in {state} in "
            "this run, so every lot keeps the statewide share (the variant changes nothing).",
        )
    from visionhousing.scenarios.missing_middle import AT_FLOOR_PARAM

    return replace(floor, at_floor_share=AT_FLOOR_PARAM), (
        "Single-family-only share (variant): where the state floor covers a lot (it allows "
        f"more than one home there that year), {AT_FLOOR_PARAM} (lots whose local zoning "
        "allows no more homes than the floor) replaces missing_middle.sf_only_zoned_share; "
        "lots the floor does not cover keep the statewide share. Towns allowing more than "
        "the floor stay out, as in the benchmark.",
    )


def _middle_adapter(scenario_id: str):
    def adapter(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
        state = context.state
        scenario = state.scenarios[scenario_id]
        options = expand_options("missing_middle", options)
        ledger = reform_ledger(context, draws, scenario_id, options, family="missing_middle")
        ledger = apply_overrides(ledger, package_changes("missing_middle", ledger, options))
        scope = middle_scope(scenario_id, scenario)
        method = str(options.get("method", "mix"))
        floor, floor_notes = middle_floor_for(
            state, ledger, method, local=options.get(OPTION_LOCAL_RIGHTS)
        )
        if floor is None and not floor_notes:
            # Oregon, Washington and Maine: their state floors (engine.place_rights).
            from visionhousing.engine import place_rights

            # A named variant (wa_missing_middle_census_2020_population) passes another
            # count of the state's block (option population_count).
            count = options.get(OPTION_POPULATION)
            floor, floor_notes = place_rights.middle_floor(
                state, ledger, method, population_count=str(count) if count else None
            )
        floor, lift_notes = _sf_only_floor(floor, options, state.state)
        floor_notes = (*floor_notes, *lift_notes)
        res = missing_middle_funnel(
            state.tracts,
            ledger,
            None,
            scope,
            draws=draws.n,
            seed=draws.seed,
            adu_lots=options.get(OPTION_ADU_LOTS),
            method=method,
            rivals=options.get(OPTION_RIVALS),
            floor=floor,
        )
        head = res.records[MIDDLE_HEADLINE]
        notes = [*scenario.notes, f"Lot-size fit from: {res.fit_source}.", *floor_notes]
        notes += _variant_notes("missing_middle", options)
        if "proto_duplex_alone" in res.records:
            notes.append(
                "Prototype comparison (records proto_*): a duplex, a fourplex and a six-unit "
                "building on the same lots and draws. Bigger buildings need bigger lots, the "
                "building code above two homes, accessible ground-floor homes from four, and "
                "commercial financing from five, so a duplex can pencil where a six-unit "
                "building does not."
            )
        draft = sorted(
            i for i in head.assumption_ids if i in ledger and ledger[i].status == "draft"
        )
        if draft:
            notes.append(_draft_note(draft, ledger))
        return ReformResult(
            reform=scenario_id,
            title=scenario.title,
            level="tract",
            geoids=tuple(str(g) for g in res.geoids),
            county_of=tuple(str(c) for c in res.counties),
            added=_by_tract(res.stages[MIDDLE_HEADLINE]),
            headline=head,
            steps=tuple(res.funnel()),
            records=dict(res.records),
            assumption_ids=head.assumption_ids,
            notes=tuple(notes),
            detail=res,
            ledger=ledger,
            **_site_arrays(res, MIDDLE_STOCK),
        )

    return adapter


def _site_arrays(res: Any, stock_stage: str) -> dict[str, Any]:
    """Year shares and the gross/net arrays of a redevelopment funnel, as tracts x draws."""

    def t(arr: Any) -> np.ndarray | None:
        return None if arr is None else _by_tract(arr)

    return {
        "year_share": res.year_share,
        "net_stock": t(res.stages[stock_stage]),
        "removed": t(res.removed),
        "baseline_on_sites": t(res.baseline_on_sites),
    }


def _by_tract(arr: Any) -> np.ndarray:
    """A draws x tracts funnel array seen as tracts x draws, without copying it.

    The engine's results are tracts x draws; the funnels work draws x tracts.
    A transposed *view* shares the funnel's memory, so the run keeps one copy of
    each array instead of two. Every number is the same; only the memory layout
    differs.
    """
    return np.asarray(arr, dtype=float).T


register("missing_middle", "Missing middle", family="missing_middle")(
    package_scaled("missing_middle", _middle_adapter("missing_middle"))
)
register("adu", "Accessory dwelling units", family="adu")(
    package_scaled("adu", _adu_adapter("adu"))
)
register("pa_hb2186", "Pennsylvania HB 2186 (ADUs)", family="adu", uses="pa_hb2186")(
    package_scaled("adu", _adu_adapter("pa_hb2186"))
)
register("pa_sb1346", "Pennsylvania SB 1346 (ADUs)", family="adu", uses="pa_sb1346")(
    package_scaled("adu", _adu_adapter("pa_sb1346"))
)


# ---------------------------------------------------------------- transit-oriented density

OPTION_DISTANCE = "distance"
"""TOD option: the distance choice (see ``scenarios.tod.DISTANCES``)."""

OPTION_WALK = "walk"
"""TOD option: ``"straight"`` (default: the benchmark preset) or
``"network"`` (network walksheds and the peak frequent-bus rule, where the pack has them)."""

OPTION_DECOMPOSE = "decompose"
"""TOD option: also run the low-rise prototype and a 3/4-mile coverage on the same
draws and report why the estimate is what it is (``scenarios.tod.zero_decomposition``)."""

OPTION_EXISTING = "existing_capacity"
"""TOD option: how land a state already zones by right near transit is handled
(``scenarios.tod.EXISTING_METHODS``). ``capacity`` (default; used where the pack has
``mbta_3a_capacity_tract``): additional legal capacity = max(0, proposed - existing)
on the same land. ``acre_share`` (variant ``tod_ma_acre_share``): the older rule that
takes ``tod.state_zoned_overlap_share`` of district acres out of the developable land."""

OPTION_EXISTING_SUBTRACT = "existing_3a_subtract"
"""TOD option (capacity rule only; ``scenarios.tod.EXISTING_SUBTRACT``): ``full``
(default, the headline: subtract all existing 3A capacity) or ``q_scaled`` (variant
``tod_ma_3a_q_scaled``: subtract q x existing, as base-zoning land does)."""


def tod_by_right(
    state: Any, tracts: pd.DataFrame, options: Mapping[str, Any]
) -> tuple[str, Any, np.ndarray | None]:
    """Which by-right rule a TOD run uses, and its inputs.

    Returns:
        ``(method, existing_for, zoned_m2)``: ``existing_for(suffix)`` gives the
        :class:`~visionhousing.scenarios.tod.ExistingCapacity` at a distance
        suffix (``None`` when the capacity rule is not used); ``zoned_m2`` is the
        acre-share input (``None`` when not used). ``method`` is ``"capacity"``,
        ``"acre_share"`` or ``"none"`` (no by-right table in the pack).
    """
    from visionhousing.scenarios.extra_common import pack_table

    method = str(options.get(OPTION_EXISTING, EXISTING_METHODS[0]))
    if method not in EXISTING_METHODS:
        raise ValueError(f"TOD {OPTION_EXISTING} must be one of {EXISTING_METHODS}, got {method!r}")
    table = pack_table(state, "mbta_3a_capacity_tract") if method == "capacity" else None
    if table is not None:
        cache: dict[str, Any] = {}

        def existing_for(suffix: str) -> Any:
            if suffix not in cache:
                cache[suffix] = existing_capacity(tracts, table, suffix)
            return cache[suffix]

        return "capacity", existing_for, None
    zoned = zoned_land_m2(tracts, getattr(state, "zoned_districts", None))
    return ("acre_share" if zoned is not None else "none"), (lambda _s: None), zoned


def _tod_state_law_record(
    tracts: pd.DataFrame, scope: Any, info: Mapping[str, Any], ledger: Ledger
) -> Any:
    """Share of eligible land near stops that state law already zones at the benchmark's density."""
    from visionhousing.engine import records as rec

    land = pd.to_numeric(tracts.get(f"transit_land_m2_{scope.suffix}"), errors="coerce")
    land = np.clip(np.nan_to_num(np.asarray(land, dtype=float)), 0.0, None)
    total = float(land.sum())
    c = np.asarray(info["c"], dtype=float)
    q = np.asarray(info["q"], dtype=float)
    share = q * (float((land * c).sum()) / total if total > 0 else 0.0)
    q_id = str(info["q_id"])
    return rec.from_draws(
        "share of eligible land near stops that state law already zones at the benchmark's "
        "density (taken out of the developable land)",
        share,
        "share",
        expression=(
            "q x the sum over tracts of eligible land x c / eligible land, c = the tract's share "
            "of 2020 homes in places the state's transit-area rule reaches (window-year mean); "
            "each tract's developable land is multiplied by 1 - c x q"
        ),
        inputs=[rec.from_parameter(q_id, ledger[q_id])],
        assumption_ids=[q_id],
        source_ids=list(info.get("sources") or ()),
        tier=1,
    )


MF_COLUMN = "units_5plus"
"""Baseline structure-type column whose county totals cap TOD absorption."""


def _tod_tracts(context: RunContext, ledger: Ledger) -> pd.DataFrame:
    """The tract table with the transit columns.

    Straight-line columns are worked out from blocks if the pack lacks them;
    network-walkshed columns are added when the pack has ``transit_walk_tract``
    (:func:`visionhousing.scenarios.tod.network_columns`).
    """
    straight = _tod_straight_tracts(context, ledger)
    walk = getattr(context.state, "transit_walk", None)
    if walk is None:
        return straight
    key = ("tod_tracts_walk", id(straight))
    if key not in context.cache:
        context.cache[key] = (straight, network_columns(straight, walk))
    return context.cache[key][1]


def _tod_straight_tracts(context: RunContext, ledger: Ledger) -> pd.DataFrame:
    """The tract table with straight-line transit columns, from blocks if the pack lacks them."""
    from visionhousing.features.transit import TransitRule, tract_transit_features

    state = context.state
    tracts = state.tracts
    if "transit_land_m2_0_50mi" in tracts:
        return tracts
    rule = TransitRule.from_ledger(ledger)
    key = ("tod_tracts", tuple(ledger[i].central for i in TransitRule.LEDGER_IDS))
    if key not in context.cache:
        feats = tract_transit_features(
            state.blocks, state.stops, rule, tracts=tracts["geoid"].astype(str)
        )
        feats = feats.drop(columns=["transit_major_stops", "transit_rich"]).set_index("tract")
        geoids = tracts["geoid"].astype(str)
        merged = tracts.copy()
        for name in feats.columns:
            merged[name] = geoids.map(feats[name]).fillna(0.0).to_numpy()
        context.cache[key] = merged.reset_index(drop=True)
    return context.cache[key]


def tod_adapter(context: RunContext, draws: Draws, options: Mapping[str, Any]) -> ReformResult:
    """Benchmark reform 3 (transit-oriented density) through ``scenarios.tod.tod_funnel``.

    Args:
        context: The run context.
        draws: The run's draws; the baseline scale sets the absorption cap by draw.
        options: ``walk``: ``"straight"`` (default, the benchmark preset) or
            ``"network"`` (used only where the pack has the walkshed table;
            otherwise the run falls back to straight-line and says so);
            ``distance``: ``0.25``, ``0.5`` (network default) or ``0.75``, or
            ``"d07"`` (straight-line default);
            ``decompose``: also run the zero decomposition; ``variant``: a
            named TOD variant.

    Returns:
        Added units by tract and draw.
    """
    state = context.state
    scenario = state.scenarios["tod"]
    options = expand_options("tod", options)
    ledger = reform_ledger(context, draws, "tod", options, family="tod")
    has_walk = has_walksheds(state)
    walk = str(options.get(OPTION_WALK, "straight"))
    if walk == "network" and not has_walk:
        walk = "straight"  # disclosed below: no walkshed table in this state's pack
    default = NETWORK_DISTANCE if walk == "network" else DEFAULT_DISTANCE
    scope = tod_scope("tod", scenario, options.get(OPTION_DISTANCE, default), walk)
    scope = replace(scope, network_sources=with_network_source(NETWORK_SOURCES, state.state))
    tracts = _tod_tracts(context, ledger)
    order = sorted(set(tracts["county"].astype(str)))
    rows = [context.county_ids.index(c) for c in order]
    mf = context.baseline_types.get(MF_COLUMN)
    by_right, existing_for, zoned = tod_by_right(state, tracts, options)
    subtract = str(options.get(OPTION_EXISTING_SUBTRACT, EXISTING_SUBTRACT[0]))
    if subtract not in EXISTING_SUBTRACT:
        raise ValueError(
            f"TOD {OPTION_EXISTING_SUBTRACT} must be one of {EXISTING_SUBTRACT}, got {subtract!r}"
        )

    from visionhousing.engine import place_rights

    # Oregon and Washington: land state law already zones at the benchmark's density
    # near transit (engine.place_rights); None everywhere else (no change).
    land, land_info, land_notes = place_rights.tod_land(state, ledger, draws.n, draws.seed)
    if land is not None and list(tracts["geoid"].astype(str)) != list(
        state.tracts["geoid"].astype(str)
    ):
        raise ValueError("TOD tract table is not in the state's tract order")

    def funnel(led: Ledger, sc: Any) -> Any:
        return tod_funnel(
            tracts,
            led,
            sc,
            mf_baseline=mf,
            mf_scale=draws.baseline_scale[rows],
            draws=draws.n,
            seed=draws.seed,
            zoned_m2=zoned,
            existing=existing_for(sc.suffix),
            existing_subtract=subtract,
            land_factor=land,
        )

    res = funnel(ledger, scope)
    head = res.records[TOD_HEADLINE]
    records = dict(res.records)
    if land is not None:
        records["state_law_land_share"] = _tod_state_law_record(tracts, scope, land_info, ledger)
    notes = [
        *(n for n in scenario.notes if "added when this scenario is built" not in n),
        f"Distance: {distance_words(scope.distance, scope.walk)}. Net-new share "
        "(tod.net_new_share) is wide: homes moved within the region are not counted.",
        "Parking near stops is already reduced inside the TOD pro forma (the transit-rich "
        "still-built share); the parking reform counts baseline production only, so no unit "
        "is counted twice.",
    ]
    notes = [*land_notes, *notes]
    if mf is None:
        notes.append("No baseline 5+ unit permits: no absorption cap applied.")
    notes += _variant_notes("tod", options)
    county_notes = _walk_county_notes(state, tracts, scope)
    no_stops = _no_major_stops_note(state.stops)
    if no_stops:
        notes.append(no_stops)
        county_notes = {
            c: (f"{text}; {no_stops}", srcs) for c, (text, srcs) in county_notes.items()
        }
    if "already_zoned" in records:
        notes.append(
            "Land the state already zones for multi-family homes by right near transit "
            "(Section 3A districts inside station areas) is taken out of the land that could "
            "become a mid-rise site (record already_zoned; ledger tod.state_zoned_overlap_share)."
        )
        county_notes = _zoned_county_notes(county_notes, res, tracts)
    if by_right == "capacity" and res.existing is not None:
        r = records
        w = by_right_words(str(getattr(state, "state", "")))
        unresolved = 1.0 - float(r["existing_3a_resolved_share"].value or 0.0)
        notes.append(
            f"Land {w['who']} already zones for multi-family homes by right near transit "
            f"({w['land']}) counts only "
            "its additional legal capacity: max(0, homes the FAR 2.5 five-storey prototype "
            f"allows - homes {w['district']} already allows) on the same developable land, in "
            "gross homes (records existing_3a_*, proposed_3a_capacity, additional_3a_capacity). "
            f"{w['floor']}Eligible land in tracts with no "
            f"{w['missing']}: {unresolved:.0%}, existing by-right "
            "capacity 0 there (base-zoning rule). Variant tod_ma_acre_share keeps the older "
            "acre-share rule."
            + (
                " This run (option existing_3a_subtract: q_scaled) subtracts only q x the "
                "existing 3A capacity (q = tod.baseline_replacement_probability), as on "
                "base-zoning land."
                if subtract == "q_scaled"
                else ""
            )
        )
        county_notes = _existing_county_notes(county_notes, res, tracts, w["capacity"])
    if not has_walk:
        notes.append(
            _no_walkshed_note(scope, str(options.get(OPTION_WALK, "straight")) == "network")
        )
    if options.get(OPTION_DECOMPOSE):
        records.update(_tod_decomposition(res, ledger, context, draws, options, scope, funnel))
        notes.append(
            "Why this TOD estimate is what it is (records decomp_*): "
            + decomposition_verdict(records, _major_stop_count(state.stops))
        )
    status = _tod_status(context, res, tracts, ledger)
    if status is not None:
        notes.append(_tod_status_note(status))
    # The transit rule's ids (land built from blocks) go on every record before the
    # draft note is written, so the note names every draft input the headline lists.
    rule_ids = _transit_rule_ids(state)
    ids = tuple(dict.fromkeys((*head.assumption_ids, *rule_ids)))
    draft = sorted(i for i in ids if i in ledger and ledger[i].status == "draft")
    if draft:
        notes.append(_draft_note(draft, ledger))
    out = ReformResult(
        reform="tod",
        title=scenario.title,
        level="tract",
        geoids=tuple(str(g) for g in res.geoids),
        county_of=tuple(str(c) for c in res.counties),
        added=_by_tract(res.stages[TOD_HEADLINE]),
        headline=head,
        steps=tuple(res.funnel()),
        records=records,
        assumption_ids=head.assumption_ids,
        notes=tuple(notes),
        detail=res,
        ledger=ledger,
        county_notes=county_notes,
        status=status,
        **_site_arrays(res, TOD_STOCK),
    )
    return _with_ids(out, rule_ids)


# Registered through ``package_scaled``: without per-draw package shares in the options
# (every run but a package with the run option ``fee_into_tod``) the adapter runs exactly
# as before; with them, the fee cut reaches the mid-rise pro forma's fee line.
register("tod", "Transit-oriented density", family="tod")(package_scaled("tod", tod_adapter))


def has_walksheds(state: Any) -> bool:
    """Whether a loaded state has the network walkshed table (``transit_walk_tract``).

    An empty table is read as none (``engine.context``), so this is ``False`` for it too.
    """
    return getattr(state, "transit_walk", None) is not None


def _no_walkshed_note(scope: Any, asked: bool) -> str:
    """The run note for a state with no walkshed table (starts with :data:`NO_WALKSHED_LEAD`).

    ``asked``: a network walk was asked for (a named variant) and falls back to straight-line.
    """
    if asked:
        return (
            f"{NO_WALKSHED_LEAD}, so the network walk asked for falls back to the straight-line "
            f"{distance_words(scope.distance)} from major stops in every county, at the "
            "distance asked for."
        )
    return (
        f"{NO_WALKSHED_LEAD}, so land near major stops is measured in a straight line "
        f"({distance_words(scope.distance, scope.walk)}), as the benchmark rule does, and the "
        "three alternatives that walk on the street network are not in this build."
    )


TOD_STATUS_COLUMNS = ("mode", "frequency", "major", "county", "ntd_id")
"""Stop-table columns the TOD status ladder needs (Testland's stop table has none of them)."""


def _tod_status(
    context: RunContext, res: Any, tracts: pd.DataFrame, ledger: Ledger
) -> dict[str, Any] | None:
    """The transit status ladder for this run (``features.transit_status``), JSON-ready.

    ``None`` when the stop table lacks the columns (Testland). Feasibility per
    county is the funnel's eligible and feasible acres at P50 (county sums per draw).
    """
    from visionhousing.data.sources.transit import load_feed_register
    from visionhousing.features import transit_status as ts

    stops = context.state.stops
    if stops is None or not set(TOD_STATUS_COLUMNS) <= set(stops.columns):
        return None
    walk = getattr(context.state, "transit_walk_county", None)
    peak = None
    if walk is not None and {"county", "frequent_bus_stops"} <= set(walk.columns):
        peak = {
            str(c).zfill(5): int(n)
            for c, n in zip(walk["county"], walk["frequent_bus_stops"].fillna(0), strict=True)
        }
    county = tracts["county"].astype(str).to_numpy()
    by = {}
    for stage in ("eligible", "feasible"):
        frame = pd.DataFrame(np.asarray(res.stages[stage], dtype=float).T, index=county)
        by[stage] = frame.groupby(level=0).sum().median(axis=1)
    feasible = {
        str(c): (float(by["eligible"].get(c, 0.0)), float(by["feasible"].get(c, 0.0)))
        for c in context.county_ids
    }
    table = ts.status_table(
        stops,
        context.state.state,
        list(context.county_ids),
        min_share=float(ledger[ts.MIN_SHARE_ID].central),
        register=load_feed_register(),
        peak_major=peak,
        feasible=feasible,
    )
    out = table.to_dict()
    out["ledger_ids"] = [ts.MIN_SHARE_ID]
    out["source_ids"] = ["ntm_stops", "gtfs_agency_feeds", "mdb_catalog", "transitland_atlas"]
    return out


def _tod_status_note(status: Mapping[str, Any]) -> str:
    """One sentence: the state's ladder, its completeness and whether the statewide range shows."""
    st = status["state"]
    ladder = "; ".join(f"{k.replace('_', ' ')} {st[k].replace('_', ' ')}" for k in status["stages"])
    text = f"Transit status (state): {ladder}. Footprint: {st['completeness']}."
    if not status["statewide"]["shown"]:
        text += (
            f" Fewer than {status['statewide']['min_measured_share']:.0%} of the bus stops "
            "have measured service (tod.status_min_measured_bus_share), so the unmeasured part "
            "has no defensible bound: "
            "the statewide range and percent change are not shown; the number is the measured "
            "contribution only. A feed that is only discovered adds no homes."
        )
    return text


def _major_stop_count(stops: pd.DataFrame | None) -> int | None:
    """Major stops in the pack's stop table (``major`` == 1), or ``None`` when not known."""
    if stops is None or "major" not in stops:
        return None
    return int((pd.to_numeric(stops["major"], errors="coerce") == 1).sum())


def _no_major_stops_note(stops: pd.DataFrame | None) -> str:
    """A note naming why a state has no major stop, or "" when it has some (or it is not known).

    The cause is read from the stop table: rail stations, and bus stops whose
    frequency is unknown because no schedule feed covers them.
    """
    if _major_stop_count(stops) != 0 or stops is None:
        return ""
    mode = stops["mode"].astype(str).str.lower() if "mode" in stops else pd.Series(dtype=str)
    freq = (
        stops["frequency"].astype(str).str.lower() if "frequency" in stops else pd.Series(dtype=str)
    )
    rail = int(mode.isin(["rail", "subway", "light_rail", "commuter_rail", "tram"]).sum())
    unknown = int((freq == "unknown").sum())
    cause = (
        f"{unknown:,} of its {len(stops):,} stops have an unknown frequency because no schedule "
        "feed covers them, so none can be counted as frequent"
        if unknown
        else f"none of its {len(stops):,} stops meets the frequent-service rule"
    )
    return (
        f"No major transit stop in this state's stop table ({rail:,} rail stations; {cause}). "
        "Transit-oriented density therefore has no eligible land: a gap in the transit data "
        "or service, not a measured zero of land near stops."
    )


def _zoned_county_notes(
    county_notes: Mapping[str, tuple[str, tuple[str, ...]]], res: Any, tracts: pd.DataFrame
) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Add each county's acres already zoned for multi-family by right (P50) to its note."""
    out = dict(county_notes)
    if res.zoned is None:
        return out
    by = pd.DataFrame(res.zoned.T, index=tracts["county"].astype(str).to_numpy())
    acres = by.groupby(level=0).sum().median(axis=1)
    for c, a in acres.items():
        if a <= 0:
            continue
        text, srcs = out.get(c, ("", ()))
        line = (
            f"{a:,.0f} acres of Section 3A districts inside station areas (P50) are already "
            "zoned for multi-family by right and are taken out of the land that could become "
            "a mid-rise site"
        )
        out[c] = (
            f"{text}; {line}" if text else line,
            tuple(sorted({*srcs, "massgis_mbta3a_atlas"})),
        )
    return out


def _existing_county_notes(
    county_notes: Mapping[str, tuple[str, tuple[str, ...]]],
    res: Any,
    tracts: pd.DataFrame,
    what: str = "existing by-right modeled capacity",
) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Add each county's existing by-right capacity in the distance and its added capacity (P50).

    ``what`` names that capacity (:func:`scenarios.tod.by_right_words`).
    """
    out = dict(county_notes)
    ex, add = res.existing, res.capacity_by_right
    if ex is None or add is None:
        return out
    county = tracts["county"].astype(str).to_numpy()
    units = pd.Series(ex.units, index=county).groupby(level=0).sum()
    extra = pd.DataFrame(np.asarray(add, dtype=float).T, index=county).groupby(level=0).sum()
    extra = extra.median(axis=1)
    for c, u in units.items():
        if u <= 0:
            continue
        text, srcs = out.get(c, ("", ()))
        line = (
            f"{u:,.0f} homes of {what} lie in the distance; on "
            f"the feasible part the prototype adds {float(extra.get(c, 0.0)):,.0f} homes of "
            "capacity above them (P50, before take-up and absorption)"
        )
        out[c] = (f"{text}; {line}" if text else line, tuple(sorted({*srcs, *EXISTING_SOURCES})))
    return out


def _walk_county_notes(
    state: Any, tracts: pd.DataFrame, scope: Any
) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Per county: how its eligible land near stops was measured (network, fallback share)."""
    counties = sorted(set(tracts["county"].astype(str)))
    if scope.walk != "network":
        text = (
            "TOD eligible land: straight-line distance from major stops "
            f"({distance_words(scope.distance, scope.walk)})"
        )
        if getattr(state, "transit_walk", None) is None:
            text += "; no network walkshed table in this state's pack"
        return {c: (text, ("ntm_stops", "tiger_2020_tabblock")) for c in counties}
    land = tracts[f"transit_land_m2_{scope.suffix}"].to_numpy(dtype=float)
    fall_col = f"transit_fallback_m2_{scope.suffix}"
    fall = tracts[fall_col].to_numpy(dtype=float) if fall_col in tracts else np.zeros(len(tracts))
    by = pd.DataFrame({"c": tracts["county"].astype(str), "land": land, "fall": fall})
    sums = by.groupby("c")[["land", "fall"]].sum()
    out = {}
    for c in counties:
        tot = float(sums.loc[c, "land"]) if c in sums.index else 0.0
        fb = float(sums.loc[c, "fall"]) if c in sums.index else 0.0
        share = fb / tot if tot > 0 else 0.0
        text = (
            f"TOD eligible land: {distance_words(scope.distance, scope.walk)} on the street "
            f"network; {share:.0%} of it ({fb / 4046.8564224:,.0f} of {tot / 4046.8564224:,.0f} "
            "acres) is straight-line fallback where the mapped network was missing or fragmentary"
        )
        out[c] = (text, tuple(scope.network_sources))
    return out


def _tod_decomposition(
    res: Any,
    ledger: Ledger,
    context: RunContext,
    draws: Draws,
    options: Mapping[str, Any],
    scope: Any,
    funnel: Any,
) -> dict[str, Any]:
    """Run the low-rise prototype and the wider coverage on the same draws, and compare.

    The low-rise ledger is built in the documented order (base, scenario, the
    low-rise variant's swaps, then the user's overrides and any option ledger
    changes), so a user's change to one of the variant's target entries still
    wins. The variant and the wider distance come from ``assumptions/variants.yaml``
    (``decomposition.tod``).
    """
    from visionhousing.engine.variants import tod_decomposition

    settings = tod_decomposition()
    low_opts = {**dict(options), OPTION_VARIANT: settings["lowrise_variant"]}
    low = reform_ledger(context, draws, "tod", low_opts, family="tod")
    wide = replace(scope, distance=settings["wider_distance"])
    results = {
        "benchmark": res,
        "lowrise": funnel(low, scope),
        "wider": funnel(ledger, wide),
        "lowrise_wider": funnel(low, wide),
    }
    return zero_decomposition(results)


# The extra scenarios register themselves on import (they reuse the helpers above).
from visionhousing.engine import extra_adapters as _extra_adapters  # noqa: E402,F401
