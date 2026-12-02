"""The estimate path uses no language model: no assistant import, no network, no model call.

It imports nothing from the assistant, makes no network call and never reaches a model during
a Testland run.

Plain-language summary
----------------------
Every number the product shows comes from the engine. This file proves that the path that
makes those numbers (engine, reforms, report, the run, compare and export code behind the web
addresses, and the static exporter) has no AI in it, in three ways:

1. **Import graph.** Reading the source (not running it), the modules on the run path reach
   no module of ``visionhousing.ask`` and no model library, directly or through each other,
   at the top of a file or inside a function. ``api/app.py`` is the server shell that adds
   every address, the optional assistant's too, so it is the one place left out of the walk;
   the assistant's own addresses are tested in ``tests/test_assistant_setting.py``.
2. **A run in a fresh Python with the network blocked.** A Testland run, a comparison row and
   the CSV and HTML exports run with every socket call raising; afterwards no
   ``visionhousing.ask`` module is loaded.
3. **The web addresses.** ``POST /run``, ``POST /compare`` and ``GET /export/{csv,html,json}``
   answer 200 for Testland with sockets blocked and the model client set to fail if built.
"""

from __future__ import annotations

import ast
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests.asgi_client import AsgiClient
from visionhousing.api import create_app

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "visionhousing"
API = "/api/v1"

RUN_PATH = (
    "visionhousing.engine",
    "visionhousing.scenarios",
    "visionhousing.report",
    "visionhousing.api.runner",
    "visionhousing.api.service",
    "visionhousing.api.views",
    "visionhousing.api.models",
    "visionhousing.api.comparison_cache",
    "visionhousing.export_static",
)
"""Where the walk starts: the code that makes, compares and exports a run."""

SERVER_SHELL = "visionhousing.api.app"
"""Adds every address (the assistant's included); its own test covers the assistant switch."""

MODEL_LIBRARIES = ("anthropic", "openai", "google.generativeai", "cohere", "mistralai", "litellm")
MODEL_HOSTS = ("api.anthropic.com", "api.openai.com", "generativelanguage.googleapis.com")


def _file_of(module: str) -> Path | None:
    path = PACKAGE.parent.joinpath(*module.split("."))
    if (path / "__init__.py").is_file():
        return path / "__init__.py"
    if path.with_suffix(".py").is_file():
        return path.with_suffix(".py")
    return None


def _imports(module: str, path: Path) -> set[str]:
    """Every module name an ``import`` in the file names, top level or inside a function."""
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = module.split(".")
                if path.name != "__init__.py":
                    parts = parts[:-1]
                parts = parts[: len(parts) - (node.level - 1)]
                base = ".".join(parts + ([base] if base else []))
            out.add(base)
            out |= {f"{base}.{a.name}" for a in node.names}
    return out


def _walk(seeds: tuple[str, ...]) -> tuple[dict[str, str | None], set[str]]:
    """Package modules reached from ``seeds`` (with who reached each) and outside names named."""
    reached: dict[str, str | None] = {}
    outside: set[str] = set()
    todo: list[tuple[str, str | None]] = [(s, None) for s in seeds]
    while todo:
        module, by = todo.pop()
        if module in reached or module == SERVER_SHELL:
            continue
        path = _file_of(module)
        if path is None:
            continue
        reached[module] = by
        parts = module.split(".")
        todo += [(".".join(parts[:i]), module) for i in range(1, len(parts))]
        for name in _imports(module, path):
            if name.split(".")[0] == "visionhousing":
                todo.append((name, module))
            else:
                outside.add(name)
    return reached, outside


def _chain(reached: dict[str, str | None], module: str) -> str:
    steps = []
    while module:
        steps.append(module)
        module = reached[module]  # type: ignore[assignment]
    return " <- ".join(steps)


def test_the_walk_covers_the_run_path():
    reached, _ = _walk(RUN_PATH)
    for seed in RUN_PATH:
        assert seed in reached, seed
    assert len(reached) > 100  # the engine alone is far larger: the walk really followed imports


def test_run_path_imports_nothing_from_the_assistant():
    reached, _ = _walk(RUN_PATH)
    bad = sorted(
        m for m in reached if m == "visionhousing.ask" or m.startswith("visionhousing.ask.")
    )
    assert not bad, "\n".join(_chain(reached, m) for m in bad)


def test_run_path_imports_no_model_library_and_names_no_model_service():
    reached, outside = _walk(RUN_PATH)
    libraries = sorted(
        n for n in outside if n.split(".")[0] in {m.split(".")[0] for m in MODEL_LIBRARIES}
    )
    assert not libraries
    for module in reached:
        text = _file_of(module).read_text(encoding="utf-8")  # type: ignore[union-attr]
        assert not [h for h in MODEL_HOSTS if h in text], module


FRESH_RUN = r"""
import json, socket, sys
tried = []
def refuse(*a, **k):
    tried.append(repr(a[:2]))
    raise OSError("network blocked in this test")
socket.socket.connect = refuse
socket.socket.connect_ex = refuse
socket.create_connection = refuse
socket.getaddrinfo = refuse

from visionhousing import engine
from visionhousing.api import service

result = engine.run("TL", ["adu", "fees", "parking"], None, seed=3, draws=200)
row = service.compare_rows("adu", result)
csv_bytes = service.export_csv(result)
html_bytes = service.export_html(result)
ask = sorted(m for m in sys.modules if m.startswith(("visionhousing.ask.", "visionhousing.ask")))
models = sorted(m for m in sys.modules if m.split(".")[0] in ("anthropic", "openai"))
print(json.dumps({"tried": tried, "ask": ask, "models": models, "row": bool(row),
                  "csv": len(csv_bytes), "html": len(html_bytes)}))
"""


def test_a_testland_run_in_a_fresh_python_loads_no_assistant_and_opens_no_socket():
    env = {"PYTHONPATH": str(ROOT / "src") + ":" + str(ROOT), "PATH": "/usr/bin:/bin"}
    out = subprocess.run(  # noqa: S603 (fixed command, no shell)
        [sys.executable, "-c", FRESH_RUN],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["tried"] == [], got["tried"]
    assert got["ask"] == [] and got["models"] == []
    assert got["row"] and got["csv"] > 0 and got["html"] > 0


@pytest.fixture
def blocked(monkeypatch):
    """Every socket call raises, and building the model client fails the test."""
    tried: list[str] = []

    def refuse(*args, **kwargs):
        tried.append(repr(args[:2]))
        raise OSError("network blocked in this test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)

    from visionhousing.ask import client as model_client

    def no_model(*args, **kwargs):
        tried.append("model client built")
        raise AssertionError("the estimate path built a model client")

    monkeypatch.setattr(model_client.AnthropicClient, "__init__", no_model)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return tried


QUERY = "s=TL&r=adu,fees&seed=4&draws=200"


def test_run_compare_and_export_addresses_make_no_model_or_network_call(blocked, tmp_path):
    client = AsgiClient(create_app(packs_dir=tmp_path / "packs", web_dir=tmp_path / ".no-web"))
    body = {"state": "TL", "reforms": ["adu", "fees"], "seed": 4, "draws": 200}
    assert client.post(f"{API}/run", body).status == 200
    assert client.post(f"{API}/compare", body).status == 200
    for fmt in ("csv", "json", "html"):
        assert client.get(f"{API}/export/{fmt}?{QUERY}").status == 200, fmt
    assert blocked == []
