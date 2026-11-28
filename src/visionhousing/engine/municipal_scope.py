"""Verified municipal ADU readings applied tract by tract, with no county bar (a named variant).

Plain-language summary
----------------------
The benchmark ADU reform takes one statewide range for the share of lots where
an ADU is already legal (``adu.already_legal_share``). Read local law enters it
only in a county whose verified rows cover at least half of its residents
(the 50% bar in ``assumptions/law/hooks.yaml``). In Pennsylvania no county
clears that bar for ADUs today, so Pittsburgh's verified by-right rule and the
other verified readings change nothing in the benchmark.

The named variant ``adu_readings_by_municipality`` (``assumptions/variants.yaml``)
drops the bar. Each verified municipal reading that is in force on the run's
as-of date, and was checked by then (``as_of`` and ``as_of_tests`` in
``assumptions/outcome.yaml``; :func:`visionhousing.law.inforce.read_flags`), and
that answers the ADU question is sorted into the same five legal-status
categories the county hook uses (the rules of
:func:`visionhousing.law.coverage.adu_category`).
It is then placed on the tracts the municipality covers, by its share of each
tract's 2020 housing units (pack table ``tract_municipalities``, Census 2020
block assignment file). In a tract, per draw::

    legal = sum over read municipalities m of w_m x legal_m + (1 - sum of w_m) x s

where ``w_m`` is municipality ``m``'s share of the tract's 2020 housing units,
``s`` is the statewide draw of ``adu.already_legal_share`` and ``legal_m`` is 1
for "already permitted", ``1 - c`` for "by right with conditions" (``c`` =
``adu.conditions_exposure_share``), 0 for "discretionary" and "prohibited".
Every municipality not read (a draft row, a row not yet in force or not yet
checked on the as-of date, or a row with no ADU answer) keeps the statewide
range, the benchmark's own range. These are the same weights as the county
hook's category formula in :func:`visionhousing.scenarios.adu.adu_funnel`; the
variant only applies them municipality by municipality instead of county by
county, so it replaces the county rule everywhere instead of stacking on it.

A pack without a ``muni_zoning_rules`` table (Vermont, Massachusetts,
Wyoming) uses the structured town ADU answers kept in
``assumptions/law/local_readings.yaml`` instead
(:func:`visionhousing.law.local_readings.adu_rules_table`, rows in the same
shape, cited to the ``vt_wy_local_bylaws`` registry entry). Vermont has eight
such towns; Massachusetts and Wyoming have none yet.

With no reading counted (no rules, or nothing read on the as-of date) the rule
hands back the benchmark's own share, so the variant equals the benchmark draw
for draw.

The module reads the pack tables and the law layer; scenario modules never
import the law layer, they receive the rule from the engine adapter.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from visionhousing.engine import records as rec
from visionhousing.engine.place_scope import read_tract_municipalities
from visionhousing.engine.records import Record
from visionhousing.scenarios.adu import CATEGORY_KEYS, CONDITIONS_PARAM, LEGAL_PARAM

__all__ = [
    "CATEGORY_LEGAL",
    "OPTION",
    "RULES_TABLE",
    "MunicipalRule",
    "municipal_categories",
    "municipal_rule",
    "read_rules",
    "tract_weights",
]

OPTION = "municipal_readings"
"""ADU option ``legal`` value that asks for this rule (variant ``adu_readings_by_municipality``)."""
RULES_TABLE = "muni_zoning_rules"
"""Pack table of municipal zoning readings (built from ``assumptions/law/municipal_rules.yaml``)."""
_RULES_KEY = ("pack_table", RULES_TABLE)
LOCAL_SOURCE_ID = "vt_wy_local_bylaws"
"""Registry id cited by readings taken from ``assumptions/law/local_readings.yaml``."""
CATEGORY_LEGAL = {
    "already_permitted": "one",
    "by_right_conditions": "one_minus_conditions",
    "discretionary": "zero",
    "prohibited": "zero",
    "unknown": "statewide",
}
"""Category to its already-legal reading (the county hook's formula in ``adu_funnel``)."""
READ_CATEGORIES = tuple(k for k in CATEGORY_KEYS if k != "unknown")


def read_rules(state: Any) -> pd.DataFrame | None:
    """The pack's ``muni_zoning_rules`` table for a state context, or ``None``.

    Read once and kept in ``state.derived``; a table placed there under
    ``("pack_table", "muni_zoning_rules")`` (tests) is returned as is. A pack
    without the table falls back to the state's structured town ADU answers in
    ``assumptions/law/local_readings.yaml`` (``None`` when there are none).
    """
    from visionhousing.scenarios.extra_common import _dictionary_sources, _folder

    store = state.derived
    if _RULES_KEY in store:
        return store[_RULES_KEY]
    table = None
    folder: Path | None = _folder(state)
    if folder is not None:
        for cand in (folder / f"{RULES_TABLE}.csv.gz", folder / f"{RULES_TABLE}.csv"):
            if cand.is_file():
                table = pd.read_csv(cand, dtype=str)
                table.attrs["source_ids"] = _dictionary_sources(folder, RULES_TABLE)
                break
    if table is None:
        from visionhousing.law.local_readings import adu_rules_table

        local = adu_rules_table(str(getattr(state, "state", "") or ""))
        if not local.empty:
            table = local
            table.attrs["law_source_id"] = LOCAL_SOURCE_ID
    store[_RULES_KEY] = table
    return table


def municipal_categories(
    rules: pd.DataFrame | None,
    *,
    as_of: date | str | None = None,
    hooks: Mapping[str, Any] | None = None,
    tests: str | None = None,
) -> pd.DataFrame:
    """Each municipality whose reading counts on ``as_of``, with its ADU category.

    Only rows that are verified, in force and (under ``known_and_in_force``)
    checked by the as-of date and that answer the ADU question are returned
    (:func:`visionhousing.law.inforce.read_flags`); drafts and later readings
    are left out, so they stay "unknown" and take the statewide range.

    Returns:
        ``geoid`` (10-digit county subdivision), ``name``, ``county`` and
        ``category`` (one of the four read categories).
    """
    # The row test is read_flags (with this call's as-of and tests); the category
    # is the coverage table's own, so the two always agree.
    from visionhousing.law.coverage import _category, _mapping, _restrictions, _unlisted
    from visionhousing.law.hooks import load_hooks
    from visionhousing.law.inforce import read_flags, resolve_as_of

    cols = ["geoid", "name", "county", "category"]
    if rules is None or rules.empty:
        return pd.DataFrame(columns=cols)
    hooks = dict(hooks) if hooks is not None else load_hooks()
    when = resolve_as_of(as_of)
    r = rules.reset_index(drop=True)
    _read, adu_read = read_flags(r, when, hooks, tests)
    rows = []
    for i in np.flatnonzero(adu_read.to_numpy()):
        row = r.iloc[int(i)]
        cat = _category(row, _mapping(hooks), _restrictions(hooks), _unlisted(hooks))
        if cat == "unknown":
            continue
        g = str(row["geoid"]).zfill(10)
        rows.append({"geoid": g, "name": str(row.get("name") or g), "county": g[:5],
                     "category": cat})  # fmt: skip
    out = pd.DataFrame(rows, columns=cols)
    return out.drop_duplicates("geoid", keep="last").reset_index(drop=True)


def tract_weights(tract_munis: pd.DataFrame | None, geoids: Any) -> pd.DataFrame:
    """Each tract's split among municipalities by 2020 housing units.

    Args:
        tract_munis: The pack's ``tract_municipalities`` (``tract``, ``county``,
            ``cousub``, ``housing_units_2020``).
        geoids: The run's tract ids.

    Returns:
        ``tract``, ``geoid`` (10-digit municipality) and ``weight``; the
        weights of a tract with housing units sum to 1. A tract with no 2020
        housing units, or missing from the table, has no rows (it keeps the
        statewide range).
    """
    cols = ["tract", "geoid", "weight"]
    if tract_munis is None or tract_munis.empty:
        return pd.DataFrame(columns=cols)
    t = tract_munis.copy()
    t["tract"] = t["tract"].astype(str)
    t = t[t["tract"].isin({str(g) for g in geoids})]
    t["geoid"] = t["county"].astype(str).str.zfill(5) + t["cousub"].astype(str).str.zfill(5)
    t["units"] = pd.to_numeric(t["housing_units_2020"], errors="coerce").fillna(0.0).clip(lower=0)
    t = t.groupby(["tract", "geoid"], as_index=False)["units"].sum()
    total = t.groupby("tract")["units"].transform("sum")
    t = t[total > 0].copy()
    t["weight"] = t["units"] / total[total > 0]
    return t[cols].reset_index(drop=True)


@dataclass(frozen=True)
class MunicipalRule:
    """The variant's already-legal rule (``legal_rule`` of :func:`scenarios.adu.adu_funnel`).

    ``blends_base`` tells the funnel to pass the benchmark's own share as
    ``base``; :meth:`share` returns it unchanged when no reading counts.

    Attributes:
        shares: Read category to ``(tracts,)`` share of the tract's 2020
            housing units in municipalities of that category.
        read: ``(tracts,)`` sum of the shares (the tract's read part).
        munis: :func:`municipal_categories` of the run.
        as_of: The date the readings were tested on.
    """

    ids: tuple[str, ...]
    shares: dict[str, np.ndarray]
    read: np.ndarray
    munis: pd.DataFrame
    as_of: date
    source_ids: tuple[str, ...]
    notes: tuple[str, ...] = ()
    statewide_id: str = LEGAL_PARAM
    conditions_id: str = CONDITIONS_PARAM
    blends_base: bool = True
    record_key: str = "already_legal_share_municipal_readings"
    record_name: str = (
        "share of reached lots where the benchmark ADU is already legal (verified municipal "
        "readings on their tracts, the statewide range elsewhere)"
    )
    record_expression: str = (
        "sum over tracts of lots x [sum over read municipalities of w_m x legal_m + (1 - sum of "
        "w_m) x statewide share] / sum of lots, in each draw (w_m: the municipality's share of "
        "the tract's 2020 housing units)"
    )

    @property
    def replaces_county_rule(self) -> bool:
        """True when a reading counts: the engine then drops the county bar's rule."""
        return bool(self.read.any())

    def _legal(self, word: str, col: Mapping[str, np.ndarray]) -> np.ndarray | float:
        if word == "one":
            return 1.0
        if word == "zero":
            return 0.0
        if word == "one_minus_conditions":
            return 1.0 - col[self.conditions_id]
        return col[self.statewide_id]

    def read_part(self, col: Mapping[str, np.ndarray]) -> np.ndarray:
        """``sum over read municipalities of w_m x legal_m``, draws x tracts."""
        n = col[self.statewide_id].shape[0]
        out = np.zeros((n, len(self.read)))
        for k in READ_CATEGORIES:
            z = self.shares[k]
            if z.any():
                out = out + z[None, :] * self._legal(CATEGORY_LEGAL[k], col)
        return out

    def share(self, col: Mapping[str, np.ndarray], base: np.ndarray | None = None) -> np.ndarray:
        """Already-legal share, draws x tracts.

        With no reading counted, the benchmark's own share (``base``, else the
        statewide draw). Otherwise read part + unread part x statewide draw,
        in every tract (the county rule is replaced, not stacked on).
        """
        s = col[self.statewide_id]
        n = s.shape[0]
        m = len(self.read)
        if not self.read.any():
            return np.array(np.broadcast_to(s if base is None else base, (n, m)), dtype=float)
        unread = (1.0 - self.read)[None, :]
        return np.clip(unread * s + self.read_part(col), 0.0, 1.0)

    def records(
        self, lots: np.ndarray, legal: np.ndarray, col: Mapping[str, np.ndarray]
    ) -> dict[str, Record]:
        """Records on the read part: reached lots there and their already-legal share.

        ``lots`` are the reached lots before the legal share (draws x tracts);
        ``legal`` is the funnel's share (unused, kept so every rule's hook has
        the same arguments).
        """
        if not self.read.any():
            return {}
        tot = (lots * self.read[None, :]).sum(axis=1)
        part = (lots * self.read_part(col)).sum(axis=1)
        share = np.where(tot > 0, part / np.where(tot > 0, tot, 1.0), 0.0)
        all_lots = lots.sum(axis=1)
        read_share = np.where(all_lots > 0, tot / np.where(all_lots > 0, all_lots, 1.0), 0.0)
        ids = list(self.ids)
        sources = list(self.source_ids)
        return {
            "municipal_readings_read_lots": rec.from_draws(
                f"reached lots in municipalities with a verified ADU reading in force on "
                f"{self.as_of.isoformat()}",
                tot, "lots",
                expression="sum over tracts of reached lots x sum of w_m over read "
                "municipalities (w_m: share of the tract's 2020 housing units)",
                assumption_ids=ids, source_ids=sources,
            ),
            "municipal_readings_read_lot_share": rec.from_draws(
                "share of reached lots in municipalities with a verified ADU reading",
                read_share, "share",
                expression="municipal_readings_read_lots / all reached lots, in each draw",
                assumption_ids=ids, source_ids=sources,
            ),
            "municipal_readings_read_legal_share": rec.from_draws(
                "share of the read municipalities' reached lots where the benchmark ADU is "
                "already legal",
                share, "share",
                expression="sum over tracts of reached lots x sum over read municipalities of "
                "w_m x legal_m / municipal_readings_read_lots, in each draw (legal_m: 1 already "
                f"permitted, 1 - {self.conditions_id} by right with conditions, 0 discretionary "
                "or prohibited)",
                assumption_ids=ids, source_ids=sources,
            ),
        }  # fmt: skip


def municipal_rule(
    state: Any,
    *,
    as_of: date | str | None = None,
    rules: pd.DataFrame | None = None,
    tract_munis: pd.DataFrame | None = None,
    hooks: Mapping[str, Any] | None = None,
    tests: str | None = None,
) -> MunicipalRule:
    """The :class:`MunicipalRule` of ADU option ``legal = municipal_readings``.

    Args:
        state: The ``StateContext`` (tracts; its pack folder for the tables).
        as_of: The date readings are tested on (default: the run's as-of date).
        rules: The rules table (default: :func:`read_rules` of the state).
        tract_munis: The tract split (default: the pack's ``tract_municipalities``).
        hooks: ``assumptions/law/hooks.yaml`` (read when not given).
        tests: ``as_of_tests`` (default: ``assumptions/outcome.yaml``).
    """
    from visionhousing.law.hooks import load_hooks
    from visionhousing.law.inforce import resolve_as_of

    hooks = dict(hooks) if hooks is not None else load_hooks()
    when = resolve_as_of(as_of)
    if rules is None:
        rules = read_rules(state)
    if tract_munis is None:
        tract_munis = read_tract_municipalities(state)
    tracts = state.tracts
    geoids = tracts["geoid"].astype(str).to_numpy()
    n = len(geoids)
    munis = municipal_categories(rules, as_of=when, hooks=hooks, tests=tests)
    shares = {k: np.zeros(n) for k in READ_CATEGORIES}
    law_source = rules.attrs.get("law_source_id") if rules is not None else None
    sources = [str(law_source or hooks.get("source_id") or "pa_municipal_ordinances")]
    if not munis.empty and tract_munis is not None and not tract_munis.empty:
        w = tract_weights(tract_munis, geoids).merge(munis[["geoid", "category"]], on="geoid")
        pos = pd.Series(np.arange(n), index=geoids)
        for k in READ_CATEGORIES:
            part = w[w["category"] == k].groupby("tract")["weight"].sum()
            if not part.empty:
                shares[k][pos.loc[part.index].to_numpy()] = part.to_numpy()
        sources += list(tract_munis.attrs.get("source_ids") or ("census_baf_2020_mcd",))
    read = np.clip(sum(shares.values()), 0.0, 1.0)
    if not read.any():
        why = (
            "this pack has no municipal rules table and assumptions/law/local_readings.yaml "
            "has no structured town ADU answer for this state"
            if rules is None or rules.empty
            else "this pack has no tract-to-municipality table"
            if tract_munis is None or tract_munis.empty
            else f"no verified ADU reading is in force and checked on {when.isoformat()}"
        )
        notes = (
            f"Variant applies verified municipal ADU readings tract by tract, but {why}: every "
            "tract keeps the benchmark's already-legal share.",
        )
    else:
        det = pd.to_numeric(tracts.get("units_1_detached"), errors="coerce")
        det = det.fillna(0.0).clip(lower=0).to_numpy() if det is not None else np.ones(n)
        lots = float(det.sum()) or 1.0
        mix = ", ".join(
            f"{k.replace('_', ' ')} {int((munis['category'] == k).sum())}" for k in READ_CATEGORIES
        )
        counties = sorted(munis["county"].unique())
        notes = (
            f"Verified municipal ADU readings in force and checked on {when.isoformat()} are "
            f"applied to their own tracts with no county bar: {len(munis)} municipalities in "
            f"{len(counties)} counties ({mix}), about {float((det * read).sum()) / lots:.1%} "
            "of the state's single-family detached homes by 2020 housing-unit share "
            "(tract_municipalities). Already permitted counts as legal, by right with "
            f"conditions as 1 - {CONDITIONS_PARAM}, discretionary and prohibited as not legal; "
            f"every municipality not read keeps the statewide range ({LEGAL_PARAM}).",
        )
    return MunicipalRule(
        ids=(LEGAL_PARAM, CONDITIONS_PARAM),
        shares=shares,
        read=read,
        munis=munis,
        as_of=when,
        source_ids=tuple(dict.fromkeys(sources)),
        notes=notes,
    )
