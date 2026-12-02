"""Ranking stability: does the order of the five reforms hold when key assumptions move?

Plain-language summary
----------------------
A reader will ask "which reform adds the most homes?". The answer is only
useful if it does not flip as soon as one uncertain input moves. This module:

1. ranks the five reforms run alone by their state P50 (the benchmark order);
2. picks the inputs most likely to flip the order, from three rules
   (``assumptions/comparisons.yaml``, ``ranking:``):

   - for each reform, its uncertain ledger inputs ranked by Spearman rank
     correlation with the reform's state total across the draws (a descriptive
     screen, ``sensitivity.importance``), the top few each (``top_per_reform``);
   - for each reform, the inputs with the largest tornado swing, the same table
     and order the switch runs use (``sensitivity.drivers``), the top few each
     (``tornado_top``);
   - the baseline housing cycle at a low and a high preset (``baseline_cycle``,
     weak and strong). Fees and parking scale with baseline production and ADUs
     do not, so the cycle alone can swap a close pair. Every reform is rerun on
     the moved baseline. The tornado's own "baseline housing cycle" row (the
     baseline's position in its range) is tested by these two cases: it has no
     ledger entry to pin.

   Each input lists why it is in the set (``selected_by`` and ``why``);
3. pins each ledger input at the low end of its ledger range, then at the high
   end, reruns the reforms that read it (same seed), and ranks again; the
   cycle cases rebuild the run at each preset (same seed);
4. reports, for each case, whether the order changed and which reforms moved;
5. reports, at the benchmark, which pairs of reforms have overlapping likely
   ranges (P10-P90), and in what share of the paired draws one reform adds more
   than the other.

Overlapping ranges mean the order between those two is not settled by the
model, even when the P50s differ.

Permit scope. Every reform is ranked on its headline, and the ADU headline
counts only the work types its scope counts (``headline_scope.adu`` in
``assumptions/outcome.yaml``; by default the ADUs the permit survey counts, the
baseline's own universe). Because the order can depend on that choice, the
payload also ranks the ADUs on the other scopes (``by_scope``), gives every
pair with an ADU reform its paired-draw share on each scope (same orientation
as the headline pair) and flags when the order differs
(``order_differs_by_scope``).

Not measured is not zero. A reform whose statewide value is not measured (its
run's ``status.statewide.shown`` is false: Wyoming's transit-oriented density,
where too few bus stops have a counted schedule) has no defensible range, so it
is **left out** of the order, the pairs and their win shares, and the tested
cases. It is listed under ``not_measured`` with its reason, and the sentence
says so. Ranking its measured contribution as if it were the whole would rank
"we could not measure it" as "it adds nothing".
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np

from visionhousing.engine import outcome as oc
from visionhousing.engine.comparisons.bench import BENCHMARKS, Bench
from visionhousing.engine.comparisons.common import share
from visionhousing.engine.comparisons.settings import Comparisons, load_comparisons
from visionhousing.engine.core import not_measured, reform_total
from visionhousing.engine.montecarlo import BASELINE_LABEL, BASELINE_STREAM, spread_ratios
from visionhousing.engine.readouts import draw_share_words, mc_standard_error
from visionhousing.engine.registry import get_reform
from visionhousing.ledger import sample
from visionhousing.ledger.loader import ROOT, read_yaml
from visionhousing.sensitivity.importance import importance
from visionhousing.sensitivity.tornado import Swing, pin_central, tornado

__all__ = ["CYCLE_ID", "ranking_stability", "top_inputs", "tornado_inputs"]

RANKING_ID = "comparisons.ranking"

CYCLE_ID = "engine.baseline_cycle"
"""Name of the baseline-cycle input in the tested set (an engine choice, not a ledger id)."""


def _importance(bench: Bench, key: str) -> list[dict[str, Any]]:
    """Every uncertain input of the reform, by |Spearman rho| with its state total."""
    res = bench.alone(key)
    led = res.ledger if res.ledger is not None else bench.draws.ledger
    ids = [i for i in res.headline.assumption_ids if i in led and led[i].shape != "fixed"]
    if not ids:
        return []
    values = sample(led, n=bench.n, seed=bench.draws.seed, ids=ids)
    frame = importance(values, np.asarray(res.added).sum(axis=0), {i: led[i].label for i in ids})
    return frame.to_dict(orient="records")


def top_inputs(bench: Bench, key: str, top: int) -> list[dict[str, Any]]:
    """The reform's uncertain inputs with the largest rank correlation to its state total."""
    return _importance(bench, key)[:top]


