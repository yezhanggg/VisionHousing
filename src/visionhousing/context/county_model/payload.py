"""The county model's reply and static file (``US/county_model.json``): columns, words, size budget.

Plain-language summary
----------------------
:func:`build_payload` reads what the test and the newest fit saved (the results
file and the sidecar's ``production.csv.gz``) and writes one reply in schema
``county_model.v1``: every kept county as columns (not one object per county,
which would be several times larger), the four models' measures for every
hold-out, the measures by group, the coefficients, importance, partial
dependence, growth types, the folds, the comparison with each shipped baseline
(``beside``), the pre-registration record, the sources and the limits. Every
sentence comes from the templates in ``assumptions/context/county_model.yaml``;
the screen computes nothing.

**Beside the baseline.** For each state with saved runs in the static folder,
the shipped baseline's range (its run id, P10, P50, P90, from ``summary.json``)
is set beside the county model's state total, with exactly the two sentences the
words rule allows: whether the two ranges overlap, and whether the county
model's middle is inside the shipped range. A state with a county left out of
the county model is not compared, and says why. The layer only reads finished
results; nothing flows back.

**Size.** The static file has its own budget (260,000 bytes raw, 90,000 bytes
gzip, outside the context budget). Over it, partial dependence is left out
first, then the per-county past-error columns; ``dropped`` lists what went. The
size is measured with the ``size`` block itself included, so it equals the file's
bytes. The static file leaves out the grid entry each test fit chose
(``folds.chosen``; no screen reads it), which stays in the results file and the
live reply.

:func:`write_static` saves the file; :func:`live_payload` is the same reply for
the live app (rebuilt when a saved file changes) and :func:`county_detail`
adds one county's contributions and past windows (live app only).
"""

from __future__ import annotations

import gzip
import json
import math
import re
from collections.abc import Mapping, Sequence
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .settings import ROOT, load_settings, resolve

__all__ = [
    "SCHEMA",
    "banned_words",
    "build_payload",
    "county_detail",
    "live_payload",
    "not_built",
    "payload_size",
    "write_static",
]

SCHEMA = "county_model.v1"
MODELS = ("poisson", "trees", "shipped_rule", "national_mean")
_EXTRA_BANNED = re.compile(r"\bforecast(s|ed|ing)?\b", re.IGNORECASE)


# ------------------------------------------------------------------ small helpers


def _r(x: Any, digits: int) -> Any:
    """Round a number for the reply; not-a-number becomes ``None``."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x
    return None if not math.isfinite(v) else round(v, digits)


def _rl(xs: Sequence[Any], digits: int) -> list[Any]:
    return [_r(x, digits) for x in xs]


def _plain(x: Any) -> Any:
    """JSON-safe values: numpy scalars to Python, not-a-number to ``None``."""
    if isinstance(x, Mapping):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, list | tuple | np.ndarray):
        return [_plain(v) for v in list(x)]
    if isinstance(x, np.bool_ | bool):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, float | np.floating):
        return None if not math.isfinite(float(x)) else float(x)
    return x


def payload_size(payload: Mapping[str, Any], level: int = 6) -> tuple[int, int]:
    """Raw and gzip bytes of the reply as the static file writes it."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    return len(raw), len(gzip.compress(raw, compresslevel=level, mtime=0))


def banned_words(payload: Any) -> list[str]:
    """Banned words in any text of the reply (the context layer's list, plus "forecast")."""
    from visionhousing.context.wording import scan_payload

    hits = scan_payload(payload)

    def walk(x: Any, path: str) -> None:
        if isinstance(x, Mapping):
            for k, v in x.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(x, list | tuple):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
        elif isinstance(x, str):
            hits.extend(f"{path}: {m.group(0)}" for m in _EXTRA_BANNED.finditer(x))

    walk(payload, "")
    return hits


