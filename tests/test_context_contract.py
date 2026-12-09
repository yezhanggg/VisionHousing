"""The state context layer's contract: wall, schema, sidecar, words and static files.

Context (background facts: migration, jobs at large firms, home-purchase loans,
prices and rents, sun) must never reach an estimate. These tests check that wall
three ways (direct imports by syntax tree, the import-time closure, and a fresh
interpreter), then the registry, the row rules (a gap is never zero), the build
(privacy rule, thin-data pooling, missing sources, size limit), the byte-stable
Testland example, the read-only loader, the API, the static files and the banned
words. All offline, on the synthetic example in ``tests/fixtures/context/``.
"""

from __future__ import annotations

import ast
import gzip
import json
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest
import yaml

from tests.asgi_client import AsgiClient
from visionhousing.context import build as cbuild
from visionhousing.context import patterns as pat
from visionhousing.context import store
from visionhousing.context.build import BuildInputs, Rows, build, pool_years
from visionhousing.context.records import ranks
from visionhousing.context.schema import (
    REGISTRY_PATH,
    ContextError,
    ThinData,
    check_row,
    load_registry,
    load_settings,
)
from visionhousing.context.static import (
    STATE_FILE,
    static_payload,
    static_size,
    write_static,
    write_static_us,
)
from visionhousing.context.wording import banned_hits, scan_payload

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "visionhousing"
FIXTURE = ROOT / "tests" / "fixtures" / "context"
FIXTURE_REGISTRY = FIXTURE / "indicators.yaml"

MODEL_PACKAGES = (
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
    "report",
    "explain",
    "grades",
)
"""Packages whose code makes, feeds or puts into words an estimate (``data`` builds the packs;
``report``, ``explain`` and ``grades`` read a finished run and print it)."""
WALL_EXCEPTIONS = {"report/hearing.py": ("sun_block", "context_reply")}
"""The one named exception: the hearing brief's appendix F (the sunny-yard chart), drawn
after the estimate. Only these functions of that file may import the layer, inside their
own bodies; an import anywhere else in the file still fails."""
WALLED = ("visionhousing.context", "visionhousing.api.context")


# ---------------------------------------------------------------- the import wall


def _module_name(path: Path) -> str:
    rel = path.relative_to(PKG.parent).with_suffix("")
    parts = list(rel.parts)
    return ".".join(parts[:-1]) if parts[-1] == "__init__" else ".".join(parts)


def _imports(tree: ast.AST, name: str, is_package: bool, *, top_only: bool = False):
    """Absolute module names a file imports (relative imports resolved by the syntax tree)."""
    package = name if is_package else name.rsplit(".", 1)[0]
    if top_only:
        nodes: list[ast.AST] = []

        def visit(body):
            for n in body:
                if isinstance(n, ast.Import | ast.ImportFrom):
                    nodes.append(n)
                elif isinstance(n, ast.If | ast.Try | ast.With):
                    for f in ("body", "orelse", "finalbody"):
                        visit(getattr(n, f, None) or [])
                    for h in getattr(n, "handlers", []):
                        visit(h.body)

        visit(tree.body)  # type: ignore[attr-defined]
    else:
        nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - node.level + 1]
                mod = ".".join([*base, *([node.module] if node.module else [])])
            else:
                mod = node.module or ""
            yield mod
            yield from (f"{mod}.{a.name}" for a in node.names)


def _walled(mod: str) -> bool:
    return any(mod == w or mod.startswith(w + ".") for w in WALLED)


def _model_files() -> list[Path]:
    return [p for name in MODEL_PACKAGES for p in sorted((PKG / name).rglob("*.py"))]


def _string_mentions(tree: ast.AST) -> list[str]:
    """String constants naming the layer (an ``importlib.import_module("...")`` call)."""
    return [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and _walled(n.value)
    ]


def test_the_walker_tells_the_layer_from_the_run_context():
    """``engine.context`` (the run context) is not the layer; relative imports are resolved."""
    cases = {
        "from .context import load_context": False,  # visionhousing.engine.context
        "from visionhousing.engine.context import pack_dir": False,
        "from visionhousing.profile.context import ProfileContext": False,
        "from .. import context": True,  # visionhousing.context
        "from ..context.store import open_state": True,
        "from visionhousing import context": True,
        "import visionhousing.context.records": True,
        "from visionhousing.api import context": True,
    }
    for src, bad in cases.items():
        mods = list(_imports(ast.parse(src), "visionhousing.engine.core", False))
        assert any(_walled(m) for m in mods) is bad, src


