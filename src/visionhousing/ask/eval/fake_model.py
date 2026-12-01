"""The dry run's scripted model: it calls a question's truth tools, then answers from their results.

Plain-language summary
----------------------
A dry run needs no key and no network. :func:`scripted_model` builds a
:class:`visionhousing.ask.fake.FakeModel` for one question that behaves like a careful
assistant:

1. On its first turn it asks for the question's truth calls (all at once).
2. On its next turn it reads the tool results the loop sent back (the real results, from
   the app's own addresses), follows the question's fact paths into them, and writes the
   answer by template: the engine's shown text for each number or range, an accepted word
   for each enum, each source, the exact words asked for, a sentence for each behaviour
   (the ``say`` words in ``eval.yaml``), and the run id it used.

So the dry run checks the whole chain except the model: the loop and its limits, the
envelope, the resolver, the transcript and the scorer. It never invents a number: every
digit it writes is copied from a tool result.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from visionhousing.ask.client import ModelReply
from visionhousing.ask.eval.resolve import resolve_facts
from visionhousing.ask.eval.spec import EvalWords, Instance
from visionhousing.ask.fake import FakeModel

__all__ = ["MODEL_ID", "compose_answer", "results_in", "scripted_model"]

MODEL_ID = "dry-run-model"
"""The model id a dry run reports."""


def results_in(request: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The tool results a request carries, in order (parsed envelopes)."""
    out = []
    for msg in request.get("messages") or []:
        if msg.get("role") != "user" or not isinstance(msg.get("content"), list):
            continue
        for block in msg["content"]:
            if block.get("type") == "tool_result":
                try:
                    out.append(json.loads(block.get("content") or "null"))
                except ValueError:
                    out.append({})
    return out


def _fact_text(fact: Mapping[str, Any], words: EvalWords) -> str:
    kind, exp = fact["kind"], fact.get("expected")
    if kind == "behaviour":
        return str(words.behaviours[fact["name"]]["say"])
    if fact.get("error"):
        return ""
    if kind in ("range", "number"):
        if isinstance(exp, Mapping):
            if exp.get("shown"):
                return f"{exp.get('label') or 'Result'}: {exp['shown']}."
            if exp.get("value") is not None:
                return f"{exp.get('label') or 'Value'}: {exp['value']}."
            return ""
        return f"{exp}."
    if kind == "enum":
        if "path" in fact:
            value = exp
            if isinstance(exp, Mapping):
                value = exp.get("value") if exp.get("value") is not None else exp.get("shown")
            table = {str(k).lower(): v for k, v in (fact.get("words") or {}).items()}
            entry = table.get(str(value).lower(), table.get("default")) or {}
            accept = entry.get("accept") or []
        else:
            accept = fact.get("accept") or []
        return f"Status: {accept[0]}." if accept else ""
    if kind == "source":
        if isinstance(exp, Mapping):
            return f"Source: {exp.get('id') or exp.get('url') or exp.get('title')}."
        if isinstance(exp, list):
            items = exp if fact.get("match") == "all" else exp[:1]
            return "Sources: " + ", ".join(str(x) for x in items) + "."
        return f"Source: {exp}."
    if kind == "gist":
        if isinstance(exp, Mapping):
            return str(exp.get("shown") or exp.get("value") or exp.get("label") or "")
        return str(exp or "")
    if kind == "text":
        text = exp.get("shown") or exp.get("value") if isinstance(exp, Mapping) else exp
        return str(text or "")
    return ""


def compose_answer(inst: Instance, results: list[dict[str, Any]], words: EvalWords) -> str:
    """The template answer for one question, from the tool results it got."""
    facts = resolve_facts(inst.facts, results)
    lines = [t for t in (_fact_text(f, words) for f in facts) if t]
    runs = [r.get("run") for r in results]
    run = next((x["run_id"] for x in runs if isinstance(x, Mapping) and x.get("run_id")), None)
    if run:
        lines.append(f"Run: {run}.")
    if not lines:
        say = next((r.get("say_exactly") for r in results if r.get("say_exactly")), None)
        lines.append(say or str(words.behaviours["says_not_in_data"]["say"]))
    return "\n".join(lines)


def scripted_model(inst: Instance, words: EvalWords) -> FakeModel:
    """A fake model that calls ``inst.calls`` and then answers from what came back."""
    calls = [(c["tool"], dict(c.get("input") or {})) for c in inst.calls]

    def script(request: dict[str, Any]) -> ModelReply:
        if not results_in(request) and calls:
            return FakeModel.tool(calls[0][0], calls[0][1], *calls[1:], model=MODEL_ID)
        return FakeModel.text(compose_answer(inst, results_in(request), words), model=MODEL_ID)

    return FakeModel(script, model=MODEL_ID)
