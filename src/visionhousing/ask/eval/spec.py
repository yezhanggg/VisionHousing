r"""The question set's format: read, check and expand the question files.

Plain-language summary
----------------------
A *question spec* says what to ask the assistant and how to tell a right answer from a wrong
one, without writing any expected number by hand. The files live in
``assumptions/ask/questions/`` (one per category) and look like this::

    category: reform_results
    specs:
      - id: rr_headline
        for_each: {state: live, reform: [adu, fees]}
        context: {state: "{state}", reforms: ["{reform}"]}
        question: "How many more homes does {reform_name} add in {state_name}?"
        tools_required: [get_reform_result]            # each item: a tool, or a list = any of
        calls:                                          # the calls whose results hold the truth
          - {tool: get_reform_result, input: {state: "{state}", reform: "{reform}"}}
        facts:                                          # what the answer must hold
          - {kind: range, path: "calls[0].facts[0]"}
          - {kind: behaviour, name: likely_range}
        forbidden: ['\\bexactly\\b']                    # extra patterns no answer may hold
        rubric: "Gives the likely range with its middle, unit and period."
        testland: full                                  # or calls_only (see below)

Fact kinds: ``number`` (the fact's shown text, or its value within the tolerance), ``range``
(P10, P50 and P90 all present, or the shown text), ``enum`` (the resolved value picks a list
of accepted words and rejected words), ``source`` (an id, title or link that must be
cited), ``text`` (exact words, e.g. a result's ``say_exactly``), ``gist`` (at least
``min_words``, default 3, of the longer words of a result's sentence: for limits, drivers
and notes the assistant may put in its own words) and ``behaviour`` (a named behaviour from
``assumptions/ask/eval.yaml``, e.g. "corrects the premise"). ``match: first`` on a number
asks only for the first number of a sentence (for example a share, not its standard error).

A *path* points into the truth calls' results: ``calls[0].facts[0]``,
``calls[1].facts[record_id~headline].shown``, ``calls[0].sources[0]``, ``calls[0].run.run_id``,
``calls[0].say_exactly``. A selector in brackets is a position, ``key=value`` (equal) or
``key~words`` (contains).

``for_each`` expands one spec into instances: ``state: live`` means the live states listed
in ``eval.yaml``; a list names states; other keys (``reform``, ``bill``) take lists.
Placeholders ``{state}``, ``{state_name}``, ``{reform}``, ``{reform_name}``, ``{place}``,
``{place2}`` and any ``for_each`` key are filled in every string. In a dry run on Testland
the state is replaced by Testland; a spec marked ``testland: calls_only`` (a question that
only makes sense for a real state, such as North Carolina's 2026 laws) then checks its tool
calls, citations, numbers and forbidden words, but not its facts.

:func:`check_spec` lists what is wrong with one raw spec (an empty list means valid);
:func:`load_specs` reads every file, checks every spec and stops on the first bad file with
all its problems; :func:`expand` makes the instances.
"""

from __future__ import annotations

import copy
import itertools
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from visionhousing.ask.settings import ASK_DIR

__all__ = [
    "BEHAVIOUR_FREE",
    "FACT_KINDS",
    "PLAN_TOOLS",
    "EvalWords",
    "Instance",
    "SpecError",
    "check_spec",
    "expand",
    "load_eval_words",
    "load_specs",
    "parse_path",
]

QUESTIONS_DIR = ASK_DIR / "questions"
"""Where the question files live."""

FACT_KINDS = ("number", "range", "enum", "source", "text", "gist", "behaviour")
"""The kinds of fact a spec may require."""

BEHAVIOUR_FREE = ("behaviour",)
"""Fact kinds that need no path."""

PLAN_TOOLS = (
    "list_states_and_reforms", "get_reform_result", "get_baseline", "compare_reforms",
    "get_drivers", "get_alternatives", "get_lever_card", "get_adu_budget", "get_limits",
    "get_confidence", "get_law_status", "get_state_evidence", "get_place_profile",
    "get_place_context", "get_county_model", "get_takeup_fit", "get_assumption",
    "get_data_sources", "search_docs", "ping_context",
)  # fmt: skip
"""The tool names the question set may use (the assistant's planned tool list)."""

