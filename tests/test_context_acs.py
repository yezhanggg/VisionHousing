"""Tests for the state context layer's ACS reader (``visionhousing.context.indicators.acs``).

Three kinds of input, all offline:

- a recorded small reply: three Wyoming counties and their tracts, cut from a
  real Census Data API reply (``tests/fixtures/context_acs/``, written by
  ``python -m visionhousing.context.indicators.acs record-fixture``);
- replies made here from Testland's tracts, with the edge cases planted
  (codes, open-interval medians, tiny and empty places);
- a fake API client for the fetch step.
"""

from __future__ import annotations

import ast
import csv
import gzip
import json
import math
import random
from pathlib import Path

import pytest
import yaml

from visionhousing.context import build as cb
from visionhousing.context.indicators import acs
from visionhousing.context.schema import REGISTRY_PATH, check_row, load_registry, load_settings

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
RECORDED = FIXTURES / acs.FOLDER
TESTLAND = FIXTURES / "testland"
COUNTIES = ("56027", "56035", "56039")


def _rows(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _by(rows, ident, geoid):
    hits = [r for r in rows if r["indicator"] == ident and r["geoid"] == geoid]
    assert len(hits) == 1, (ident, geoid)
    return hits[0]


def _acs_registry(folder: Path) -> Path:
    """The real registry cut to this module's entries, so other items' builders stay out."""
    data = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    data["indicators"] = [i for i in data["indicators"] if i["id"] in acs.INDICATORS]
    path = Path(folder) / "acs_indicators.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def _ours(missing: list[dict]) -> list[dict]:
    """The entries of a manifest's not-built list that this module owns (other items build too)."""
    return [m for m in missing if m["id"] in acs.INDICATORS]


# ---------------------------------------------------------------- cells and margins


def test_codes_become_blanks_never_zeros():
    assert acs.parse_moe("-555555555") == 0.0  # controlled estimate: no sampling error
    assert acs.parse_moe("-222222222") is None
    assert acs.parse_moe("-333333333") is None
    assert acs.parse_moe(None) is None
    assert acs.parse_moe("12") == 12.0
    assert acs.parse_cell("-666666666", "-222222222").flag == "missing"
    assert acs.parse_cell(None).value is None
    top = acs.parse_cell("2000001", "-333333333", "2,000,000+")
    assert (top.value, top.moe, top.flag) == (2000001.0, None, "top")
    bottom = acs.parse_cell("9999", "-333333333", "9,999-")
    assert bottom.flag == "bottom"
    assert acs.parse_cell("150000", "9000", "-").flag == ""  # a lone "-" is not an interval


def test_derived_margins_follow_the_bureau_formulas():
    assert acs.sum_moe([3, 4]) == pytest.approx(5)
    assert acs.sum_moe([3, None]) is None
    # proportion: sqrt(MOE_x^2 - p^2 MOE_y^2) / y
    assert acs.proportion_moe(20, 6, 100, 10) == pytest.approx(math.sqrt(36 - 0.04 * 100) / 100)
    # negative under the root -> ratio formula
    x, mx, y, my = 90, 5, 100, 40
    assert acs.proportion_moe(x, mx, y, my) == pytest.approx(acs.ratio_moe(x, mx, y, my))
    assert acs.ratio_moe(50, 5, 100, 10) == pytest.approx(math.sqrt(25 + 0.25 * 100) / 100)
    assert acs.diff_moe(0.03, 0.04) == pytest.approx(0.05)
    assert acs.ratio_moe(1, 1, 0, 1) is None


# ---------------------------------------------------------------- the registry


def test_registry_entries_match_the_module_and_never_feed_the_model():
    reg = load_registry(REGISTRY_PATH)
    mine = {i.id: i for i in reg if i.module == "visionhousing.context.indicators.acs"}
    assert set(mine) == set(acs.INDICATORS)
    for ind in mine.values():
        assert ind.feeds_model is False
        assert set(ind.sources) <= set(acs.SOURCES.values())
    yield_ = mine["acs_gross_rent_yield"]
    assert yield_.title == "Gross rent yield" and yield_.label == "proxy"
    assert yield_.caveat.startswith("Not a cap rate:")
    assert "cap rate" not in (yield_.title + yield_.what + yield_.formula).lower()
    assert mine["acs_home_value_to_family_income"].title == "Home value to family income"
    assert "tract" not in mine["acs_renter_one_unit_share_change"].levels


def test_module_reads_nothing_from_the_model():
    tree = ast.parse(Path(acs.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    model = ("engine", "scenarios", "baseline", "sensitivity", "ledger", "proforma", "law")
    assert not [n for n in names if any(n.startswith(f"visionhousing.{m}") for m in model)]


# ---------------------------------------------------------------- recorded reply


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    out = tmp_path_factory.mktemp("ctx")
    manifest = cb.build("WY", raw=FIXTURES, root=out, registry_path=_acs_registry(out))
    return manifest, out / "WY"


def test_recorded_reply_builds_every_indicator(recorded):
    manifest, folder = recorded
    assert set(acs.INDICATORS) <= set(manifest["indicators"])
    assert not _ours(manifest["missing"])
    assert manifest["feeds_model"] is False
    counties = {r["geoid"] for r in _rows(folder / "context_county.csv.gz")}
    assert counties == set(COUNTIES)


def test_county_values_equal_the_published_cells(recorded):
    _, folder = recorded
    rows = _rows(folder / "context_county.csv.gz")
    cells = acs.load_level(RECORDED, acs.VINTAGE, "56", "county")
    for geoid in COUNTIES:
        rec = cells[geoid]
        e = lambda v, rec=rec: float(rec[f"{v}E"])  # noqa: E731
        for ident, var in [
            ("acs_median_home_value", "B25077_001"),
            ("acs_median_family_income", "B19113_001"),
            ("acs_median_household_income", "B19013_001"),
            ("acs_median_gross_rent", "B25064_001"),
        ]:
            row = _by(rows, ident, geoid)
            assert float(row["value"]) == e(var)
            assert float(row["moe"]) == float(rec[f"{var}M"])
        renters = e("B25032_014") + e("B25032_015")
        one_unit = renters + e("B25032_003") + e("B25032_004")
        assert float(_by(rows, "acs_renter_one_unit_homes", geoid)["value"]) == renters
        share = _by(rows, "acs_renter_one_unit_share", geoid)
        assert float(share["value"]) == pytest.approx(renters / one_unit, abs=1e-6)
        assert int(share["n"]) == round(one_unit)
        ratio = _by(rows, "acs_home_value_to_family_income", geoid)
        assert float(ratio["value"]) == pytest.approx(e("B25077_001") / e("B19113_001"), abs=1e-6)
        gry = _by(rows, "acs_gross_rent_yield", geoid)
        assert gry["label"] == "proxy"
        assert float(gry["value"]) == pytest.approx(
            12 * e("B25064_001") / e("B25077_001"), abs=1e-6
        )
        seasonal = _by(rows, "acs_seasonal_vacant_share", geoid)
        assert float(seasonal["value"]) == pytest.approx(
            e("B25004_006") / e("B25002_001"), abs=1e-6
        )
        assert _by(rows, "acs_renter_one_unit_share_change", geoid)["period"] == acs.CHANGE_PERIOD


def test_tract_counts_add_up_to_their_county():
    gaps = acs.reconcile(RECORDED, "56")
    assert gaps and set(gaps.values()) == {0.0}
    tracts = acs.load_level(RECORDED, acs.VINTAGE, "56", "tract")
    assert {g[:5] for g in tracts} == set(COUNTIES)


def test_top_coded_medians_are_marked_and_kept_out_of_ratios(recorded):
    _, folder = recorded
    rows = _rows(folder / "context_tract.csv.gz")
    tracts = acs.load_level(RECORDED, acs.VINTAGE, "56", "tract")
    top = [g for g, r in tracts.items() if str(r.get("B25077_001EA") or "").endswith("+")]
    assert top, "the recorded reply should hold a top-coded home value"
    for g in top:
        value = _by(rows, "acs_median_home_value", g)
        if value["value_state"] == "observed":
            assert value["label"] == "at_least" and value["moe"] == ""
        assert _by(rows, "acs_gross_rent_yield", g)["value"] == ""  # direction unknown
        ratio = _by(rows, "acs_home_value_to_family_income", g)
        if ratio["value_state"] == "observed":
            assert ratio["label"] == "at_least"


def test_every_written_row_keeps_the_contract(recorded):
    _, folder = recorded
    reg = load_registry(REGISTRY_PATH)
    for name, level in (("context_county.csv.gz", "county"), ("context_tract.csv.gz", "tract")):
        for r in _rows(folder / name):
            assert r["level"] == level
            check_row(dict(r), reg.indicators[r["indicator"]])
            if r["value"] and r["low"]:
                assert float(r["low"]) >= 0 or r["indicator"].endswith("_change")
            if r["indicator"].endswith("_share") and r["high"]:
                assert float(r["high"]) <= 1


# ---------------------------------------------------------------- Testland replies


def _testland_replies(raw: Path) -> None:
    """Write API-style replies for Testland, built from its tracts, with edge cases planted."""
    rng = random.Random(20261127)  # noqa: S311 - a reproducible test input
    with (TESTLAND / "tracts.csv").open(encoding="utf-8", newline="") as fh:
        tracts = list(csv.DictReader(fh))
    variables = acs.variables(acs.VINTAGE)
    counts = [v for v in variables if v.endswith("E") and v[:6] not in acs.MEDIANS]

    def record(t):
        owners, renters = int(t["households_owner"]), int(t["households_renter"])
        one_unit = int(t["units_1_detached"]) + int(t["units_1_attached"])
        r1 = round(one_unit * renters / max(owners + renters, 1))
        people = int(t["population"])
        vals = {
            "B25032_001": owners + renters, "B25032_002": owners, "B25032_013": renters,
            "B25032_003": round(0.8 * (one_unit - r1)), "B25032_004": (one_unit - r1)
            - round(0.8 * (one_unit - r1)), "B25032_014": round(0.7 * r1),
            "B25032_015": r1 - round(0.7 * r1), "B07003_001": people,
            "B07003_004": round(0.85 * people), "B07003_007": round(0.08 * people),
            "B07003_010": round(0.04 * people), "B07003_013": round(0.02 * people),
            "B07003_016": round(0.01 * people), "B25081_001": owners,
            "B25081_002": round(0.6 * owners), "B25081_009": owners - round(0.6 * owners),
            "B25004_001": int(t["vacant_units"]), "B25004_006": int(t["vacant_units"]) // 3,
            "B25002_001": int(t["housing_units"]), "B25003_001": owners + renters,
            "B25003_002": owners, "B25003_003": renters,
            "B11001_002": round(0.65 * (owners + renters)), "B25063_002": round(0.95 * renters),
        }  # fmt: skip
        out = {}
        for v in counts:
            base = v[:-1]
            out[v] = str(vals[base])
            out[f"{base}M"] = str(round(5 + 0.1 * vals[base] * rng.random()))
        for table, col in (("B25077", "median_home_value"), ("B19113", "median_household_income"),
                           ("B19013", "median_household_income"),
                           ("B25064", "median_gross_rent")):  # fmt: skip
            v = float(t[col]) * (1.2 if table == "B19113" else 1.0)
            out.update({f"{table}_001E": str(round(v)), f"{table}_001M": str(round(0.08 * v)),
                        f"{table}_001EA": None, f"{table}_001MA": None})  # fmt: skip
        return out

    recs = {t["geoid"]: record(t) for t in tracts}
    first, second, third, fourth = sorted(recs)[:4]
    recs[first].update({"B19113_001E": "250001", "B19113_001EA": "250,000+",
                        "B19113_001M": "-333333333"})  # fmt: skip
    recs[second].update({"B25077_001E": "9999", "B25077_001EA": "9,999-",
                         "B25077_001M": "-333333333"})  # fmt: skip
    for v in ("B25032_003", "B25032_004", "B25032_014", "B25032_015"):
        recs[third][f"{v}E"], recs[third][f"{v}M"] = "0", "-555555555"
    for v in ("B07003_001", "B07003_010", "B07003_013", "B07003_016"):
        recs[fourth][f"{v}E"] = str(min(int(recs[fourth][f"{v}E"]), 12))
    recs[fourth].update({"B25064_001E": "-666666666", "B25064_001M": "-222222222",
                         "B25064_001EA": "-", "B25064_001MA": "**"})  # fmt: skip
    counties: dict[str, dict] = {}
    for g, r in recs.items():
        c = counties.setdefault(g[:5], {})
        for v in counts:
            c[v] = str(int(c.get(v, 0)) + int(r[v]))
            c[f"{v[:-1]}M"] = "40"
        for table in acs.MEDIANS:
            c.update({f"{table}_001E": r[f"{table}_001E"] if r[f"{table}_001E"][0] != "-"
                      else "1000", f"{table}_001M": "100", f"{table}_001EA": None,
                      f"{table}_001MA": None})  # fmt: skip
    for level, data in (("county", counties), ("tract", recs)):
        head = ["GEO_ID", *variables]
        prefix = "0500000US" if level == "county" else "1400000US"
        body = [[prefix + g, *[data[g].get(v) for v in variables]] for g in sorted(data)]
        path = raw / acs.FOLDER / str(acs.VINTAGE) / f"99_{level}_1.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([head, *body]), encoding="utf-8")


@pytest.fixture(scope="module")
def testland(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    _testland_replies(raw)
    out = tmp_path_factory.mktemp("ctx")
    manifest = cb.build("TL", raw=raw, root=out, registry_path=_acs_registry(out))
    return manifest, out / "TL", raw


def test_testland_edge_cases(testland):
    manifest, folder, _raw = testland
    tracts = _rows(folder / "context_tract.csv.gz")
    first, second, third, fourth = sorted({r["geoid"] for r in tracts})[:4]
    # a top-coded income: the median keeps "at least"; a ratio with it underneath is blank
    assert _by(tracts, "acs_median_family_income", first)["label"] == "at_least"
    assert _by(tracts, "acs_home_value_to_family_income", first)["value_state"] == "missing"
    # a bottom-coded value: blank, and so is every ratio that uses it
    assert _by(tracts, "acs_median_home_value", second)["value_state"] == "missing"
    assert _by(tracts, "acs_gross_rent_yield", second)["value"] == ""
    # no one-unit homes: the share is not applicable, never 0; a controlled margin is 0
    assert _by(tracts, "acs_renter_one_unit_share", third)["value_state"] == "not_applicable"
    # fewer residents than suppress_below: withheld, not shown
    below = int(load_settings()["suppress_below"])
    moved = _by(tracts, "acs_moved_from_other_state_share", fourth)
    assert below > 12 and moved["value_state"] == "suppressed" and moved["value"] == ""
    # no estimate: missing, and the rent ratios too
    assert _by(tracts, "acs_median_gross_rent", fourth)["value_state"] == "missing"
    assert _by(tracts, "acs_rent_to_household_income", fourth)["value_state"] == "missing"
    # the change needs 2015-2019 replies, which Testland has not: listed, not invented
    assert [m["id"] for m in _ours(manifest["missing"])] == ["acs_renter_one_unit_share_change"]


def test_thin_flag_follows_the_settings_rule(testland):
    _, folder, _ = testland
    rule = load_settings()["thin_data"]["min_count"]
    for r in _rows(folder / "context_tract.csv.gz"):
        if r["value_state"] == "observed" and r["n"]:
            assert r["thin"] == ("1" if int(r["n"]) < rule else "0")
            assert r["window"] == str(acs.WINDOW)


def test_county_shares_use_county_cells(testland):
    _, folder, raw = testland
    rows = _rows(folder / "context_county.csv.gz")
    cells = acs.load_level(raw / acs.FOLDER, acs.VINTAGE, "99", "county")
    for g, rec in cells.items():
        want = int(rec["B25081_009E"]) / int(rec["B25081_001E"])
        assert float(_by(rows, "acs_owned_without_mortgage_share", g)["value"]) == pytest.approx(
            want, abs=1e-6
        )


def test_unfetched_state_is_listed_as_not_built(tmp_path):
    reg = _acs_registry(tmp_path)
    manifest = cb.build("TL", raw=tmp_path, root=tmp_path / "out", registry_path=reg)
    assert not set(acs.INDICATORS) & set(manifest["indicators"])
    ours = _ours(manifest["missing"])
    assert {m["id"] for m in ours} == set(acs.INDICATORS)
    assert all("not fetched" in m["reason"] for m in ours)


# ---------------------------------------------------------------- fetch


class FakeClient:
    """Answers the label lists and data calls from the recorded fixture."""

    def __init__(self, *, bad_label: bool = False) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.bad_label = bad_label

    def get_bytes(self, url, params=None):
        self.calls.append((url, dict(params or {})))
        year = int(url.split("/data/")[1][:4])
        if "/groups/" in url:
            table = url.rsplit("/", 1)[1].removesuffix(".json")
            labels = json.loads((RECORDED / str(year) / "labels.json").read_text())
            variables = {k: {"label": v} for k, v in labels.items() if k.startswith(table)}
            if self.bad_label and table == "B25032":
                variables["B25032_014E"] = {"label": "Estimate!!Total:!!Something else"}
            return json.dumps({"variables": variables}).encode()
        level = params["for"].split(":")[0]
        wanted = params["get"].split(",")
        rows = []
        for path in sorted((RECORDED / str(year)).glob(f"56_{level}_*.json")):
            rows.append(json.loads(path.read_text()))
        merged: dict[str, dict] = {}
        for part in rows:
            for r in part[1:]:
                merged.setdefault(r[0], {}).update(dict(zip(part[0], r, strict=True)))
        body = [[rec.get(v) for v in wanted] for _, rec in sorted(merged.items())]
        return json.dumps([wanted, *body]).encode()


def test_fetch_needs_a_key(tmp_path):
    with pytest.raises(ValueError, match="CENSUS_API_KEY"):
        acs.fetch("WY", tmp_path, client=FakeClient(), env={})


def test_fetch_saves_replies_without_the_key(tmp_path):
    secret = "not-a-real-key-123456"  # noqa: S105 - a made-up test value
    client = FakeClient()
    files = acs.fetch("WY", tmp_path, client=client, env={"CENSUS_API_KEY": secret})
    assert len(files) == 5
    for path in (tmp_path / acs.FOLDER).rglob("*.json"):
        assert secret not in path.read_text(encoding="utf-8")
    assert all(p.get("key") == secret for _, p in client.calls)  # sent, never stored
    hosts = {u.split("/")[2] for u, _ in client.calls}
    assert hosts == {"api.census.gov"}
    log = json.loads((tmp_path / acs.FOLDER / "fetch_log.json").read_text())
    assert len(log) == 5 and all("key" not in e["params"] for e in log)
    again = FakeClient()
    acs.fetch("WY", tmp_path, client=again, env={"CENSUS_API_KEY": secret})
    assert again.calls == []  # labels and replies are read from disk the second time
    reg = _acs_registry(tmp_path)
    manifest = cb.build("WY", raw=tmp_path, root=tmp_path / "out", registry_path=reg)
    assert not _ours(manifest["missing"])


def test_fetch_stops_on_a_renumbered_cell(tmp_path):
    with pytest.raises(ValueError, match="B25032_014E"):
        acs.fetch(
            "WY", tmp_path, client=FakeClient(bad_label=True), env={"CENSUS_API_KEY": "abcd1234"}
        )


def test_recorded_labels_match_expected():
    for year in (acs.VINTAGE, acs.CHANGE_VINTAGE):
        labels = json.loads((RECORDED / str(year) / "labels.json").read_text())
        assert acs.check_labels(labels, year) == []
