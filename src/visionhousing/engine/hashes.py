"""The three fingerprints that identify a run, and the one list of assumption files.

Plain-language summary
----------------------
A result is only reproducible if you know exactly what produced it. Every run
carries three hashes (SHA-256 fingerprints; change one byte and the
fingerprint changes):

- **code**: the engine's source code, every ``.py`` file of the
  ``visionhousing`` package, in a fixed order, except the state context layer
  (``visionhousing/context/``) and the Ask assistant (``visionhousing/ask/``), see below.
- **data**: the state's data files (the state pack, or Testland).
- **assumptions**: the Assumption Ledger after this run's overrides, plus the
  bytes of every assumption file that can change a number (the ``engine``
  class below).

They are printed on every export. Two runs with the same three hashes, the
same reforms, the same seed and the same number of draws give the same numbers.

**One list of assumption files.** Every file under ``assumptions/`` is in one
of four classes, listed once here (:data:`ASSUMPTION_FILES` and
:data:`ASSUMPTION_GLOBS`):

- ``engine``: read when a run, or a cached comparison built from runs, is
  worked out, so an edit can change a number. These files make the run's
  assumptions fingerprint (through ``StateContext.calibration_hash``) and the
  comparisons disk-cache stamp.
- ``words``: never read by a run. Screen and brief text, card settings, and
  settings read only when a data pack or a study file is built (those reach a
  run only through the pack, which the data fingerprint covers, or through a
  file in ``assumptions/calibration/``, which is in the ``engine`` class). An
  edit here keeps every number and every numeric cache key; caches that store
  generated text add this class to their key so their text refreshes.
- ``context``: the state context layer's settings (``assumptions/context/``).
  The layer only describes places and never feeds the estimate (the import-wall
  test, ``tests/test_hashes.py::test_model_never_imports_the_context_layer``,
  walks the imports of the model's packages and fails on any import of it), so its
  files and its code are left out of all three fingerprints and of the cache
  stamp. They get their own fingerprint, :func:`context_hash`.
- ``ask``: the optional Ask assistant's settings, prompt words and questions
  (``assumptions/ask/``). The assistant only reads finished results through the
  app's own addresses and never feeds the estimate (the same import-wall test
  covers ``visionhousing.ask``), so, like the context layer, its files and its
  code (``visionhousing/ask/``) are left out of all three fingerprints and of
  every cache stamp. Its own fingerprint is :func:`ask_hash`, printed by the
  assistant's question-set reports.

A file in no class counts as ``engine`` (the safe side) until it is listed,
and ``tests/test_hashes.py`` fails while any file is unlisted, so a new file
can never go unhashed by accident.
"""

from __future__ import annotations

import fnmatch
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from visionhousing.ledger import Ledger
from visionhousing.ledger.loader import ROOT

__all__ = [
    "ASK",
    "ASK_PACKAGE",
    "ASSUMPTIONS_DIR",
    "ASSUMPTION_FILES",
    "ASSUMPTION_GLOBS",
    "CLASSES",
    "CONTEXT",
    "CONTEXT_PACKAGE",
    "ENGINE",
    "WORDS",
    "Hashes",
    "ask_hash",
    "assumption_class",
    "assumption_files",
    "assumption_hash",
    "classify",
    "code_hash",
    "context_hash",
    "engine_files_hash",
    "files_stamp",
    "unclassified",
]

PACKAGE_DIR = Path(__file__).resolve().parents[1]
"""The ``visionhousing`` package folder."""

ASSUMPTIONS_DIR = ROOT / "assumptions"
"""The repository's assumption folder (read at call time, so tests may point it elsewhere)."""

CONTEXT_PACKAGE = "context"
"""The state context layer's sub-package, left out of the code fingerprint."""

ASK_PACKAGE = "ask"
"""The Ask assistant's sub-package, left out of the code fingerprint."""

LEFT_OUT_PACKAGES = (CONTEXT_PACKAGE, ASK_PACKAGE)
"""Sub-packages that never feed a number, so they are not in the code fingerprint."""

