"""Write the synthetic Testland projection fixture (tests/e2e/fixtures/projection/TL/ and TL-lean/).

A stand-in for the exporter's files (src/visionhousing/api/projection.py, ``ST/projection/``)
so the browser tests of the Projection layer can run before the Testland export carries them.
The shapes and field names follow the exporter; every value is made up. ``TL-lean/`` is the
same with the per-cell words left out, as the exporter writes a state short of room (NC).
The browser reads the fixture exactly as it reads the export: it selects and formats.
"""

# Exporter-shaped literals and display words (the minus sign is the exporter's own): long lines
# and the typographic minus are kept on purpose; the zips pair lists of equal length.
# ruff: noqa: E501, B905, RUF001, RUF007
from __future__ import annotations

import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
YEARS = [2027, 2028, 2029, 2030, 2031]
COUNTIES = ["99001", "99003", "99005", "99007"]
HU = {"99001": 30851, "99003": 18601, "99005": 16716, "99007": 9017}
BASE = {"99001": 160.0, "99003": 70.0, "99005": 55.0, "99007": 12.0}
RAMP = [0.2, 0.5, 0.8, 1.0, 1.0]
ADD = {
    "adu": {"99001": 40.0, "99003": 30.0, "99005": 10.0, "99007": 4.0},
    "fees": {"99001": 20.0, "99003": 12.0, "99005": 22.0, "99007": 3.0},
}
NAMES = {
    "baseline": "Today's pace",
    "adu": "Accessory dwelling units",
    "fees": "Development fee reduction",
}
BREAKS = {
    "per_1000": [1.0, 2.5, 5.0],
    "units": [25.0, 75.0, 150.0],
    "pct_baseline": [2.0, 5.0, 15.0],
}
STRONG, LEAN = 0.8, 0.6


def labels(b: list[float], pct: str = "") -> list[dict]:
    n = lambda v: f"{v:g}"  # noqa: E731
    out = (
        [f"under {n(b[0])}{pct}"]
        + [f"{n(lo)}{pct} to under {n(hi)}{pct}" for lo, hi in zip(b, b[1:])]
        + [f"{n(b[-1])}{pct} or more"]
    )
    return [{"id": f"q{i + 1}", "label": t} for i, t in enumerate(out)]


CLASSES = {
    "per_1000": labels(BREAKS["per_1000"]),
    "units": labels(BREAKS["units"]),
    "pct_baseline": labels(BREAKS["pct_baseline"], "%"),
    "diff": [
        {"id": "pd_b2", "label": "B adds more in at least 80% of paired draws"},
        {"id": "pd_b1", "label": "B adds more in over 60% of paired draws"},
        {"id": "pd_tie", "label": "Too close to call"},
        {"id": "pd_a1", "label": "A adds more in over 60% of paired draws"},
        {"id": "pd_a2", "label": "A adds more in at least 80% of paired draws"},
    ],
}


def r3(v: float) -> float:
    return round(v, 3)


def words(v: float) -> str:
    return f"{v:,.0f}" if v >= 1 else f"{v:.3g}"


def cls(v: float, unit: str = "per_1000") -> str:
    return "q" + str(1 + sum(v >= b for b in BREAKS[unit]))


def diff_class(a_more: float, b_more: float) -> str:
    if a_more >= STRONG:
        return "pd_a2"
    if b_more >= STRONG:
        return "pd_b2"
    if a_more > LEAN:
        return "pd_a1"
    if b_more > LEAN:
        return "pd_b1"
    return "pd_tie"


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ranks_of(series: dict) -> dict:
    """The exporter's `ranks` (server order: highest P50 first, ties by FIPS here; top/bottom five)."""
    out: dict = {}
    for skey, blk in series.items():
        for view in ("year", "cumulative"):
            for unit in ("units", "per_1000", "pct_baseline"):
                if unit == "pct_baseline":
                    if "pct_of_baseline" not in blk:
                        continue
                    grid = blk["pct_of_baseline"][view]
                else:
                    grid = blk[view]["p50" if unit == "units" else "per_1000"]
                orders = [
                    sorted(range(len(grid)), key=lambda i, h=h: (-grid[i][h], COUNTIES[i]))
                    for h in range(5)
                ]
                out.setdefault(skey, {}).setdefault(view, {})[unit] = {
                    "order": orders,
                    "count": [len(o) for o in orders],
                    "top": [[COUNTIES[i] for i in o[:5]] for o in orders],
                    "bottom": [[COUNTIES[i] for i in o[-5:][::-1]] for o in orders],
                    "title": unit,
                    "shown": {
                        "top": [
                            [f"{ordinal(r + 1)} of {len(o)}" for r in range(min(5, len(o)))]
                            for o in orders
                        ],
                        "bottom": [
                            [f"{ordinal(len(o) - r)} of {len(o)}" for r in range(min(5, len(o)))]
                            for o in orders
                        ],
                    },
                }
    return out


