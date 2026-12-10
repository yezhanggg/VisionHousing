"""The map's state focus and motion (web/js/ui/map-motion.js), run in Node.

- The state's outline is built from the county outlines alone: on county squares that share
  their edges it is exactly the outer edge (one ring, no crossing); two counties whose corners
  part by about 50 m leave no needle into the state; an island stays a ring of its own; a gap
  between counties inside the state is not cut out of it.
- On every exported state's outlines (web/public/data/ST/outlines.json, when present) every ring
  is closed and never crosses itself, and where the counties meet edge to edge the rings cover
  the counties' area and every county lies inside one of them.
- The pulse rule: class steps are counted only between two classes of one scale that both carry
  a figure (a move from "no reform on", or to another measure, is not a step); the counties that
  moved the most steps pulse; the wave runs west to east.
- The drawn-on outline's gradient stops always rise; the first state's pulled-back camera keeps
  the state's middle where the fitted view puts it.
- The light-up starts from the level the counties were held at: by default faint, and on the
  first state the still drawing's level (SIL_FILL over the map's full fill), so the map takes
  over from the drawing without dimming; it always ends at full fill.

Needs Node on the PATH (the web build needs it anyway); no browser.
"""

from __future__ import annotations

import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
NODE_SCRIPT = ROOT / "tests" / "js" / "map_motion.mjs"


def run(jobs: list[dict]) -> list:
    node = shutil.which("node")
    assert node, "node not found: install Node 22.12+ and run make setup"
    if not (ROOT / "web" / "node_modules").exists():
        pytest.skip("web packages missing: run make setup")
    done = subprocess.run(  # noqa: S603 (fixed command)
        [node, str(NODE_SCRIPT)],
        input=json.dumps(jobs), capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def square(x: float, y: float, w: float, h: float) -> list[list[float]]:
    """A counter-clockwise ring (as the exported outlines are)."""
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]


def fc(*rings: list[list[float]]) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": {"geoid": f"990{i:02d}"},
             "geometry": {"type": "Polygon", "coordinates": [r]}}
            for i, r in enumerate(rings)
        ],
    }  # fmt: skip


def grid(nx: int, ny: int, x0: float = -80.0, y0: float = 40.0, s: float = 0.5) -> list:
    return [square(x0 + i * s, y0 + j * s, s, s) for i in range(nx) for j in range(ny)]


def test_shared_edges_give_the_outer_edge_only():
    (out,) = run([{"op": "rings", "fc": fc(*grid(3, 3))}])
    assert len(out["rings"]) == 1, out["rings"]
    ring = out["rings"][0]
    assert ring["closed"] and ring["crossings"] == 0
    assert abs(ring["area"] - 2.25) < 1e-9
    assert abs(out["cover"] - 2.25) < 1e-9
    # Only points on the square's edge (no inner county corner).
    for x, y in ring["coords"]:
        assert x in (-80.0, -78.5) or y in (40.0, 41.5), (x, y)


def test_corners_that_part_by_50_m_leave_no_needle():
    a = square(0.0, 0.0, 1.0, 1.0)
    b = [[1.0005, 0.0], [2.0, 0.0], [2.0, 1.0], [1.0, 1.0], [1.0005, 0.0]]
    (out,) = run([{"op": "rings", "fc": fc(a, b)}])
    assert len(out["rings"]) == 1, out["rings"]
    ring = out["rings"][0]
    assert ring["crossings"] == 0
    inner = [(x, y) for x, y in ring["coords"] if 0.5 < x < 1.5 and 0.01 < y < 0.99]
    assert inner == [], inner


def test_an_island_stays_and_an_inner_gap_is_not_cut_out():
    cells = grid(3, 3, 0.0, 0.0, 1.0)
    # The middle county shrinks a little: a thin gap rings it inside the state.
    cells[4] = square(1.001, 1.001, 0.998, 0.998)
    island = square(5.0, 5.0, 0.3, 0.3)
    (out,) = run([{"op": "rings", "fc": fc(*cells, island)}])
    areas = sorted(round(r["area"], 6) for r in out["rings"])
    assert areas == [0.09, 9.0], areas
    assert all(r["closed"] and r["crossings"] == 0 for r in out["rings"])


def even_odd(pt: tuple[float, float], ring: list[list[float]]) -> bool:
    x, y = pt
    yes = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            yes = not yes
        j = i
    return yes


def inner_point(ring: list[list[float]]) -> tuple[float, float]:
    ys = [p[1] for p in ring]
    y = (min(ys) + max(ys)) / 2 + (max(ys) - min(ys)) * 1e-7
    xs = sorted(
        a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        for a, b in itertools.pairwise(ring)
        if (a[1] > y) != (b[1] > y)
    )
    return ((xs[0] + xs[1]) / 2, y)