ENGINE = "engine"
WORDS = "words"
CONTEXT = "context"
ASK = "ask"
CLASSES = (ENGINE, WORDS, CONTEXT, ASK)
"""The four classes of assumption file."""

ASSUMPTION_FILES: dict[str, tuple[str, str]] = {
    # ---- engine: read when a run (or a cached comparison of runs) is worked out
    "parameters.yaml": (ENGINE, "the Assumption Ledger"),
    "scenarios.yaml": (ENGINE, "benchmark reforms"),
    "variants.yaml": (ENGINE, "named variants: ledger swaps and engine options"),
    "alternatives.yaml": (ENGINE, "which variants the Alternatives table runs"),
    "transfer.yaml": (ENGINE, "borrowed ranges for states without a measurement"),
    "backtest.yaml": (ENGINE, "baseline rule contest and ranges"),
    "outcome.yaml": (ENGINE, "as-of date and outcome accounting"),
    "preregistration.yaml": (ENGINE, "fingerprints the baseline studies check"),
    "cost_reforms.yaml": (ENGINE, "fee and parking reform settings"),
    "fee_schedules.yaml": (ENGINE, "documented local fee prototypes"),
    "market.yaml": (ENGINE, "market screen"),
    "capacity.yaml": (ENGINE, "capacity screen"),
    "comparisons.yaml": (ENGINE, "comparisons parts"),
    "data_tiers.yaml": (ENGINE, "data-tier ablation"),
    "adu_budget_grid.yaml": (ENGINE, "ADU budget-and-target grid"),
    "law_changes.yaml": (ENGINE, "law-change read-next runs"),
    "affordability.yaml": (ENGINE, "fee affordability settings read by a reform"),
    "typology.yaml": (ENGINE, "county groups read by the market screen"),
    "transit_walk.yaml": (ENGINE, "walkshed and peak-service rules"),
    "transit_feeds.yaml": (ENGINE, "transit schedule status read by transit density"),
    "uncertainty_structure.yaml": (ENGINE, "conservation and correlation settings"),
    "law/hooks.yaml": (ENGINE, "local law hooks and the in-force rule"),
    "law/local_readings.yaml": (ENGINE, "verified local readings used by variants"),
    "law/statutory_rights.yaml": (ENGINE, "state statute terms (floors)"),
    "law/timeline.yaml": (ENGINE, "dated law records"),
    "law/zone_scope.yaml": (ENGINE, "zoning-district ADU variants"),
    "law/zone_weights.yaml": (ENGINE, "zoning-district weights"),
    "law/state_provisions.yaml": (ENGINE, "state provisions read by law-change runs"),
    # ---- words: never read by a run
    "answers.yaml": (WORDS, "question-box text"),
    "law_corrections.yaml": (WORDS, "planner correction form words and choices"),
    "cards.yaml": (WORDS, "decision-card text"),
    "static_site.yaml": (WORDS, "static-site export: which tract sections it keeps"),
    "restatement_causes.yaml": (WORDS, "restatement table: cause words and old switches"),
    "reliability_notes.yaml": (WORDS, "plain-words notes beside a baseline hold-out count"),
    "baseline_card.yaml": (WORDS, "baseline card settings, kept out of runs on purpose"),
    "decision.yaml": (WORDS, "decision view text and thresholds"),
    "grades.yaml": (WORDS, "grade rules, applied to a finished run"),
    "limits.yaml": (WORDS, "limit sentences"),
    "plausibility.yaml": (WORDS, "plausibility study settings and card text"),
    "evidence.yaml": (WORDS, "evidence records for grades and views"),
    "evidence_classes.yaml": (WORDS, "evidence class rules and words, added to finished replies"),
    "intake.yaml": (WORDS, "pack build: intake manifest"),
    "ma_intake.yaml": (WORDS, "pack build: Massachusetts hand-saved files"),
    "hazards.yaml": (WORDS, "pack build and place profiles"),
    "flood_sources.yaml": (WORDS, "pack build: state copies of FEMA's flood map; sources cited"),
    "infrastructure.yaml": (WORDS, "pack build and place profiles"),
    "owners.yaml": (WORDS, "pack build and place profiles"),
    "parcels.yaml": (WORDS, "pack build and place profiles"),
    "pipeline_local.yaml": (WORDS, "pack build and place profiles"),
    "safety_local.yaml": (WORDS, "pack build and place profiles"),
    "plans.yaml": (WORDS, "pack build and place profiles"),
    "zoning.yaml": (WORDS, "pack build and place profiles"),
    "permit_timing.yaml": (WORDS, "pack build: permit timing records"),
    "host_policy.yaml": (WORDS, "downloads: hosts not read and the pause between requests"),
    "law/municipal_rules.yaml": (WORDS, "pack build: the law-tables step"),
    "law/zone_rules.yaml": (WORDS, "pack build: the zone-rules step"),
    "law/parser.yaml": (WORDS, "ordinance reader"),
    "law/priorities.yaml": (WORDS, "reading queue"),
    "law/review_sources.yaml": (WORDS, "reading queue"),
    "validation_california.yaml": (WORDS, "study settings; results land in calibration/"),
    "validation_cards.yaml": (WORDS, "study settings; results land in calibration/"),
    "validation_donor_pool.yaml": (WORDS, "study settings; results land in calibration/"),
    "validation_nested_selection.yaml": (WORDS, "study settings; results land in calibration/"),
    "validation_state_holdouts.yaml": (WORDS, "study settings; results land in calibration/"),
    "validation_takeup.yaml": (WORDS, "study settings; results land in calibration/"),
}
"""Assumption files by path under ``assumptions/``: (class, why)."""

