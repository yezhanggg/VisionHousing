"""Write web/public/data/how-sure.json: the facts behind the Methods page's "How sure" card.

The card (web/js/ui/how-sure.js) shows four things. The first, the baseline's back-test
coverage, is each state's own and is read from that state's ``validation.json``
(``reliability``). The other three are not per state, so this script reads them from the
saved public files and writes them to one small file the site reads:

- the baseline studies (``docs/methods/robust_forecast_study.md``): did any richer forecast
  pass its pass test, in the Pennsylvania and Vermont study and in the all-county study; that
  study's number of county test cases, test start years and independent periods, and how
  many separate rechecks reproduced its scorecard;
- the evidence register (``docs/evidence/register.csv``): how many facts are confirmed by two
  independent reviewers, out of how many rows, and how many are not yet confirmed or could not
  be read;
- what kind of range a reform's likely range is (``assumptions/evidence_classes.yaml``
  ``range_kinds``).

Every number is counted or read here, never typed. A sentence the script needs and cannot
find stops it with an error, so a reworded note cannot leave a stale number on screen.

    python scripts/gen_how_sure.py            write the file
    python scripts/gen_how_sure.py --check    fail if the file is stale
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STUDY = "docs/methods/robust_forecast_study.md"
REGISTER = "docs/evidence/register.csv"
REGISTER_PAGE = "docs/methods/evidence_register.md"
CLASSES = "assumptions/evidence_classes.yaml"
OUT = "web/public/data/how-sure.json"
SCHEMA = "how_sure.v1"

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "twice": 2}


class SourceChangedError(RuntimeError):
    """A sentence the card is built from is no longer in its source file."""


def _find(pattern: str, text: str, what: str, path: str) -> re.Match[str]:
    m = re.search(pattern, text, flags=re.S)
    if not m:
        raise SourceChangedError(f"{path}: cannot find {what}; update scripts/gen_how_sure.py")
    return m


def _flat(text: str) -> str:
    """The note's text with line breaks and emphasis marks taken out."""
    return re.sub(r"\s+", " ", text.replace("**", ""))


def _number(text: str) -> int:
    return int(text.replace(",", ""))


def studies(root: Path) -> dict:
    """The two baseline studies, read from the public methods note."""
    text = _flat((root / STUDY).read_text(encoding="utf-8"))
    status = _find(r"Status: (research only)\.", text, "the research-only status", STUDY)
    first = _find(
        r"rules of the first study \(([^)]+)\); (no challenger passed it)\.",
        text, "the first study's result", STUDY,
    )  # fmt: skip
    second = text[_find(r"## The second study", text, "the second study", STUDY).end() :]
    test = _find(
        r"Results, main test, origins (\d{4})-(\d{4}) \(permit years (\d{4})-(\d{4}), (\w+) "
        r"independent five-year period",
        second, "the second study's test origins", STUDY,
    )  # fmt: skip
    county = _find(r"Counties, all states \(n = ([\d,]+) county-origins\)", second,
                   "the second study's county count", STUDY)  # fmt: skip
    passed = _find(r"(No candidate passed)\.", second, "the second study's result", STUDY)
    redo = _find(
        r"recomputed (\w+) from the saved predictions by separate code; (both|all) runs "
        r"reproduced every scorecard figure",
        second, "the rechecks", STUDY,
    )  # fmt: skip
    keeps = _find(r"the tool keeps its shipped rule", second, "the decision", STUDY)
    r2 = _find(r"(R² says nothing about whether likely ranges are calibrated\.)", second,
               "the R² warning", STUDY)  # fmt: skip
    return {
        "doc": STUDY,
        "status": status.group(1),
        "first": {
            "places": first.group(1),
            "passed": False,
            "text": first.group(2),
        },
        "second": {
            "passed": False,
            "text": passed.group(1),
            "county_cases": _number(county.group(1)),
            "test_origins": [int(test.group(1)), int(test.group(2))],
            "permit_years": [int(test.group(3)), int(test.group(4))],
            "independent_periods": WORDS[test.group(5).lower()],
            "rechecks": WORDS[redo.group(1).lower()],
            "rechecks_all_reproduced": True,
        },
        "baseline_rule_stays": bool(keeps),
        "r2_words": r2.group(1),
    }


def register(root: Path) -> dict:
    """The evidence register's counts, from the CSV itself."""
    with (root / REGISTER).open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise SourceChangedError(f"{REGISTER}: no rows")
    tables: dict[str, int] = {}
    for r in rows:
        tables[r["table"]] = tables.get(r["table"], 0) + 1
    confirmed = [r for r in rows if r["table"] == "confirmed"]
    if any(r["checked_twice"] != "yes" for r in confirmed):
        raise SourceChangedError(f"{REGISTER}: a confirmed row is not checked twice")
    read = sorted({r["date_read"] for r in rows})
    page = _flat((root / REGISTER_PAGE).read_text(encoding="utf-8"))
    two = _find(r"(\w+) independent checks\.", page, "the two-reviewer rule", REGISTER_PAGE)
    return {
        "doc": REGISTER_PAGE,
        "file": REGISTER,
        "rows": len(rows),
        "confirmed": len(confirmed),
        "reviewers": WORDS[two.group(1).lower()],
        "not_yet_confirmed": tables.get("not yet confirmed", 0),
        "unavailable": tables.get("unavailable", 0),
        "read_on": read,
    }


def range_kinds(root: Path) -> dict:
    """What kind of range the baseline's and a reform's likely range is (the rule file's words)."""
    kinds = yaml.safe_load((root / CLASSES).read_text(encoding="utf-8"))["range_kinds"]
    out = {}
    for key in ("back_tested_range", "simulation_range"):
        k = kinds[key]
        out[key] = {"tag": k["tag"], "words": " ".join(str(k["words"]).split())}
        if k.get("no_count_words"):
            out[key]["no_count_words"] = " ".join(str(k["no_count_words"]).split())
    return out


def build(root: Path = ROOT) -> dict:
    """The file's content (no time stamp, so a rerun on the same sources is byte-identical)."""
    made_from = {
        p: hashlib.sha256((root / p).read_bytes()).hexdigest()
        for p in (STUDY, REGISTER, REGISTER_PAGE, CLASSES)
    }
    return {
        "schema": SCHEMA,
        "generator": "scripts/gen_how_sure.py",
        "made_from": made_from,
        "studies": studies(root),
        "register": register(root),
        "range_kinds": range_kinds(root),
    }


def render(data: dict) -> str:
    """The JSON text written to the file (sorted keys, one-space indent)."""
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the file, or with --check fail when it is stale."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if the file is stale")
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root (default: this one)")
    args = ap.parse_args(argv)
    text = render(build(args.root))
    out = args.root / OUT
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != text:
            print(f"{OUT} is stale: run python scripts/gen_how_sure.py", file=sys.stderr)
            return 1
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
