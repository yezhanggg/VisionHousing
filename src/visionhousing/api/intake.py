"""Intake, reproduce and plausibility endpoints.

Plain-language summary
----------------------
Three read-only addresses:

- ``GET /api/v1/intake/{st}``: the state's intake manifest
  (:func:`visionhousing.intake.manifest.build_manifest`: one row per data
  source, ledger entry, law row and comparison record, every blank field
  with its value state, and the verified-exposure and transferred-take-up
  fractions) plus the five-step readiness check
  (:func:`visionhousing.intake.readiness.readiness`).
- ``GET /api/v1/reproduce?id=ST:run:path``: the command, seed, draws, the
  run's three hashes, the pack hash and the code version behind one record
  (:func:`visionhousing.intake.reproduce.reproduce`). It reads the static
  site's saved run; a state with no saved run (Testland) is run once at the
  default seed and draws, and the answer says so.
- ``GET /api/v1/plausibility/{st}?r=adu``: each reform's rate (homes per
  1,000 eligible lots per year, and per 100,000 residents) beside observed
  rates, with the rule-written sentence
  (:func:`visionhousing.validation.plausibility.plausibility`). It takes the
  same scenario fields as the other state addresses (``r``, ``a``, ``seed``,
  ``draws``, ``preset``) and uses the same cached engine run; without ``r``
  it uses the benchmark reforms. A real state answers only the default seed
  and draws (another is a 400 ``default_sampling_only``; ``POST /run`` takes
  those). The browser computes nothing.

The intake and plausibility replies are cached under the stamp of the state's
files and the assumption files (:func:`visionhousing.api.runner.stamp`), so an
edited setting (``assumptions/plausibility.yaml``, an evidence file) or a
rebuilt pack is never served from an old reply. The lever card
(:mod:`visionhousing.api.cards`) does the same.

A default scenario's plausibility card (default seed and draws, no overrides, the
central preset) is also kept as the exact bytes sent, in memory and in the
comparisons disk cache (:class:`KeptPlausibility`). The card is looked up there
before any engine run, so a later ask, also after a restart, runs nothing (before,
every ask whose engine run had left the memory cache ran the engine again: about
30 seconds for Pennsylvania's five reforms). ``python -m visionhousing.api.intake
--state ST`` keeps the state's cards; ``python -m visionhousing.api.cards``, the
last step of ``make warm``, calls it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import Response
from pydantic import ValidationError

from visionhousing.api import service
from visionhousing.api.comparison_cache import KeptReplies
from visionhousing.api.models import LIMITS, RunRequest, ScenarioError, scenario_from_query
from visionhousing.api.runner import Runner, is_default_scenario, require_default_sampling, stamp

__all__ = ["PLAUSIBILITY_PART", "KeptPlausibility", "main", "register", "warm_plausibility"]

PLAUSIBILITY_PART = "plausibility"
"""File-name prefix of a kept plausibility card in the comparisons disk cache."""


class KeptPlausibility(KeptReplies):
    """Plausibility cards of default scenarios, kept as the exact bytes sent.

    A default scenario is the default seed and draws, no overrides and the central
    preset. The key is the comparisons fingerprint (pack, calibration, ledger, code,
    the ``engine`` and ``words`` assumption files, seed, draws) joined with the card's
    stamp (the state folder's files and the assumption files) and the whole checked
    request (its reforms in their order). One file per reform list:
    ``data/cache/comparisons/<ST>/<key>/plausibility_<reform>.json.gz`` for one reform,
    ``plausibility_set_<hash>.json.gz`` for several (the address without ``r`` asks for
    every benchmark reform the settings list).
    """

    def __init__(self) -> None:
        super().__init__(PLAUSIBILITY_PART)

    def place(self, ctx: Any, req: Any, files: str) -> tuple[str, str, str] | None:  # type: ignore[override]
        """``(state, key, part)`` of the card of ``req``; ``None`` when it is not kept."""
        import hashlib
        import json
        import re

        options = req.model_dump(mode="json")
        reforms = options.get("reforms")
        if (
            isinstance(reforms, list)
            and len(reforms) == 1
            and re.fullmatch(r"[a-z0-9_]{1,40}", str(reforms[0]))
        ):
            name = str(reforms[0])
        else:
            raw = json.dumps(reforms, sort_keys=True, separators=(",", ":"))
            name = "set_" + hashlib.sha256(raw.encode()).hexdigest()[:12]
        return super().place(ctx, req, name, options, files)


def register(
    app: FastAPI,
    *,
    api: str,
    error: Callable[[int, str, str], Exception],
    context: Callable[[str], Any],
    execute: Callable[[Any], tuple[str, Any]],
    timed: Callable[[str, Any], Any],
    folder: Callable[[str], Path],
) -> None:
    """Add the three endpoints to ``app`` (before its catch-all ``/api/v1/...`` route).

    Args:
        app: The FastAPI app.
        api: The address prefix (``/api/v1``).
        error: Makes the app's JSON error: ``error(status, code, message)``.
        context: State code to its loaded context (raises the app's errors).
        execute: Scenario request to ``(cache key, Result)``.
        timed: Runs a job on the pool within the time limit.
        folder: State code to its data folder.
    """
    kept = KeptPlausibility()

    @app.get(f"{api}/intake/{{st}}")
    def intake(st: str) -> Response:
        """The state's intake manifest and readiness check."""
        from visionhousing.intake.manifest import build_manifest
        from visionhousing.intake.readiness import readiness

        ctx = context(st)
        path = folder(ctx.state)

        def render() -> bytes:
            manifest = build_manifest(ctx.state, path)
            check = readiness(ctx.state, folder=path, manifest=manifest)
            return service.dumps({**manifest, "readiness": check})

        return Response(
            timed(Runner.key("intake", ctx.state, ctx.data_hash, stamp(path)), render),
            media_type="application/json",
        )

    @app.get(f"{api}/reproduce")
    def reproduce_number(request: Request, id: str = "") -> Response:
        """The command, seed and hashes that reproduce one record id."""
        from visionhousing.intake.reproduce import ReproduceError, parse_id, reproduce

        if len(request.url.query) > LIMITS["query_chars"]:
            raise error(400, "query_too_long", "the address is too long")
        try:
            state, run_name, _path = parse_id(id)
        except ReproduceError as exc:
            raise error(400, "invalid_id", str(exc)) from None
        try:
            return Response(service.dumps(reproduce(id)), media_type="application/json")
        except ReproduceError as exc:
            if "no saved run" not in str(exc):
                raise error(404, "record_not_found", str(exc)) from None
        ctx = context(state)
        reforms = _run_reforms(run_name)
        if reforms is None:
            raise error(404, "run_not_found", f"no saved or known run '{run_name}'")
        key, result = execute(RunRequest(state=ctx.state, reforms=reforms, explain=False))
        source = f"live run (seed {result.seed}, {result.draws} draws; no saved run)"
        data = timed(Runner.key("reproduce", key), result.to_dict)
        try:
            body = reproduce(id, run_data=data, source=source)
        except ReproduceError as exc:
            raise error(404, "record_not_found", str(exc)) from None
        return Response(service.dumps(body), media_type="application/json")

    @app.get(f"{api}/plausibility/{{st}}")
    def plausibility_card(st: str, request: Request) -> Response:
        """Each reform's rate beside the observed rates, with the rule-written sentence."""
        from visionhousing.validation.plausibility import load_settings, plausibility

        if len(request.url.query) > LIMITS["query_chars"]:
            raise error(400, "query_too_long", "the address is too long")
        params = dict(request.query_params)
        if "reforms" in params:
            params["r"] = params.pop("reforms")
        settings = load_settings()
        if not params.get("r"):
            params["r"] = ",".join(settings.get("reforms") or {})
        try:
            req = scenario_from_query(params, st)
        except ScenarioError as exc:
            raise error(400, "invalid_query", str(exc)) from None
        except ValidationError as exc:
            message = "; ".join(str(e["msg"]) for e in exc.errors())
            raise error(400, "invalid_query", message) from None
        refused = require_default_sampling(req)
        if refused:
            raise error(400, "default_sampling_only", refused)
        ctx = context(req.state)
        # The settings and evidence files are not inputs of the engine run, so their stamp
        # (with the state's files) is in the key: an edited file is never served stale.
        files = stamp(folder(ctx.state))
        where = kept.place(ctx, req, files) if is_default_scenario(req) else None
        hit = kept.load(where)
        if hit is not None:  # a default scenario's card, kept: nothing runs
            return Response(hit, media_type="application/json")
        key, result = execute(req)
        body = timed(
            Runner.key("plausibility", key, files),
            lambda: service.dumps(plausibility(result, settings=settings)),
        )
        kept.save(where, body)
        return Response(body, media_type="application/json")

    def preload(ctx: Any) -> None:
        """Read the state's kept default cards from disk into memory; computes nothing."""
        from visionhousing.validation.plausibility import load_settings

        keys = list(load_settings().get("reforms") or {})
        files = stamp(folder(ctx.state))
        for r in [*keys, ",".join(keys)]:
            req = scenario_from_query({"r": r}, ctx.state)
            kept.load(kept.place(ctx, req, files))

    preloaders = getattr(app.state, "preloaders", None)
    if preloaders is not None:
        preloaders.append(preload)


def _run_reforms(run_name: str) -> list[str] | None:
    """The reforms of a named run: ``baseline`` none, ``package`` the benchmarks, else itself."""
    from visionhousing.engine.registry import REGISTRY
    from visionhousing.intake.manifest import load_intake_settings

    if run_name == "baseline":
        return []
    if run_name == "package":
        runs = load_intake_settings().get("benchmark_runs", [])
        return [r for r in runs if r in REGISTRY]
    return [run_name] if run_name in REGISTRY else None


# ------------------------------------------------------------------ command line


def warm_plausibility(
    state: str,
    *,
    progress: Callable[[str], None] | None = None,
) -> dict[str, str]:
    """Ask for the state's default plausibility cards once, so each is kept on disk.

    The cards are the ones the screens and the static export ask for: one per
    benchmark reform the settings list (``?r=KEY``) and the address without ``r``
    (every one of them). They go through the app's own route in memory, so the kept
    bytes are exactly what a later call is answered with. Returns the address's
    query (``r=KEY`` or ``all``) to ``"kept"`` or the error.

    Raises:
        RuntimeError: The comparisons disk cache is off or its folder is not there.
    """
    from urllib.parse import urlencode

    from visionhousing.api import create_app
    from visionhousing.api.answers import app_caller
    from visionhousing.api.comparison_cache import default_cache
    from visionhousing.validation.plausibility import load_settings

    store = default_cache()
    if store is None or not store.available():
        raise RuntimeError(
            "the comparisons disk cache is off or its folder is not there "
            "(check VISIONHOUSING_COMPARISONS_DIR and that data/cache's drive is mounted)"
        )
    say = progress or (lambda _m: None)
    code = state.upper()
    keys = list(load_settings().get("reforms") or {})
    app = create_app(workers=1)
    call = app_caller(app)
    status: dict[str, str] = {}
    try:
        for name, query in [*((k, "?" + urlencode({"r": k})) for k in keys), ("all", "")]:
            code_, raw = call("GET", f"/api/v1/plausibility/{code}{query}", None)
            status[name] = "kept" if code_ == 200 else f"error {code_}: {raw[:200].decode()}"
            say(f"plausibility {code} {name}: {status[name]}")
    finally:
        getattr(app, "fastapi", app).state.runner.shutdown()
    return status


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m visionhousing.api.intake --state ST``: keep the state's plausibility cards."""
    import argparse
    import sys

    p = argparse.ArgumentParser(description="Keep a state's default plausibility cards on disk.")
    p.add_argument("--state", default="PA", help="state code (default PA)")
    args = p.parse_args(list(argv) if argv is not None else None)
    try:
        status = warm_plausibility(args.state, progress=print)
    except (RuntimeError, FileNotFoundError, KeyError, ValueError) as err:
        print(f"plausibility cards: {err}", file=sys.stderr)
        return 1
    return 0 if all(v == "kept" for v in status.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
