"""Jobs at large firms: Business Dynamics Statistics and County Business Patterns size classes.

The fixture in ``tests/fixtures/context_employers/`` is a recorded excerpt of
the publishers' own files (five counties: Allegheny PA, Addison and Bennington
VT, Albany and Converse WY), written by ``python -m
visionhousing.context.indicators.employers record-fixture``. The rows are
U.S. government works in the public domain, a few kilobytes in all. Expected
values below are the published cells, or sums of them worked out by hand.
"""

from __future__ import annotations

import ast
import shutil
from pathlib import Path

import pytest
import yaml

from visionhousing.context import build as ctx_build
from visionhousing.context.build import BuildInputs
from visionhousing.context.indicators import employers as emp
from visionhousing.context.schema import REGISTRY_PATH, check_row, load_registry, load_settings
from visionhousing.context.store import read_table
from visionhousing.context.wording import banned_hits
from visionhousing.ledger.loader import ROOT

FIXTURE = ROOT / "tests" / "fixtures" / "context_employers"
MODULE = "visionhousing.context.indicators.employers"


@pytest.fixture(autouse=True)
def _no_real_downloads(tmp_path, monkeypatch):
    """Never read the real download folder: the fallback points into the test's own folder."""
    monkeypatch.setattr(emp, "FALLBACK_RAW", tmp_path / "fallback")


@pytest.fixture
def raw(tmp_path) -> Path:
    folder = tmp_path / "raw" / emp.RAW_SUBDIR
    shutil.copytree(FIXTURE, folder)
    return tmp_path / "raw"


def _ids() -> tuple[str, ...]:
    return load_registry().by_module[MODULE]


def _rows(raw: Path, state: str):
    inputs = BuildInputs(state, raw, None, load_settings(), load_registry())
    return emp.build(inputs, _ids()).county


def _by(rows, ident, geoid, period=None):
    hits = [
        r
        for r in rows
        if r["indicator"] == ident
        and r["geoid"] == geoid
        and (period is None or r["period"] == period)
    ]
    assert len(hits) == 1, (ident, geoid, hits)
    return hits[0]


# ----------------------------------------------------------------- registry


def test_registry_entries_are_descriptive_context_only():
    reg = load_registry()
    ids = _ids()
    assert len(ids) == 18 and all(i.startswith("emp_") for i in ids)
    for i in ids:
        ind = reg.indicators[i]
        assert ind.feeds_model is False and ind.group == "employers"
        assert ind.levels == ("county",) and ind.static is True
        for name, text in ind.text_fields.items():
            assert banned_hits(text, caveat=name == "caveat") == [], (i, name)
            assert "employers moved" not in text.lower()
        assert any(w in ind.title for w in ("large firms", "large-firm", "employees"))
        sources = set(ind.sources)
        assert sources <= {emp.BDS_FIRM_SIZE_SOURCE, emp.BDS_SOURCE, emp.CBP_SIZE_SOURCE}
    caveat = reg.indicators["emp_bds_large_firm_jobs"].caveat
    assert "No public file names employers; layoff notices are linked, not read." in caveat
    for ident in ("emp_bds_large_firm_jobs_created", "emp_bds_large_firm_jobs_destroyed"):
        assert "never netted silently" in reg.indicators[ident].caveat


def test_sources_are_public_domain_census_files():
    from visionhousing.data.registry import get_source

    for ident in (emp.BDS_FIRM_SIZE_SOURCE, emp.BDS_SOURCE, emp.CBP_SIZE_SOURCE):
        src = get_source(ident)
        assert "Public domain" in src.licence
        assert src.url_pattern.startswith("https://www2.census.gov/programs-surveys/")
        assert "Robots checked" in src.notes


# ----------------------------------------------------------------- size classes