ASSUMPTION_GLOBS: tuple[tuple[str, str, str], ...] = (
    ("calibration/*", ENGINE, "calibration tables (written by the study commands)"),
    ("law/states/*", ENGINE, "state law records"),
    ("evidence/*", WORDS, "retro studies and cross-state records, read by grades and views"),
    ("context/*", CONTEXT, "state context layer settings"),
    ("ask/*", ASK, "Ask assistant settings, prompt words and questions"),
)
"""Folders whose files share one class (``*`` also matches sub-folders)."""


@dataclass(frozen=True)
class Hashes:
    """The three fingerprints of a run.

    Attributes:
        code: Hash of the package's source files.
        data: Hash of the state's data files.
        assumptions: Hash of the ledger (after overrides) and the engine-class files.
    """

    code: str
    data: str
    assumptions: str

    def short(self) -> dict[str, str]:
        """Return the first 12 characters of each hash, for footers and labels."""
        return {
            "code": self.code[:12],
            "data": self.data[:12],
            "assumptions": self.assumptions[:12],
        }

    def as_tuple(self) -> tuple[str, str, str]:
        """Return ``(code, data, assumptions)``."""
        return (self.code, self.data, self.assumptions)


# ------------------------------------------------------------------ code


def _code_files(root: Path, *, only: str | None = None) -> list[Path]:
    """Package ``.py`` files: all but the left-out sub-packages, or only the one named ``only``.

    A module merely named like a left-out package (``profile/context.py``) stays in.
    """
    out = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).parts
        package = rel[0] if len(rel) > 1 and rel[0] in LEFT_OUT_PACKAGES else None
        if package == only:
            out.append(path)
    return out


@lru_cache(maxsize=1)
def _code_hash(folder: str) -> str:
    root = Path(folder)
    digest = hashlib.sha256(b"visionhousing-code-v1")
    for path in _code_files(root):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def code_hash(folder: Path | None = None) -> str:
    """Return the fingerprint of the package's source code (context layer and Ask left out).

    Computed once per process (source files do not change while it runs).

    Args:
        folder: Package folder; defaults to the installed ``visionhousing`` package.

    Returns:
        A 64-character SHA-256 hex digest.
    """
    return _code_hash(str(folder or PACKAGE_DIR))


# ------------------------------------------------------------------ assumption files


def assumption_class(rel: str) -> str | None:
    """The class of one file, by its path under ``assumptions/``; ``None`` when unlisted."""
    entry = ASSUMPTION_FILES.get(rel)
    if entry is not None:
        return entry[0]
    for pattern, cls, _why in ASSUMPTION_GLOBS:
        if fnmatch.fnmatchcase(rel, pattern):
            return cls
    return None