EXPORTED = sorted(p.parent.name for p in DATA.glob("*/outlines.json"))


@pytest.mark.parametrize("st", EXPORTED or ["none"])
def test_every_exported_state_has_a_clean_outline(st):
    if st == "none":
        pytest.skip("no exported outlines in web/public/data")
    outlines = json.loads((DATA / st / "outlines.json").read_text(encoding="utf-8"))
    job = {"op": "rings", "fc": outlines}
    (out,) = run([job])
    rings = out["rings"]
    assert rings, st
    for r in rings:
        assert r["closed"] and r["crossings"] == 0 and r["area"] > 0, (st, r["points"])
    got = sum(r["area"] for r in rings)
    if abs(got - out["cover"]) / out["cover"] >= 0.003:
        # Some borders do not meet: the browser traces this state's outline from a drawing of
        # its counties instead (it needs a canvas, so it is checked in the browser tests).
        pytest.skip(f"{st}: borders do not meet edge to edge; traced in the browser")
    # Every county (each part bigger than a speck) lies inside one of the rings.
    for f in outlines["features"]:
        g = f.get("geometry") or {}
        polys = [g["coordinates"]] if g.get("type") == "Polygon" else g.get("coordinates", [])
        for poly in polys:
            outer = poly[0]
            if abs(area(outer)) < 1e-4:
                continue
            pt = inner_point(outer)
            assert any(even_odd(pt, r["coords"]) for r in rings), (st, f["properties"].get("name"))


def area(ring: list[list[float]]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in itertools.pairwise(ring)) / 2


def test_steps_count_within_one_scale_only():
    pairs = [
        ["little", "a_lot"], ["a_lot", "q2"], ["q1", "q3"], ["none", "a_lot"],
        ["nodata", "q2"], ["pd_b2", "pd_a1"], ["some", "some"], ["cov_thin", "cov_good"],
    ]  # fmt: skip
    (out,) = run([{"op": "steps", "pairs": pairs}])
    assert out == [2, 0, 2, 0, 0, 3, 0, 2]


def test_the_counties_that_moved_most_pulse_and_the_wave_runs_west_to_east():
    boxes = {k: [[2 * i, 0], [2 * i + 1, 1]] for i, k in enumerate("abcd")}
    before = {"a": "little", "b": "some", "c": "none", "d": "some"}
    nxt = {"a": "a_lot", "b": "a_lot", "c": "a_lot", "d": "some"}
    (out,) = run([{"op": "changes", "before": before, "next": nxt, "boxes": boxes}])
    by = {c["id"]: c for c in out}
    assert set(by) == {"a", "b", "c"}  # d did not change
    assert by["a"]["steps"] == 2 and by["a"]["pulse"] is True
    assert by["b"]["steps"] == 1 and by["b"]["pulse"] is False
    assert by["c"]["steps"] == 0 and by["c"]["pulse"] is False  # the map appearing
    assert by["a"]["x"] == 0 and by["c"]["x"] == 1 and 0 < by["b"]["x"] < 1


def test_the_drawn_outline_stops_rise_and_the_pulled_back_camera_keeps_the_middle():
    ps = [0, 0.001, 0.01, 0.05, 0.08, 0.1, 0.3, 0.5, 0.97, 0.99, 0.9999, 1]
    drawn, pulled = run([
        {"op": "drawn", "ps": ps},
        {"op": "pulled", "cam": {"zoom": 7.2}, "box": [[-80.5, 39.7], [-74.7, 42.3]],
         "padding": {"top": 50, "bottom": 50, "left": 300, "right": 300}, "dz": 0.75},
    ])  # fmt: skip
    assert all(drawn), list(zip(ps, drawn, strict=True))
    assert abs(pulled["zoom"] - 6.45) < 1e-9
    # Symmetric padding: the camera's middle is the box's middle (longitude exactly).
    assert abs(pulled["center"][0] - (-80.5 + -74.7) / 2) < 1e-9
    assert 39.7 < pulled["center"][1] < 42.3


def test_the_light_up_starts_from_the_level_the_counties_were_held_at():
    default, first = run([{"op": "lit", "from": None}, {"op": "lit", "from": 0.16 / 0.92}])
    assert default["unlit"] == {"a": 0.04, "b": 0.04}
    assert default["first"] == {"a": 0.04, "b": 0.04}
    assert first["sil"] == 0.16
    level = first["sil"] / 0.92
    for k in (first["unlit"], first["first"]):
        assert all(abs(v - level) < 1e-12 for v in k.values()), k
    assert default["end"] == first["end"] == {"a": 1, "b": 1}
