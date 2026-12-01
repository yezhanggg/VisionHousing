"""What the Ask assistant sends the model each round: system blocks, tools, the last-round line.

Plain-language summary
----------------------
Each model request carries:

1. **The standing instructions** (``assumptions/ask/prompt.yaml`` ``system``), marked for
   prompt caching (``cache_control: ephemeral``), so the service can reuse them between
   rounds and asks at a lower price. They never change with the screen.
2. **The context block**, not cached, because it changes with the screen: "Context (what
   the user sees now)", then the state's name, whether it is a thin-data state, the reforms
   chosen, the setting (low, central, high), the screen and the county.
3. **The tool list** (:mod:`visionhousing.ask.tools.registry`), with the cache mark on the
   last tool, so the whole list is cached with the instructions.

On the last allowed round the loop forbids tool calls (``tool_choice: none``) and adds the
line "Tool limit reached. Answer now with the facts you have." A prompt shorter than the
model's smallest cacheable length is simply not cached; that is not an error.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from visionhousing.ask.settings import AskSettings

__all__ = ["CACHE", "context_block", "context_text", "system_blocks", "tool_list"]

CACHE = {"type": "ephemeral"}
"""The prompt-cache mark."""


def _one_line(value: Any) -> str:
    """``value`` as text on one line (line breaks and runs of spaces become one space)."""
    return " ".join(str(value).split())


def context_text(ctx: Mapping[str, Any], settings: AskSettings, *, name: str, thin: bool) -> str:
    """The uncached context block's text (words from ``prompt.yaml`` ``context``).

    The request's values are checked by shape before they get here
    (:func:`visionhousing.ask.routes.check_context`); each is also put on one line, so no
    value can start a line of its own in the block.
    """
    w = settings.context_words
    reforms = [_one_line(r) for r in ctx.get("reforms") or []]
    lines = [
        w["title"],
        w["state"].format(name=_one_line(name), code=_one_line(ctx.get("state", ""))),
        w["thin"] if thin else w["not_thin"],
        w["reforms"].format(reforms=", ".join(reforms)) if reforms else w["no_reforms"],
        w["preset"].format(preset=_one_line(ctx.get("preset") or "central")),
        w["screen"].format(route=_one_line(ctx.get("route") or "state")),
    ]
    if ctx.get("county"):
        lines.append(w["county"].format(county=_one_line(ctx["county"])))
    return "\n".join(lines)


def context_block(text: str) -> dict[str, Any]:
    """The context as a system block, with no cache mark."""
    return {"type": "text", "text": text}


def system_blocks(settings: AskSettings, context: str) -> list[dict[str, Any]]:
    """The standing instructions (cached) followed by the context block (not cached)."""
    return [
        {"type": "text", "text": settings.system, "cache_control": dict(CACHE)},
        context_block(context),
    ]


def tool_list(definitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tool definitions, with the cache mark on the last one."""
    out = copy.deepcopy(definitions)
    if out:
        out[-1]["cache_control"] = dict(CACHE)
    return out