def _wall_breaks(tree: ast.AST, name: str, is_package: bool, rel: str) -> list[str]:
    """Imports of the layer and module-name strings, outside the named exception's functions."""
    allowed = WALL_EXCEPTIONS.get(rel, ())
    if allowed:  # judge the file without the allowed functions' bodies
        tree = ast.Module(
            body=[
                n
                for n in tree.body  # type: ignore[attr-defined]
                if not (isinstance(n, ast.FunctionDef) and n.name in allowed)
            ],
            type_ignores=[],
        )
    bad = [f"{rel} imports {m}" for m in _imports(tree, name, is_package) if _walled(m)]
    return bad + [f"{rel} names {s}" for s in _string_mentions(tree)]


def test_no_model_module_imports_the_context_layer():
    """Any import, anywhere in the file (function bodies too), and any module-name string.

    ``report``, ``explain`` and ``grades`` are inside the wall too, with one named exception
    (``WALL_EXCEPTIONS``: the brief's appendix F).
    """
    bad = []
    for path in _model_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(PKG).as_posix()
        bad += _wall_breaks(tree, _module_name(path), path.name == "__init__.py", rel)
    assert bad == []


def test_the_wall_exception_is_only_the_named_functions():
    rel, (fn, _) = next(iter(WALL_EXCEPTIONS.items()))
    name = "visionhousing.report.hearing"
    inside = f"def {fn}():\n    from visionhousing.context.panel import sun_view\n"
    assert _wall_breaks(ast.parse(inside), name, False, rel) == []
    for src in (
        "from visionhousing.context.panel import sun_view\n",  # module level
        "def page_one():\n    from visionhousing.context import store\n",  # another function
    ):
        assert _wall_breaks(ast.parse(inside + src), name, False, rel), src
    # The same import in another reader package is not excused.
    assert _wall_breaks(ast.parse(inside), "visionhousing.explain.x", False, "explain/x.py")
    # The excused functions exist in the file (the exception names real code).
    tree = ast.parse((PKG / rel).read_text(encoding="utf-8"))
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert set(WALL_EXCEPTIONS[rel]) <= names


def test_nothing_a_model_module_loads_at_import_reaches_the_layer():
    """The import-time closure: follow every module-level import inside the package."""
    files = {_module_name(p): p for p in PKG.rglob("*.py")}
    graph: dict[str, set[str]] = {}
    for name, path in files.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        edges = set()
        for mod in _imports(tree, name, path.name == "__init__.py", top_only=True):
            parts = mod.split(".")
            edges |= {".".join(parts[:i]) for i in range(1, len(parts) + 1)} & files.keys()
        graph[name] = edges
    start = [_module_name(p) for p in _model_files()]
    seen, stack, parent = set(), list(start), {}
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for nxt in graph[node]:
            parent.setdefault(nxt, node)
            stack.append(nxt)
    reached = sorted(m for m in seen if _walled(m))
    chains = []
    for m in reached:
        chain = [m]
        while chain[-1] in parent and chain[-1] not in start:
            chain.append(parent[chain[-1]])
        chains.append(" <- ".join(chain))
    assert chains == []


def test_a_fresh_interpreter_running_the_model_never_loads_the_layer():
    code = (
        "import sys\n"
        "import visionhousing.engine.core, visionhousing.engine.comparisons\n"
        "import visionhousing.scenarios, visionhousing.baseline.project\n"
        "import visionhousing.sensitivity, visionhousing.ledger, visionhousing.proforma\n"
        "import visionhousing.data.pack\n"
        "from visionhousing.engine.core import run\n"
        "run('TL', ['adu', 'fees'], seed=0, draws=20)\n"
        "print(sorted(m for m in sys.modules if m.startswith(('visionhousing.context',"
        " 'visionhousing.api.context'))))\n"
    )
    out = subprocess.run(  # noqa: S603 - this interpreter, fixed code
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=ROOT
    )
    assert out.stdout.strip().splitlines()[-1] == "[]"


