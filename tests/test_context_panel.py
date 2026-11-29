"""The Place screen's state context panel: printed texts, groups and words come from the server.

Runs on the Testland context example (tests/fixtures/context/); no network, no real data.
"""

from __future__ import annotations

import csv
import io
import json

import pytest
import yaml

from tests.asgi_client import AsgiClient
from visionhousing.context import panel as pn
from visionhousing.context import store
from visionhousing.context.static import static_payload
from visionhousing.context.wording import banned_hits, scan_payload


@pytest.fixture(scope="module")
def reply():
    return store.payload("TL")


def test_format_rules():
    cfg = pn.load_panel()

    def fmt(ident, unit, value):
        return pn.format_number(value, pn.rule_for(ident, unit, cfg), unit)

    assert fmt("x", "share of income", 0.2345) == "23.4%"
    assert fmt("x", "dollars a month", 1234.4) == "$1,234 a month"
    assert fmt("x", "ratio (years of income)", 2.544) == "2.54 years of income"
    assert (
        fmt("mig_domestic_rate_5y", "people per 1,000 residents", 3.21) == "+3.2 per 1,000 people"
    )
    assert (
        fmt("mig_domestic_rate_5y", "people per 1,000 residents", -0.01) == "0.0 per 1,000 people"
    )
    assert fmt("mig_births_rate_5y", "births per 1,000 residents", 9.9) == "9.9 per 1,000 people"
    assert fmt("x", "jobs", 432094) == "432,094 jobs"
    assert fmt("emp_cbp_establishments_500plus_change", "establishments", -4) == "-4 establishments"
    assert (
        fmt("x", "change in share (0.01 = 1 percentage point)", -0.009) == "-0.9 percentage points"
    )
    assert fmt("scr_growth_rank", "rank (1 = highest)", 3) == "3"


def test_every_value_has_server_text_and_a_gap_is_never_zero(reply):
    words = pn.load_panel()
    for level, by in reply["values"].items():
        for ident, cols in by.items():
            assert len(cols["text"]) == len(cols["geoid"]) == len(cols["bin"])
            for i, state in enumerate(cols["value_state"]):
                if state not in ("observed", "true_zero", "imputed"):
                    assert cols["bin"][i] is None, (ident, i)
                    assert not any(ch.isdigit() for ch in cols["text"][i]), cols["text"][i]
                    assert cols["text"][i] != "0"
            if level == "state":
                assert all(b is None for b in cols["bin"])  # ranked among states, not within itself
    jobs = reply["values"]["county"]["tl_large_firm_jobs_created"]
    i = jobs["value_state"].index("suppressed")
    assert jobs["text"][i] == "withheld by the publisher"
    j = jobs["label"].index("floor")
    assert jobs["text"][j].startswith(words["labels"]["floor"]["prefix"])


def test_bins_follow_the_store_percentile(reply):
    edges = pn.load_panel()["bins"]
    cols = reply["values"]["county"]["tl_investment_loan_share"]
    for pct, b in zip(cols["pct_rank"], cols["bin"], strict=True):
        assert b == sum(1 for e in edges if pct >= e)


def test_state_row_carries_its_place_among_the_states(reply):
    cols = reply["values"]["state"]["tl_homes_per_100"]
    assert cols["us_rank"] == [1] and cols["us_of"] >= 1 and cols["us_bin"][0] is not None


def test_groups_cover_every_built_indicator_once(reply):
    block = reply["panel"]
    seen = [i for g in block["groups"] for i in g["indicators"] + g["more"]]
    assert len(seen) == len(set(seen))
    built = {d["id"] for d in reply["indicators"]}
    assert set(seen) == built
    ids = [g["id"] for g in block["groups"]]
    assert ids[:5] == ["migration", "employers", "housing_costs", "buyers", "growth"]
    growth = next(g for g in block["groups"] if g["id"] == "growth")
    assert growth["indicators"] == [] and growth["more"] == []  # shown as "not built", never hidden
    assert "sun" in ids  # Testland has a sun indicator


