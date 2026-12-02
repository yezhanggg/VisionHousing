"""The assistant setting: one switch that turns every model-backed part of the product off.

Plain-language summary
----------------------
The product works without any language model. The estimate (engine, reforms, runs, compare,
export) never uses one. A few optional extras do: the live Ask chat, and any later extra that
calls the model service (such as scoring a bill). This module answers one question for all of
them: is the assistant **on** or **off**?

Where the answer comes from, first match wins:

1. The environment variable ``VISIONHOUSING_ASSISTANT`` (``on`` or ``off``; ``1``/``0``,
   ``yes``/``no`` and ``true``/``false`` also work). Use it to start a server or build a site
   once without touching a file.
2. The key ``assistant`` in ``assumptions/static_site.yaml`` (``"on"`` or ``"off"``).
3. Neither set: ``on`` (the extras still need a model key to show; without one the page only
   shows the fixed-rule question box, as before).

When the setting is **off**:

- the server does not add any model-backed address (``/ask``, ``/ask/status`` and every
  address added later through :func:`visionhousing.ask.routes.register`), so a request to one
  gets the plain JSON 404 every unknown address gets;
- the web build (``web/vite.config.js`` reads the same two places) sets ``VITE_ASSISTANT=off``,
  and the page never asks for the assistant and never shows the chat, its "AI" badge or its
  "Use the AI assistant" button.

The fixed-rule question box (``POST /answer``, :mod:`visionhousing.api.answers`) is not a model
and stays in both cases.

This file sits in the ``ask`` package, which is left out of the code fingerprint, so changing
the setting or this file never changes a run id or a cached result.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

import yaml

from visionhousing.ledger.loader import ROOT

__all__ = ["ENV", "KEY", "SITE_FILE", "SwitchError", "assistant_on", "assistant_setting"]

ENV = "VISIONHOUSING_ASSISTANT"
"""Environment variable that sets the assistant on or off."""

KEY = "assistant"
"""Key in ``static_site.yaml`` that sets the assistant on or off."""

SITE_FILE = ROOT / "assumptions" / "static_site.yaml"
"""The site settings file that holds the key."""

_ON = {"on", "1", "yes", "true"}
_OFF = {"off", "0", "no", "false"}


class SwitchError(ValueError):
    """The setting holds a word that is neither on nor off."""


def _word(value: object, where: str) -> str:
    if value is True:  # YAML reads a bare on/yes/true as True
        return "on"
    if value is False:
        return "off"
    text = str(value).strip().lower()
    if text in _ON:
        return "on"
    if text in _OFF:
        return "off"
    raise SwitchError(f"{where} must be on or off, not {value!r}")


def assistant_setting(
    environ: Mapping[str, str] | None = None, site_file: Path | str | None = None
) -> str:
    """``"on"`` or ``"off"``: the environment variable first, then the site file, else ``"on"``.

    Args:
        environ: The environment to read (default: this process's).
        site_file: The site settings file (default: ``assumptions/static_site.yaml``).

    Raises:
        SwitchError: The variable or the key holds a word that is neither on nor off.
    """
    env = os.environ if environ is None else environ
    raw = env.get(ENV, "").strip()
    if raw:
        return _word(raw, ENV)
    path = Path(site_file) if site_file is not None else SITE_FILE
    if path.is_file():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict) and data.get(KEY) is not None:
            return _word(data[KEY], f"{path.name} {KEY}")
    return "on"


def assistant_on(
    environ: Mapping[str, str] | None = None, site_file: Path | str | None = None
) -> bool:
    """True unless the assistant setting is off (see :func:`assistant_setting`)."""
    return assistant_setting(environ, site_file) == "on"