def test_context_code_and_settings_stay_out_of_the_run_fingerprints():
    from visionhousing.engine import hashes as h

    code_files = h._code_files(h.PACKAGE_DIR)
    assert code_files and not [p for p in code_files if p.parent.name == "context"]
    for p in (ROOT / "assumptions" / "context").rglob("*.yaml"):
        rel = p.relative_to(ROOT / "assumptions").as_posix()
        assert h.assumption_class(rel) == h.CONTEXT, rel
    # The run context and the profile context are ordinary code, still fingerprinted.
    names = {p.relative_to(h.PACKAGE_DIR).as_posix() for p in code_files}
    assert {"engine/context.py", "profile/context.py", "api/context.py"} <= names


# ---------------------------------------------------------------- the registry


def _registry_file(tmp_path: Path, entry: dict, **top) -> Path:
    data = {
        "synthetic": True,
        "sources": [
            {"id": "fake", "name": "Fake source", "publisher": "Tests", "licence": "Synthetic"}
        ],
        "indicators": [entry],
        **top,
    }
    path = tmp_path / "indicators.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def _entry(**changes) -> dict:
    base = {
        "id": "x_share",
        "title": "Share of loans for second homes",
        "what": "Of the home-purchase loans made, the share for second homes.",
        "unit": "share of loans",
        "group": "buyers",
        "levels": ["county"],
        "sources": ["fake"],
        "period": "2024",
        "formula": "second-home loans ÷ all home-purchase loans",
        "feeds_model": False,
        "module": "visionhousing.context.indicators.fake_for_tests",
    }
    return {**base, **changes}


def test_real_and_example_registries_load_and_never_feed_the_model():
    real = load_registry(REGISTRY_PATH)
    assert not real.synthetic
    example = load_registry(FIXTURE_REGISTRY)
    assert example.synthetic and len(example.indicators) >= 6
    for reg in (real, example):
        for ind in reg:
            assert ind.feeds_model is False
            assert set(ind.sources) <= set(reg.sources)
    groups = {i.group for i in example}
    assert groups == set(load_settings()["groups"])  # every section has an example


@pytest.mark.parametrize(
    ("changes", "top", "message"),
    [
        ({"feeds_model": True}, {}, "feeds_model"),
        ({"sources": ["nowhere"]}, {}, "unknown source"),
        ({"group": "people"}, {}, "group"),
        ({"title": "Cap rate proxy"}, {}, "banned"),
        ({"what": "The share of homes with institutional ownership in the county."}, {}, "banned"),
        ({"caveat": "This drives prices."}, {}, "banned"),
        ({"levels": ["block"]}, {}, "levels"),
        ({"unexpected": 1}, {}, "unexpected"),
    ],
)
def test_registry_rejects_broken_entries(tmp_path, changes, top, message):
    with pytest.raises(ContextError, match=message):
        load_registry(_registry_file(tmp_path, _entry(**changes), **top))


def test_only_a_synthetic_registry_lists_its_own_sources(tmp_path):
    with pytest.raises(ContextError, match="only a synthetic"):
        load_registry(_registry_file(tmp_path, _entry(), synthetic=False))


def test_real_registry_sources_come_from_the_main_source_registry(tmp_path):
    path = tmp_path / "indicators.yaml"
    entry = _entry(sources=["bps_county_annual"])
    path.write_text(yaml.safe_dump({"indicators": [entry]}), encoding="utf-8")
    reg = load_registry(path)
    assert reg.sources["bps_county_annual"].licence.startswith("Public domain")
    entry = _entry(
        module="visionhousing.context.indicators.synthetic", sources=["bps_county_annual"]
    )
    path.write_text(yaml.safe_dump({"indicators": [entry]}), encoding="utf-8")
    with pytest.raises(ContextError, match="Testland only"):
        load_registry(path)


def test_cap_rate_may_appear_only_in_the_caveat_as_a_denial():
    reg = load_registry(FIXTURE_REGISTRY)
    gry = reg.indicators["tl_gross_rent_yield"]
    assert gry.title == "Gross rent yield" and gry.label == "proxy"
    assert gry.caveat.startswith("Not a cap rate")


# ---------------------------------------------------------------- rows


def _ind():
    return load_registry(FIXTURE_REGISTRY).indicators