def test_missing_indicators_are_listed_in_their_group():
    cfg = pn.load_panel()
    defs = [
        {"id": "acs_gross_rent_yield", "group": "market", "unit": "share of home value per year"}
    ]
    missing = [{"id": "hmda_investment_purchase_share", "title": "T", "reason": "not fetched"}]
    block = pn.panel_block(defs, cfg, missing)
    buyers = next(g for g in block["groups"] if g["id"] == "buyers")
    assert buyers["missing"] == [
        {"id": "hmda_investment_purchase_share", "title": "T", "reason": "not fetched"}
    ]
    assert block["short_caveats"] == {"acs_gross_rent_yield": {"caveat": "not a cap rate"}}
    sun = next(g for g in block["groups"] if g["id"] == "sun")  # shown, so its gap is read
    assert sun["indicators"] == [] and sun["more"] == []
    view = pn.sun_view("TL", defs, panel=cfg)
    assert view["status"] == "not_built"
    assert view["message"] == cfg["sun_view"]["not_built"]


def test_value_is_rank_and_colour_from_composite():
    cfg = pn.load_panel()
    defs = [
        {"id": "scr_growth_rank", "group": "market", "unit": "rank (1 = highest)"},
        {
            "id": "scr_growth_composite",
            "group": "market",
            "unit": "percentile mean (0 lowest, 1 highest)",
        },
    ]
    reply = {
        "status": "ok",
        "state": "XX",
        "indicators": defs,
        "missing": [],
        "values": {
            "county": {
                "scr_growth_rank": {
                    "geoid": ["1", "2"], "value": [1.0, 2.0], "low": [1.0, 1.0], "high": [2.0, 2.0],
                    "value_state": ["observed", "observed"], "basis": ["modeled", "modeled"],
                    "rank": [2, 1], "pct_rank": [0.0, 1.0], "of": 2,
                },
                "scr_growth_composite": {
                    "geoid": ["1", "2"], "value": [0.9, 0.1],
                    "value_state": ["observed", "observed"], "rank": [1, 2],
                    "pct_rank": [1.0, 0.0], "of": 2,
                },
            }
        },
    }  # fmt: skip
    pn.decorate(reply, panel=cfg)
    rank = reply["values"]["county"]["scr_growth_rank"]
    assert rank["text"] == ["rank 1 of 2", "rank 2 of 2"]
    assert rank["bin"] == [4, 0]  # rank 1 = highest composite = highest fifth
    assert rank["range_text"][0].startswith("rank 1 to 2 of 2")
    assert reply["panel"]["value_is_rank"] == ["scr_growth_rank"]


def test_no_banned_words_in_settings_or_replies(reply):
    cfg = pn.load_panel()
    texts = []

    def walk(node, caveat=False):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, caveat or k in ("caveat", "short_caveats"))
        elif isinstance(node, list):
            for v in node:
                walk(v, caveat)
        elif isinstance(node, str):
            texts.append((node, caveat))

    walk(cfg)
    hits = [(t, banned_hits(t, caveat=c)) for t, c in texts if banned_hits(t, caveat=c)]
    assert hits == []
    assert scan_payload(reply) == []
    assert scan_payload(static_payload("TL")) == []


def test_panel_yaml_has_no_numbers_from_data():
    raw = yaml.safe_load(pn.PANEL_PATH.read_text(encoding="utf-8"))
    assert set(raw) >= {"groups", "formats", "bins", "bin_words", "rank_words", "words", "labels"}
    assert len(raw["bin_words"]) == len(raw["bins"]) + 1


def test_static_file_keeps_the_texts(reply):
    st = static_payload("TL")
    assert st["panel"]["groups"] and "tract" not in st["values"]
    a, b = st["values"]["county"]["tl_homes_per_100"], reply["values"]["county"]["tl_homes_per_100"]
    assert a["text"] == b["text"] and a["bin"] == b["bin"]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from visionhousing.api.app import create_app

    return AsgiClient(create_app(packs_dir=tmp_path_factory.mktemp("packs")))