def cells(p50: list[list[float]]) -> dict:
    """Grids (rows = counties, cols = years) as the exporter's `_cells` writes them."""
    p10 = [[v * 0.45 for v in row] for row in p50]
    p90 = [[v * 1.9 for v in row] for row in p50]
    rate = [[1000 * v / HU[c] for v in row] for row, c in zip(p50, COUNTIES)]
    return {
        "p10": [[r3(v) for v in row] for row in p10],
        "p50": [[r3(v) for v in row] for row in p50],
        "p90": [[r3(v) for v in row] for row in p90],
        "per_1000": [[r3(v) for v in row] for row in rate],
        "class": [[cls(v) for v in row] for row in rate],
        "class_units": [[cls(v, "units") for v in row] for row in p50],
        "shown": {
            "units": [
                [f"{words(m)} ({words(a)} to {words(b)})" for m, a, b in zip(x, y, z)]
                for x, y, z in zip(p50, p10, p90)
            ],
            "per_1000": [[f"{v:.3g}" for v in row] for row in rate],
        },
    }


def state_rows(year: list[float]) -> dict:
    cum = [sum(year[: i + 1]) for i in range(len(year))]

    def rows(vals):
        return [
            {
                "year": y,
                "p10": r3(v * 0.6),
                "p50": r3(v),
                "p90": r3(v * 1.5),
                "shown": {
                    "p50": f"{v:,.0f} units",
                    "range": f"{v * 0.6:,.0f} units to {v * 1.5:,.0f} units",
                },
            }
            for y, v in zip(YEARS, vals)
        ]

    return {"year": rows(year), "cumulative": rows(cum)}


def block(label: str, per_year: dict[str, list[float]]) -> dict:
    grid = [per_year[c] for c in COUNTIES]
    cum = [[sum(row[: i + 1]) for i in range(5)] for row in grid]
    return {
        "label": label,
        "formula": "fixture",
        "cumulative_formula": "P10, P50, P90 over 2,000 seeded draws of each draw's running sum of the yearly values since 2027 (never a sum of yearly percentiles)",
        "assumption_ids": [],
        "source_ids": ["fixture"],
        "year": cells(grid),
        "cumulative": cells(cum),
        "state": state_rows([sum(g[h] for g in grid) for h in range(5)]),
    }


def scenario(key: str) -> dict:
    base = {c: [BASE[c]] * 5 for c in COUNTIES}
    series = {"baseline": block("baseline units", base)}
    if key != "baseline":
        added = {c: [ADD[key][c] * r for r in RAMP] for c in COUNTIES}
        total = {c: [b + a for b, a in zip(base[c], added[c])] for c in COUNTIES}
        series["added"] = block("units added", added)
        pct_y = [[r3(100 * a / BASE[c]) for a in added[c]] for c in COUNTIES]
        pct_c = [
            [r3(100 * sum(added[c][: i + 1]) / (BASE[c] * (i + 1))) for i in range(5)]
            for c in COUNTIES
        ]
        series["added"]["pct_of_baseline"] = {
            "unit": "%",
            "formula": "fixture",
            "year": pct_y,
            "cumulative": pct_c,
            "class": {
                "year": [[cls(v, "pct_baseline") for v in r] for r in pct_y],
                "cumulative": [[cls(v, "pct_baseline") for v in r] for r in pct_c],
            },
            "shown": {
                "year": [[f"{v:.3g}%" for v in r] for r in pct_y],
                "cumulative": [[f"{v:.3g}%" for v in r] for r in pct_c],
            },
        }
        series["total"] = block("total units", total)
    return {
        "schema": 1,
        "state": "TL",
        "scenario": key,
        "kind": "baseline" if key == "baseline" else "reform",
        "name": NAMES[key],
        "reforms": [] if key == "baseline" else [key],
        "run_id": f"TL/{key}/fixture/seed-0/draws-2000",
        "as_of": "2026-12-08",
        "seed": 0,
        "draws": 2000,
        "hashes": {"code": "fixture", "data": "fixture", "assumptions": "fixture"},
        "years": YEARS,
        "counties": COUNTIES,
        "housing_units": [HU[c] for c in COUNTIES],
        "unit": "units",
        "rate_unit": "per 1,000 homes",
        "lean": False,
        "rate_formula": "fixture",
        "classes": CLASSES,
        "class_breaks": BREAKS,
        "series": series,
        "ranks": ranks_of(series),
        "not_measured": {},
        "source_ids": ["fixture"],
        "note": (
            "The baseline keeps today's pace, so its yearly values do not change across the years; the change over "
            "time is the reform ramping up and law dates. 2026 is carried at today's pace and not counted."
        ),
    }


def signed(v: float) -> str:
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):,.0f} homes"


