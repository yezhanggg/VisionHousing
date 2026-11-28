"""Printed words for the Place screen's "State context" panel.

Plain-language summary
----------------------
The context replies (``/states/{st}/context`` and the static ``context.json``)
carry numbers. The panel on the Place screen prints them. So that the browser
does no arithmetic, and the static site prints exactly what the local app
prints, this module turns every value into its printed text on the server:

- ``text``: the value as printed ("5.7%", "$231,900", "+3.1 per 1,000 people"),
  wrapped by its label ("at least 4.2%" for a floor, "$2,000,000 or more" for a
  capped median); a gap prints its value state ("withheld by the publisher"),
  never a zero;
- ``range_text``: the survey margin or the worked-out range, in the same format;
- ``bin``: the place's fifth within its state (0 = lowest fifth, 4 = highest),
  cut from the store's percentile rank; the state's own row gets ``us_rank``,
  ``us_of`` and ``us_bin``, its place among the states. A place with no value has
  no rank and no bin: grey, never last. The rank sentence is a template in the
  ``panel`` block ("rank {rank} of {of} counties ..."), filled in with the
  server's own rank;
- ``note_text``: thin data, years pooled, the share of the place covered.

It also adds one ``panel`` block: the groups and their order (Migration, Jobs
at large firms, Housing costs, Buyers, Growth rank, Sun and shade), a short
caveat per indicator for beside the value ("not a cap rate", "tax filers"),
the words for the column heads and the (i) details, and each source's download
and terms addresses from the source registry.

Formats, groups and words live in ``assumptions/context/panel.yaml``. Every
text is checked against the layer's banned words. This module only reads
replies the store has already built; it never reaches an estimate.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from visionhousing.context.schema import CONTEXT_ASSUMPTIONS, STATES_WITH_VALUE

__all__ = [
    "PANEL_PATH",
    "decorate",
    "format_number",
    "load_panel",
    "panel_block",
    "rule_for",
]

PANEL_PATH = CONTEXT_ASSUMPTIONS / "panel.yaml"


@lru_cache(maxsize=4)
def _read(path: str, stamp: tuple[int, int]) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_panel(path: Path | str | None = None) -> dict[str, Any]:
    """The panel settings (re-read when the file changes)."""
    p = Path(path or PANEL_PATH)
    st = p.stat()
    return _read(str(p), (st.st_size, st.st_mtime_ns))


def _value_words() -> dict[str, str]:
    from visionhousing.intake.value_state import LABELS

    return dict(LABELS)


def rule_for(indicator: str, unit: str, panel: dict[str, Any]) -> dict[str, Any]:
    """The first format rule whose ``id`` and ``unit`` patterns match."""
    for rule in panel["formats"]:
        if "id" in rule and not re.search(rule["id"], indicator):
            continue
        if "unit" in rule and not re.search(rule["unit"], unit):
            continue
        return rule
    return {"kind": "integer"}


def format_number(
    value: float, rule: dict[str, Any], unit: str = "", *, suffix_on: bool = True
) -> str:
    """Print one number by a format rule (see ``formats`` in ``panel.yaml``).

    ``suffix_on=False`` leaves the words after the number out (for the two ends of a
    range, which print the words once).
    """
    kind = rule.get("kind", "integer")
    dec = int(rule.get("decimals", 0))
    signed = bool(rule.get("signed"))
    suffix = rule.get("suffix")
    if kind == "rank":
        return f"{round(value):,}"
    if kind in ("percent", "points"):
        body = f"{abs(value) * 100:,.{dec}f}"
        body += "%" if kind == "percent" else ""
    elif kind == "dollars":
        body = f"${abs(value):,.{dec}f}"
    elif kind == "number":
        body = f"{abs(value):,.{dec}f}"
    else:
        body = f"{abs(round(value)):,}"
        if suffix is None and unit:
            suffix = f" {unit}"
    # A value that prints as zero carries no sign.
    zero = float(re.sub(r"[^0-9.]", "", body) or 0) == 0
    sign = "-" if value < 0 and not zero else ("+" if signed and value > 0 and not zero else "")
    return f"{sign}{body}{(suffix or '') if suffix_on else ''}"


def _suffix(rule: dict[str, Any], unit: str) -> str:
    if rule.get("suffix") is not None:
        return str(rule["suffix"])
    kind = rule.get("kind", "integer")
    return f" {unit}" if kind == "integer" and unit else ""


def _fill(template: str, **kw: Any) -> str:
    out = template
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def _bin(pct: float | None, edges: list[float]) -> int | None:
    if pct is None:
        return None
    return sum(1 for e in edges if pct >= e)


def _column_texts(
    ident: str,
    cols: dict[str, Any],
    unit: str,
    basis_default: str,
    level: str,
    panel: dict[str, Any],
    colour_pct: list[Any] | None,
) -> None:
    rule = rule_for(ident, unit, panel)
    labels = panel["labels"]
    words = panel["words"]
    states = _value_words()
    n = len(cols["geoid"])
    get = lambda c, i: (cols.get(c) or [None] * n)[i]  # noqa: E731
    texts, ranges, notes, bins = [], [], [], []
    for i in range(n):
        state, value = cols["value_state"][i], get("value", i)
        label = get("label", i) or ""
        if state in STATES_WITH_VALUE and value is not None:
            lab = labels.get(label) or {}
            body = format_number(value, rule, unit)
            if rule.get("kind") == "rank":
                body = _fill(panel["rank_value_words"], rank=body, of=cols.get("of", ""))
            text = f"{lab.get('prefix', '')}{body}{lab.get('suffix', '')}"
        else:
            text = states.get(state, words["empty_value"])
        texts.append(text)
        low, high = get("low", i), get("high", i)
        if low is not None and high is not None and state in STATES_WITH_VALUE:
            if rule.get("kind") == "rank":
                tpl = panel["range_words"]["rank"]
            else:
                tpl = panel["range_words"].get(get("basis", i) or basis_default, "{low} to {high}")
            lo, hi = (format_number(x, rule, unit, suffix_on=False) for x in (low, high))
            if lo == hi:
                ranges.append(panel["range_tiny"])
            else:
                text_range = _fill(tpl, low=lo, high=hi, of=cols.get("of", ""))
                if rule.get("kind") != "rank":
                    text_range += _suffix(rule, unit)
                ranges.append(text_range)
        else:
            ranges.append("")
        bits = []
        window = get("window", i)
        if get("thin", i):
            bits.append(_fill(words["thin"], window=window or ""))
        elif window and window > 1 and ident.startswith(tuple(panel.get("pooled_note_for") or ())):
            bits.append(_fill(words["pooled"], window=window))
        cov = get("coverage", i)
        if cov is not None and cov < 1:
            bits.append(_fill(words["coverage"], coverage=f"{cov * 100:.0f}%"))
        notes.append("; ".join(bits))
        pct = colour_pct[i] if colour_pct is not None else get("pct_rank", i)
        has = state in STATES_WITH_VALUE and value is not None
        own_state = level == "own_state"  # its place among the states comes from _us_ranks
        b = _bin(pct, panel["bins"]) if has and not own_state else None
        bins.append(b)
    cols["text"] = texts
    cols["bin"] = bins
    # Columns with nothing in them are left out, as the store does (smaller files).
    for key, col in (("range_text", ranges), ("note_text", notes)):
        if any(col):
            cols[key] = col


def _colour_pct(
    ident: str, by: dict[str, Any], cols: dict[str, Any], panel: dict[str, Any]
) -> list[Any] | None:
    src = (panel.get("colour_from") or {}).get(ident)
    if not src or src not in by:
        return None
    other = by[src]
    pos = {g: i for i, g in enumerate(other["geoid"])}
    pcts = other.get("pct_rank") or [None] * len(other["geoid"])
    return [pcts[pos[g]] if g in pos else None for g in cols["geoid"]]


def _sources(defs: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    try:
        from visionhousing.data.registry import load_registry as load_sources

        reg = load_sources()
    except Exception:  # pragma: no cover - the registry always loads in the repo
        reg = {}
    out: dict[str, dict[str, str]] = {}
    for d in defs:
        for s in d.get("sources", []):
            src = reg.get(s["id"])
            if src is None:
                continue
            url = src.url_pattern if "{" not in src.url_pattern else ""
            out[s["id"]] = {"url": url, "terms_url": src.terms_url, "vintage": src.vintage}
    return out


def _county_table(
    groups: list[dict[str, Any]], known: dict[str, dict[str, Any]], panel: dict[str, Any]
) -> list[str]:
    """The county table's columns.

    The listed ones that are built, else each group's first county measure (so a state
    whose registry has none of the listed ones still gets a table).
    """
    listed = [i for i in panel.get("county_table") or [] if i in known]
    if listed:
        return listed
    out = []
    for g in groups:
        first = next(
            (i for i in g["indicators"] + g["more"] if "county" in known[i].get("levels", [])),
            None,
        )
        if first:
            out.append(first)
    return out


def panel_block(
    defs: list[dict[str, Any]],
    panel: dict[str, Any] | None = None,
    missing: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The groups (built indicators only, in order), what each is missing, and the words.

    ``missing`` is the build's list of indicators not built (``{id, title, reason}``);
    each group lists the ones it names, so an unbuilt measure is shown as not built,
    never left out silently.
    """
    panel = panel or load_panel()
    gone = {m["id"]: m for m in (missing or []) if isinstance(m, dict) and "id" in m}
    known = {d["id"]: d for d in defs}
    claimed = {i for g in panel["groups"] for i in g.get("indicators", [])}
    groups = []
    for g in panel["groups"]:
        shown = [i for i in g.get("indicators", []) if i in known]
        more = [
            d["id"]
            for d in defs
            if d["group"] in (g.get("registry_groups") or [])
            and d["id"] not in claimed
            and d["id"] not in shown
        ]
        absent = [
            {"id": i, "title": gone[i].get("title", i), "reason": gone[i].get("reason", "")}
            for i in g.get("indicators", [])
            if i in gone and i not in known
        ]
        if not shown:  # none of the listed measures is built: show the others in their place
            shown, more = more, []
        if not shown and not more and g.get("hide_when_empty"):
            continue
        entry = {"id": g["id"], "title": g["title"], "indicators": shown, "more": more}
        if absent:
            entry["missing"] = absent
        if g.get("caveat"):
            entry["caveat"] = g["caveat"]
        if g.get("links"):
            entry["links"] = list(g["links"])
        groups.append(entry)
    return {
        "title": panel["title"],
        "intro": panel["intro"],
        "groups": groups,
        "words": dict(panel["words"]),
        "label_tags": {k: v["tag"] for k, v in panel["labels"].items()},
        "bin_words": list(panel["bin_words"]),
        "rank_words": dict(panel["rank_words"]),
        "no_rank": panel["no_rank"],
        "county_table": _county_table(groups, known, panel),
        # Values that are themselves ranks (the growth rank): the screen prints their fifth only.
        "value_is_rank": [
            d["id"]
            for d in defs
            if rule_for(d["id"], d.get("unit", ""), panel).get("kind") == "rank"
        ],
        "short_caveats": {
            k: {"caveat": v} for k, v in (panel.get("short_caveats") or {}).items() if k in known
        },
        "sources": _sources(defs),
    }


