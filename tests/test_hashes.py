"""The one list of assumption files: classes, the run fingerprint and the disk-cache stamp."""

from __future__ import annotations

import os

import pytest

from visionhousing.api.comparison_cache import assumptions_stamp, fingerprint
from visionhousing.engine import core
from visionhousing.engine import hashes as h
from visionhousing.engine.context import load_context
from visionhousing.ledger.loader import ROOT


@pytest.fixture
def assumptions(tmp_path):
    """A copy of the assumption files, so a test may edit one."""
    folder = tmp_path / "assumptions"
    for src in (ROOT / "assumptions").rglob("*.yaml"):
        dest = folder / src.relative_to(ROOT / "assumptions")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    return folder


def _append(path, text="\n# edited\n"):
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def test_every_assumption_file_has_a_class():
    """A new file must be listed in engine.hashes, so it can never go unhashed by accident."""
    assert h.unclassified() == [], "add these files to ASSUMPTION_FILES in engine/hashes.py"
    assert set(h.classify().values()) <= set(h.CLASSES)


def test_listed_files_exist_and_classes_are_known():
    for rel, (cls, why) in h.ASSUMPTION_FILES.items():
        assert (ROOT / "assumptions" / rel).is_file(), f"{rel} is listed but missing"
        assert cls in h.CLASSES and why
    for _pattern, cls, why in h.ASSUMPTION_GLOBS:
        assert cls in h.CLASSES and why


def test_files_a_run_reads_are_engine_class():
    """Files a run reads, including those the old fingerprint left out."""
    for rel in (
        "law/statutory_rights.yaml",
        "law/timeline.yaml",
        "cost_reforms.yaml",
        "market.yaml",
        "capacity.yaml",
        "outcome.yaml",
        "law/local_readings.yaml",
        "law/zone_scope.yaml",
        "fee_schedules.yaml",
        "adu_budget_grid.yaml",
        "parameters.yaml",
        "scenarios.yaml",
        "variants.yaml",
        "transfer.yaml",
        "backtest.yaml",
        "law/hooks.yaml",
        "calibration/adu_fit.yaml",
        "calibration/baseline_reliability.yaml",
        "calibration/growth_coverage.yaml",
    ):
        assert h.assumption_class(rel) == h.ENGINE, rel
    assert h.assumption_class("context/indicators.yaml") == h.CONTEXT
    assert h.assumption_class("context/sub/patterns.yaml") == h.CONTEXT
    assert h.assumption_class("answers.yaml") == h.WORDS
    assert h.assumption_class("ask/settings.yaml") == h.ASK
    assert h.assumption_class("ask/questions/law.yaml") == h.ASK
    assert h.assumption_class("brand_new.yaml") is None


def test_unlisted_file_counts_as_engine(assumptions):
    before = h.engine_files_hash(assumptions)
    (assumptions / "brand_new.yaml").write_text("a: 1\n", encoding="utf-8")
    assert h.unclassified(assumptions) == ["brand_new.yaml"]
    assert h.engine_files_hash(assumptions) != before


def test_words_only_edit_keeps_the_numeric_key(assumptions):
    engine = h.engine_files_hash(assumptions)
    numeric = assumptions_stamp(assumptions)
    text = assumptions_stamp(assumptions, words=True)
    for rel in ("answers.yaml", "cards.yaml", "limits.yaml", "evidence/states/pa.yaml"):
        _append(assumptions / rel)
    assert h.engine_files_hash(assumptions) == engine
    assert assumptions_stamp(assumptions) == numeric
    # a cache that stores generated text still refreshes it
    assert assumptions_stamp(assumptions, words=True) != text


@pytest.mark.parametrize(
    "rel",
    ["parameters.yaml", "law/statutory_rights.yaml", "outcome.yaml", "calibration/adu_fit.yaml"],
)
def test_parameter_edit_changes_the_numeric_key(assumptions, rel):
    engine = h.engine_files_hash(assumptions)
    numeric = assumptions_stamp(assumptions)
    _append(assumptions / rel)
    assert h.engine_files_hash(assumptions) != engine
    assert assumptions_stamp(assumptions) != numeric


def test_context_edits_touch_no_engine_hash(assumptions, tmp_path):
    engine = h.engine_files_hash(assumptions)
    numeric = assumptions_stamp(assumptions)
    text = assumptions_stamp(assumptions, words=True)
    ctx_before = h.context_hash(assumptions, package=tmp_path / "none")
    (assumptions / "context").mkdir(exist_ok=True)
    (assumptions / "context" / "indicators.yaml").write_text("a: 1\n", encoding="utf-8")
    assert h.engine_files_hash(assumptions) == engine
    assert assumptions_stamp(assumptions) == numeric
    assert assumptions_stamp(assumptions, words=True) == text
    assert h.context_hash(assumptions, package=tmp_path / "none") != ctx_before