def test_api_tract_reply_has_texts(client):
    body = client.get("/api/v1/states/TL/context?level=tract&county=99001").json()
    tract = body["values"]["tract"]["tl_investment_loan_share"]
    assert len(tract["text"]) == len(tract["geoid"])
    assert "withheld by the publisher" in tract["text"]


def test_api_county_screen_json_and_csv(client):
    r = client.get("/api/v1/states/TL/context/screen")
    assert r.status == 200
    body = r.json()
    assert body["status"] in ("ok", "not_built")
    r = client.get("/api/v1/states/TL/context/screen?format=xml")
    assert r.status == 400
    if body["status"] == "ok":
        r = client.get("/api/v1/states/TL/context/screen?format=csv")
        assert r.status == 200
        rows = list(csv.reader(io.StringIO(r.body.decode() if hasattr(r, "body") else r.text)))
        assert rows[0][:2] == ["geoid", "name"] and len(rows) == len(body["rows"]) + 1
    json.dumps(body)


# ---------------------------------------------------------------- sun and shade

SUN_DAYS = ["dec21", "mar20", "jun21", "sep22"]


def test_sun_view_lists_the_four_days_in_season_order(reply):
    sun = reply["sun"]
    assert sun["status"] == "ok"
    assert [d["day"] for d in sun["days"]] == SUN_DAYS
    assert [d["id"] for d in sun["days"]] == [f"tl_sun_yard_{d}" for d in SUN_DAYS]
    group = next(g for g in reply["panel"]["groups"] if g["id"] == "sun")
    assert group["indicators"] == [d["id"] for d in sun["days"]]
    assert "tl_sunny_yard_share" in group["more"]
    hours = {d["day"]: d["test"] for d in sun["days"]}
    assert hours["jun21"].startswith("6 hours") and hours["dec21"].startswith("2 hours")
    assert sun["yardstick"] and sun["limits"] and sun["basis"]
    assert sun["limits"][0].startswith("Trees")  # the largest limit first
    for d in sun["days"]:
        for level in ("state", "county"):
            cols = reply["values"][level][d["id"]]
            for i, state in enumerate(cols["value_state"]):
                if state == "observed":
                    assert cols["text"][i].endswith("%") and cols["range_text"][i]
                else:  # a gap prints its value state, never a zero
                    assert cols["text"][i] and "0" not in cols["text"][i]


def test_fixture_sun_days_keep_the_season_checks(reply):
    county = reply["values"]["county"]
    mar = county["tl_sun_yard_mar20"]
    for other in ("tl_sun_yard_dec21", "tl_sun_yard_sep22"):
        cols = county[other]
        for i, g in enumerate(cols["geoid"]):
            j = mar["geoid"].index(g)
            if cols["value"][i] is not None:
                assert cols["value"][i] <= mar["value"][j]
    # One county has no value on every day: the map and the panel show a gap there.
    assert any(v is None for v in mar["value"])


def test_sun_basis_prints_the_tile_count_from_the_sample_file(tmp_path, reply):
    cfg = pn.load_panel()
    (tmp_path / "TL").mkdir()
    (tmp_path / "TL" / "sun_yard.json").write_text(
        json.dumps({"sample": {"tiles": 1234}, "limits": ["First.", "Second."]})
    )
    view = pn.sun_view("TL", reply["indicators"], panel=cfg, root=tmp_path)
    assert "1,234 sampled tiles" in view["basis"] and view["tiles"] == 1234
    assert view["tiles_text"] == "1,234 sampled tiles" and view["map_note"]
    assert view["days"][0]["short"] == "December 21"
    assert view["limits"][0] == "First." and view["limits"][-1] == "Second."
    assert view["correction"] == "" and view["thin_rule"] == ""  # no such block in that file
    assert view["geometry"]["status"] == "not_built"  # no geometry file in that root
    assert view["geometry"]["message"] == cfg["sun_geometry_view"]["not_built"]


