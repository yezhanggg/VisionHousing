"""Tests for the sun-geometry context table (src/visionhousing/context/sun_geometry.py).

Reference values are published worked examples, typed here as test fixtures:

- Meeus, *Astronomical Algorithms* (2nd ed., 1998), Example 25.a: the Sun on
  1992 October 13 at 0h TD (JDE 2448908.5) by the low-accuracy method, the
  same series NOAA's solar calculator uses: apparent longitude 199.90895 deg,
  corrected obliquity 23.43999 deg, right ascension 198.38083 deg,
  declination -7.78507 deg. Example 28.b gives the equation of time for the
  same instant: +13 min 42.7 s.
- Reda and Andreas, *Solar Position Algorithm for Solar Radiation
  Applications*, NREL/TP-560-34302 (2003, revised 2008), the worked example in
  its appendix: 2003 October 17, 12:30:30 local time, time zone -7, latitude
  39.742476, longitude -105.1786: topocentric zenith 50.11162 deg, azimuth
  194.34024 deg, geocentric declination -9.31434 deg, equation of time
  14.641503 min. That algorithm is more exact and uses local pressure and
  temperature, so the tolerance here is a few hundredths of a degree.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime

import numpy as np
import pytest

from visionhousing.context import sun_geometry as g

TESTLAND = g.TESTLAND_PACK


def test_meeus_example_25a_low_accuracy_sun():
    lam, eps, ra, dec, eot = g._sun_core(2448908.5)
    assert float(lam) == pytest.approx(199.90895, abs=2e-4)
    assert float(eps) == pytest.approx(23.43999, abs=2e-4)
    assert float(ra) == pytest.approx(198.38083, abs=2e-4)
    assert float(dec) == pytest.approx(-7.78507, abs=2e-4)
    assert float(eot) == pytest.approx(13 + 42.7 / 60, abs=0.02)


def test_nrel_spa_worked_example():
    jd = g.julian_day(datetime(2003, 10, 17, 19, 30, 30))  # 12:30:30 at UTC-7
    assert jd == pytest.approx(2452930.312847, abs=1e-6)
    p = g.sun_position(jd, 39.742476, -105.1786)
    assert 90.0 - float(p.altitude) == pytest.approx(50.11162, abs=0.02)
    assert float(p.azimuth) == pytest.approx(194.34024, abs=0.02)
    assert float(p.declination) == pytest.approx(-9.31434, abs=0.01)
    assert float(p.eot_min) == pytest.approx(14.641503, abs=0.02)


@pytest.mark.parametrize("lat", [30.0, 40.0, 44.5])
@pytest.mark.parametrize("day", [date(2027, 12, 21), date(2027, 3, 20), date(2027, 6, 21)])
def test_noon_altitude_is_90_minus_latitude_plus_declination(lat, day):
    t = g.day_track(day, lat, -77.0, [12.0], refract=False)
    assert float(t.altitude[0]) == pytest.approx(90.0 - lat + float(t.declination[0]), abs=1e-6)
    assert float(t.azimuth[0]) == pytest.approx(180.0, abs=1e-6)


def test_solstice_declinations_and_symmetry():
    dec_dec = float(g.day_track(date(2027, 12, 21), 40, -77, [12.0]).declination[0])
    dec_jun = float(g.day_track(date(2027, 6, 21), 40, -77, [12.0]).declination[0])
    assert dec_dec == pytest.approx(-23.44, abs=0.02)
    assert dec_jun == pytest.approx(23.44, abs=0.02)
    # At a solstice the declination hardly moves within a day: morning mirrors afternoon.
    t = g.day_track(date(2027, 6, 21), 40.0, -77.0, [9.0, 15.0], refract=False)
    assert float(t.altitude[0]) == pytest.approx(float(t.altitude[1]), abs=0.01)
    assert float(t.azimuth[0]) + float(t.azimuth[1]) == pytest.approx(360.0, abs=0.01)


def test_refraction_is_small_high_up_and_about_half_a_degree_at_the_horizon():
    assert float(g.refraction(90.0)) == 0.0
    assert float(g.refraction(45.0)) == pytest.approx(58.1 / 3600, abs=2e-4)
    assert 0.45 < float(g.refraction(0.0)) < 0.5


@pytest.mark.parametrize("alt", [5.0, 26.6, 45.0, 73.4])
def test_shadow_length_is_height_over_tan_altitude(alt):
    assert g.shadow_length(4.5, alt) == pytest.approx(4.5 / math.tan(math.radians(alt)))
    assert g.shadow_length(1.0, 45.0) == pytest.approx(1.0)
    assert g.shadow_length(4.5, 0.0) == math.inf


def test_hours_with_sun_and_lost_by_hand():
    track = g.day_track(date(2027, 3, 20), 40.0, -77.0, g._steps({"start": 9, "end": 15}, 1.0))
    assert g.hours_with_sun(track, 0.0, 1.0) == pytest.approx(6.0)
    # Noon altitude about 50 deg: tan(50) = 1.19, so a 4.5 m wall shades a point
    # 3 m north (needs 56.3 deg) all window, and no point 15 m north (needs 16.7 deg).
    assert g.hours_lost(track, 0.0, 1.0, 4.5, 3.0) == pytest.approx(6.0)
    assert g.hours_lost(track, 0.0, 1.0, 4.5, 15.0) == 0.0
    # At an equinox the sun's angle seen across an east-west wall stays 90 - latitude
    # all day, so a point is shaded all window or never; December varies.
    track = g.day_track(date(2027, 12, 21), 40.0, -77.0, g._steps({"start": 9, "end": 15}, 1.0))
    mid = g.hours_lost(track, 0.0, 1.0, 4.5, 10.0)
    assert 0.0 < mid < 6.0
    # By hand: blocked while tan(alt) < 4.5 cos(gamma) / 4 at each step.
    gam = np.radians(track.azimuth - 180)
    by_hand = np.count_nonzero(np.tan(np.radians(track.altitude)) < 4.5 * np.cos(gam) / 10) / 60
    assert mid == pytest.approx(by_hand)


def test_weighted_quantile():
    assert g.weighted_quantile([1, 2, 3], [1, 1, 1], 0.5) == pytest.approx(2.0)
    assert g.weighted_quantile([1, 2, 3], [0, 0, 5], 0.1) == pytest.approx(3.0)


def test_testland_table_records(tmp_path):
    table = g.build_table("TL", pack=TESTLAND)
    s = g.load_sun_settings()
    assert table["feeds_model"] is False and table["badge"].startswith("Context")
    lats = [p["lat"] for p in table["places"].values()]
    assert lats == sorted(lats)
    by_id = {r["id"]: r for r in table["records"]}
    n_days, n_b = len(s["days"]), len(s["buildings"])
    n_thr, n_d = len(s["min_altitudes_deg"]), len(s["north_distances_m"])
    per_place = n_days * (2 + n_b + n_thr * (1 + n_b * n_d))
    assert len(by_id) == len(table["records"]) == 3 * per_place
    for pname in table["places"]:
        for dname in s["days"]:
            base = f"context.sun.TL.{pname}.{dname}"
            alt = by_id[f"{base}.noon_altitude"]["value"]
            per_m = by_id[f"{base}.shadow_per_m"]["value"]
            assert per_m == pytest.approx(1 / math.tan(math.radians(alt)), rel=1e-3)
            for bname, b in s["buildings"].items():
                rec = by_id[f"{base}.{bname}.noon_shadow"]
                assert rec["value"] == pytest.approx(b["height_m"] * per_m, abs=0.01)
                assert rec["formula"].endswith(f"= {rec['value']:.2f} m")
    path = g.write("TL", tmp_path, pack=TESTLAND)
    assert path == tmp_path / "TL" / "sun_geometry.json"
    assert json.loads(path.read_text(encoding="utf-8")) == table


def test_cli_writes_the_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(g, "pack_folder", lambda state: TESTLAND)
    args = argparse.Namespace(state="tl", root=tmp_path)
    assert g.command(args) == 0
    assert (tmp_path / "TL" / "sun_geometry.json").exists()
    assert "middle" in capsys.readouterr().out


def test_cli_without_a_pack_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(g, "pack_folder", lambda state: tmp_path / "nothing")
    assert g.command(argparse.Namespace(state="PA", root=tmp_path)) == 1
    assert "build the state pack first" in capsys.readouterr().out


def test_main_parser_knows_the_command():
    from visionhousing import cli

    args = cli.build_parser().parse_args(["context-sun-geometry", "--state", "VT"])
    assert args.command == "context-sun-geometry" and args.state == "VT"
