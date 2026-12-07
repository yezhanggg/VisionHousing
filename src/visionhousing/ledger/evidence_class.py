"""Evidence classes: what each ledger entry and each result rests on, in each state.

Plain-language summary
----------------------
A reader of a result should see, for every input, whether it was measured in
this state, read from a state law, borrowed from elsewhere, set by the
Challenge, left to team judgement, or not measured at all. This module gives
every Assumption Ledger entry exactly one **evidence class** for a state, and
gives each run reply the same labels:

- each ledger row gets ``evidence_class``, ``evidence_words`` (the class's
  public label and one-sentence meaning) and ``evidence_rule`` (the rule that
  fired);
- each run reply gets an ``evidence`` block beside the engine's own fields
  (which stay exactly as the engine gave them): for each reform, its
  ``evidence_mix`` (how many of its assumption ids fall in each class, the
  class of each of its top tornado inputs, and ``result_class``
  "not_measured" when the result's range is not shown); and for each headline
  range (the baseline, each reform's added homes, the package) its
  ``range_kind``: ``back_tested_range`` for the baseline, with the reliability
  words its formula already carries, and ``simulation_range`` for a reform,
  with the words "not checked against past reforms".

The classes, their words and the rules live in ``assumptions/evidence_classes.yaml``.
The rules only read fields that already exist: an entry's ``kind``, the state
calibration files, ``assumptions/transfer.yaml`` and the state-law application
blocks of ``assumptions/law/statutory_rights.yaml``. The first rule that matches
wins. This code holds no state code and no number; it only evaluates the rules.

Nothing here changes a number: the labels are added to replies after the run.

Terms
-----
evidence class
    One of the six ids in the YAML (``local_evidence``, ``official_law``,
    ``transferred``, ``judgement``, ``not_measured``, ``challenge_setting``).
facts
    What the rules test, read once from the assumption files
    (:func:`load_facts`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from visionhousing.ledger.loader import ROOT, Ledger, read_yaml
from visionhousing.ledger.schema import PARAMETER_ID, Parameter

__all__ = [
    "DEFAULT_PATH",
    "Facts",
    "check_rules",
    "classify",
    "classify_with_rule",
    "label_ledger_rows",
    "label_run",
    "load_facts",
    "words",
]

DEFAULT_PATH = ROOT / "assumptions" / "evidence_classes.yaml"
"""The rule file."""

TESTS = (
    "kind",
    "state_calibration",
    "law_block",
    "transfer_measured",
    "transfer_borrowed",
    "sourced_here",
)
"""The tests a ledger rule's ``when`` may name (see the YAML's comment)."""


@dataclass(frozen=True)
class Facts:
    """The rule file and the facts its rules test, read once.

    Attributes:
        classes: Class id to ``{"label", "meaning"}``.
        range_kinds: Range kind id to its tag and words.
        rules: The ledger rules, in priority order.
        result_rules: The result rules, in priority order.
        top_inputs: How many tornado inputs a reform result lists.
        calibrated: State code to ``{parameter id: calibration id}``.
        law_calibrations: Calibration ids that are a reading of state law.
        law_ids: State code to the ledger ids its law application blocks name.
        transfer_measured: Parameter id to the states its borrowed range was measured in.
        sourced_in: Parameter id to the states its source was measured in.
        unwidened: State codes never widened by a transfer rule (the synthetic state).
        non_ledger: Tornado input that is not a ledger entry, to its class.
        rule_id: The rule file's ``id``, printed with every labelled reply.
    """

    classes: Mapping[str, Mapping[str, str]]
    range_kinds: Mapping[str, Mapping[str, str]]
    rules: tuple[Mapping[str, Any], ...]
    result_rules: tuple[Mapping[str, Any], ...]
    top_inputs: int
    calibrated: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    law_calibrations: frozenset[str] = frozenset()
    law_ids: Mapping[str, frozenset[str]] = field(default_factory=dict)
    transfer_measured: Mapping[str, frozenset[str]] = field(default_factory=dict)
    sourced_in: Mapping[str, frozenset[str]] = field(default_factory=dict)
    unwidened: frozenset[str] = frozenset()
    non_ledger: Mapping[str, str] = field(default_factory=dict)
    rule_id: str = ""


def _codes(values: Iterable[Any] | None) -> frozenset[str]:
    return frozenset(str(v).upper() for v in values or ())


def _strings(node: Any) -> Iterable[str]:
    """Every string anywhere inside a parsed YAML node (keys excluded)."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list | tuple):
        for value in node:
            yield from _strings(value)


