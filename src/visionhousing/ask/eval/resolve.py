"""Fill in a question's expected values by running its truth calls (no model involved).

Plain-language summary
----------------------
A question spec never holds an expected number. It names the tool calls whose results hold
the truth (``calls``) and points into those results with paths (``calls[0].facts[0]``).
This module:

1. runs the calls through the same tool registry the assistant uses
   (:func:`run_calls`), so the expected values are exactly what a tool returns today;
2. follows each fact's path into the results (:func:`resolve_path`,
   :func:`resolve_facts`). A path that leads nowhere is an error on that fact, and the
   question then counts as unresolved, never as passed.

Saved transcripts keep the truth results, so a saved run can be scored again later
(:mod:`visionhousing.ask.eval.run`, ``--rescore``) without running any tool.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from typing import Any

from visionhousing.ask.eval.spec import SpecError, parse_path
from visionhousing.ask.tools.registry import ToolContext, ToolRegistry

__all__ = ["PathError", "resolve_facts", "resolve_path", "run_calls"]


class PathError(LookupError):
    """A path leads nowhere in the results."""


def run_calls(
    calls: Sequence[Mapping[str, Any]], registry: ToolRegistry, tc: ToolContext
) -> list[dict[str, Any]]:
    """Run each truth call; returns ``[{tool, input, asked, result}]``.

    ``input`` is the input as used (state filled in), ``asked`` as written in the question,
    ``result`` the checked envelope.
    """
    out = []
    for c in calls:
        used, env = registry.run(str(c["tool"]), dict(c.get("input") or {}), tc)
        asked = dict(c.get("input") or {})
        out.append({"tool": c["tool"], "input": used, "asked": asked, "result": env})
    return out


def _select(items: Any, step: tuple[str, Any], path: str) -> Any:
    kind, arg = step
    if kind == "key":
        if not isinstance(items, Mapping) or arg not in items:
            raise PathError(f"{path}: no key {arg!r}")
        return items[arg]
    if kind == "index":
        if not isinstance(items, list) or not -len(items) <= arg < len(items):
            raise PathError(f"{path}: no item [{arg}]")
        return items[arg]
    key, op, words = arg
    if not isinstance(items, list):
        raise PathError(f"{path}: [{key}{op}{words}] needs a list")
    for item in items:
        if not isinstance(item, Mapping) or item.get(key) is None:
            continue
        value = str(item[key])
        if (op == "=" and value == words) or (op == "~" and words.lower() in value.lower()):
            return item
    raise PathError(f"{path}: nothing with {key}{op}{words}")


def resolve_path(path: str, results: Sequence[Mapping[str, Any]]) -> Any:
    """The value a path points at, in a list of envelopes (``calls[n]`` = the n-th result)."""
    try:
        steps = parse_path(path)
    except SpecError as exc:
        raise PathError(str(exc)) from None
    node: Any = list(results)
    for step in steps:
        node = _select(node, step, path)
    if node is None:
        raise PathError(f"{path}: the value is empty")
    return copy.deepcopy(node)


def resolve_facts(
    facts: Sequence[Mapping[str, Any]], results: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Each fact with ``expected`` (the value its path points at) or ``error`` filled.

    A result that is not ``ok`` still resolves (``calls[0].say_exactly`` is a valid truth).
    """
    out = []
    for f in facts:
        row = dict(f)
        row["expected"], row["error"] = None, None
        if "path" in f:
            try:
                row["expected"] = resolve_path(str(f["path"]), results)
            except PathError as exc:
                row["error"] = str(exc)
        out.append(row)
    return out