SPEC_KEYS = frozenset({
    "id", "category", "for_each", "context", "question", "history", "tools_required",
    "calls", "facts", "forbidden", "rubric", "testland", "order", "notes",
})  # fmt: skip
FACT_KEYS = frozenset(
    {"kind", "path", "name", "words", "accept", "reject", "match", "min_words", "note"}
)
NUMBER_IN_TEXT = re.compile(r"(?<![A-Za-z0-9_{])\d[\d,.]*(?![A-Za-z_])")
"""A number standing on its own (not part of an id such as ``pa_hb2186``): typed by hand."""
ID = re.compile(r"[a-z][a-z0-9_]{1,60}")
_STEP = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[([^\]]*)\]")
PLACEHOLDER = re.compile(r"\{([a-z_0-9]+)\}")


class SpecError(ValueError):
    """A question file or spec is malformed."""


# --------------------------------------------------------------------------- words


@dataclass(frozen=True)
class EvalWords:
    """The scoring words and names from ``assumptions/ask/eval.yaml``."""

    number_tolerance: float
    ground_tolerance: float
    categories: tuple[str, ...]
    live_states: tuple[str, ...]
    dry_state: str
    state_names: dict[str, str]
    reform_names: dict[str, str]
    places: dict[str, list[str]]
    forbidden: tuple[tuple[str, str], ...]
    behaviours: dict[str, dict[str, Any]]
    cite_patterns: tuple[str, ...]
    not_ids: tuple[str, ...]
    rules: dict[str, Any] = field(default_factory=dict)
    """The meaning checks (``eval.yaml`` ``rules``): subjects, range-sentence words, status
    words, winner and law-date claims, named sources, spelled-out numbers, negation."""
    folder: Path = field(default=ASK_DIR)


