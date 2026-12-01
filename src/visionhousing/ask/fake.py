"""A scripted stand-in for the model, for tests and dry runs (no key, no network).

Plain-language summary
----------------------
:class:`FakeModel` answers the loop's requests from a script instead of a real model. The
script is either a list of replies, handed out one per request, or a function that gets the
request (the same dict the real client would send) and returns a reply. Every request is
kept in :attr:`FakeModel.requests`, so a test can check what the loop sent: the cache marks,
the context block, the tool list, ``tool_choice`` on the last round, the token cap.

Build replies with :meth:`FakeModel.text`, :meth:`FakeModel.tool` or :meth:`FakeModel.reply`.
"""

from __future__ import annotations

import copy
import itertools
from collections.abc import Callable, Sequence
from typing import Any

from visionhousing.ask.client import ModelError, ModelReply, build_request

__all__ = ["FakeModel"]

Script = Sequence[ModelReply | Exception] | Callable[[dict[str, Any]], ModelReply]


class FakeModel:
    """A model that follows a script.

    Args:
        script: Replies in order (an ``Exception`` in the list is raised for that request),
            or a function ``request -> reply``. When a list runs out, the last reply repeats.
        model: The model id the fake reports.
    """

    _ids = itertools.count(1)

    def __init__(self, script: Script, model: str = "fake-model"):
        self.script = script
        self.model = model
        self.requests: list[dict[str, Any]] = []

    # ---------------------------------------------------------------- reply builders

    @classmethod
    def reply(
        cls,
        blocks: list[dict[str, Any]],
        *,
        stop_reason: str | None = None,
        usage: dict[str, int] | None = None,
        model: str = "fake-model",
    ) -> ModelReply:
        """A reply made of the given blocks (stop reason inferred from the blocks if not given)."""
        if stop_reason is None:
            stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
        return ModelReply(
            content=blocks,
            stop_reason=stop_reason,
            model=model,
            usage=dict(usage or {"input_tokens": 10, "output_tokens": 5}),
        )

    @classmethod
    def text(cls, text: str, **kw: Any) -> ModelReply:
        """A final text answer."""
        return cls.reply([{"type": "text", "text": text}], **kw)

    @classmethod
    def tool(
        cls, name: str, args: dict[str, Any] | None = None, *more: tuple, **kw: Any
    ) -> ModelReply:
        """A reply that calls ``name`` with ``args`` (``more`` adds ``(name, args)`` calls)."""
        calls = [(name, args or {}), *more]
        blocks = [
            {"type": "tool_use", "id": f"call_{next(cls._ids)}", "name": n, "input": dict(a)}
            for n, a in calls
        ]
        return cls.reply(blocks, **kw)

    # ---------------------------------------------------------------- the interface

    def create(
        self,
        *,
        system: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        tool_choice: dict[str, Any] | None,
        max_tokens: int,
    ) -> ModelReply:
        """Record the request and return the scripted reply."""
        request = copy.deepcopy(
            build_request(
                self.model,
                system=system,
                tools=tools,
                messages=messages,
                tool_choice=tool_choice,
                max_tokens=max_tokens,
            )
        )
        self.requests.append(request)
        if callable(self.script):
            out: ModelReply | Exception = self.script(request)
        else:
            if not self.script:
                raise ModelError("bad_reply", "the fake model has an empty script")
            out = self.script[min(len(self.requests), len(self.script)) - 1]
        if isinstance(out, Exception):
            raise out
        return out
