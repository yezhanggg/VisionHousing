"""Permit-office checks on made-up offices: missing is not zero; units add back to the county."""

import pandas as pd

from visionhousing.context.robust_forecast import permits as pm

HEADER = "Survey,State,...\nDate,Code,...\n \n"


def _line(year, office, county, place, town, months, name, units1, rep1):
    cells = [str(year), "42", office, county, "", place, town] + [""] * 8 + [str(months), name]
    cells += ["0"] * 23
    cells[18], cells[30] = str(units1), str(rep1)
    return ",".join(cells)


def _records():
    lines = [
        _line(2020, "000100", "001", "00000", "11111", 12, "Alpha township", 5, 5),
        _line(2021, "000100", "001", "00000", "11111", 12, "Alpha township", 0, 0),
        _line(2020, "000200", "001", "00000", "22222", 0, "Beta borough", 3, 0),
        _line(2020, "000300", "001", "00000", "00000", 12, "Sample County", 7, 7),
        _line(2021, "000400", "003", "99990", "00000", 6, "Other Part Unincorporated Area", 4, 2),
        _line(2021, "000500", "003", "00000", "44445", 12, "Delta municipality", 2, 2),
        _line(2020, "000500", "003", "00000", "44444", 12, "Delta township", 1, 1),
    ]
    text = HEADER + "\n".join(lines)
    return pm.parse_place_annual(text, "42")


def test_parse_keeps_state_rows_and_codes():
    rec = _records()
    assert len(rec) == 7
    assert set(rec["county"]) == {"42001", "42003"}
    assert rec.loc[0, "units"] == 5 and rec.loc[2, "units_reported"] == 0


def test_missing_is_not_zero():
    assert pm.value_state(False, None, None) == "missing"
    assert pm.value_state(True, 12, 0) == "reported_zero"
    assert pm.value_state(True, 12, 4) == "reported"
    assert pm.value_state(True, 0, 3) == "imputed"
    assert pm.value_state(True, 6, 4) == "partly_imputed"
    panel = pm.office_year_panel(_records(), [2020, 2021])
    beta_2021 = panel[(panel.office_id == "000200") & (panel.year == 2021)].iloc[0]
    alpha_2021 = panel[(panel.office_id == "000100") & (panel.year == 2021)].iloc[0]
    assert beta_2021["value_state"] == "missing" and pd.isna(beta_2021["units"])
    assert alpha_2021["value_state"] == "reported_zero" and alpha_2021["units"] == 0


def test_join_audit_lists_every_unmatched_shared_and_outside_office():
    towns = pd.DataFrame(
        {
            "county": ["42001", "42001", "42001", "42003", "42003"],
            "town": ["11111", "22222", "33333", "44444", "55555"],
        }
    )
    names = {("42003", "44444"): "Delta township", ("42003", "55555"): "Echo borough"}
    audit = pm.join_audit(_records(), towns, names)
    unmatched = audit[audit.issue == "town_without_record"].set_index("town")["resolution"]
    assert unmatched.to_dict() == {
        "33333": "possibly_county_office",
        "55555": "possibly_county_office",
    }
    outside = audit[audit.issue == "office_outside_list"].set_index("office_id")
    assert outside.loc["000300", "resolution"] == "county_issuing_office"
    assert outside.loc["000400", "resolution"] == "unincorporated_area_office"
    assert outside.loc["000500", "units"] == 2  # only the 2021 row with the new code
    assert audit[audit.issue == "shared_office"]["office_id"].tolist() == ["000500"]


def test_county_remainder_reconciles_to_control():
    towns = pd.DataFrame(
        {"county": ["42001", "42001", "42003"], "town": ["11111", "22222", "44444"]}
    )
    control = pd.DataFrame(
        {
            "county": ["42001", "42001", "42003", "42003"],
            "year": [2020, 2021, 2020, 2021],
            "units": [15, 0, 1, 6],
        }
    )
    table = pm.county_reconcile(_records(), towns, control).set_index(["county", "year"])
    assert table["ok"].all()
    assert table.loc[("42001", 2020), "remainder"] == 7
    assert table.loc[("42003", 2021), "remainder"] == 6
    bad = control.assign(units=control["units"] + 1)
    assert not pm.county_reconcile(_records(), towns, bad)["ok"].any()