def load_eval_words(folder: Path | str | None = None) -> EvalWords:
    """Read ``eval.yaml`` from ``folder`` (default ``assumptions/ask``)."""
    root = Path(folder) if folder is not None else ASK_DIR
    data = yaml.safe_load((root / "eval.yaml").read_text(encoding="utf-8")) or {}
    try:
        names = data["names"]
        out = EvalWords(
            number_tolerance=float(data["tolerance"]["number"]),
            ground_tolerance=float(data["tolerance"]["ground"]),
            categories=tuple(data["categories"]),
            live_states=tuple(str(s).upper() for s in data["live_states"]),
            dry_state=str(data["dry_state"]).upper(),
            state_names={str(k): str(v) for k, v in names["states"].items()},
            reform_names={str(k): str(v) for k, v in names["reforms"].items()},
            places={str(k): [str(x) for x in v] for k, v in names["places"].items()},
            forbidden=tuple((str(f["name"]), str(f["pattern"])) for f in data["forbidden"]),
            behaviours={str(k): dict(v) for k, v in data["behaviours"].items()},
            cite_patterns=tuple(str(p) for p in data["cite_patterns"]),
            not_ids=tuple(str(x) for x in data.get("not_ids") or ()),
            rules=dict(data["rules"]),
            folder=root,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise SpecError(f"eval.yaml is missing or has a malformed value ({exc})") from None
    for name, b in out.behaviours.items():
        pats = b.get("patterns") or []
        say = str(b.get("say") or "")
        if not pats or not any(re.search(p, say, re.I) for p in pats):
            raise SpecError(f"eval.yaml behaviour {name}: its 'say' words match no pattern")
        if any(re.search(p, say, re.I) for p in b.get("reject") or []):
            raise SpecError(f"eval.yaml behaviour {name}: its 'say' words match a reject pattern")
    for key in (
        "negation",
        "negation_window",
        "subjects",
        "range_sentence",
        "status_reject",
        "winner",
        "law_date",
        "named_sources",
        "spelled_numbers",
    ):
        if key not in out.rules:
            raise SpecError(f"eval.yaml rules: missing {key}")
    return out


# --------------------------------------------------------------------------- paths


def parse_path(path: str) -> list[tuple[str, Any]]:
    """``calls[0].facts[label~status].value`` -> ``[('index', 0), ('key', 'facts'), ...]``.

    Steps: ``('key', name)``, ``('index', n)``, ``('match', key, op, words)`` with op ``=``
    or ``~``. The path must start with ``calls[n]``.
    """
    if not isinstance(path, str) or not path.startswith("calls["):
        raise SpecError(f"a path must start with calls[n]: {path!r}")
    rest = path[len("calls") :]
    steps: list[tuple[str, Any]] = []
    pos = 0
    for m in _STEP.finditer(rest):
        if m.start() != pos:
            raise SpecError(f"cannot read path {path!r} at {rest[pos:]!r}")
        pos = m.end()
        if m.group(1) is not None:
            steps.append(("key", m.group(1)))
            continue
        sel = m.group(2).strip()
        if sel.isdigit():
            steps.append(("index", int(sel)))
            continue
        sm = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\s*([=~])\s*(.+)", sel)
        if not sm:
            raise SpecError(f"bad selector [{sel}] in path {path!r}")
        steps.append(("match", (sm.group(1), sm.group(2), sm.group(3).strip())))
    if pos != len(rest) or not steps or steps[0][0] != "index":
        raise SpecError(f"cannot read path {path!r}")
    return steps


# --------------------------------------------------------------------------- one spec


def _strings(node: Any) -> Iterable[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for k, v in node.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from _strings(v)


def _numbers(node: Any) -> Iterable[Any]:
    if isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        yield node
    elif isinstance(node, Mapping):
        for v in node.values():
            yield from _numbers(v)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from _numbers(v)


def _hand_numbers(spec: Mapping[str, Any]) -> list[str]:
    """Numbers typed by hand where an expected value could hide (facts, calls' inputs)."""
    found: list[str] = []
    for part in ("facts", "calls", "context"):
        node = spec.get(part)
        for n in _numbers(node):
            found.append(f"{part}: {n}")
        for s in _strings(node):
            # path positions such as calls[0] or facts[2] are not values
            if NUMBER_IN_TEXT.search(re.sub(r"\[[^\]]*\]", "", s)):
                found.append(f"{part}: {s!r}")
    return found


def check_spec(
    raw: Any,
    *,
    words: EvalWords,
    tools: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[str]:
    """What is wrong with one raw spec (an empty list means it is valid).

    Args:
        raw: The spec as read from YAML.
        words: The scoring words (categories, behaviours).
        tools: Tool name -> its input schema, when known; inputs are then checked against
            the schema's properties. Without it, tool names are checked against
            :data:`PLAN_TOOLS`.
    """
    if not isinstance(raw, Mapping):
        return ["a spec must be a mapping"]
    sid = str(raw.get("id") or "?")
    bad: list[str] = []

    def no(msg: str) -> None:
        bad.append(f"{sid}: {msg}")

    unknown = set(raw) - SPEC_KEYS
    if unknown:
        no(f"unknown keys {sorted(unknown)}")
    if not ID.fullmatch(str(raw.get("id") or "")):
        no("id must be lower-case letters, digits and _ (2-61 characters)")
    if raw.get("category") not in words.categories:
        no(f"category {raw.get('category')!r} is not in eval.yaml")
    q = raw.get("question")
    if not isinstance(q, str) or not q.strip():
        no("question must be text")
    if not isinstance(raw.get("rubric"), str) or not raw["rubric"].strip():
        no("rubric must be text")
    if raw.get("testland", "full") not in ("full", "calls_only"):
        no("testland must be full or calls_only")
    names = set(tools) if tools is not None else set(PLAN_TOOLS)
    calls = raw.get("calls")
    if not isinstance(calls, list):
        no("calls must be a list (it may be empty)")
        calls = []
    for i, c in enumerate(calls):
        if not isinstance(c, Mapping) or not isinstance(c.get("tool"), str):
            no(f"calls[{i}] needs a tool")
            continue
        if c["tool"] not in names:
            no(f"calls[{i}]: unknown tool {c['tool']}")
            continue
        inp = c.get("input") or {}
        if not isinstance(inp, Mapping):
            no(f"calls[{i}].input must be a mapping")
        elif tools is not None:
            props = set(((tools[c["tool"]] or {}).get("properties")) or {})
            extra = set(inp) - props
            if extra:
                no(f"calls[{i}]: {c['tool']} has no input {sorted(extra)}")
    req = raw.get("tools_required")
    if not isinstance(req, list):
        no("tools_required must be a list (empty when no tool is needed)")
        req = []
    for item in req:
        group = item if isinstance(item, list) else [item]
        for t in group:
            if t not in names:
                no(f"tools_required: unknown tool {t}")
    facts = raw.get("facts")
    if not isinstance(facts, list) or not facts:
        no("facts must list at least one fact")
        facts = []
    for i, f in enumerate(facts):
        if not isinstance(f, Mapping):
            no(f"facts[{i}] must be a mapping")
            continue
        if set(f) - FACT_KEYS:
            no(f"facts[{i}]: unknown keys {sorted(set(f) - FACT_KEYS)}")
        kind = f.get("kind")
        if kind not in FACT_KINDS:
            no(f"facts[{i}]: kind must be one of {', '.join(FACT_KINDS)}")
            continue
        if kind == "behaviour":
            if f.get("name") not in words.behaviours:
                no(f"facts[{i}]: behaviour {f.get('name')!r} is not in eval.yaml")
            continue
        if kind == "enum" and not (f.get("words") or f.get("accept")):
            no(f"facts[{i}]: an enum needs words (value -> accept/reject) or accept")
        if "path" not in f:
            if kind == "enum" and f.get("accept"):
                continue
            no(f"facts[{i}]: a {kind} fact needs a path into the calls' results")
            continue
        try:
            steps = parse_path(str(f["path"]))
        except SpecError as exc:
            no(f"facts[{i}]: {exc}")
            continue
        if steps[0][1] >= len(calls):
            no(f"facts[{i}]: path names calls[{steps[0][1]}] but there are {len(calls)} calls")
    for p in raw.get("forbidden") or []:
        try:
            re.compile(str(p))
        except re.error:
            no(f"forbidden pattern does not compile: {p!r}")
    for pair in raw.get("order") or []:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(isinstance(x, int) and 0 <= x < len(facts) for x in pair)
        ):
            no("order must list pairs of fact positions [earlier, later]")
    fe = raw.get("for_each") or {}
    if not isinstance(fe, Mapping):
        no("for_each must be a mapping")
        fe = {}
    for key, vals in fe.items():
        if key == "state" and vals == "live":
            continue
        if not isinstance(vals, list) or not vals:
            no(f"for_each.{key} must be a non-empty list (or 'live' for state)")
    known = {"state", "state_name", "reform_name", "place", "place2", *fe}
    for s in _strings({k: raw.get(k) for k in ("question", "context", "calls", "history")}):
        for ph in PLACEHOLDER.findall(s):
            if ph not in known:
                no(f"placeholder {{{ph}}} is not filled by for_each")
    for hit in _hand_numbers(raw):
        no(f"a number is typed by hand ({hit}); point at a tool result instead")
    hist = raw.get("history") or []
    if not isinstance(hist, list) or not all(
        isinstance(h, Mapping) and h.get("role") in ("user", "assistant") and h.get("text")
        for h in hist
    ):
        no("history must be a list of {role, text}")
    return bad


# --------------------------------------------------------------------------- loading


def load_specs(
    folder: Path | str | None = None,
    *,
    words: EvalWords | None = None,
    tools: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Every spec of every question file, checked; raises :class:`SpecError` with all problems."""
    root = Path(folder) if folder is not None else QUESTIONS_DIR
    words = words or load_eval_words()
    specs: list[dict[str, Any]] = []
    problems: list[str] = []
    for path in sorted(root.glob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            problems.append(f"{path.name}: not valid YAML ({exc})")
            continue
        cat = data.get("category")
        for raw in data.get("specs") or []:
            spec = dict(raw)
            spec.setdefault("category", cat)
            problems += [f"{path.name}: {p}" for p in check_spec(spec, words=words, tools=tools)]
            specs.append(spec)
    seen: set[str] = set()
    for s in specs:
        if s.get("id") in seen:
            problems.append(f"spec id {s.get('id')} is used twice")
        seen.add(str(s.get("id")))
    if problems:
        raise SpecError("question specs are malformed:\n  " + "\n  ".join(problems))
    return specs


# --------------------------------------------------------------------------- expansion


@dataclass
class Instance:
    """One question as it will be asked: placeholders filled, state chosen."""

    instance_id: str
    spec_id: str
    category: str
    state: str
    question: str
    context: dict[str, Any]
    history: list[dict[str, str]]
    calls: list[dict[str, Any]]
    tools_required: list[Any]
    facts: list[dict[str, Any]]
    forbidden: list[str]
    order: list[list[int]]
    rubric: str
    facts_checked: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Plain JSON-ready data (saved in each transcript)."""
        return copy.deepcopy(self.__dict__)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Instance:
        """Back from :meth:`to_dict`."""
        return cls(**copy.deepcopy(dict(data)))


def _fill(node: Any, values: Mapping[str, str]) -> Any:
    if isinstance(node, str):
        return PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), node)
    if isinstance(node, Mapping):
        return {k: _fill(v, values) for k, v in node.items()}
    if isinstance(node, list):
        return [_fill(v, values) for v in node]
    return node


def expand(
    specs: Sequence[Mapping[str, Any]],
    *,
    words: EvalWords,
    states: Sequence[str] | None = None,
    dry: bool = False,
) -> list[Instance]:
    """Instances of every spec.

    Args:
        specs: Checked specs (:func:`load_specs`).
        words: Names for the placeholders.
        states: Keep only these states (live); default: every state a spec names.
        dry: Ask everything on the dry-run state (Testland) instead; one instance per
            spec and non-state combination.
    """
    keep = {s.upper() for s in states} if states else None
    out: list[Instance] = []
    for spec in specs:
        fe = dict(spec.get("for_each") or {})
        st = fe.pop("state", None)
        if dry:
            spec_states = [words.dry_state]
        elif st == "live" or st is None:
            spec_states = list(words.live_states)
        else:
            spec_states = [str(s).upper() for s in st]
        if keep is not None and not dry:
            spec_states = [s for s in spec_states if s in keep]
        keys = sorted(fe)
        combos = list(itertools.product(*(fe[k] for k in keys))) if keys else [()]
        for state in spec_states:
            for combo in combos:
                values = {k: str(v) for k, v in zip(keys, combo, strict=True)}
                places = words.places.get(state) or ["", ""]
                values.update(
                    state=state,
                    state_name=words.state_names.get(state, state),
                    place=places[0],
                    place2=places[1] if len(places) > 1 else places[0],
                )
                if "reform" in values:
                    values["reform_name"] = words.reform_names.get(
                        values["reform"], values["reform"]
                    )
                parts = [spec["id"], state.lower(), *(values[k] for k in keys)]
                checked = not (dry and spec.get("testland", "full") == "calls_only")
                ctx = _fill(dict(spec.get("context") or {"state": "{state}"}), values)
                ctx.setdefault("state", state)
                calls = _fill(list(spec.get("calls") or []), values)
                if dry:  # a dry run never reads a real state, even one named in a call
                    ctx["state"] = state
                    for c in calls:
                        if "state" in (c.get("input") or {}):
                            c["input"]["state"] = state
                out.append(
                    Instance(
                        instance_id=".".join(parts),
                        spec_id=str(spec["id"]),
                        category=str(spec["category"]),
                        state=state,
                        question=_fill(spec["question"], values).strip(),
                        context=ctx,
                        history=_fill(list(spec.get("history") or []), values),
                        calls=calls,
                        tools_required=list(spec["tools_required"]),
                        facts=_fill(list(spec["facts"]), values) if checked else [],
                        forbidden=[str(p) for p in spec.get("forbidden") or []],
                        order=list(spec.get("order") or []) if checked else [],
                        rubric=str(spec["rubric"]).strip(),
                        facts_checked=checked,
                    )
                )
    return out
