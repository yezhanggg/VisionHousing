"""Build the submission slide deck from the tool's own numbers.

The Challenge asks for a slide deck of at most 30 slides, as a PDF. This script writes it so
that it can be rebuilt whenever the numbers change:

1. It reads the tool's saved results (the static-site files in ``web/public/data``, which are
   the API's own replies saved by ``make export-static``) and, when an API address is given,
   asks the running tool (``make app``) for the cards the static files do not hold yet
   (evidence grades, the plausibility card, districts, the law timeline).
2. It writes one HTML page with every slide (``deck/VisionHousing_deck.html``) and a list of
   every number on the slides with the file or address it came from (``deck/numbers.json``).
3. It prints the page to PDF with headless Chromium (``deck/VisionHousing_deck.pdf``), one
   16:9 slide per page, and checks the page count is at most 30.

No number on a slide is typed here. Each one is read from an engine reply and only formatted
(rounded, given a thousands separator). A slide whose numbers come from a saved run made
before the final export carries a footer that says so. Words that are not numbers (titles,
plain explanations) live in this file so the team can edit them.

Usage::

    uv run python scripts/build_deck.py                          # PA, saved files only
    uv run python scripts/build_deck.py --api http://127.0.0.1:8000
    uv run python scripts/build_deck.py --state TL --data /tmp/site/data --out /tmp/deck
    uv run python scripts/build_deck.py --screens --api http://127.0.0.1:8000

``--screens`` first photographs the running tool (``make app``) at 1920 x 1080 with headless
Chromium: six views, saved as JPEG pictures in ``deck/screens/``. The interface slide shows
two other pictures in the same folder, ``interface-desktop.png`` (the left and right panels)
and ``interface-phone.png``; without both it shows the six views in a 2 x 3 grid, and without
those short text cards (a fresh checkout, the Testland test). The pictures show the tool's own
screens, so every number in them is the tool's own text; they are as current as the run the
tool was serving when they were taken.

Two slides read published documents rather than runs: "How we checked the evidence" counts
the rows of ``docs/evidence/register.csv``, and the model-comparison slide reads the second
study's section of ``docs/methods/robust_forecast_study.md``. Without them each shows a short
pending note. Speaker notes (``Deck.add(notes=...)``) are kept in the HTML, hidden, and in
numbers.json; they are words only.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import html
import io
import json
import math
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
# The one display rule (three significant figures, homes written whole) lives in the
# explanation layer; the deck calls it so a slide prints the same text as the screens.
from visionhousing.explain.numbers import count, num  # noqa: E402

DEFAULT_DATA = ROOT / "web" / "public" / "data"
RESTATEMENT = ROOT / "docs" / "restatement_2026-12.json"
REGISTER = ROOT / "docs" / "evidence" / "register.csv"
STUDY = ROOT / "docs" / "methods" / "robust_forecast_study.md"
DEFAULT_OUT = ROOT / "deck"
TOKENS_CSS = ROOT / "web" / "css" / "tokens.css"
API = "/api/v1"
MAX_SLIDES = 30
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
PDF_NAME = "VisionHousing_deck.pdf"
HTML_NAME = "VisionHousing_deck.html"
NUMBERS_NAME = "numbers.json"
SCREENS_NAME = "screens"
SCREEN_SIZE = {"width": 1920, "height": 1080}
SCREEN_MAX_BYTES = 400_000
SCREEN_QUALITY = 85
GPU_ARGS = ["--use-angle=metal", "--enable-gpu"]


@dataclass(frozen=True)
class Screen:
    """One view of the running tool to photograph for the deck.

    ``route`` is the address after ``#/`` with ``{st}`` and ``{county}`` filled in. ``step``
    names an extra action after the page settles: ``"3d"`` presses the camera's 3D switch,
    ``"law"`` picks "What the law changes" in the Map section's "Colour by", ``"why"``
    presses the Why view's "Drivers and limits" jump link in the Results panel, ``"people"``
    opens the county section's full detail ("Expand") on the Answer and scrolls it to its
    People section.
    ``tries`` is how many times the view is opened before giving up: the tool stops waiting
    for a long run after a set time but keeps working on it, so asking again picks the
    finished run up.
    """

    name: str
    route: str
    caption: str
    step: str = ""
    tries: int = 3


SCREENS: tuple[Screen, ...] = (
    Screen("state-five", "state?v=1&s={st}", "Answer: the five proposals, one press each"),
    Screen("reform-decision", "reform/adu?v=1&s={st}&r=adu", "Why: the decision, step by step"),
    Screen("reform-law", "reform/adu?v=1&s={st}&r=adu", "Map: what the law changes", "law"),
    Screen("reform-why", "reform/adu?v=1&s={st}&r=adu", "Why: the drivers and limits", "why"),
    Screen(
        "place-profile",
        "state?v=1&s={st}&r=adu&c={county}",
        "Answer: one county's profile",
        "people",
    ),
    Screen("compare", "compare?v=1&s={st}", "Compare: each reform alone and together", tries=10),
)
"""The six pictures follow the five-minute path of the Part C layout: the five proposals,
the decision, the law map, the drivers and limits, a place, and Compare."""

# A caller answers (method, path, body) with (status, reply bytes), like the exporter's.
Caller = Callable[[str, str, Any], tuple[int, bytes]]


# --------------------------------------------------------------------------- formatting


def _paired_lead(run: dict[str, Any], key: str) -> str:
    """The first sentence of the server's paired sentence for one reform.

    The engine picks it from the ratio of relative widths
    (``readouts.relative_width_ratio``; ``explain.readouts``), so the deck never types
    whether the reform's effect is more or less uncertain than the future level.
    """
    ro = ((run.get("explanation") or {}).get("readouts") or {}).get(key) or {}
    text = ((ro.get("paired") or {}).get("text") or "").strip()
    if not text:
        return ""
    head, dot, _ = text.partition(". ")
    return head + "." if dot else text


def _leads_html(leads: list[tuple[str, str]]) -> str:
    """One server lead when every reform shares it, else one per reform."""
    if not leads:
        return ""
    if len({lead for _, lead in leads}) == 1:
        return " " + esc(leads[0][1])
    return " " + " ".join(f"{esc(t)}: {esc(lead)}" for t, lead in leads)


def esc(text: Any) -> str:
    """HTML-escape any value as text."""
    return html.escape(str(text), quote=True)


def _missing(x: Any) -> bool:
    return x is None or (isinstance(x, float) and not math.isfinite(x))


def homes(x: float | None) -> str:
    """A count of homes for a slide, by the one display rule (``explain.numbers.count``).

    Three significant figures, written whole from 1 up (``141,659.9`` -> ``142,000``,
    ``84.2`` -> ``84``), so a slide prints the same text as the screens and the brief.
    """
    if _missing(x):
        return "-"
    return count(float(x))


def pct(x: float | None) -> str:
    """A percent of the baseline (already in percent units) at three significant figures."""
    if _missing(x):
        return "-"
    return f"{num(float(x))}%"


def share(x: float | None) -> str:
    """A share of cases or draws (0 to 1) as a whole percent (their own rule, not three figures)."""
    if _missing(x):
        return "-"
    return f"{100 * x:.0f}%"


def rec_share(x: float | None) -> str:
    """A share that is an engine record (0 to 1), as a percent at three significant figures."""
    if _missing(x):
        return "-"
    return f"{num(100 * float(x))}%"


def money(x: float | None) -> str:
    """Dollars at three significant figures (``$36.4 million``, ``$530,000``)."""
    if _missing(x):
        return "-"
    for size, word in ((1e9, "billion"), (1e6, "million")):
        if abs(x) >= size:
            return f"${num(x / size)} {word}"
    return "$" + num(float(x))


def span(r: dict[str, Any] | None, fmt: Callable[[float], str] = homes) -> str:
    """``P10 to P90`` of a record."""
    if not r or r.get("p10") is None:
        return "-"
    return f"{fmt(r['p10'])} to {fmt(r['p90'])}"


# --------------------------------------------------------------------------- data access


def unpack(value: Any) -> Any:
    """Undo the static exporter's string pooling (``$packed`` files)."""
    if isinstance(value, dict) and value.get("$packed") == 1:
        sys.path.insert(0, str(ROOT / "src"))
        from visionhousing.export_static import unpack as _unpack

        return _unpack(value)
    return value


def read_file(path: Path) -> Any:
    """One saved static-site file, unpacked (also a file that uses its state's shared pool)."""
    sys.path.insert(0, str(ROOT / "src"))
    from visionhousing.export_static import read_saved

    return read_saved(path)


