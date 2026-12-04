"""Run the one-off restatement of the published results, step by step, and write its table.

Why: several method fixes and data rebuilds move numbers that were published on
2026-11-26. They are restated once, together, and every moved number gets a row
old -> new with its cause. This script runs that work in a fixed order, so it can be
repeated, resumed after a stop, and checked before it starts.

The steps (``--step``), in order:

``old``
    Save the published static files and the current data packs (the "old" edition).
    Then run the benchmark package (baseline, the five benchmark reforms, the package)
    once per *stage* on a private copy of the code and settings: stage ``reproduce``
    sets every switch in ``assumptions/restatement_causes.yaml`` to its old value; each
    later stage turns one group of causes on. Runs ``reproduce`` to ``baseline`` here
    (old packs). Then it compares ``reproduce`` with the published numbers: a
    difference that no listed cause explains stops the restatement (exit code 2).
``rebuild``
    Rebuild each state's data pack into the work folder, check it (every old table
    still there, inside the 12 MB pack budget), move the old pack into the work folder
    and put the new one in place; regenerate the calibration files that read the
    packs; then run the last two stages (``packs``, ``scope``) on the new packs.
``warm``
    ``make warm STATE=ST`` for each state (Pennsylvania last).
``export``
    ``make export-static STATE=ST`` for each state (Pennsylvania last), the Patterns
    files, the baseline card rows; then the size checks (static folder within 12 MiB
    compressed and 60 MiB raw; context files within 300 KB compressed, Patterns
    included), the generated document tables, the targeted tests that read the export,
    the duplicate-copy check and ``make verify``.
``table``
    Write the old -> new table (JSON and Markdown) from the saved runs and files. Each
    row of the JSON holds the printed figures (``old``, ``new``) and the unrounded record
    figures they come from (``old_value``, ``new_value``: P10, P50, P90 and unit).

Every stage run shares seed 0 and the same draws, so a stage's effect is the
difference inside each draw, summarised afterwards (the engine's
``records.from_draws``); percentiles are never subtracted. Every number in the table
comes from a saved engine run or a saved static file. The cause words come from the
register.

How the copies work: a stage's copy holds ``src/``, ``assumptions/`` (with that stage's
switches set), the Testland fixture and a link ``data/packs`` to the packs the stage
reads. The engine finds its files from its own location, so a run with
``PYTHONPATH=<copy>/src`` reads only the copy; the code fingerprint is the same as the
repository's because the ``.py`` files are the same. Nothing in the repository's own
``assumptions/`` is ever edited.

Resuming: each finished piece writes a marker under ``<work>/markers/``; a rerun skips
it (``--force`` redoes it). Heavy steps take the shared heavy lock (``--lock``): a
folder created with ``mkdir``; when it exists the step stops without running anything,
and a lock this script did not create is never removed.

Usage::

    uv run --locked python scripts/restatement.py --step old --work DIR --lock DIR [--dry-run]
    uv run --locked python scripts/restatement.py --step table --work DIR
    uv run --locked python scripts/restatement.py --step old --states TL --work DIR --dry-run

``--dry-run`` lists what would run, marks finished pieces, and checks that every input
file exists and every switch's current value is its "new" value; it runs nothing and
writes nothing (exit code 1 when an input is missing).
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "assumptions" / "restatement_causes.yaml"
STATIC = ROOT / "web" / "public" / "data"
PACKS = ROOT / "data" / "packs"
STEPS = ("old", "rebuild", "warm", "export", "table")
REAL_STATES = ("PA", "VT", "MA", "WY")
TESTLAND = "TL"
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
OLD_PACK_STAGES = ("reproduce", "as_of", "baseline")
NEW_PACK_STAGES = ("packs", "scope")
PACK_BUDGET_BYTES = 12_000_000
STATIC_GZIP_LIMIT = 12 * 1024 * 1024
STATIC_RAW_LIMIT = 60 * 1024 * 1024
CONTEXT_GZIP_LIMIT = 300_000
EXIT_MISSING, EXIT_UNLISTED, EXIT_LOCK = 1, 2, 3


# ----------------------------------------------------------------- register


def load_register(path: Path = REGISTER) -> dict[str, Any]:
    """The cause register, checked: every stage cause is listed and every switch is well formed."""
    reg = yaml.safe_load(path.read_text(encoding="utf-8"))
    causes = reg.get("causes") or {}
    stage_ids = [s["id"] for s in reg.get("stages") or []]
    if tuple(stage_ids) != OLD_PACK_STAGES + NEW_PACK_STAGES:
        raise ValueError(f"stages must be {OLD_PACK_STAGES + NEW_PACK_STAGES}, got {stage_ids}")
    for stage in reg["stages"]:
        for cid in stage["causes"]:
            if cid not in causes:
                raise ValueError(f"stage {stage['id']} names unknown cause {cid!r}")
    for cid, cause in causes.items():
        sw = cause.get("switch")
        if isinstance(sw, list):
            for edit in sw:
                if not {"file", "path", "old", "new"} <= set(edit):
                    raise ValueError(f"cause {cid}: switch edit needs file, path, old, new")
        elif sw not in ("none", "packs"):
            raise ValueError(f"cause {cid}: switch must be a list of edits, 'none' or 'packs'")
        reach = cause.get("reaches") or {}
        if not {"records", "states", "variants"} <= set(reach):
            raise ValueError(f"cause {cid}: reaches needs records, states, variants")
    return reg


def stage_index(reg: dict[str, Any], stage: str) -> int:
    """Position of a stage in the register's order."""
    return [s["id"] for s in reg["stages"]].index(stage)


def edits_for_stage(reg: dict[str, Any], stage: str) -> list[dict[str, Any]]:
    """The switch edits that set every cause of a later stage back to its old value."""
    k = stage_index(reg, stage)
    out = []
    for later in reg["stages"][k + 1 :]:
        for cid in later["causes"]:
            sw = reg["causes"][cid]["switch"]
            if isinstance(sw, list):
                out.extend(sw)
    return out


def reaches(cause: dict[str, Any], state: str, record: str) -> bool:
    """True when a cause can move ``record`` in ``state``."""
    r = cause["reaches"]
    states = r["states"]
    ok_state = states == "all" or state in states or state == TESTLAND
    return ok_state and record in r["records"]


def reaches_variant(cause: dict[str, Any], state: str, family: str, vid: str) -> bool:
    """True when a cause can move the Alternatives row ``vid`` of reform ``family``."""
    r = cause["reaches"]
    states = r["states"]
    if not (states == "all" or state in states or state == TESTLAND):
        return False
    v = r["variants"]
    return v == "all" or family in v or vid in v


# ----------------------------------------------------------------- yaml switch edits


_KEY_LINE = re.compile(
    r"^(?P<indent> *)(?P<key>[^\s#:'\"-][^:#]*?|\"[^\"]+\"|'[^']+'):(?P<rest>.*)$"
)


def _render(value: Any, original: str) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    text = str(value)
    if original[:1] in ("'", '"'):
        return f"{original[0]}{text}{original[0]}"
    return text


def set_yaml_value(text: str, path: Sequence[Any], value: Any) -> str:
    """Replace one scalar in block-style YAML text, keeping every other byte.

    ``path`` is the list of keys from the top (``["timing", "fees", "shapes_total"]``).
    The value's trailing comment is kept. Raises ``KeyError`` when the path is not a
    scalar line of the file.
    """
    want = [str(p) for p in path]
    stack: list[tuple[int, str]] = []
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("- "):
            continue
        m = _KEY_LINE.match(line.rstrip("\n"))
        if not m:
            continue
        indent = len(m.group("indent"))
        key = m.group("key").strip().strip("'\"")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, key))
        if [k for _, k in stack] != want:
            continue
        rest = m.group("rest")
        body, sep, comment = rest.partition(" #")
        old = body.strip()
        if not old:
            raise KeyError(f"{'.'.join(want)} is not a scalar line")
        lead = body[: len(body) - len(body.lstrip())] or " "
        tail = body[len(body.rstrip()) :] + (f"{sep}{comment}" if sep else "")
        end = "\n" if line.endswith("\n") else ""
        lines[i] = f"{m.group('indent')}{m.group('key')}:{lead}{_render(value, old)}{tail}{end}"
        return "".join(lines)
    raise KeyError(f"{'.'.join(want)} not found")