def tornado_inputs(bench: Bench, key: str, top: int) -> list[dict[str, Any]]:
    """The reform's largest tornado swings, as ``sensitivity.drivers`` ranks them.

    The same table the switch runs read (``drivers(result, key).tornado``): every
    uncertain input behind the reform's result swung low -> high with every other
    input at central, plus the row for the baseline's position in its range
    (``engine.baseline_cycle_position``), sorted by swing.
    """
    if top <= 0:
        return []
    res = bench.alone(key)
    if res.ledger is None:
        return []
    led = res.ledger
    ids = sorted(i for i in res.assumption_ids if i in led and led[i].shape != "fixed")
    ctx = bench.run_context

    def evaluate(ledger: Any, multiplier: float = 1.0) -> float:
        return reform_total(ctx, key, ledger=ledger, options={}, baseline_multiplier=multiplier)

    low_ratio, high_ratio = spread_ratios(ctx.baseline.state)
    central = pin_central(led)
    base_row = Swing(
        parameter=BASELINE_STREAM,
        label=BASELINE_LABEL,
        unit="multiplier on baseline P50",
        low=low_ratio,
        central=1.0,
        high=high_ratio,
        total_low=evaluate(central, low_ratio),
        total_central=evaluate(central),
        total_high=evaluate(central, high_ratio),
    )
    frame = tornado(evaluate, led, ids, extra=[base_row]).head(top)
    return frame[["parameter", "label", "swing", "rank"]].to_dict(orient="records")


def _why(selected_by: list[dict[str, Any]], titles: dict[str, str]) -> str:
    """One plain sentence: why an input is in the tested set."""
    parts = []
    for w in selected_by:
        if w["rule"] == "rank_correlation":
            parts.append(f"rank correlation #{w['rank']} for {titles[w['reform']]}")
        elif w["rule"] == "tornado":
            parts.append(f"tornado swing #{w['rank']} for {titles[w['reform']]}")
        elif w["rule"] == "always":
            parts.append("always tested (ranking.always)")
        else:
            parts.append(f"baseline cycle tested at its {w['low']} and {w['high']} presets")
    return "In the set because: " + "; ".join(parts) + "."


def _reads(bench: Bench, key: str, pid: str) -> bool:
    """Whether reform ``key`` reads ledger entry ``pid`` (so it must rerun when pid moves)."""
    if pid.startswith("baseline."):
        return True
    res = bench.alone(key)
    if pid in res.headline.assumption_ids:
        return True
    led = res.ledger if res.ledger is not None else bench.draws.ledger
    spec = get_reform(key)
    used = set(getattr(led[pid], "used_by", ()) or ()) if pid in led else set()
    return bool(used & {spec.family, spec.uses, key})


def _order(p50: dict[str, float]) -> list[str]:
    return sorted(p50, key=lambda k: (-p50[k], k))


def _by_scope(
    bench: Bench,
    keys: tuple[str, ...],
    base: dict[str, np.ndarray],
    order: list[str],
    pairs: list[dict[str, Any]],
    titles: dict[str, str],
) -> tuple[str | None, dict[str, Any]]:
    """The benchmark order and the ADU pairs on the other permit scopes, per draw.

    Each ADU-family reform's draws on a scope come from its own work-type draws
    (``engine.outcome.scope_draws``); every other reform keeps its headline
    draws. Each pair's share is worked out in each paired draw, with the same
    orientation as the headline pair. Adds ``by_scope`` to the pairs in place.
    """
    rules = oc.load_rules()
    details = {}
    for k in keys:
        if get_reform(k).family != "adu":
            continue
        detail = bench.alone(k).detail
        if getattr(detail, "work_types", None):
            details[k] = detail
    if not details:
        return None, {}
    head_scope = str(getattr(next(iter(details.values())), "headline_scope", oc.ALL_WORK_TYPES))
    out: dict[str, Any] = {}
    for scope in oc.SCOPES:
        if scope == head_scope:
            continue
        draws = dict(base)
        for k, detail in details.items():
            draws[k] = oc.scope_draws(detail, scope, rules)
        q = {k: np.percentile(v, [10, 50, 90]) for k, v in draws.items()}
        new = _order({k: float(v[1]) for k, v in q.items()})
        words = oc.scope_words(scope, rules)
        out[scope] = {
            "label": words["label"],
            "order": new,
            "ranges": {
                k: {"p10": float(v[0]), "p50": float(v[1]), "p90": float(v[2])}
                for k, v in q.items()
            },
            "order_differs": new != order,
        }
        for pair in pairs:
            a, b = pair["higher"], pair["lower"]
            if a not in details and b not in details:
                continue
            more = float(np.mean(draws[a] > draws[b]))
            n_pair = int(np.asarray(draws[a]).size)
            pair.setdefault("by_scope", {})[scope] = {
                "share_draws_higher_adds_more": more,
                "share_draws_higher_adds_more_se": mc_standard_error(more, n_pair),
                "text": f"{titles[a]} adds more homes than {titles[b]} "
                f"{draw_share_words(more, n_pair)} ({words['short']}).",
            }
    return head_scope, out