def not_built(words: Mapping[str, Any], message: str | None = None) -> dict[str, Any]:
    """The reply when nothing is built yet (HTTP 200, so the screen can print the message)."""
    return {
        "schema": SCHEMA,
        "status": "not_built",
        "message": message or str(words["not_built"]),
        "feeds_model": False,
        "badge": str(words["badge"]),
    }


def _breaks(values: np.ndarray, n: int, digits: int) -> list[float]:
    v = values[np.isfinite(values)]
    if v.size == 0:
        return []
    return [round(float(b), digits) for b in np.quantile(v, np.arange(1, n) / n)]


def _class_labels(breaks: Sequence[float], fmt: str) -> list[str]:
    if not breaks:
        return []
    out = [f"under {fmt.format(breaks[0])}"]
    out += [f"{fmt.format(a)} to {fmt.format(b)}" for a, b in pairwise(breaks)]
    out.append(f"{fmt.format(breaks[-1])} and over")
    return out


def _sources(ids: Sequence[str]) -> list[dict[str, str]]:
    from visionhousing.data.registry import load_registry

    reg = load_registry()
    out = []
    for sid in ids:
        src = reg.get(sid)
        if src is not None:
            out.append({"id": sid, "name": str(src.name), "publisher": str(src.publisher)})
    return out


def _coverage_sentence(
    rows: Mapping[str, Sequence[Any]],
    i: int | None,
    model: str,
    band: Sequence[float],
    words: Mapping[str, Any],
) -> str:
    """One model's out-of-time coverage sentence.

    The model is named, the counts carry thousands separators, and the row's band word
    and the band are printed.
    """
    if i is None:
        return ""
    n_ind = int(rows["independent"][i])
    return str(words["coverage_sentence"]).format(
        model=str(words["models_in_sentence"][model]),
        covered=f"{int(rows['covered'][i]):,}",
        cases=f"{int(rows['windows'][i]):,}",
        pct=f"{100 * float(rows['coverage'][i]):.0f}%",
        band_word=str(words["band_words"].get(str(rows["band"][i]), rows["band"][i])),
        lo=f"{100 * float(band[0]):.0f}%",
        hi=f"{100 * float(band[1]):.0f}%",
        independent=n_ind,
        periods=words["period_words"][0 if n_ind == 1 else 1],
    )


# ------------------------------------------------------------------ beside the baseline