def get_path(data: Any, path: Sequence[Any]) -> Any:
    """Value at ``path`` in loaded YAML (keys compared as text, so ``0.1`` finds ``0.1``)."""
    node = data
    for p in path:
        if not isinstance(node, dict):
            raise KeyError(str(p))
        match = [k for k in node if str(k) == str(p)]
        if not match:
            raise KeyError(str(p))
        node = node[match[0]]
    return node


def switch_problems(reg: dict[str, Any], assumptions: Path) -> list[str]:
    """Switches whose current value in ``assumptions/`` is not the register's "new" value."""
    out = []
    for cid, cause in reg["causes"].items():
        sw = cause["switch"]
        if not isinstance(sw, list):
            continue
        for edit in sw:
            f = assumptions / edit["file"]
            if not f.is_file():
                out.append(f"{cid}: {f} missing")
                continue
            try:
                now = get_path(yaml.safe_load(f.read_text(encoding="utf-8")), edit["path"])
            except KeyError:
                out.append(f"{cid}: {edit['file']} has no {edit['path']}")
                continue
            if str(now) != str(edit["new"]):
                out.append(f"{cid}: {edit['file']} {edit['path']} is {now!r}, not {edit['new']!r}")
    return out


# ----------------------------------------------------------------- work folder, markers, lock


@dataclass
class Plan:
    """One step's settings and what it found while planning."""

    step: str
    work: Path
    states: tuple[str, ...]
    static: Path = STATIC
    packs: Path = PACKS
    lock: Path | None = None
    draws: int = 2000
    seed: int = 0
    dry_run: bool = False
    force: bool = False
    register: Path = REGISTER
    docs_copy: Path | None = None
    stop_before: str | None = None
    missing: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    later: dict[str, int] = field(default_factory=dict)
    quiet: bool = False
    strict: bool = False

    def marker(self, name: str) -> Path:
        """Marker file of one finished piece."""
        return self.work / "markers" / self.step / f"{name}.json"

    def done(self, name: str) -> bool:
        """True when the piece finished before and ``--force`` was not given."""
        return self.marker(name).is_file() and not self.force

    def mark(self, name: str, **info: Any) -> None:
        """Write a piece's marker (time and what it did)."""
        m = self.marker(name)
        m.parent.mkdir(parents=True, exist_ok=True)
        info["finished"] = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
        m.write_text(json.dumps(info, indent=1, default=str) + "\n", encoding="utf-8")

    def need(self, path: Path, why: str, made_by: str | None = None) -> None:
        """Note an input file the step needs; a missing one is listed.

        ``made_by`` names the earlier step that writes the file: when it is missing it is
        counted as still to come, not as missing.
        """
        if path.exists():
            return
        if made_by and not self.strict:
            self.later[made_by] = self.later.get(made_by, 0) + 1
        else:
            self.missing.append(f"{why}: {path}")

    def say(self, text: str) -> None:
        """Print one line (and keep it for the dry-run listing)."""
        self.lines.append(text)
        if not self.quiet:
            print(text, flush=True)


def ordered(states: Iterable[str]) -> tuple[str, ...]:
    """States in run order: Pennsylvania last (largest, and last in the export)."""
    s = list(dict.fromkeys(states))
    return tuple([x for x in s if x != "PA"] + [x for x in s if x == "PA"])


class LockBusyError(RuntimeError):
    """The heavy lock is held by someone else."""


class HeavyLock:
    """The shared heavy lock: ``mkdir`` succeeds or the step does not run."""

    def __init__(self, path: Path, what: str) -> None:
        self.path = Path(path)
        self.what = what
        self.mine = False

    def __enter__(self) -> HeavyLock:
        try:
            self.path.mkdir()
        except FileExistsError as err:
            owner = " ".join(p.read_text(errors="replace").strip() for p in self.path.glob("*"))
            raise LockBusyError(f"heavy lock busy: {owner or self.path}") from err
        self.mine = True
        (self.path / "owner").write_text(f"restatement {self.what} {dt.datetime.now()}\n")
        return self

    def __exit__(self, *exc: object) -> None:
        if self.mine:
            (self.path / "owner").unlink(missing_ok=True)
            self.path.rmdir()


def run_cmd(plan: Plan, name: str, cmd: Sequence[str], *, env: dict[str, str] | None = None) -> int:
    """Run one command from the repository folder, logging to ``<work>/logs/<name>.log``."""
    plan.say(f"  $ {' '.join(cmd)}")
    log = plan.work / "logs" / f"{plan.step}.{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as fh:
        rc = subprocess.run(
            list(cmd), cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env
        ).returncode
    if rc:
        plan.say(f"  failed ({rc}); log {log}")
    return rc


UV = ["uv", "run", "--locked"]


# ----------------------------------------------------------------- stage copies and runs


def tree_dir(plan: Plan, stage: str) -> Path:
    """A stage's private copy of the code and settings."""
    return plan.work / "trees" / stage


def build_tree(plan: Plan, reg: dict[str, Any], stage: str, packs: Path) -> Path:
    """Copy ``src/``, ``assumptions/`` and the Testland fixture; set the stage's old switches."""
    tree = tree_dir(plan, stage)
    if tree.exists():
        shutil.move(str(tree), str(plan.work / "trees" / f".{stage}.replaced.{os.getpid()}"))
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "src", tree / "src", ignore=ignore)
    shutil.copytree(ROOT / "assumptions", tree / "assumptions", ignore=ignore)
    shutil.copytree(ROOT / "tests" / "fixtures" / "testland", tree / "tests/fixtures/testland")
    (tree / "data").mkdir(parents=True)
    (tree / "data" / "packs").symlink_to(packs.resolve(), target_is_directory=True)
    for name in ("raw", "manifest.json"):  # read-only links: the copy fetches nothing
        if (ROOT / "data" / name).exists():
            (tree / "data" / name).symlink_to((ROOT / "data" / name).resolve())
    for edit in edits_for_stage(reg, stage):
        f = tree / "assumptions" / edit["file"]
        f.write_text(set_yaml_value(f.read_text("utf-8"), edit["path"], edit["old"]), "utf-8")
        got = get_path(yaml.safe_load(f.read_text("utf-8")), edit["path"])
        if str(got) != str(edit["old"]):
            raise RuntimeError(f"{edit['file']} {edit['path']}: set {edit['old']!r}, read {got!r}")
    return tree


def run_file(plan: Plan, stage: str, state: str) -> Path:
    """Where one stage run's summary is saved (the draws go beside it, ``.npz``)."""
    return plan.work / "runs" / stage / f"{state}.json"


def stage_run(plan: Plan, reg: dict[str, Any], stage: str, state: str) -> int:
    """Run the benchmark package of one state on the stage's copy, in its own process."""
    tree = tree_dir(plan, stage)
    out = run_file(plan, stage, state)
    out.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": str(tree / "src")}
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "_worker",
        "--tree",
        str(tree),
        "--state",
        state,
        "--out",
        str(out),
        "--draws",
        str(plan.draws),
        "--seed",
        str(plan.seed),
        "--stage",
        stage,
    ]
    return run_cmd(plan, f"{stage}.{state}", cmd, env=env)


