"""Sunny-yard sample: the canopy window reader, the shadow sweep, yards, the sample and the records.

All offline: synthetic TIFFs, synthetic scenes and a synthetic tile layer set.
"""

from __future__ import annotations

import gzip
import json
import math

import numpy as np
import pytest

from visionhousing.context import sun_sources as ss
from visionhousing.data.sources.geotiff import Grid, write_geotiff


def _fetcher(data: bytes, log: list | None = None):
    def fetch(start: int, length: int) -> bytes:
        if log is not None:
            log.append((start, length))
        return data[start : start + length]

    return fetch


# ---------------------------------------------------------------- canopy window reader


@pytest.mark.parametrize("deflate", [False, True])
@pytest.mark.parametrize("tile", [16, None])
def test_window_reader_matches_the_array(deflate, tile):
    rng = np.random.default_rng(3)
    values = rng.integers(0, 40, size=(70, 53)).astype(np.uint8)
    data = write_geotiff(Grid(values, 1000.0, 2000.0, 1.2, 1.2), tile=tile, deflate=deflate)
    head = ss.read_tiff_header(_fetcher(data), first=64)
    assert (head.width, head.height) == (53, 70)
    assert head.tiled is bool(tile)
    assert head.x0 == 1000.0 and head.y0 == 2000.0 and head.dx == pytest.approx(1.2)
    for r0, c0, nr, nc in [(0, 0, 70, 53), (5, 7, 20, 30), (31, 15, 17, 2), (60, 40, 10, 13)]:
        win = ss.read_tiff_window(head, _fetcher(data), r0, c0, nr, nc)
        assert np.array_equal(win, values[r0 : r0 + nr, c0 : c0 + nc])


def test_window_outside_the_image_reads_as_fill():
    values = np.full((32, 32), 7, dtype=np.uint8)
    data = write_geotiff(Grid(values, 0.0, 0.0, 1.0, 1.0), tile=16, deflate=True)
    head = ss.read_tiff_header(_fetcher(data))
    win = ss.read_tiff_window(head, _fetcher(data), -4, 28, 8, 8, fill=0)
    assert win.shape == (8, 8)
    assert (win[:4] == 0).all() and (win[:, 4:] == 0).all()
    assert (win[4:, :4] == 7).all()


def test_window_reads_only_the_blocks_it_touches():
    values = np.arange(64 * 64, dtype=np.uint16).reshape(64, 64)
    data = write_geotiff(Grid(values, 0.0, 0.0, 1.0, 1.0), tile=16, deflate=True)
    head = ss.read_tiff_header(_fetcher(data))
    log: list = []
    win = ss.read_tiff_window(head, _fetcher(data, log), 18, 18, 10, 10)
    assert np.array_equal(win, values[18:28, 18:28])
    assert len(log) == 1  # one 16 x 16 block holds the whole window


def test_window_reader_refuses_a_predictor():
    values = np.zeros((16, 16), dtype=np.uint8)
    data = bytearray(write_geotiff(Grid(values, 0.0, 0.0, 1.0, 1.0), tile=16))
    # add a Predictor tag (317) = 2 by rewriting PhotometricInterpretation (262) in place
    i = bytes(data).find(bytes([0x06, 0x01, 3, 0]))  # tag 262, type SHORT
    data[i : i + 2] = (317).to_bytes(2, "little")
    data[i + 8 : i + 10] = (2).to_bytes(2, "little")
    with pytest.raises(ss.TiffWindowError, match="predictor"):
        ss.read_tiff_header(_fetcher(bytes(data)))


def test_mercator_round_trip_and_quadkey():
    x, y = ss.mercator(-75.19, 40.06)
    lon, lat = ss.inverse_mercator(x, y)
    assert float(lon) == pytest.approx(-75.19, abs=1e-9)
    assert float(lat) == pytest.approx(40.06, abs=1e-9)
    assert ss.ground_scale(60.0) == pytest.approx(2.0)
    assert ss.quadkey(0.0001, -0.0001, 1) == "3"
    assert ss.quadkey(-0.0001, 0.0001, 2) == "03"
    assert len(ss.quadkey(-75.19, 40.06, 10)) == 10