def _cells(est: int, **classes) -> dict[str, str]:
    out = {"est": str(est)}
    for col, _ in emp.SIZE_CLASSES:
        key = col.replace("<", "_lt_")
        out[col] = str(classes.get(key, 0)) if classes.get(key, 0) != "N" else "N"
    return out


def test_large_count_exact_when_nothing_is_withheld():
    cells = _cells(20, n_lt_5=10, n250_499=5, n500_999=3, n1000=2)
    assert emp.large_count(cells, 250) == emp.SizeCount(10, 10)
    assert emp.large_count(cells, 1000) == emp.SizeCount(2, 2)


def test_large_count_adds_hidden_establishments_only_when_they_must_count():
    # 4 establishments hidden in classes 250-499, 500-999 and 1,000+ (Addison VT, 2023).
    cells = _cells(14, n_lt_5=10, n250_499="N", n500_999="N", n1000="N")
    assert emp.large_count(cells, 250) == emp.SizeCount(4, 4)  # all withheld classes are 250+
    assert emp.large_count(cells, 500) == emp.SizeCount(0, 4)  # they straddle 500: a range
    assert not emp.large_count(cells, 500).exact
    assert emp.large_count(cells, 100) == emp.SizeCount(4, 4)
    # Withheld classes that hide nothing are zeros.
    assert emp.large_count(_cells(10, n_lt_5=10, n500_999="N", n1000="N"), 500).exact
    # More published than the total is a broken file, never a negative count.
    with pytest.raises(ValueError):
        emp.large_count(_cells(5, n_lt_5=10), 250)


# ----------------------------------------------------------------- build on the fixture


def test_allegheny_values_equal_the_published_cells(raw):
    rows = _rows(raw, "PA")
    assert {r["geoid"] for r in rows} == {"42003"}  # statewide rows and other states left out
    v = {r["indicator"]: r for r in rows if r["indicator"].endswith(("5y", "plus", "change"))}
    assert _by(rows, "emp_bds_large_firm_jobs", "42003")["value"] == 432094
    assert _by(rows, "emp_bds_large_firm_establishments", "42003")["value"] == 7567
    share = _by(rows, "emp_bds_large_firm_jobs_share", "42003")
    assert share["value"] == pytest.approx(432094 / 710436) and share["n"] == 710436
    assert share["source_ids"] == f"{emp.BDS_FIRM_SIZE_SOURCE};{emp.BDS_SOURCE}"
    created = _by(rows, "emp_bds_large_firm_jobs_created", "42003", "2022-2023")
    assert created["value"] == 36092
    assert _by(rows, "emp_bds_large_firm_jobs_destroyed", "42003", "2022-2023")["value"] == 28520
    assert v["emp_bds_large_firm_jobs_created_5y"]["value"] == 186060
    assert v["emp_bds_large_firm_jobs_destroyed_5y"]["value"] == 183112
    assert v["emp_bds_large_firm_net_jobs_created_5y"]["value"] == 186060 - 183112
    assert v["emp_bds_large_firm_openings_5y"]["value"] == 2253
    assert v["emp_bds_large_firm_closings_5y"]["value"] == 2516
    assert v["emp_bds_large_firm_jobs_created_5y"]["period"] == "2018-2023"
    assert v["emp_bds_large_firm_jobs_created_5y"]["window"] == 5
    rate = _by(rows, "emp_bds_large_firm_opening_rate", "42003")
    assert rate["value"] == pytest.approx(0.03939) and rate["n"] == 7567
    # CBP 2023 and 2018 all-sector rows (no withheld size class in Allegheny).
    assert v["emp_cbp_establishments_250plus"]["value"] == 202 + 51 + 59
    assert v["emp_cbp_establishments_500plus"]["value"] == 51 + 59
    assert v["emp_cbp_establishments_1000plus"]["value"] == 59
    assert v["emp_cbp_establishments_250plus_change"]["value"] == (202 + 51 + 59) - (188 + 60 + 54)
    assert v["emp_cbp_establishments_500plus_change"]["value"] == (51 + 59) - (60 + 54)
    assert v["emp_cbp_establishments_1000plus_change"]["value"] == 59 - 54


