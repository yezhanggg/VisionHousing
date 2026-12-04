"""Permit records by office: missing is not zero, and every unit lands in a county.

Plain-language summary
----------------------
The Census Building Permits Survey publishes, each year, one row per permit
office (a town, a borough, a county office that issues permits for several
towns, or an "unincorporated area" office). Each row says how many homes were
authorized and for how many months the office really reported; for the other
months the Census Bureau fills in an estimate (imputation). An office with no
row that year is *missing*, which is not the same as a reported zero.

This module:

1. reads one yearly office file into a tidy table (:func:`parse_place_annual`);
2. labels every office-year as reported, reported zero, partly imputed,
   imputed or missing (:func:`value_state`, :func:`office_year_panel`);
3. matches offices to the towns of a town list by county and town code and
   writes one row for every town with no office record, every office outside
   the town list and every office or town that is shared (:func:`join_audit`);
4. checks, county by county and year by year, that matched office units plus
   the unmatched remainder equal the county total the survey publishes
   (:func:`county_reconcile`). Unmatched units stay in a county remainder;
   none is dropped or spread to towns by guess.

Pure functions on tables; nothing here reads a file by itself.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import pandas as pd

__all__ = [
    "VALUE_STATES",
    "county_reconcile",
    "join_audit",
    "office_kind",
    "office_year_panel",
    "parse_place_annual",
    "value_state",
]

VALUE_STATES = ("reported", "reported_zero", "partly_imputed", "imputed", "missing")
"""Labels for one office-year: a real report, a real zero, a part-year or whole-year
Census estimate, or no record at all."""

# Column positions of the yearly office ("place") file, counted from 0.
_UNIT_COLS = (18, 21, 24, 27)  # units: 1-unit, 2-units, 3-4 units, 5+ units
_REPORTED_UNIT_COLS = (30, 33, 36, 39)  # the same, reported part only
COUNTY_OFFICE_PLACE = "00000"
UNINCORPORATED_PLACE = "99990"
NO_TOWN_CODE = "00000"


def parse_place_annual(text: str, state_fips: str) -> pd.DataFrame:
    """Read one yearly office file and keep one state's rows.

    Returns columns ``year, office_id, county, place, town, months_reported,
    name, units, units_reported`` with ``county`` as the five-digit code and
    ``town`` the five-digit county-subdivision (minor civil division) code.
    The first two lines are the header and the third a blank line.
    """
    rows = []
    for line in text.splitlines()[3:]:
        cells = line.split(",")
        if len(cells) < 40 or cells[1].strip() != state_fips:
            continue
        rows.append(
            {
                "year": int(cells[0].strip()[:4]),
                "office_id": cells[2].strip(),
                "county": state_fips + cells[3].strip().zfill(3),
                "place": cells[5].strip(),
                "town": cells[6].strip(),
                "months_reported": int(cells[15].strip() or 0),
                "name": cells[16].strip(),
                "units": sum(int(cells[i].strip() or 0) for i in _UNIT_COLS),
                "units_reported": sum(int(cells[i].strip() or 0) for i in _REPORTED_UNIT_COLS),
            }
        )
    cols = [
        "year",
        "office_id",
        "county",
        "place",
        "town",
        "months_reported",
        "name",
        "units",
        "units_reported",
    ]
    return pd.DataFrame(rows, columns=cols)


def value_state(present: bool, months_reported: int | None, units: int | None) -> str:
    """Label one office-year (see :data:`VALUE_STATES`).

    ``present`` is False when the office has no row that year: that is
    ``missing``, whatever a later sum would treat it as.
    """
    if not present or units is None or pd.isna(units):
        return "missing"
    months = int(months_reported or 0)
    if months >= 12:
        return "reported_zero" if int(units) == 0 else "reported"
    return "imputed" if months == 0 else "partly_imputed"


def office_year_panel(records: pd.DataFrame, years: Iterable[int]) -> pd.DataFrame:
    """One row per office and year, with ``units`` left empty (NA) where the record is missing."""
    years = list(years)
    offices = records[["office_id", "county", "place", "town", "name"]].drop_duplicates("office_id")
    grid = offices.merge(pd.DataFrame({"year": years}), how="cross")
    got = records[["office_id", "year", "months_reported", "units"]]
    panel = grid.merge(got, on=["office_id", "year"], how="left", indicator=True)
    panel["units"] = panel["units"].astype("Int64")
    panel["value_state"] = [
        value_state(m == "both", mo, u)
        for m, mo, u in zip(panel["_merge"], panel["months_reported"], panel["units"], strict=True)
    ]
    return panel.drop(columns="_merge")


def office_kind(place: str, town: str) -> str:
    """What kind of office a record is, from its place and town codes."""
    if town != NO_TOWN_CODE:
        return "town_office"
    if place == UNINCORPORATED_PLACE:
        return "unincorporated_area_office"
    if place == COUNTY_OFFICE_PLACE:
        return "county_issuing_office"
    return "office_without_town_code"


def _norm(name: str) -> str:
    return " ".join(str(name).lower().replace(".", "").split())


def join_audit(
    records: pd.DataFrame,
    towns: pd.DataFrame,
    names: Mapping[tuple[str, str], str] | None = None,
) -> pd.DataFrame:
    """One row for every unmatched, shared or unresolved office or town.

    Args:
        records: Office-years from :func:`parse_place_annual` (any span of years).
        towns: The town list, columns ``county, town`` (five-digit codes).
        names: Optional ``(county, town) -> name`` used only to suggest a match for
            an office whose code is not in the list; a suggestion is never applied.

    Row kinds (``issue``):

    - ``town_without_record``: a listed town with no office record in any year;
      ``resolution`` says whether its county has a county or unincorporated-area
      office that may issue its permits (``possibly_county_office``) or not
      (``unresolved``).
    - ``office_outside_list``: an office whose county and town code is not in
      the list; ``resolution`` is the office kind, or ``name_matches_listed_town``
      when its name matches a listed town in the same county.
    - ``shared_office``: one office id that appears under more than one town code.
    - ``shared_town``: one listed town served by more than one office id.
    """
    names = names or {}
    rec = records.copy()
    rec["kind"] = [office_kind(p, t) for p, t in zip(rec["place"], rec["town"], strict=True)]
    listed = set(zip(towns["county"], towns["town"], strict=True))
    rec["listed"] = [k in listed for k in zip(rec["county"], rec["town"], strict=True)]
    years = sorted(rec["year"].unique().tolist())
    span = f"{years[0]}-{years[-1]}" if years else ""
    by_name = {(c, _norm(n)): t for (c, t), n in names.items()}
    out: list[dict] = []

    seen = set(zip(rec["county"], rec["town"], strict=True))
    county_offices = set(
        rec.loc[rec["kind"].isin(["county_issuing_office", "unincorporated_area_office"]), "county"]
    )
    for county, town in sorted(listed - seen):
        out.append(
            {
                "issue": "town_without_record",
                "county": county,
                "town": town,
                "office_id": "",
                "name": names.get((county, town), ""),
                "years": span,
                "units": 0,
                "resolution": "possibly_county_office"
                if county in county_offices
                else "unresolved",
                "suggested_town": "",
            }
        )

    outside = rec[~rec["listed"]]
    for office_id, grp in outside.groupby("office_id", sort=True):
        first = grp.iloc[0]
        suggestion = by_name.get((first["county"], _norm(first["name"])), "")
        out.append(
            {
                "issue": "office_outside_list",
                "county": first["county"],
                "town": first["town"],
                "office_id": office_id,
                "name": first["name"],
                "years": ",".join(str(y) for y in sorted(grp["year"].unique())),
                "units": int(grp["units"].sum()),
                "resolution": "name_matches_listed_town" if suggestion else first["kind"],
                "suggested_town": suggestion,
            }
        )

    towns_per_office = rec[rec["kind"] == "town_office"].groupby("office_id")["town"].nunique()
    for office_id in sorted(towns_per_office[towns_per_office > 1].index):
        grp = rec[rec["office_id"] == office_id]
        out.append(
            {
                "issue": "shared_office",
                "county": ",".join(sorted(grp["county"].unique())),
                "town": ",".join(sorted(grp["town"].unique())),
                "office_id": office_id,
                "name": grp.iloc[-1]["name"],
                "years": ",".join(str(y) for y in sorted(grp["year"].unique())),
                "units": int(grp["units"].sum()),
                "resolution": "town_code_changed_or_shared",
                "suggested_town": "",
            }
        )
    listed_rec = rec[rec["listed"]]
    offices_per_town = listed_rec.groupby(["county", "town"])["office_id"].nunique()
    for county, town in sorted(offices_per_town[offices_per_town > 1].index):
        grp = listed_rec[(listed_rec["county"] == county) & (listed_rec["town"] == town)]
        out.append(
            {
                "issue": "shared_town",
                "county": county,
                "town": town,
                "office_id": ",".join(sorted(grp["office_id"].unique())),
                "name": names.get((county, town), grp.iloc[-1]["name"]),
                "years": ",".join(str(y) for y in sorted(grp["year"].unique())),
                "units": int(grp["units"].sum()),
                "resolution": "several_offices_one_town",
                "suggested_town": "",
            }
        )
    cols = [
        "issue",
        "county",
        "town",
        "office_id",
        "name",
        "years",
        "units",
        "resolution",
        "suggested_town",
    ]
    return pd.DataFrame(out, columns=cols)


def county_reconcile(
    records: pd.DataFrame, towns: pd.DataFrame, control: pd.DataFrame
) -> pd.DataFrame:
    """Matched town units + county remainder against the published county total.

    Args:
        records: Office-years from :func:`parse_place_annual`.
        towns: Town list, columns ``county, town``.
        control: Published county totals, columns ``county, year, units``.

    Returns one row per county and year: ``control``, ``matched`` (units of
    offices that match a listed town), ``remainder`` (all other office units,
    kept at the county), ``gap = control - matched - remainder`` and ``ok``
    (gap is zero). A county-year in the control with no office record keeps
    its whole control as an unexplained ``gap``.
    """
    listed = set(zip(towns["county"], towns["town"], strict=True))
    rec = records.assign(
        listed=[k in listed for k in zip(records["county"], records["town"], strict=True)]
    )
    matched = rec[rec["listed"]].groupby(["county", "year"])["units"].sum().rename("matched")
    remainder = rec[~rec["listed"]].groupby(["county", "year"])["units"].sum().rename("remainder")
    ctl = control.groupby(["county", "year"])["units"].sum().rename("control")
    table = pd.concat([ctl, matched, remainder], axis=1).fillna(0).astype(int).reset_index()
    table["gap"] = table["control"] - table["matched"] - table["remainder"]
    table["ok"] = table["gap"] == 0
    return table