def test_reduce_microsoft_lines_keeps_centres_with_heights():
    lines = [
        json.dumps(
            {
                "type": "Feature",
                "properties": {"height": 6.0, "confidence": None},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]],
                },
            }
        ),
        json.dumps(
            {
                "type": "Feature",
                "properties": {"height": None},
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            }
        ),
        json.dumps({"type": "Feature", "properties": {"height": -1}, "geometry": None}),
        "",
    ]
    out = ss.reduce_ms_lines(
        gzip.decompress(gzip.compress("\n".join(lines).encode())).decode().splitlines()
    )
    assert out.shape == (1, 3)
    assert out[0].tolist() == [1.0, 1.0, 6.0]
    assert math.isfinite(out[0, 2])


# ---------------------------------------------------------------- the shadow sweep

from visionhousing.context import sun_yard as sy  # noqa: E402


def _scene(seed: int, n: int = 36) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    ground = rng.normal(0, 0.3, (n, n)).cumsum(axis=0) * 0.1
    surface = ground.copy()
    for _ in range(12):
        r, c = rng.integers(0, n - 4, 2)
        h, w = rng.integers(2, 6, 2)
        surface[r : r + h, c : c + w] = ground[r : r + h, c : c + w] + rng.uniform(3, 12)
    return surface, ground


@pytest.mark.parametrize("az", [0.0, 37.0, 90.0, 133.0, 180.0, 215.0, 270.0, 301.0, 350.0])
@pytest.mark.parametrize("alt", [8.0, 25.0, 55.0])
def test_sweep_equals_a_brute_force_march_on_the_same_lines(az, alt):
    surface, ground = _scene(int(az * 10 + alt))
    fast = sy.shadow_mask(surface, ground, 1.0, alt, az)
    slow = sy.march_mask(surface, ground, 1.0, alt, az)
    assert np.array_equal(fast, slow)


def test_pole_shadow_points_away_from_the_sun_with_length_h_over_tan_e():
    n = 121
    ground = np.zeros((n, n))
    surface = ground.copy()
    surface[100, 60] = 10.0  # a 10 m pole near the south edge
    for alt in (15.0, 30.0, 60.0):
        mask = sy.shadow_mask(surface, ground, 1.0, alt, 180.0)  # sun due south
        rows, cols = np.nonzero(mask)
        assert set(cols) == {60}
        assert rows.max() < 100  # shadow lies north of the pole
        length = 100 - rows.min()
        assert abs(length - 10.0 / math.tan(math.radians(alt))) <= 1.0


def test_flat_ground_casts_no_shadow_and_night_is_dark():
    flat = np.full((20, 20), 5.0)
    assert not sy.shadow_mask(flat, flat, 1.0, 10.0, 123.0).any()
    assert sy.shadow_mask(flat, flat, 1.0, -1.0, 123.0).all()


def test_rotating_scene_and_sun_rotates_the_mask():
    surface, ground = _scene(5)
    a = sy.shadow_mask(surface, ground, 1.0, 20.0, 180.0)
    # turn the scene 90 degrees clockwise: south becomes west
    b = sy.shadow_mask(np.rot90(surface, -1), np.rot90(ground, -1), 1.0, 20.0, 270.0)
    assert np.array_equal(np.rot90(a, -1), b)


def test_hours_add_up_and_far_low_sun_can_be_blocked():
    flat = np.zeros((10, 10))
    steps = [(12.0, 30.0, 180.0), (9.0, 5.0, 120.0), (15.0, 5.0, 240.0)]
    assert np.allclose(sy.hours_grid(flat, flat, 1.0, steps, 30), 1.5)
    assert np.allclose(sy.hours_grid(flat, flat, 1.0, steps, 30, blocked_below=10.0), 0.5)


def test_day_steps_at_the_equinox_last_about_twelve_hours():
    from datetime import date

    steps = sy.day_steps(date(2027, 3, 20), 40.0, -77.0, 30, 0.0)
    assert 23 <= len(steps) <= 25
    assert all(a >= 0 for _, a, _ in steps)
    noon = max(steps, key=lambda s: s[1])
    assert 170 < noon[2] < 190


