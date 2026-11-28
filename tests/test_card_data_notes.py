"""Tests for the lever card's data notes (visionhousing.api.cards.data_notes).

The transit and parking cards say what share of bus stops had their schedules
counted and name the agencies whose feeds were not read or not found; the ADU
card says how often the one-bedroom rent is a county-ratio fill and that the
lot-fit table is an outside measurement with an unfinished accuracy check.
Every number is counted from the inputs given here, never typed.
"""

from __future__ import annotations

import pandas as pd
import yaml

from visionhousing.api.cards import (
    data_notes,
    fit_measurement_note,
    load_cards,
    rent_fill_note,
    transit_coverage_note,
)
from visionhousing.scenarios.adu import FIT_PATH, load_fit_table

REGISTER = {
    "feeds": [
        {"id": "a", "state": "XX", "agency": "Read Agency", "read": True,
         "legal": {"status": "usable"}},
        {"id": "b", "state": "XX", "agency": "Refusing Host", "read": False,
         "legal": {"status": "host_refused"}},
        {"id": "c", "state": "XX", "agency": "Dead Address", "read": False,
         "legal": {"status": "usable", "address_note": "404"}},
        {"id": "d", "state": "YY", "agency": "Other State", "read": False,
         "legal": {"status": "host_refused"}},
    ],
    "not_found": [
        {"state": "XX", "agency": "No Feed Town", "bus_stops": 12, "status": "not_published"},
        {"state": "YY", "agency": "Elsewhere", "bus_stops": 3, "status": "not_published"},
    ],
}  # fmt: skip


def _words(key: str) -> dict:
    return load_cards()["data_notes"][key]


def _pack(tmp_path, feeds: pd.DataFrame | None = None, tracts: pd.DataFrame | None = None):
    if feeds is not None:
        feeds.to_csv(tmp_path / "transit_feeds.csv.gz", index=False)
    if tracts is not None:
        tracts.to_csv(tmp_path / "tracts.csv.gz", index=False)
    return tmp_path


def test_transit_share_is_counted_over_bus_stops_and_names_the_gaps():
    feeds = pd.DataFrame({"bus_stops": [100, 50, 0], "bus_stops_counted": [90, None, 0]})
    note = transit_coverage_note(feeds, REGISTER, "xx", _words("transit_coverage"))
    assert (note["counted"], note["total"]) == (90, 150)
    assert note["share"] == 90 / 150
    assert "60.0% of bus stops" in note["text"] and "90 of 150" in note["text"]
    assert [n.split(" (")[0] for n in note["not_read"]] == ["Refusing Host", "Dead Address"]
    reasons = _words("transit_coverage")["reason_words"]
    assert reasons["host_refused"] in note["not_read"][0]
    assert reasons["address_failed"] in note["not_read"][1]
    assert note["not_found"] == [f"No Feed Town (12 bus stops; {reasons['not_published']})"]
    assert "Other State" not in note["text"] and "Elsewhere" not in note["text"]
    assert note["formula"].endswith("= 90 / 150 = 60.0%")


def test_transit_share_keeps_one_decimal_so_nearly_all_is_not_all():
    feeds = pd.DataFrame({"bus_stops": [1649], "bus_stops_counted": [1647]})
    note = transit_coverage_note(feeds, {}, "XX", _words("transit_coverage"))
    assert "99.9%" in note["text"]
    assert note["not_read"] == [] and note["not_found"] == []


def test_no_bus_stop_gives_no_transit_note():
    words = _words("transit_coverage")
    assert transit_coverage_note(None, REGISTER, "XX", words) is None
    zero = pd.DataFrame({"bus_stops": [0], "bus_stops_counted": [0]})
    assert transit_coverage_note(zero, REGISTER, "XX", words) is None


def test_rent_fill_share_is_the_county_ratio_tracts_over_all_tracts():
    m = pd.Series(["tract", "county_ratio", "county_ratio", "missing", "tract"])
    note = rent_fill_note(m, _words("rent_fill"))
    assert (note["filled"], note["missing"], note["total"]) == (2, 1, 5)
    assert "40.0% of tracts (2 of 5)" in note["text"]
    assert rent_fill_note(None, _words("rent_fill")) is None


def test_fit_label_reads_the_table_record_and_its_accuracy_check():
    fit = yaml.safe_load(FIT_PATH.read_text(encoding="utf-8"))
    prov = fit["provenance"]
    note = fit_measurement_note(fit, _words("fit_measurement"))
    check = prov["measurement"]["accuracy_check"]
    assert note["rebuilt_by_make_data"] is False
    assert "not rebuilt by `make data`" in note["text"]
    assert f"{sum(s['lots'] for s in prov['samples']):,} lots" in note["text"]
    assert f"{check['lots_drawn']} lots drawn, {check['lots_labelled']} labelled" in note["text"]
    assert check["lots_labelled"] < check["lots_drawn"]  # the check is still open
    done = {**fit, "provenance": {**prov, "measurement": {**prov["measurement"],
            "accuracy_check": {"lots_drawn": 10, "lots_labelled": 10}}}}  # fmt: skip
    assert "10 of 10 lots labelled" in fit_measurement_note(done, _words("fit_measurement"))["text"]
    other = {**fit, "provenance": {**prov, "measurement": {"kind": "scripted"}}}
    assert fit_measurement_note(other, _words("fit_measurement")) is None


def test_fit_label_leaves_the_cells_unchanged():
    table = load_fit_table()
    assert table.cells[("sf_detached", "urban")].central == 0.54
    assert table.source_ids == (
        "usda_naip_2022",
        "microsoft_building_footprints",
        "county_parcel_layers",
    )


def test_notes_by_reform_from_a_pack_folder(tmp_path):
    folder = _pack(
        tmp_path,
        feeds=pd.DataFrame({"bus_stops": [10], "bus_stops_counted": [5]}),
        tracts=pd.DataFrame(
            {"tract": ["1", "2"], "median_rent_b1_method": ["tract", "county_ratio"]}
        ),
    )
    tod = data_notes("tod", folder, state="XX", register=REGISTER)
    parking = data_notes("parking", folder, state="XX", register=REGISTER)
    adu = data_notes("adu", folder, state="XX", register=REGISTER)
    assert [n["id"] for n in tod] == [n["id"] for n in parking] == ["transit_coverage"]
    assert [n["id"] for n in adu] == ["rent_fill", "fit_measurement"]
    assert data_notes("fees", folder, state="XX", register=REGISTER) == []
    assert data_notes("missing_middle", folder, state="XX", register=REGISTER) == []
    # No pack: only the fit table's own label remains.
    assert [n["id"] for n in data_notes("adu", None, state="XX")] == ["fit_measurement"]
    assert data_notes("tod", None, state="XX", register=REGISTER) == []


def test_lever_reply_carries_the_notes(tmp_path):
    from tests.asgi_client import AsgiClient
    from visionhousing.api import create_app

    client = AsgiClient(create_app(packs_dir=tmp_path))
    adu = client.get("/api/v1/lever/TL?r=adu&draws=50")
    assert adu.status == 200, adu.text
    ids = [n["id"] for n in adu.json()["notes"]]
    assert "fit_measurement" in ids
    fees = client.get("/api/v1/lever/TL?r=fees&draws=50")
    assert fees.status == 200, fees.text
    assert fees.json()["notes"] == []
