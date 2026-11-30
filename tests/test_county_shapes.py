"""Tests for the national county outlines (``scripts/gen_county_shapes.py``).

Most tests build a tiny made-up county file with pyshp in a temporary folder: two
states of square counties that share borders, a county inside another, an island
that stays, an island too small to keep, a county smaller than the drop limit, an
Alaska county on both sides of the 180th meridian, a Hawaii county and a Puerto Rico
record that must be left out. No network is used. The last tests read the committed
``web/js/content/us-counties.json`` itself.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import shapefile

import gen_county_shapes as g

URL = "https://www2.census.gov/geo/tiger/GENZ2025/shp/cb_2025_us_county_5m.zip"
SOURCE = SimpleNamespace(
    id=g.SOURCE_ID,
    name="Test county file",
    publisher="Test publisher",
    vintage="2025",
    licence="Public domain (U.S. government work)",
    url=lambda: URL,
)
STEP = 0.25  # exact in binary, so shared border points are equal in both rings


def box(x0: float, y0: float, x1: float, y1: float, *, hole: bool = False) -> list[list[float]]:
    """A rectangle with a point every STEP degrees; clockwise (outer) or anticlockwise."""

    def side(a: float, b: float) -> list[float]:
        n = max(1, round(abs(b - a) / STEP))
        return [a + (b - a) * k / n for k in range(n)]

    pts = (
        [[x0, y] for y in side(y0, y1)]
        + [[x, y1] for x in side(x0, x1)]
        + [[x1, y] for y in side(y1, y0)]
        + [[x, y0] for x in side(x1, x0)]
    )
    pts.append(pts[0])
    return pts[::-1] if hole else pts


COUNTIES = [
    # code, state, abbr, state name, name, rings
    ("38001", "38", "ND", "North Dakota", "Alpha County",
     [box(-101, 46, -100, 47), box(-100.75, 46.25, -100.25, 46.75, hole=True)]),
    ("38003", "38", "ND", "North Dakota", "Beta County",
     [box(-100, 46, -99, 47), box(-99.5, 47.5, -99.25, 47.75), box(-99.5, 47.9, -99.49, 47.91)]),
    ("38005", "38", "ND", "North Dakota", "Gamma County", [box(-100.75, 46.25, -100.25, 46.75)]),
    ("38007", "38", "ND", "North Dakota", "Delta County", [box(-98.0, 46.0, -97.96, 46.03)]),
    ("46001", "46", "SD", "South Dakota", "Epsilon County", [box(-101, 45, -99, 46)]),
    ("02016", "02", "AK", "Alaska", "Aleutians West Census Area",
     [box(179.0, 52.0, 179.5, 52.5), box(-179.5, 52.0, -179.0, 52.5)]),
    ("15001", "15", "HI", "Hawaii", "Hawaii County", [box(-156, 19, -155, 20)]),
    ("72001", "72", "PR", "Puerto Rico", "Adjuntas Municipio", [box(-66.8, 18.1, -66.7, 18.2)]),
]  # fmt: skip


def write_zip(path: Path, counties=COUNTIES) -> Path:
    """Write the made-up counties as a zipped shapefile like the Census file."""
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
    for name, size in (("STATEFP", 2), ("COUNTYFP", 3), ("GEOID", 5), ("NAME", 100),
                       ("NAMELSAD", 100), ("STUSPS", 2), ("STATE_NAME", 100)):  # fmt: skip
        w.field(name, "C", size)
    for fips, state, abbr, state_name, name, rings in counties:
        w.poly(rings)
        w.record(state, fips[2:], fips, name.rsplit(" ", 1)[0], name, abbr, state_name)
    w.close()
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for ext, buf in (("shp", shp), ("shx", shx), ("dbf", dbf)):
            zf.writestr(f"cb_test.{ext}", buf.getvalue())
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    zip_path = write_zip(tmp_path_factory.mktemp("raw") / "cb_test.zip")
    result = g.build(zip_path, SOURCE)
    return SimpleNamespace(zip=zip_path, result=result, doc=json.loads(result.text))


def _decoded(doc):
    arcs, counties, states = g.decode(doc)
    return arcs, counties, states


def _label_inside(x, y, pts) -> bool:
    """True when the label point is inside the county.

    A county of a square grid unit or two may hold no whole-number point; its label
    point need only be inside the county's bounding box.
    """
    if g._inside(pts, x, y):
        return True
    box = np.vstack(pts)
    small = sum(g.signed_area(p) for p in pts) < 4
    return small and (box.min(axis=0) <= (x, y)).all() and ((x, y) <= box.max(axis=0)).all()


def _assert_ring_closes(refs, arcs):
    ends = []
    for r in refs:
        pts = arcs[r] if r >= 0 else arcs[~r][::-1]
        ends.append((tuple(pts[0]), tuple(pts[-1])))
    for (_, end), (start, _) in zip(ends, ends[1:] + ends[:1], strict=True):
        assert end == start, refs


# --------------------------------------------------------------------------- fixture


def test_counties_are_keyed_by_five_digit_fips(built):
    fips = built.doc["counties"]["fips"]
    assert fips == sorted(fips) and len(set(fips)) == len(fips)
    assert all(re.fullmatch(r"\d{5}", f) for f in fips)
    assert fips == ["02016", "15001", "38001", "38003", "38005", "38007", "46001"]
    assert built.doc["left_out"]["states"] == {"72": {"name": "Puerto Rico", "records": 1}}
    lens = {k: len(v) for k, v in built.doc["counties"].items()}
    assert set(lens.values()) == {len(fips)}


def test_every_ring_closes_and_no_county_is_empty(built):
    arcs, counties, _ = _decoded(built.doc)
    doc = built.doc
    for fips, x, y, rings in zip(
        doc["counties"]["fips"], doc["counties"]["cx"], doc["counties"]["cy"], counties, strict=True
    ):
        assert rings, fips
        assert _label_inside(x, y, [g.ring_points(refs, arcs) for refs in rings]), fips
        assert any(g.signed_area(g.ring_points(refs, arcs)) > 0 for refs in rings), fips
        for refs in rings:
            _assert_ring_closes(refs, arcs)
            assert g.ring_ok(g.ring_points(refs, arcs)), fips


def test_a_shared_border_is_one_arc_walked_both_ways(built):
    arcs, counties, _ = _decoded(built.doc)
    uses: dict[int, list[int]] = {}
    for rings in counties:
        for refs in rings:
            for r in refs:
                uses.setdefault(g.arc_id(r), []).append(r)
    assert set(uses) == set(range(len(arcs)))
    for refs in uses.values():
        assert len(refs) in (1, 2)
        assert refs[0] >= 0  # stored in the direction of its first use
        if len(refs) == 2:
            assert refs[1] < 0
    fips = built.doc["counties"]["fips"]
    alpha, beta = counties[fips.index("38001")], counties[fips.index("38003")]
    shared = {g.arc_id(r) for x in alpha for r in x} & {g.arc_id(r) for x in beta for r in x}
    assert len(shared) == 1


def test_a_county_inside_another_is_a_hole_of_it(built):
    arcs, counties, _ = _decoded(built.doc)
    fips = built.doc["counties"]["fips"]
    alpha, gamma = counties[fips.index("38001")], counties[fips.index("38005")]
    holes = [refs for refs in alpha if g.signed_area(g.ring_points(refs, arcs)) < 0]
    assert len(holes) == 1 and len(gamma) == 1
    assert sorted(~r for r in holes[0]) == sorted(gamma[0])


def test_small_islands_drop_but_small_counties_stay(built):
    arcs, counties, _ = _decoded(built.doc)
    fips = built.doc["counties"]["fips"]
    assert len(counties[fips.index("38003")]) == 2  # main body and the larger island
    delta = counties[fips.index("38007")]
    area = g.signed_area(g.ring_points(delta[0], arcs))
    assert len(delta) == 1 and 0 < area < g.MIN_RING_AREA
    assert built.doc["simplify"]["rings_dropped"] == 1


def test_a_county_smaller_than_the_grid_stops_the_build(tmp_path):
    tiny = [("38009", "38", "ND", "North Dakota", "Speck County", [box(-98, 46, -97.999, 46.001)])]
    with pytest.raises(ValueError, match="38009"):
        g.build(write_zip(tmp_path / "tiny.zip", tiny), SOURCE)


def test_alaska_meets_across_the_180th_meridian_inside_its_inset(built):
    arcs, counties, _ = _decoded(built.doc)
    fips = built.doc["counties"]["fips"]
    parts = [g.ring_points(refs, arcs) for refs in counties[fips.index("02016")]]
    assert len(parts) == 2
    gap = np.abs(parts[0].mean(axis=0) - parts[1].mean(axis=0))
    assert gap.max() < 30  # neighbours on the map, not opposite ends of it
    x0, y0, x1, y1 = built.doc["frame"]["insets"]["alaska"]
    for p in parts:
        assert (p[:, 0] >= x0).all() and (p[:, 0] <= x1).all()
        assert (p[:, 1] >= y0).all() and (p[:, 1] <= y1).all()
    assert set(built.doc["frame"]["insets"]) == {"alaska", "hawaii"}


def test_state_outlines_close_and_leave_out_inner_borders(built):
    arcs, counties, states = _decoded(built.doc)
    codes = built.doc["states"]["fips"]
    assert codes == ["02", "15", "38", "46"]
    assert built.doc["states"]["abbr"] == ["AK", "HI", "ND", "SD"]
    fips = built.doc["counties"]["fips"]
    inner = {g.arc_id(r) for r in counties[fips.index("38005")][0]}
    nd = states[codes.index("38")]
    for refs in nd:
        _assert_ring_closes(refs, arcs)
        assert g.signed_area(g.ring_points(refs, arcs)) > 0
        assert not inner & {g.arc_id(r) for r in refs}
    assert len(nd) == 3  # Alpha and Beta together, Beta's island, Delta


def test_the_build_is_the_same_every_time(built):
    again = g.build(built.zip, SOURCE)
    assert again.text == built.result.text
    assert again.centres == built.result.centres
    lines = built.result.text.splitlines()
    assert lines[0] == "{" and lines[-1] == "}"
    assert [json.loads("{" + x.rstrip(",") + "}") for x in lines[1:-1]]  # one key per line


def test_the_size_budget_is_enforced(built, tmp_path, monkeypatch):
    assert g.over_budget(built.result.text) == []
    monkeypatch.setattr(g, "RAW_BUDGET", 100)
    monkeypatch.setattr(g, "GZIP_BUDGET", 50)
    problems = g.over_budget(built.result.text)
    assert len(problems) == 2 and "budget" in problems[0]
    registry = _registry(tmp_path)
    raw = tmp_path / "raw"
    write_zip(raw / "cb_2025_us_county_5m.zip")
    out = tmp_path / "out.json"
    args = ["--registry", str(registry), "--raw", str(raw), "--out", str(out)]
    assert g.main([*args, "--centres", str(tmp_path / "c.csv")]) == 1
    assert not out.exists()


def _registry(tmp_path: Path) -> Path:
    entry = {
        "sources": [
            {
                "id": g.SOURCE_ID,
                "name": "Test county file",
                "publisher": "Test publisher",
                "url_pattern": URL,
                "vintage": "2025",
                "geography": ["county"],
                "licence": "Public domain (U.S. government work)",
                "terms_url": "https://www.census.gov/",
                "parser": "gen_county_shapes.read_county_file",
                "limits": "Test entry.",
                "tier": 0,
            }
        ]
    }
    path = tmp_path / "sources.yaml"
    path.write_text(json.dumps(entry), encoding="utf-8")  # JSON is valid YAML
    return path


def test_a_missing_registry_entry_stops_with_a_message(tmp_path, capsys):
    registry = tmp_path / "empty.yaml"
    registry.write_text("sources: []\n", encoding="utf-8")
    assert g.main(["--registry", str(registry), "--out", str(tmp_path / "x.json")]) == 1
    assert g.SOURCE_ID in capsys.readouterr().out
    assert not (tmp_path / "x.json").exists()


def test_check_mode_compares_checksum_and_bytes(tmp_path, monkeypatch, capsys):
    def no_network(*a, **k):
        raise AssertionError("no download expected")

    monkeypatch.setattr(g, "HttpClient", no_network)
    raw = tmp_path / "raw"
    zip_path = write_zip(raw / "cb_2025_us_county_5m.zip")
    out, centres = tmp_path / "us-counties.json", tmp_path / "centres.csv"
    args = ["--registry", str(_registry(tmp_path)), "--raw", str(raw), "--out", str(out)]
    assert g.main([*args, "--centres", str(centres)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["source"]["url"] == URL
    assert g.main([*args, "--check"]) == 0
    assert "up to date" in capsys.readouterr().out

    out.write_text(out.read_text(encoding="utf-8").replace('"cx":[', '"cx":[1,', 1), "utf-8")
    assert g.main([*args, "--check"]) == 1
    assert "out of date" in capsys.readouterr().out

    assert g.main([*args, "--centres", str(centres)]) == 0
    zip_path.write_bytes(zip_path.read_bytes() + b"\0")
    assert g.main([*args, "--check"]) == 1
    assert "checksum" in capsys.readouterr().out

    zip_path.unlink()
    assert g.main([*args, "--check"]) == 2


def test_centres_side_file(built, tmp_path):
    path = tmp_path / "US" / "county_centres.csv"
    g.write_centres(built.result.centres, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "fips,state,name,lon,lat"
    assert len(lines) == 1 + len(built.doc["counties"]["fips"])
    alpha = next(r for r in built.result.centres if r["fips"] == "38001")
    assert abs(float(alpha["lon"]) + 100.5) < 0.01 and abs(float(alpha["lat"]) - 46.5) < 0.02
    aleut = next(r for r in built.result.centres if r["fips"] == "02016")
    assert abs(abs(float(aleut["lon"])) - 180.0) < 0.05  # between the two parts


@pytest.mark.parametrize("part", sorted(g.REGIONS))
def test_projection_round_trip(part):
    region = g.REGIONS[part]
    lonlat = np.array([[region.lon0 - 3.0, region.lat1], [region.lon0 + 2.5, region.lat2]])
    assert np.allclose(g.unproject(g.project(lonlat, region), region), lonlat, atol=1e-9)


# --------------------------------------------------------------------------- committed file


@pytest.fixture(scope="module")
def committed():
    text = g.OUT_PATH.read_text(encoding="utf-8")
    return text, json.loads(text)


def test_committed_file_keys_and_counts(committed):
    _, doc = committed
    assert doc["format"] == g.FORMAT and doc["source"]["id"] == g.SOURCE_ID
    assert re.fullmatch(r"[0-9a-f]{64}", doc["source"]["sha256"])
    fips = doc["counties"]["fips"]
    assert len(fips) == 3144 and fips == sorted(fips) and len(set(fips)) == len(fips)
    assert all(re.fullmatch(r"\d{5}", f) and f[:2] in g.KEPT_STATES for f in fips)
    assert {f for f in fips if f.startswith("09")} == {f"091{k}0" for k in range(1, 10)}
    assert len(doc["states"]["fips"]) == 51
    assert all(len(v) == len(fips) for v in doc["counties"].values())


def test_committed_file_rings_close(committed):
    _, doc = committed
    arcs, counties, states = g.decode(doc)
    assert sum(doc["arcs"]["points"]) * 2 == len(doc["arcs"]["xy"])
    for rings in counties:
        assert rings
        assert any(g.signed_area(g.ring_points(refs, arcs)) > 0 for refs in rings)
        for refs in rings:
            _assert_ring_closes(refs, arcs)
            assert g.ring_ok(g.ring_points(refs, arcs))
    for rings in states:
        assert rings
        for refs in rings:
            _assert_ring_closes(refs, arcs)
    labels = zip(doc["counties"]["cx"], doc["counties"]["cy"], counties, strict=True)
    for x, y, rings in labels:
        assert _label_inside(x, y, [g.ring_points(refs, arcs) for refs in rings])


def test_committed_file_is_within_budget(committed):
    text, _ = committed
    assert len(text.encode("utf-8")) <= g.RAW_BUDGET
    assert len(gzip.compress(text.encode("utf-8"), compresslevel=6, mtime=0)) <= g.GZIP_BUDGET
    assert g.over_budget(text) == []