def _row(**changes):
    base = {
        "indicator": "tl_sunny_yard_share",
        "level": "county",
        "geoid": "99001",
        "period": "equinox",
        "value": 0.5,
        "low": 0.4,
        "high": 0.6,
        "value_state": "observed",
        "source_ids": "testland_context",
    }
    return {**base, **changes}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"value_state": "suppressed"}, "must leave value"),
        ({"value_state": "missing", "value": 0, "low": None, "high": None}, "must leave value"),
        ({"value_state": "observed", "value": None}, "needs a value"),
        ({"low": None, "high": None}, "needs a range"),
        ({"low": 0.7}, "low <= value"),
        ({"geoid": "9900"}, "digits"),
        ({"level": "tract"}, "level"),
        ({"value_state": "zero"}, "unknown value state"),
        ({"label": "estimate"}, "label"),
        ({"source_ids": "elsewhere"}, "source_ids"),
        ({"coverage": 1.5}, "coverage"),
    ],
)
def test_rows_that_break_the_contract_are_refused(changes, message):
    with pytest.raises(ContextError, match=message):
        check_row(_row(**changes), _ind()["tl_sunny_yard_share"])


def test_a_withheld_value_is_blank_not_zero():
    check_row(
        _row(value=None, low=None, high=None, value_state="suppressed"),
        _ind()["tl_sunny_yard_share"],
    )


# ---------------------------------------------------------------- the build


def test_pool_years_widens_the_window_and_flags_thin():
    rule = ThinData(min_count=50, windows=(1, 2, 4))
    by_year = {2022: (3, 20), 2023: (2, 15), 2024: (4, 30), 2025: (5, 25)}
    p = pool_years(by_year, last_year=2025, rule=rule)
    assert (p.window, p.years, p.denominator, p.thin) == (2, (2024, 2025), 55, False)
    p = pool_years({2025: (1, 10), 2024: (1, 10)}, last_year=2025, rule=rule)
    assert p.thin and p.window == 4 and p.years == (2024, 2025)
    assert pool_years({}, last_year=2025, rule=rule) is None


@pytest.fixture
def fake_builder(monkeypatch):
    """A builder module the test controls, registered under the indicators package."""
    mod = types.ModuleType("visionhousing.context.indicators.fake_for_tests")
    monkeypatch.setitem(sys.modules, mod.__name__, mod)
    return mod


def _county(value, n=None, state="observed", ident="x_share", geoid="99001"):
    return {
        "indicator": ident,
        "geoid": geoid,
        "period": "2024",
        "value": value,
        "n": n,
        "value_state": state,
        "source_ids": "fake",
    }


def test_build_withholds_small_counts_and_writes_a_manifest(tmp_path, fake_builder):
    fake_builder.build = lambda inputs, ids: Rows(
        county=[_county(0.2, n=150), _county(0.5, n=12, geoid="99003")]
    )
    reg = _registry_file(tmp_path, _entry())
    m = build("TL", root=tmp_path / "out", registry_path=reg)
    rows = store.read_table(tmp_path / "out" / "TL" / store.TABLES["county"])
    small = next(r for r in rows if r["geoid"] == "99003")
    assert small["value_state"] == "suppressed" and small["value"] == "" and small["n"] == ""
    assert m["feeds_model"] is False and m["indicators"] == ["x_share"] and m["missing"] == []
    assert m["state_fips"] == "99" and m["built_on"] is None  # synthetic: no date


def test_a_source_not_yet_fetched_is_listed_never_written(tmp_path, fake_builder):
    def build_fn(inputs, ids):
        raise FileNotFoundError("data/raw/fake/file.csv")

    fake_builder.build = build_fn
    m = build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, _entry()))
    assert m["indicators"] == [] and m["missing"][0]["id"] == "x_share"
    assert "Not built" in m["missing"][0]["reason"]
    assert not (tmp_path / "out" / "TL" / store.TABLES["county"]).exists()


def test_a_missing_source_reason_names_no_home_folder(tmp_path, fake_builder):
    where = cbuild.ROOT / "data" / "context" / "TL" / "sun_yard.json"

    def build_fn(inputs, ids):
        raise FileNotFoundError(f"{where} (run the sample first)")

    fake_builder.build = build_fn
    m = build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, _entry()))
    reason = m["missing"][0]["reason"]
    assert str(cbuild.ROOT) not in reason
    assert "(data/context/TL/sun_yard.json (run the sample first))" in reason


def test_a_builder_may_fill_only_its_own_indicators(tmp_path, fake_builder):
    fake_builder.build = lambda inputs, ids: Rows(county=[_county(0.2, ident="someone_else")])
    with pytest.raises(ContextError, match="does not own"):
        build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, _entry()))


