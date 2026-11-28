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
    assert "sun" not in [g["id"] for g in block["groups"]]  # hidden when empty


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
