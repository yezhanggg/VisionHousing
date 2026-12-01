"""The Ask assistant's loop: ask the model, run the tools it asks for, repeat, return the answer.

Plain-language summary
----------------------
:func:`run_ask` runs one ask on the server:

1. Send the conversation so far, the system blocks and the tool list to the model.
2. If the model asks for tools, run each one (:meth:`ToolRegistry.run`, which reads the app's
   own addresses in memory), and send the results back as the next message.
3. Repeat until the model writes an answer without asking for a tool, or the round limit
   (``max_rounds``, default 6) is reached. On the last round tool calls are switched off
   (``tool_choice: none``) and the line "Tool limit reached. Answer now with the facts you
   have." goes with the tool results, so the model must answer from what it has.

Each round is one model request, counted by the daily cap before it is sent. Each reply is
capped at ``max_output_tokens``. The result (:class:`AskResult`) holds the answer, one step
per tool call (tool, input, status, source ids, run id), the run ids seen, the model id, the
number of rounds, the summed token counts and why the loop stopped.

Nothing about the question or the answer is logged: only counts.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from visionhousing.ask.client import USAGE_KEYS, ModelClient
from visionhousing.ask.limits import DailyCap
from visionhousing.ask.prompt import tool_list
from visionhousing.ask.settings import AskSettings
from visionhousing.ask.tools.registry import ToolContext, ToolRegistry

__all__ = ["AskResult", "run_ask", "to_messages"]

LOG = logging.getLogger("visionhousing.ask")

AUTO = {"type": "auto"}
NONE = {"type": "none"}


@dataclass
class AskResult:
    """One finished ask (the reply of ``POST /api/v1/ask``)."""

    answer: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    runs: list[str] = field(default_factory=list)
    model: str = ""
    rounds: int = 0
    usage: dict[str, int] = field(default_factory=lambda: dict.fromkeys(USAGE_KEYS, 0))
    stop: str = "end_turn"

    def to_dict(self) -> dict[str, Any]:
        """The reply as plain JSON-ready data."""
        return asdict(self)


def to_messages(turns: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The person's turns ``[{role, text}]`` as Messages API messages (text only)."""
    return [{"role": str(t["role"]), "content": str(t["text"])} for t in turns]


def _step(name: str, used: dict[str, Any], env: dict[str, Any]) -> dict[str, Any]:
    run = env.get("run") or {}
    ids: list[str] = []
    for s in env.get("sources") or []:
        if s.get("id") and s["id"] not in ids:
            ids.append(str(s["id"]))
    for f in env.get("facts") or []:
        for sid in f.get("source_ids") or []:
            if sid not in ids:
                ids.append(str(sid))
    return {
        "tool": name,
        "input": used,
        "status": env.get("status"),
        "sources": ids,
        "run_id": run.get("run_id"),
    }


def run_ask(
    turns: Sequence[Mapping[str, Any]],
    *,
    system: list[dict[str, Any]],
    client: ModelClient,
    registry: ToolRegistry,
    tool_context: ToolContext,
    settings: AskSettings,
    daily_cap: DailyCap | None = None,
) -> AskResult:
    """Run one ask to its answer.

    Args:
        turns: The conversation, oldest first, ending with the person's question.
        system: System blocks (:func:`visionhousing.ask.prompt.system_blocks`).
        client: The model (real or fake).
        registry: The tools.
        tool_context: What the tools read through (the app caller and the screen context).
        settings: Limits and words.
        daily_cap: Counts each model request; raises
            :class:`~visionhousing.ask.limits.LimitError` when the day's are used up.

    Raises:
        ModelError: The model service failed.
        LimitError: The daily cap was reached (possibly mid-ask).
    """
    messages = to_messages(turns)
    tools = tool_list(registry.definitions())
    result = AskResult(answer="", model=getattr(client, "model", "") or settings.model)
    for rnd in range(1, settings.max_rounds + 1):
        final = rnd == settings.max_rounds
        if daily_cap is not None:
            daily_cap.take()
        reply = client.create(
            system=system,
            tools=tools,
            messages=messages,
            tool_choice=NONE if final else AUTO,
            max_tokens=settings.max_output_tokens,
        )
        result.rounds = rnd
        result.model = reply.model or result.model
        for key in USAGE_KEYS:
            result.usage[key] += int(reply.usage.get(key, 0))
        calls = reply.tool_calls
        if final or not calls or reply.stop_reason == "max_tokens":
            result.answer = reply.text
            if reply.stop_reason == "max_tokens":
                result.stop = "max_tokens"
            elif calls:
                result.stop = "round_limit"
            else:
                result.stop = "end_turn"
            break
        messages.append({"role": "assistant", "content": reply.content})
        results: list[dict[str, Any]] = []
        for call in calls:
            used, env = registry.run(call["name"], call.get("input"), tool_context)
            step = _step(call["name"], used, env)
            result.steps.append(step)
            if step["run_id"] and step["run_id"] not in result.runs:
                result.runs.append(step["run_id"])
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call["id"],
                    "content": json.dumps(env, ensure_ascii=False, separators=(",", ":")),
                }
            )
        if rnd + 1 == settings.max_rounds:
            results.append({"type": "text", "text": settings.final_round})
        messages.append({"role": "user", "content": results})
    if not result.answer:
        result.answer = settings.message("no_answer")
    LOG.info(
        "ask finished: %d rounds, %d tool calls, stop %s",
        result.rounds,
        len(result.steps),
        result.stop,
    )
    return result