def _us_ranks(
    values: dict[str, Any], us_values: dict[str, Any], fips: str, panel: dict[str, Any]
) -> None:
    """Add the state's place among the states (``us_rank``, ``us_of``, ``us_bin``)."""
    for ident, cols in values.items():
        other = us_values.get(ident)
        if not other or fips not in other["geoid"]:
            continue
        i = other["geoid"].index(fips)
        rank = (other.get("rank") or [None] * len(other["geoid"]))[i]
        pct = (other.get("pct_rank") or [None] * len(other["geoid"]))[i]
        b = _bin(pct, panel["bins"]) if rank is not None else None
        cols["us_rank"] = [rank]
        cols["us_of"] = other.get("of")
        cols["us_bin"] = [b]


def decorate(
    reply: dict[str, Any],
    *,
    us_values: dict[str, Any] | None = None,
    panel: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Add the printed texts to every value column and the ``panel`` block (in place).

    Args:
        reply: A ``status: ok`` reply of :func:`visionhousing.context.store.payload`.
        us_values: The every-state columns (``us_payload()["values"]["state"]``); with
            them, the state's own row also says where it sits among the states.
        panel: Panel settings (default: ``assumptions/context/panel.yaml``).
    """
    if reply.get("status") != "ok":
        return reply
    panel = panel or load_panel()
    defs = {d["id"]: d for d in reply["indicators"]}
    for level, by in reply["values"].items():
        # A state's own row is ranked among the states by _us_ranks, not within itself.
        rank_level = "own_state" if level == "state" else level
        for ident, cols in by.items():
            d = defs.get(ident, {})
            _column_texts(
                ident,
                cols,
                d.get("unit", ""),
                d.get("basis", "observed"),
                rank_level,
                panel,
                _colour_pct(ident, by, cols, panel),
            )
    if us_values and reply.get("state_fips"):
        _us_ranks(reply["values"].get("state", {}), us_values, reply["state_fips"], panel)
    reply["panel"] = panel_block(reply["indicators"], panel, reply.get("missing"))
    return reply