def _calibrations(folder: Path, globs: Iterable[str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    files: set[Path] = set()
    for pattern in globs:
        files.update(folder.glob(str(pattern)))
    for path in sorted(files):
        doc = read_yaml(path) or {}
        state, pid = doc.get("state"), doc.get("parameter")
        if state and pid:
            out.setdefault(str(state).upper(), {})[str(pid)] = str(doc.get("id") or path.stem)
    return out


def _law_ids(path: Path, suffix: str, shared: frozenset[str]) -> dict[str, frozenset[str]]:
    doc = read_yaml(path) if path.is_file() else {}
    out: dict[str, set[str]] = {}
    for name, block in (doc or {}).items():
        if not (str(name).endswith(suffix) and isinstance(block, Mapping)):
            continue
        ids = {s for s in _strings(block) if PARAMETER_ID.match(s) and s not in shared}
        for code in _codes(block.get("states")):
            out.setdefault(code, set()).update(ids)
    return {code: frozenset(ids) for code, ids in out.items()}


def load_facts(path: Path | str | None = None) -> Facts:
    """Read the rule file and every fact its rules test.

    Ids named in a law block are kept as written; :func:`classify` only asks
    whether an entry's own id is among them, so a statute term that is not a
    ledger id never matters.

    Args:
        path: The rule file (default ``assumptions/evidence_classes.yaml``).

    Returns:
        The facts.
    """
    return _load_facts(str(Path(path) if path is not None else DEFAULT_PATH))


@cache
def _load_facts(path: str) -> Facts:
    from visionhousing.engine.context import TESTLAND

    doc = read_yaml(Path(path)) or {}
    folder = Path(path).parent
    facts = doc.get("facts") or {}
    calibrated = _calibrations(folder, facts.get("calibration_globs") or ())
    transfer = read_yaml(folder / str(facts["transfer_file"])) or {}
    measured = {
        str(rule["parameter"]): _codes(rule.get("measured_in"))
        for rule in transfer.get("rules") or ()
    }
    law = _law_ids(
        folder / str(facts["law_file"]),
        str(facts["law_block_suffix"]),
        frozenset(str(s) for s in facts.get("law_block_not_law_ids") or ()),
    )
    sourced = {
        str(pid): _codes(codes) for pid, codes in (facts.get("sourced_measured_in") or {}).items()
    }
    return Facts(
        classes={k: dict(v) for k, v in (doc.get("classes") or {}).items()},
        range_kinds={k: dict(v) for k, v in (doc.get("range_kinds") or {}).items()},
        rules=tuple(doc.get("rules") or ()),
        result_rules=tuple(doc.get("result_rules") or ()),
        top_inputs=int((doc.get("export") or {})["top_inputs"]),
        calibrated=calibrated,
        law_calibrations=frozenset(str(s) for s in facts.get("calibrations_read_from_law") or ()),
        law_ids=law,
        transfer_measured=measured,
        sourced_in=sourced,
        unwidened=frozenset({TESTLAND}),
        rule_id=str(doc.get("id") or ""),
        non_ledger={
            str(k): str(v["class"]) for k, v in (doc.get("non_ledger_inputs") or {}).items()
        },
    )


def _test(name: str, want: Any, pid: str, entry: Parameter, code: str | None, f: Facts) -> bool:
    if name == "kind":
        return entry.kind in set(want)
    if code is None:
        return False
    if name == "state_calibration":
        hit = pid in f.calibrated.get(code, {})
    elif name == "law_block":
        hit = pid in f.law_ids.get(code, frozenset())
    elif name == "transfer_measured":
        hit = code in f.transfer_measured.get(pid, frozenset())
    elif name == "transfer_borrowed":
        hit = (
            pid in f.transfer_measured
            and code not in f.transfer_measured[pid]
            and code not in f.unwidened
        )
    elif name == "sourced_here":
        hit = code in f.sourced_in.get(pid, frozenset())
    else:
        raise ValueError(f"evidence rule test '{name}' is unknown; allowed: {list(TESTS)}")
    return hit == bool(want)


def classify_with_rule(
    pid: str, entry: Parameter, state: str | None, context_facts: Facts | None = None
) -> tuple[str, str]:
    """The evidence class of one ledger entry in one state, and the rule that gave it.

    Args:
        pid: The ledger id.
        entry: The ledger entry (the state's own ledger, after its calibration).
        state: State code, or ``None`` for the national ledger (no state rules apply).
        context_facts: The facts (default: :func:`load_facts`).

    Returns:
        ``(class id, rule id)``.

    Raises:
        ValueError: No rule matches (a gap in the rule file, never filled by a guess).
    """
    f = context_facts or load_facts()
    code = str(state).upper() if state else None
    for rule in f.rules:
        if all(_test(n, w, pid, entry, code, f) for n, w in (rule.get("when") or {}).items()):
            cls = str(rule["class"])
            if rule.get("law_class") and code is not None:
                calibration = f.calibrated.get(code, {}).get(pid)
                if calibration in f.law_calibrations:
                    cls = str(rule["law_class"])
            return cls, str(rule["id"])
    raise ValueError(f"no evidence rule matches ledger entry '{pid}' (kind {entry.kind})")


def classify(
    pid: str, entry: Parameter, state: str | None, context_facts: Facts | None = None
) -> str:
    """The evidence class of one ledger entry in one state (see :func:`classify_with_rule`)."""
    cls, _rule = classify_with_rule(pid, entry, state, context_facts)
    return cls


def words(cls: str, context_facts: Facts | None = None) -> dict[str, str]:
    """A class's public label and one-sentence meaning."""
    f = context_facts or load_facts()
    item = f.classes[cls]
    return {
        "label": " ".join(str(item["label"]).split()),
        "meaning": " ".join(str(item["meaning"]).split()),
    }


def label_ledger_rows(
    rows: Iterable[dict[str, Any]],
    ledger: Ledger,
    state: str | None,
    context_facts: Facts | None = None,
) -> list[dict[str, Any]]:
    """Ledger rows with ``evidence_class``, ``evidence_words`` and ``evidence_rule`` added."""
    f = context_facts or load_facts()
    out = []
    for row in rows:
        cls, rule = classify_with_rule(row["id"], ledger[row["id"]], state, f)
        out.append(
            {**row, "evidence_class": cls, "evidence_words": words(cls, f), "evidence_rule": rule}
        )
    return out


def _result_class(shown: Mapping[str, Any], f: Facts) -> str | None:
    for rule in f.result_rules:
        if all(shown.get(name) == want for name, want in (rule.get("when") or {}).items()):
            return str(rule["class"])
    return None


def _range(kind: str, f: Facts, words_text: str | None = None) -> dict[str, str]:
    item = f.range_kinds[kind]
    text = words_text or " ".join(str(item["words"]).split())
    return {"range_kind": kind, "range_tag": str(item["tag"]), "range_words": text}


def _mix(
    reform: str,
    rr: Mapping[str, Any],
    reply: Mapping[str, Any],
    ledger: Ledger,
    state: str | None,
    f: Facts,
) -> dict[str, Any]:
    ledger_classes = [str(r["class"]) for r in f.rules] + [
        str(r["law_class"]) for r in f.rules if r.get("law_class")
    ]
    found: list[str] = []
    unlisted = []
    for pid in rr.get("assumption_ids") or ():
        if pid in ledger:
            found.append(classify(pid, ledger[pid], state, f))
        else:
            unlisted.append(pid)
    counts = {c: found.count(c) for c in dict.fromkeys(ledger_classes)}
    drivers = ((reply.get("explanation") or {}).get("drivers") or {}).get(reform) or {}
    items = list(drivers.get("items") or ())  # already in rank order
    top = []
    for item in items[: f.top_inputs]:
        pid = str(item.get("parameter"))
        cls = classify(pid, ledger[pid], state, f) if pid in ledger else f.non_ledger.get(pid)
        top.append({"parameter": pid, "evidence_class": cls})
    view = (reply.get("status_views") or {}).get(reform) or {}
    shown = {"shown": bool(rr.get("shown", True)) and bool(view.get("shown", True))}
    out: dict[str, Any] = {
        "counts": counts,
        "top_inputs": top,
        "result_class": _result_class(shown, f),
    }
    if unlisted:
        out["unlisted_ids"] = unlisted
    return out


def label_run(
    reply: dict[str, Any], ledger: Ledger, context_facts: Facts | None = None
) -> dict[str, Any]:
    """Add the run's evidence labels and range kinds under ``reply["evidence"]``.

    The engine's own fields are left exactly as they are (the reply minus its
    added blocks still equals the engine's result), so the labels sit beside
    them, keyed the same way:

    - ``evidence.baseline``: the baseline's range kind (``back_tested_range``)
      with the reliability words its formula carries;
    - ``evidence.reforms.<key>``: ``evidence_mix`` (``counts``, ``top_inputs``,
      ``result_class``, ``unlisted_ids`` when needed) and the range kind of the
      reform's added homes (``simulation_range``);
    - ``evidence.package``: the range kind of the package's combined total,
      when the run holds a package.

    Args:
        reply: The run reply (``Result.to_dict()`` plus explanation and status views).
        ledger: The state's ledger (after its calibration), for each entry's kind.
        context_facts: The facts (default: :func:`load_facts`).

    Returns:
        The same reply, with ``evidence`` added.
    """
    from visionhousing.baseline.reliability import range_tag

    f = context_facts or load_facts()
    state = reply.get("state")
    out: dict[str, Any] = {"rules": f.rule_id, "baseline": None, "reforms": {}, "package": None}
    base = reply.get("baseline")
    if isinstance(base, dict):
        tag = range_tag(str(base.get("formula") or ""))
        no_count = " ".join(str(f.range_kinds["back_tested_range"]["no_count_words"]).split())
        out["baseline"] = _range("back_tested_range", f, tag or no_count)
    for key, rr in (reply.get("reform_results") or {}).items():
        if isinstance(rr, dict):
            out["reforms"][key] = {
                "evidence_mix": _mix(key, rr, reply, ledger, state, f),
                **_range("simulation_range", f),
            }
    if isinstance((reply.get("package") or {}).get("combined"), dict):
        out["package"] = _range("simulation_range", f)
    reply["evidence"] = out
    return reply


def check_rules(context_facts: Facts | None = None) -> list[str]:
    """Problems in the rule file: a rule naming a class with no words, or an unknown test.

    Returns:
        One line per problem; empty when the file is sound.
    """
    f = context_facts or load_facts()
    problems = []
    named = {str(r["class"]) for r in (*f.rules, *f.result_rules)}
    named |= {str(r["law_class"]) for r in f.rules if r.get("law_class")}
    problems += [f"class '{c}' has no label and meaning" for c in sorted(named - set(f.classes))]
    for rule in f.rules:
        problems += [
            f"rule '{rule.get('id')}' names an unknown test '{t}'"
            for t in (rule.get("when") or {})
            if t not in TESTS
        ]
    for cls, item in f.classes.items():
        if not str(item.get("label") or "").strip() or not str(item.get("meaning") or "").strip():
            problems.append(f"class '{cls}' needs both a label and a meaning")
    return problems