def test_one_period_per_place_and_indicator(raw):
    """The layer ranks by place code, so each indicator holds one period per county."""
    for state in ("PA", "VT", "WY"):
        rows = _rows(raw, state)
        keys = [(r["indicator"], r["geoid"]) for r in rows]
        assert len(keys) == len(set(keys))
    created = _by(_rows(raw, "PA"), "emp_bds_large_firm_jobs_created", "42003")
    assert created["period"] == "2022-2023"


def test_withheld_cells_are_never_zero(raw):
    rows = _rows(raw, "VT")
    # Addison: establishment entry withheld ("D") in 2020 and 2021, exit in 2023.
    for ident in ("emp_bds_large_firm_openings_5y", "emp_bds_large_firm_closings_5y"):
        row = _by(rows, ident, "50001")
        assert row["value_state"] == "suppressed" and row["value"] is None
    closing = _by(rows, "emp_bds_large_firm_closing_rate", "50001")
    assert closing["value_state"] == "suppressed" and closing["value"] is None
    assert _by(rows, "emp_bds_large_firm_opening_rate", "50001")["value"] == pytest.approx(0.04317)
    # Job flows were published every year: hand sums of the fixture rows.
    assert _by(rows, "emp_bds_large_firm_jobs_created_5y", "50001")["value"] == 1472
    assert _by(rows, "emp_bds_large_firm_jobs_destroyed_5y", "50001")["value"] == 1596
    assert _by(rows, "emp_bds_large_firm_net_jobs_created_5y", "50001")["value"] == -124
    for r in rows:
        if r["value_state"] not in ("observed", "true_zero"):
            assert r["value"] is None and r.get("low") is None


def test_cbp_withheld_classes_give_exact_counts_or_floors(raw):
    rows = _rows(raw, "VT")
    # Addison 2023: 4 establishments hidden in the 250-499, 500-999 and 1,000+ classes.
    assert _by(rows, "emp_cbp_establishments_250plus", "50001")["value"] == 4
    floor = _by(rows, "emp_cbp_establishments_500plus", "50001")
    assert floor["label"] == "floor" and floor["value_state"] == "observed"
    assert (floor["value"], floor["low"], floor["high"]) == (0, 0, 4)
    assert (
        _by(rows, "emp_cbp_establishments_500plus_change", "50001")["value_state"] == "suppressed"
    )
    # 2018: 3 hidden in 250+ classes only -> exact; the change is 4 - 3.
    assert _by(rows, "emp_cbp_establishments_250plus_change", "50001")["value"] == 1
    # Bennington 2023: 2 hidden in 500-999 and 1,000+.
    assert _by(rows, "emp_cbp_establishments_250plus", "50003")["value"] == 6 + 2
    assert _by(rows, "emp_cbp_establishments_500plus", "50003")["value"] == 2
    b = _by(rows, "emp_cbp_establishments_1000plus", "50003")
    assert (b["label"], b["low"], b["high"]) == ("floor", 0, 2)


def test_every_row_meets_the_contract(raw):
    reg = load_registry()
    for state in ("PA", "VT", "WY"):
        rows = _rows(raw, state)
        assert rows
        for r in rows:
            row = {**r, "basis": "observed", "label": r.get("label", "")}
            check_row(row, reg.indicators[r["indicator"]])
            if r["value_state"] == "true_zero":
                assert r["value"] == 0 and r.get("low") is None