def _scope_sentence(
    head_scope: str | None, order: list[str], by_scope: dict[str, Any], titles: dict[str, str]
) -> str:
    """One sentence: the order on the headline scope and on each other scope."""
    if head_scope is None:
        return ""
    rules = oc.load_rules()

    def names(o: list[str]) -> str:
        return " > ".join(titles[k] for k in o)

    parts = [f"Order by middle estimate, ADUs {oc.scope_words(head_scope, rules)['short']}: "
             f"{names(order)}"]  # fmt: skip
    for scope, v in by_scope.items():
        tail = "a different order" if v["order_differs"] else "the same order"
        parts.append(f"{oc.scope_words(scope, rules)['short']}: {names(v['order'])} ({tail})")
    return "; ".join(parts) + "."


def _value_words(led: Any, pid: str, value: float) -> str:
    """A ledger value in words: a share as a percent, anything else with its unit."""
    unit = str(getattr(led[pid], "unit", "") or "") if pid in led else ""
    if unit == "share":
        return share(value)
    return f"{value:.3g} {unit}".strip()


def _flip_words(leader: str, other: str, label: str, side: str, value: str, central: str) -> str:
    """The near-tie flip sentence from ``near_tie_flip`` in ``assumptions/decision.yaml``."""
    data = read_yaml(ROOT / "assumptions" / "decision.yaml") or {}
    template = " ".join(str(data.get("near_tie_flip") or "").split())
    if not template:
        template = "{leader} adds more at the central value; {other} adds more {side} {value}."
    return template.format(
        leader=leader, other=other, input=label, side=side, value=value, central=central
    )