def _beside(
    static_data: Path,
    county_states: Mapping[str, Mapping[str, float]],
    left_by_state: Mapping[str, int],
    total_by_state: Mapping[str, int],
    target_years: Sequence[int],
    words: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Each state with saved runs: the shipped baseline beside the county model (two sentences)."""
    bw = words["beside"]
    out = []
    if not static_data.is_dir():
        return out
    for folder in sorted(p for p in static_data.iterdir() if p.is_dir() and len(p.name) == 2):
        summ = folder / "summary.json"
        if not summ.is_file() or folder.name == "US":
            continue
        st = folder.name
        data = json.loads(summ.read_text(encoding="utf-8"))
        base = data.get("baseline") or {}
        hashes = data.get("hashes") or {}
        marks = ".".join(str(hashes.get(k) or "")[:12] for k in ("code", "data", "assumptions"))
        run_id = f"{st}/baseline/{marks}/seed-{data.get('seed')}/draws-{data.get('draws')}"
        shipped = {k: _r(base.get(k), 0) for k in ("p10", "p50", "p90")}
        shipped["text"] = str(base.get("name") or "")
        window = _shipped_window(folder)
        entry: dict[str, Any] = {"state": st, "run_id": run_id, "shipped": shipped}
        cm = county_states.get(st)
        left = int(left_by_state.get(st, 0))
        same_window = window is None or list(window) == list(target_years)
        if cm is None or left > 0 or not same_window or None in (shipped["p10"], shipped["p90"]):
            reason = (
                str(bw["partial"]).format(
                    left=left,
                    total=int(total_by_state.get(st, left)),
                    verb=bw["partial_verbs"][0 if left == 1 else 1],
                )
                if left > 0
                else str(bw["mismatch"])
            )
            entry.update(
                {"county_model": cm, "overlap": None, "middle_inside": None, "sentences": [reason]}
            )
        else:
            lo, mid, hi = cm["p10"], cm["p50"], cm["p90"]
            overlap = bool(lo <= shipped["p90"] and shipped["p10"] <= hi)
            inside = bool(shipped["p10"] <= mid <= shipped["p90"])
            entry.update(
                {
                    "county_model": cm,
                    "overlap": overlap,
                    "middle_inside": inside,
                    "sentences": [
                        str(bw["overlap"] if overlap else bw["no_overlap"]),
                        str(bw["inside"] if inside else bw["outside"]),
                    ],
                }
            )
        out.append(entry)
    return out


def _shipped_window(folder: Path) -> list[int] | None:
    card = folder / "baseline-card.json"
    if not card.is_file():
        return None
    win = json.loads(card.read_text(encoding="utf-8")).get("forecast_window")
    if isinstance(win, list) and len(win) == 2:
        try:
            return [int(win[0]), int(win[1])]
        except (TypeError, ValueError):
            return None
    return None


# ------------------------------------------------------------------ the reply


def _rows_columns(
    cols: Mapping[str, Sequence[Any]], digits: Mapping[str, int]
) -> dict[str, list[Any]]:
    out = {}
    for k, v in cols.items():
        d = digits.get(k)
        out[k] = _rl(v, d) if d is not None else list(v)
    return out


def build_payload(
    settings: Mapping[str, Any] | None = None,
    *,
    results: Path | None = None,
    sidecar: Path | None = None,
    static_data: Path | None = None,
    static: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """The county model's reply (schema ``county_model.v1``), or the "not built" reply."""
    st = dict(settings) if settings is not None else load_settings()
    words = st["words"]
    paths = st["paths"]
    res_path = Path(results) if results is not None else resolve(paths["results"], root)
    side = Path(sidecar) if sidecar is not None else resolve(paths["sidecar"], root)
    prod_path = side / "production.csv.gz"
    if not res_path.exists() or not prod_path.exists():
        return not_built(words)
    doc = yaml.safe_load(res_path.read_text(encoding="utf-8")) or {}
    if "study" not in doc or "production" not in doc:
        return not_built(words)
    pay = st["payload"]
    rd, ed = int(pay["rate_decimals"]), int(pay["error_decimals"])
    names = st.get("census_names") or {}
    div_names = {int(k): str(v) for k, v in (names.get("divisions") or {}).items()}
    reg_names = {int(k): str(v) for k, v in (names.get("regions") or {}).items()}
    size_names = list(names.get("size_classes") or [])
    study, prod = doc["study"], doc["production"]
    named = str(prod["named_model"])
    edition = dict(prod["edition"])
    prereg = dict(edition.pop("prereg", {}) or {})
    df = pd.read_csv(prod_path, dtype={"fips": str}, keep_default_na=False, na_values=[""])
    left_path = side / "left_out.csv"
    left = (
        pd.read_csv(left_path, dtype={"fips": str}, keep_default_na=False, na_values=[""])
        if left_path.exists()
        else pd.DataFrame(columns=["fips", "state", "name", "reason", "current"])
    )
    # Only current counties are listed; old, retired and balance-of-state codes of the
    # permit files are given as one count.
    if "current" in left:
        is_current = left["current"].astype(str).str.lower().isin(("true", "1"))
    else:
        is_current = pd.Series(True, index=left.index)
    other_codes = int((~is_current).sum())
    left = left[is_current].reset_index(drop=True)

    # ---- states (every state with a kept or a left-out county)
    meta = prod.get("states_meta") or {}
    codes = sorted(
        set(df["state"]) | set(left["state"].dropna().astype(str)) - {""},
        key=lambda c: str(meta.get(c, {}).get("fips", c)),
    )
    left_by = left["state"].value_counts().to_dict() if not left.empty else {}
    kept_by = df["state"].value_counts().to_dict()
    total_by = {c: int(kept_by.get(c, 0)) + int(left_by.get(c, 0)) for c in codes}
    sm = prod["states"][named]
    sidx = {c: i for i, c in enumerate(sm["state"])}
    horizon = int(edition["horizon"])
    res_by = df.groupby("state")["residents"].sum().to_dict()
    county_states: dict[str, dict[str, float]] = {}
    states_cols: dict[str, list[Any]] = {
        k: []
        for k in (
            "code",
            "fips",
            "name",
            "division",
            "region",
            "counties",
            "counties_total",
            "p10",
            "p50",
            "p90",
            "rate_p10",
            "rate_p50",
            "rate_p90",
            "has_pack",
        )
    }
    static_dir = (
        Path(static_data) if static_data is not None else resolve(paths["static_data"], root)
    )
    packs = (
        {p.name for p in static_dir.iterdir() if (p / "summary.json").is_file()}
        if static_dir.is_dir()
        else set()
    )
    for c in codes:
        m = meta.get(c, {})
        full = c in sidx and int(left_by.get(c, 0)) == 0
        vals = [sm[k][sidx[c]] for k in ("p10", "p50", "p90")] if full else [None, None, None]
        res = float(res_by.get(c, 0.0))
        rates = [None if v is None or res <= 0 else 1000.0 * v / (horizon * res) for v in vals]
        if full:
            county_states[c] = {"p10": _r(vals[0], 0), "p50": _r(vals[1], 0), "p90": _r(vals[2], 0)}
        for k, v in (
            ("code", c),
            ("fips", m.get("fips")),
            ("name", m.get("name")),
            ("division", m.get("division")),
            ("region", m.get("region")),
            ("counties", int(kept_by.get(c, 0))),
            ("counties_total", total_by[c]),
            ("p10", _r(vals[0], 0)),
            ("p50", _r(vals[1], 0)),
            ("p90", _r(vals[2], 0)),
            ("rate_p10", _r(rates[0], rd)),
            ("rate_p50", _r(rates[1], rd)),
            ("rate_p90", _r(rates[2], rd)),
            ("has_pack", c in packs),
        ):
            states_cols[k].append(v)
    state_pos = {c: i for i, c in enumerate(codes)}

    # ---- counties
    thin_below = float(pay["thin_record_units_5y_below"])
    counties = {
        "fips": df["fips"].tolist(),
        "name": df["name"].tolist(),
        "state": [state_pos[s] for s in df["state"]],
        "p10": _rl(df[f"{named}_p10"], rd),
        "p50": _rl(df[f"{named}_p50"], rd),
        "p90": _rl(df[f"{named}_p90"], rd),
        "rate_5y": _rl(df["rate_5y"], rd),
        "shipped_rule": _rl(df["shipped_rule_p50"], rd),
        "type": [int(t) for t in df["type"]],
        "past_error": _rl(df["past_error"], ed) if "past_error" in df else [None] * len(df),
        "past_covered": [
            None if pd.isna(x) else int(x) for x in df.get("past_covered", [None] * len(df))
        ],
        "thin": [int(u < thin_below) for u in df["units_5y"]],
    }
    windows = (
        df["past_windows"].dropna().astype(int) if "past_windows" in df else pd.Series(dtype=int)
    )
    counties_meta = {
        "past_windows": int(windows.mode().iloc[0]) if not windows.empty else 0,
        "past_windows_all_equal": bool(windows.nunique() <= 1),
        "thin_text": str(words["thin_note"]).format(units=int(thin_below)),
        "type_text": str(words["today_type_note"]),
    }
    p50 = df[f"{named}_p50"].to_numpy(dtype=float)
    perr = df["past_error"].to_numpy(dtype=float) if "past_error" in df else np.array([])
    b_rate = _breaks(p50, 5, rd)
    b_err = _breaks(perr, 5, ed) if perr.size else []
    type_names = list(doc["types"]["names"])
    classes = {
        "p50": {"breaks": b_rate, "labels": _class_labels(b_rate, "{:.2f}")},
        "past_error": {
            "breaks": b_err,
            "labels": _class_labels([100 * b for b in b_err], "{:.0f}%"),
        },
        "type": {"labels": type_names},
    }

    # ---- measures
    rows = dict(study["rows"])
    band = list(st["scoring"]["measures"]["band"])
    model_words = words["models"]
    hold_words = words["holdouts"]
    srows = _rows_columns(
        rows,
        {
            k: ed
            for k in (
                "coverage",
                "middle_error",
                "typical_miss",
                "width",
                "w_coverage",
                "w_middle_error",
                "w_width",
                "state_coverage",
                "state_middle_error",
                "state_width",
                "coverage_first",
                "width_first",
                "state_coverage_first",
                "state_width_first",
            )
        },
    )
    by = {(h, m): i for i, (h, m) in enumerate(zip(rows["holdout"], rows["model"], strict=True))}
    verdicts = {}
    for m, v in (study.get("verdicts") or {}).items():
        i, i0 = by.get(("out_of_time", m)), by.get(("out_of_time", "shipped_rule"))
        text = ""
        if i is not None and i0 is not None:
            text = str(words["verdict_sentence"]).format(
                model=str(words["models_in_sentence"][m]),
                verdict=str(words["verdicts"][v]),
                err=f"{100 * float(rows['typical_miss'][i]):.0f}%",
                err_r0=f"{100 * float(rows['typical_miss'][i0]):.0f}%",
            )
        verdicts[m] = {"verdict": v, "text": text}
        cov = _coverage_sentence(rows, by.get(("out_of_time", m)), m, band, words)
        if cov:
            if int(study.get("origin_step", 1)) == 2:
                cov += " " + str(words["step_note"])
            verdicts[m]["coverage"] = cov
    sentences = []
    i = by.get(("out_of_time", named))
    if i is not None:
        cov = _coverage_sentence(rows, i, named, band, words)
        if int(study.get("origin_step", 1)) == 2:
            cov += " " + str(words["step_note"])
        sentences.append(cov)
    lo_pct, hi_pct = (f"{100 * float(b):.0f}%" for b in band)
    named_text = str(words["named_model_sentence"]).format(
        model=str(words["models_in_sentence"][named])
    )
    reason = str(words["trees_named_reason"] if named == "trees" else words["poisson_named_reason"])

    # ---- groups
    g = dict(study["groups"])
    labels = []
    for kind, grp in zip(g["kind"], g["group"], strict=True):
        if kind == "census_region":
            labels.append(reg_names.get(int(grp), str(grp)))
        elif kind == "census_division":
            labels.append(div_names.get(int(grp), str(grp)))
        elif kind == "size_class":
            k = int(grp)
            labels.append(size_names[k] if k < len(size_names) else str(grp))
        elif kind == "growth_type_today":
            k = int(grp)
            labels.append(type_names[k] if k < len(type_names) else str(grp))
        else:
            labels.append(str(grp))
    keep = (
        "kind",
        "group",
        "holdout",
        "model",
        "windows",
        "covered",
        "coverage",
        "independent",
        "middle_error",
        "typical_miss",
        "width",
        "coverage_first",
        "width_first",
        "band",
        "band_first",
    )
    groups = _rows_columns(
        {k: g[k] for k in keep if k in g},
        {
            k: ed
            for k in (
                "coverage",
                "middle_error",
                "typical_miss",
                "width",
                "coverage_first",
                "width_first",
            )
        },
    )
    groups["label"] = labels

    # ---- explaining
    co = prod["coefficients"]
    coefficients = {
        "feature": co["feature"],
        "label": co["label"],
        "value": _rl(co["value"], ed),
        "sentence": co["sentence"],
    }
    importance = {
        m: {
            **{k: v[k] for k in ("feature", "label", "sentence")},
            "rise": _rl(v["rise"], 4),
            "sd": _rl(v["sd"], 4),
        }
        for m, v in (study.get("importance") or {}).items()
    }
    dependence = [
        {
            **{k: d[k] for k in ("feature", "label", "x_unit", "sentence")},
            "x": _rl(d["x"], 4),
            "x_shown": _rl(d["x_shown"], 3),
            "y": _rl(d["y"], rd),
        }
        for d in prod.get("dependence") or []
    ]
    types = doc["types"]
    gt = st["scoring"]["growth_types"]
    fits = dict(study["fits"])
    folds = {
        "inner": {
            "k": int(st["scoring"]["models"]["grid_choice"]["folds"]),
            "group": "state",
            "assign": str(st["scoring"]["models"]["grid_choice"]["assign"]),
        },
        "divisions": [{"id": k, "name": v} for k, v in sorted(div_names.items())],
        "named": {
            gid: {
                "label": spec.get("label"),
                **(
                    {"census_region": spec["census_region"]}
                    if "census_region" in spec
                    else {"states": list(spec.get("states") or [])}
                ),
            }
            for gid, spec in st["scoring"]["holdouts"]["named"]["groups"].items()
        },
        "origin_step": int(study.get("origin_step", 1)),
        "origins": [int(o) for o in study.get("origins") or []],
        "production": {
            "chosen": prod.get("chosen"),
            "training_rows": prod.get("training_rows"),
            "training_origins": prod.get("training_origins"),
        },
    }
    if not static:
        # The grid entry each fit chose: in the results file and the live reply; the static
        # file leaves it out for size (no screen reads it).
        folds["chosen"] = {
            k: fits[k]
            for k in (
                "origin",
                "holdout",
                "group",
                "poisson_penalty",
                "trees_entry",
                "training_rows",
            )
            if k in fits
        }
    target = list(edition["target_years"])
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "ok",
        "feeds_model": False,
        "badge": str(words["badge"]),
        "static": bool(static),
        "title": str(words["title"]),
        "first_line": str(words["first_line"]),
        "card_title": str(words["card_title"]),
        "unit": str(words["unit"]),
        "unit_short": str(words["unit_short"]),
        "target_label": str(words["target_label"]).format(first=target[0], last=target[1]),
        "edition": edition,
        "named_model": named,
        "named_model_text": f"{named_text} {reason}",
        "models": [{"id": m, "label": str(model_words[m])} for m in MODELS],
        "holdouts": [
            {
                "id": h,
                "label": str(hold_words[h]),
                **(
                    {"note": f"{words['named_note']} {words['holdout_note']}"}
                    if h in st["scoring"]["holdouts"]["named"]["groups"]
                    else {"note": str(words["holdout_note"])}
                    if h == "space_and_time"
                    else {}
                ),
            }
            for h in (
                "out_of_time",
                "space_and_time",
                *st["scoring"]["holdouts"]["named"]["groups"],
            )
        ],
        "states": states_cols,
        "divisions": {
            "id": sorted(div_names),
            "name": [div_names[k] for k in sorted(div_names)],
        },
        "counties": counties,
        "counties_meta": counties_meta,
        "classes": classes,
        "left_out": {
            "count": len(left),
            "fips": left["fips"].tolist(),
            "name": [str(x) if isinstance(x, str) else "" for x in left["name"]],
            "state": [str(x) if isinstance(x, str) else "" for x in left["state"]],
            "reason": left["reason"].tolist(),
            "reasons": {k: str(v) for k, v in st["scoring"]["counties"]["reasons"].items()},
            "other_codes": {"count": other_codes, "text": str(words["other_codes"])},
        },
        "first_registered": {
            "label": str(
                st["scoring"]["ranges"].get("first_registered_ranges", {}).get("label", "")
            ),
            "note": str(words["first_registered_note"]),
        },
        "holdout_note": str(words["holdout_note"]),
        "scores": {
            "rows": srows,
            "band": band,
            "verdicts": verdicts,
            "named": {"model": named, "reason": reason},
            "sentences": sentences,
            "band_text": str(words["band_text"]).format(lo=lo_pct, hi=hi_pct),
            "shipped_rule_note": str(words["shipped_rule_note"]),
        },
        "groups": groups,
        "coefficients": coefficients,
        "importance": importance,
        "dependence": dependence,
        "types": {
            "names": type_names,
            "count": list(types["counts"]),
            "centres": {
                "input": list(gt["inputs"]),
                "values": [_rl(c, 3) for c in types["centres"]],
            },
            "wcss": {"k": list(types["wcss"]["k"]), "value": _rl(types["wcss"]["value"], 1)},
            "note": str(words["types_note"]),
            "today_note": str(words["today_type_note"]),
        },
        "folds": folds,
        "beside": _beside(static_dir, county_states, left_by, total_by, target, words),
        "prereg": {
            "file": prereg.get("file"),
            "sha256": prereg.get("sha256"),
            "recorded_on": prereg.get("recorded_on"),
            "verified": bool(prereg.get("verified")),
            "outcomes_seen": prereg.get("outcomes_seen"),
        },
        # The outlines and centres come from the 2025 boundary file, which is not in the
        # source registry yet; no boundary source is named until it is.
        "sources": _sources(("bps_county_annual", "census_popest_county_components")),
        "limits": [str(x) for x in words["limits"]],
        "dropped": [],
    }
    return _fit_budget(_plain(payload), pay)