def _sun_file(tmp_path, *, borrowed: bool) -> None:
    (tmp_path / "TL").mkdir(exist_ok=True)
    per = {
        "rural-detached": {"planned": 60, "measured": 55, "failed_no_1m_ground": 5},
        "urban-attached": {"planned": 60, "measured": 58, "failed_no_1m_ground": 0,
                           "failed_fetch": 2},
    }  # fmt: skip
    data = {
        "sample": {"tiles": 113, "per_stratum": per},
        "limits": ["Trees first.", "Second."],
        "yard_estimate_correction": {"borrowed": borrowed, "words": "Borrowed correction: here."},
        "thin_rule": {"words": "A place with too few homes covered gets no value."},
    }
    (tmp_path / "TL" / "sun_yard.json").write_text(json.dumps(data))


def test_borrowed_yard_correction_reaches_the_sun_block_first(tmp_path, reply):
    cfg = pn.load_panel()
    _sun_file(tmp_path, borrowed=True)
    view = pn.sun_view("TL", reply["indicators"], panel=cfg, root=tmp_path)
    assert view["correction"] == "Borrowed correction: here."
    assert view["limits"][0] == view["correction"] and view["limits"][1] == "Trees first."
    assert view["thin_rule"] == "A place with too few homes covered gets no value."
    _sun_file(tmp_path, borrowed=False)  # measured here: no correction words, trees first
    view = pn.sun_view("TL", reply["indicators"], panel=cfg, root=tmp_path)
    assert view["correction"] == "" and view["limits"][0] == "Trees first."


def test_sun_basis_says_measured_of_planned_and_why_tiles_were_left_out(tmp_path, reply):
    cfg = pn.load_panel()
    _sun_file(tmp_path, borrowed=False)
    view = pn.sun_view("TL", reply["indicators"], panel=cfg, root=tmp_path)
    assert "113 measured tiles of 120 planned" in view["basis"]
    assert "5 left out for lack of 1 m ground elevation" in view["basis"]
    assert "2 not measured for other reasons" in view["basis"]
    assert view["basis"].count("tiles") == 1  # said once


def test_leaf_off_days_get_the_evergreen_limit(tmp_path, reply):
    cfg = pn.load_panel()
    _sun_file(tmp_path, borrowed=False)
    view = pn.sun_view("TL", reply["indicators"], panel=cfg, root=tmp_path)
    line = view["limits"][1]  # right after the trees line
    assert "evergreens included" in line
    assert "December 21" in line and "March 20" in line and "June" not in line
    assert banned_hits(line) == []


def test_real_borrowed_states_carry_the_correction_words():
    """On a computer with built context folders: VT and WY say their correction is borrowed."""
    for st in ("VT", "WY", "PA"):
        rep = store.payload(st)
        if rep.get("status") != "ok":  # not built on this computer
            continue
        sun = rep["sun"]
        if st == "PA":
            assert sun.get("correction") == ""
        else:
            assert sun["correction"].startswith("Borrowed correction")
            assert sun["limits"][0] == sun["correction"]
        if st == "VT":  # its state value is left out for thin cover: the rule says why
            assert sun["thin_rule"]