def _flip_points(
    bench: Bench,
    cfg: Comparisons,
    keys: tuple[str, ...],
    p50: dict[str, float],
    order: list[str],
    cases: list[dict[str, Any]],
    titles: dict[str, str],
    chosen: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Where an always-tested input flips the two leading reforms, by halving (same seed).

    For each input in ``ranking.always`` whose low or high case puts the second
    reform ahead of the first, the interval between the input's central value
    and that end is halved ``flip_search.steps`` times; the point reported is
    the middle of the last interval. Each step reruns only the two reforms.
    """
    if cfg.ranking_flip_steps <= 0 or len(order) < 2:
        return []
    first, second = order[0], order[1]
    led = bench.draws.ledger
    out = []
    for pid in cfg.ranking_always:
        if pid not in led:
            continue
        for c in cases:
            if c["parameter"] != pid:
                continue
            o = c["order"]
            if o.index(second) > o.index(first):
                continue
            reads = [k for k in (first, second) if _reads(bench, k, pid)]
            if not reads:
                continue
            lo, hi = float(led[pid].central), float(c["value"])

            def lead_at(v: float, pid: str = pid, reads: list[str] = reads) -> tuple[bool, dict]:
                moved = Bench.build(
                    bench.context,
                    overrides={**dict(bench.draws.overrides), pid: v},
                    seed=bench.draws.seed,
                    draws=bench.n,
                    cycle=bench.cycle,
                )
                vals = {k: p50[k] for k in (first, second)}
                for k in reads:
                    vals[k] = float(np.percentile(moved.alone_county(k).sum(axis=0), 50))
                return vals[first] >= vals[second], vals

            last: dict[str, float] = {}
            for _ in range(cfg.ranking_flip_steps):
                mid = (lo + hi) / 2.0
                still, last = lead_at(mid)
                lo, hi = (mid, hi) if still else (lo, mid)
            point = (lo + hi) / 2.0
            side = "below" if float(c["value"]) < float(led[pid].central) else "above"
            label = str(chosen.get(pid, {}).get("label") or pid)
            value_text = _value_words(led, pid, point)
            central_text = _value_words(led, pid, float(led[pid].central))
            out.append(
                {
                    "parameter": pid,
                    "end": c["end"],
                    "leader": first,
                    "other": second,
                    "value": point,
                    "value_text": value_text,
                    "interval": [min(lo, hi), max(lo, hi)],
                    "steps": cfg.ranking_flip_steps,
                    "central": float(led[pid].central),
                    "p50_last": last,
                    "text": _flip_words(
                        titles[first], titles[second], label, side, value_text, central_text
                    ),
                }
            )
    return out


def ranking_stability(
    bench: Bench,
    cfg: Comparisons | None = None,
    reforms: tuple[str, ...] = BENCHMARKS,
) -> dict[str, Any]:
    """Rankings at the benchmark and at each top input's low and high end."""
    cfg = cfg or load_comparisons()
    every = tuple(reforms)
    titles = {k: bench.alone(k).title for k in every}
    marks = {k: not_measured(bench.alone(k).status, titles[k]) for k in every}
    unmeasured = [{"reform": k, "title": titles[k], **m} for k, m in marks.items() if m]
    keys = tuple(k for k in every if marks[k] is None)
    base = {k: np.asarray(bench.alone_county(k)).sum(axis=0) for k in keys}
    p = {k: np.percentile(v, [10, 50, 90]) for k, v in base.items()}
    p50 = {k: float(v[1]) for k, v in p.items()}
    order = _order(p50)

    chosen: dict[str, dict[str, Any]] = {}

    def pick(pid: str, label: str) -> dict[str, Any]:
        return chosen.setdefault(
            pid, {"parameter": pid, "label": label, "for": [], "selected_by": []}
        )

    rhos: dict[str, dict[str, float]] = {}
    for k in keys:
        rows = _importance(bench, k)
        rhos[k] = {str(r["parameter"]): float(r["rho"]) for r in rows}
        for n, row in enumerate(rows[: cfg.ranking_top], start=1):
            pid = str(row["parameter"])
            entry = pick(pid, str(row["label"]))
            entry["for"].append({"reform": k, "rho": float(row["rho"])})
            entry["selected_by"].append(
                {"rule": "rank_correlation", "reform": k, "rank": n, "rho": float(row["rho"])}
            )
    cycle_by: list[dict[str, Any]] = []
    for k in keys:
        for row in tornado_inputs(bench, k, cfg.ranking_tornado_top):
            pid = str(row["parameter"])
            why = {"rule": "tornado", "reform": k, "rank": int(row["rank"]),
                   "swing": float(row["swing"])}  # fmt: skip
            if pid == BASELINE_STREAM:
                cycle_by.append(why)
                continue
            entry = pick(pid, str(row["label"]))
            if pid in rhos[k]:
                why["rho"] = rhos[k][pid]
            entry["selected_by"].append(why)
    led0 = bench.draws.ledger
    for pid in cfg.ranking_always:
        if pid not in led0 or not any(_reads(bench, k, pid) for k in keys):
            continue  # an input no ranked reform reads cannot move the order
        entry = pick(pid, str(getattr(led0[pid], "label", "") or pid))
        entry["selected_by"].append({"rule": "always"})
    cycle_entry = pick(CYCLE_ID, cfg.ranking_cycle_label)
    cycle_entry["selected_by"] = [
        {"rule": "baseline_cycle", "low": cfg.ranking_cycle[0], "high": cfg.ranking_cycle[1]},
        *cycle_by,
    ]
    for entry in chosen.values():
        entry["why"] = _why(entry["selected_by"], titles)

    cases = []
    for pid in [p for p in chosen if p != CYCLE_ID]:
        for end in ("low", "high"):
            moved = Bench.build(
                bench.context,
                overrides={**dict(bench.draws.overrides), pid: end},
                seed=bench.draws.seed,
                draws=bench.n,
                cycle=bench.cycle,
            )
            led = moved.draws.ledger
            vals = {}
            rerun = []
            for k in keys:
                if _reads(bench, k, pid):
                    vals[k] = float(np.percentile(moved.alone_county(k).sum(axis=0), 50))
                    rerun.append(k)
                else:
                    vals[k] = p50[k]
            new = _order(vals)
            cases.append(
                {
                    "parameter": pid,
                    "end": end,
                    "value": float(led[pid].central),
                    "p50": vals,
                    "order": new,
                    "changed": new != order,
                    "moved": [k for i, k in enumerate(new) if order[i] != k],
                    "rerun": rerun,
                }
            )
    for end, preset in zip(("low", "high"), cfg.ranking_cycle, strict=True):
        moved = Bench.build(
            bench.context,
            overrides=dict(bench.draws.overrides),
            seed=bench.draws.seed,
            draws=bench.n,
            cycle=preset,
        )
        vals = {k: float(np.percentile(moved.alone_county(k).sum(axis=0), 50)) for k in keys}
        new = _order(vals)
        cases.append(
            {
                "parameter": CYCLE_ID,
                "end": end,
                "preset": preset,
                "value": float(moved.draws.ledger[f"baseline.cycle_quantile_{preset}"].central),
                "p50": vals,
                "order": new,
                "changed": new != order,
                "moved": [k for i, k in enumerate(new) if order[i] != k],
                "rerun": list(keys),
            }
        )
    flips = _flip_points(bench, cfg, keys, p50, order, cases, titles, chosen)
    pairs = []
    for a, b in combinations(order, 2):
        overlap = bool(p[a][0] <= p[b][2] and p[b][0] <= p[a][2])
        more = float(np.mean(base[a] > base[b]))
        n_pair = int(np.asarray(base[a]).size)
        pairs.append(
            {
                "higher": a,
                "lower": b,
                "ranges_overlap": overlap,
                "share_draws_higher_adds_more": more,
                "share_draws_higher_adds_more_se": mc_standard_error(more, n_pair),
                "text": f"{titles[a]} adds more homes than {titles[b]} "
                f"{draw_share_words(more, n_pair)}.",
            }
        )
    head_scope, by_scope = _by_scope(bench, keys, base, order, pairs, titles)
    changed = sum(c["changed"] for c in cases)
    overlapping = [
        f"{titles[x['higher']]} and {titles[x['lower']]}" for x in pairs if x["ranges_overlap"]
    ]
    sentence = (
        f"Across {len(chosen)} key inputs, each at the low and the high end of its range "
        f"({len(cases)} cases), the order of the reforms by middle estimate changed in "
        f"{changed} case{'s' if changed != 1 else ''}."
    )
    sentence += (
        " Likely ranges overlap for: " + "; ".join(overlapping) + "."
        if overlapping
        else " No two reforms have overlapping likely ranges."
    )
    if unmeasured:
        sentence += (
            " Not measured, so not ranked (never counted as zero): "
            + "; ".join(f"{u['title']} ({u['reason']})" for u in unmeasured)
            + "."
        )
    return {
        "reforms": list(keys),
        "not_measured": unmeasured,
        "titles": titles,
        "benchmark": {
            "order": order,
            "ranges": {
                k: {"p10": float(v[0]), "p50": float(v[1]), "p90": float(v[2])}
                for k, v in p.items()
            },
        },
        "inputs": list(chosen.values()),
        "cases": cases,
        "flip_points": flips,
        "changed_cases": changed,
        "pairs": pairs,
        "scope": head_scope,
        "by_scope": by_scope,
        "order_differs_by_scope": any(v["order_differs"] for v in by_scope.values()),
        "scope_sentence": _scope_sentence(head_scope, order, by_scope, titles),
        "sentence": sentence,
        "share_changed": share(changed / len(cases)) if cases else share(0),
        "rule": f"inputs: each reform's top {cfg.ranking_top} uncertain ledger inputs by "
        f"|Spearman rho| with its state total, its top {cfg.ranking_tornado_top} tornado "
        "swings (as the switch runs rank them), and the baseline housing cycle at its "
        f"{cfg.ranking_cycle[0]} and {cfg.ranking_cycle[1]} presets; each ledger input pinned "
        "at its ledger low and high end, the cycle cases rebuilt at each preset, same seed; "
        "order by state P50",
        "assumption_ids": sorted(
            {
                RANKING_ID,
                *(p for p in chosen if p != CYCLE_ID),
                *(f"baseline.cycle_quantile_{c}" for c in cfg.ranking_cycle),
            }
        ),
        "seed": bench.draws.seed,
        "draws": bench.n,
    }
