"""The transit feed register (assumptions/transit_feeds.yaml) and how its feeds are paired.

The register pairs agencies that the Mobility Database catalog does not list, or lists
only with a schedule that has ended, with their operator's current static schedule
address from the Transitland Atlas list. The rules under test:

- every feed has one legal record, and only a ``usable`` feed is read; a feed whose host
  refuses scripts is never read;
- a feed whose terms ask for a notice carries that notice;
- the large agencies that had no counted bus stop (Pennsylvania, Massachusetts and
  Casper in Wyoming) each have a feed or a named reason;
- an agency searched for and not found is listed apart, so it is never "discovered";
- the cached Atlas rows are read again when the register's list of feeds changes;
- a current schedule beats an expired one when both match the same stops;
- the robots paragraph of DISCLOSURES.md names every recorded robots exception.

No network.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import yaml

from tests.pack_fakes import FileServer, client
from visionhousing.data.sources import transit as tr
from visionhousing.features import transit_status as ts

ROOT = Path(__file__).resolve().parents[1]
STATUSES = {"usable", "forbidden", "host_refused", "terms_unclear", "not_reviewed"}
NOT_FOUND = {"not_published", "terms_unclear", "not_reviewed"}
REGISTER_STATES = {"PA", "MA", "WY", "VT", "MI", "NC", "OH", "OR", "WA", "ME"}

# Agencies with no counted bus stop in the packs built before the register covered them
# (NTD id -> state). Each must now have a register feed.
GAPS = {
    "30010": "PA", "30206": "PA", "30025": "PA", "30013": "PA", "30207": "PA",
    "30044": "PA", "30015": "PA", "30012": "PA", "30011": "PA", "30054": "PA",
    "10014": "MA", "10005": "MA", "10064": "MA", "80013": "WY",
}  # fmt: skip


def register() -> dict:
    return tr.load_feed_register()


def test_every_feed_has_one_legal_record_and_only_usable_feeds_are_read():
    feeds = register()["feeds"]
    ids = [f["id"] for f in feeds]
    assert len(ids) == len(set(ids))
    for f in feeds:
        assert f["id"].startswith("tl-") and f["state"] in REGISTER_STATES, f["id"]
        assert re.fullmatch(r"\d{5}", str(f["ntd_id"])), f["id"]
        assert f["atlas_file"].startswith("feeds/") and f["atlas_file"].endswith(".dmfr.json")
        assert f["onestop_id"].startswith("f-")
        legal = f["legal"]
        assert legal["status"] in STATUSES, f["id"]
        if f["read"]:
            assert legal["status"] == "usable" and legal["checked_on"], f["id"]
        if legal["status"] in {"forbidden", "host_refused"}:
            assert not f["read"], f["id"]


def test_the_atlas_commit_is_pinned():
    assert re.fullmatch(r"[0-9a-f]{40}", register()["atlas"]["commit"])


def test_feeds_whose_terms_ask_for_a_notice_carry_it():
    feeds = {f["id"]: f for f in register()["feeds"]}
    assert "Erie Metropolitan Transit Authority" in feeds["tl-emta-pa"]["legal"]["attribution"]
    for fid in ("tl-wrta-ma", "tl-lrta-ma", "tl-gatra-ma"):
        assert "MassDOT" in feeds[fid]["legal"]["attribution"]
    for f in feeds.values():
        if "terms_url" in f["legal"] and "developerlicense" in f["legal"]["terms_url"]:
            assert f["legal"].get("attribution"), f["id"]


def test_each_large_gap_agency_has_a_feed():
    reg = register()
    have = {(str(f["ntd_id"]), f["state"]) for f in reg["feeds"]}
    assert {(n, s) for n, s in GAPS.items()} <= have
    read = {(str(f["ntd_id"]), f["state"]) for f in reg["feeds"] if f["read"]}
    # Centre Area (State College): its only address is disallowed by the host's robots.txt.
    assert {(n, s) for n, s in GAPS.items()} - read == {("30054", "PA")}
    cata = next(f for f in reg["feeds"] if f["ntd_id"] == "30054")
    assert cata["legal"]["status"] == "host_refused"


def test_not_found_agencies_are_listed_apart_and_never_discovered():
    reg = register()
    in_feeds = {(str(f["ntd_id"]), f["state"]) for f in reg["feeds"]}
    for row in reg["not_found"]:
        assert row["status"] in NOT_FOUND and row["agency"]
        assert (str(row["ntd_id"]), row["state"]) not in in_feeds
    stops = pd.DataFrame(
        [("bus", "unknown", "42001", 0, "30196")],
        columns=["mode", "frequency", "county", "major", "ntd_id"],
    )
    row = ts.agency_status(stops, "PA", reg).iloc[0]
    assert not row["discovered"] and row["legal"] == "not_reached"


def test_a_refused_host_is_discovered_but_its_legal_stage_is_unknown():
    stops = pd.DataFrame(
        [("bus", "unknown", "42027", 0, "30054")],
        columns=["mode", "frequency", "county", "major", "ntd_id"],
    )
    row = ts.agency_status(stops, "PA", register()).iloc[0]
    assert row["discovered"] and row["legal"] == "unknown"
    assert row["register_feed"] == "tl-cata-centre-pa"


def test_the_atlas_rows_are_read_again_when_the_feed_list_changes(tmp_path):
    def reg(*ids):
        return {
            "atlas": {"commit": "abc123"},
            "feeds": [
                {"id": i, "state": "PA", "agency": i.upper(), "atlas_file": "feeds/x.dmfr.json",
                 "onestop_id": "f-" + i, "read": True, "legal": {"status": "usable"}}
                for i in ids
            ],
        }  # fmt: skip

    url = "https://raw.githubusercontent.com/transitland/transitland-atlas/abc123/feeds/x.dmfr.json"
    doc = {
        "feeds": [
            {"id": "f-a", "urls": {"static_current": "https://a.example/g.zip"}},
            {"id": "f-b", "urls": {"static_current": "https://b.example/g.zip"}},
        ]
    }
    server = FileServer({url: json.dumps(doc).encode()})
    one = tr.fetch_atlas_catalog("PA", tmp_path, client=client(server), manifest=None,
                                 register=reg("a"))  # fmt: skip
    assert list(one["mdb_source_id"]) == ["a"]
    same = tr.fetch_atlas_catalog("PA", tmp_path, client=client(FileServer({})), manifest=None,
                                  register=reg("a"))  # fmt: skip
    pd.testing.assert_frame_equal(one, same)  # unchanged list: the cache is reused
    two = tr.fetch_atlas_catalog("PA", tmp_path, client=client(server), manifest=None,
                                 register=reg("a", "b"))  # fmt: skip
    assert sorted(two["mdb_source_id"]) == ["a", "b"]
    assert two.set_index("mdb_source_id").loc["b", "urls.direct_download"] == (
        "https://b.example/g.zip"
    )


def _schedule(rows):
    cols = {"weekday_departures": 10, "route_groups": "bus"}
    return pd.DataFrame([{"stop_id": s, "lat": la, "lon": lo, **cols} for s, la, lo in rows])


def _ntm(rows):
    return pd.DataFrame(
        [
            {"feed_id": "7_1", "ntd_id": "7", "stop_id": s, "lat": la, "lon": lo}
            for s, la, lo in rows
        ]
    )


def test_a_current_schedule_beats_an_expired_one_at_the_same_stops():
    stops = _ntm([("A", 42.0, -71.8), ("B", 42.01, -71.8), ("C", 42.02, -71.8)])
    full = _schedule([("A", 42.0, -71.8), ("B", 42.01, -71.8), ("C", 42.02, -71.8)])
    part = _schedule([("A", 42.0, -71.8), ("B", 42.01, -71.8)])
    old = {"provider": "Old", "valid_to": "2026-08-11", "fetched_on": "2026-11-24"}
    new = {"provider": "New", "valid_to": "2026-12-31", "fetched_on": "2026-11-27"}
    # The expired feed matches more stops and comes first; the current one still wins.
    assert tr._pair_feeds(stops, [(old, full), (new, part)]) == {"7_1": (1, "id")}
    # Two current feeds: the one with more matched stops wins, as before.
    assert tr._pair_feeds(stops, [(new, part), (new, full)]) == {"7_1": (1, "id")}
    # Only an expired feed: it is still paired (and later marked stale).
    assert tr._pair_feeds(stops, [(old, full)]) == {"7_1": (0, "id")}


def test_a_current_schedule_beats_an_expired_one_when_pairing_by_place():
    stops = _ntm([("a", 42.0, -71.8), ("b", 42.01, -71.8)])
    agencies = pd.DataFrame({"ntd_id": ["7"], "agency": ["Worcester Regional Transit Authority"]})
    feed = _schedule([("901", 42.0, -71.8), ("902", 42.01, -71.8)])
    old = {"provider": "Worcester Regional Transit Authority (WRTA)", "valid_to": "2026-08-11",
           "fetched_on": "2026-11-24"}  # fmt: skip
    new = {"provider": "Worcester Regional Transit Authority", "valid_to": "2026-12-31",
           "fetched_on": "2026-11-27"}  # fmt: skip
    pairs = tr._pair_feeds(
        stops, [(old, feed), (new, feed)], agencies, reverse_min_share=0.5, name_similarity=0.8
    )
    assert pairs == {"7_1": (1, "place")}


# The robots paragraph of DISCLOSURES.md lists every recorded exception: each registry
# note that says "Robots status: <host>'s robots file disallows ..." names one host.
COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def _robots_exception_hosts() -> set[str]:
    from visionhousing.data.registry import REGISTRY_PATH

    hosts: set[str] = set()
    for src in yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))["sources"]:
        notes = " ".join(str(src.get("notes") or "").split())
        hosts |= set(re.findall(r"Robots status: ([a-z0-9.-]+)'s robots file disallows", notes))
    return hosts


def _robots_paragraph() -> str:
    text = (ROOT / "DISCLOSURES.md").read_text(encoding="utf-8")
    start = text.index("**Robots files and client names.**")
    return text[start : text.index("HUD User", start)]


def test_the_robots_paragraph_names_every_recorded_exception_and_counts_them():
    hosts = _robots_exception_hosts()
    assert {"github.com"} <= hosts  # the deprecated LANTA feed, read from a /raw/ address
    para = _robots_paragraph()
    for host in hosts:
        assert f"`{host}`" in para, host
    assert f"with {COUNT_WORDS[len(hosts)]} recorded exceptions" in para


def test_code_host_addresses_are_the_publishers_own_files_not_mirrors():
    para = " ".join(_robots_paragraph().split())
    assert re.search(r"\braw\.githubusercontent\.com\b", para) and "releases" in para
    assert "none of these three code-host files is a mirror" in para.lower()
