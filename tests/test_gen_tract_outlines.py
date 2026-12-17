"""The census tract outlines the map draws inside a picked county (scripts/gen_tract_outlines.py).

The script reads the pack's per-county tract GeoJSON, keeps each shared border once, simplifies
it a little and writes one small file per county under web/public/data/tract-outlines/<ST>/.
These tests build from small made-up packs (no download), check that a file decodes back to
the pack's shapes (in Python and in the browser's decoder, run by Node), that a second run
writes the same bytes, that ``--check`` finds a stale or extra file, and that the committed
files are well formed and small.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gen_tract_outlines as g  # noqa: E402

DECODER = ROOT / "web" / "js" / "lib" / "tract-outlines.js"
DATA = ROOT / "web" / "public" / "data"


def square(x0: float, y0: float, size: float) -> list[list[float]]:
    """A closed square ring, anticlockwise, in degrees."""
    return [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]


def feature(geoid: str, coords, kind: str = "Polygon") -> dict:
    return {
        "type": "Feature",
        "properties": {"level": "tract", "geoid": geoid, "name": f"Census Tract {geoid[-4:]}"},
        "geometry": {"type": kind, "coordinates": coords},
    }


def write_pack(packs: Path, state: str, county: str, features: list[dict]) -> Path:
    folder = packs / state / "boundaries" / "tracts"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{county}.geojson"
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8"
    )
    return path


def sample(packs: Path) -> list[dict]:
    """Two tracts side by side (one shared border), a tract with a hole and an island part."""
    a = square(-75.2, 40.0, 0.01)
    b = square(-75.19, 40.0, 0.01)
    outer = square(-75.2, 40.02, 0.02)
    hole = square(-75.195, 40.025, 0.005)[::-1]
    island = square(-75.1, 40.1, 0.003)
    feats = [
        feature("42101000100", [a]),
        feature("42101000200", [b]),
        feature("42101000300", [[outer, hole], [island]], "MultiPolygon"),
    ]
    write_pack(packs, "PA", "42101", feats)
    return feats


def rings_of(feat: dict) -> list[list[list[tuple[int, int]]]]:
    """A feature's polygons as whole-number open rings (the script's own grid)."""
    geom = feat["geometry"]
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return [[list(g._open_ring(r)) for r in poly] for poly in polys]


def same_ring(got: list[list[float]], want: list[tuple[int, int]]) -> bool:
    """The decoded closed ring is the same ring (same turning direction) from any start."""
    pts = [(round(x * g.SCALE), round(y * g.SCALE)) for x, y in got]
    assert pts[0] == pts[-1], "a decoded ring ends where it starts"
    pts = pts[:-1]
    if len(pts) != len(want):
        return False
    k = pts.index(want[0]) if want[0] in pts else -1
    return k >= 0 and pts[k:] + pts[:k] == want


def test_a_county_file_decodes_back_to_the_pack_shapes(tmp_path):
    feats = sample(tmp_path)
    tracts = g.read_county(tmp_path / "PA" / "boundaries" / "tracts" / "42101.geojson")
    doc = g.county_doc("PA", "42101", tracts, tolerance=0.0)
    assert doc["format"] == g.FORMAT and doc["scale"] == g.SCALE
    assert doc["tracts"]["geoid"] == ["42101000100", "42101000200", "42101000300"]
    assert doc["tracts"]["name"] == ["Census Tract 0100", "Census Tract 0200", "Census Tract 0300"]
    out = g.decode(doc)
    for feat in feats:
        want = rings_of(feat)
        got = out[feat["properties"]["geoid"]]
        assert [len(p) for p in got] == [len(p) for p in want]
        for gp, wp in zip(got, want, strict=True):
            for gr, wr in zip(gp, wp, strict=True):
                assert same_ring(gr, wr)
    # The border the two squares share is kept once, not twice.
    topo = g.build_topology(tracts)
    edge = {(-7519000, 4000000), (-7519000, 4001000)}
    assert sum(1 for a in topo.arcs if set(a) == edge) == 1


def test_simplifying_keeps_shared_borders_and_every_tract(tmp_path):
    """A wiggly shared border is simplified once, so both neighbours still meet on it."""
    wiggle = [[-75.19, 40.0 + i * 0.001] for i in range(11)]
    for i in range(1, 10):
        wiggle[i][0] += 0.00002 * (-1) ** i  # about 2 m off the line: under the tolerance
    left = [[-75.2, 40.0], *wiggle, [-75.2, 40.01], [-75.2, 40.0]]
    right = [wiggle[0], [-75.18, 40.0], [-75.18, 40.01], *wiggle[::-1]]
    tiny = square(-75.3, 40.3, 0.00003)  # about 3 m across: kept whole, never dropped
    feats = [
        feature("42101000100", [left]),
        feature("42101000200", [right]),
        feature("42101000300", [tiny]),
    ]
    write_pack(tmp_path, "PA", "42101", feats)
    tracts = g.read_county(tmp_path / "PA" / "boundaries" / "tracts" / "42101.geojson")
    doc = g.county_doc("PA", "42101", tracts)
    out = g.decode(doc)
    a = {tuple(p) for p in out["42101000100"][0][0]}
    b = {tuple(p) for p in out["42101000200"][0][0]}
    shared = a & b
    assert (-75.19, 40.0) in shared and (-75.19, 40.01) in shared
    assert len(shared) == 2, "the wiggles go, on both sides alike"
    assert len({tuple(p) for p in out["42101000300"][0][0]}) == 4


def test_the_browser_decoder_reads_the_file_as_the_script_does(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not found: install Node 22.12+")
    sample(tmp_path)
    tracts = g.read_county(tmp_path / "PA" / "boundaries" / "tracts" / "42101.geojson")
    doc = g.county_doc("PA", "42101", tracts)
    path = tmp_path / "42101.json"
    path.write_text(g.render(doc), encoding="utf-8")
    script = (
        "import { readFileSync } from 'node:fs';"
        f"const m = await import({json.dumps(DECODER.as_uri())});"
        "const fc = m.decodeOutlines(JSON.parse(readFileSync(process.argv[1], 'utf8')));"
        "console.log(JSON.stringify(fc));"
    )
    done = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [node, "--input-type=module", "-e", script, str(path)],
        capture_output=True, text=True, check=True, timeout=60,
    )  # fmt: skip
    fc = json.loads(done.stdout)
    assert fc["type"] == "FeatureCollection"
    want = g.decode(doc)
    got = {f["properties"]["geoid"]: f["geometry"]["coordinates"] for f in fc["features"]}
    assert got == want
    assert [f["properties"]["name"] for f in fc["features"]] == doc["tracts"]["name"]
    assert {f["geometry"]["type"] for f in fc["features"]} == {"MultiPolygon"}
    # No homes table in this made-up pack: every tract has no value and no class.
    assert {f["properties"]["hcls"] for f in fc["features"]} == {None}


def write_homes(packs: Path, state: str, rows: list[tuple[str, str, str]]) -> None:
    """A pack tract table with only the columns the script reads."""
    import gzip

    text = "geoid,land_area_m2,housing_units\n" + "".join(f"{g},{a},{u}\n" for g, a, u in rows)
    (packs / state).mkdir(parents=True, exist_ok=True)
    (packs / state / "tracts.csv.gz").write_bytes(gzip.compress(text.encode("utf-8")))


def test_homes_today_per_square_km_and_class_come_from_the_pack_table(tmp_path):
    """Homes per square km, three significant figures, five fixed classes; unknown stays None."""
    sample(tmp_path)
    # 1 km2 with 30 homes; 2 km2 with 2,469 homes (1,234.5 per km2); 42101000300 left out.
    write_homes(
        tmp_path, "PA", [("42101000100", "1000000", "30"), ("42101000200", "2000000", "2469")]
    )
    assert g.main(["--packs", str(tmp_path), "--out", str(tmp_path / "out"), "--state", "PA"]) == 0
    doc = json.loads(
        (tmp_path / "out" / g.FOLDER / "PA" / "42101.json").read_text(encoding="utf-8")
    )
    homes = doc["tracts"]["homes"]
    assert homes == {"units": [30, 2469, None], "per_km2": [30, 1230, None], "class": [0, 3, None]}
    assert doc["homes"]["breaks"] == list(g.DENSITY_BREAKS) == [50, 250, 1000, 2500]
    assert doc["homes"]["sources"] == ["acs5_summary_file", "tiger_2020_tabblock"]
    assert [sum(d >= b for b in g.DENSITY_BREAKS) for d in (0, 49.9, 50, 999, 2500)] == [
        0,
        0,
        1,
        2,
        4,
    ]


def test_main_writes_the_same_bytes_and_check_finds_stale_files(tmp_path):
    packs, out = tmp_path / "packs", tmp_path / "out"
    sample(packs)
    write_pack(packs, "PA", "42003", [feature("42003000100", [square(-80.0, 40.4, 0.01)])])
    assert g.main(["--packs", str(packs), "--out", str(out)]) == 0
    folder = out / g.FOLDER / "PA"
    assert sorted(p.name for p in folder.iterdir()) == ["42003.json", "42101.json", "index.json"]
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    assert index["counties"] == ["42003", "42101"] and index["tracts"] == 4
    assert index["source"] == "cb_2020_tract" and index["tolerance_deg"] == g.TOLERANCE
    first = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert g.main(["--packs", str(packs), "--out", str(out), "--check"]) == 0
    assert g.main(["--packs", str(packs), "--out", str(out)]) == 0
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first
    # A changed file and a county no longer in the pack are both stale; a rebuild fixes both.
    (folder / "42003.json").write_text("{}\n", encoding="utf-8")
    (folder / "42999.json").write_text("{}\n", encoding="utf-8")
    assert g.main(["--packs", str(packs), "--out", str(out), "--check"]) == 1
    assert g.main(["--packs", str(packs), "--out", str(out)]) == 0
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == first
    # No pack with tract outlines: nothing to check (2), nothing written (0).
    assert g.main(["--packs", str(tmp_path / "none"), "--out", str(out), "--check"]) == 2
    assert g.main(["--packs", str(tmp_path / "none"), "--out", str(out)]) == 0


def committed() -> dict[str, list[Path]]:
    return {
        p.parent.name: sorted(p.parent.glob("*.json"))
        for p in sorted(DATA.glob("tract-outlines/*/index.json"))
    }


def test_committed_outline_files_are_listed_well_formed_and_small():
    """Each committed state's folder: its index lists exactly its county files, all small."""
    states = committed()
    if not states:
        pytest.skip("no tract outlines in web/public/data")
    for st, files in states.items():
        index = json.loads((DATA / g.FOLDER / st / "index.json").read_text(encoding="utf-8"))
        assert index["format"] == g.FORMAT and index["state"] == st
        names = sorted(p.stem for p in files if p.name != "index.json")
        assert names == index["counties"], st
        texts = {p.name: p.read_text(encoding="utf-8") for p in files}
        assert g.gzip_size(texts) <= g.STATE_GZIP_BUDGET, st
        count = 0
        for name in names:
            doc = json.loads(texts[f"{name}.json"])
            assert doc["format"] == g.FORMAT and doc["state"] == st and doc["county"] == name
            assert all(
                geoid.startswith(name) and len(geoid) == 11 for geoid in doc["tracts"]["geoid"]
            )
            count += len(doc["tracts"]["geoid"])
        assert count == index["tracts"], st


def test_committed_outlines_equal_a_fresh_build_from_the_packs():
    """Where the packs are on this machine, the committed files are exactly what they build."""
    states = [st for st in committed() if (g.PACKS / st / "boundaries" / "tracts").is_dir()]
    if not states:
        pytest.skip("no state pack with tract outlines on this machine (make data builds them)")
    args = [a for st in states for a in ("--state", st)]
    assert g.main([*args, "--check"]) == 0