def test_context_package_is_out_of_the_code_fingerprint(tmp_path):
    pkg = tmp_path / "pkg"
    for rel in ("engine/run.py", "profile/context.py", "context/schema.py"):
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        (pkg / rel).write_text(f"# {rel}\n", encoding="utf-8")
    code = h._code_hash.__wrapped__(str(pkg))
    ctx = h.context_hash(tmp_path / "no-assumptions", package=pkg)
    (pkg / "context" / "schema.py").write_text("# edited\n", encoding="utf-8")
    (pkg / "context" / "indicators").mkdir()
    (pkg / "context" / "indicators" / "jobs.py").write_text("# new\n", encoding="utf-8")
    assert h._code_hash.__wrapped__(str(pkg)) == code
    assert h.context_hash(tmp_path / "no-assumptions", package=pkg) != ctx
    # a module merely named "context" elsewhere stays in the code fingerprint
    (pkg / "profile" / "context.py").write_text("# edited\n", encoding="utf-8")
    assert h._code_hash.__wrapped__(str(pkg)) != code


def test_ask_edits_touch_no_engine_hash(assumptions, tmp_path):
    """The Ask assistant's settings, prompt and questions move no number and no cache key."""
    engine = h.engine_files_hash(assumptions)
    numeric = assumptions_stamp(assumptions)
    text = assumptions_stamp(assumptions, words=True)
    ask_before = h.ask_hash(assumptions, package=tmp_path / "none")
    (assumptions / "ask" / "questions").mkdir(parents=True, exist_ok=True)
    (assumptions / "ask" / "questions" / "new.yaml").write_text("a: 1\n", encoding="utf-8")
    for rel in ("ask/prompt.yaml", "ask/settings.yaml", "ask/tools.yaml"):
        if (assumptions / rel).is_file():
            _append(assumptions / rel)
    assert h.unclassified(assumptions) == []
    assert h.engine_files_hash(assumptions) == engine
    assert assumptions_stamp(assumptions) == numeric
    assert assumptions_stamp(assumptions, words=True) == text  # the reply caches' stamp too
    assert h.ask_hash(assumptions, package=tmp_path / "none") != ask_before


def test_ask_package_is_out_of_the_code_fingerprint(tmp_path):
    pkg = tmp_path / "pkg"
    for rel in ("engine/run.py", "api/ask.py", "ask/loop.py", "context/schema.py"):
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        (pkg / rel).write_text(f"# {rel}\n", encoding="utf-8")
    code = h._code_hash.__wrapped__(str(pkg))
    ask = h.ask_hash(tmp_path / "no-assumptions", package=pkg)
    ctx = h.context_hash(tmp_path / "no-assumptions", package=pkg)
    (pkg / "ask" / "loop.py").write_text("# edited\n", encoding="utf-8")
    (pkg / "ask" / "tools").mkdir()
    (pkg / "ask" / "tools" / "law.py").write_text("# new\n", encoding="utf-8")
    assert h._code_hash.__wrapped__(str(pkg)) == code
    assert h.ask_hash(tmp_path / "no-assumptions", package=pkg) != ask
    assert h.context_hash(tmp_path / "no-assumptions", package=pkg) == ctx  # each has its own
    # the one-line shim in api/ stays inside the code fingerprint (it is part of the app)
    (pkg / "api" / "ask.py").write_text("# edited\n", encoding="utf-8")
    assert h._code_hash.__wrapped__(str(pkg)) != code


def test_the_real_ask_package_adds_nothing_to_the_code_fingerprint(tmp_path):
    """The installed package's code hash equals that of a copy with ``ask/`` removed."""
    pkg = h.PACKAGE_DIR
    copy = tmp_path / "visionhousing"
    for path in pkg.rglob("*.py"):
        rel = path.relative_to(pkg)
        if rel.parts[0] == h.ASK_PACKAGE:
            continue
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        (copy / rel).write_bytes(path.read_bytes())
    assert (pkg / h.ASK_PACKAGE / "loop.py").is_file()
    assert h._code_hash.__wrapped__(str(copy)) == h.code_hash()