# ---------------------------------------------------------------- yards and lots


def test_proxy_yards_go_to_the_nearest_building_within_the_distance():
    ids = np.full((11, 21), -1, dtype=np.int32)
    ids[5, 2] = 0
    ids[5, 18] = 1
    lab = sy.proxy_yards(ids, 3)
    assert lab[5, 2] == -1 and lab[5, 18] == -1
    assert lab[5, 5] == 0 and lab[5, 15] == 1
    assert lab[5, 10] == -1  # farther than 3 cells from both
    assert lab[2, 2] == 0


def test_touching_marks_attached_buildings():
    ids = np.full((5, 9), -1, dtype=np.int32)
    ids[1:4, 0:3] = 0
    ids[1:4, 3:5] = 1  # shares a wall with 0
    ids[1:4, 7:9] = 2  # stands alone
    assert sy.touching(ids, 4).tolist() == [True, True, False, False]


def test_lot_counts_half_the_yard_rule():
    lots = np.array([[0, 0, 1, 1], [0, 0, 1, 1]], dtype=np.int32)
    yard = np.ones_like(lots, dtype=bool)
    hours = np.array([[3.0, 3.0, 3.0, 0.0], [0.0, 1.0, 0.0, 0.0]])
    ok, sunny = sy.lot_counts(lots, yard, hours, 2.0, np.array([0, 1]), min_cells=4, half=0.5)
    assert ok.tolist() == [True, True]
    assert sunny.tolist() == [True, False]  # lot 0: 2 of 4 cells; lot 1: 1 of 4
    ok, _ = sy.lot_counts(lots, yard, hours, 2.0, np.array([0, 1]), min_cells=5, half=0.5)
    assert not ok.any()


# ---------------------------------------------------------------- one synthetic tile


def _square(x0, y0, w, h):
    return [np.array([[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h], [x0, y0]], float)]


def _cfg(**over):
    cfg = sy.yard_settings()
    cfg.update({"core_m": 40, "buffer_m": 20, "step_minutes": 60, **over})
    return cfg


def _layers(with_trees=False, with_lots=True):
    from visionhousing.features.planar import GridSpec

    n = 80
    grid = GridSpec(0.0, float(n), 1.0, n, n)  # map units = ground metres here
    ground = np.zeros((n, n), np.float32)
    canopy = np.zeros((n, n), np.float32)
    if with_trees:
        canopy[30:50, 20:60] = 15.0  # a wood across the middle, south of the north lots
    # two houses: one with a yard to the north of a tall wall, one in the open
    buildings = [_square(25, 50, 8, 8), _square(47, 50, 8, 8), _square(25, 40, 30, 2)]
    heights = np.array([[6, 7, 8], [6, 7, 8], [18, 20, 22]], float)
    sf = np.array([True, True, False])
    lots = [_square(22, 48, 14, 14), _square(44, 48, 14, 14)] if with_lots else None
    return sy.TileLayers(
        ground, canopy, buildings, heights, sf, lots, None, grid, 1.0, (20, 60, 20, 60)
    )


def test_measure_tile_counts_lots_and_orders_the_readings():
    res = sy.measure_tile(_layers(with_trees=True), _cfg(), 40.0, -77.0)
    assert res["lot_source"] == "lots"
    for day in sy.DAYS:
        row = res["days"][day]["lots"]["detached"]
        assert row["lots"] == 2 and row["measured"] == 2
        assert row["low"] <= row["central"] <= row["high"]
    # the low winter sun leaves fewer sunny yards than the equinox
    dec, mar = res["days"]["dec21"]["lots"]["detached"], res["days"]["mar20"]["lots"]["detached"]
    assert dec["high"] <= mar["high"] and dec["central"] <= mar["central"]


def test_trees_lower_the_central_reading_more_in_leaf():
    on = sy.measure_tile(_layers(with_trees=True), _cfg(), 40.0, -77.0)
    off = sy.measure_tile(_layers(with_trees=False), _cfg(), 40.0, -77.0)
    for day in sy.DAYS:
        a, b = on["days"][day]["lots"]["detached"], off["days"][day]["lots"]["detached"]
        assert a["central"] <= b["central"]
        assert a["high"] == b["high"]  # the high reading has no trees