def worker(tree: Path, state: str, out: Path, *, draws: int, seed: int, stage: str) -> int:
    """Inside a stage's copy: run, then save the records and the draws (never cached)."""
    import numpy as np

    import visionhousing
    from visionhousing.engine.core import run

    where = Path(visionhousing.__file__).resolve()
    if not where.is_relative_to(tree.resolve()):
        raise RuntimeError(f"engine imported from {where}, not from the stage copy {tree}")
    result = run(state, list(BENCHMARKS), seed=seed, draws=draws, use_cache=False)
    d = result.to_dict()
    rows: dict[str, Any] = {"baseline": {"value": d["baseline"]}}
    arrays: dict[str, Any] = {"baseline": np.asarray(result.baseline_draws, dtype=float)}
    for key in BENCHMARKS:
        rr = d["reform_results"][key]
        rows[key] = {"value": rr["added"], "pct": rr.get("pct_change")}
        arrays[key] = np.asarray(result.reforms[key].state_draws, dtype=float)
    rows["package"] = {"value": d["package"]["combined"], "pct": d["package"].get("pct_change")}
    arrays["package"] = np.asarray(result.package.state_draws, dtype=float)
    summary = {
        "state": state,
        "stage": stage,
        "seed": seed,
        "draws": draws,
        "hashes": d["hashes"],
        "as_of": d.get("as_of"),
        "rows": rows,
    }
    tmp = out.with_name(out.name + ".part")
    tmp.write_text(json.dumps(summary, default=str) + "\n", encoding="utf-8")
    with open(out.with_suffix(".npz.part"), "wb") as fh:
        np.savez_compressed(fh, **arrays)
    out.with_suffix(".npz.part").replace(out.with_suffix(".npz"))
    tmp.replace(out)
    return 0


def run_stages(plan: Plan, reg: dict[str, Any], stages: Sequence[str], packs: Path) -> int:
    """Build each stage's copy once and run every state on it; skip finished pieces."""
    for stage in stages:
        tname = f"tree.{stage}"
        if plan.done(tname) and tree_dir(plan, stage).is_dir():
            plan.say(f"[done] copy for stage {stage}")
        else:
            plan.say(f"[todo] copy for stage {stage} (packs: {packs})")
            if not plan.dry_run:
                build_tree(plan, reg, stage, packs)
                plan.mark(tname, packs=str(packs), edits=edits_for_stage(reg, stage))
        for state in plan.states:
            name = f"run.{stage}.{state}"
            if plan.done(name) and run_file(plan, stage, state).is_file():
                plan.say(f"[done] stage {stage} {state}")
                continue
            plan.say(f"[todo] stage {stage} {state}: benchmark package, seed {plan.seed}")
            if plan.dry_run:
                continue
            rc = stage_run(plan, reg, stage, state)
            if rc:
                return rc
            plan.mark(name, file=str(run_file(plan, stage, state)))
    return 0


# ----------------------------------------------------------------- reading saved editions


def _saved(path: Path) -> Any:
    from visionhousing.export_static import read_saved

    return read_saved(path)


def edition_rows(static: Path, state: str) -> dict[str, Any]:
    """Baseline, the five benchmarks and the package from a saved static edition."""
    runs = static / state / "runs"
    out: dict[str, Any] = {}
    base = _saved(runs / "baseline.json")
    out["baseline"] = {"value": base["baseline"], "hashes": base.get("hashes"), "key": "baseline"}
    for key in BENCHMARKS:
        f = runs / f"{key}.json"
        if not f.is_file():
            continue
        d = _saved(f)
        rr = d["reform_results"][key]
        out[key] = {
            "value": rr["added"],
            "pct": rr.get("pct_change"),
            "hashes": d.get("hashes"),
            "key": key,
            "measured": measured_status(rr),
        }
    f = runs / "package.json"
    if f.is_file():
        d = _saved(f)
        out["package"] = {
            "value": d["package"]["combined"],
            "pct": d["package"].get("pct_change"),
            "hashes": d.get("hashes"),
            "key": "package",
        }
    return out


def measured_status(rr: dict[str, Any]) -> dict[str, Any] | None:
    """Whether a saved reform result is shown as measured statewide, with the engine's label.

    Transit-oriented density carries a status block (``status.statewide``): ``shown`` is
    false when too few bus stops have a measured schedule, and the reform is then "not
    measured". Other reforms carry none (``None``).
    """
    wide = ((rr.get("status") or {}).get("statewide")) or {}
    if "shown" not in wide:
        return None
    return {"measured": bool(wide["shown"]), "label": str(wide.get("label") or "")}


def run_id(state: str, key: str, hashes: dict[str, Any] | None, seed: int, draws: int) -> str:
    """Run id as the app writes it: state, key, the three hash prefixes, seed, draws."""
    h = hashes or {}
    marks = ".".join(str(h.get(k) or "")[:12] for k in ("code", "data", "assumptions"))
    return f"{state}/{key}/{marks}/seed-{seed}/draws-{draws}"


