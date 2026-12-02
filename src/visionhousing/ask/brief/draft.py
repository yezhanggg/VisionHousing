"""The AI draft's settings, its facts and its one model request.

Plain-language summary
----------------------
:func:`load_brief_settings` reads ``assumptions/ask/ai_brief.yaml`` (limits, the model's
instructions, the reply form and every word the page shows).

:func:`brief_facts` turns one engine run into the facts the model may use: the fixed-rule
hearing brief built from that run (:func:`visionhousing.report.hearing.hearing_doc`: the
question, the engine's sentence, the likely ranges, scope, drivers, unknowns, limits, costs)
plus the run's headline. They are the same words and numbers the fixed-rule brief prints.

:func:`write_draft` sends ONE request with a forced reply form (a tool the model must call,
with a JSON schema that allows nothing else) and returns the filled form. The number check
(:mod:`visionhousing.ask.brief.check`) runs on it afterwards.

:class:`RecordedModel` replays recorded model replies from a folder (one JSON file per state
and scenario, ``<ST>_<scenario>.json``), so the feature runs end to end with no key and no
network: in the tests, and on a server started with ``VISIONHOUSING_AI_BRIEF_REPLAY`` set to
that folder. A replayed draft is labelled as recorded on the page.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ask.client import ModelClient, ModelError, ModelReply
from visionhousing.ask.settings import ASK_DIR

__all__ = [
    "REPLAY_ENV",
    "BriefSettings",
    "RecordedModel",
    "brief_facts",
    "load_brief_settings",
    "replay_folder",
    "reply_schema",
    "write_draft",
]

REPLAY_ENV = "VISIONHOUSING_AI_BRIEF_REPLAY"
"""Environment variable: a folder of recorded replies to replay instead of a live model."""


@dataclass(frozen=True)
class BriefSettings:
    """What ``ai_brief.yaml`` holds."""

    limits: dict[str, int]
    prompt: str
    reply_tool: str
    reply_description: str
    words: dict[str, Any]

    def message(self, key: str) -> str:
        """One plain message (``words.messages``)."""
        return str(self.words.get("messages", {}).get(key) or key)


def load_brief_settings(folder: Path | str | None = None) -> BriefSettings:
    """Read ``ai_brief.yaml`` from ``folder`` (default ``assumptions/ask``)."""
    path = Path(folder or ASK_DIR) / "ai_brief.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    limits = {k: int(v) for k, v in (data.get("limits") or {}).items()}
    need = ("max_sections", "max_paragraphs", "max_story_pages", "max_text_chars",
            "max_title_chars", "max_output_tokens")  # fmt: skip
    missing = [k for k in need if k not in limits or limits[k] <= 0]
    if missing:
        raise ValueError(f"ai_brief.yaml limits missing or not positive: {', '.join(missing)}")
    return BriefSettings(
        limits=limits,
        prompt=str(data["prompt"]).strip(),
        reply_tool=str(data["reply_tool"]),
        reply_description=str(data["reply_description"]).strip(),
        words=dict(data.get("words") or {}),
    )


def reply_schema(settings: BriefSettings) -> dict[str, Any]:
    """The forced reply form: ``{brief: [{heading, paragraphs}], story: [{title, text}]}``."""
    lim = settings.limits
    text = {"type": "string", "maxLength": lim["max_text_chars"]}
    title = {"type": "string", "maxLength": lim["max_title_chars"]}
    return {
        "name": settings.reply_tool,
        "description": settings.reply_description,
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "brief": {
                    "type": "array",
                    "maxItems": lim["max_sections"],
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "heading": title,
                            "paragraphs": {
                                "type": "array",
                                "maxItems": lim["max_paragraphs"],
                                "items": text,
                            },
                        },
                        "required": ["heading", "paragraphs"],
                    },
                },
                "story": {
                    "type": "array",
                    "maxItems": lim["max_story_pages"],
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {"title": title, "text": text},
                        "required": ["title", "text"],
                    },
                },
            },
            "required": ["brief", "story"],
        },
    }


def _gap_text(value: Any) -> Any:
    """A fixed-rule brief value as JSON (a gap mark becomes its plain words)."""
    if isinstance(value, dict):
        return {k: _gap_text(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_gap_text(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(getattr(value, "text", "") or getattr(value, "kind", "") or value)


def brief_facts(run: dict[str, Any]) -> dict[str, Any]:
    """The facts the model may use: the fixed-rule brief of this run, as JSON."""
    from visionhousing.report.hearing import hearing_doc

    doc = hearing_doc(run)
    keep = ("title", "question", "sentence", "frequency", "answer_rows", "scope", "drivers",
            "unknowns", "limits", "cost", "law")  # fmt: skip
    facts = {k: _gap_text(doc.get(k)) for k in keep if doc.get(k)}
    facts["period"] = str((run.get("explanation") or {}).get("span") or "")
    return facts


def write_draft(
    client: ModelClient, settings: BriefSettings, facts: dict[str, Any]
) -> dict[str, Any]:
    """One model request with the forced reply form; the form's input, unchecked.

    Raises:
        ModelError: The service failed, or the reply did not fill the form (``bad_reply``).
    """
    tool = reply_schema(settings)
    reply: ModelReply = client.create(
        system=[{"type": "text", "text": settings.prompt}],
        tools=[tool],
        messages=[
            {
                "role": "user",
                "content": "Facts of the engine run (JSON):\n"
                + json.dumps(facts, ensure_ascii=False),
            }
        ],
        tool_choice={"type": "tool", "name": tool["name"]},
        max_tokens=settings.limits["max_output_tokens"],
    )
    for call in reply.tool_calls:
        if call.get("name") == tool["name"] and isinstance(call.get("input"), dict):
            return call["input"]
    raise ModelError("bad_reply", "the reply did not fill the draft form")


class RecordedModel:
    """Replays a recorded reply for the scenario (``<ST>_<scenario>.json`` in ``folder``)."""

    model = "recorded"

    def __init__(self, folder: Path | str):
        self.folder = Path(folder)
        self.name = ""

    def for_scenario(self, state: str, key: str) -> RecordedModel:
        """Pick the recorded file of one state and scenario key."""
        self.name = f"{state.upper()}_{key}.json"
        return self

    def has(self, state: str, key: str) -> bool:
        """Whether a recorded reply exists for this state and scenario."""
        return (self.folder / f"{state.upper()}_{key}.json").is_file()

    def create(self, **_: Any) -> ModelReply:
        """The recorded reply, in the service's shape."""
        path = self.folder / self.name
        if not self.name or not path.is_file():
            raise ModelError("no_recording", "no recorded draft for this scenario")
        data = json.loads(path.read_text(encoding="utf-8"))
        return ModelReply(
            content=list(data.get("content") or []),
            stop_reason=str(data.get("stop_reason") or "tool_use"),
            model=str(data.get("model") or "recorded"),
            usage=dict(data.get("usage") or {}),
        )


def replay_folder() -> Path | None:
    """The replay folder named by :data:`REPLAY_ENV`, when it exists."""
    text = os.environ.get(REPLAY_ENV, "").strip()
    return Path(text) if text and Path(text).is_dir() else None
