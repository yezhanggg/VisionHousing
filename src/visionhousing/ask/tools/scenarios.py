"""Ask tools for analysts: run one scenario of your own, and compare scenarios side by side.

Plain-language summary
----------------------
``run_scenario``
    Runs ``POST /run`` for a scenario the analyst names: reforms (or ``package`` or
    ``baseline``), changed assumptions (ledger ids, each set to its low ``l``, central ``c`` or
    high ``h`` value, or a number) and the housing cycle (``low``, ``central``, ``high``). The
    engine checks every changed assumption against its own bounds and refuses a bad one. The
    facts are the result screen's records, as ``get_reform_result`` copies them.
``compare_scenarios``
    ``POST /compare`` with two to four named scenarios, each with its own reforms, changed
    assumptions and cycle, on the same state, seed and draws. Each column gives the homes the
    scenario adds (the package's combined range, or the one reform's) and the baseline it runs
    on. The tool never subtracts one range from another; it says so in a note.

The model proposes a scenario; the engine computes it. These functions only copy and label
the engine's records, as every other tool does.
"""

from __future__ import annotations

import re
from typing import Any

from visionhousing.ask.tools import _common as c
from visionhousing.ask.tools.envelope import envelope, not_found
from visionhousing.ask.tools.registry import ToolContext
from visionhousing.ask.tools.results import _known_reforms, _reform_facts

__all__ = ["EXECUTORS", "compare_scenarios", "run_scenario"]

PRESETS = ("low", "central", "high")
_KEY = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+){0,3}")
_VALUE = re.compile(r"[lch]|-?\d{1,9}(?:\.\d{1,6})?")
MAX_OVERRIDES = 12
MAX_SCENARIOS = 4


def _reforms(arg: Any, known: dict[str, str]) -> list[str] | None:
    """The reform list of an input: a list of ids, ``package``, ``baseline`` or one id."""
    raw = arg if isinstance(arg, list) else str(arg or "").split(",")
    keys = [c.clean_key(r) for r in raw if c.clean_key(r)]
    if keys in (["package"],):
        return list(c.BENCHMARKS)
    if keys in ([], ["baseline"], ["no_reform"], ["none"]):
        return []
    keys = list(dict.fromkeys(keys))
    return keys if all(k in known for k in keys) and len(keys) <= 8 else None


def _overrides(arg: Any) -> dict[str, str] | None:
    """Changed assumptions as ``{ledger id: l|c|h|number}``; ``None`` when one is malformed."""
    if arg in (None, "", {}):
        return {}
    if not isinstance(arg, dict) or len(arg) > MAX_OVERRIDES:
        return None
    out: dict[str, str] = {}
    for k, v in arg.items():
        if isinstance(v, bool) or not isinstance(v, (str, int, float)):
            return None
        text = str(v).strip()
        if not (isinstance(k, str) and _KEY.fullmatch(k) and _VALUE.fullmatch(text)):
            return None
        out[k] = text
    return out


def _preset(arg: Any) -> str | None:
    text = str(arg or "central").strip().lower()
    return text if text in PRESETS else None


def _scenario(
    tc: ToolContext, state: str, item: dict[str, Any], known: dict[str, str]
) -> tuple[dict[str, Any] | None, str | None]:
    """One checked scenario, or the plain reason it was refused."""
    reforms = _reforms(item.get("reforms"), known)
    if reforms is None:
        return None, c.word("scenario_reforms", keys=", ".join(sorted(known)))
    overrides = _overrides(item.get("overrides"))
    if overrides is None:
        return None, c.word("scenario_overrides", most=MAX_OVERRIDES)
    preset = _preset(item.get("preset"))
    if preset is None:
        return None, c.word("scenario_preset")
    return {"state": state, "reforms": reforms, "overrides": overrides, "preset": preset}, None


