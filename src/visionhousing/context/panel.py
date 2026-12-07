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

Two views have their own blocks. ``sun`` (:func:`sun_view`): the four sunny-yard
days in season order, each day's test, how the shares were made with the tile
count, the yardstick and the limits, plus ``geometry`` (:func:`geometry_view`), a
trimmed sun height and shadow table (middle latitude, with the southern and
northern latitudes as the range). :func:`flows_view` lists a county's five
largest moves in and out (tax filers; local app only).

Formats, groups and words live in ``assumptions/context/panel.yaml``. Every
text is checked against the layer's banned words. This module only reads
replies the store has already built; it never reaches an estimate.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from visionhousing.context.schema import CONTEXT_ASSUMPTIONS, STATES_WITH_VALUE

__all__ = [
    "PANEL_PATH",
    "decorate",
    "flows_view",
    "format_number",
    "geometry_view",
    "load_panel",
    "panel_block",
    "rule_for",
    "sun_day_ids",
    "sun_view",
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
        if g.get("order") == "sun_days":  # the four sunny-yard days first, in season order
            days = sun_day_ids(shown + more, panel)
            shown, more = days, [i for i in shown + more if i not in days]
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
        # The county view's top five moves (local app only; the static site says so).
        "flows": {
            k: (panel.get("flows_view") or {}).get(k, "")
            for k in ("title", "local_only", "into", "out_of", "none")
        },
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
    root: Path | str | None = None,
) -> dict[str, Any]:
    """Add the printed texts to every value column and the ``panel`` block (in place).

    Args:
        reply: A ``status: ok`` reply of :func:`visionhousing.context.store.payload`.
        us_values: The every-state columns (``us_payload()["values"]["state"]``); with
            them, the state's own row also says where it sits among the states.
        panel: Panel settings (default: ``assumptions/context/panel.yaml``).
        root: Context root that holds the state's sun files (default: the state's own,
            Testland's fixture or ``data/context``).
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
    reply["sun"] = sun_view(reply["state"], reply["indicators"], panel=panel, root=root)
    sun = reply["sun"]
    if sun.get("thin_rule") and not _sun_gap_with_note(reply["values"], sun):
        sun["thin_rule"] = ""  # no day value is left out with a reason here: keep the file small
    return reply


def _sun_gap_with_note(values: dict[str, Any], sun: dict[str, Any]) -> bool:
    """True when some sun day value (any level) has no number but carries a note."""
    for d in sun.get("days") or []:
        for by in values.values():
            cols = by.get(d["id"]) or {}
            notes = cols.get("note_text") or []
            for i, state in enumerate(cols.get("value_state") or []):
                has = (
                    state in STATES_WITH_VALUE
                    and (cols.get("value") or [None] * (i + 1))[i] is not None
                )
                if not has and i < len(notes) and notes[i]:
                    return True
    return False


# ---------------------------------------------------------------- sun and shade


def _sun_settings() -> dict[str, Any]:
    from visionhousing.context.sun_geometry import load_sun_settings

    return load_sun_settings()


def _state_folder(state: str, root: Path | str | None) -> Path:
    from visionhousing.context.store import state_dir

    return state_dir(state, root)


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def sun_day_ids(ids: list[str], panel: dict[str, Any] | None = None) -> list[str]:
    """The sunny-yard day entries among ``ids``, in season order (``sun_view.days``)."""
    panel = panel or load_panel()
    out = []
    for day in panel["sun_view"]["days"]:
        out += [i for i in ids if i.endswith(f"_{day}")]
    return out


def _range_text(lo: str, hi: str, value: str, tpl: str) -> str:
    if lo == hi == value:
        return ""
    return _fill(tpl, low=lo, high=hi)


def geometry_view(
    state: str,
    *,
    panel: dict[str, Any] | None = None,
    root: Path | str | None = None,
    table: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The trimmed sun geometry table for the Place screen (texts only).

    Read from ``<root>/<ST>/sun_geometry.json`` (written by ``visionhousing
    context-sun-geometry``). Each cell is the middle latitude's value as printed, with
    the range from the southern to the northern latitude: noon sun height and noon
    shadow of each prototype building on each day, and the hours of sun lost at each
    distance north of it. ``status`` is ``not_built`` when the file is missing.
    """
    from visionhousing.context.sun_geometry import FILE_NAME

    panel = panel or load_panel()
    view = panel["sun_geometry_view"]
    if table is None:
        table = _read_json(_state_folder(state, root) / FILE_NAME)
    if not table:
        return {"status": "not_built", "message": view["not_built"]}
    s = _sun_settings()
    fmts, tpl = view["formats"], view["range_words"]
    alt_min = view["min_altitude_deg"]
    places = table["places"]
    by_id = {r["id"]: r["value"] for r in table["records"]}
    pid = {p: f"context.sun.{table['state']}.{p}" for p in places}

    def cell(suffix: str, rule: dict[str, Any]) -> list[str]:
        vals = [by_id.get(f"{pid[p]}.{suffix}") for p in places]
        mid = by_id.get(f"{pid['middle']}.{suffix}")
        if mid is None or any(v is None for v in vals):
            return [""]
        text = format_number(mid, rule)
        lo, hi = (format_number(x, rule, suffix_on=False) for x in (min(vals), max(vals)))
        rng = _range_text(lo, hi, format_number(mid, rule, suffix_on=False), tpl)
        return [text, rng + rule.get("suffix", "")] if rng else [text]

    lat = {p: format_number(v["lat"], fmts["lat"]) for p, v in places.items()}
    share = places["north"]["quantile"] - places["south"]["quantile"]
    days = list(table["days"])
    builds = list(table["buildings"])
    noon = [
        [table["days"][d]["label"], cell(f"{d}.noon_altitude", fmts["altitude"])]
        + [cell(f"{d}.{b}.noon_shadow", fmts["shadow"]) for b in builds]
        for d in days
    ]
    dists = list(s["north_distances_m"])
    lost = [
        [
            table["buildings"][b]["label"],
            table["days"][d]["label"],
            [cell(f"{d}.hours_above_{alt_min:g}.{b}.lost_at_{x:g}m", fmts["hours"]) for x in dists],
        ]
        for b in builds
        for d in days
    ]
    w = s["window_solar_hours"]
    heads = view["heads"]
    return {
        "status": "ok",
        "title": table["title"],
        "caveat": table["caveat"],
        "time": table["time"],
        "where": _fill(
            view["where"],
            middle=lat["middle"],
            south=lat["south"],
            north=lat["north"],
            share=f"{share * 100:.0f}%",
        ),
        "records": f"context.sun.{table['state']}.*",
        "buildings": [
            f"{v['label']} ({format_number(v['height_m'], fmts['shadow'])})"
            for v in (table["buildings"][b] for b in builds)
        ],
        "noon_title": view["noon_title"],
        "noon_heads": [heads["day"], heads["altitude"]]
        + [f"{heads['shadow']}: {table['buildings'][b]['label']}" for b in builds],
        "noon": noon,
        "lost_title": view["lost_title"],
        "lost_note": _fill(
            view["lost_note"],
            start=f"{w['start']:g}:00",
            end=f"{w['end']:g}:00",
            alt=f"{alt_min:g}°",
        ),
        "lost_heads": [heads["building"], heads["day"]]
        + [_fill(heads["distance"], d=f"{x:g} m") for x in dists],
        "lost": lost,
    }