def test_touched_but_identical_file_keeps_the_stamp(assumptions):
    """A server restart, a copy or a touch must reuse a warm cache."""
    numeric = assumptions_stamp(assumptions)
    engine = h.engine_files_hash(assumptions)
    for rel in ("parameters.yaml", "answers.yaml", "law/local_readings.yaml"):
        st = (assumptions / rel).stat()
        os.utime(assumptions / rel, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    h._stamp.cache_clear()  # as after a restart
    assert assumptions_stamp(assumptions) == numeric
    assert h.engine_files_hash(assumptions) == engine


def test_run_fingerprint_and_cache_key_follow_an_engine_file(assumptions, monkeypatch):
    """Editing statutory_rights.yaml changes the run's assumption hash and every cache key.

    A running server therefore never serves the old result.
    """
    ctx = load_context("TL")
    key = core._key(ctx, {"adu": {}}, {}, 0, 60, None)
    shared = fingerprint(ctx, seed=0, draws=60)
    monkeypatch.setattr(h, "ASSUMPTIONS_DIR", assumptions)
    assert load_context("TL").calibration_hash == ctx.calibration_hash  # same bytes
    _append(assumptions / "law" / "statutory_rights.yaml")
    edited = load_context("TL")
    assert edited.calibration_hash != ctx.calibration_hash
    assert core._key(edited, {"adu": {}}, {}, 0, 60, None) != key
    assert fingerprint(edited, seed=0, draws=60) != shared


def test_words_edit_keeps_the_run_fingerprint(assumptions, monkeypatch):
    monkeypatch.setattr(h, "ASSUMPTIONS_DIR", assumptions)
    ctx = load_context("TL")
    _append(assumptions / "answers.yaml")
    _append(assumptions / "cards.yaml")
    (assumptions / "context").mkdir(exist_ok=True)
    (assumptions / "context" / "settings.yaml").write_text("a: 1\n", encoding="utf-8")
    (assumptions / "ask").mkdir(exist_ok=True)
    (assumptions / "ask" / "prompt.yaml").write_text("system: changed\n", encoding="utf-8")
    again = load_context("TL")
    assert again.calibration_hash == ctx.calibration_hash
    assert core._key(again, {"adu": {}}, {}, 0, 60, None) == core._key(
        ctx, {"adu": {}}, {}, 0, 60, None
    )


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
)
"""The packages whose code can change an estimate."""

WALLED = (
    "visionhousing.context",
    "visionhousing.api.context",
    "visionhousing.ask",
    "visionhousing.api.ask",
)
"""Packages that never feed a number (the state context layer and the Ask assistant)."""


def _imports(path, package):
    """Absolute names of every module imported by one file (relative imports resolved)."""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                mod = ".".join([*base, *([node.module] if node.module else [])])
            else:
                mod = node.module or ""
            yield mod
            yield from (f"{mod}.{a.name}" for a in node.names)


def test_model_never_imports_the_context_layer():
    """Why the context layer and the Ask assistant may stay out of the fingerprints.

    Nothing that makes a number reads them.

    Walks the syntax tree (a text search would trip on ``engine.context``).
    """
    pkg = h.PACKAGE_DIR
    bad = []
    for name in MODEL_PACKAGES:
        for path in sorted((pkg / name).rglob("*.py")):
            rel = path.relative_to(pkg.parent).with_suffix("")
            package = ".".join(rel.parts[:-1])  # a module's package, or an __init__'s own
            for mod in _imports(path, package):
                if any(mod == w or mod.startswith(w + ".") for w in WALLED):
                    bad.append(f"{path.relative_to(pkg)} imports {mod}")
    assert bad == []


def _top_imports(path, package):
    """Like :func:`_imports`, for the imports that run when the module loads (module level)."""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                mod = ".".join([*base, *([node.module] if node.module else [])])
            else:
                mod = node.module or ""
            yield mod
            yield from (f"{mod}.{a.name}" for a in node.names)


def test_nothing_a_model_module_loads_reaches_the_ask_assistant():
    """The import-time closure: loading any model module never loads the Ask assistant."""
    pkg = h.PACKAGE_DIR
    files = {
        ".".join(p.relative_to(pkg.parent).with_suffix("").parts).removesuffix(".__init__"): p
        for p in pkg.rglob("*.py")
    }
    graph = {}
    for name, path in files.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        edges = set()
        for mod in _top_imports(path, package):
            parts = mod.split(".")
            edges |= {".".join(parts[:i]) for i in range(1, len(parts) + 1)} & files.keys()
        graph[name] = edges
    start = [n for n in files if n.split(".")[1:2] and n.split(".")[1] in MODEL_PACKAGES]
    seen, stack = set(), list(start)
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(graph[node])
    walled = ("visionhousing.ask", "visionhousing.api.ask")
    assert sorted(m for m in seen if any(m == w or m.startswith(w + ".") for w in walled)) == []