def test_estimated_yards_when_no_lot_lines():
    res = sy.measure_tile(_layers(with_lots=False), _cfg(), 40.0, -77.0)
    assert res["lot_source"] == "estimate"
    assert "lots" not in res["days"]["mar20"]
    assert res["days"]["mar20"]["proxy"]["detached"]["lots"] == 2


def test_keep_flags_stays_in_memory_and_matches_counts():
    res = sy.measure_tile(_layers(), _cfg(), 40.0, -77.0, readings=("central",), keep_flags=True)
    ok, sunny = res["_flags"]["mar20"]
    assert ok.all()
    assert int(sunny.sum()) == res["days"]["mar20"]["lots"]["detached"]["central"]
    assert "low" not in res["days"]["mar20"]["lots"]["detached"]


# ---------------------------------------------------------------- sample, aggregation, records

import pandas as pd  # noqa: E402

from visionhousing.context.indicators import sun as sun_ind  # noqa: E402


def _pack(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    pd.DataFrame(
        {
            "geoid": ["42001000100", "42001000200", "42003000100"],
            "county": ["42001", "42001", "42003"],
            "area_type": ["urban", "urban", "rural"],
            "housing_units": [100, 100, 50],
            "units_1_detached": [20, 70, 40],
            "units_1_attached": [60, 10, 0],
        }
    ).to_csv(pack / "tracts.csv.gz", index=False)
    rows = []
    for t, lat in (("42001000100", 40.0), ("42001000200", 40.2), ("42003000100", 41.0)):
        for k in range(6):
            rows.append(
                {
                    "geoid": f"{t}{k:04d}",
                    "tract": t,
                    "housing_units": 10,
                    "land_area_m2": 1,
                    "lat": lat + k * 0.05,
                    "lon": -77.0,
                }
            )
    pd.DataFrame(rows).to_csv(pack / "blocks.csv.gz", index=False)
    return pack


def _result(source, shares):
    days = {}
    for day in sy.DAYS:
        kind = {}
        for k in ("lots", "proxy") if source == "lots" else ("proxy",):
            kind[k] = {
                t: {
                    "lots": 10,
                    "measured": 10,
                    "low": round(10 * s * 0.5),
                    "central": round(10 * s),
                    "high": 10,
                }
                for t, s in shares.items()
            }
        days[day] = kind
    return {"lot_source": source, "days": days, "canopy_share_core": 0.2}


def test_plan_is_seeded_and_extends_without_moving(tmp_path):
    pack = _pack(tmp_path)
    cfg = _cfg(core_m=400)
    a = sy.plan_sample("PA", cfg, pack=pack, per_stratum=2)
    b = sy.plan_sample("PA", cfg, pack=pack, per_stratum=3)
    assert a == sy.plan_sample("PA", cfg, pack=pack, per_stratum=2)
    assert [t["id"] for t in b if t["id"] in {x["id"] for x in a}] == [t["id"] for t in a]
    assert {t["stratum"] for t in b} == {"urban-attached", "urban-detached", "rural-detached"}


def test_aggregate_writes_modelled_shares_and_records(tmp_path):
    pack = _pack(tmp_path)
    work = tmp_path / "work"
    tiles = work / "PA" / "tiles"
    tiles.mkdir(parents=True)
    specs = [
        ("urban-attached", "lots", {"attached": 0.6, "detached": 0.8}),
        ("urban-attached", "lots", {"attached": 0.4, "detached": 0.8}),
        ("urban-detached", "estimate", {"attached": 0.5, "detached": 0.9}),
        ("rural-detached", "estimate", {"detached": 1.0}),
    ]
    for i, (stratum, source, shares) in enumerate(specs):
        t = {"id": f"PA-{i}", "state": "PA", "stratum": stratum, "result": _result(source, shares)}
        if "attached" not in shares:
            for day in sy.DAYS:
                for k in t["result"]["days"][day].values():
                    k["attached"] = {"lots": 0, "measured": 0, "low": 0, "central": 0, "high": 0}
        (tiles / f"PA-{i}.json").write_text(json.dumps(t))
    cfg = _cfg(min_lots_per_tile=5, min_tiles_to_report=1)
    cfg["bootstrap"] = {"draws": 200, "band": [0.05, 0.95]}
    root = tmp_path / "ctx"
    doc = sy.aggregate("PA", settings=cfg, work=work, pack=pack, root=root)
    assert (root / "PA" / sy.FILE_NAME).exists()
    assert doc["feeds_model"] is False and doc["sample"]["tiles"] == 4
    cell = doc["cells"]["urban-attached"]["days"]["mar20"]
    assert cell["low"] <= cell["value"] <= cell["high"]
    assert doc["cells"]["rural-attached"]["days"]["mar20"]["basis"].startswith("no tiles")
    for day in sy.DAYS:
        s = doc["state_share"][day]
        assert 0 <= s["low"] <= s["value"] <= s["high"] <= 1
    # tract values mix detached and attached shares by the tract's homes
    t1, t2 = doc["tracts"]["42001000100"]["mar20"], doc["tracts"]["42001000200"]["mar20"]
    assert t1["value"] != t2["value"]
    # the records follow the context contract
    from visionhousing.context.schema import check_row, load_registry

    reg = load_registry()
    ids = tuple(sun_ind.DAY_OF)
    rows = sun_ind.rows_from(doc, ids, reg.indicators[ids[0]].sources)
    assert len(rows.county) == 2 * 4 and len(rows.tract) == 3 * 4
    for r in rows.county + rows.tract:
        check_row(r, reg.indicators[r["indicator"]])
        assert r["basis"] == "modeled"


def test_missing_sample_is_not_built(tmp_path):
    from visionhousing.context.build import BuildInputs
    from visionhousing.context.schema import load_registry

    reg = load_registry()
    inputs = BuildInputs("VT", tmp_path, None, {}, reg)
    with pytest.raises(FileNotFoundError):
        sun_ind.build(inputs, tuple(sun_ind.DAY_OF), root=tmp_path)


# ---------------------------------------------------------------- more tiles, more states


def _big_pack(tmp_path, n_blocks=80):
    """Three tracts with many blocks about 1.1 km apart (more than a core), for long plans."""
    pack = _pack(tmp_path)
    rows = []
    for t, lat in (("42001000100", 40.0), ("42001000200", 40.0), ("42003000100", 41.0)):
        lon0 = {"42001000100": -77.0, "42001000200": -76.0, "42003000100": -77.0}[t]
        for k in range(n_blocks):
            rows.append(
                {
                    "geoid": f"{t}{k:04d}",
                    "tract": t,
                    "housing_units": 5 + k % 7,
                    "land_area_m2": 1,
                    "lat": lat + (k // 10) * 0.01,
                    "lon": lon0 + (k % 10) * 0.013,
                }
            )
    pd.DataFrame(rows).to_csv(pack / "blocks.csv.gz", index=False)
    return pack


def test_tiles_per_stratum_is_60_for_pa_and_ma_and_20_elsewhere():
    cfg = sy.yard_settings()
    assert sy.tiles_per_stratum(cfg, "PA") == 60 and sy.tiles_per_stratum(cfg, "MA") == 60
    assert sy.tiles_per_stratum(cfg, "VT") == 20 and sy.tiles_per_stratum(cfg, "WY") == 20
    assert sy.tiles_per_stratum({"tiles_per_stratum": 7}, "PA") == 7


def test_the_first_20_tiles_per_stratum_do_not_change_at_60(tmp_path):
    pack = _big_pack(tmp_path)
    cfg = _cfg(core_m=400)
    cfg["tiles_per_stratum"] = {"default": 20, "PA": 60}
    small = sy.plan_sample("PA", cfg, pack=pack, per_stratum=20)
    big = sy.plan_sample("PA", cfg, pack=pack)
    for stratum in {t["stratum"] for t in small}:
        a = [t for t in small if t["stratum"] == stratum]
        b = [t for t in big if t["stratum"] == stratum]
        assert len(a) == 20 and len(b) > 20
        assert b[:20] == a  # same ids, same blocks, same points, same order


def test_thin_strata_are_measured_first_in_seeded_order():
    tiles = [{"id": f"{s}-{k}", "stratum": s} for s in ("a", "b") for k in range(4)]
    done = {"a-0", "a-1", "a-2", "b-0"}
    order = [t["id"] for t in sy.thin_first(tiles, done) if t["id"] not in done]
    assert order == ["b-1", "b-2", "b-3", "a-3"]
    assert sorted(t["id"] for t in sy.thin_first(tiles, done)) == sorted(t["id"] for t in tiles)


def test_a_tile_without_1m_ground_is_recorded_as_failed_not_zero(tmp_path, monkeypatch):
    calls = []

    def share(client, grid, cell, cfg):
        calls.append(1)
        return 0.4

    monkeypatch.setattr(ss, "fine_ground_share", share)
    cfg = _cfg(use_ms_heights=False)
    tile = {
        "id": "WY-rural-detached-001",
        "state": "WY",
        "stratum": "rural-detached",
        "lon": -107.0,
        "lat": 43.0,
        "county": "56025",
        "tract": "56025000100",
        "block": "x",
    }
    work = tmp_path / "WY" / "tiles"
    done, failed = ss.run_tiles([tile], cfg, work=work, raw=tmp_path / "raw", client=object())
    assert (done, failed) == (0, 1)
    doc = json.loads((work / "WY-rural-detached-001.json").read_text())
    assert doc["failed"] == "no 1 m ground elevation" and "result" not in doc
    assert doc["ground_1m_share"] == 0.4
    # never tried again
    assert ss.run_tiles([tile], cfg, work=work, raw=tmp_path / "raw", client=object()) == (0, 0)
    assert len(calls) == 1


def _write_tiles(work, state, specs):
    tiles = work / state / "tiles"
    tiles.mkdir(parents=True, exist_ok=True)
    for i, (stratum, source, shares) in enumerate(specs):
        t = {
            "id": f"{state}-{i}",
            "state": state,
            "stratum": stratum,
            "result": _result(source, shares),
        }
        for day in sy.DAYS:
            for k in t["result"]["days"][day].values():
                for b in sy.TYPES:
                    if b not in shares:
                        k[b] = {"lots": 0, "measured": 0, "low": 0, "central": 0, "high": 0}
        (tiles / f"{state}-{i}.json").write_text(json.dumps(t))
    (tiles / f"{state}-failed.json").write_text(
        json.dumps(
            {
                "id": f"{state}-failed",
                "stratum": "rural-detached",
                "failed": "no 1 m ground elevation",
                "ground_1m_share": 0.1,
            }
        )
    )


def test_a_thin_stratum_borrows_or_is_left_out_by_the_setting(tmp_path):
    pack = _pack(tmp_path)
    work = tmp_path / "work"
    specs = [("urban-detached", "estimate", {"detached": 0.9})] * 3 + [
        ("urban-attached", "estimate", {"attached": 0.5, "detached": 0.8}),
        ("rural-detached", "estimate", {"detached": 1.0}),
    ]
    _write_tiles(work, "PA", specs)
    cfg = _cfg(min_lots_per_tile=5, min_tiles_to_report=3)
    cfg["bootstrap"] = {"draws": 100, "band": [0.05, 0.95]}
    doc = sy.aggregate("PA", settings=cfg, work=work, pack=pack, root=tmp_path / "ctx")
    cells = doc["cells"]
    assert cells["urban-detached"]["days"]["mar20"]["tiles"] == 4
    assert cells["urban-attached"]["days"]["mar20"]["basis"].startswith("too few tiles (1)")
    assert cells["rural-detached"]["too_few_tiles"]["mar20"] == 1
    assert "mar20" not in cells["rural-detached"]["days"]  # left out, never zero
    assert "mar20" not in doc["tracts"]["42003000100"]
    assert doc["counties"]["42001"]["mar20"]["coverage"] == 1.0
    assert doc["state_share"]["mar20"]["coverage"] < 1.0
    ids = tuple(sun_ind.DAY_OF)
    from visionhousing.context.schema import check_row, load_registry

    reg = load_registry()
    rows = {
        r["geoid"]: r for r in sun_ind.rows_from(doc, ids[:1], reg.indicators[ids[0]].sources).tract
    }
    assert rows["42001000100"]["thin"] == 1 and rows["42001000200"]["thin"] == 0
    assert rows["42003000100"]["value"] is None and rows["42003000100"]["value_state"] == "missing"
    # a place mostly in thin strata gets no value: the state here has rural homes left out
    cov = doc["state_share"]["mar20"]["coverage"]
    doc["thin_rule"]["min_coverage_to_report"] = cov + 0.01
    st = sun_ind._row(ids[0], "state", "42", doc["state_share"], ["usa_structures"], doc)
    assert st["value"] is None and st["value_state"] == "missing" and st["coverage"] == cov
    for r in rows.values():
        check_row(r, reg.indicators[r["indicator"]])
    assert "at least 3 sampled tiles" in " ".join(doc["thin_rule"]["words"].split())


def test_failures_are_reported_per_stratum_and_a_borrowed_correction_is_labelled(tmp_path):
    pack = _pack(tmp_path)
    work = tmp_path / "work"
    # real-lot tiles in PA give the correction; VT has estimated yards only
    _write_tiles(work, "PA", [("urban-attached", "lots", {"attached": 0.6, "detached": 0.8})])
    _write_tiles(work, "VT", [("urban-detached", "estimate", {"detached": 0.9})] * 2)
    cfg = _cfg(min_lots_per_tile=5, min_tiles_to_report=1, core_m=400)
    cfg["bootstrap"] = {"draws": 100, "band": [0.05, 0.95]}
    cfg["tiles_per_stratum"] = {"default": 2}
    doc = sy.aggregate("VT", settings=cfg, work=work, pack=pack, root=tmp_path / "ctx")
    corr = doc["yard_estimate_correction"]
    assert corr["borrowed"] is True and corr["from_states"] == ["PA", "MA"]
    assert "Borrowed" in corr["words"]
    per = doc["sample"]["per_stratum"]
    assert set(per) == {"urban-attached", "urban-detached", "rural-detached"}
    assert all(
        r["planned"]
        == r["measured"] + r["failed_no_1m_ground"] + r["failed_fetch"] + r["not_tried"]
        for r in per.values()
    )
    ids = tuple(sun_ind.DAY_OF)
    from visionhousing.context.schema import load_registry

    reg = load_registry()
    rows = sun_ind.rows_from(doc, ids, reg.indicators[ids[0]].sources)
    assert {r["label"] for r in rows.tract if r["value"] is not None} == {"assumed"}
    pa = sy.aggregate("PA", settings=cfg, work=work, pack=pack, root=tmp_path / "ctx")
    assert pa["yard_estimate_correction"]["borrowed"] is False


def test_precheck_saves_failed_tiles_and_notes_the_rest(tmp_path, monkeypatch):
    shares = {"a": 0.2, "b": 1.0}
    monkeypatch.setattr(ss, "fine_ground_share", lambda c, g, cell, cfg: shares[cur[0]])
    cur = [""]
    cfg = _cfg(use_ms_heights=False)
    tiles = [
        {"id": k, "state": "VT", "stratum": "rural-detached", "lon": -72.6, "lat": 44.3}
        for k in ("a", "b")
    ]
    work = tmp_path / "tiles"
    for t in tiles:
        cur[0] = t["id"]
        ss.precheck_tiles([t], cfg, work=work, client=object())
    assert json.loads((work / "a.json").read_text())["failed"] == "no 1 m ground elevation"
    assert not (work / "b.json").exists()
    assert ss._read_checks(work) == {"b": 1.0}
    # measuring uses the noted share and asks no more
    monkeypatch.setattr(ss, "fine_ground_share", lambda *a: pytest.fail("asked again"))
    seen = {}

    def layers(client, tile, cfg, ms):
        seen.update(tile)
        raise RuntimeError("stop here")

    monkeypatch.setattr(ss, "build_layers", layers)
    ss.run_tiles(tiles, cfg, work=work, raw=tmp_path / "raw", client=object())
    assert seen["ground_1m_share"] == 1.0