def pairs() -> dict:
    out = []
    for a, b in (("adu", "fees"), ("fees", "adu")):
        rows = []
        for c in COUNTIES:
            d = (ADD[a][c] - ADD[b][c]) * sum(RAMP)
            share = round(min(0.97, max(0.03, 0.5 + d / 200)), 4)
            rows.append(
                {
                    "fips": c,
                    "share": share,
                    "tie": 0.0,
                    "class": diff_class(share, round(1 - share, 4)),
                    "p10": r3(d - 60),
                    "p50": r3(d),
                    "p90": r3(d + 60),
                    "shown": {
                        "share": f"{share * 100:.0f}%",
                        "diff_p50": signed(d),
                        "diff_range": f"{signed(d - 60)[:-6]} to {signed(d + 60)}",
                    },
                }
            )
        share = 0.52 if a == "adu" else 0.48
        out.append(
            {
                "a": a,
                "b": b,
                "names": [NAMES[a], NAMES[b]],
                "paired": True,
                "state": {
                    "share": share,
                    "class": diff_class(share, 1 - share),
                    "se": 0.0112,
                    "tie": 0.0,
                    "p10": -300.0,
                    "p50": 20.0,
                    "p90": 340.0,
                    "shown": {
                        "share": f"{share * 100:.0f}%",
                        "diff_p50": "+20 homes",
                        "diff_range": "−300 to +340 homes",
                        "text": f"{NAMES[a]} adds more homes than {NAMES[b]} in about half of the draws.",
                    },
                },
                "counties": rows,
            }
        )
    return {
        "schema": 1,
        "state": "TL",
        "run_id": "TL/package/fixture/seed-0/draws-2000",
        "as_of": "2026-12-08",
        "seed": 0,
        "draws": 2000,
        "years": YEARS,
        "span": "2027-2031",
        "counties": COUNTIES,
        "reforms": ["adu", "fees"],
        "not_measured": {},
        "lean": False,
        "paired": True,
        "formula": "fixture",
        "classes": CLASSES["diff"],
        "pairs": out,
    }


def index() -> dict:
    return {
        "schema": 1,
        "state": "TL",
        "as_of": "2026-12-08",
        "seed": 0,
        "draws": 2000,
        "years": YEARS,
        "models": [
            {
                "key": k,
                "kind": "baseline" if k == "baseline" else "reform",
                "name": NAMES[k],
                "file": f"{k}.json",
            }
            for k in NAMES
        ],
        "views": {
            "baseline": "Today's pace",
            "with": "With {name}",
            "added": "Added by {name}",
            "difference": "{a} vs {b}",
        },
        "pairs": "pairs.json",
        "benchmarks_only": False,
        "starts": [
            {
                "reform": "adu",
                "ledger_id": "fixture.adu.start",
                "start_delay_years": 1.0,
                "year": 2028,
                "text": "starts 1 years after January 1, 2027",
            }
        ],
        "law_ticks": [
            {"provision_id": "tl.adu.2028", "effective_date": "2028-01-01", "year": 2028}
        ],
        "effective_rule": "fixture",
        "classes": CLASSES,
        "class_breaks": BREAKS,
        "rate_unit": "per 1,000 homes",
        "history": {"file": "permit-years.json", "carried_year": 2026},
        "note": "fixture",
        # Testland has no county back-test, as in the export (null hides the line).
        "backtest": None,
    }


def lean(body: dict) -> dict:
    """The same file as the exporter writes it for a state short of room: no per-cell words."""
    out = copy.deepcopy(body)
    out["lean"] = True
    if "backtest" in out:  # the lean fixture also tests the back-test line (a made-up block)
        out["backtest"] = {
            "cases": 10,
            "covered": 6,
            "coverage": 0.6,
            "independent": True,
            "rule": "fixture",
            "source": {"file": "fixture", "id": "fixture", "state": "TL", "block": "fixture"},
            "shown": "County ranges caught the real result in 6 of 10 test cases (fixture).",
            "label": "6 of 10",
        }
    for rk in out.get("ranks", {}).values():
        for view in rk.values():
            for entry in view.values():
                entry.pop("title", None)
                entry.pop("shown", None)
    for blk in out.get("series", {}).values():
        for part in ("year", "cumulative"):
            blk[part].pop("shown", None)
        blk.get("pct_of_baseline", {}).pop("shown", None)
    for pr in out.get("pairs", []) if isinstance(out.get("pairs"), list) else []:
        for row in pr["counties"]:
            row.pop("shown", None)
    return out


def main() -> None:
    files = {
        "index.json": index(),
        "pairs.json": pairs(),
        **{f"{k}.json": scenario(k) for k in NAMES},
    }
    for folder, change in (("TL", lambda b: b), ("TL-lean", lean)):
        (HERE / folder).mkdir(parents=True, exist_ok=True)
        for name, body in files.items():
            (HERE / folder / name).write_text(
                json.dumps(change(body), separators=(",", ":")) + "\n"
            )


if __name__ == "__main__":
    main()
