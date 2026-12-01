"""The Ask tools: how a tool is described, found and run.

Plain-language summary
----------------------
A tool has two halves:

1. **Words** in ``assumptions/ask/tools.yaml``: its name, a description for the model and a
   JSON Schema of its input. These are sent to the model.
2. **An executor**: a Python function ``(args, tool_context) -> envelope`` listed in an
   ``EXECUTORS`` dictionary of a module in this package (every module except ``envelope``
   and ``registry``). It reads the app's own addresses in memory through
   :class:`ToolContext` and copies the records into the envelope
   (:mod:`visionhousing.ask.tools.envelope`). It never works out a number.

:func:`load_registry` pairs the two. A described tool without an executor is not sent to
the model (it is listed in :attr:`ToolRegistry.missing`); an executor without a description,
or a name defined twice, stops with :class:`RegistryError`.

:meth:`ToolRegistry.run` runs one call: it fills ``state`` from the screen when the schema has
one and the model left it out, catches any failure (the model gets an ``unavailable`` result;
only the error's kind is logged, never the input), checks the result and trims it to the size
limit.
"""

from __future__ import annotations

import importlib
import json
import logging
import pkgutil
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ask.settings import AskSettings
from visionhousing.ask.tools import envelope as env_mod

__all__ = [
    "Executor",
    "RegistryError",
    "Tool",
    "ToolContext",
    "ToolRegistry",
    "load_registry",
    "load_tool_words",
]

LOG = logging.getLogger("visionhousing.ask")

SKIP_MODULES = frozenset({"envelope", "registry"})
"""Modules of this package that hold no executors."""

Caller = Callable[..., tuple[int, bytes]]


class RegistryError(ValueError):
    """The tool words and the executors do not match."""


@dataclass(frozen=True)
class ToolContext:
    """What an executor may use.

    Attributes:
        call: The app's in-memory caller (:func:`visionhousing.api.answers.app_caller`):
            ``call(method, path, body) -> (status, raw bytes)``.
        api: The address prefix, ``/api/v1``.
        context: The checked screen context ``{state, reforms, overrides, preset, route,
            param, county}``.
        settings: The assistant's settings.
    """

    call: Caller
    api: str
    context: Mapping[str, Any]
    settings: AskSettings

    def _send(self, method: str, path: str, body: Any, query: Mapping[str, Any]) -> tuple[int, Any]:
        target = f"{self.api}{path}"
        pairs = [(k, v) for k, v in query.items() if v is not None]
        if pairs:
            target += ("&" if "?" in target else "?") + urllib.parse.urlencode(pairs, doseq=True)
        status, raw = self.call(method, target, body)
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = None
        return status, parsed

    def get(self, path: str, **query: Any) -> tuple[int, Any]:
        """GET ``/api/v1<path>`` in memory; returns ``(status, parsed JSON or None)``."""
        return self._send("GET", path, None, query)

    def post(self, path: str, payload: Any) -> tuple[int, Any]:
        """POST ``payload`` to ``/api/v1<path>`` in memory; returns ``(status, JSON or None)``."""
        return self._send("POST", path, payload, {})


Executor = Callable[[dict[str, Any], ToolContext], dict[str, Any]]


@dataclass(frozen=True)
class Tool:
    """One tool: the words the model sees and the function that answers."""

    name: str
    description: str
    input_schema: dict[str, Any]
    run: Executor
    order: int = 100

    def definition(self) -> dict[str, Any]:
        """The tool as the Messages API expects it (no cache mark; the prompt adds that)."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass
class ToolRegistry:
    """The tools the model may call, in the order they are sent."""

    tools: dict[str, Tool] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)

    def definitions(self) -> list[dict[str, Any]]:
        """Tool definitions sorted by (order, name)."""
        ordered = sorted(self.tools.values(), key=lambda t: (t.order, t.name))
        return [t.definition() for t in ordered]

    def names(self) -> list[str]:
        """Tool names in the order they are sent."""
        return [d["name"] for d in self.definitions()]

    def run(self, name: str, args: Any, tc: ToolContext) -> tuple[dict[str, Any], dict[str, Any]]:
        """Run one call. Returns ``(the input used, the checked and trimmed result)``."""
        settings = tc.settings
        args = dict(args) if isinstance(args, dict) else {}
        tool = self.tools.get(name)
        if tool is None:
            result = env_mod.unavailable([f"There is no tool named {name[:60]}."])
            return args, result
        props = (tool.input_schema or {}).get("properties") or {}
        if "state" in props:
            state = args.get("state") or tc.context.get("state") or "TL"
            args["state"] = str(state).upper()[:2]
        try:
            result = tool.run(args, tc)
        except Exception as exc:
            LOG.warning("ask tool %s failed: %s", name, type(exc).__name__)
            result = env_mod.unavailable([settings.message("tool_failed")])
        problems = env_mod.check_envelope(result)
        if problems:
            LOG.warning(
                "ask tool %s returned a malformed result (%d problems)", name, len(problems)
            )
            result = env_mod.unavailable([settings.message("tool_failed")])
        result = env_mod.trim(
            result, settings.max_result_chars, settings.message("more_rows", n="{n}")
        )
        return args, result


def load_tool_words(folder: Path | str | None = None) -> dict[str, dict[str, Any]]:
    """The ``tools:`` map of ``tools.yaml`` (name -> description, input_schema, order)."""
    from visionhousing.ask.settings import ASK_DIR

    path = Path(folder or ASK_DIR) / "tools.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    tools = data.get("tools") or {}
    if not isinstance(tools, dict):
        raise RegistryError("tools.yaml: 'tools' must be a mapping")
    for name, entry in tools.items():
        if not isinstance(entry, dict) or not entry.get("description"):
            raise RegistryError(f"tools.yaml: {name} needs a description")
        schema = entry.get("input_schema")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise RegistryError(f"tools.yaml: {name} needs an input_schema of type object")
    return tools


def _discover() -> dict[str, Executor]:
    """Every ``EXECUTORS`` entry of the modules in this package."""
    import visionhousing.ask.tools as pkg

    found: dict[str, Executor] = {}
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if info.name in SKIP_MODULES or info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{pkg.__name__}.{info.name}")
        for name, fn in (getattr(module, "EXECUTORS", None) or {}).items():
            if name in found:
                raise RegistryError(f"tool {name} is defined twice")
            found[name] = fn
    return found


def load_registry(
    folder: Path | str | None = None,
    executors: Mapping[str, Executor] | None = None,
) -> ToolRegistry:
    """Pair the words in ``tools.yaml`` with the executors found in this package.

    Args:
        folder: Where ``tools.yaml`` is (default ``assumptions/ask``).
        executors: Use these instead of the discovered ones (tests).

    Raises:
        RegistryError: An executor has no words, or the words are malformed.
    """
    words = load_tool_words(folder)
    found = dict(executors) if executors is not None else _discover()
    unknown = sorted(set(found) - set(words))
    if unknown:
        raise RegistryError(f"executors without words in tools.yaml: {', '.join(unknown)}")
    reg = ToolRegistry()
    for name, entry in words.items():
        if name not in found:
            reg.missing.append(name)
            continue
        reg.tools[name] = Tool(
            name=name,
            description=" ".join(str(entry["description"]).split()),
            input_schema=entry["input_schema"],
            run=found[name],
            order=int(entry.get("order", 100)),
        )
    return reg