def same_range(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    """True when two records hold the same P10 / P50 / P90 (or value), to rounding noise."""
    if not a or not b:
        return False
    for k in ("p10", "p50", "p90", "value"):
        x, y = a.get(k), b.get(k)
        if (x is None) != (y is None):
            return False
        if x is not None and abs(float(x) - float(y)) > 1e-9 * max(1.0, abs(float(x))):
            return False
    return True


def shown(rec: dict[str, Any] | None) -> str:
    """``P50 (P10-P90) unit`` from a record, with the engine's own number format."""
    from visionhousing.engine.records import format_number

    if not rec:
        return "n/a"
    unit = rec.get("unit", "")
    if rec.get("p50") is None:
        return format_number(float(rec["value"]), unit) if rec.get("value") is not None else "n/a"
    p10, p50, p90 = (format_number(float(rec[k])) for k in ("p10", "p50", "p90"))
    return f"{p50} ({p10} to {p90}) {unit}".strip()


def shown_display(rec: dict[str, Any] | None) -> str:
    """``P50 (P10 to P90) unit`` by the display rule (``visionhousing.explain.numbers``).

    Three significant figures; homes whole from one up. Used for the per-draw effects,
    which are differences, so the engine's full figures would print float noise.
    """
    from visionhousing.explain.numbers import COUNT_UNITS, count, num

    if not rec or rec.get("p50") is None:
        return "n/a"
    unit = rec.get("unit", "")
    fmt = count if unit in COUNT_UNITS else num
    p10, p50, p90 = (fmt(float(rec[k])) for k in ("p10", "p50", "p90"))
    return f"{p50} ({p10} to {p90}) {unit}".strip()


def effect_size(rec: dict[str, Any]) -> float:
    """Largest absolute P10 / P50 / P90 of a per-draw effect."""
    return max(abs(float(rec[k])) for k in ("p10", "p50", "p90"))


def figures(rec: dict[str, Any] | None) -> dict[str, Any] | None:
    """The record's unrounded P10 / P50 / P90 (or value) and unit, for readers that round again.

    ``shown`` prints the engine's own full figures; a slide that prints three significant
    figures rounds these instead of the printed text, so it rounds once, from the record.
    """
    if not rec:
        return None
    keys = ("p10", "p50", "p90") if rec.get("p50") is not None else ("value",)
    if any(rec.get(k) is None for k in keys):
        return None
    return {**{k: float(rec[k]) for k in keys}, "unit": rec.get("unit", "")}


# ----------------------------------------------------------------- reproduce check


def reproduce_check(plan: Plan, reg: dict[str, Any], published: Path) -> dict[str, Any]:
    """Compare stage ``reproduce`` with the published edition, row by row.

    A row that differs is explained when a no-switch cause reaches it; otherwise it is
    unlisted and the restatement stops.
    """
    free = [c for c, v in reg["causes"].items() if v["switch"] == "none"]
    report: dict[str, Any] = {"rows": [], "unlisted": []}
    for state in plan.states:
        old = edition_rows(published, state)
        new = json.loads(run_file(plan, "reproduce", state).read_text("utf-8"))["rows"]
        for row in ("baseline", *BENCHMARKS, "package"):
            if row not in old:
                continue
            equal = same_range(old[row]["value"], new[row]["value"])
            why = [] if equal else [c for c in free if reaches(reg["causes"][c], state, row)]
            entry = {
                "state": state,
                "row": row,
                "equal": equal,
                "published": shown(old[row]["value"]),
                "reproduced": shown(new[row]["value"]),
                "explained_by": why,
            }
            report["rows"].append(entry)
            if not equal and not why:
                report["unlisted"].append(entry)
    return report


# ----------------------------------------------------------------- the table


def _effect(a: Any, b: Any, row: str, stage: str, unit: str) -> dict[str, Any]:
    from visionhousing.engine.records import from_draws

    rec = from_draws(
        f"change in {row} from stage {stage}",
        b - a,
        unit,
        expression=f"{row} after stage {stage} minus {row} before it, in the same draw",
    )
    return rec.model_dump()


def _moved(rec: dict[str, Any], floor: float = 0.0) -> bool:
    """True when a per-draw effect reaches ``floor`` (homes) at P10, P50 or P90.

    An effect under the floor (half a home by default, ``effect_floor`` in the register)
    is float noise or far below anything the table could print, so it is not listed.
    """
    return effect_size(rec) >= floor and effect_size(rec) > 1e-9


def status_change(o: dict[str, Any], n: dict[str, Any]) -> dict[str, Any] | None:
    """Old -> new "measured" status of a row, when it changed (else ``None``)."""
    a, b = (o or {}).get("measured"), (n or {}).get("measured")
    if not a or not b or a["measured"] == b["measured"]:
        return None

    def word(s: dict[str, Any]) -> str:
        return "measured" if s["measured"] else "not measured"

    return {"old": word(a), "new": word(b), "old_label": a["label"], "new_label": b["label"]}


def build_table(plan: Plan, reg: dict[str, Any], published: Path, new_static: Path | None) -> dict:
    """The old -> new table per state, with per-draw effects by stage and cause words.

    ``new_run_id`` is the run id of the export's own saved run (``<static>/<ST>/runs``),
    the run a reader can open; only when no export is at hand (a Testland table) is it
    the final stage run's id.
    """
    import numpy as np

    causes = reg["causes"]
    stages = [s["id"] for s in reg["stages"]]
    free = [c for c, v in causes.items() if v["switch"] == "none"]
    floor = float(reg.get("effect_floor", 0.0))
    out: dict[str, Any] = {
        "published_on": reg.get("published_on"),
        "published_commit": reg.get("published_commit"),
        "states": {},
    }
    for state in plan.states:
        old = edition_rows(published, state)
        runs = {s: json.loads(run_file(plan, s, state).read_text("utf-8")) for s in stages}
        draws = {s: np.load(run_file(plan, s, state).with_suffix(".npz")) for s in stages}
        final = runs[stages[-1]]
        export = (
            edition_rows(new_static, state) if new_static and (new_static / state).is_dir() else {}
        )
        rows = []
        for row in ("baseline", *BENCHMARKS, "package"):
            o = old.get(row, {})
            n = final["rows"][row]
            unit = n["value"].get("unit", "units")
            effects, cause_words = [], []
            if o and not same_range(o.get("value"), runs["reproduce"]["rows"][row]["value"]):
                for c in free:
                    if reaches(causes[c], state, row):
                        cause_words.append(causes[c]["title"])
                if not cause_words:
                    cause_words.append("unlisted difference between published and reproduced")
            for i in range(1, len(stages)):
                a, b = draws[stages[i - 1]][row], draws[stages[i]][row]
                eff = _effect(a, b, row, stages[i], unit)
                if not _moved(eff, floor):
                    continue
                own = [
                    causes[c]["title"]
                    for c in reg["stages"][i]["causes"]
                    if reaches(causes[c], state, row)
                ]
                words = own or [f"stage {stages[i]} (no listed cause reaches this row)"]
                cause_words.extend(words)
                effects.append({"stage": stages[i], "causes": words, "effect": eff})
            exp = export.get(row, {})
            status = status_change(o, exp)
            if status:  # e.g. not measured -> measured: a change even when 0 stays 0
                cause_words.extend(
                    causes[c]["title"]
                    for c in causes
                    if row in (causes[c].get("moves_status") or [])
                    and reaches(causes[c], state, row)
                )
            hashes = exp.get("hashes") if exp else final["hashes"]
            # A cause without a switch (a bug fix in the engine) can move the export after
            # the stage runs were made. Then the new column is the export's own record, and
            # the causes without a switch that reach the row say why.
            shipped = n
            if exp and not same_range(exp.get("value"), n["value"]):
                shipped = {"value": exp["value"], "pct": exp.get("pct")}
                cause_words.extend(
                    causes[c]["title"] for c in free if reaches(causes[c], state, row)
                )
            rows.append(
                {
                    "row": row,
                    "old": shown(o.get("value")) if o else "not published",
                    "old_value": figures(o.get("value")) if o else None,
                    "old_run_id": run_id(state, row, o.get("hashes"), plan.seed, plan.draws)
                    if o
                    else "",
                    "old_pct": shown(o.get("pct")) if o.get("pct") else "",
                    "new": shown(shipped["value"]),
                    "new_value": figures(shipped["value"]),
                    "new_run_id": run_id(state, row, hashes, plan.seed, plan.draws),
                    "new_run_id_from": "export" if exp else "stage run",
                    "new_pct": shown(shipped.get("pct")) if shipped.get("pct") else "",
                    "reproduced": shown(runs["reproduce"]["rows"][row]["value"]),
                    "export_matches": (same_range(exp.get("value"), n["value"]) if exp else None),
                    "status_change": status,
                    "effects": effects,
                    "causes": list(dict.fromkeys(cause_words)),
                }
            )
        measured = {r["row"]: r["causes"] for r in rows}
        out["states"][state] = {
            "rows": rows,
            "variants": variant_rows(reg, state, published, new_static, measured),
            "ranking": ranking_rows(state, published, new_static),
            "budget_grid": budget_rows(state, published, new_static, reg),
        }
    return out


def _alternatives(static: Path | None, state: str) -> dict[str, Any]:
    f = static / state / "alternatives.json" if static else None
    return _saved(f) if f and f.is_file() else {}


def _row_moved(o: dict[str, Any], n: dict[str, Any]) -> bool:
    """True when an Alternatives row's numbers differ (P50s, shares of draws, status)."""
    for k in ("added", "diff"):
        a, b = (o.get(k) or {}).get("p50"), (n.get(k) or {}).get("p50")
        if (a is None) != (b is None):
            return True
        if a is not None and abs(float(a) - float(b)) > 1e-9 * max(1.0, abs(float(a))):
            return True
    shares = [(r.get(k) or {}).get("share") for r in (o, n) for k in ("below", "above")]
    return o.get("status") != n.get("status") or shares[:2] != shares[2:]


def _titles(reg: dict[str, Any], ids: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(reg["causes"][c]["title"] for c in ids))


TAG_KEYS = frozenset({"basis", "basis_text"})
"""Alternatives-row fields that tag a row and carry no number (left out of a comparison)."""


def variant_causes(
    reg: dict[str, Any],
    state: str,
    fam: str,
    vid: str,
    o: dict[str, Any] | None,
    n: dict[str, Any] | None,
    measured: dict[str, list[str]],
) -> tuple[list[str], str]:
    """The causes that moved one Alternatives row, and how they were found.

    Returns ``(titles, basis)``. Basis ``measured``: the causes measured on the row's own
    benchmark (a variant is paired with its benchmark draw by draw, so what moved the
    benchmark moved the variant), plus a cause the register names for this row by id.
    ``new row`` / ``now the headline``: the register says which cause added the row or made
    it the headline (``adds_rows``, ``now_headline``). ``text``: no number moved, only the
    printed text. ``can reach``: nothing was measured on the row, so the causes that can
    reach it are listed as such, never as measured.
    """
    causes = reg["causes"]
    in_state = [c for c, v in causes.items() if reaches_variant(v, state, fam, vid)]
    by_id = [
        c
        for c in in_state
        if isinstance(causes[c]["reaches"].get("variants"), list)
        and vid in causes[c]["reaches"]["variants"]
    ]
    # The row's basis tag (fitted / team judgement) came after the first edition and moves
    # no number, so it is left out of the comparison.
    o, n = (
        None if r is None else {k: v for k, v in r.items() if k not in TAG_KEYS} for r in (o, n)
    )
    if o == n:
        return [], ""
    if not o:
        adds = [c for c in in_state if vid in (causes[c].get("adds_rows") or [])]
        return _titles(reg, [*adds, *by_id]), "new row"
    if not n:
        now = [c for c in causes if vid in (causes[c].get("now_headline") or [])]
        return _titles(reg, now), "now the headline" if now else "dropped"
    if not _row_moved(o, n):
        other = {k for k in {*o, *n} if o.get(k) != n.get(k)} - {"added", "diff"}
        if not other:
            # Same numbers, only the printed figures: range text ("not shown" became a
            # printed range) or the display rule; no record changed either way.
            ranged = "not shown" in json.dumps(o) and "not shown" not in json.dumps(n)
            cid = "range_text" if ranged else "display_rounding"
            return _titles(reg, [cid] if cid in causes else []), "text"
    title_of = {v["title"]: c for c, v in causes.items()}
    bench = [title_of[t] for t in measured.get(fam, []) if t in title_of]
    found = [c for c in bench if c in in_state] + by_id
    if found:
        return _titles(reg, found), "measured"
    return _titles(reg, in_state), "can reach"


def variant_rows(
    reg: dict[str, Any],
    state: str,
    published: Path,
    new_static: Path | None,
    measured: dict[str, list[str]] | None = None,
) -> list:
    """Every named variant's Alternatives row, old -> new, with the causes that moved it.

    ``measured`` maps each headline row (``adu``, ``fees``, ...) to the causes the table
    measured on it; see :func:`variant_causes`.
    """
    old, new = _alternatives(published, state), _alternatives(new_static, state)
    out = []
    families = list(dict.fromkeys([*(old.get("reforms") or {}), *(new.get("reforms") or {})]))
    for fam in families:
        o_rows = {r["id"]: r for r in ((old.get("reforms") or {}).get(fam) or {}).get("rows", [])}
        n_rows = {r["id"]: r for r in ((new.get("reforms") or {}).get(fam) or {}).get("rows", [])}
        for vid in dict.fromkeys([*o_rows, *n_rows]):
            o, n = o_rows.get(vid), n_rows.get(vid)

            def cell(r: dict[str, Any] | None, k: str) -> str:
                v = (r or {}).get(k) or {}
                return f"{v.get('mid', '')} ({v.get('range', '')})".strip() if v else ""

            words, basis = variant_causes(reg, state, fam, vid, o, n, measured or {})
            if n:
                new_cell = cell(n, "added")
            else:
                new_cell = basis if basis == "now the headline" else "not in this edition"
            out.append(
                {
                    "family": fam,
                    "id": vid,
                    "title": (n or o or {}).get("title", ""),
                    "old": cell(o, "added") if o else "not published",
                    "new": new_cell,
                    "old_diff": cell(o, "diff"),
                    "new_diff": cell(n, "diff"),
                    "status": (n or {}).get("status", ""),
                    "causes": words,
                    "cause_basis": basis,
                }
            )
    return out


def _ranking(static: Path | None, state: str) -> dict[str, Any]:
    f = static / state / "comparisons" / "ranking.json" if static else None
    return (_saved(f) or {}).get("ranking", {}) if f and f.is_file() else {}


def ranking_rows(state: str, published: Path, new_static: Path | None) -> list:
    """Each pair's share of draws in which the higher reform adds more, old -> new (by scope)."""
    old, new = _ranking(published, state), _ranking(new_static, state)

    def key(p: dict[str, Any]) -> tuple[Any, Any]:
        return (p.get("higher"), p.get("lower"))

    o = {key(p): p for p in old.get("pairs") or []}

    def scope_texts(p: dict[str, Any]) -> dict[str, str]:
        # Each scope's own sentence from the payload (share, error and scope words).
        return {
            s: str(v["text"])
            for s, v in (p.get("by_scope") or {}).items()
            if isinstance(v, dict) and v.get("text")
        }

    def shares(p: dict[str, Any]) -> dict[str, float]:
        out = {}
        if p.get("share_draws_higher_adds_more") is not None:
            out["headline"] = float(p["share_draws_higher_adds_more"])
        for s, v in (p.get("by_scope") or {}).items():
            if isinstance(v, dict) and v.get("share_draws_higher_adds_more") is not None:
                out[s] = float(v["share_draws_higher_adds_more"])
        return out

    rows = []
    for p in new.get("pairs") or old.get("pairs") or []:
        before = o.get(key(p)) or o.get((p.get("lower"), p.get("higher"))) or {}
        rows.append(
            {
                "higher": p.get("higher"),
                "lower": p.get("lower"),
                "old": before.get("text", ""),
                "new": p.get("text", "") if new else "",
                "old_by_scope": scope_texts(before),
                "new_by_scope": scope_texts(p) if new else {},
                "old_shares": shares(before),
                "new_shares": shares(p) if new else {},
            }
        )
    if new.get("not_measured"):
        rows.append({"not_measured": [x.get("reform") for x in new["not_measured"]]})
    return rows


def budget_rows(
    state: str, published: Path, new_static: Path | None, reg: dict[str, Any] | None = None
) -> list:
    """The budget grid's $20 million / $25,000 cell with the law change, old -> new.

    A record the first edition did not have prints "not published". A record that moved
    names the register's causes for the budget grid in this state.
    """

    def cell(static: Path | None) -> dict[str, Any]:
        f = static / state / "adu-budget-grid.json" if static else None
        if not (f and f.is_file()):
            return {}
        for c in (_saved(f).get("grid") or {}).get("cells") or []:
            if c.get("arm") == "both" and c.get("appropriation") == 20e6 and c.get("award") == 25e3:
                return c
        return {}

    o, n = cell(published), cell(new_static)
    if not (o or n):
        return []
    keys = ("added", "program_added_comparable", "cost_per_added_comparable", "cost_per_added_unit")
    words = [
        c["title"]
        for c in ((reg or {}).get("causes") or {}).values()
        if reaches(c, state, "budget_grid")
    ]
    return [
        {
            "record": k,
            "old": shown(o.get(k)) if o.get(k) else "not published",
            "new": shown(n.get(k)) if n.get(k) else "",
            "old_value": figures(o.get(k)),
            "new_value": figures(n.get(k)),
            "causes": words if o.get(k) and not same_range(o.get(k), n.get(k)) else [],
        }
        for k in keys
    ]


def table_markdown(table: dict[str, Any], *, level: int = 1) -> str:
    """The table as Markdown: one section per state, every number copied from the JSON.

    ``level`` is the heading level of the title (state sections sit one below it), so
    the same text can sit inside a larger document.
    """
    h = "#" * level
    commit = table.get("published_commit")
    edition = f"{table.get('published_on')}" + (f" (commit {commit})" if commit else "")
    lines = [f"{h} Restatement: published {edition} -> restated", ""]
    for state, body in table["states"].items():
        lines += [
            f"{h}# {state}",
            "",
            "| Row | Published | Restated | % of baseline | Causes |",
            "|---|---|---|---|---|",
        ]
        for r in body["rows"]:
            pct = f"{r['old_pct']} -> {r['new_pct']}" if r["new_pct"] else ""
            effects = "; ".join(
                f"{', '.join(e['causes'])}: {shown_display(e['effect'])}" for e in r["effects"]
            )
            causes = effects or ", ".join(r["causes"]) or "unchanged"
            st = r.get("status_change")
            if st:
                causes = f"status {st['old']} -> {st['new']}: {', '.join(r['causes'])}" + (
                    f"; {effects}" if effects else ""
                )
            if r["effects"] and len(r["causes"]) > sum(len(e["causes"]) for e in r["effects"]):
                causes += "; also " + ", ".join(
                    c for c in r["causes"] if not any(c in e["causes"] for e in r["effects"])
                )
            lines.append(
                f"| {r['row']} | {r['old']}<br>`{r['old_run_id']}` | {r['new']}<br>"
                f"`{r['new_run_id']}` | {pct} | {causes} |"
            )
        if body["variants"]:
            lines += [
                "",
                "Named variants (Alternatives rows):",
                "",
                "| Reform | Variant | Published | Restated | Paired difference | Causes |",
                "|---|---|---|---|---|---|",
            ]
            for v in body["variants"]:
                words = ", ".join(v["causes"])
                if v.get("cause_basis") == "can reach" and words:
                    words = f"not measured on this row; can reach it: {words}"
                diff = (
                    f"{v['old_diff']} -> {v['new_diff']}" if v["old_diff"] or v["new_diff"] else ""
                )
                lines.append(
                    f"| {v['family']} | {v['id']} | {v['old']} | {v['new']} | {diff} | {words} |"
                )
        if body["ranking"]:
            lines += ["", "Ranking pairs:", ""]
            for p in body["ranking"]:
                if "not_measured" in p:
                    lines.append(f"- Not measured, not ranked: {', '.join(p['not_measured'])}")
                else:
                    lines.append(
                        f"- {p['higher']} over {p['lower']}: {p['old'] or 'n/a'} -> "
                        f"{p['new'] or 'n/a'}"
                    )
                    for text in (p.get("new_by_scope") or {}).values():
                        lines.append(f"  - Other scope, restated: {text}")
        if body["budget_grid"]:
            lines += ["", "Budget grid, $20 million and $25,000 awards, with the law change:", ""]
            lines += [
                f"- {b['record']}: {b['old']} -> {b['new']}"
                + (f" ({', '.join(b['causes'])})" if b.get("causes") else "")
                for b in body["budget_grid"]
            ]
        lines.append("")
    return "\n".join(lines)


def named_causes(table: dict[str, Any], reg: dict[str, Any]) -> list[str]:
    """Register ids of the causes the table names, in register order."""
    titles = set()
    for body in table["states"].values():
        for r in body["rows"]:
            titles.update(r["causes"])
        for v in body["variants"]:
            titles.update(v["causes"])
        for b in body.get("budget_grid") or []:
            titles.update(b.get("causes") or [])
    return [c for c, v in reg["causes"].items() if v["title"] in titles]


def causes_markdown(table: dict[str, Any], reg: dict[str, Any]) -> str:
    """One line per cause the table names: what changed, and how its effect is shown.

    A cause with a setting has its effect measured in this run, inside each draw (the
    stage rows above). A cause with no old setting kept is in every stage; its size is
    the one its own paired run reported when the change landed, quoted as words.
    """
    lines = []
    for c in named_causes(table, reg):
        v = reg["causes"][c]
        line = f"- **{v['title']}.** {cause_words(v['what'])}"
        if v["switch"] == "none":
            documented = cause_words(v.get("documented", ""))
            line += " No old setting is kept, so it is in every stage."
            line += f" How it was measured when it landed: {documented}" if documented else ""
        else:
            line += " Measured in this run, inside each draw (see the stage effects above)."
            if isinstance(v["switch"], list):
                line += (
                    " Setting: "
                    + "; ".join(
                        f"`{e['file']}` {'.'.join(map(str, e['path']))} {e['old']} -> {e['new']}"
                        for e in v["switch"]
                    )
                    + "."
                )
        lines.append(line)
    return "\n".join(lines) if lines else "- No cause moved a published number."


def near_tie_words(root: Path = ROOT) -> str:
    """The near-tie band as words ("40% to 60%"), read from ``assumptions/decision.yaml``."""
    from visionhousing.explain.numbers import num

    f = root / "assumptions" / "decision.yaml"
    band = (
        (yaml.safe_load(f.read_text("utf-8")) or {}).get("near_tie_share") if f.is_file() else None
    )
    if not band:
        return "the near-tie band (`near_tie_share` in assumptions/decision.yaml)"
    lo, hi = (num(100 * float(x)) for x in band)
    return f"{lo}% to {hi}%"


def cause_words(text: Any) -> str:
    """A register text on one line, with ``{near_tie_share}`` filled from its setting.

    The register holds words only; a number it needs (the near-tie band) comes from the
    file that sets it, so the words and the setting cannot drift apart.
    """
    out = " ".join(str(text or "").split())
    return out.replace("{near_tie_share}", near_tie_words()) if "{near_tie_share}" in out else out


# ----------------------------------------------------------------- size checks


def size_report(static: Path) -> dict[str, Any]:
    """Static folder raw and gzip bytes; context files (Patterns included) gzip bytes."""
    from visionhousing.export_static import folder_gzip_size, folder_size

    raw, gz = folder_size(static), folder_gzip_size(static)
    ctx = [*sorted(static.glob("*/context.json")), *sorted(static.glob("*/context_patterns.json"))]
    us = static / "US" / "context_state.json"
    ctx += [us] if us.is_file() else []
    cgz = sum(len(gzip.compress(p.read_bytes(), 6, mtime=0)) for p in ctx)
    return {
        "raw_bytes": raw,
        "gzip_bytes": gz,
        "context_gzip_bytes": cgz,
        "context_files": len(ctx),
        "ok": raw <= STATIC_RAW_LIMIT and gz <= STATIC_GZIP_LIMIT and cgz <= CONTEXT_GZIP_LIMIT,
        "limits": {
            "raw": STATIC_RAW_LIMIT,
            "gzip": STATIC_GZIP_LIMIT,
            "context": CONTEXT_GZIP_LIMIT,
        },
    }


def duplicate_copies(root: Path = ROOT) -> list[str]:
    """Files or folders named like a synced duplicate ("name 2", "name 3.json")."""
    skip = {".venv", "node_modules", ".git"}
    rx = re.compile(r" \d+(\.[^/]*)?$")
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for n in [*dirnames, *filenames]:
            if rx.search(n):
                out.append(str(Path(dirpath, n).relative_to(root)))
    return sorted(out)


# ----------------------------------------------------------------- the steps


def published_dir(plan: Plan) -> Path:
    """The saved "old" edition of the static files."""
    return plan.work / "published"


def packs_old(plan: Plan) -> Path:
    """The saved "old" data packs."""
    return plan.work / "packs_old"


def need_edition(plan: Plan, static: Path, why: str, made_by: str | None = None) -> None:
    """Note the static files the table and the reproduce check read."""
    for st in plan.states:
        for key in ("baseline", *BENCHMARKS, "package"):
            plan.need(static / st / "runs" / f"{key}.json", why, made_by)


def need_pack(plan: Plan, packs: Path, why: str) -> None:
    """Note each real state's pack manifest (Testland reads its fixture)."""
    for st in plan.states:
        if st == TESTLAND:
            plan.need(ROOT / "tests" / "fixtures" / "testland", why)
        else:
            plan.need(packs / st / "pack_manifest.json", why)


def step_old(plan: Plan, reg: dict[str, Any]) -> int:
    """Snapshot the published edition and packs, run the old-pack stages, check reproduce."""
    plan.need(plan.register, "cause register")
    for p in switch_problems(reg, ROOT / "assumptions"):
        plan.missing.append(f"switch not at its new value: {p}")
    if not plan.done("snapshot"):
        need_edition(plan, plan.static, "published static run")
        need_pack(plan, plan.packs, "current data pack")
    plan.say(
        ("[done] " if plan.done("snapshot") else "[todo] ")
        + f"save published static files and packs -> {published_dir(plan)}, {packs_old(plan)}"
    )
    if plan.dry_run:
        run_stages(plan, reg, OLD_PACK_STAGES, packs_old(plan))
        plan.say("[todo] reproduce check: stage reproduce against the published edition")
        return 0
    if not plan.done("snapshot"):
        if plan.missing:
            return EXIT_MISSING
        for st in plan.states:
            shutil.copytree(plan.static / st, published_dir(plan) / st, dirs_exist_ok=True)
            if st != TESTLAND:
                shutil.copytree(plan.packs / st, packs_old(plan) / st, dirs_exist_ok=True)
        packs_old(plan).mkdir(parents=True, exist_ok=True)
        ids = {
            st: {
                r: run_id(st, r, v.get("hashes"), plan.seed, plan.draws)
                for r, v in edition_rows(published_dir(plan), st).items()
            }
            for st in plan.states
        }
        plan.mark("snapshot", run_ids=ids)
    rc = run_stages(plan, reg, OLD_PACK_STAGES, packs_old(plan))
    if rc:
        return rc
    report = reproduce_check(plan, reg, published_dir(plan))
    (plan.work / "reproduce.json").write_text(json.dumps(report, indent=1) + "\n", "utf-8")
    for e in report["rows"]:
        why = ", ".join(e["explained_by"])
        tag = "same" if e["equal"] else (f"explained: {why}" if why else "UNLISTED")
        plan.say(f"  {e['state']} {e['row']}: {e['published']} -> {e['reproduced']} [{tag}]")
    if report["unlisted"]:
        plan.say("STOP: a difference no listed cause explains (see reproduce.json)")
        return EXIT_UNLISTED
    return 0


def _pack_tables(folder: Path) -> set[str]:
    data = json.loads((folder / "pack_manifest.json").read_text("utf-8"))
    return {f["path"] for f in data.get("files", [])}


def check_pack(old: Path, new: Path) -> dict[str, Any]:
    """New pack vs old: tables lost, tables added, size against the pack budget, hashes."""
    o, n = _pack_tables(old), _pack_tables(new)
    size = sum(p.stat().st_size for p in new.rglob("*") if p.is_file())
    mo = json.loads((old / "pack_manifest.json").read_text("utf-8"))
    mn = json.loads((new / "pack_manifest.json").read_text("utf-8"))
    return {
        "lost": sorted(o - n),
        "added": sorted(n - o),
        "bytes": size,
        "within_budget": size <= PACK_BUDGET_BYTES,
        "pack_hash": {"old": mo.get("pack_hash"), "new": mn.get("pack_hash")},
        "ok": not (o - n) and size <= PACK_BUDGET_BYTES,
    }


def step_rebuild(plan: Plan, reg: dict[str, Any]) -> int:
    """Rebuild, check and swap each real state's pack; regenerate; run the new-pack stages."""
    real = [s for s in plan.states if s != TESTLAND]
    if real:
        plan.need(ROOT / "data" / "manifest.json", "download manifest (foreground fetches first)")
        plan.need(ROOT / "data" / "raw", "download cache")
    plan.need(plan.work / "markers" / "old" / "snapshot.json", "step old finished", "old")
    new_root = plan.work / "packs_new"
    for st in real:
        plan.need(packs_old(plan) / st / "pack_manifest.json", "saved old pack", "old")
        for name, cmd in (
            (f"build.{st}", [*UV, "visionhousing", "build", "--state", st, "--out", str(new_root)]),
        ):
            if plan.done(name):
                plan.say(f"[done] {name}")
                continue
            plan.say(f"[todo] {name}: rebuild into {new_root / st}")
            if plan.dry_run:
                plan.say(f"  $ {' '.join(cmd)}")
                continue
            if run_cmd(plan, name, cmd):
                return 1
            plan.mark(name)
        name = f"swap.{st}"
        if plan.done(name):
            plan.say(f"[done] {name}")
            continue
        plan.say(
            f"[todo] {name}: check tables and budget, move {plan.packs / st} to the work folder,"
            f" put the new pack in place"
        )
        if plan.dry_run:
            continue
        check = check_pack(packs_old(plan) / st, new_root / st)
        (plan.work / f"pack_check.{st}.json").write_text(json.dumps(check, indent=1), "utf-8")
        if not check["ok"]:
            plan.say(
                f"STOP: {st} pack check failed: lost {check['lost']}, {check['bytes']:,} bytes"
            )
            return 1
        incoming = plan.packs / f".{st}.incoming"
        shutil.copytree(new_root / st, incoming)
        (plan.work / "packs_replaced").mkdir(parents=True, exist_ok=True)
        shutil.move(str(plan.packs / st), str(plan.work / "packs_replaced" / st))
        incoming.rename(plan.packs / st)
        plan.mark(name, **check)
    # Law provision versions read assumptions/law/timeline.yaml: refreshed on the swapped pack
    # so a timeline edit made after the build (corrected quote locators) is in it.
    regen = [
        (
            f"law-tables.{st}",
            [*UV, "visionhousing", "law-tables", "--state", st, "--out", str(plan.packs)],
        )
        for st in real
        if st == "VT"
    ]
    # The rule table lists the real states only and loads their packs. A Testland-only run
    # has no real pack to read (a clean checkout has none), so it skips this piece and says so.
    if real:
        regen += [("rule-table", [*UV, "visionhousing", "baseline-card", "--rule-table"])]
    else:
        plan.say(
            "[skip] rule-table: no real state in this run; the baseline rule table covers"
            " the real states' packs only, so assumptions/calibration/baseline_rule_table.yaml"
            " is left as it is"
        )
    regen += [
        (f"uncertainty.{st}", [*UV, "visionhousing", "uncertainty-structure", "--state", st])
        for st in real
    ]
    for name, cmd in regen:
        if plan.done(name):
            plan.say(f"[done] {name}")
            continue
        plan.say(f"[todo] {name}: refresh a pack table or calibration file")
        if plan.dry_run:
            plan.say(f"  $ {' '.join(cmd)}")
            continue
        if run_cmd(plan, name, cmd):
            return 1
        plan.mark(name)
    return run_stages(plan, reg, NEW_PACK_STAGES, plan.packs)


def step_warm(plan: Plan, reg: dict[str, Any]) -> int:
    """``make warm STATE=ST`` per state, Pennsylvania last."""
    plan.need(ROOT / "Makefile", "Makefile")
    for st in plan.states:
        if st != TESTLAND:
            plan.need(plan.packs / st / "pack_manifest.json", "data pack")
        name = f"warm.{st}"
        cmd = ["make", "warm", f"STATE={st}"]
        if plan.done(name):
            plan.say(f"[done] {name}")
            continue
        plan.say(f"[todo] {name}")
        if plan.dry_run:
            plan.say(f"  $ {' '.join(cmd)}")
            continue
        if run_cmd(plan, name, cmd):
            return 1
        plan.mark(name)
    return 0


def step_export(plan: Plan, reg: dict[str, Any]) -> int:
    """Export each state, then Patterns, baseline card, sizes, documents, tests, verify."""
    pieces: list[tuple[str, list[str] | None]] = []
    for st in plan.states:
        if st != TESTLAND:
            plan.need(ROOT / "data" / "context" / st, "context layer built (make context)")
        pieces.append((f"export.{st}", ["make", "export-static", f"STATE={st}"]))
    for st in plan.states:
        code = (
            "from visionhousing.context.patterns import write_static_patterns as w; "
            f"r = w({st!r}, {str(plan.static)!r}); print(r); "
            "raise SystemExit(0 if r['written'] else 1)"
        )
        pieces.append((f"patterns.{st}", [*UV, "python", "-c", code]))
    pieces += [
        (
            "baseline-card",
            [*UV, "python", "-m", "visionhousing.api.baseline_view", "--data", str(plan.static)],
        ),
        ("sizes", None),
        ("docs-tables", [*UV, "python", "scripts/gen_docs_tables.py"]),
        ("docs-check", ["make", "docs"]),
        (
            "tests-export",
            [
                *UV,
                "pytest",
                "-q",
                "-m",
                "not realdata",
                "tests/test_answers.py",
                "tests/test_export_static.py",
            ],
        ),
        ("duplicates", None),
        ("verify", ["make", "verify"]),
    ]
    for name, cmd in pieces:
        if name == plan.stop_before and not plan.dry_run:
            plan.say(f"stopped before {name} (--stop-before); rerun without it to go on")
            return 0
        if plan.done(name):
            plan.say(f"[done] {name}")
            continue
        plan.say(f"[todo] {name}")
        if plan.dry_run:
            if cmd:
                plan.say(f"  $ {' '.join(cmd)}")
            continue
        if name == "sizes":
            rep = size_report(plan.static)
            plan.say(
                f"  static {rep['raw_bytes'] / 2**20:.2f} MiB raw, {rep['gzip_bytes'] / 2**20:.2f}"
                f" MiB gzip; context {rep['context_gzip_bytes']:,} bytes gzip"
            )
            if not rep["ok"]:
                plan.say("STOP: over a size limit")
                return 1
            flags = {}
            for st in plan.states:
                idx = plan.static / st / "index.json"
                flags[st] = (
                    json.loads(idx.read_text("utf-8")).get("context") if idx.is_file() else None
                )
            plan.say(f"  index context flags: {flags}")
            plan.mark(name, **rep, context_flags=flags)
            continue
        if name == "duplicates":
            dupes = duplicate_copies()
            plan.say(f"  {len(dupes)} duplicate-looking names (reported, never deleted)")
            plan.mark(name, found=dupes)
            continue
        if run_cmd(plan, name, cmd):
            return 1
        plan.mark(name)
    return 0


def step_table(plan: Plan, reg: dict[str, Any]) -> int:
    """Write ``<work>/table/restatement_table.json`` and ``.md``."""
    need_edition(plan, published_dir(plan), "published edition", "old")
    for s in [s["id"] for s in reg["stages"]]:
        by = "old" if s in OLD_PACK_STAGES else "rebuild"
        for st in plan.states:
            plan.need(run_file(plan, s, st), f"stage run {s}", by)
            plan.need(run_file(plan, s, st).with_suffix(".npz"), f"stage draws {s}", by)
    plan.say(f"[todo] table -> {plan.work / 'table'} (new edition: {plan.static})")
    if plan.dry_run:
        return 0
    if plan.missing:
        return EXIT_MISSING
    table = build_table(plan, reg, published_dir(plan), plan.static)
    folder = plan.work / "table"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "restatement_table.json").write_text(json.dumps(table, indent=1) + "\n", "utf-8")
    (folder / "restatement_table.md").write_text(table_markdown(table), "utf-8")
    if plan.docs_copy is not None:
        # Repository copy read by scripts/gen_docs_tables.py (the generated block in
        # docs/restatement_2026-12.md); numbers and words only, no local paths.
        plan.docs_copy.write_text(
            json.dumps({**table, "causes": named_causes(table, reg)}, indent=1) + "\n", "utf-8"
        )
    plan.mark("table", file=str(folder / "restatement_table.json"))
    return 0