def _fit_budget(payload: dict[str, Any], pay: Mapping[str, Any]) -> dict[str, Any]:
    """Drop, in the fixed order, what does not fit the static budget; say what went."""
    raw_max, gz_max = int(pay["budget_raw_bytes"]), int(pay["budget_gzip_bytes"])
    level = int(pay["gzip_level"])
    for step in pay["drop_order"]:
        raw, gz = _measure(payload, raw_max, gz_max, level)
        if raw <= raw_max and gz <= gz_max:
            break
        if step == "dependence":
            payload["dependence"] = []
            payload["dropped"].append("dependence")
        elif step == "county_error_columns":
            for col in ("past_error", "past_covered"):
                payload["counties"].pop(col, None)
            payload["classes"].pop("past_error", None)
            payload["dropped"].append("county_error_columns")
    _measure(payload, raw_max, gz_max, level)
    return payload


def _measure(payload: dict[str, Any], raw_max: int, gz_max: int, level: int) -> tuple[int, int]:
    """Set ``payload["size"]`` to the reply's size with that block itself included.

    The block's own digits change the size, so it is measured again until it holds still
    (two or three rounds). The raw figure is then exactly the bytes the static file writes;
    the gzip figure is exact too, or, where compression swings between two values, the
    larger one (at most a few bytes over).
    """
    size = {"raw_bytes": 0, "gzip_bytes": 0, "raw_budget": raw_max, "gzip_budget": gz_max}

    for _ in range(10):
        payload["size"] = size
        raw, gz = payload_size(payload, level)
        if (raw, gz) == (size["raw_bytes"], size["gzip_bytes"]):
            break
        size = {**size, "raw_bytes": raw, "gzip_bytes": gz}
    else:
        # The compressed size can swing between two values with no exact value that holds;
        # then the larger is kept, so the stated gzip size is never under the file's.
        for d in range(0, 9):
            trial = {**size, "gzip_bytes": size["gzip_bytes"] + d}
            payload["size"] = trial
            if payload_size(payload, level)[1] <= trial["gzip_bytes"]:
                size = trial
                break
    payload["size"] = size
    return size["raw_bytes"], size["gzip_bytes"]


