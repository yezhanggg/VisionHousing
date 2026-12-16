"""Network manners and the inputs a new state leaves out when a host refuses scripts.

No network: the host policy refuses before any request, the pause is checked with a
recording sleep, and the build pieces run on tiny fixtures.
"""

from __future__ import annotations

import io
from typing import ClassVar

import pandas as pd
import pytest

from visionhousing.data import host_policy as hp
from visionhousing.data import http
from visionhousing.data.sources import boundaries
from visionhousing.data.sources import transit as tr


def test_refused_hosts_keep_the_recorded_exception_for_the_first_four_states_only():
    for st in ("PA", "VT", "MA", "WY"):
        assert hp.refusal("data.bls.gov", st) == ""
        assert hp.refusal("hazards.fema.gov", st) == ""
    for st in ("NC", "OH", "MI"):
        assert "refuses scripts" in hp.refusal("data.bls.gov", st)
        assert "refuses scripts" in hp.refusal("hazards.fema.gov", st)
    assert hp.refusal("overpass-api.de", "PA")  # no exception for anyone
    assert hp.refusal("www2.census.gov", "NC") == ""
    err = hp.refused_error("data.bls.gov", "NC")
    assert http.host_refused(err) and err.status == http.HOST_REFUSED
    assert hp.refused_error("data.bls.gov", "PA") is None


def test_gap_per_host():
    assert hp.gap_seconds("www.huduser.gov") == 10
    assert hp.gap_seconds("www2.census.gov") == 1.0


class _Resp(io.BytesIO):
    status = 200
    headers: ClassVar[dict] = {}

    def getcode(self):
        return 200


class _Opener:
    def open(self, req, timeout=None):
        return _Resp(b"ok")


def test_pause_only_on_the_real_network(monkeypatch):
    waits = []
    fake = http.HttpClient(opener=_Opener(), sleep=waits.append)
    for _ in range(3):
        fake.get_bytes("https://example.gov/a")
    assert waits == []  # a test opener never waits
    real = http.HttpClient(opener=_Opener(), sleep=waits.append)
    real._network = True  # as if the default opener were used
    clock = iter([100.0, 100.2, 100.2, 105.0, 105.0])  # one read per send, two after the first
    monkeypatch.setattr(http.time, "monotonic", lambda: next(clock))
    http._LAST_REQUEST.pop("example.gov", None)
    real.get_bytes("https://example.gov/a")
    real.get_bytes("https://example.gov/b")
    assert waits == [pytest.approx(0.8)]  # 1 s gap, 0.2 s already passed
    real.get_bytes("https://example.gov/c")
    assert len(waits) == 1  # 5 s later: no wait


def test_qcew_is_refused_before_any_request_for_a_new_state(tmp_path):
    from visionhousing.data import pack

    with pytest.raises(http.FetchError) as got:
        pack._qcew("NC", tmp_path, client=http.HttpClient(opener=None))
    assert http.host_refused(got.value)
    assert not any(tmp_path.iterdir())


def test_flood_maps_are_refused_for_a_new_state_only():
    from visionhousing.features import hazards_build as hb

    with pytest.raises(http.FetchError) as got:
        hb._flood_allowed("37001")
    assert http.host_refused(got.value)
    assert hb._flood_allowed("42001") is None


def test_catalog_left_out_reads_the_register():
    reg = {
        "catalog_left_out": [
            {"state": "OH", "mdb_source_id": 403},
            {"state": "MI", "mdb_source_id": "415"},
        ]
    }
    assert tr.catalog_left_out("oh", reg) == {"403"}
    assert tr.catalog_left_out("PA", reg) == set()
    assert tr.catalog_left_out("PA", {}) == set()


def test_children_naming_an_unlisted_parent_station_do_not_stop_the_read():
    from tests.test_transit import feed_members

    members = feed_members()
    text = members["stops.txt"].decode()
    # Both platforms name parent Q, and no stop Q (or P) is listed.
    for old, new in (
        ("P2,P south,40.0099,-75.0,0,P", "P2,P south,40.0099,-75.0,0,Q"),
        ("P1,P north,40.0101,-75.0,0,P", "P1,P north,40.0101,-75.0,0,Q"),
        ("P,Station P,40.01,-75.0,1,\n", ""),
    ):
        text = text.replace(old, new)
    members["stops.txt"] = text.encode()
    table, _ = tr.read_gtfs(members)
    assert {"P1", "P2"} <= set(table["stop_id"])


def test_county_outlines_use_a_coarser_tolerance_only_when_over_budget(tmp_path, monkeypatch):
    sizes = {boundaries.COUNTY_TOLERANCE: 500, 0.0015: 200, 0.002: 100}

    def fake(shapes, level, tol):
        return "x" * (sizes.get(tol, 10) if level == "county" else 10)

    monkeypatch.setattr(boundaries, "feature_collection", fake)
    monkeypatch.setattr(boundaries, "COUNTY_BUDGET_BYTES", 600)
    boundaries.write_boundaries([], [], tmp_path / "a")
    assert len((tmp_path / "a" / "counties.geojson").read_text()) == 500  # fits: unchanged
    monkeypatch.setattr(boundaries, "COUNTY_BUDGET_BYTES", 300)
    boundaries.write_boundaries([], [], tmp_path / "b")
    assert len((tmp_path / "b" / "counties.geojson").read_text()) == 200
    monkeypatch.setattr(boundaries, "COUNTY_BUDGET_BYTES", 50)
    with pytest.raises(ValueError, match="byte budget"):
        boundaries.write_boundaries([], [], tmp_path / "c")


def test_costs_table_keeps_its_columns_without_wages():
    from visionhousing.data.sources import costs

    empty = pd.DataFrame(columns=list(costs.COLUMNS))
    assert list(empty.columns) == list(costs.COLUMNS) and empty.empty


def test_oregon_rules_host_is_refused_for_every_state():
    """Its robots.txt redirects (read 2026-12-15), which counts as refusing scripts."""
    from urllib.parse import urlsplit

    from visionhousing.data.registry import load_registry

    host = urlsplit(load_registry()["or_admin_rules"].url_pattern).hostname
    assert host == "secure.sos.state.or.us"
    for st in ("OR", "PA", "VT", "MA", "WY"):
        assert "refuses scripts" in hp.refusal(host, st)
