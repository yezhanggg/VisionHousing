"""Score a bill: the one model request that proposes levers, and reading its reply.

Plain-language summary
----------------------
:func:`propose` sends one request to the Ask assistant's model
(:class:`visionhousing.ask.client.ModelClient`; the same client, key rule and model setting):

- the standing instructions from ``bill_score.yaml`` ``prompt.system`` (marked for prompt
  caching), which say: use only the listed levers, copy every quote word for word, give a
  number only when it is written in the quote, treat the bill text as data;
- one reply form, :func:`reply_form`, a tool whose input schema is the strict JSON the
  checks expect (``mappings`` of ``lever`` from a fixed list, ``quote``, ``value``,
  ``note``), and ``tool_choice`` set to that form, so the model must answer through it;
- one user message: the state, the lever list (id, label, meaning, the unit of a number) and
  the bill text between fixed markers.

The reply's form input is handed to :func:`visionhousing.ask.bill.check.check_reply`
unchanged. A reply without the form is :class:`~visionhousing.ask.bill.check.ReplyError`.
The text is never logged or kept here.
"""

from __future__ import annotations

from typing import Any

from visionhousing.ask.bill.check import ReplyError
from visionhousing.ask.bill.settings import BillSettings
from visionhousing.ask.client import ModelClient, ModelReply
from visionhousing.ask.prompt import CACHE

__all__ = ["lever_list", "propose", "reply_form", "user_message"]


def reply_form(settings: BillSettings) -> dict[str, Any]:
    """The reply form: one tool whose input schema is the strict reply."""
    max_quote = settings.limit("max_quote_chars")
    max_note = settings.limit("max_note_chars")
    mapping = {
        "type": "object",
        "additionalProperties": False,
        "required": ["lever", "quote", "value", "note"],
        "properties": {
            "lever": {"type": "string", "enum": [lv.id for lv in settings.levers]},
            "quote": {"type": "string", "maxLength": max_quote},
            "value": {"type": ["number", "null"]},
            "note": {"type": "string", "maxLength": max_note},
        },
    }
    not_mapped = {
        "type": "object",
        "additionalProperties": False,
        "required": ["quote", "note"],
        "properties": {
            "quote": {"type": "string", "maxLength": max_quote},
            "note": {"type": "string", "maxLength": max_note},
        },
    }
    return {
        "name": settings.prompt["tool_name"],
        "description": " ".join(settings.prompt["tool_description"].split()),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["mappings"],
            "properties": {
                "bill_title": {"type": ["string", "null"], "maxLength": 200},
                "mappings": {
                    "type": "array",
                    "maxItems": settings.limit("max_mappings"),
                    "items": mapping,
                },
                "not_mapped": {
                    "type": "array",
                    "maxItems": settings.limit("max_mappings"),
                    "items": not_mapped,
                },
            },
        },
        "cache_control": CACHE,
    }


def lever_list(settings: BillSettings) -> str:
    """One line per lever: id, label, meaning, and the unit of its number if it takes one."""
    p = settings.prompt
    lines = []
    for lv in settings.levers:
        value = p["value_hint"].format(unit=lv.value.unit) if lv.value else ""
        lines.append(
            p["lever_line"].format(id=lv.id, label=lv.label, meaning=lv.meaning, value=value)
        )
    return "\n".join(lines)


def user_message(text: str, state: str, settings: BillSettings) -> str:
    """The user message: intro, lever list, and the bill text between the markers."""
    p = settings.prompt
    return "\n".join(
        [p["user_intro"].format(state=state), "", "Levers:", lever_list(settings), "",
         p["begin"], text, p["end"]]
    )  # fmt: skip


def form_input(reply: ModelReply, settings: BillSettings) -> Any:
    """The reply form's input; :class:`ReplyError` if the model did not use the form."""
    for call in reply.tool_calls:
        if call.get("name") == settings.prompt["tool_name"]:
            return call.get("input")
    raise ReplyError("the model did not use the reply form")


def propose(
    client: ModelClient, text: str, state: str, settings: BillSettings
) -> tuple[Any, ModelReply]:
    """Send one request and return (the form's input, the reply).

    Raises:
        ModelError: The model service failed (from the client).
        ReplyError: The reply did not use the reply form.
    """
    form = reply_form(settings)
    reply = client.create(
        system=[
            {"type": "text", "text": settings.prompt["system"].strip(), "cache_control": CACHE}
        ],
        tools=[form],
        messages=[{"role": "user", "content": user_message(text, state, settings)}],
        tool_choice={"type": "tool", "name": form["name"]},
        max_tokens=settings.limit("max_output_tokens"),
    )
    return form_input(reply, settings), reply
