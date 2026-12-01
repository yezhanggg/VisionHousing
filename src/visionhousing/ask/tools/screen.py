"""The ``ping_context`` tool: what the person is looking at now, as the server checked it.

Plain-language summary
----------------------
The smallest possible tool, and the worked example of the tool contract: it reads the
server's state list in memory (``GET /states``) and returns the state on screen (code, name,
whether it is a thin-data state), the reforms chosen, the setting and the screen. It copies
words; there are no numbers in it.
"""

from __future__ import annotations

from typing import Any

from visionhousing.ask.tools.envelope import envelope, envelope_for_status, fact, not_found
from visionhousing.ask.tools.registry import ToolContext

__all__ = ["EXECUTORS", "ping_context"]


def ping_context(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """The checked screen context, with the state's name and thin-data flag from ``/states``."""
    state = str(args.get("state") or tc.context.get("state") or "TL").upper()
    status, body = tc.get("/states")
    failed = envelope_for_status(status, body)
    if failed is not None:
        return failed
    rows = body if isinstance(body, list) else (body or {}).get("states", [])
    row = next((r for r in rows if isinstance(r, dict) and r.get("code") == state), None)
    if row is None:
        return not_found(notes=[f"No state {state} in this build."])
    reforms = ", ".join(tc.context.get("reforms") or []) or "none chosen"
    return envelope(
        "ok",
        facts=[
            fact("State", value=f"{row.get('name')} ({state})"),
            fact("Thin data", value=bool(row.get("thin"))),
            fact("Reforms on screen", value=reforms),
            fact("Setting", value=str(tc.context.get("preset") or "central")),
            fact("Screen", value=str(tc.context.get("route") or "state")),
        ],
    )


EXECUTORS = {"ping_context": ping_context}
