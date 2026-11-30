"""The context layer's API addresses (read-only), added to the app by ``api/context.py``.

Plain-language summary
----------------------
Seven addresses, all GET, all read-only, all answering with records the
context build wrote (no arithmetic here beyond ranks, patterns and sorting):

==========================================  ======================================
``/states/{st}/context``                    the state's context: definitions once,
                                            state and county values column by
                                            column, ranks within the state;
                                            ``?level=tract&county=`` adds one
                                            county's tracts (local app only)
``/states/{st}/context/screen``             the county screen (one row per county,
                                            ranks, colour bins, growth rank band);
                                            ``?format=csv`` gives it as a CSV file
``/states/{st}/context/sun-geometry``       the trimmed sun height and shadow table
                                            (the same block as ``sun.geometry`` in the
                                            state's context); ``?full=true`` gives every
                                            record with its formula
``/states/{st}/context/flows?county=``      the five largest moves into and out of one
                                            county, tax filers (local app only)
``/context/us``                             every state's values, ranked across states
``/context/patterns?state=``                the declared pairs and, when built,
                                            their patterns across the state's counties
``/context/county-model``                   the national county model (a check on the
                                            baseline); ``?county=`` adds one county's
                                            contributions and past windows (local app)
==========================================  ======================================

A state with no context folder answers 200 with ``{"status": "not_built",
"message": "Context not built: run `make context STATE=ST`"}``, so the screen
can print the message. Every reply carries ``feeds_model: false`` and the
badge "Context — not used in the estimate". The routes live in this package
so that changing them never touches the engine's code fingerprint.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from visionhousing.context import patterns as pat
from visionhousing.context.store import payload, us_payload
from visionhousing.paths import UnsafePathError, state_code

__all__ = ["patterns_payload", "register"]


def patterns_payload(state: str) -> dict[str, Any]:
    """The declared pairs and, for each pair whose two measures are built, its pattern."""
    return pat.state_patterns(state)


def register(app: Any, *, api: str, error: Callable[[int, str, str], Exception]) -> None:
    """Add the seven context addresses to ``app`` (before its catch-all ``/api/v1/...`` route)."""

    def code(st: str) -> str:
        try:
            return state_code(st)
        except UnsafePathError as err:
            raise error(400, "invalid_state", str(err)) from None

    @app.get(f"{api}/states/{{st}}/context")
    def state_context(st: str, level: str = "county", county: str | None = None) -> dict:
        if level not in ("county", "tract"):
            raise error(400, "invalid_request", "level must be county or tract")
        if county is not None and not re.fullmatch(r"\d{5}", county):
            raise error(400, "invalid_request", "county must be a 5-digit code")
        if level == "tract" and county is None:
            raise error(400, "invalid_request", "level=tract needs county=")
        return payload(code(st), level=level, county=county)

    @app.get(f"{api}/states/{{st}}/context/screen")
    def context_screen(st: str, format: str = "json") -> Any:
        from visionhousing.context.indicators.screen import screen_table, to_csv

        if format not in ("json", "csv"):
            raise error(400, "invalid_request", "format must be json or csv")
        table = screen_table(code(st))
        if format == "json" or table.get("status") != "ok":
            return table
        from starlette.responses import Response

        name = f"{table['state']}_county_screen.csv"
        return Response(
            to_csv(table),
            media_type="text/csv; charset=utf-8",
            headers={"content-disposition": f'attachment; filename="{name}"'},
        )

    @app.get(f"{api}/states/{{st}}/context/sun-geometry")
    def context_sun_geometry(st: str, full: bool = False) -> dict:
        from visionhousing.context.panel import _read_json, _state_folder, geometry_view
        from visionhousing.context.sun_geometry import FILE_NAME

        state = code(st)
        if full:
            table = _read_json(_state_folder(state, None) / FILE_NAME)
            return table or geometry_view(state)
        return geometry_view(state)

    @app.get(f"{api}/states/{{st}}/context/flows")
    def context_flows(st: str, county: str = "") -> dict:
        from visionhousing.context.panel import flows_view

        if not re.fullmatch(r"\d{5}", county):
            raise error(400, "invalid_request", "county must be a 5-digit code")
        return flows_view(code(st), county)

    @app.get(f"{api}/context/us")
    def context_us() -> dict:
        return us_payload()

    @app.get(f"{api}/context/patterns")
    def context_patterns(state: str = "TL") -> dict:
        return patterns_payload(code(state))

    @app.get(f"{api}/context/county-model")
    def context_county_model(county: str | None = None) -> dict:
        from visionhousing.context.county_model.payload import county_detail, live_payload

        reply = live_payload()
        if county is None or reply.get("status") != "ok":
            return reply
        if not re.fullmatch(r"\d{5}", county):
            raise error(400, "invalid_request", "county must be a 5-digit code")
        detail = county_detail(county)
        if detail is None:
            raise error(404, "not_found", f"county {county} is not in the county model")
        return {**reply, "county_detail": detail}