def run_scenario(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """One scenario of the analyst's own, run by the engine (``POST /run``)."""
    state = args["state"]
    known, failed = _known_reforms(tc)
    if failed is not None:
        return failed
    sc, why = _scenario(tc, state, args, known)
    if sc is None:
        return not_found(notes=[why])
    run, failed = c.fetch(tc, "/run", c.run_body(sc))
    if failed is not None:
        return failed
    expl = c.obj(run.get("explanation"))
    period = c.text(expl.get("span")) or c.period()
    keys = sc["reforms"]
    facts = _reform_facts(run, keys, period) if keys else []
    if not keys:
        base = c.fact_from_record(
            c.obj(c.obj(expl.get("numbers")).get("baseline")), record_id="baseline", period=period
        )
        facts = [base] if base else []
    head = c.text(c.obj(expl.get("headline")).get("sentence"))
    if head:
        facts.insert(
            0,
            c.text_fact(c.word("headline_label"), head, record_id="explanation.headline.sentence"),
        )
    notes = [c.word("scenario_engine"), *c.scenario_notes(sc)]
    return envelope(
        "ok",
        facts=facts,
        run=c.run_info(run, c.scenario_key(sc)),
        sources=c.run_sources(run, c.fact_source_ids(facts)),
        notes=notes,
        how_to_answer=[c.word("range_rule")],
    )


def _column_facts(col: dict[str, Any], label: str, period: str) -> list[dict]:
    """One comparison column: the homes it adds (package or the one reform) and its baseline."""
    facts: list[dict | None] = []
    reforms = [r for r in c.lst(col.get("reforms")) if isinstance(r, str)]
    pkg = c.obj(col.get("package"))
    if pkg and len(reforms) > 1:
        facts.append(
            c.slim(
                c.fact_from_record(
                    c.obj(pkg.get("combined")),
                    record_id=f"compare.{label}.package.combined",
                    label=c.word("scenario_adds", label=label),
                    period=period,
                ),
                source_ids=True,
            )
        )
    elif len(reforms) == 1:
        rr = c.obj(c.obj(col.get("reform_results")).get(reforms[0]))
        facts.append(
            c.slim(
                c.fact_from_record(
                    c.obj(rr.get("added")),
                    record_id=f"compare.{label}.{reforms[0]}.added",
                    label=c.word("scenario_adds", label=label),
                    period=period,
                ),
                source_ids=True,
            )
        )
    facts.append(
        c.slim(
            c.fact_from_record(
                c.obj(col.get("baseline")),
                record_id=f"compare.{label}.baseline",
                label=c.word("scenario_baseline", label=label),
                period=period,
            )
        )
    )
    return [f for f in facts if f]


def compare_scenarios(args: dict[str, Any], tc: ToolContext) -> dict[str, Any]:
    """Two to four named scenarios side by side (``POST /compare`` with ``scenarios``)."""
    state = args["state"]
    known, failed = _known_reforms(tc)
    if failed is not None:
        return failed
    items = args.get("scenarios")
    if not isinstance(items, list) or not 2 <= len(items) <= MAX_SCENARIOS:
        return not_found(notes=[c.word("scenario_count", most=MAX_SCENARIOS)])
    scenarios, labels = [], []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            return not_found(notes=[c.word("scenario_count", most=MAX_SCENARIOS)])
        sc, why = _scenario(tc, state, item, known)
        if sc is None:
            return not_found(notes=[why])
        label = re.sub(r"[^A-Za-z0-9 _-]", "", str(item.get("label") or ""))[:40].strip()
        label = label or c.word("scenario_default_label", n=i + 1)
        if label in labels:
            label = f"{label} {i + 1}"
        labels.append(label)
        scenarios.append(
            {
                "label": label,
                "reforms": sc["reforms"],
                "overrides": c.run_body(sc)["overrides"],
                "preset": sc["preset"],
            }
        )
    body, failed = c.fetch(tc, "/compare", {"state": state, "seed": 0, "scenarios": scenarios})
    if failed is not None:
        return failed
    period = c.period()
    facts: list[dict] = []
    for label, col in zip(labels, c.lst(body.get("columns")), strict=False):
        facts += _column_facts(c.obj(col), label, period)
    first = c.obj(c.lst(body.get("columns"))[0]) if c.lst(body.get("columns")) else {}
    run = c.run_info(
        {**first, "state": body.get("state"), "seed": body.get("seed"), "draws": body.get("draws")},
        "+".join(labels),
    )
    return envelope(
        "ok",
        facts=facts,
        run=run,
        sources=c.registry_sources(tc, c.fact_source_ids(facts)),
        notes=[c.word("scenario_engine"), c.word("scenario_no_subtract")],
        how_to_answer=[c.word("range_rule")],
    )


EXECUTORS = {
    "run_scenario": c.tool(run_scenario),
    "compare_scenarios": c.tool(compare_scenarios),
}