def _root(folder: Path | str | None) -> Path:
    return Path(folder) if folder is not None else ASSUMPTIONS_DIR


def classify(folder: Path | str | None = None) -> dict[str, str | None]:
    """Every ``*.yaml`` file under the assumption folder, by relative path, to its class."""
    root = _root(folder)
    return {
        p.relative_to(root).as_posix(): assumption_class(p.relative_to(root).as_posix())
        for p in sorted(root.rglob("*.yaml"))
        if p.is_file()
    }


def unclassified(folder: Path | str | None = None) -> list[str]:
    """Assumption files in no class (each counts as ``engine`` until it is listed)."""
    return [rel for rel, cls in classify(folder).items() if cls is None]


def assumption_files(
    classes: Iterable[str] = (ENGINE,), folder: Path | str | None = None
) -> list[Path]:
    """The assumption files of the given classes, sorted by relative path.

    An unlisted file counts as ``engine``.
    """
    wanted = set(classes)
    root = _root(folder)
    return [root / rel for rel, cls in classify(root).items() if (cls or ENGINE) in wanted]


@lru_cache(maxsize=16)
def _stamp(folder: str, prefix: str, signature: tuple) -> str:
    root = Path(folder)
    digest = hashlib.sha256(prefix.encode() + b"\0")
    for rel, _size, _mtime in signature:
        digest.update(rel.encode() + b"\0")
        digest.update((root / rel).read_bytes() + b"\0")
    return digest.hexdigest()


def files_stamp(
    classes: Iterable[str] = (ENGINE,),
    folder: Path | str | None = None,
    prefix: str = "visionhousing-assumption-files-v1",
) -> str:
    """Fingerprint of the bytes (and relative paths) of the assumption files of ``classes``.

    The hash is of file contents only: touching a file, or copying the folder,
    leaves it unchanged. Files are re-read only when one's size or change time
    moves (that is only the trigger to look again).
    """
    root = _root(folder)
    sig = tuple(
        (p.relative_to(root).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in assumption_files(classes, root)
    )
    return _stamp(str(root), prefix, sig)


def engine_files_hash(folder: Path | str | None = None) -> str:
    """Fingerprint of every ``engine``-class assumption file (``StateContext.calibration_hash``)."""
    return files_stamp((ENGINE,), folder, prefix="visionhousing-calibration-v2")


def context_hash(folder: Path | str | None = None, package: Path | str | None = None) -> str:
    """The state context layer's own fingerprint: its settings files and its code.

    Never part of a run's fingerprints; context records carry it instead.
    """
    root = Path(package) if package is not None else PACKAGE_DIR
    digest = hashlib.sha256(b"visionhousing-context-v1\0")
    digest.update(files_stamp((CONTEXT,), folder, prefix="context-files").encode() + b"\0")
    for path in _code_files(root, only=CONTEXT_PACKAGE):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def ask_hash(folder: Path | str | None = None, package: Path | str | None = None) -> str:
    """The Ask assistant's own fingerprint: its settings, prompt and question files, and its code.

    Never part of a run's fingerprints or of a cache stamp; the assistant's question-set
    reports carry it, so a score can be tied to the exact prompt and tools it was made with.
    """
    root = Path(package) if package is not None else PACKAGE_DIR
    digest = hashlib.sha256(b"visionhousing-ask-v1\0")
    digest.update(files_stamp((ASK,), folder, prefix="ask-files").encode() + b"\0")
    for path in _code_files(root, only=ASK_PACKAGE):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def assumption_hash(ledger: Ledger, calibration_hash: str) -> str:
    """Return the fingerprint of the assumption set used by a run.

    Args:
        ledger: The ledger after the run's overrides.
        calibration_hash: Fingerprint of the engine-class assumption files
            (:func:`engine_files_hash`).

    Returns:
        A 64-character SHA-256 hex digest.
    """
    text = f"visionhousing-assumptions-v1\n{ledger.hash()}\n{calibration_hash}"
    return hashlib.sha256(text.encode()).hexdigest()
