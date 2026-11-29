"""The static-site copy of the context layer: one small file per state plus one for every state.

Plain-language summary
----------------------
The static site has no server, so the context replies are saved as files.
Only state and county values go there (``static_levels`` in settings); tract
values and county-to-county flows stay in the local app. An indicator marked
``static: false`` in the registry stays local too.

=====================================  ===========================================
file                                   what it holds
=====================================  ===========================================
``<out>/<ST>/context.json``            the reply of ``/states/<ST>/context``
                                       without tracts (definitions once, values
                                       column by column, ranks within the state)
``<out>/US/context_state.json``        the reply of ``/context/us`` (every
                                       state's values, ranked across states)
``<out>/<ST>/context_patterns.json``   the Patterns view (written beside the state
                                       file; counted in the budget too)
=====================================  ===========================================

The state file also carries the Sun and shade view (``sun``: the days in
season order, the tile count, the yardstick and the limits) and a trimmed sun
geometry table (``sun.geometry``, under 1,500 bytes gzipped). The county-to-
county moves stay in the local app.

Both are the API's own replies, filtered, so the static site and the local
app show the same numbers. All context files together must stay within
``static_budget_gzip_bytes`` (settings), measured as the static exporter
measures (each file gzipped at level 6, summed); :func:`static_size` and
:func:`over_budget` do that.

How the static exporter uses it (the exporter owns the call): after a state's
other files, call :func:`write_static` (and :func:`write_static_us` once for
the run), set ``"context": true`` in the state's ``index.json`` when a file was
written, and include the context files in the folder-wide size check. Over
the limit, the context file is dropped after the law-change read-next bounds
and before the hearing briefs, never silently: the state's index then says
``"context": false`` and the Place screen prints "Context is in the local app".
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from visionhousing.context.patterns import STATIC_FILE as PATTERNS_STATIC_FILE
from visionhousing.context.schema import load_settings
from visionhousing.context.store import US, payload, state_dir, us_payload, write_bytes

__all__ = [
    "PATTERNS_FILE",
    "STATE_FILE",
    "US_FILE",
    "over_budget",
    "static_files",
    "static_payload",
    "static_size",
    "write_static",
    "write_static_us",
]

STATE_FILE = "context.json"
US_FILE = "context_state.json"
PATTERNS_FILE = PATTERNS_STATIC_FILE
"""The Patterns view's static file (written by the exporter beside ``context.json``)."""


def _static_only(reply: dict[str, Any], levels: tuple[str, ...]) -> dict[str, Any]:
    if reply.get("status") != "ok":
        return reply
    keep = {d["id"] for d in reply["indicators"] if d.get("static", True)}
    values = {
        lv: {k: v for k, v in by.items() if k in keep}
        for lv, by in reply["values"].items()
        if lv in levels
    }
    used = {k for by in values.values() for k in by}
    defs = [d for d in reply["indicators"] if d["id"] in used]
    for d in defs:
        d["levels"] = [lv for lv in d["levels"] if lv in levels]
    return {**reply, "indicators": defs, "values": values}


def static_payload(
    state: str, *, root: Path | str | None = None, us_root: Path | str | None = None
) -> dict[str, Any]:
    """The reply saved for ``state`` on the static site (no tracts, no local-only indicators)."""
    levels = tuple(load_settings().get("static_levels") or ("state", "county"))
    if str(state).upper() == US:
        return _static_only(us_payload(root), levels)
    reply = payload(state, root=root, us_root=us_root, levels=levels)
    return _static_only(reply, levels)


def _dump(reply: dict[str, Any]) -> bytes:
    text = json.dumps(reply, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return (text + "\n").encode("utf-8")


def write_static(
    state: str,
    out: Path | str,
    *,
    root: Path | str | None = None,
    us_root: Path | str | None = None,
) -> dict[str, Any]:
    """Save ``<out>/<ST>/context.json``; return ``{"written", "path", "bytes", "gzip_bytes"}``.

    Nothing is written when the state's context is not built (``written`` is
    false and ``message`` says how to build it).
    """
    reply = static_payload(state, root=root, us_root=us_root)
    if reply.get("status") != "ok":
        return {"written": False, "message": reply.get("message", "")}
    data = _dump(reply)
    path = state_dir(state, out) / STATE_FILE
    write_bytes(path, data)
    return {
        "written": True,
        "path": str(path),
        "bytes": len(data),
        "gzip_bytes": len(gzip.compress(data, 6, mtime=0)),
    }


def write_static_us(out: Path | str, *, root: Path | str | None = None) -> dict[str, Any]:
    """Save ``<out>/US/context_state.json`` (see :func:`write_static`)."""
    reply = static_payload(US, root=root)
    if reply.get("status") != "ok":
        return {"written": False, "message": reply.get("message", "")}
    data = _dump(reply)
    path = Path(out) / US / US_FILE
    write_bytes(path, data)
    return {
        "written": True,
        "path": str(path),
        "bytes": len(data),
        "gzip_bytes": len(gzip.compress(data, 6, mtime=0)),
    }


def static_files(out: Path | str) -> list[Path]:
    """Every context file under a static data folder.

    That is each state's ``context.json`` and ``context_patterns.json`` (the Patterns
    view's file) and ``US/context_state.json``: all of them count toward the budget.
    """
    out = Path(out)
    files = sorted(out.glob(f"*/{STATE_FILE}")) + sorted(out.glob(f"*/{PATTERNS_FILE}"))
    us = out / US / US_FILE
    return sorted(files) + ([us] if us.is_file() else [])


def static_size(out: Path | str) -> tuple[int, int]:
    """(raw bytes, gzip bytes) of every context file, each gzipped at level 6, summed."""
    raw = gz = 0
    for p in static_files(out):
        data = p.read_bytes()
        raw += len(data)
        gz += len(gzip.compress(data, 6, mtime=0))
    return raw, gz


def over_budget(out: Path | str) -> bool:
    """True when the context files together pass ``static_budget_gzip_bytes``."""
    return static_size(out)[1] > int(load_settings()["static_budget_gzip_bytes"])