def test_state_rows_go_only_in_the_us_table(tmp_path, fake_builder):
    entry = _entry(levels=["state", "county"])
    row = {**_county(0.2), "geoid": "99"}
    fake_builder.build = lambda inputs, ids: Rows(state=[row])
    with pytest.raises(ContextError, match="US table"):
        build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, entry))
    m = build("US", root=tmp_path / "out", registry_path=_registry_file(tmp_path, entry))
    assert m["tables"]["context_state.csv.gz"]["rows"] == 1


def test_build_refuses_a_folder_over_the_size_limit(tmp_path, fake_builder, monkeypatch):
    fake_builder.build = lambda inputs, ids: Rows(county=[_county(0.2, n=150)])
    settings = {**load_settings(), "state_budget_bytes": 10}
    monkeypatch.setattr(cbuild, "load_settings", lambda: settings)
    with pytest.raises(ContextError, match="over 10"):
        build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, _entry()))
    assert not (tmp_path / "out" / "TL").exists()


def test_builders_see_the_pack_read_only_and_the_state(tmp_path, fake_builder):
    seen = {}

    def build_fn(inputs: BuildInputs, ids):
        seen.update(state=inputs.state, pack=inputs.pack, ids=ids)
        return Rows()

    fake_builder.build = build_fn
    build("TL", root=tmp_path / "out", registry_path=_registry_file(tmp_path, _entry()))
    assert seen == {
        "state": "TL",
        "pack": ROOT / "tests" / "fixtures" / "testland",
        "ids": ("x_share",),
    }


# ---------------------------------------------------------------- the Testland example


