"""The ``visionhousing context`` command: build, show, save for the static site, declare pairs.

Plain-language summary
----------------------
::

    visionhousing context build  --state ST   write data/context/ST/ (US: every-state table)
    visionhousing context show   --state ST   what is built, what is not and why
    visionhousing context static --state ST   save web/public/data/ST/context.json (US: the
                                              every-state file)
    visionhousing context declare             fingerprint assumptions/context/preregistration.yaml
    visionhousing context county-model STEP   the national county model (check, fixture, score,
                                              fit, static; see context/county_model/commands.py)

``make context STATE=ST`` runs ``build`` for the state and for ``US``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

__all__ = ["add_parser", "command"]


def add_parser(sub: argparse._SubParsersAction) -> None:
    """Add ``context`` and its sub-commands to the main parser."""
    ctx = sub.add_parser(
        "context", help="Build or show the state context layer (not used in the estimate)"
    )
    steps = ctx.add_subparsers(dest="context_command", metavar="step", required=True)
    b = steps.add_parser("build", help="Write data/context/ST/ from fetched sources")
    b.add_argument("--state", default="PA", help="two-letter state code, or US (default PA)")
    b.add_argument("--raw", type=Path, default=Path("data/raw"), help="download cache folder")
    b.add_argument("--root", type=Path, default=None, help="context folder (default data/context)")
    s = steps.add_parser("show", help="Say what is built for a state, and what is not")
    s.add_argument("--state", default="PA", help="two-letter state code, or US (default PA)")
    s.add_argument("--root", type=Path, default=None, help="context folder (default data/context)")
    st = steps.add_parser("static", help="Save the state's context file for the static site")
    st.add_argument("--state", default="PA", help="two-letter state code, or US (default PA)")
    st.add_argument("--out", type=Path, default=Path("web/public/data"), help="static data folder")
    st.add_argument("--root", type=Path, default=None, help="context folder (default data/context)")
    d = steps.add_parser("declare", help="Fingerprint the declared Patterns pairs (once)")
    d.add_argument("--file", type=Path, default=None, help="preregistration file")
    from visionhousing.context.county_model.commands import add_parser as add_county_model

    add_county_model(steps)


def command(args: argparse.Namespace) -> int:
    """Run one ``context`` step; return the exit code."""
    from visionhousing.context.schema import ContextError
    from visionhousing.context.store import US

    step = args.context_command
    if step == "county-model":
        from visionhousing.context.county_model.commands import command as county_model

        return county_model(args)
    if step == "declare":
        from visionhousing.context.patterns import declare

        print(f"context declare: sha256 {declare(args.file)}")
        return 0
    state = str(args.state).upper()
    try:
        if step == "build":
            from visionhousing.context.build import build

            m = build(state, raw=args.raw, root=args.root)
            print(
                f"context build {state}: {len(m['indicators'])} indicators, "
                f"{m['bytes']:,} bytes, {len(m['missing'])} not built"
            )
            for miss in m["missing"]:
                print(f"  not built: {miss['id']}: {miss['reason']}")
            return 0
        if step == "show":
            from visionhousing.context.store import ContextNotBuiltError, open_state, open_us

            try:
                side = open_us(args.root) if state == US else open_state(state, args.root)
            except ContextNotBuiltError as err:
                print(err.message)
                return 1
            m = side.manifest
            print(
                f"context {state}: built {m.get('built_on')}, {m.get('bytes'):,} bytes"
                f"{' (stale: registry changed)' if side.stale else ''}"
            )
            for ident in m.get("indicators", []):
                print(f"  built: {ident}")
            for miss in m.get("missing", []):
                print(f"  not built: {miss['id']}: {miss['reason']}")
            return 0
        from visionhousing.context.static import write_static, write_static_us

        res = (
            write_static_us(args.out, root=args.root)
            if state == US
            else write_static(state, args.out, root=args.root)
        )
        if not res["written"]:
            print(res["message"])
            return 1
        print(f"context static {state}: {res['path']} ({res['gzip_bytes']:,} bytes gzip)")
        return 0
    except ContextError as err:
        print(f"context {step}: {err}")
        return 2