def _sample_basis(sample: dict[str, Any], view: dict[str, Any], *, core_m: str) -> str:
    """The basis line with tiles measured of planned and why the rest were left out, or ""."""
    per = (sample.get("sample") or {}).get("per_stratum") or {}
    if not per or not view.get("basis_sample"):
        return ""
    total = {
        k: sum(int((v or {}).get(k) or 0) for v in per.values())
        for k in ("planned", "measured", "failed_no_1m_ground")
    }
    if not total["planned"]:
        return ""
    ground = total["failed_no_1m_ground"]
    other = total["planned"] - total["measured"] - ground
    left = ""
    if ground > 0:
        left += _fill(view["left_out_ground"], n=f"{ground:,}")
    if other > 0:
        left += _fill(view["left_out_other"], n=f"{other:,}")
    return _fill(
        view["basis_sample"],
        measured=f"{total['measured']:,}",
        planned=f"{total['planned']:,}",
        core_m=core_m,
        left_out=left,
    )


def sun_view(
    state: str,
    defs: list[dict[str, Any]],
    *,
    panel: dict[str, Any] | None = None,
    root: Path | str | None = None,
) -> dict[str, Any]:
    """The words of the Sun and shade group: days in season order, basis, yardstick, limits.

    The values themselves are the reply's own columns (``values[level][id]``); this block
    names which entry is which day, the day's test, how the shares were made (with the
    tiles measured of those planned and why the rest were left out, from the state's
    ``sun_yard.json``), the yardstick sentence and the limits, largest first.
    ``status`` is ``not_built`` when no day entry is in the reply.

    Two more fields (readers use ``.get``): ``correction``, the yard-estimate correction's
    words when that correction is borrowed from other states ("" otherwise; also the first
    limit), and ``thin_rule``, the words of the rule that leaves a thin place without a
    value. ``fifths_min`` and ``few_counties`` tell the map key when to draw no fifths.
    """
    panel = panel or load_panel()
    view = panel["sun_view"]
    s = _sun_settings()
    yard = s.get("yard") or {}
    ids = [d["id"] for d in defs if d.get("group") == "sun"]
    day_ids = sun_day_ids(ids, panel)
    out: dict[str, Any] = {
        "title": view["title"],
        "geometry": geometry_view(state, panel=panel, root=root),
    }
    if not day_ids:
        return {**out, "status": "not_built", "message": view["not_built"]}
    hours = yard.get("thresholds_h") or {}
    days = []
    for day in view["days"]:
        ident = next((i for i in day_ids if i.endswith(f"_{day}")), None)
        if ident is None:
            continue
        days.append(
            {
                "day": day,
                "id": ident,
                "label": s["days"][day]["label"],
                "short": str(s["days"][day]["label"]).split(" (")[0],
                "test": _fill(view["day_test"], hours=f"{hours[day]:g}") if day in hours else "",
            }
        )
    sample = _read_json(_state_folder(state, root) / "sun_yard.json") or {}
    tiles = (sample.get("sample") or {}).get("tiles")
    core_m = f"{yard.get('core_m', 0):g}"
    basis = _sample_basis(sample, view, core_m=core_m)
    if not basis:
        basis = (
            _fill(view["basis"], tiles=f"{tiles:,}", core_m=core_m)
            if tiles
            else view["basis_no_tiles"]
        )
    limits = list(sample.get("limits") or yard.get("limits") or [])
    leaf_off = [d for d in view["days"] if (yard.get("leaves") or {}).get(d) == "leaf_off"]
    if leaf_off and view.get("leaf_off_limit"):  # after the trees line (the largest)
        names = " and ".join(str(s["days"][d]["label"]).split(" (")[0] for d in leaf_off)
        limits.insert(min(1, len(limits)), _fill(view["leaf_off_limit"], days=names))
    # The yard-estimate correction, when it is borrowed from other states, is the first limit.
    corr = sample.get("yard_estimate_correction") or {}
    correction = str(corr.get("words") or "") if corr.get("borrowed") else ""
    if correction:
        limits.insert(0, correction)
    return {
        **out,
        "status": "ok",
        "days": days,
        "tiles": tiles,
        "tiles_text": _fill(view["tiles_text"], tiles=f"{tiles:,}") if tiles else "",
        "map_note": view["map_note"],
        "basis": basis,
        "yardstick": " ".join(str(view["yardstick"]).split()),
        "limits_title": view["limits_title"],
        "limits": limits,
        "correction": correction,
        "thin_rule": str((sample.get("thin_rule") or {}).get("words") or ""),
        "fifths_min": int(view.get("min_counties_for_fifths", 5)),
        "few_counties": view.get("few_counties", ""),
        "words": {k: view[k] for k in ("middle_value", "range", "day", "test")},
    }