def test_geometry_view_is_the_middle_latitude_with_its_range(reply):
    import gzip

    from visionhousing.context.sun_geometry import FILE_NAME

    g = reply["sun"]["geometry"]
    assert g["status"] == "ok"
    table = json.loads((store.FIXTURE_ROOT / "TL" / FILE_NAME).read_text(encoding="utf-8"))
    by_id = {r["id"]: r["value"] for r in table["records"]}
    assert [row[0] for row in g["noon"]] == [table["days"][d]["label"] for d in SUN_DAYS]
    assert len(g["noon_heads"]) == 2 + len(table["buildings"])
    assert len(g["lost"]) == len(table["buildings"]) * 4
    assert all(len(row[2]) == len(g["lost_heads"]) - 2 for row in g["lost"])
    # The December noon height: the middle latitude's record, with south and north as range.
    rule = pn.load_panel()["sun_geometry_view"]["formats"]["altitude"]
    mid = by_id["context.sun.TL.middle.dec21.noon_altitude"]
    assert g["noon"][0][1][0] == pn.format_number(mid, rule)
    # The north is lower in the sky: the noon shadow grows from south to north.
    south = by_id["context.sun.TL.south.dec21.adu_one_storey.noon_shadow"]
    north = by_id["context.sun.TL.north.dec21.adu_one_storey.noon_shadow"]
    assert south < north
    data = json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode()
    assert len(gzip.compress(data, 6, mtime=0)) <= 1500
    assert static_payload("TL")["sun"]["geometry"] == g  # the same block on the static site


def test_fixture_geometry_rebuilds_byte_for_byte(tmp_path):
    from visionhousing.context import sun_geometry

    path = sun_geometry.write("TL", tmp_path)
    fixture = store.FIXTURE_ROOT / "TL" / sun_geometry.FILE_NAME
    assert path.read_bytes() == fixture.read_bytes()


def test_api_sun_geometry_route(client, reply):
    body = client.get("/api/v1/states/TL/context/sun-geometry").json()
    assert body == reply["sun"]["geometry"]
    full = client.get("/api/v1/states/TL/context/sun-geometry?full=true").json()
    assert full["schema"].startswith("visionhousing-sun-geometry") and full["records"]
    assert all("formula" in r for r in full["records"])


# ---------------------------------------------------------------- top five moves


def test_flows_view_lists_the_largest_moves_in_and_out():
    view = pn.flows_view("TL", "99001")
    assert view["status"] == "ok" and view["feeds_model"] is False
    assert view["indicator"] == "tl_filer_flows" and view["label"] == "tax filers"
    rows = store.open_state("TL").rows("flows")
    for key, side, other in (("in", "destination", "origin"), ("out", "origin", "destination")):
        mine = sorted(
            (
                r
                for r in rows
                if r["indicator"] == "tl_filer_flows"
                and r[side] == "99001"
                and r[other] != "99001"
                and r["value"]
            ),
            key=lambda r: -float(r["value"]),
        )[:5]
        assert [x["geoid"] for x in view[key]] == [r[other] for r in mine]
        assert all(x["text"].endswith("tax filers") and x["name"] for x in view[key])
    assert scan_payload(view) == []


def test_flows_names_a_county_outside_the_state():
    cfg = pn.load_panel()
    assert cfg["flows_view"]["other_state"].format(geoid="34007", state="NJ") == (
        "County 34007, NJ"
    )
    assert pn.load_panel()["flows_view"]["top"] == 5


def test_api_flows_route(client):
    body = client.get("/api/v1/states/TL/context/flows?county=99001").json()
    assert body == pn.flows_view("TL", "99001")
    assert client.get("/api/v1/states/TL/context/flows?county=abc").status == 400


def test_flows_stay_out_of_the_static_file(reply):
    st = static_payload("TL")
    assert "tl_filer_flows" not in json.dumps(st["values"])
    assert st["panel"]["flows"]["local_only"].startswith("In the local app")


# ---------------------------------------------------------------- the budget count


def test_static_files_count_the_patterns_files(tmp_path):
    from visionhousing.context.static import static_files, static_size

    for rel in ("TL/context.json", "TL/context_patterns.json", "US/context_state.json"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("{}\n")
    names = [p.relative_to(tmp_path).as_posix() for p in static_files(tmp_path)]
    assert names == ["TL/context.json", "TL/context_patterns.json", "US/context_state.json"]
    assert static_size(tmp_path)[0] == 9