def test_testland_example_rebuilds_byte_for_byte(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from make_context_fixture import make
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    files = make(tmp_path)
    assert {"TL/context_manifest.json", "US/context_state.csv.gz"} <= set(files)
    for rel in files:
        assert (tmp_path / rel).read_bytes() == (FIXTURE / rel).read_bytes(), rel


def test_table_gzip_header_is_the_same_on_every_machine():
    """No name, time 0 and OS code 255: zlib's own header would carry the build OS (3 or 19)."""
    data = store.encode_table([{"geoid": "99001"}], ("geoid",))
    assert data[:10] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
    assert gzip.decompress(data) == b"geoid\n99001\n"
    for rel in ("TL/context_county.csv.gz", "US/context_state.csv.gz"):
        assert (FIXTURE / rel).read_bytes()[9] == 0xFF, rel


def test_testland_example_has_one_of_every_kind_of_value():
    side = store.open_state("TL")
    recs = side.records("county") + side.records("tract")
    states = {r.value_state for r in recs}
    assert {"observed", "suppressed"} <= states
    assert {r.label for r in recs} >= {"proxy", "floor"}
    assert any(r.basis == "modeled" and r.low is not None for r in recs)
    assert any(r.thin for r in recs) and any(r.window and r.window > 1 for r in recs)
    assert any(r.coverage is not None for r in recs)
    flows = side.rows("flows")
    assert any(f["value_state"] == "suppressed" and f["value"] == "" for f in flows)


# ---------------------------------------------------------------- the loader


def test_records_carry_the_whole_contract():
    side = store.open_state("TL")
    assert not side.stale
    rec = side.records("county", indicator="tl_investment_loan_share")[0]
    d = rec.to_dict()
    for key in (
        "value",
        "unit",
        "level",
        "geoid",
        "period",
        "source_ids",
        "licences",
        "formula",
        "coverage",
        "label",
        "basis",
        "value_state",
        "n",
        "window",
        "thin",
        "caveat",
        "denominator",
        "badge",
    ):
        assert key in d, key
    assert d["feeds_model"] is False and d["badge"] == load_settings()["badge"]
    assert d["id"] == f"context.tl_investment_loan_share.county.{rec.geoid}.{rec.period}"
    assert d["licences"] == ["Synthetic test data, Apache-2.0 with the code"]


def test_the_loader_never_writes(tmp_path):
    before = {p: p.stat().st_mtime_ns for p in FIXTURE.rglob("*") if p.is_file()}
    side = store.open_state("TL")
    side.records("tract")
    store.payload("TL", level="tract", county="99001")
    after = {p: p.stat().st_mtime_ns for p in FIXTURE.rglob("*") if p.is_file()}
    assert before == after


def test_a_state_with_no_folder_says_how_to_build_it(tmp_path):
    with pytest.raises(store.ContextNotBuiltError, match="make context STATE=PA"):
        store.open_state("PA", tmp_path)
    reply = store.payload("PA", root=tmp_path)
    assert reply == {
        "status": "not_built",
        "state": "PA",
        "message": "Context not built: run `make context STATE=PA`",
    }
    with pytest.raises(ValueError):
        store.state_dir("../etc")


def test_ranks_leave_gaps_grey_and_never_last():
    side = store.open_state("TL")
    recs = side.records("county", indicator="tl_large_firm_jobs_created")
    rk = ranks(recs)
    withheld = [r.geoid for r in recs if r.value_state == "suppressed"]
    assert withheld and all(rk[g]["rank"] is None and rk[g]["pct_rank"] is None for g in withheld)
    valued = sorted((rk[r.geoid]["rank"], -r.value) for r in recs if r.value is not None)
    assert [v[0] for v in valued] == list(range(1, len(valued) + 1))
    assert {rk[r.geoid]["of"] for r in recs} == {len(valued)}


def test_payload_has_definitions_once_and_values_by_column():
    reply = store.payload("TL")
    assert reply["status"] == "ok" and reply["feeds_model"] is False
    ids = [d["id"] for d in reply["indicators"]]
    assert len(ids) == len(set(ids))
    county = reply["values"]["county"]["tl_homes_per_100"]
    assert len(county["geoid"]) == 4 and len(county["value"]) == 4
    assert reply["values"]["state"]["tl_homes_per_100"]["geoid"] == ["99"]
    assert "tract" not in reply["values"]
    tracts = store.payload("TL", level="tract", county="99001")["values"]["tract"]
    assert all(g.startswith("99001") for g in tracts["tl_homes_per_100"]["geoid"])


# ---------------------------------------------------------------- the API


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from visionhousing.api.app import create_app

    return AsgiClient(create_app(packs_dir=tmp_path_factory.mktemp("packs")))


def test_api_serves_the_state_context(client):
    r = client.get("/api/v1/states/TL/context")
    assert r.status == 200
    body = r.json()
    assert body == json.loads(json.dumps(store.payload("TL")))
    assert body["badge"] == "Context — not used in the estimate"
    assert client.get("/api/v1/states/TL/context?level=tract&county=99003").status == 200
    assert client.get("/api/v1/states/TL/context?level=tract").status == 400
    assert client.get("/api/v1/states/TL/context?level=block").status == 400
    assert client.get("/api/v1/states/TL/context?county=9&level=tract").status == 400


def test_api_answers_not_built_in_words(client, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_ROOT", tmp_path)
    body = client.get("/api/v1/states/ZZ/context").json()
    assert body["status"] == "not_built" and "make context STATE=ZZ" in body["message"]
    assert client.get("/api/v1/context/us").json()["status"] == "not_built"
    assert client.get("/api/v1/states/Z1/context").status in (400, 404)


def test_api_patterns_need_declared_pairs(client, tmp_path, monkeypatch):
    monkeypatch.setattr(pat, "PREREGISTRATION_PATH", tmp_path / "preregistration.yaml")
    assert client.get("/api/v1/context/patterns?state=TL").json()["status"] == "not_declared"
    monkeypatch.setattr(pat, "PREREGISTRATION_PATH", FIXTURE / "preregistration.yaml")
    body = client.get("/api/v1/context/patterns?state=TL").json()
    assert body["status"] == "ok" and body["feeds_model"] is False
    (one,) = body["patterns"]
    # Testland has four counties: too few for a pattern, and it says so in the fixed words.
    assert one["n"] == 4 and one["rho"] is None and one["verdict"] == "no clear pattern"
    assert scan_payload(body, pattern=True) == []


# ---------------------------------------------------------------- the static files


def test_static_files_hold_no_tracts_and_equal_the_live_reply(tmp_path):
    res = write_static("TL", tmp_path)
    us = write_static_us(tmp_path, root=FIXTURE)
    assert res["written"] and us["written"]
    saved = json.loads((tmp_path / "TL" / STATE_FILE).read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(static_payload("TL")))
    assert set(saved["values"]) == {"state", "county"}
    ids = {d["id"] for d in saved["indicators"]}
    assert "tl_filer_flows" not in ids  # local app only
    live = store.payload("TL")
    for ident, cols in saved["values"]["county"].items():
        assert cols == json.loads(json.dumps(live["values"]["county"][ident]))
    raw, gz = static_size(tmp_path)
    assert 0 < gz <= int(load_settings()["static_budget_gzip_bytes"]) and raw >= gz
    assert gz == sum(
        len(gzip.compress(p.read_bytes(), 6, mtime=0))
        for p in (tmp_path / "TL" / STATE_FILE, tmp_path / "US" / "context_state.json")
    )


def test_static_skips_a_state_that_is_not_built(tmp_path):
    res = write_static("PA", tmp_path / "out", root=tmp_path)
    assert res == {"written": False, "message": "Context not built: run `make context STATE=PA`"}
    assert not (tmp_path / "out").exists()


# ---------------------------------------------------------------- banned words


def test_banned_words_rules():
    assert banned_hits("Gross rent yield") == []
    assert banned_hits("Cap rate proxy") == ["Cap rate"]
    assert banned_hits("Not a cap rate: no vacancy.", caveat=True) == []
    assert banned_hits("Institutional ownership share") == ["Institutional"]
    assert banned_hits("Large institutional buyers pay cash.", caveat=True) == []
    for text in (
        "Growth score",
        "the best county",
        "jobs drives prices",
        "this causes that",
        "it predicts growth",
        "a causal link",
    ):
        assert banned_hits(text), text
        assert banned_hits(text, caveat=True), text  # banned in caveats too
    assert banned_hits("loans moves with rents", pattern=True) == []
    for text in ("leads to", "the effect of", "because rents rose", "due to jobs"):
        assert banned_hits(text, pattern=True), text
        assert banned_hits(text) == [], text
    assert banned_hits("underscore, bestow, driveway") == []


def test_settings_keep_the_required_banned_words():
    w = load_settings()["wording"]
    must = {
        "everywhere": ["score", "best", "drives", "causes", "predicts"],
        "outside_caveats": ["cap rate", "institutional"],
        "patterns": ["effect", "leads to", "because"],
    }
    for key, words in must.items():
        for word in words:
            other = {k: [] for k in ("everywhere", "outside_caveats", "patterns")}
            only = {"wording": {**other, key: w[key]}}
            assert banned_hits(word, pattern=True, settings=only), (key, word)


def test_every_context_text_is_clean():
    settings = load_settings()
    words = {k: v for k, v in settings.items() if isinstance(v, str)}
    words.update(settings["groups"])
    words.update(settings["labels"])
    assert scan_payload(words) == []
    p = pat.load_settings()
    assert (
        scan_payload({k: v for k, v in p.items() if isinstance(v, str | dict)}, pattern=True) == []
    )
    for path in (REGISTRY_PATH, FIXTURE_REGISTRY):
        load_registry(path)  # the loader refuses banned words in any field
    assert scan_payload(store.payload("TL", level="tract", county="99001")) == []
    assert scan_payload(store.us_payload(FIXTURE)) == []
    from visionhousing.profile.registry import CONTEXT_SECTIONS

    assert scan_payload(dict(CONTEXT_SECTIONS)) == []


# ---------------------------------------------------------------- patterns


def test_spearman_handles_ties_and_constants():
    assert pat.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert pat.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert pat.spearman([1, 1, 2, 3], [1, 2, 3, 4]) == pytest.approx(0.9486833)
    assert pat.spearman([1, 1, 1], [1, 2, 3]) is None


def test_critical_value_is_computed_seeded_and_shrinks_with_n():
    a = pat.critical_value(14, alpha=0.05, draws=4000, seed=1)
    assert a == pat.critical_value(14, alpha=0.05, draws=4000, seed=1)
    b = pat.critical_value(67, alpha=0.05, draws=4000, seed=1)
    assert 0.4 < a < 0.65 and 0.15 < b < 0.35 and b < a


def test_describe_uses_only_the_fixed_words():
    s = pat.load_settings()
    rng = np.random.default_rng(3)
    geo = [f"99{i:03d}" for i in range(30)]
    xv = rng.random(30)
    strong = pat.describe(
        {"id": "p1", "x": "a", "y": "b", "question": "Q?"},
        dict(zip(geo, xv, strict=True)),
        dict(zip(geo, xv + 0.05 * rng.random(30), strict=True)),
        settings=s,
    )
    assert strong["verdict"] == "moves with" and strong["direction"] == "in the same direction"
    assert strong["interval"][0] > 0 and strong["leave_one_out"]["geoid"] in geo
    assert strong["caption"] == s["caption"].format(n=30)
    weak = pat.describe(
        {"id": "p2", "x": "a", "y": "b", "question": "Q?", "y_modeled": True},
        dict(zip(geo, xv, strict=True)),
        dict(zip(geo, rng.random(30), strict=True)),
        settings=s,
    )
    assert weak["verdict"] in (s["words"]["moves_with"], s["words"]["none"])
    if weak["interval"][0] <= 0 <= weak["interval"][1]:
        assert weak["verdict"] == "no clear pattern" and weak["direction"] == ""
    assert weak["modeled_note"] == "modeled result, not an observation"
    gaps = pat.describe(
        {"id": "p3", "x": "a", "y": "b", "question": "Q?"},
        {g: None for g in geo},
        {g: 1.0 for g in geo},
        settings=s,
    )
    assert gaps["n"] == 0 and gaps["verdict"] == "no clear pattern"  # n/a never counts
    assert scan_payload([strong, weak, gaps], pattern=True) == []


def test_pairs_are_fingerprinted_before_anything_is_computed(tmp_path):
    path = tmp_path / "preregistration.yaml"
    path.write_text(
        (FIXTURE / "preregistration.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert pat.check(path)["sha256"] == pat.fingerprint(yaml.safe_load(path.read_text()))
    text = path.read_text(encoding="utf-8").replace("higher gross", "lower gross")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(pat.NotDeclaredError, match="no longer match"):
        pat.check(path)
    with pytest.raises(pat.NotDeclaredError, match="changed after"):
        pat.declare(path)
    fresh = tmp_path / "new.yaml"
    rule = yaml.safe_load((FIXTURE / "preregistration.yaml").read_text(encoding="utf-8"))
    head = {k: rule[k] for k in ("rule_declared_on", "rule_note", "rule")}
    fresh.write_text(
        'declared_on: "2026-11-27"\npairs: []\n' + yaml.safe_dump(head), encoding="utf-8"
    )
    with pytest.raises(pat.NotDeclaredError, match="no fingerprint"):
        pat.check(fresh)
    digest = pat.declare(fresh)  # writes both fingerprints
    block = pat.check(fresh)
    assert block["sha256"] == digest and block["rule_sha256"] == pat.rule_fingerprint(block)
    many = tmp_path / "many.yaml"
    pairs = [{"id": f"p{i}", "x": "a", "y": "b", "question": "Q?"} for i in range(9)]
    many.write_text(yaml.safe_dump({"declared_on": "2026-11-27", "pairs": pairs}), encoding="utf-8")
    with pytest.raises(ContextError, match="at most 8"):
        pat.declare(many)
    bad = tmp_path / "bad.yaml"
    pairs = [{"id": "p", "x": "a", "y": "b", "question": "Do jobs lead to higher rents?"}]
    bad.write_text(yaml.safe_dump({"declared_on": "2026-11-27", "pairs": pairs}), encoding="utf-8")
    with pytest.raises(ContextError, match="banned"):
        pat.declare(bad)


# ---------------------------------------------------------------- profile keys and the CLI


def test_profile_keys_reserved_for_context_match_the_groups_and_change_no_profile():
    from visionhousing.profile.registry import CONTEXT_SECTIONS, SECTIONS

    keys = [k for k, _ in CONTEXT_SECTIONS]
    assert keys == ["migration", "employers", "buyers", "market", "sun"]
    assert dict(CONTEXT_SECTIONS) == load_settings()["groups"]
    assert not set(keys) & {k for k, _ in SECTIONS}


def test_cli_context_show_and_static(tmp_path, capsys):
    from visionhousing.cli import main

    assert main(["context", "show", "--state", "TL"]) == 0
    assert "built: tl_homes_per_100" in capsys.readouterr().out
    assert main(["context", "show", "--state", "PA", "--root", str(tmp_path)]) == 1
    assert "make context STATE=PA" in capsys.readouterr().out
    assert main(["context", "static", "--state", "TL", "--out", str(tmp_path / "web")]) == 0
    assert (tmp_path / "web" / "TL" / STATE_FILE).is_file()