# ---------------------------------------------------------------- top five moves


def flows_view(
    state: str,
    county: str,
    *,
    panel: dict[str, Any] | None = None,
    root: Path | str | None = None,
) -> dict[str, Any]:
    """The five largest moves into and out of one county (local app only; texts only).

    Read from the state's ``flows_county`` table: the first entry of
    ``flows_view.indicators`` that is built. A pair the publisher withheld is never
    listed, and never counted as zero.
    """
    from visionhousing.context.store import ContextNotBuiltError, open_state
    from visionhousing.data.sources import STATE_FIPS

    panel = panel or load_panel()
    view = panel["flows_view"]
    try:
        side = open_state(state, root)
    except ContextNotBuiltError as err:
        return {"status": "not_built", "message": err.message}  # the plain build hint only
    rows = side.rows("flows")
    built = {r["indicator"] for r in rows}
    ident = next((i for i in view["indicators"] if i in built), None)
    base = {
        "status": "ok",
        "state": side.state,
        "county": county,
        "badge": side.settings["badge"],
        "feeds_model": False,
        "title": view["title"],
        "label": view["label"],
        "into": view["into"],
        "out_of": view["out_of"],
    }
    if ident is None:
        return {**base, "status": "not_built", "message": view["none"]}
    d = side.registry.indicators[ident]
    names = _county_names(side.state)
    postal = {v: k for k, v in STATE_FIPS.items()}
    fips = side.state_fips or county[:2]

    def name(geoid: str) -> str:
        if geoid in names:
            return names[geoid]
        if geoid[:2] != fips and geoid[:2] in postal:
            return _fill(view["other_state"], geoid=geoid, state=postal[geoid[:2]])
        return _fill(view["unnamed"], geoid=geoid)

    rule = rule_for(ident, d.unit, panel)

    def top(key: str, other: str) -> list[dict[str, Any]]:
        mine = [
            r
            for r in rows
            if r["indicator"] == ident
            and r[key] == county
            and r[other] != county
            and r["value_state"] == "observed"
            and r["value"] not in ("", None)
        ]
        mine.sort(key=lambda r: (-float(r["value"]), r[other]))
        return [
            {
                "geoid": r[other],
                "name": name(r[other]),
                "text": format_number(float(r["value"]), rule, d.unit),
                "period": r["period"],
            }
            for r in mine[: int(view["top"])]
        ]

    return {
        **base,
        "indicator": ident,
        "unit": d.unit,
        "period": d.period,
        "caveat": d.caveat,
        "in": top("destination", "origin"),
        "out": top("origin", "destination"),
        "none": view["none"],
    }


def _county_names(state: str) -> dict[str, str]:
    from visionhousing.context.sun_geometry import _read_csv, pack_folder

    try:
        rows = _read_csv(pack_folder(state), "counties")
    except FileNotFoundError:
        return {}
    return {r["geoid"]: r.get("name", "") for r in rows if r.get("name")}