def write_static(
    out: Path | None = None, settings: Mapping[str, Any] | None = None, **kw: Any
) -> dict[str, Any]:
    """Save ``US/county_model.json`` for the static site; refuse if it is over budget or wordy."""
    st = dict(settings) if settings is not None else load_settings()
    target = Path(out) if out is not None else resolve(st["paths"]["static"], kw.get("root"))
    payload = build_payload(st, static=True, **kw)
    if payload.get("status") != "ok":
        return {"written": False, "message": payload.get("message"), "path": str(target)}
    hits = banned_words(payload)
    if hits:
        return {
            "written": False,
            "message": "banned words: " + "; ".join(hits[:5]),
            "path": str(target),
        }
    size = payload["size"]
    if size["raw_bytes"] > size["raw_budget"] or size["gzip_bytes"] > size["gzip_budget"]:
        return {"written": False, "message": f"over budget: {size}", "path": str(target)}
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    tmp.replace(target)
    return {"written": True, "path": str(target), **size}


def _stamp(*paths: Path) -> tuple[tuple[str, int, int], ...]:
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.exists())


@lru_cache(maxsize=4)
def _cached(stamp: tuple[Any, ...], root: str) -> dict[str, Any]:
    return build_payload(root=Path(root))


def live_payload(root: Path | None = None) -> dict[str, Any]:
    """The live app's reply: the same as the static file (without ``static``), rebuilt on change."""
    st = load_settings()
    base = root or ROOT
    paths = st["paths"]
    stamp = _stamp(
        resolve(paths["results"], base),
        resolve(paths["sidecar"], base) / "production.csv.gz",
        *sorted(resolve(paths["static_data"], base).glob("*/summary.json")),
    )
    return _cached(stamp, str(base))