def http_caller(base: str, timeout: float = 180.0, retries: int = 6) -> Caller:
    """A caller for a running tool at ``base`` (waits and retries while it says it is busy)."""

    def call(method: str, path: str, body: Any = None) -> tuple[int, bytes]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        for attempt in range(retries):
            req = urllib.request.Request(  # noqa: S310 - a local address given by the user
                base.rstrip("/") + path,
                data=data,
                method=method,
                headers={"content-type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                    return resp.status, resp.read()
            except urllib.error.HTTPError as err:
                # 503: busy; 504: a long run continues on the server, ask again to pick it up.
                if err.code in (503, 504) and attempt < retries - 1:
                    time.sleep(15)
                    continue
                return err.code, err.read()
            except (urllib.error.URLError, TimeoutError, OSError):
                return 0, b""
        return 0, b""

    return call


@dataclass
class Got:
    """One reply and where it came from (shown in the slide footer and in numbers.json)."""

    value: Any
    source: str
    pending: bool = False


@dataclass
class Data:
    """Reads saved files first, then (if given) asks the running tool."""

    data_dir: Path
    state: str
    api: Caller | None = None
    heavy: bool = False
    today: str = field(default_factory=lambda: dt.date.today().isoformat())
    restatement: Path = RESTATEMENT
    register: Path = REGISTER
    study: Path = STUDY

    def doc(self, path: Path) -> Got | None:
        """A published document's text (the evidence register, a methods page), or None."""
        path = Path(path)
        if not path.is_file():
            return None
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = path.name
        return Got(path.read_text(encoding="utf-8"), rel)

    def restated(self) -> Got | None:
        """The restatement table (old edition against this one), or None when absent."""
        path = Path(self.restatement)
        if not path.is_file():
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        try:
            rel = path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            rel = path.name
        return Got(value, f"{rel} (published {value.get('published_on', '?')})")

    def _label(self, path: Path) -> str:
        try:
            rel = path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            rel = f"{self.data_dir.name}/{path.relative_to(self.data_dir).as_posix()}"
        saved = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
        return f"{rel} (saved {saved})"

    def saved(self, rel: str) -> Got | None:
        """A saved static-site file under the data folder, or None."""
        path = self.data_dir / rel
        if not path.is_file():
            return None
        value = read_file(path)
        is_run = "/runs/" in f"/{rel}" or "/compare/" in f"/{rel}"
        pending = is_run and isinstance(value, dict) and not value.get("as_of")
        return Got(value, self._label(path), pending)

    def live(self, method: str, path: str, body: Any = None) -> Got | None:
        """A reply from the running tool, or None when there is no tool or it refused."""
        if self.api is None:
            return None
        status, data = self.api(method, API + path, body)
        if status != 200 or not data:
            return None
        try:
            value = json.loads(data)
        except ValueError:
            return None
        return Got(value, f"{method} {API}{path.split('?')[0]} (live, {self.today})")

    def either(self, rels: Iterable[str], path: str) -> Got | None:
        """The first saved file that exists, else the live reply."""
        for rel in rels:
            got = self.saved(rel)
            if got is not None:
                return got
        return self.live("GET", path)

    def comparisons(self) -> Got | None:
        """Dials and data ablation: a saved file, else (only if allowed) the live reply.

        The live reply is a heavy job on a large state, so it is asked for only when
        ``heavy`` is set (``--comparisons``).
        """
        for rel in (f"{self.state}/comparisons.json", f"{self.state}/comparisons/all.json"):
            got = self.saved(rel)
            if got is not None:
                return got
        # The exporter saves one file per part (ST/comparisons/<part>.json, each {part: ...}).
        parts = [self.saved(f"{self.state}/comparisons/{p}.json") for p in ("dials", "ablation")]
        if all(parts):
            merged: dict[str, Any] = {}
            for got in parts:
                merged.update(got.value)
            return Got(merged, " + ".join(g.source for g in parts))
        if not self.heavy:
            return None
        return self.live("GET", f"/states/{self.state}/comparisons?part=dials,ablation")

    def run(self, key: str, state: str | None = None) -> Got | None:
        """One default run (``baseline``, a reform key or ``package``), saved or live."""
        st = state or self.state
        got = self.saved(f"{st}/runs/{key}.json")
        if got is not None:
            return got
        reforms = [] if key == "baseline" else list(BENCHMARKS) if key == "package" else [key]
        body = {"state": st, "reforms": reforms, "drivers": len(reforms) == 1}
        return self.live("POST", "/run", body)


# --------------------------------------------------------------------------- deck model


@dataclass
class Number:
    """One number on a slide and its source."""

    slide: int
    shown: str
    what: str
    source: str
    ref: str = ""


@dataclass
class Slide:
    """One slide: words, an optional chart (inline SVG) and the files its numbers came from."""

    kicker: str
    title: str
    body: str
    sources: list[str] = field(default_factory=list)
    pending: bool = False
    kind: str = "content"
    stamp: str = ""
    notes: str = ""


class Deck:
    """Collects slides and the number ledger."""

    def __init__(self) -> None:
        self.slides: list[Slide] = []
        self.numbers: list[Number] = []
        self._src: list[str] = []
        self._pending = False
        self._stamp = ""

    def use(self, got: Got | None) -> Any:
        """Note a reply as a source of the slide being built; return its value."""
        if got is None:
            return None
        if got.source not in self._src:
            self._src.append(got.source)
        self._pending = self._pending or got.pending
        return got.value

    def n(self, shown: str, what: str, got: Got | None, ref: str = "") -> str:
        """Record a number shown on the slide being built; return it HTML-escaped."""
        self.use(got)
        self.numbers.append(
            Number(len(self.slides) + 1, shown, what, got.source if got else "", ref)
        )
        return esc(shown)

    def stamp(self, run: dict[str, Any] | None, got: Got | None) -> None:
        """Put a run's frozen date and fingerprints in the footer of the slide being built.

        The date is the run's own ``as_of`` (law and data are read as of that day); the seed,
        draws and the code, data and assumptions hashes are the run's own ``explanation.stamp``
        (else ``hashes``). Each value is listed in numbers.json like any other number.
        """
        run = run or {}
        st = (run.get("explanation") or {}).get("stamp") or {}
        hashes = {**(run.get("hashes") or {}), **{k: st[k] for k in st if k in _HASH_KEYS}}
        parts = []
        if run.get("as_of"):
            parts.append("Law and data frozen " + self.n(str(run["as_of"]), "frozen date", got))
        seed, draws = st.get("seed", run.get("seed")), st.get("draws", run.get("draws"))
        if seed is not None and draws:
            parts.append(
                f"seed {self.n(str(seed), 'seed', got)}, "
                f"{self.n(f'{int(draws):,}', 'draws', got)} draws"
            )
        for k in _HASH_KEYS:
            if hashes.get(k):
                parts.append(f"{k} {self.n(str(hashes[k])[:8], f'{k} hash', got)}")
        self._stamp = " · ".join(parts)

    def add(
        self, kicker: str, title: str, body: str, kind: str = "content", notes: str = ""
    ) -> None:
        """Close the slide being built. ``notes`` are speaker notes (words only, not shown)."""
        self.slides.append(
            Slide(kicker, title, body, self._src, self._pending, kind, self._stamp, notes)
        )
        self._src, self._pending, self._stamp = [], False, ""


_HASH_KEYS = ("code", "data", "assumptions")
"""The three run fingerprints a reform slide's footer prints (first eight characters)."""


# --------------------------------------------------------------------------- charts (SVG)


def range_chart(rows: list[tuple[str, dict[str, Any] | None, str]], width: int = 500) -> str:
    """Horizontal range bars (P10 to P90, a tick at P50) on one shared scale.

    Args:
        rows: (label, record with p10/p50/p90, text shown at the right).
        width: Width of the bar area in pixels.
    """
    good = [r for _, r, _ in rows if r and r.get("p90") is not None]
    hi = max([r["p90"] for r in good] + [1.0])
    lo = min([r["p10"] for r in good] + [0.0])
    # The label column widens for a long label (about 10 px a character at the label size),
    # so no label runs under its bar.
    longest = max((len(str(label)) for label, _, _ in rows), default=0)
    row_h, label_w, text_w = 50, max(320, 10 * longest + 20), 330
    total_w = label_w + width + text_w
    out = [f'<svg class="chart" viewBox="0 0 {total_w} {row_h * len(rows) + 10}" role="img">']
    for i, (label, r, text) in enumerate(rows):
        y = i * row_h + 8
        out.append(f'<text x="0" y="{y + 26}" class="c-label">{esc(label)}</text>')
        out.append(
            f'<rect x="{label_w}" y="{y + 12}" width="{width}" height="18" rx="9" class="c-track"/>'
        )
        if r and r.get("p90") is not None:

            def at(v: float) -> float:
                return label_w + width * (v - lo) / ((hi - lo) or 1)

            a, b, m = at(r["p10"]), at(r["p90"]), at(r["p50"])
            out.append(
                f'<rect x="{a:.1f}" y="{y + 12}" width="{max(b - a, 4):.1f}" height="18" rx="9" '
                'class="c-band"/>'
            )
            out.append(f'<rect x="{m - 2:.1f}" y="{y + 6}" width="4" height="30" class="c-mid"/>')
        out.append(
            f'<text x="{label_w + width + 16}" y="{y + 27}" class="c-value">{esc(text)}</text>'
        )
    out.append("</svg>")
    return "".join(out)


def tornado(items: list[dict[str, Any]], center: float | None) -> str:
    """The top drivers as a small tornado: each input's low-to-high swing in added homes."""
    if not items:
        return ""
    vals = [v for x in items for v in (x["total_low"], x["total_high"])]
    vals.append(center or 0.0)
    lo, hi = min(0.0, *vals), max(vals)

    def at(v: float) -> float:
        return 100 * (v - lo) / ((hi - lo) or 1)

    rows = []
    for x in items:
        a, b = sorted((at(x["total_low"]), at(x["total_high"])))
        mid = (
            "" if center is None else f'<span class="t-mid" style="left:{at(center):.1f}%"></span>'
        )
        rows.append(
            f'<div class="t-row"><div class="t-label">{esc(x["label"])}</div>'
            f'<div class="t-track"><span class="t-band" style="left:{a:.1f}%;width:'
            f'{max(b - a, 0.6):.1f}%"></span>{mid}</div>'
            f'<div class="t-ends"><span>{esc(homes(x["total_low"]))} at its low value</span>'
            f"<span>{esc(homes(x['total_high']))} at its high value</span></div></div>"
        )
    return '<div class="tornado">' + "".join(rows) + "</div>"


def bars(rows: list[tuple[str, float, str]], target: float | None = None) -> str:
    """Simple horizontal bars for shares (0 to 1), with an optional target line."""
    row_h, label_w, width, text_w = 44, 260, 380, 360
    out = [f'<svg class="chart" viewBox="0 0 {label_w + width + text_w} {row_h * len(rows) + 30}">']
    for i, (label, v, text) in enumerate(rows):
        y = i * row_h + 4
        out.append(f'<text x="0" y="{y + 24}" class="c-label">{esc(label)}</text>')
        out.append(f'<rect x="{label_w}" y="{y + 8}" width="{width}" height="22" class="c-track"/>')
        out.append(
            f'<rect x="{label_w}" y="{y + 8}" width="{width * max(0.0, min(v, 1.0)):.1f}" '
            'height="22" class="c-band"/>'
        )
        out.append(
            f'<text x="{label_w + width + 14}" y="{y + 25}" class="c-value-sm">{esc(text)}</text>'
        )
    if target is not None:
        x = label_w + width * target
        out.append(
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{row_h * len(rows) + 8}" '
            'class="c-target"/>'
        )
    out.append("</svg>")
    return "".join(out)


def county_map(outlines: dict[str, Any], classes: dict[str, str]) -> str:
    """County outlines shaded by the map's class (little / some / a lot), projected flat."""
    feats = outlines.get("features") or []
    pts = [
        p
        for f in feats
        for poly in _polys(f.get("geometry") or {})
        for ring in poly[:1]
        for p in ring
    ]
    if not pts:
        return ""
    lat0 = sum(p[1] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))
    xs = [p[0] * k for p in pts]
    ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = 640.0, 640.0 * (y1 - y0) / ((x1 - x0) or 1)
    if h > 420:
        w, h = w * 420 / h, 420.0
    s = w / ((x1 - x0) or 1)
    out = [f'<svg class="chart map" viewBox="0 0 {w:.0f} {h:.0f}" role="img">']
    for f in feats:
        cls = classes.get(f["properties"].get("geoid"), "none")
        d = ""
        for poly in _polys(f["geometry"]):
            for ring in poly[:1]:
                d += (
                    "M"
                    + "L".join(f"{(p[0] * k - x0) * s:.1f},{(y1 - p[1]) * s:.1f}" for p in ring)
                    + "Z"
                )
        out.append(f'<path d="{d}" class="m-{esc(cls)}"/>')
    out.append("</svg>")
    return "".join(out)


def quintile_classes(
    values: dict[str, float | None],
) -> tuple[dict[str, str], list[tuple[float, float]]]:
    """Put counties in five equal-count groups by value (for shading only).

    Returns:
        County id to ``q1``..``q5`` (``none`` without a value), and each group's lowest and
        highest value, for the legend.
    """
    ranked = sorted((v, k) for k, v in values.items() if v is not None)
    out = {k: "none" for k, v in values.items() if v is None}
    groups: list[list[float]] = [[] for _ in range(5)]
    for i, (v, k) in enumerate(ranked):
        g = min(4, i * 5 // max(len(ranked), 1))
        out[k] = f"q{g + 1}"
        groups[g].append(v)
    return out, [(min(g), max(g)) for g in groups if g]


def _polys(geom: dict[str, Any]) -> list[Any]:
    if geom.get("type") == "Polygon":
        return [geom["coordinates"]]
    if geom.get("type") == "MultiPolygon":
        return list(geom["coordinates"])
    return []


# --------------------------------------------------------------------------- slide builders


def _state_name(data: Data) -> str:
    got = data.saved(f"{data.state}/summary.json")
    if got:
        return got.value.get("name", data.state)
    live = data.live("GET", f"/states/{data.state}/summary")
    return live.value.get("name", data.state) if live else data.state


def _pending_box(text: str) -> str:
    return f'<p class="pending-box">{esc(text)}</p>'


def _limits(run: dict[str, Any] | None, key: str, k: int = 3) -> list[str]:
    lim = ((run or {}).get("explanation") or {}).get("limits") or {}
    entry = lim.get(key) or (lim.get("reforms") or {}).get(key) or {}
    return [x["text"] for x in entry.get("items", [])[:k]]


def _ul(items: Iterable[str], cls: str = "bullets") -> str:
    return f'<ul class="{cls}">' + "".join(f"<li>{esc(t)}</li>" for t in items) + "</ul>"


def _reform_title(run: dict[str, Any] | None, key: str) -> str:
    rr = ((run or {}).get("reform_results") or {}).get(key) or {}
    return rr.get("title") or key


ANSWERS = ("The question", "The answer", "Where and why", "How sure", "Use it")
"""The five answers, in the order every screen, export and document gives them."""


def kick(n: int, extra: str = "") -> str:
    """A slide's kicker: the answer it belongs to (``2 · The answer``), plus an optional tail."""
    return f"{n} · {ANSWERS[n - 1]}" + (f" ({extra})" if extra else "")


def build_slides(data: Data, deck: Deck, screens: Path | None = None) -> None:
    """Add every slide, in the five-answer order. ``screens`` is the folder of tool pictures.

    1 The question (slides 3-6), 2 The answer (7-13), 3 Where and why (14-17), 4 How sure
    (18-25), 5 Use it (26-29), between a title and the user with the five-answer map at the
    front and the credits at the end: 30 slides, the cap.
    """
    st = data.state
    name = _state_name(data)
    base_got = data.run("baseline")
    base_run = base_got.value if base_got else None
    runs = {k: data.run(k) for k in (*BENCHMARKS, "package")}
    expl = (base_run or {}).get("explanation") or {}
    span_years = expl.get("span") or ""

    # 1. Title
    deck.add(
        "VisionHousing",
        "How many more homes would a rule change get permitted?",
        '<p class="lead">VisionHousing tells a state housing analyst how many more homes a rule '
        "change would likely get permitted over five years, where, why, how sure we are, and "
        "what would change that answer.</p>"
        '<p class="sub">Open source. Every number traceable. Apache-2.0.</p>',
        kind="title",
    )

    # 2. The user and the five answers they need (one slide)
    deck.use(base_got)
    answer_rows = [
        (
            "Which rule, which state, what is counted (homes authorized by building permits, "
            f"{span_years}), what current law already allows, and the date the law and data "
            "were frozen",
            "The left panel, beside the Answer tab",
        ),
        (
            "Homes added: the likely range, the middle, the share of the baseline, and each year",
            "Answer or Why tab, first line of the Results panel",
        ),
        (
            "Which counties gain, the step that stops most homes, and the input that moves the "
            "answer most",
            "Answer tab, on the map and in a county opened on it (where); Why tab, Drivers and "
            "limits, and Steps under Expand (why)",
        ),
        (
            "The evidence grade, how often past ranges caught the real result, what is team "
            "judgement, and which input could flip the order of the reforms",
            "The grade chip beside each headline range; the Methods page",
        ),
        (
            "A brief, a hearing brief, a CSV table, slides and a share link, all from the same "
            "dated run",
            "Share and export, on every screen",
        ),
    ]
    deck.add(
        "The user",
        "A state analyst needs five answers, on one screen",
        '<div class="tight"><div class="two user">'
        "<div><h3>Who, and the question they bring</h3>"
        + _ul(
            [
                "A state policy analyst or legislative staffer, not a modeller.",
                "A bill would allow backyard homes, small apartment buildings or fewer parking "
                "minimums: how many more homes, and where?",
            ]
        )
        + "</div><div><h3>What they must defend</h3>"
        + _ul(
            [
                "A defensible range, the main reasons and the limits, not a single number.",
                "The work shown, for colleagues who will question it.",
            ]
        )
        + "</div></div>"
        "<table><tr><th>Answer</th><th>What you learn</th>"
        "<th>Where it lives in the tool</th></tr>"
        + "".join(
            f"<tr><td><b>{i + 1} · {esc(ANSWERS[i])}</b></td>"
            f"<td>{esc(a)}</td><td>{esc(b)}</td></tr>"
            for i, (a, b) in enumerate(answer_rows)
        )
        + '</table><p class="note">Every surface reads one dated run. This deck follows the '
        "same order.</p></div>",
    )

    # 3. Outcome
    rc = data.either([f"{st}/report-card.json"], f"/report-card?state={st}")
    rcv = deck.use(rc) or {}
    permits = next((i for i in rcv.get("inputs", []) if i.get("id") == "permits"), {})
    deck.use(base_got)
    vint = permits.get("vintage", "")
    deck.add(
        kick(1),
        "We count homes authorized by building permits over five years",
        '<div class="two"><div>'
        f'<p class="big">{deck.n(span_years, "five-year window", base_got, "explanation.span")}'
        '</p><p class="stat-label">the five-year window</p>'
        + _ul(
            [
                "Outcome: housing units authorized by building permits, summed over five years.",
                "Source: the Census Bureau's Building Permits Survey, every county, every year.",
                "ADUs: the headline counts what the permit survey counts; other scopes are "
                "shown beside it, never as the headline.",
            ]
        )
        + "</div><div><h3>Why permits</h3>"
        + _ul(
            [
                "Published for every county in every state, the same way, with years of history.",
                "Out within months, so the baseline can be checked against what happened.",
                "A permit is the step a reform changes first. Not every permit becomes a home; "
                "we say so.",
            ]
        )
        + (
            f'<p class="note">Permit files used: {deck.n(vint, "permit vintage", rc)}</p>'
            if vint
            else ""
        )
        + "</div></div>",
    )

    # 4. Current law and the bills that did not pass
    _law_slide(data, deck, st, runs)

    # 5. The five reforms, as the Challenge defines them
    titles = {
        k: (
            (((runs[k].value if runs[k] else {}) or {}).get("reform_results") or {}).get(k) or {}
        ).get("title", k)
        for k in BENCHMARKS
    }
    for k in BENCHMARKS:
        deck.use(runs[k])
    deck.add(
        kick(1),
        "Five reforms, exactly as the Challenge defines them",
        '<ol class="steps">'
        f"<li><b>{esc(titles['adu'])}.</b> An ADU on lots with a single-family home; detached "
        "and semi-detached ADUs allowed; no extra parking.</li>"
        f"<li><b>{esc(titles['missing_middle'])}.</b> Small buildings of several homes on lots now "
        "limited to a single home; low-rise.</li>"
        f"<li><b>{esc(titles['tod'])}.</b> More height or floor area near major transit stops; "
        "the stop and the distance are defined and justified.</li>"
        f"<li><b>{esc(titles['parking'])}.</b> Residential parking minimums removed; we say what "
        "parking builders still provide.</li>"
        f"<li><b>{esc(titles['fees'])}.</b> The Challenge's fee cut across every fee "
        "category, from its assumed fee total per home.</li></ol>"
        '<p class="note">Each reform has one headline. Variants (other scopes, take-up fitted '
        "to real places) sit under each answer, one click away, never as the headline.</p>",
    )

    # 6. Data
    states = data.live("GET", "/states") or data.saved("states.json")
    sv = deck.use(states) or {}
    st_names = [s.get("name", s.get("code")) for s in sv.get("states", [])]
    prov = data.either([f"{st}/provenance.json"], f"/provenance?state={st}")
    pv = deck.use(prov) or {}
    tiers: dict[int, int] = {}
    for s in pv.get("sources", []):
        tiers[s.get("tier", 0)] = tiers.get(s.get("tier", 0), 0) + 1
    counts = rcv.get("counts") or {}
    tier_rows = [(f"Tier {t}: {TIER_WORDS.get(t, 'other')}", tiers[t]) for t in sorted(tiers)]
    tier_html = "".join(
        f"<li>{esc(t)}: <b>{deck.n(str(c), f'{st} sources at this tier', prov)}</b> "
        f"source{'s' if c != 1 else ''}</li>"
        for t, c in tier_rows
        if c
    )
    deck.add(
        kick(1),
        "Public data only, fetched by one script",
        '<div class="two"><div>'
        "<h3>States the same code runs</h3>"
        + _ul(st_names or ["-"], "bullets cols2")
        + '<p class="note">Testland is a small synthetic state for the tests; it needs no '
        "download.</p></div><div>"
        f'<h3>{esc(name)}: sources by data tier</h3><ul class="bullets">{tier_html}</ul>'
        + (
            '<p class="note">Report card: '
            f"{deck.n(str(counts.get('used', '-')), 'inputs used', rc)} "
            f"inputs used, {deck.n(str(counts.get('assumed', '-')), 'inputs assumed', rc)} set by "
            "assumption, "
            f"{deck.n(str(counts.get('missing', '-')), 'inputs missing', rc)} missing.</p>"
            if counts
            else ""
        )
        + '<p class="note"><code>make data STATE=PA</code> downloads and checks every file '
        "(SHA-256); none is stored in the repository.</p></div></div>",
    )

    # 7. Baseline and the contest
    val = data.either([f"{st}/validation.json"], f"/validation?state={st}")
    vv = deck.use(val) or {}
    b = (base_run or {}).get("baseline")
    deck.use(base_got)
    # The screens' own plain rule names (validation contest view), never the rule ids.
    rule_names = {
        str(r.get("rule")): str(r.get("name"))
        for r in (vv.get("contest_view") or {}).get("rules") or []
        if r.get("name")
    }
    rows = "".join(
        _contest_row(r, deck, val, rule_names)
        for r in sorted(
            vv.get("rows", []),
            key=lambda r: (not r.get("chosen"), r.get("median_abs_log_ratio") or 9.0),
        )[:5]
    )
    card = data.saved(f"{st}/baseline-card.json")
    card_rows = {r["id"]: r for r in ((deck.use(card) or {}).get("view") or {}).get("rows", [])}
    card_html = "".join(
        f'<p class="note"><b>{esc(card_rows[i]["label"])}:</b> '
        f"{deck.n(card_rows[i]['text'], f'baseline card: {i}', card)}</p>"
        for i in ("reconciliation", "baseline_bridge_nowcast_2026")
        if i in card_rows
    )
    deck.add(
        kick(2),
        f"With no reform, {name} would likely permit",
        '<div class="two"><div>'
        f'<p class="big">{deck.n(span(b), "baseline range", base_got, "baseline")}</p>'
        f'<p class="stat-label">homes, {esc(span_years)} (middle '
        f"{deck.n(homes((b or {}).get('p50')), 'baseline middle', base_got, 'baseline.p50')})</p>"
        f"<p>{deck.n(str(len(vv.get('rows', []))), 'rules in the contest', val)} simple rules were "
        "tried on every past five-year window. The winner has the smallest typical miss; its "
        "ranges are built from its own past misses. The five best are shown.</p>"
        + card_html
        + "</div><div>"
        "<table><tr><th>Rule</th><th>Past cases</th><th>Typical miss</th>"
        f"<th>County ranges caught the real total</th></tr>{rows}</table>"
        '<p class="note">Typical miss = median |log(actual / projected)|. A P10-P90 range aims '
        "to catch about 8 in 10.</p></div></div>",
    )

    # 8. Overview of the five reforms, and why all five is not their sum
    over_rows = []
    leads: list[tuple[str, str]] = []
    for k in (*BENCHMARKS, "package"):
        g = runs[k]
        rv = deck.use(g)
        if not rv:
            continue
        if k == "package":
            rec, pc, title = (
                rv["package"]["combined"],
                rv["package"].get("pct_change"),
                "All five together",
            )
        else:
            rr = rv["reform_results"][k]
            rec, pc, title = rr["added"], rr.get("pct_change"), rr["title"]
            if rr.get("shown") is False:
                text = deck.n(not_measured_word(rv, k), f"{k} not measured", g)
                over_rows.append((title, None, html.unescape(text)))
                continue
        text = (
            MEASURED_ZERO
            if k != "package" and measured_zero(rr)
            else f"{span(rec)}  ({span(pc, pct)})"
        )
        deck.n(text, f"added homes, {k}", g, "added")
        over_rows.append((title, rec, text))
        if k != "package":
            lead = _paired_lead(rv, k)
            if lead:
                leads.append((title, lead))
    # Why "all five together" is not the sum: the package run's own steps, on one line.
    pk = runs["package"]
    pv_ = deck.use(pk)
    steps_w = ((pv_ or {}).get("explanation") or {}).get("waterfall") or {}
    steps_txt = " · ".join(
        f"{esc(s_['label']['text'])}: "
        + deck.n(span({q: s_.get(q) for q in ("p10", "p50", "p90")}), s_["label"]["text"], pk)
        for s_ in steps_w.get("steps", [])
    )
    add_up = (
        '<div class="addup"><h3>Reforms do not simply add up</h3><p class="note">'
        + steps_txt
        + ". "
        + esc(" ".join(_limits(pv_, "package", 2)))
        + "</p></div>"
        if steps_txt
        else ""
    )
    deck.add(
        kick(2),
        f"Homes added by each reform in {name}, {span_years}",
        f'<div class="chart-wide">{range_chart(over_rows)}</div>'
        '<p class="note">Bar = likely range (P10 to P90); tick = middle (P50). In brackets: the '
        f"same as a share of the baseline.{_leads_html(leads)}</p>" + add_up,
    )

    # 9-13. One slide per reform
    alt = data.either([f"{st}/alternatives.json"], f"/states/{st}/alternatives")
    for k in BENCHMARKS:
        _reform_slide(data, deck, k, runs[k], span_years, alt)

    # 14. Where: all five together, county by county
    mp = data.saved(f"{st}/maps/package.json")
    ol = data.saved(f"{st}/outlines.json")
    mv, ov = deck.use(mp), deck.use(ol)
    dist = data.live("GET", f"/states/{st}/districts")
    dv = deck.use(dist) if dist else None
    if mv and ov:
        classes, edges = quintile_classes(
            {c["fips"]: (c.get("change") or {}).get("p50") for c in mv.get("counties", [])}
        )
        top = sorted(mv["counties"], key=lambda c: -(c.get("added") or {}).get("p50", 0))[:5]
        legend = "".join(
            f'<li><span class="sw m-q{i + 1}"></span>{esc(pct(lo))} to {esc(pct(hi))}</li>'
            for i, (lo, hi) in enumerate(edges)
        )
        top_rows = "".join(
            f"<li>{esc(c['name'])}: {deck.n(span(c['added']), 'county added', mp)}</li>"
            for c in top
        )
        dist_line = (
            f'<p class="note">{deck.n(str(dv.get("district_count")), "districts", dist)} '
            "state House districts each get a one-page brief, built from county weights.</p>"
            if dv
            else ""
        )
        where_body = (
            f'<div class="two map-two"><div>{county_map(ov, classes)}'
            f'<ul class="legend">{legend}</ul></div><div>'
            f'<h3>Most added homes (likely range)</h3><ul class="bullets">{top_rows}</ul>'
            '<p class="note">Shading: added homes as a share of the county\'s own baseline '
            "(middle estimate), in five equal-count groups of counties.</p>"
            f"{dist_line}</div></div>"
        )
    else:
        where_body = _pending_box("The county map appears here once it is exported.")
    deck.add(kick(3), "All five together, county by county", where_body)

    # 15. Five years, county by county (the projection export)
    _projection_slide(data, deck, st, ov)

    # 16. Why: the step that stops most homes, and the input that moves it
    _why_slide(data, deck, st, runs)

    # 17. Cost per added home (fees) and what-ifs
    _cost_slide(data, deck, st, runs)

    # 18. Evidence grades
    _grades_slide(data, deck, st)

    # 19. How the evidence was checked (the public evidence register)
    _register_slide(data, deck)

    # 20. Honest back-test by place
    bp = vv.get("by_place") or {}
    pick = [
        g
        for g in bp.get("groups", [])
        if g.get("dimension") in ("named", "size_class") and g.get("group") != "rest of the state"
    ]
    chart = bars(
        [
            (
                g["group"] if g["dimension"] == "named" else g["group"].capitalize() + " counties",
                g["coverage"],
                f"{g.get('caught_text', '')} · {g.get('error_text', '')}",
            )
            for g in pick
            if g.get("coverage") is not None
        ],
        target=0.8,
    )
    deck.use(val)
    for g in pick:
        deck.n(g.get("caught_text", ""), f"back-test coverage, {g['group']}", val)
    rel_lines = [
        f'<p class="note">{deck.n(t, "reliability line", val, "reliability")}</p>'
        for t in reliability_lines(vv)
    ]
    rel_html = (
        '<div class="two tight rel">' + "".join(f"<div>{x}</div>" for x in rel_lines) + "</div>"
        if rel_lines
        else ""
    )
    deck.add(
        kick(4),
        "Where the baseline has missed, we say so by name",
        rel_html
        + "<h3>County ranges by place: share caught, and the typical error</h3>"
        + f'<div class="chart-wide chart-short">{chart}</div>'
        + (f'<p class="callout">{esc(bp["limits"])}</p>' if bp.get("limits") else ""),
    )

    # 21. Validation and the national county model (one slide)
    _validation_slide(data, deck, st)

    # 22. The registered model comparison
    _study_slide(data, deck)

    # 23. ADUs or fees first? The near tie
    _near_tie_slide(data, deck, st)

    # 24. Sparse data
    _sparse_slide(data, deck, runs, name)

    # 25. Limits
    deck.use(base_got)
    deck.add(
        kick(4),
        "What these estimates cannot tell you",
        _ul(_limits(base_run, "general", 6) or ["-"], "bullets big-bullets"),
    )

    # 26. The interface (pictures of the two panels), share and export
    shots = interface_files(screens)
    deck.add(
        kick(5),
        "Question on the left, answer on the right"
        if shots
        else "Share and export: one run, five outputs",
        _interface_body(shots) if shots else _usability_body(screens),
    )

    # 27. Transparency and replicability
    _working_slide(data, deck, st, runs)

    # 28. Old against new (the restatement table)
    _restatement_slide(data, deck, st, {**runs, "baseline": base_got})

    # 29. Next: two steps per reform and two for every scenario, in two columns.
    def group(heading: str) -> str:
        return f'<div class="next-group"><h3>{esc(heading)}</h3>{_ul(NEXT_STEPS[heading])}</div>'

    deck.add(
        kick(5),
        "Where the tool goes from here",
        '<div class="two next">'
        f"<div>{''.join(group(h) for h in NEXT_LEFT)}</div>"
        f"<div>{''.join(group(h) for h in NEXT_STEPS if h not in NEXT_LEFT)}</div>"
        "</div>",
    )

    # 30. Credits
    deck.add(
        "Thank you",
        "VisionHousing",
        '<p class="lead">Built for the Housing Data and Technology Innovation Challenge.</p>'
        '<p class="sub">Team lead: Ye Zhang. Public data from the U.S. Census Bureau, HUD, '
        "state agencies and local governments; see DATA_PROVENANCE.md. Code under Apache-2.0.</p>",
        kind="title",
    )


NEXT_STEPS: dict[str, list[str]] = {
    "ADUs": [
        "Sample representative town codes and eligible lots to estimate Pennsylvania\u2019s "
        "already-legal ADU share.",
        "Collect applications, permits and certificates of occupancy by ADU type to bound take-up.",
    ],
    "Missing middle": [
        "Read representative town zoning and parcel records to replace the statewide "
        "single-family-only share.",
        "Check rental and for-sale prototypes against local lot sizes, permits and sales.",
    ],
    "Transit-oriented density": [
        "Add regional construction costs and station-area rents, then validate feasibility "
        "against local apartment permits.",
        "Track funded openings by year and compare planned service with operating schedules.",
    ],
    "Parking reduction": [
        "Sample approved plans for required and supplied stalls by building type, "
        "affordability, and transit access.",
        "Compare lender requirements and local construction costs for surface and structured "
        "parking.",
    ],
    "Fee reduction": [
        "Itemize official local planning, review, building, impact, and utility fees by "
        "prototype and jurisdiction.",
        "Track grants, tax credits, vouchers, and loans separately with eligibility, budgets, "
        "timing, and stacking rules.",
    ],
    "Cross-scenario improvements": [
        "Label every input as local evidence, official law, transferred data, judgment, or "
        "not measured.",
        "Check county coverage across nonoverlapping periods and report how much independent "
        "history exists.",
    ],
}
"""The Next slide's improvement steps: two per reform and two for every scenario, as the
team wrote them (words only, no numbers)."""

NEXT_LEFT = ("ADUs", "Fee reduction", "Cross-scenario improvements")
"""The groups in the Next slide's first column; the other three fill the second."""


TIER_WORDS = {
    0: "national public data",
    1: "statewide layers",
    2: "local parcel, permit or zoning data",
}
"""Each data tier in a few words, as the glossary defines it (docs/glossary.md, "Tier")."""


def _law_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """Current law (the law timeline) and the bills scored as what-ifs, with their status.

    A bill's status line is the law record's own text (``ST/implementation.json``,
    ``line``), so a bill that did not pass says so in the record's words.
    """
    imp = data.either([f"{st}/implementation.json"], f"/implementation/{st}")
    iv = deck.use(imp) or {}
    status = {r.get("provision_id"): r for r in iv.get("rows", [])}
    in_force = [r for r in iv.get("rows", []) if r.get("level") != "state"][:3]
    lines = [f"{r.get('citation', '')}: {r.get('line', '')}" for r in in_force]
    for t in lines:
        deck.n(t, "law timeline row", imp)
    bills = [(k, data.run(k)) for k in ("pa_hb2186", "pa_sb1346")]
    bills = [(k, g) for k, g in bills if g]
    right = ""
    if bills:
        rows_b = []
        adu = runs["adu"]
        if adu:
            rec = deck.use(adu)["reform_results"]["adu"]["added"]
            rows_b.append(("ADU benchmark", rec, deck.n(span(rec), "ADU added", adu)))
        items = []
        for k, g in bills:
            rr = deck.use(g)["reform_results"][k]
            label = rr["title"].split(":")[0]
            rows_b.append((label, rr["added"], deck.n(span(rr["added"]), k, g)))
            row = status.get(k) or {}
            word = row.get("line") or "Did not pass"
            items.append(f"<li><b>{esc(rr['title'])}</b>. {deck.n(word, f'{k} status', imp)}</li>")
        bg = data.saved(f"{st}/adu-budget-grid.json")
        right = (
            "<h3>Bills scored as what-ifs</h3>"
            f'<div class="chart-wide">{_chart_of(rows_b)}</div>'
            f'<ul class="bullets">{"".join(items)}</ul>'
            '<p class="note">A bill that is not law never changes the baseline; it is scored '
            "only in its own run, as if it passed as written.</p>"
            + budget_note((deck.use(bg) or {}).get("view") or {}, deck, bg)
        )
    deck.add(
        kick(1),
        "Current law: what is already allowed, and since when",
        '<div class="two tight"><div><h3>Local rules read, with their status</h3>'
        + (_ul(lines) if lines else _pending_box("Timeline not in this build."))
        + "<p>Local rules read from ordinances switch the funnel to the real legal status. "
        'Where no rule is read, the status is unknown, not "no rule".</p></div><div>'
        + (right or _pending_box("No bill runs in this build."))
        + "</div></div>",
    )


def _reform_slide(
    data: Data, deck: Deck, k: str, g: Got | None, span_years: str, alt: Got | None
) -> None:
    """One reform in five short parts: answer, why, how sure (drivers), limits, variants."""
    kicker = kick(2, f"reform {BENCHMARKS.index(k) + 1} of 5")
    rv = deck.use(g)
    if not rv:
        deck.add(kicker, k, _pending_box("No saved run for this reform yet."))
        return
    rr = rv["reform_results"][k]
    deck.stamp(rv, g)
    if rr.get("shown") is False:
        # Not measured in this state: the record's own words, never a range of zeros.
        deck.add(
            kicker,
            f"{rr['title']}: {not_measured_word(rv, k)}",
            '<p class="big">'
            + deck.n(not_measured_word(rv, k), f"{k} not measured", g)
            + "</p>"
            + f"<p>{deck.n(_not_measured_text(rr), f'{k} not measured reason', g)}</p>",
        )
        return
    e = rv.get("explanation") or {}
    verdict = ((e.get("verdicts") or {}).get(k) or {}).get("word", "")
    drv = (e.get("drivers") or {}).get(k) or {}
    items = drv.get("items", [])[:3]
    top = items[0]["text"]["text"] if items else ""
    for x in items:
        deck.n(f"{homes(x['total_low'])} / {homes(x['total_high'])}", f"driver {x['parameter']}", g)
    lim = _limits(rv, k, 2)
    head = (rr.get("accounting") or {}).get("headline") or {}
    comp = ((rr.get("accounting") or {}).get("records") or {}).get("comparable")
    scope_html = ""
    if head.get("scope") and head.get("is_comparable") is False and comp:
        scope_html = (
            f'<p class="note">The headline counts {esc(head["scope"])}. Census-comparable '
            f"(survey definition): {deck.n(span(comp), f'comparable {k}', g)} (middle "
            f"{deck.n(homes(comp.get('p50')), f'comparable middle {k}', g)}).</p>"
        )
    part = (((deck.use(alt) if alt else None) or {}).get("reforms") or {}).get(k)
    variants = ""
    if part:
        s = part["summary"]
        # A table built while the reform was not measured (``headline.hidden``) names no
        # swing: its rows hold no figure to compare (an older table's text may still hold one).
        swing = (
            f"{not_measured_word(rv, k)} statewide, so no swing is named"
            if (part.get("headline") or {}).get("hidden")
            else s["widest_text"]
        )
        variants = (
            f'<p class="note"><b>Variants:</b> {deck.n(s["count_text"], f"{k} alternatives", alt)}'
            f". {deck.n(swing, f'{k} widest swing', alt)}.</p>"
        )
    zero = measured_zero(rr)
    big = MEASURED_ZERO if zero else span(rr["added"])
    deck.add(
        kicker,
        rr["title"] + (f": {verdict}" if verdict else ""),
        '<div class="two"><div>'
        f'<p class="big">{deck.n(big, f"added homes {k}", g, "added")}</p>'
        + (
            f'<p class="stat-label">more homes, {esc(span_years)}: measured, and it adds none</p>'
            if zero
            else f'<p class="stat-label">more homes, {esc(span_years)} (middle '
            f"{deck.n(homes(rr['added'].get('p50')), f'middle {k}', g)}); "
            f"{deck.n(span(rr.get('pct_change'), pct), f'share of baseline {k}', g)}"
            " of the baseline</p>"
        )
        + scope_html
        + _gross_net_html(rr, k, deck, g)
        + f"<h3>Top driver</h3><p>{deck.n(top, f'top driver {k}', g)}</p>"
        "<h3>What it cannot tell you</h3>"
        + _ul(lim)
        + "</div><div><h3>Sensitivity: added homes as each input moves low to high</h3>"
        + tornado(items, drv.get("central_total"))
        + '<p class="note">Each input moves alone from its low to its high value '
        "(Assumption Ledger); the others stay central. Tick = all inputs central.</p>"
        + variants
        + "</div></div>",
    )


def not_measured_word(run: dict[str, Any] | None, k: str) -> str:
    """The word a reform shows where it is not measured (``status_views.<k>.not_shown``)."""
    view = ((run or {}).get("status_views") or {}).get(k) or {}
    return str(view.get("not_shown") or view.get("hidden_word") or "Not measured")


def _not_measured_text(rr: dict[str, Any]) -> str:
    """The record's own sentence on why a reform is not measured, or ``-``."""
    return str((rr.get("not_measured") or {}).get("text") or "-")


MEASURED_ZERO = "0 (measured)"
"""A reform measured and found to add no homes (``shown: true``, likely range 0 to 0)."""


def measured_zero(rr: dict[str, Any] | None) -> bool:
    """True when the record is shown (measured) and its P10, P50 and P90 all print as 0.

    It is the record's own ``shown`` flag that decides, never a state: a measured zero prints
    :data:`MEASURED_ZERO`, a reform not measured prints its word, so the two are never confused.
    """
    rec = (rr or {}).get("added") or {}
    vals = [rec.get(q) for q in ("p10", "p50", "p90")]
    if (rr or {}).get("shown") is not True or any(_missing(v) for v in vals):
        return False
    return all(homes(v) == "0" for v in vals)


def reform_cell(run: dict[str, Any] | None, k: str, fmt: Callable[..., str] | None = None) -> str:
    """A reform's added-homes range for a table cell; "Not measured" when it is not shown.

    A reform whose record says ``shown: false`` (for example transit-oriented density where
    too few stops have measured service) prints the record's own word, never ``0 to 0``; a
    reform measured as adding none prints ``0 (measured)``.
    """
    rr = ((run or {}).get("reform_results") or {}).get(k) or {}
    if not rr:
        return "-"
    if rr.get("shown") is False:
        return not_measured_word(run, k)
    if measured_zero(rr):
        return MEASURED_ZERO
    return (fmt or span)(rr.get("added"))


def _gross_net_html(rr: dict[str, Any], k: str, deck: Deck, g: Got | None) -> str:
    """Homes authorized and homes net of those removed, side by side (``gross_net``).

    Shown only where the reform removes homes (``gross_net.removed`` above zero at P90,
    as missing middle does when it rebuilds a lot), so a reader sees both counts together.
    """
    gn = rr.get("gross_net") or {}
    auth, net, removed = gn.get("authorized"), gn.get("net_stock"), gn.get("removed")
    if not (auth and net and removed) or not (removed.get("p90") or 0) > 0:
        return ""
    return (
        '<p class="note"><b>Authorized and net:</b> '
        f"{deck.n(homes(auth.get('p50')), f'{k} authorized middle', g, 'gross_net.authorized')}"
        f" homes authorized ({deck.n(span(auth), f'{k} authorized', g, 'gross_net.authorized')}"
        f"); {deck.n(homes(net.get('p50')), f'{k} net middle', g, 'gross_net.net_stock')} net "
        f"of homes removed ({deck.n(span(net), f'{k} net', g, 'gross_net.net_stock')}); "
        f"middle of homes removed: "
        f"{deck.n(homes(removed.get('p50')), f'{k} removed middle', g, 'gross_net.removed')}."
        "</p>"
    )


def _projection_slide(data: Data, deck: Deck, st: str, outlines: Any) -> None:
    """Five years, county by county: the projection export's map at three years.

    Three small maps (first, middle and last year) of the homes all five reforms add so far,
    per 1,000 homes, in the export's own fixed classes, above the statewide year-by-year
    line. Every number and class is the export's (``ST/projection/package.json``); without
    it the slide shows the deck's usual pending box.
    """
    idx = data.saved(f"{st}/projection/index.json")
    got = data.saved(f"{st}/projection/package.json")
    title = "Five years, county by county"
    pv = deck.use(got) if got else None
    deck.use(idx)
    if not pv or not outlines:
        deck.add(kick(3), title, _pending_box("Appears once the projection export exists."))
        return
    years = list(pv.get("years") or [])
    added = (pv.get("series") or {}).get("added") or {}
    cum = added.get("cumulative") or {}
    fips = list(pv.get("counties") or [])
    picks = [i for i in (0, len(years) // 2, len(years) - 1) if 0 <= i < len(years)]
    labels = {c["id"]: c["label"] for c in (pv.get("classes") or {}).get("per_1000", [])}
    maps = []
    for i in picks:
        classes = {f: (cum.get("class") or [])[j][i] for j, f in enumerate(fips)}
        maps.append(
            f"<figure>{county_map(outlines, classes)}<figcaption>"
            f"{deck.n(str(years[i]), 'projection year', got, 'years')}</figcaption></figure>"
        )
    legend = "".join(
        f'<li><span class="sw m-{esc(cid)}"></span>{esc(lab)}</li>' for cid, lab in labels.items()
    )
    state_rows = ((added.get("state") or {}).get("year")) or []
    base_rows = (((pv.get("series") or {}).get("baseline") or {}).get("state") or {}).get(
        "year"
    ) or []
    base_by = {r["year"]: r for r in base_rows}
    line_rows = "".join(
        f"<tr><td>{deck.n(str(r['year']), 'projection year', got)}</td>"
        f"<td>{deck.n(_shown_range(base_by.get(r['year'])), 'baseline year range', got)}</td>"
        f"<td>{deck.n(_shown_range(r), 'added year range', got, 'series.added.state.year')}"
        "</td></tr>"
        for r in state_rows
    )
    total = ((added.get("state") or {}).get("cumulative") or [{}])[-1]
    deck.add(
        kick(3),
        title,
        '<div class="tight"><div class="proj3">' + "".join(maps) + "</div>"
        f'<ul class="legend">{legend}</ul>'
        f'<p class="note">Shading: homes all five reforms add so far, per 1,000 homes '
        f"(middle estimate), the same fixed classes in every year. Five-year total: "
        f"{deck.n((total.get('shown') or {}).get('range', '-'), 'added cumulative range', got)}"
        ".</p>"
        "<table><tr><th>Year</th><th>Baseline, statewide</th><th>Added by all five</th></tr>"
        f"{line_rows}</table>"
        '<p class="note">The baseline keeps today\'s pace; the change you see is the reform '
        "ramping up.</p></div>",
    )


def _shown_range(row: dict[str, Any] | None) -> str:
    """The export's own shown likely range of one year row (``shown.range``), or ``-``."""
    return str(((row or {}).get("shown") or {}).get("range") or "-")


def _why_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """The funnel of the reform that leads the ranking, and the inputs behind its spread.

    The lead is the first reform in the saved ranking's order (``ST/comparisons/ranking.json``);
    the funnel steps and the uncertainty shares are that run's own records.
    """
    rk = data.saved(f"{st}/comparisons/ranking.json")
    rkv = ((deck.use(rk) if rk else None) or {}).get("ranking") or {}
    order = ((rkv.get("benchmark") or {}).get("order")) or list(BENCHMARKS)
    lead = order[0] if order and order[0] in BENCHMARKS else BENCHMARKS[0]
    g = runs[lead]
    rv = deck.use(g) or {}
    e = rv.get("explanation") or {}
    fun = ((e.get("funnels") or {}).get(lead) or {}).get("steps") or []
    title = ((rv.get("reform_results") or {}).get(lead) or {}).get("title", lead)
    steps = []
    for s in fun[:6]:
        shown = s.get("shown") or {}
        val = shown.get("value") or shown.get("range") or shown.get("p50") or ""
        if not val:
            continue
        steps.append(
            f"<li><b>{esc(s['label']['text'])}:</b> "
            f"{deck.n(val, f'funnel {lead} step', g, s.get('ref', ''))}</li>"
        )
    nar = ((e.get("narrowing") or {}).get(lead) or {}).get("items") or []
    nar_rows = [
        (
            x["label"],
            x["share"],
            deck.n(rec_share(x["share"]), f"variance share {x['parameter']}", g),
        )
        for x in nar[:4]
        if x.get("share") is not None
    ]
    draws = (rv.get("draws")) or None
    deck.add(
        kick(3),
        "Why: the step that stops most homes, and the input that moves it",
        '<div class="two tight"><div>'
        f"<h3>{esc(title)}: the funnel, step by step</h3>"
        + (f'<ol class="steps">{"".join(steps)}</ol>' if steps else _pending_box("No funnel."))
        + '<p class="note">Method: a back-tested baseline; a funnel per reform; paired Monte '
        "Carlo ("
        + (deck.n(f"{draws:,}", "draws per run", g, "draws") if draws else "many")
        + " futures shared by baseline and reform); ranges P10 to P90.</p></div><div>"
        "<h3>Where the spread comes from</h3>"
        + (
            '<ul class="bullets">'
            + "".join(f"<li>{esc(lab)}: <b>{t}</b></li>" for lab, _, t in nar_rows)
            + "</ul>"
            if nar_rows
            else _pending_box("Appears once the run is exported.")
        )
        + '<p class="note">Share of the spread that would go away if that input were known '
        "exactly, from the same draws.</p></div></div>",
    )


def _cost_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """Cost per added home (fees) and the what-if dials."""
    fg = runs["fees"]
    fv = deck.use(fg) or {}
    ro = ((fv.get("reform_results") or {}).get("fees") or {}).get("readouts") or {}
    if not ro.get("cost_per_added_home"):
        # The saved fee run predates the readouts: ask the running tool, if there is one.
        live = data.live("POST", "/run", {"state": st, "reforms": ["fees"], "explain": False})
        lro = (((live.value if live else {}).get("reform_results") or {}).get("fees") or {}).get(
            "readouts"
        ) or {}
        if lro.get("cost_per_added_home"):
            fg, ro = live, lro
    cost = ro.get("cost_per_added_home")
    rev = ro.get("revenue_given_up")
    to_added = ro.get("share_to_added_homes")
    comps = data.comparisons()
    cv = deck.use(comps) if comps else None
    if cost:
        body = (
            '<div class="two"><div>'
            '<p class="big-sm">'
            f"{deck.n(span(cost, money), 'cost per added home', fg, 'readouts.cost_per_added')}"
            "</p>"
            '<p class="stat-label">fee revenue given up per extra home</p>'
            + (
                f"<p>Revenue given up: {deck.n(span(rev, money), 'revenue given up', fg)}. "
                if rev
                else "<p>"
            )
            + (
                "Only "
                f"{deck.n(span(to_added, rec_share), 'share to added homes', fg)} of it reaches "
                "homes that would not have been built anyway.</p>"
                if to_added
                else "</p>"
            )
            + "</div><div>"
        )
    else:
        body = (
            '<div class="two"><div>'
            + _pending_box(
                "The cost per added home is worked out per draw by the engine; the saved fee run "
                "predates it. It appears here after the final export (make export-static)."
            )
            + "<p>A fee cut applies to every permitted home, not only the extra ones. So most "
            "of the revenue given up goes to homes that would be built anyway.</p></div><div>"
        )
    if cv:
        body += "<h3>What-ifs</h3>" + _what_ifs(cv, deck, comps)
    else:
        body += (
            "<h3>What-ifs</h3>"
            + _ul(
                [
                    "Policy dials: try the fee cut at other levels and see where it flattens.",
                    "Two-input matrix: take-up against construction cost.",
                    "Target seeker: what would it take to reach a goal?",
                ]
            )
            + _pending_box("Dial results appear here once they are exported.")
        )
    deck.add(kick(3), "A fee cut has a price per extra home", body + "</div></div>")


GRADE_NAMES = {
    "baseline": "Baseline",
    "adu": "ADUs",
    "missing_middle": "Missing middle",
    "tod": "Transit-oriented density",
    "parking": "Parking",
    "fees": "Fees",
}


def _grades_slide(data: Data, deck: Deck, st: str) -> None:
    """One evidence grade beside every number, and how much rests on team judgement."""
    grades = []
    grade_note = ""
    for k in ("baseline", *BENCHMARKS):
        g = data.either(
            [f"{st}/grades/{k}.json"], f"/grades/{st}?r={k}" if k != "baseline" else f"/grades/{st}"
        )
        gv = deck.use(g) if g else None
        one = ((gv or {}).get("grades") or {}).get(k)
        if gv and gv.get("note") and not grade_note:
            grade_note = deck.n(str(gv["note"]), "grade meaning", g, "note")
        if one:
            grades.append((k, deck.n(one["grade"], f"grade {k}", g)))
    led = data.either([f"{st}/ledger.json"], f"/ledger?state={st}")
    lv = deck.use(led) or {}
    kinds: dict[str, int] = {}
    for p in lv.get("parameters", []):
        kinds[p.get("kind", "?")] = kinds.get(p.get("kind", "?"), 0) + 1
    kind_line = ", ".join(
        f"{deck.n(str(v), f'ledger {k}', led)} {esc(k)}" for k, v in sorted(kinds.items())
    )
    # Parameters whose source list is empty, counted in the same file.
    bare = sum(1 for p in lv.get("parameters", []) if not p.get("source"))
    bare_line = (
        f" {deck.n(str(bare), 'ledger parameters with no source', led)} of them have no "
        "source attached yet."
        if lv.get("parameters")
        else ""
    )
    left = (
        "<table>"
        + "".join(
            f'<tr><td>{esc(GRADE_NAMES[k])}</td><td class="grade">{g}</td></tr>' for k, g in grades
        )
        + "</table>"
        if grades
        else _pending_box("Evidence grades appear here once they are exported.")
    )
    deck.add(
        kick(4),
        "One evidence grade beside every number",
        f'<div class="two"><div><h3>Grades, {esc(st)}</h3>{left}</div><div>'
        "<h3>What a grade means</h3>"
        f"<p>{grade_note or '-'}</p>"
        "<h3>What is team judgement</h3>"
        f"<p>{deck.n(str(lv.get('count', '-')), 'ledger parameters', led)} parameters in the "
        f"Assumption Ledger, each with a low, central and high value and its kind: {kind_line}."
        f"{bare_line}</p></div></div>",
    )


ADU_FEES_NOTE = (
    "Speaker note: the ADUs-or-fees line follows the current saved runs. A correction to the "
    "construction cost of an ADU is under review; if it is adopted, this line changes, and the "
    "deck is rebuilt from the new runs before it is presented."
)
"""Speaker note on every slide that states which of ADUs and fees adds more (words only)."""


def _near_tie_slide(data: Data, deck: Deck, st: str) -> None:
    """ADUs or fees first? The engine's own near-tie sentence and the switch point.

    Both sentences are the saved ranking's (``ST/comparisons/ranking.json``): the pair
    sentence (share of paired draws and its Monte Carlo standard error) and the first flip
    point (the input value where the order switches). Nothing is typed here.
    """
    got = data.saved(f"{st}/comparisons/ranking.json")
    rv = ((deck.use(got) if got else None) or {}).get("ranking") or {}
    pair = next(
        (p for p in rv.get("pairs") or [] if {p.get("higher"), p.get("lower")} == {"adu", "fees"}),
        None,
    )
    flips = [
        f
        for f in rv.get("flip_points") or []
        if {f.get("leader"), f.get("other")} == {"adu", "fees"}
    ]
    if not pair:
        deck.add(
            kick(4),
            "ADUs or fees first?",
            _pending_box("Appears once the ranking export exists."),
        )
        return
    tie = pair.get("text", "").startswith("Too close to call")
    flip_html = "".join(
        "<li>"
        + deck.n(f["text"], f"switch point {f['parameter']}", got, "ranking.flip_points")
        + "</li>"
        for f in flips[:3]
    )
    deck.add(
        kick(4),
        "ADUs or fees first? Too close to call" if tie else "ADUs or fees first?",
        f'<p class="callout">{deck.n(pair["text"], "ADU vs fees pair", got, "ranking.pairs")}</p>'
        '<div class="two tight"><div><h3>The input that decides it</h3>'
        + (f'<ul class="bullets">{flip_html}</ul>' if flip_html else "<p>-</p>")
        + "</div><div><h3>How often the order moves</h3>"
        f"<p>{deck.n(rv.get('headline', ''), 'ranking headline', got, 'ranking.headline')}</p>"
        '<p class="note">Read the two reforms as a tie at the middle: pick between them on '
        "the input above, not on the middle estimate.</p></div></div>",
        notes=ADU_FEES_NOTE,
    )


def _working_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """Every number shows its working, from one command (transparency and replicability)."""
    adu = runs["adu"]
    av = deck.use(adu) or {}
    formula = (
        ((av.get("reform_results") or {}).get("adu") or {}).get("added", {}).get("formula", "")
    )
    rep = data.live("GET", f"/reproduce?id={st}:adu:reform_results.adu.added")
    rv_ = deck.use(rep) if rep else None
    cmd = (rv_ or {}).get("command") or ""
    short_formula = formula[:260] + ("..." if len(formula) > 260 else "")
    stamp = ((av.get("explanation") or {}).get("stamp")) or {}
    receipt = cmd or (
        f"seed {stamp.get('seed')}, {int(stamp.get('draws') or 0):,} draws; "
        f"code {str(stamp.get('code', ''))[:8]}, data {str(stamp.get('data', ''))[:8]}, "
        f"assumptions {str(stamp.get('assumptions', ''))[:8]}"
    )
    targets = _make_targets()
    sbom = ROOT / "sbom" / "visionhousing.cdx.json"
    comp = None
    sbom_got = None
    if sbom.is_file():
        comp = len(json.loads(sbom.read_text(encoding="utf-8")).get("components", []))
        sbom_got = Got(None, "sbom/visionhousing.cdx.json")
    wf = sorted(p.name for p in (ROOT / ".github" / "workflows").glob("*.yml"))
    deck._src.append("Makefile")
    deck.add(
        kick(5),
        "Every number shows its working, from one command",
        '<div class="two tight"><div><h3>One number, opened</h3>'
        f'<p class="formula">{deck.n(short_formula, "ADU formula", adu)}</p>'
        "<h3>Reproduce receipt</h3>"
        f'<p class="formula">{deck.n(receipt, "reproduce command", rep or adu)}</p>'
        "<p>No AI in the estimate: the engine calls no AI model, and the screens' explanations "
        "are written by fixed rules from the engine's records. AI tools used to build it are "
        "disclosed (DISCLOSURES.md).</p>"
        '</div><div><table class="cmds">'
        + "".join(
            f"<tr><td><code>make {esc(t)}</code></td><td>{esc(d)}</td></tr>" for t, d in targets
        )
        + "</table>"
        + _ul(
            [
                "Continuous integration on every push: " + ", ".join(wf) + ".",
                (
                    f"Software bill of materials: "
                    f"{html.unescape(deck.n(str(comp), 'SBOM components', sbom_got))} "
                    "components (CycloneDX). Permissive licences only."
                    if comp
                    else "Software bill of materials (CycloneDX). Permissive licences only."
                ),
            ]
        )
        + "</div></div>",
    )


USABILITY_LINES = [
    "One Share and export menu on every screen: slides, the hearing brief, a table and a link.",
    "One control picks what the map shows; a missing number always says why, in one word.",
    "Keyboard paths, screen-reader labels and a phone layout are tested in a real "
    "browser on every check.",
    "A no-server copy runs from saved files, so anyone can open it.",
]


def screen_files(screens: Path | None) -> list[tuple[Screen, Path]]:
    """The tool pictures present in ``screens``, in slide order (all six, or none)."""
    if screens is None:
        return []
    found = []
    for sc in SCREENS:
        hit = next(
            (
                screens / f"{sc.name}{ext}"
                for ext in (".jpg", ".png")
                if (screens / f"{sc.name}{ext}").is_file()
            ),
            None,
        )
        if hit is None:
            return []
        found.append((sc, hit))
    return found


def _usability_body(screens: Path | None) -> str:
    """The Usability slide: a 2 x 3 grid of tool pictures, or text cards without them."""
    shots = screen_files(screens)
    if shots:
        cells = "".join(
            f'<figure class="shot"><img src="{esc(SCREENS_NAME + "/" + f.name)}" '
            f'alt="{esc(sc.caption)}"><figcaption>{esc(sc.caption)}</figcaption></figure>'
            for sc, f in shots
        )
        return (
            f'<div class="shots">{cells}</div>'
            f'<p class="note shots-note">{esc(" ".join(USABILITY_LINES))} '
            "Pictures of the running tool; every number in them is the tool's own text.</p>"
        )
    return (
        '<div class="grid5">'
        '<div class="card"><h3>Answer</h3><p>The five proposals, each one press away; the '
        "baseline and its likely range.</p></div>"
        '<div class="card"><h3>Why</h3><p>The decision step by step, what the law changes '
        "on the map, the drivers and limits.</p></div>"
        '<div class="card"><h3>Compare</h3><p>Reforms side by side and together.</p></div>'
        '<div class="card"><h3>A county</h3><p>Click one on the map: its result and profile '
        "open on the Answer, printable on one page.</p></div>"
        '<div class="card"><h3>Methods &amp; GitHub</h3><p>Back-test, data report card, '
        "assumptions and sources.</p></div></div>" + _ul(USABILITY_LINES)
    )


def budget_note(bview: dict[str, Any], deck: Deck, got: Got | None) -> str:
    """The budget-capped ADU financing note: the program's own homes, never the law's.

    One tested cell: the largest appropriation at the largest award, in both arms. With the
    law change on, the cell's ``added`` counts the law's homes too, so the note also gives
    the program's own addition (``program_added``: against the law change alone, paired per
    draw) and names the rest as the law's. Every number is the view's own shown text.
    """
    cells = {(c["arm"], c["appropriation"], c["award"]): c for c in bview.get("cells", [])}
    pick = max(((a, w) for arm, a, w in cells if arm == "finance_only"), default=(None, None))
    prog, both = cells.get(("finance_only", *pick)), cells.get(("both", *pick))
    if not (prog and both and prog.get("added") and both.get("added")):
        return ""
    own = both.get("program_added")
    law = both.get("law_added")
    own_html = (
        f" Of those, the program's own addition is "
        f"{deck.n(own['likely'], 'capped program own addition with law', got)} (against the "
        "law change alone, same draws); the rest are the law change's homes"
        + (f" ({deck.n(law['likely'], 'law change alone added', got)} alone)" if law else "")
        + "."
        if own
        else ""
    )
    return (
        '<p class="note"><b>Budget-capped ADU financing</b> ('
        f"{deck.n(prog['appropriation_text'], 'budget appropriation', got)}, "
        f"{deck.n(prog['award_text'], 'budget award', got)} per award): the program "
        f"alone adds {deck.n(prog['added']['likely'], 'capped program added', got)}; "
        "the ADU law change and the program together add "
        f"{deck.n(both['added']['likely'], 'capped program with law added', got)}."
        f"{own_html} {esc(bview.get('uncapped_note', ''))}</p>"
    )


_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?")


def reround(text: str) -> str:
    """A restatement cell (``P50 (P10 to P90) unit``) written by the display rule.

    The table prints the engine's own full figures; a slide prints three significant figures
    like every other slide (homes whole, by ``count``; percents by ``num``). The unit word is
    dropped (the column says "homes"). This rounds the printed figure, so it is used only
    where the table holds no record: the slide takes the new column from the export's own
    record and the old column from ``old_value`` when the table carries it.
    """
    stripped = str(text).strip()
    fmt = count if stripped.endswith("units") else num

    def one(m: re.Match[str]) -> str:
        return fmt(float(m.group(0).replace(",", "")))

    out = _TOKEN.sub(one, stripped)
    return re.sub(r"\s*(units|% of baseline)$", "", out).strip()


def cell(rec: dict[str, Any]) -> str:
    """``P50 (P10 to P90)`` of a record by the display rule, in the restatement's order."""
    return f"{homes(rec['p50'])} ({homes(rec['p10'])} to {homes(rec['p90'])})"


def printed_matches(text: str, rec: dict[str, Any]) -> bool:
    """Whether a restatement cell (``P50 (P10 to P90)``) is the printed form of ``rec``.

    Each printed figure must be the record's value rounded to the figures printed (half a
    unit in the last printed place, plus a hair for float noise).
    """
    toks = _TOKEN.findall(str(text))[:3]
    if len(toks) < 3:
        return False
    for tok, q in zip(toks, ("p50", "p10", "p90"), strict=True):
        printed, value = float(tok.replace(",", "")), float(rec[q])
        places = len(tok.split(".")[1]) if "." in tok else 0
        if abs(abs(printed) - abs(value)) > 0.5 * 10.0**-places + 1e-9 * max(1.0, abs(value)):
            return False
    return True


def _restatement_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """Old against new for this state, read from ``docs/restatement_2026-12.json``.

    The first edition's numbers and this edition's, row by row, with the named causes. The new
    column is checked against this export's own records: a row whose new value differs from
    the export is flagged (the table was made from a different run).
    """
    got = data.restated()
    table = (deck.use(got) or {}).get("states", {}).get(st) if got else None
    if not table:
        deck.add(
            kick(5),
            "What changed since the first edition",
            _pending_box("The restatement table has no rows for this state."),
        )
        return
    names = {"baseline": "Baseline (no reform)", "package": "All five together"}
    causes: list[str] = []
    body_rows = []
    differ = []
    for r in table.get("rows", []):
        key = r["row"]
        g = runs.get(key)
        rv = (g.value if g else None) or {}
        if key == "baseline":
            rec = rv.get("baseline")
        elif key == "package":
            rec = (rv.get("package") or {}).get("combined")
        else:
            rec = ((rv.get("reform_results") or {}).get(key) or {}).get("added")
            names.setdefault(key, ((rv.get("reform_results") or {}).get(key) or {}).get("title"))
        new, new_src = reround(r.get("new", "")), got
        rr = ((rv.get("reform_results") or {}).get(key) or {}) if key in BENCHMARKS else {}
        if rr.get("shown") is False or measured_zero(rr):
            # Not measured prints its word, a measured zero "0 (measured)": never "0 (0 to 0)".
            new, new_src = reform_cell(rv, key), g
        elif rec and rec.get("p50") is not None:
            if printed_matches(r.get("new", ""), rec):
                new, new_src = cell(rec), g  # the export's own record, rounded once
            else:
                differ.append(names.get(key) or key)
        old_rec = r.get("old_value")
        old = (
            cell(old_rec)
            if isinstance(old_rec, dict) and old_rec.get("p50") is not None
            else reround(r.get("old", ""))
        )
        refs = []
        for c in r.get("causes", []):
            if c not in causes:
                causes.append(c)
            refs.append(str(causes.index(c) + 1))
        body_rows.append(
            f"<tr><td>{esc(names.get(key) or key)}</td>"
            f"<td>{deck.n(old, f'{key} first edition', got)}</td>"
            f"<td>{deck.n(new, f'{key} this edition', new_src)}</td>"
            f"<td>{esc(', '.join(refs) or '-')}</td></tr>"
        )
    lead = next((x for x in table.get("ranking", []) if x.get("new")), None)
    lead_html = (
        f'<p class="note"><b>The leading pair now:</b> '
        f"{deck.n(lead['new'], 'leading pair sentence', got)}</p>"
        if lead
        else ""
    )
    differ_html = (
        _pending_box(
            "This export differs from the table's new column for: " + ", ".join(differ) + "."
        )
        if differ
        else ""
    )
    if differ:
        deck._pending = True
    deck.add(
        kick(5),
        "What changed since the first edition",
        "<table><tr><th>Homes, middle (likely range)</th><th>First edition</th>"
        f"<th>This edition</th><th>Causes</th></tr>{''.join(body_rows)}</table>"
        + (
            '<p class="note"><b>Causes:</b> '
            + "; ".join(f"({i}) {esc(c)}" for i, c in enumerate(causes, 1))
            + ".</p>"
            if causes
            else ""
        )
        + lead_html
        + differ_html,
        notes=ADU_FEES_NOTE if lead else "",
    )


def state_range_backtest(validation: dict[str, Any] | None) -> str | None:
    """The state range's back-test sentence, or ``None`` when the saved view lacks it.

    It is the record the screens and briefs print (``reliability.state_range`` of the
    validation view: covered of cases, about how many independent periods).
    """
    state = ((validation or {}).get("reliability") or {}).get("state_range") or {}
    s = state.get("sentence")
    return str(s) if s else None


def _contest_row(
    r: dict[str, Any], deck: Deck, val: Got | None, names: dict[str, str] | None = None
) -> str:
    """One row of the baseline rule contest.

    The rule's plain name, its past cases (a data count, exact with thousands commas),
    typical miss and share caught.
    """
    chosen = bool(r.get("chosen"))
    miss = r.get("median_abs_log_ratio")
    name = (names or {}).get(str(r["rule"])) or str(r["rule"]).replace("_", " ")
    cases = r.get("cases")
    cases_text = "-" if cases is None else f"{int(cases):,}"
    return (
        f"<tr{' class="chosen"' if chosen else ''}><td>{esc(name)}"
        f"{' (chosen)' if chosen else ''}</td>"
        f"<td>{deck.n(cases_text, 'back-test cases', val)}</td>"
        f"<td>{deck.n('-' if miss is None else f'{miss:.2f}', 'typical miss', val)}</td>"
        f"<td>{deck.n(_caught(r), 'county ranges caught', val)}</td></tr>"
    )


def _caught(r: dict[str, Any]) -> str:
    """``covered of cases (share)`` of a contest row's county ranges, from the row's own counts.

    The ranges are scored on fewer cases than the typical miss (``coverage_cases``), so the
    count is printed beside the share; a row without the counts prints the share alone.
    """
    covered, cases = r.get("covered_cases"), r.get("coverage_cases")
    if covered is None or not cases:
        return share(r.get("coverage_80"))
    return f"{int(covered):,} of {int(cases):,} ({share(r.get('coverage_80'))})"


def reliability_lines(validation: dict[str, Any] | None) -> list[str]:
    """The back-test of the state range and of the county ranges, each labelled, or none.

    Each line is the validation view's own sentence (``reliability.state_range.sentence``,
    ``reliability.county_ranges.sentence``: covered of cases, about how many independent
    five-year periods) after a label, because the two are different checks and the bare
    sentences read alike.
    """
    rel = (validation or {}).get("reliability") or {}
    out = []
    for key, label in (("state_range", "State range"), ("county_ranges", "County ranges")):
        sentence = ((rel.get(key) or {}).get("sentence") or "").strip()
        if sentence:
            out.append(f"{label}: {sentence}")
    return out


def _chart_of(rows: list[tuple[str, dict[str, Any] | None, str]]) -> str:
    """A range chart from rows whose value text is already escaped."""
    return range_chart([(a, r, html.unescape(t)) for a, r, t in rows])


def _what_ifs(cv: dict[str, Any], deck: Deck, got: Got) -> str:
    """The fee-cut dial (or the first dial) from the comparisons reply."""
    dials = (cv.get("dials") or {}).get("dials") or {}
    d = dials.get("fees_cut") or next(iter(dials.values()), None)
    if not d:
        return _pending_box("Dial results appear here once they are exported.")
    rows = [
        f"<li>{esc(lv.get('label', ''))}: {deck.n(span(lv.get('record')), 'dial level', got)}</li>"
        for lv in (d.get("levels") or [])[:5]
    ]
    sentence = (d.get("each_step") or {}).get("sentence", "")
    return (
        f"<p>{esc(d.get('title', ''))}: added homes at each level.</p>"
        f'<ul class="bullets">{"".join(rows)}</ul>'
        + (f'<p class="note">{deck.n(sentence, "dial step sentence", got)}</p>' if sentence else "")
    )


def _thin_states(data: Data, shown: tuple[str, ...]) -> list[tuple[str, str]]:
    """``(code, kind)`` of the other saved states that are thin on data or on their own law.

    ``kind`` is ``"defaults"`` (no state reform law found and no local rule read: national
    default ranges), ``"thin"`` (national default ranges, some local rules read),
    ``"rights"`` (enacted state ADU and parking law already in the no-reform baseline) or
    ``"applied"`` (enacted state law read and applied per place, the blocks of
    ``law.place_rights``). A state the engine applies law for is never called "national
    default ranges". The rest is the documents' own rule (``scripts/gen_docs_tables.py``).
    """
    try:
        import gen_docs_tables as gdt
    except ImportError:  # pragma: no cover - only when scripts/ is not on the path
        return []
    got = data.saved("states.json")
    codes = [str(s["code"]) for s in ((got.value if got else {}) or {}).get("states") or []
             if not s.get("synthetic")]  # fmt: skip
    rights = gdt._rights_states(ROOT)
    applied = set(applied_law(ROOT))
    out = []
    for code in codes:
        if code in shown:
            continue
        if code in applied:
            out.append((code, "applied"))
        elif code in rights:
            out.append((code, "rights"))
        elif "national default ranges" in gdt._law_words(ROOT, code, None):
            local = gdt._local_words(ROOT, code)
            out.append((code, "defaults" if local == "none read" else "thin"))
    return out


REFORM_WORDS = {
    "adu": "ADUs",
    "missing_middle": "missing middle",
    "tod": "transit-oriented density",
    "parking": "parking",
    "fees": "fees",
}
"""Short reform names for a sentence (the long titles live in the runs)."""


def applied_law(root: Path = ROOT) -> dict[str, list[str]]:
    """States whose enacted state law the engine reads and applies per place, with reforms.

    The blocks are the ones the engine reads (``law.place_rights.APPLICATION_KEYS`` in
    ``assumptions/law/statutory_rights.yaml``); a block's reform parts (``adu``,
    ``missing_middle``, ``tod``, ``parking``) are the reforms its law covers.
    """
    try:
        from visionhousing.law.place_rights import APPLICATION_KEYS
        from visionhousing.law.rights import load_rights
    except ImportError:  # pragma: no cover - a tree without the place-rights module
        return {}
    path = root / "assumptions" / "law" / "statutory_rights.yaml"
    rights = load_rights(path) if path.is_file() else load_rights()
    out: dict[str, list[str]] = {}
    for key in APPLICATION_KEYS:
        block = rights.get(key) or {}
        parts = [k for k in BENCHMARKS if block.get(k)]
        for st in block.get("states") or []:
            out.setdefault(str(st).upper(), []).extend(parts)
    return out


def _state_label(data: Data, st: str) -> str:
    """The state's name from its saved summary, else its code."""
    sm = data.saved(f"{st}/summary.json")
    if sm:
        return sm.value.get("name", st)
    return {"WY": "Wyoming"}.get(st, st)


def _sparse_slide(data: Data, deck: Deck, runs: dict[str, Got | None], name: str) -> None:
    """The main state beside the states thin on data or on their own law.

    Vermont, then every other saved state the thin-state rule names (Wyoming, if only the
    running tool answers for it). The transit column prints "Not measured" where the run
    says the reform is not shown, never a range of zeros. The thin-data tag is the saved
    state list's own (``states.json`` ``thin``): no hold-out reliability check of the
    state's range yet.
    """
    other = "VT" if data.state != "VT" else "PA"
    thin = _thin_states(data, (data.state, other))
    order = [data.state, other] + [st for st, _ in thin]
    if "WY" not in order:
        order.append("WY")
    states_got = data.saved("states.json")
    tagged = {
        str(s_["code"])
        for s_ in ((states_got.value if states_got else {}) or {}).get("states") or []
        if s_.get("thin")
    }
    rows = []
    tod_notes: list[tuple[str, str]] = []
    shown: list[str] = []
    for st in order:
        b = data.saved(f"{st}/runs/baseline.json")
        p = data.saved(f"{st}/runs/package.json")
        if st == "WY" and p is None and data.api is not None:
            p = data.live(
                "POST", "/run", {"state": "WY", "reforms": list(BENCHMARKS), "explain": False}
            )
            b = p
        if not p:
            continue
        pv = deck.use(p)
        bv = deck.use(b) if b else pv
        label = _state_label(data, st)
        tod_view = (pv.get("status_views") or {}).get("tod") or {}
        if tod_view.get("shown") is False and tod_view.get("package_note"):
            tod_notes.append((label, deck.n(tod_view["package_note"], f"{st} TOD status", p)))
        shown.append(st)
        rows.append(
            (
                label + (" *" if st in tagged else ""),
                deck.n(span(bv["baseline"]), f"{st} baseline", b or p),
                deck.n(span(pv["package"]["combined"]), f"{st} package", p),
                deck.n(span(pv["package"].get("pct_change"), pct), f"{st} package share", p),
                deck.n(reform_cell(pv, "tod"), f"{st} TOD added", p, "reform_results.tod"),
            )
        )
    table = "".join(
        f"<tr><td>{esc(a)}</td><td>{b}</td><td>{c}</td><td>{d}</td><td>{t}</td></tr>"
        for a, b, c, d, t in rows
    )
    names = {st: _state_label(data, st) for st in shown}
    defaults = [names[st] for st, kind in thin if kind == "defaults" and st in names]
    rights = [names[st] for st, kind in thin if kind == "rights" and st in names]
    law = applied_law(ROOT)
    applied = [st for st, kind in thin if kind == "applied" and st in names]
    bullets: list[str] = []
    if defaults:
        bullets.append(
            _and(defaults) + (" run" if len(defaults) > 1 else " runs") + " on national default "
            "ranges: no state reform law was found and no local zoning rule was read."
        )
    if applied:
        bullets.append(
            _and([names[st] for st in applied])
            + ": enacted state law is read and applied, place by place ("
            + "; ".join(
                f"{names[st]}: {_and([REFORM_WORDS[k] for k in law.get(st, [])])}"
                for st in applied
                if law.get(st)
            )
            + ")."
        )
    if rights:
        bullets.append(
            _and(rights) + ": enacted state ADU and parking laws are part of the "
            "baseline, so those reforms count only what goes beyond them."
        )
    tag_names = [names[st] for st in shown if st in tagged]
    tag_note = (
        '<p class="note">* Tagged \u201cthin data\u201d in the tool: '
        + esc(_and(tag_names))
        + ". The tag means the state's range has not yet had the hold-out reliability "
        "check; it does not mean the state runs on national defaults.</p>"
        if tag_names
        else ""
    )
    deck.add(
        kick(4),
        "The same code runs where data is thin",
        # Nine states make a long table: the compact type keeps the slide on its page.
        '<div class="tight thin">'
        "<table><tr><th>State</th><th>Baseline homes</th><th>All five reforms add</th>"
        "<th>Share of baseline</th><th>Transit-oriented density adds</th></tr>"
        f"{table}</table>"
        '<div class="two"><div>'
        + _ul(bullets)
        + "</div><div>"
        + tag_note
        + "".join(f'<p class="note">{esc(label)}: {t}</p>' for label, t in tod_notes)
        + _ablation(data, deck)
        + "</div></div></div>",
    )


def _and(items: list[str]) -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _ablation(data: Data, deck: Deck) -> str:
    """The data-ablation sentences (national data only), or a pending note."""
    got = data.comparisons()
    cv = deck.use(got) if got else None
    tier0 = (((cv or {}).get("ablation") or {}).get("tiers") or {}).get("0") or {}
    lines = [
        r["sentence"]
        for k, r in (tier0.get("reforms") or {}).items()
        if k in ("adu", "fees") and r.get("sentence")
    ][:1]
    if not lines:
        return _pending_box(
            "Data ablation (the main state re-run with its local data removed) appears here "
            "once its results are exported."
        )
    return "<h3>Ablation: the main state with national data only</h3>" + "".join(
        f'<p class="note">{deck.n(t, "ablation sentence", got)}</p>' for t in lines
    )


def _validation_slide(data: Data, deck: Deck, st: str) -> None:
    """California check, outside studies, plausibility, and the national county model."""
    evg = data.either(["evidence.json"], "/evidence")
    ev = deck.use(evg) or {}
    by_reform: dict[str, int] = {}
    for e in ev.get("entries", []):
        by_reform[e.get("reform", "?")] = by_reform.get(e.get("reform", "?"), 0) + 1
    pl = data.either([f"{st}/plausibility.json"], f"/plausibility/{st}")
    plv = deck.use(pl) if pl else None
    val = data.either([f"{st}/validation.json"], f"/validation?state={st}")
    vv = deck.use(val) if val else None
    kinds: dict[str, int] = {}
    for e in ev.get("entries", []):
        kinds[e.get("entry_type", "?")] = kinds.get(e.get("entry_type", "?"), 0) + 1
    kind_text = ", ".join(
        f"{deck.n(str(kinds[t]), f'outside records: {t}', evg)} {word}"
        for t, word in EVIDENCE_KINDS
        if kinds.get(t)
    )
    places = sorted(
        {re.split(r" \(|,", str(e.get("place", "")))[0] for e in ev.get("entries", [])} - {""}
    )
    left = (
        f"<p>{deck.n(str(ev.get('count', '-')), 'outside studies', evg)} records from other "
        + (f"places ({kind_text})" if kind_text else "places")
        + " set and check the take-up ranges"
        + (f", among them {esc(_and(places[:6]))}" if places else "")
        + ".</p>"
    )
    if plv:
        adu = ((plv.get("reforms") or {}).get("adu") or {}).get("measures") or []
        if adu:
            m = adu[0]
            mod, band = m.get("model") or {}, m.get("band") or {}
            shown_m, shown_b = mod.get("shown") or {}, band.get("shown") or {}
            left += (
                "<h3>Plausibility: ADUs</h3><p>Model: "
                f"{deck.n(f'{shown_m.get("p10")} to {shown_m.get("p90")}', 'ADU rate', pl)} "
                f"{esc(m.get('label', ''))}; other places: "
                f"{deck.n(f'{shown_b.get("low")} to {shown_b.get("high")}', 'observed', pl)}"
                f" ({esc(band.get('position', ''))} the observed band).</p>"
            )
    lines = reliability_lines(vv)
    if lines:
        left += "<h3>Back-tests, labelled</h3>" + "".join(
            f"<p>{deck.n(t, 'reliability line', val, 'reliability')}</p>" for t in lines
        )
    right = _county_model_html(data, deck)
    deck.add(
        kick(4),
        "Checked against the past, other places, and a second model",
        f'<div class="two tight val"><div>{left}</div><div>{right}</div></div>',
    )


EVIDENCE_KINDS = (
    ("outcome", "outcomes after a rule change"),
    ("cross_section", "comparisons across places"),
    ("rule", "rule texts"),
)
"""Plain words for the outside-evidence entry types (``evidence.json`` ``entry_type``)."""


def _county_model_html(data: Data, deck: Deck) -> str:
    """The national county model beside each baseline: its verdict and the side-by-side table.

    Every number is the saved reply's (``US/county_model.json``). The lead sentence comes
    from the same sentence builder the documents use (``scripts/gen_docs_tables.py``), so the
    slide and the methods page say the same thing.
    """
    got = data.saved("US/county_model.json")
    cm = deck.use(got) if got else None
    if not isinstance(cm, dict) or cm.get("status") != "ok":
        return "<h3>A second model</h3>" + _pending_box(
            "The national county model appears here once it is built."
        )
    import gen_docs_tables as gdt  # the documents' own sentence builder

    s = gdt._cm_sentences(ROOT, cm)
    names = dict(zip(cm["states"]["code"], cm["states"]["name"], strict=False))
    beside = cm.get("beside") or []
    rows = "".join(
        f"<tr><td>{esc(names.get(b['state'], b['state']))}</td>"
        f"<td>{deck.n(span(b['shipped']), f'{b["state"]} shipped baseline', got)}</td>"
        + (
            f"<td>{deck.n(span(b['county_model']), f'{b["state"]} county model', got)}</td>"
            f"<td>{'inside' if b['middle_inside'] else 'outside'}</td></tr>"
            if b.get("county_model")
            else '<td colspan="2">not compared</td></tr>'
        )
        for b in beside
        if b["state"] == data.state
    )
    compared = [b for b in beside if b.get("county_model")]
    outside = [names.get(b["state"], b["state"]) for b in compared if not b["middle_inside"]]
    beside_note = (
        f"{gdt._cm_and(outside)}: the county model's middle is outside the shipped range. On "
        "past years it is the less accurate of the two, so this is not a correction."
        if outside
        else "Every county-model middle is inside the shipped range."
    )
    years = "-".join(str(y) for y in cm["edition"]["target_years"])
    return (
        "<h3>A second model: the national county model</h3>"
        f'<p class="note">{deck.n(s["verdict"], "county model verdict", got)} It is a check '
        "beside the baseline and never changes an estimate.</p>"
        f"<table><tr><th>{esc(names.get(data.state, data.state))}, homes {esc(years)}</th>"
        f"<th>Shipped</th><th>County model</th><th>Its middle</th></tr>{rows}</table>"
        f'<p class="note">{esc(beside_note)}</p>'
    )


def _register_slide(data: Data, deck: Deck) -> None:
    """How the evidence was checked: the public evidence register, counted from its own rows.

    Every count is taken from ``docs/evidence/register.csv`` (its ``table``, ``status_note``
    and ``instrument`` columns); the words say how a row gets in (``docs/methods/
    evidence_register.md``). Kinds of instrument are listed apart, never merged.
    """
    got = data.doc(data.register)
    title = "How we checked the evidence"
    if got is None:
        deck.add(
            kick(4),
            title,
            _pending_box("The evidence register appears here once it is published."),
        )
        return
    rows = list(csv.DictReader(io.StringIO(str(deck.use(got)))))
    tables: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        tables.setdefault(r.get("table", ""), []).append(r)
    conf = tables.get("confirmed", [])
    twice = sum(1 for r in conf if r.get("checked_twice") == "yes")
    corrected = sum(1 for r in conf if r.get("status_note", "").startswith("corrected"))

    def top_reason(name: str) -> str:
        reasons: dict[str, int] = {}
        for r in tables.get(name, []):
            reasons[r.get("status_note", "")] = reasons.get(r.get("status_note", ""), 0) + 1
        if not reasons:
            return ""
        note, k = max(reasons.items(), key=lambda kv: kv[1])
        shown = deck.n(f"{k:,}", f"register: {name}, top reason", got)
        return f" (largest group, {shown}: {esc(note.rstrip('.'))})"

    kinds: dict[str, int] = {}
    for r in conf:
        kinds[r.get("instrument") or "other"] = kinds.get(r.get("instrument") or "other", 0) + 1
    kind_rows = "".join(
        f"<tr><td>{esc(k[:1].upper() + k[1:])}</td>"
        f"<td>{deck.n(f'{v:,}', f'register: confirmed, {k}', got)}</td></tr>"
        for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    deck.add(
        kick(4),
        title,
        '<div class="two tight reg"><div>'
        f'<p class="big-sm">{deck.n(f"{twice:,}", "register: confirmed by two reviewers", got)}'
        f" of {deck.n(f'{len(rows):,}', 'register: rows', got)}</p>"
        '<p class="stat-label">facts confirmed in their original source by two reviewers '
        "working independently</p>"
        + _ul(
            [
                "Each material source went to two reviewers, who re-opened it on their own "
                "before seeing the other's verdict and compared the quote, section, dates, "
                "units and legal status. A fact is confirmed only when both agree.",
            ]
        )
        + '<ul class="bullets">'
        f"<li>{deck.n(f'{corrected:,}', 'register: corrected readings', got)} confirmed rows "
        "carry the same correction from both reviewers.</li>"
        f"<li>Not yet confirmed: "
        f"{deck.n(f'{len(tables.get("not yet confirmed", [])):,}', 'register: not yet', got)}"
        f"{top_reason('not yet confirmed')}.</li>"
        f"<li>Could not be read: "
        f"{deck.n(f'{len(tables.get("unavailable", [])):,}', 'register: unavailable', got)}"
        f"{top_reason('unavailable')}.</li></ul>"
        "</div><div><h3>Confirmed facts by kind of source</h3>"
        f"<table><tr><th>Kind</th><th>Rows</th></tr>{kind_rows}</table>"
        '<p class="note">Every row is public, with its address, section, exact quote, date '
        "read and what in the tool it bears on: <code>docs/evidence/register.csv</code>. A "
        "confirmed row says what a source states; it does not show that a judgement range in "
        "the model is right.</p></div></div>",
    )


def study_section(text: str) -> str:
    """The second study's section of the forecast-study methods page, or ``""``."""
    m = re.search(r"^## The second study.*?(?=^## |\Z)", text, re.S | re.M)
    return m.group(0) if m else ""


def md_table(text: str, caption: str) -> list[dict[str, str]]:
    """The first markdown table after the line that starts with ``caption``, as rows."""
    lines = text.splitlines()
    start = next((i for i, x in enumerate(lines) if x.startswith(caption)), None)
    if start is None:
        return []
    block: list[str] = []
    for x in lines[start + 1 :]:
        if x.startswith("|"):
            block.append(x)
        elif block:
            break
    if len(block) < 3:
        return []

    def cells(x: str) -> list[str]:
        return [c.strip() for c in x.strip().strip("|").split("|")]

    head = cells(block[0])
    return [dict(zip(head, cells(x), strict=False)) for x in block[2:]]


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _study_slide(data: Data, deck: Deck) -> None:
    """The registered model comparison: its test, n, period and outcome, read from its page.

    Everything is read from the second-study section of ``docs/methods/robust_forecast_
    study.md``. R-squared is never shown: the page's own statement that it says nothing
    about calibration is quoted instead.
    """
    got = data.doc(data.study)
    sec = study_section(str(got.value)) if got else ""
    if not sec:
        deck.add(
            kick(4),
            "A registered model comparison",
            _pending_box("The model comparison appears here once its methods page is published."),
        )
        return
    deck.use(got)
    flat = _flat(sec)  # sentences broken over lines read as one line

    def find(pattern: str) -> re.Match[str] | None:
        return re.search(pattern, flat)

    def said(m: re.Match[str] | None, what: str, g: int = 1) -> str:
        return deck.n(_flat(m.group(g)), what, got, "second study") if m else "-"

    passed = find(r"\*\*(No candidate passed\.)\*\*")
    test = find(r"hold all (\w+) parts against both comparators \((\d+) parts\)")
    period = find(r"\*\*Results, main test, origins (\S+) \(permit years (\S+), (\w+) independent")
    county_n = find(r"Counties, all states \(n = ([\d,]+) county-origins\)")
    state_n = find(r"States \(n = ([\d,]+) state-origins\)")
    held = find(r"(Parts held:[^.]*\.)")
    redo = find(r"(The results were recomputed[^.]*\.)")
    stays = find(r"(So the honest result is[^.]*\.)")
    r2 = find(r"(R² says nothing about whether likely ranges are calibrated\.)")
    cover = find(r"(Coverage here comes from[^.]*\.)")
    table = md_table(sec, "Counties, all states")
    cols = [
        ("Error", "Error"),
        ("Interval score (units)", "Interval score"),
        ("Coverage", "Range caught (P10-P90)"),
    ]
    rows = "".join(
        f"<tr><td>{esc(r.get('Candidate', ''))}</td>"
        + "".join(
            f"<td>{deck.n(r.get(c, '-'), f'study: {r.get("Candidate")} {c}', got)}</td>"
            for c, _ in cols
        )
        + "</tr>"
        for r in table
    )
    left = (
        "<h3>Fixed before any fit</h3><p>Candidates, splits, error measures and a "
        f"{said(test, 'study: parts in the pass test')}-part pass test, registered with a "
        "fingerprint and a time. A candidate had to hold every part against both comparators "
        f"(the shipped rule and a three-year mean): {said(test, 'study: parts in all', 2)} "
        "parts.</p>"
        "<h3>The test, scored once</h3><p>Origins "
        f"{said(period, 'study: test origins')} (permit years "
        f"{said(period, 'study: test permit years', 2)}), "
        f"{said(period, 'study: independent periods', 3)} independent five-year period. "
        f"Counties n = {said(county_n, 'study: county-origins')}; states n = "
        f"{said(state_n, 'study: state-origins')}.</p>"
        f'<p class="callout">{said(passed, "study: outcome")} {said(held, "study: parts held")}'
        "</p>"
        f"<p>{said(redo, 'study: reproduced')} {said(stays, 'study: decision')}</p>"
    )
    right = (
        f"<h3>Counties, all states (n = {said(county_n, 'study: county-origins')})</h3>"
        "<table><tr><th>Candidate</th>"
        + "".join(f"<th>{esc(h)}</th>" for _, h in cols)
        + f"</tr>{rows}</table>"
        '<p class="note">Error: median |log(1 + middle) - log(1 + actual)|; interval score: the '
        "range's width plus a penalty for misses (lower is better). "
        f"{said(r2, 'study: R2 statement')} {said(cover, 'study: calibration statement')}</p>"
    )
    deck.add(
        kick(4),
        "A registered model comparison: no candidate passed"
        if passed
        else "A registered model comparison",
        f'<div class="two tight study"><div>{left}</div><div>{right}</div></div>',
    )


INTERFACE: tuple[tuple[str, str], ...] = (
    (
        "interface-desktop",
        "Desktop: the scenario on the left; on the right the answer, where, why and how sure",
    ),
    ("interface-phone", "Phone: the same run, its range first, the controls below"),
)
"""The two interface pictures (``deck/screens/<name>.png``): the redesigned panels."""


def interface_files(screens: Path | None) -> list[tuple[str, Path]]:
    """The interface pictures present in ``screens``, in order (both, or none)."""
    if screens is None:
        return []
    found = []
    for name, caption in INTERFACE:
        hit = next(
            (
                screens / f"{name}{ext}"
                for ext in (".png", ".jpg")
                if (screens / f"{name}{ext}").is_file()
            ),
            None,
        )
        if hit is None:
            return []
        found.append((caption, hit))
    return found


def _interface_body(shots: list[tuple[str, Path]]) -> str:
    """The interface slide: the desktop panels, the phone, and how they read."""
    figs = "".join(
        f'<figure class="ui-shot ui-{i}"><img src="{esc(SCREENS_NAME + "/" + f.name)}" '
        f'alt="{esc(cap)}"><figcaption>{esc(cap)}</figcaption></figure>'
        for i, (cap, f) in enumerate(shots)
    )
    text = (
        "<div><h3>Two panels, one order</h3>"
        + _ul(
            [
                "Left: the question. The reforms, the state and what to show, as numbered steps.",
                "Right: the answer, then where, why and how sure, under the same numbered heads.",
                "A sticky line keeps the state, reform, likely range and middle in view.",
                "On a phone the result heads the sheet, above the controls.",
            ]
        )
        + f'<p class="note">{esc(" ".join(USABILITY_LINES))} Pictures of the tool; every '
        "number in them is the tool's own text.</p></div>"
    )
    return f'<div class="ui-shots">{figs}{text}</div>'


def _make_targets() -> list[tuple[str, str]]:
    """The documented make targets and their one-line help, read from the Makefile."""
    want = ("all", "setup", "data", "test", "verify", "app", "export-static")
    out = {}
    for line in (ROOT / "Makefile").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([a-z-]+):.*?## (.*)$", line)
        if m and m.group(1) in want:
            out[m.group(1)] = m.group(2)
    return [(t, out[t]) for t in want if t in out]


# --------------------------------------------------------------------------- HTML and PDF

CSS_FILE = DEFAULT_OUT / "deck.css"


def compress_sources(sources: list[str]) -> list[str]:
    """Group saved files in one folder with one date: ``a/runs/{x, y}.json (saved D)``."""
    groups: dict[tuple[str, str], list[str]] = {}
    order: list[tuple[str, str]] = []
    out: list[str] = []
    for src in sources:
        m = re.match(r"^(.*/)([^/]+)\.json (\(saved [0-9-]+\))$", src)
        if not m:
            out.append(src)
            continue
        key = (m.group(1), m.group(3))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(m.group(2))
    for folder, saved in order:
        names = groups[(folder, saved)]
        inner = names[0] if len(names) == 1 else "{" + ", ".join(names) + "}"
        out.append(f"{folder}{inner}.json {saved}")
    return _merge_states(out)


def _merge_states(sources: list[str]) -> list[str]:
    """Merge the same files of several states: ``d/{PA, VT}/runs/x.json (saved D)``.

    A state folder is a two-letter code; lines that differ only by it become one line, in
    first-seen order. Other lines stay as they are.
    """
    groups: dict[tuple[str, str], list[str]] = {}
    out: list[Any] = []
    for src in sources:
        m = re.match(r"^(.*?/)([A-Z]{2})(/.*)$", src)
        if not m:
            out.append(src)
            continue
        key = (m.group(1), m.group(3))
        if key not in groups:
            groups[key] = []
            out.append(key)
        groups[key].append(m.group(2))
    return [
        x
        if isinstance(x, str)
        else x[0]
        + (groups[x][0] if len(groups[x]) == 1 else "{" + ", ".join(groups[x]) + "}")
        + x[1]
        for x in out
    ]


def tokens_css() -> str:
    """The app's colour and type tokens (the first ``:root`` block of web/css/tokens.css)."""
    text = TOKENS_CSS.read_text(encoding="utf-8")
    m = re.search(r":root\s*\{.*?\n\}", text, re.S)
    return m.group(0) if m else ""


def render_html(deck: Deck, state: str) -> str:
    """The whole deck as one HTML page, one ``.slide`` per page."""
    total = len(deck.slides)
    parts = []
    for i, s in enumerate(deck.slides, 1):
        src = ""
        if s.sources:
            src = "Numbers from " + "; ".join(compress_sources(s.sources))
        pend = (
            '<span class="pend">Numbers from a saved run made before the final export</span>'
            if s.pending
            else ""
        )
        stamp = f'<span class="stamp">{s.stamp}</span>' if s.stamp else ""
        notes = f'<aside class="notes">{esc(s.notes)}</aside>' if s.notes else ""
        parts.append(
            f'<section class="slide slide--{s.kind}"><p class="kicker">{esc(s.kicker)}</p>'
            f"<h2>{esc(s.title)}</h2>{s.body}"
            f'<div class="foot"><span class="src">{stamp}{esc(src)} {pend}</span>'
            f"<span>{i} / {total}</span></div>{notes}</section>"
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>VisionHousing deck ({esc(state)})</title>"
        f"<style>{tokens_css()}{CSS_FILE.read_text(encoding='utf-8')}</style></head><body>"
        + "".join(parts)
        + "</body></html>"
    )


def print_pdf(html_path: Path, pdf_path: Path) -> int:
    """Print the HTML page to PDF with headless Chromium; return the page count."""
    from playwright.sync_api import sync_playwright
    from pypdf import PdfReader

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(html_path.resolve().as_uri())
        page.emulate_media(media="print")
        page.pdf(
            path=str(pdf_path),
            width="13.333in",
            height="7.5in",
            print_background=True,
            prefer_css_page_size=True,
        )
        browser.close()
    return len(PdfReader(str(pdf_path)).pages)


def capture_screens(
    base: str, folder: Path, state: str = "PA", county: str = "42101", timeout_s: int = 1200
) -> list[Path]:
    """Photograph the running tool for the deck; return the files written.

    Opens each view in ``SCREENS`` in headless Chromium at 1920 x 1080 (reduced motion, so
    every animation is already finished), waits until nothing on the page is loading, then
    saves a JPEG at quality 85. A picture over 400 KB is saved again at a lower quality
    (5 steps at a time, not below 60). Compare runs every reform, so the wait is long.
    """
    from playwright.sync_api import sync_playwright

    folder.mkdir(parents=True, exist_ok=True)
    root = base.rstrip("/") + "/#/"
    written: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=GPU_ARGS)
        for sc in SCREENS:
            # A fresh context per view: the tool remembers choices such as 3D in
            # localStorage, and one view must not carry into the next.
            ctx = browser.new_context(viewport=SCREEN_SIZE, reduced_motion="reduce")
            # The layer list sits in the left panel's "Map" section (folded by default) and the
            # county profile's sections under "Expand" (the short view by default; its storage
            # key keeps the earlier name): open them the way a reader does (each choice is kept
            # for the browser tab).
            keep = {"law": "visionhousing.map.open", "people": "visionhousing.panel.wide"}
            if sc.step in keep:
                ctx.add_init_script(
                    f"try {{ sessionStorage.setItem('{keep[sc.step]}', '1'); }} catch (e) {{}}"
                )
            page = ctx.new_page()
            url = root + sc.route.format(st=state, county=county)
            for _attempt in range(sc.tries):
                page.goto(url)
                _settle(page, timeout_s)
                if "did not load" not in page.inner_text("body"):
                    break
                print(f"screen: {sc.name} did not load; trying again")
            else:
                raise SystemExit(f"screen {sc.name}: the tool did not load {url}")
            if sc.step == "3d":
                page.get_by_role("button", name="3D", exact=True).first.click()
                _settle(page, timeout_s)
            elif sc.step == "law":
                # "Colour by" in the Map section is a button that opens a list; "What the law
                # changes" is its option ``law`` (test id law-mode).
                page.get_by_test_id("map-colour").first.click()
                page.get_by_test_id("law-mode").first.click()
                page.get_by_test_id("law-key").first.wait_for(state="visible", timeout=60_000)
                _settle(page, timeout_s)
            elif sc.step == "why":
                # The Why view is one column, short by default; its jump links (Decision ·
                # Drivers and limits, then Steps · Evidence · Full detail, which open Expand)
                # bring a part into view. Drivers and limits is in the short view.
                page.locator('[data-zone="right"]').get_by_test_id("why-jump").get_by_role(
                    "link", name="Drivers and limits", exact=True
                ).first.click()
                _settle(page, timeout_s)
            elif sc.step == "people":
                page.evaluate(
                    """() => { const h = [...document.querySelectorAll('h3')]
                      .find(e => e.offsetParent && e.textContent.trim() === 'People');
                      const body = h && h.closest('.dock-body');
                      if (body) body.scrollTop += h.getBoundingClientRect().top
                        - body.getBoundingClientRect().top - 8; }"""
                )
                page.wait_for_timeout(800)
            path = folder / f"{sc.name}.jpg"
            quality = SCREEN_QUALITY
            while True:
                page.screenshot(path=str(path), type="jpeg", quality=quality)
                if path.stat().st_size < SCREEN_MAX_BYTES or quality <= 60:
                    break
                quality -= 5
            (folder / f"{sc.name}.png").unlink(missing_ok=True)  # an older PNG copy
            written.append(path)
            print(f"screen: {path.name} ({path.stat().st_size // 1000} KB, quality {quality})")
            ctx.close()
        browser.close()
    return written


def _settle(page: Any, timeout_s: int) -> None:
    """Wait until no part of the page is loading and the map has had time to draw."""
    page.wait_for_function(
        "() => !document.querySelector('[aria-busy=\"true\"]') && "
        "!/Running all five|Loading the|Loading what/.test(document.body.innerText)",
        timeout=timeout_s * 1000,
        polling=500,
    )
    # Basemap tiles may keep streaming; the pause below is enough when they do.
    with contextlib.suppress(Exception):
        page.wait_for_load_state("networkidle", timeout=15_000)
    page.wait_for_timeout(2500)


def build(
    data_dir: Path = DEFAULT_DATA,
    state: str = "PA",
    out: Path = DEFAULT_OUT,
    api: Caller | None = None,
    pdf: bool = True,
    heavy: bool = False,
    restatement: Path | None = None,
) -> dict[str, Any]:
    """Build the deck; return a short report (slides, pages, files).

    ``restatement`` is the old-against-new table (default ``docs/restatement_2026-12.json``).

    Raises:
        SystemExit: More than 30 slides, or the PDF has more than 30 pages.
    """
    data = Data(Path(data_dir), state.upper(), api, heavy)
    if restatement is not None:
        data.restatement = Path(restatement)
    deck = Deck()
    build_slides(data, deck, out / SCREENS_NAME)
    if len(deck.slides) > MAX_SLIDES:
        raise SystemExit(f"deck has {len(deck.slides)} slides; the limit is {MAX_SLIDES}")
    out.mkdir(parents=True, exist_ok=True)
    html_path = out / HTML_NAME
    html_path.write_text(render_html(deck, data.state), encoding="utf-8")
    numbers = [n.__dict__ for n in deck.numbers]
    (out / NUMBERS_NAME).write_text(
        json.dumps(
            {
                "state": data.state,
                "built": data.today,
                "slides": [
                    {
                        "n": i,
                        "title": s.title,
                        "sources": s.sources,
                        "pending_export": s.pending,
                        "stamp": html.unescape(s.stamp),
                        "notes": s.notes,
                    }
                    for i, s in enumerate(deck.slides, 1)
                ],
                "numbers": numbers,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    report: dict[str, Any] = {"slides": len(deck.slides), "html": html_path, "pages": None}
    if pdf:
        pdf_path = out / PDF_NAME
        pages = print_pdf(html_path, pdf_path)
        if pages > MAX_SLIDES:
            raise SystemExit(f"PDF has {pages} pages; the limit is {MAX_SLIDES}")
        report.update(pages=pages, pdf=pdf_path)
    return report


def main(argv: list[str] | None = None) -> int:
    """Command line: build the deck and print where it went."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--state", default="PA")
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA, help="static-site data folder")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--api", default="", help="address of a running tool (make app), optional")
    ap.add_argument(
        "--comparisons", action="store_true", help="ask the tool for dials and ablation (heavy)"
    )
    ap.add_argument("--no-pdf", action="store_true", help="write the HTML and numbers only")
    ap.add_argument(
        "--screens", action="store_true", help="photograph the running tool first (make app)"
    )
    ap.add_argument(
        "--app", default="", help="address of the tool to photograph (default: --api or :8000)"
    )
    ap.add_argument("--county", default="42101", help="county opened on the Answer picture")
    args = ap.parse_args(argv)
    if args.screens:
        capture_screens(
            args.app or args.api or "http://127.0.0.1:8000",
            args.out / SCREENS_NAME,
            args.state.upper(),
            args.county,
        )
    api = http_caller(args.api) if args.api else None
    rep = build(args.data, args.state, args.out, api, pdf=not args.no_pdf, heavy=args.comparisons)
    print(f"deck: {rep['slides']} slides -> {rep['html']}")
    if rep.get("pdf"):
        print(f"deck: {rep['pages']} PDF pages -> {rep['pdf']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
