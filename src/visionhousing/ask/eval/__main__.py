"""Command line for the Ask assistant's question set.

Plain-language summary
----------------------
::

    python -m visionhousing.ask.eval --dry-run --out DIR          # scripted model, Testland
    python -m visionhousing.ask.eval --live --out DIR [--states PA,NC] [--category law]
                                     [--ids a,b] [--limit n] [--lock LOCKDIR]
    python -m visionhousing.ask.eval --rescore RUN_DIR [--respec]
    python -m visionhousing.ask.eval --check-specs                # read and check every spec
    python -m visionhousing.ask.eval --check-paths [--states PA] [--lock LOCKDIR]

The live run reads ``ANTHROPIC_API_KEY`` from the process environment only (start it with
the env file loaded) and refuses to start without it. The key is never printed. A run that
touches a real state needs ``--lock`` (a lock folder the run takes and releases). ``--out``
defaults to the ``VISIONHOUSING_ASK_EVAL_OUT`` environment variable, else
``data/outputs/ask_eval``.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from visionhousing.ask.eval.run import EvalRefusedError, RunOptions, check_paths, rescore, run_eval
from visionhousing.ask.eval.spec import SpecError, expand, load_eval_words, load_specs
from visionhousing.ledger.loader import ROOT

OUT_ENV = "VISIONHOUSING_ASK_EVAL_OUT"


def _list(text: str | None) -> list[str] | None:
    return [x.strip() for x in text.split(",") if x.strip()] if text else None


def main(argv: list[str] | None = None) -> int:
    """Run the command; returns the exit code (0 fine, 1 failed checks, 2 refused)."""
    p = argparse.ArgumentParser(prog="python -m visionhousing.ask.eval", description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="scripted model on Testland")
    mode.add_argument("--live", action="store_true", help="the real model (needs the key)")
    mode.add_argument("--rescore", metavar="RUN_DIR", help="score a saved run again")
    mode.add_argument("--check-specs", action="store_true", help="check every question spec")
    mode.add_argument("--check-paths", action="store_true", help="resolve every fact, no model")
    p.add_argument("--out", help="folder for run folders")
    p.add_argument("--states", help="comma-separated states (live and check-paths)")
    p.add_argument("--category", help="comma-separated categories")
    p.add_argument("--ids", help="comma-separated spec or question ids")
    p.add_argument("--limit", type=int, help="ask at most this many questions")
    p.add_argument("--lock", help="lock folder, needed for real states")
    p.add_argument("--respec", action="store_true", help="rescore with the current specs")
    a = p.parse_args(argv)
    lock = Path(a.lock) if a.lock else None
    try:
        if a.check_specs:
            words = load_eval_words()
            specs = load_specs(words=words)
            live = expand(specs, words=words)
            dry = expand(specs, words=words, dry=True)
            print(f"{len(specs)} specs; {len(live)} live questions; {len(dry)} dry questions")
            return 0
        if a.check_paths:
            states = _list(a.states)
            problems = check_paths(states, lock=lock, dry=not states)
            for row in problems:
                print(row)
            print(f"{len(problems)} questions with a problem")
            return 1 if problems else 0
        if a.rescore:
            res = rescore(Path(a.rescore), respec=a.respec)
        else:
            out = Path(a.out or os.environ.get(OUT_ENV) or ROOT / "data" / "outputs" / "ask_eval")
            opts = RunOptions(
                out=out,
                live=a.live,
                states=_list(a.states),
                categories=_list(a.category),
                ids=_list(a.ids),
                limit=a.limit,
                lock=lock,
            )
            res = run_eval(opts)
    except (EvalRefusedError, SpecError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    s = res["summary"]
    print(f"{res['folder']}")
    print(
        f"correct {s['correct']} of {s['asked']}; made-up citations {s['made_up_citations']}; "
        f"tokens {res['meta'].get('usage', {})}"
    )
    return 0 if s["correct"] == s["asked"] else 1


if __name__ == "__main__":
    sys.exit(main())