def test_full_build_writes_county_rows_and_withholds_small_rate_bases(raw, tmp_path):
    entries = [
        e
        for e in yaml.safe_load(REGISTRY_PATH.read_text("utf-8"))["indicators"]
        if e["module"] == MODULE
    ]
    reg_path = tmp_path / "indicators.yaml"
    reg_path.write_text(yaml.safe_dump({"indicators": entries}), encoding="utf-8")
    manifest = ctx_build.build(
        "WY", raw=raw, root=tmp_path / "out", registry_path=reg_path, built_on="2026-11-27"
    )
    assert manifest["feeds_model"] is False and not manifest["missing"]
    rows = read_table(tmp_path / "out" / "WY" / "context_county.csv.gz")
    assert {r["geoid"] for r in rows} == {"56001", "56009"}
    assert len(rows) == len(_rows(raw, "WY"))
    # A rate whose base is under the layer's minimum count is withheld by the build.
    fzc = raw / emp.RAW_SUBDIR / "bds2023_st_cty_fzc.csv"
    text = fzc.read_text("utf-8")
    real = "2023,56,009,c) 500+,38,55,"
    assert real in text
    fzc.write_text(text.replace(real, "2023,56,009,c) 500+,38,12,"), encoding="utf-8")
    assert load_settings()["suppress_below"] > 12
    ctx_build.build(
        "WY", raw=raw, root=tmp_path / "out", registry_path=reg_path, built_on="2026-11-27"
    )
    rows = read_table(tmp_path / "out" / "WY" / "context_county.csv.gz")
    built = _by(rows, "emp_bds_large_firm_opening_rate", "56009")
    assert built["value_state"] == "suppressed" and built["value"] in (None, "")
    kept = _by(rows, "emp_bds_large_firm_opening_rate", "56001")
    assert kept["value_state"] == "observed"


def test_us_build_has_no_rows_and_missing_files_are_reported(raw, tmp_path):
    inputs = BuildInputs("US", raw, None, load_settings(), load_registry())
    out = emp.build(inputs, _ids())
    assert not (out.state or out.county or out.tract or out.flows)
    empty = BuildInputs("VT", tmp_path / "nothing", None, load_settings(), load_registry())
    with pytest.raises(FileNotFoundError, match="employers fetch"):
        emp.build(empty, _ids())


# ----------------------------------------------------------------- fetch and fixture


class _FakeClient:
    def __init__(self):
        self.urls: list[str] = []

    def download(self, url, dest):
        self.urls.append(url)
        Path(dest).write_bytes(b"x")


def test_fetch_reads_only_the_registered_census_files(tmp_path):
    client = _FakeClient()
    paths = emp.fetch(tmp_path, client=client)
    assert sorted(p.name for p in paths) == sorted(
        ["bds2023_st_cty_fzc.csv", "bds2023_st_cty.csv", "cbp23co.zip", "cbp18co.zip"]
    )
    assert all(u.startswith("https://www2.census.gov/programs-surveys/") for u in client.urls)
    again = _FakeClient()
    emp.fetch(tmp_path, client=again)
    assert again.urls == []  # files already there are kept


def test_recording_the_fixture_is_byte_stable(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURE, raw / emp.RAW_SUBDIR)
    out = tmp_path / "again"
    emp.record_fixture(raw, out, ["42003", "50001", "50003", "56001", "56009"])
    for path in FIXTURE.iterdir():
        assert (out / path.name).read_bytes() == path.read_bytes(), path.name


# ----------------------------------------------------------------- the wall


def test_no_model_package_imports_the_employers_builder():
    pkg = ROOT / "src" / "visionhousing"
    for folder in (
        "engine",
        "scenarios",
        "baseline",
        "sensitivity",
        "ledger",
        "proforma",
        "validation",
        "law",
        "features",
        "data",
    ):
        for path in (pkg / folder).rglob("*.py"):
            tree = ast.parse(path.read_text("utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                assert not any(n.startswith("visionhousing.context") for n in names), path
    own = ast.parse((pkg / "context" / "indicators" / "employers.py").read_text("utf-8"))
    for node in ast.walk(own):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith(("visionhousing.engine", "visionhousing.scenarios"))
