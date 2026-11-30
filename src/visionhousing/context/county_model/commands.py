"""The ``visionhousing context county-model`` command: check, fixture, score, fit, static.

Plain-language summary
----------------------
::

    visionhousing context county-model check     the pre-registration, the ledger's lead and
                                                 horizon, and which inputs are on disk
    visionhousing context county-model fixture   the whole run on the synthetic example
                                                 (--out FOLDER; no real data)
    visionhousing context county-model score     the test on the real national panel
                                                 (--workers N, --origin-step 2 = the
                                                 pre-stated fallback; heavy)
    visionhousing context county-model fit       the newest fit, 2027-2031 (after score)
    visionhousing context county-model static    save web/public/data/US/county_model.json

``score`` and ``fit`` stop before reading any data if the fixed rules' fingerprint
or the ledger's lead and horizon do not match the pre-registration. The command is
hooked into ``visionhousing context`` by two lines in ``context/commands.py``.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

__all__ = ["add_parser", "command"]


def add_parser(steps: argparse._SubParsersAction) -> None:
    """Add ``county-model`` and its five steps under ``visionhousing context``."""
    cm = steps.add_parser(
        "county-model",
        help="National county model: a check on the baseline (never in the estimate)",
    )
    sub = cm.add_subparsers(dest="county_model_command", metavar="step", required=True)
    sub.add_parser("check", help="Check the pre-registration, the ledger and the inputs")
    fx = sub.add_parser("fixture", help="Run everything on the synthetic example")
    fx.add_argument("--out", type=Path, required=True, help="folder for the example's results")
    sc = sub.add_parser("score", help="Test the models on the real national panel (heavy)")
    sc.add_argument("--workers", type=int, default=1, help="processes (changes time, not numbers)")
    sc.add_argument(
        "--origin-step",
        type=int,
        default=1,
        choices=(1, 2),
        help="2 = every second origin (the pre-stated fallback; log it before use)",
    )
    sub.add_parser("fit", help="The newest fit, 2027-2031 (after score)")
    st = sub.add_parser("static", help="Save US/county_model.json for the static site")
    st.add_argument("--out", type=Path, default=None, help="file (default from the settings)")
    st.add_argument("--data", type=Path, default=None, help="static data folder (for `beside`)")


def command(args: argparse.Namespace) -> int:
    """Run one ``county-model`` step; return the exit code."""
    from visionhousing.context.county_model import pipeline, prereg
    from visionhousing.context.county_model.panel import missing_inputs
    from visionhousing.context.county_model.settings import load_settings, plan_from

    step = args.county_model_command
    settings = load_settings()
    try:
        if step == "check":
            res = prereg.check(settings)
            print(
                "county model: pre-registration "
                f"{'matches' if res['verified'] else 'DOES NOT match'} "
                f"({res['sha256'][:12]}, recorded {res['recorded_on']})"
            )
            led = pipeline.check_ledger(plan_from(settings["scoring"]))
            print(
                f"county model: ledger lead {led['lead']}, horizon {led['horizon']} (as registered)"
            )
            miss = missing_inputs(settings)
            for m in miss:
                print(f"  not on disk: {m}")
            print("county model: inputs ready" if not miss else "county model: inputs missing")
            return 0 if res["verified"] and not miss else 1
        if step == "fixture":
            t0 = time.perf_counter()
            out = pipeline.run_fixture(args.out, settings, progress=print)
            print(
                f"county model fixture: {out.results} and {out.sidecar} "
                f"({time.perf_counter() - t0:.0f} s)"
            )
            return 0
        if step == "score":
            t0 = time.perf_counter()
            doc = pipeline.score(
                settings, workers=args.workers, origin_step=args.origin_step, progress=print
            )
            print(
                f"county model score: {len(doc['study']['origins'])} origins, named model "
                f"{doc['study']['named_model']} ({time.perf_counter() - t0:.0f} s)"
            )
            return 0
        if step == "fit":
            doc = pipeline.fit(settings)
            print(
                f"county model fit: {doc['production']['training_rows']:,} training rows, "
                f"named model {doc['production']['named_model']}"
            )
            return 0
        from visionhousing.context.county_model.payload import write_static

        res = write_static(args.out, settings, static_data=args.data)
        if not res["written"]:
            print(f"county model static: not written: {res['message']}")
            return 1
        print(
            f"county model static: {res['path']} "
            f"({res['raw_bytes']:,} bytes, {res['gzip_bytes']:,} gzip)"
        )
        return 0
    except (
        prereg.PreregistrationMismatchError,
        pipeline.LedgerMismatchError,
        FileNotFoundError,
        RuntimeError,
    ) as err:
        print(f"county model {step}: {err}")
        return 2