@lru_cache(maxsize=2)
def _windows(path: str, stamp: tuple[Any, ...]) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"fips": str}, keep_default_na=False, na_values=[""])


def county_detail(fips: str, root: Path | None = None) -> dict[str, Any] | None:
    """One county's contributions, inputs and past windows (live app only); ``None`` if unknown."""
    st = load_settings()
    base = root or ROOT
    side = resolve(st["paths"]["sidecar"], base)
    prod_path = side / "production.csv.gz"
    if not prod_path.exists():
        return None
    df = pd.read_csv(prod_path, dtype={"fips": str}, keep_default_na=False, na_values=[""])
    row = df[df["fips"] == fips]
    if row.empty:
        return None
    r = row.iloc[0]
    fw = st.get("features_words") or {}
    k = 1
    contrib = []
    while f"contrib_{k}_feature" in r:
        fid = str(r[f"contrib_{k}_feature"])
        contrib.append(
            {
                "feature": fid,
                "label": str(fw.get(fid, {}).get("label", fid)),
                "value": _r(r[f"contrib_{k}_value"], 3),
            }
        )
        k += 1
    feats = {c[2:]: _r(r[c], 4) for c in df.columns if c.startswith("x_")}
    res = (
        yaml.safe_load(resolve(st["paths"]["results"], base).read_text(encoding="utf-8"))
        if resolve(st["paths"]["results"], base).exists()
        else {}
    )
    named = str(((res or {}).get("production") or {}).get("named_model", "poisson"))
    past: dict[str, list[Any]] = {
        "origin": [],
        "actual": [],
        "p10": [],
        "p50": [],
        "p90": [],
        "covered": [],
    }
    wpath = side / "windows.csv.gz"
    if wpath.exists():
        w = _windows(str(wpath), _stamp(wpath))
        w = w[
            (w["fips"] == fips) & (w["holdout"] == "out_of_time") & (w["model"] == named)
        ].sort_values("origin")
        rd = int(st["payload"]["rate_decimals"])
        past = {
            "origin": [int(x) for x in w["origin"]],
            "actual": _rl(w["actual"], rd),
            "p10": _rl(w["p10"], rd),
            "p50": _rl(w["estimate"], rd),
            "p90": _rl(w["p90"], rd),
            "covered": [
                bool(a >= lo and a <= hi)
                for a, lo, hi in zip(w["actual"], w["p10"], w["p90"], strict=True)
            ],
        }
    return _plain(
        {"fips": fips, "model": named, "contributions": contrib, "features": feats, "past": past}
    )