STEP_FUNCS = {
    "old": step_old,
    "rebuild": step_rebuild,
    "warm": step_warm,
    "export": step_export,
    "table": step_table,
}
HEAVY = {"old", "rebuild", "warm", "export"}


def run_step(plan: Plan) -> int:
    """Plan or run one step; heavy steps run under the lock."""
    reg = load_register(plan.register)
    plan.say(
        f"restatement step {plan.step}: states {', '.join(plan.states)}; work {plan.work}"
        + (" (dry run: nothing runs, nothing is written)" if plan.dry_run else "")
    )
    if plan.dry_run:
        rc = STEP_FUNCS[plan.step](plan, reg)
        for m in plan.missing:
            plan.say(f"MISSING {m}")
        for step, n in plan.later.items():
            plan.say(f"to come: {n} files written by step {step}")
        plan.say(f"inputs: {'all present' if not plan.missing else f'{len(plan.missing)} missing'}")
        return EXIT_MISSING if plan.missing else rc
    check = dataclasses.replace(plan, dry_run=True, quiet=True, strict=True, missing=[], lines=[])
    STEP_FUNCS[plan.step](check, reg)
    if check.missing:
        for m in check.missing:
            plan.say(f"MISSING {m}")
        plan.say("nothing run: inputs are missing")
        return EXIT_MISSING
    plan.work.mkdir(parents=True, exist_ok=True)
    if plan.step not in HEAVY:
        return STEP_FUNCS[plan.step](plan, reg)
    if plan.lock is None:
        plan.say("a heavy step needs --lock (the shared heavy-lock folder)")
        return EXIT_LOCK
    try:
        with HeavyLock(plan.lock, f"{plan.step} {','.join(plan.states)}"):
            rc = STEP_FUNCS[plan.step](plan, reg)
    except LockBusyError as err:
        plan.say(str(err))
        return EXIT_LOCK
    for m in plan.missing:
        plan.say(f"MISSING {m}")
    return rc


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: one step, or the internal ``_worker`` that runs inside a stage copy."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_worker"]:
        p = argparse.ArgumentParser(prog="restatement _worker")
        for a in ("--tree", "--out"):
            p.add_argument(a, type=Path, required=True)
        p.add_argument("--state", required=True)
        p.add_argument("--stage", required=True)
        p.add_argument("--draws", type=int, default=2000)
        p.add_argument("--seed", type=int, default=0)
        a = p.parse_args(argv[1:])
        return worker(a.tree, a.state, a.out, draws=a.draws, seed=a.seed, stage=a.stage)
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--step", choices=STEPS, required=True)
    p.add_argument(
        "--work",
        type=Path,
        default=Path(
            os.environ.get("VISIONHOUSING_RESTATE_DIR", ROOT / "data/outputs/restatement")
        ),
    )
    p.add_argument("--states", default=",".join(REAL_STATES), help="comma-separated (TL for tests)")
    p.add_argument("--static", type=Path, default=STATIC, help="static data folder")
    p.add_argument("--packs", type=Path, default=PACKS, help="data packs folder")
    p.add_argument("--lock", type=Path, default=None, help="heavy-lock folder (heavy steps)")
    p.add_argument("--draws", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="redo finished pieces")
    p.add_argument("--register", type=Path, default=REGISTER)
    p.add_argument(
        "--docs-copy",
        type=Path,
        default=None,
        help="step table: also write the table here for the documents",
    )
    p.add_argument(
        "--stop-before",
        default=None,
        help="step export: stop before this piece (for example docs-tables)",
    )
    a = p.parse_args(argv)
    states = ordered(s.strip().upper() for s in a.states.split(",") if s.strip())
    plan = Plan(
        step=a.step,
        work=a.work,
        states=states,
        static=a.static,
        packs=a.packs,
        lock=a.lock,
        draws=a.draws,
        seed=a.seed,
        dry_run=a.dry_run,
        force=a.force,
        register=a.register,
        docs_copy=a.docs_copy,
        stop_before=a.stop_before,
    )
    return run_step(plan)


if __name__ == "__main__":
    sys.exit(main())
