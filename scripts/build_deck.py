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

Two slides read published documents rather than runs: the evidence slide counts the rows of
``docs/evidence/register.csv``, and the model-comparison slide reads the second
study's section of ``docs/methods/robust_forecast_study.md``. Without them each shows a short
pending note.

Each slide makes one point: a headline that states it, then one visual or a few short lines.
The detail behind a slide (tables, longer sentences, the other drivers) goes in its speaker
notes (``Deck.add(notes=..., detail=...)``): kept in the HTML, hidden, and in numbers.json.
Every number in the notes is read from a record and listed in numbers.json, like the rest.
"""

from __future__ import annotations

import argparse
import base64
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
from visionhousing.explain.numbers import count, num, show  # noqa: E402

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
    opens the picked county's full detail ("Expand") on the reform tab and scrolls it to its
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


FIVE = ",".join(BENCHMARKS)
"""All five reforms in one link (``r=adu,missing_middle,tod,parking,fees``)."""

SCREENS: tuple[Screen, ...] = (
    Screen("state-five", "state?v=1&s={st}&r=" + FIVE, "All five reforms together"),
    Screen("reform-decision", "reform/adu?v=1&s={st}&r=adu", "Why: the decision, step by step"),
    Screen("reform-law", "reform/adu?v=1&s={st}&r=adu", "Map: what the law changes", "law"),
    Screen("reform-why", "reform/adu?v=1&s={st}&r=adu", "Why: the drivers and limits", "why"),
    Screen(
        "place-profile",
        "state?v=1&s={st}&r=adu&c={county}",
        "A county: its census tracts and facts",
        "people",
    ),
    Screen(
        "compare",
        "compare/" + FIVE + "?v=1&s={st}&r=" + FIVE,
        "Compare: each reform alone and together",
        tries=10,
    ),
)
"""The six pictures follow the five-minute path through the tool: all five reforms, the
decision, the law map, the drivers and limits, a place, and Compare. Compare and Why show only
with a reform on, so every route names one."""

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
    detail: str = ""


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
        self,
        kicker: str,
        title: str,
        body: str,
        kind: str = "content",
        notes: str = "",
        detail: str = "",
    ) -> None:
        """Close the slide being built.

        ``notes`` is a speaker note in words only; ``detail`` is the slide's detail for the
        speaker (HTML: tables, lists, the longer sentences). Neither is shown on the slide; both
        sit in the HTML's hidden notes and in numbers.json, and every number in ``detail`` is
        recorded with :meth:`n` like a number on the slide.
        """
        self.slides.append(
            Slide(kicker, title, body, self._src, self._pending, kind, self._stamp, notes, detail)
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


def bars(
    rows: list[tuple[str, float, str]],
    target: float | None = None,
    label_w: int = 260,
    width: int = 380,
    text_w: int = 360,
) -> str:
    """Simple horizontal bars for shares (0 to 1), with an optional target line."""
    row_h = 44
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


def _hero(value: str, label: str, cls: str = "hero") -> str:
    """One big number (already escaped) and the short line under it."""
    return f'<p class="{cls}">{value}</p><p class="hero-label">{label}</p>'


def _points(items: Iterable[str]) -> str:
    """A short list in large type; items are HTML already escaped."""
    return '<ul class="points">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


def _notes_table(head: Iterable[str], rows: Iterable[Iterable[str]]) -> str:
    """A table for the speaker notes; cells are HTML already escaped."""
    return (
        "<table><tr>"
        + "".join(f"<th>{esc(h)}</th>" for h in head)
        + "</tr>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        + "</table>"
    )


LINKS = {
    "tool": "https://visionhousing.vercel.app",
    "code": "https://github.com/yezhanggg/VisionHousing",
}
"""The closing slide's two links: the live tool and the public repository."""


TIER_SHORT = {0: "national", 1: "statewide", 2: "local"}
"""Each data tier in one word, for the data line (the glossary's "Tier", shortened)."""


NEXT_SHORT: dict[str, str] = {
    "ADUs": "Measure where ADUs are already legal, and real take-up.",
    "Missing middle": "Replace the statewide single-family share with town zoning.",
    "Transit-oriented density": "Add station-area costs and rents; track transit openings.",
    "Parking reduction": "Sample approved plans for the parking actually built.",
    "Fee reduction": "List each town's real fees by building type.",
    "Cross-scenario improvements": "Label every input by its evidence; check more periods.",
}
"""The Next slide's one line per group (words only); the notes hold the two full steps."""


INTERFACE_LINES = [
    "Left: 1 State, 2 Reforms, 3 Map. Assumptions sit under Advanced.",
    "Right: the reform's result, then Why. Compare with other reforms sits by Story.",
    "Click a county: its census tracts light up on the map.",
    "On a phone the result comes first, the controls below.",
    "Every screen can share and export the same run.",
]
"""How the interface reads, for the interface slide's speaker notes (words only)."""


def build_slides(data: Data, deck: Deck, screens: Path | None = None) -> None:
    """Add every slide, in the five-answer order. ``screens`` is the folder of tool pictures.

    Each slide makes one point: a headline, then one visual or a few short lines. The detail
    behind it sits in the slide's speaker notes (``Deck.add(detail=...)``), hidden in the HTML
    and listed in numbers.json, with every number in it read from a record like the rest.

    After the title and the user: 1 The question (slides 3-5), 2 The answer (6-12), 3 Where
    and why (13-16), 4 How sure (17-24), 5 Use it (25-29: the tool, its working, what changed,
    what the numbers mean for a state, next steps), then a closing slide with the links.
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
        '<p class="lead">A tool for state housing analysts: how many more homes five rule '
        "changes would likely get permitted in five years, where, and how sure we are.</p>"
        '<p class="sub">Open source. Public data. Every number traceable.</p>'
        '<p class="sub">Built for the Housing Data and Technology Innovation Challenge. Team '
        "lead: Ye Zhang. Code under Apache-2.0.</p>",
        kind="title",
    )

    # 2. The user and the five answers they need. The notes say where each answer sits in the
    # tool (its tabs and panels as they are today; they change when the interface does).
    deck.use(base_got)
    answer_rows = [
        ("Which rule, which state, and what is counted", "Left panel: 1 State, 2 Reforms"),
        ("How many more homes: a likely range and a middle estimate", "Reform tab"),
        ("Which counties gain, and what drives the number", "Map; Why tab"),
        ("How much evidence stands behind it, and how often past ranges were right", "Grade "
         "chip; Methods & GitHub page"),
        ("A brief, a table, slides and a share link from the same run", "Share and export "
         "menu"),
    ]  # fmt: skip
    deck.add(
        "The user",
        "A state analyst needs a range they can defend, not one number",
        '<p class="lead">A policy analyst or legislative staffer, not a modeller, asks: '
        "if this bill passes, how many more homes, and where?</p>"
        '<ol class="answers">'
        + "".join(f"<li><b>{i + 1}</b>{esc(a)}</li>" for i, a in enumerate(ANSWERS))
        + '</ol><p class="sub">The tool gives five answers, in this order. So does this deck.</p>',
        detail="<h3>The five answers and where they sit in the tool</h3>"
        + _notes_table(
            ("Answer", "What you learn", "Where in the tool"),
            (
                (f"{i + 1} · {esc(ANSWERS[i])}", esc(a), esc(b))
                for i, (a, b) in enumerate(answer_rows)
            ),
        ),
    )

    # 3. What is counted, and the data behind it
    deck.use(base_got)
    states = data.live("GET", "/states") or data.saved("states.json")
    sv = deck.use(states) or {}
    st_names = [s.get("name", s.get("code")) for s in sv.get("states", [])]
    prov = data.either([f"{st}/provenance.json"], f"/provenance?state={st}")
    pv = deck.use(prov) or {}
    tiers: dict[int, int] = {}
    for s in pv.get("sources", []):
        tiers[s.get("tier", 0)] = tiers.get(s.get("tier", 0), 0) + 1
    tier_words = [
        f"{deck.n(str(tiers[t]), f'{st} sources at this tier', prov)} "
        f"{esc(TIER_SHORT.get(t, 'other'))}"
        for t in sorted(tiers)
        if tiers[t]
    ]
    window = deck.n(span_years, "five-year window", base_got, "explanation.span")
    deck.add(
        kick(1),
        "We count homes authorized by building permits, " + html.unescape(window),
        '<div class="two hero-two"><div>'
        + _hero(window, "five years, summed")
        + "</div><div>"
        + _points(
            [
                "The Census Bureau's Building Permits Survey, the same in every county.",
                "Public data only: "
                f"{deck.n(str(len(st_names)), 'states the code runs', states)} states, one code.",
            ]
            + ([f"{esc(name)}: " + _and(tier_words) + " sources."] if tier_words else [])
        )
        + "</div></div>",
        detail="<h3>Why permits</h3>"
        + _ul(
            [
                "Published the same way for every county in every state.",
                "Out within months, so we can check the baseline against what happened.",
                "A permit is the first step a rule change moves. Not every permit becomes a home.",
            ]
        )
        + "<h3>States the code runs</h3><p>"
        + esc(", ".join(st_names))
        + "</p><p>One script, make data STATE=PA, downloads and checks every file. No data is "
        "stored in the repository.</p>",
    )

    # 4. The five reforms, as the Challenge defines them. The Challenge's own numbers (ADU size,
    # homes per lot, storeys, the fee total and the cut) are the ledger's benchmark entries,
    # the same file the Overview reads, each citing the Handbook.
    titles = {
        k: (
            (((runs[k].value if runs[k] else {}) or {}).get("reform_results") or {}).get(k) or {}
        ).get("title", k)
        for k in BENCHMARKS
    }
    for k in BENCHMARKS:
        deck.use(runs[k])
    bench_led = data.either(["ledger.json"], "/ledger")
    bench = {
        p.get("id"): p
        for p in (deck.use(bench_led) or {}).get("parameters", [])
        if p.get("kind") == "benchmark"
    }

    def given(pid: str, write: Callable[[float], str] = num) -> str:
        """One benchmark value as the Challenge sets it (its central), else a dash."""
        v = (bench.get(pid) or {}).get("central")
        if not isinstance(v, int | float):
            return "-"
        return deck.n(write(float(v)), f"benchmark {pid}", bench_led)

    adu_parking = (bench.get("adu.added_parking_spaces") or {}).get("central")
    parking_words = (
        "no extra parking"
        if adu_parking == 0
        else f"{given('adu.added_parking_spaces')} added parking spaces per ADU"
    )
    deck.add(
        kick(1),
        "Five reforms, exactly as the Challenge defines them",
        '<ol class="steps reforms">'
        f"<li><b>{esc(titles['adu'])}.</b> {given('adu.units_per_lot')} ADU per lot; "
        f"at least {given('adu.min_size_sqft')} sq ft; {parking_words}.</li>"
        f"<li><b>{esc(titles['missing_middle'])}.</b> {given('missing_middle.min_units')} to "
        f"{given('missing_middle.max_units')} homes on single-home lots; up "
        f"to {given('missing_middle.max_storeys')} storeys.</li>"
        f"<li><b>{esc(titles['tod'])}.</b> More height or floor area near major transit stops."
        "</li>"
        f"<li><b>{esc(titles['parking'])}.</b> Residential parking minimums removed.</li>"
        f"<li><b>{esc(titles['fees'])}.</b> A "
        f"{given('fees.fee_cut_share', lambda v: show(v, 'share'))} cut to every fee, from "
        f"{given('fees.fee_total_per_unit', lambda v: '$' + num(v))} per home.</li></ol>",
        detail="<p>ADUs: detached and semi-detached ADUs are allowed, on lots with a "
        "single-family home. Transit: the stop and the distance are defined and justified in "
        "the methods. Parking: we say what parking builders still provide. Fees: the cut "
        "applies across every fee category, from the Challenge's assumed fee total. Each "
        "reform has one headline result; other versions sit one click away in the tool.</p>",
    )

    # 5. Current law and the bills that did not pass
    _law_slide(data, deck, st, runs)

    # 6. Baseline and the contest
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
        )[:3]
    )
    base_span = deck.n(span(b), "baseline range", base_got, "baseline")
    n_rules = deck.n(str(len(vv.get("rows", []))), "rules in the contest", val)
    deck.add(
        kick(2),
        f"With no reform, {name} would permit {html.unescape(base_span)} homes",
        _hero(
            base_span,
            f'homes, {esc(span_years)}; middle estimate <span class="fig">'
            f"{deck.n(homes((b or {}).get('p50')), 'baseline middle', base_got, 'baseline.p50')}"
            "</span>",
        )
        + _points(
            [
                f"The best of {n_rules} simple rules, each tried on every past five-year window.",
                "This is the line every reform is measured against.",
            ]
        ),
        detail=f"<p>{_pick_words(vv, deck, val)}</p><h3>The best three rules on past years</h3>"
        "<table><tr><th>Rule</th><th>Past cases</th><th>Typical miss</th>"
        f"<th>County ranges caught the real total</th></tr>{rows}</table>"
        "<p>Typical miss: how far off a rule was in a typical past case; smaller is better. A "
        "likely range aims to catch the real total about 8 times in 10.</p>",
    )

    # 7. Overview of the five reforms, and why all five is not their sum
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
    # Why "all five together" is not the sum: the package run's own first limit, in its words.
    pk = runs["package"]
    pv_ = deck.use(pk)
    together = ((pv_ or {}).get("package") or {}).get("combined")
    add_up = " ".join(_limits(pv_, "package", 1))
    deck.add(
        kick(2),
        (
            "All five reforms together would add "
            + html.unescape(deck.n(span(together), "added homes, package (title)", pk, "added"))
            + " homes"
        )
        if together
        else f"Homes added by each reform in {name}, {span_years}",
        f'<div class="chart-wide">{range_chart(over_rows)}</div>'
        '<p class="key">Bar: likely range. Tick: middle estimate. In brackets: share of the '
        "baseline.</p>",
        detail=f"<p>{esc(span_years)}.{_leads_html(leads)}"
        + (
            f" Together is not the plain sum: {esc(add_up[:1].lower() + add_up[1:])}"
            if add_up
            else ""
        )
        + "</p>",
    )

    # 8-12. One slide per reform
    alt = data.either([f"{st}/alternatives.json"], f"/states/{st}/alternatives")
    for k in BENCHMARKS:
        _reform_slide(data, deck, k, runs[k], span_years, alt)

    # 13. Where: all five together, county by county
    mp = data.saved(f"{st}/maps/package.json")
    ol = data.saved(f"{st}/outlines.json")
    mv, ov = deck.use(mp), deck.use(ol)
    dist = data.live("GET", f"/states/{st}/districts")
    dv = deck.use(dist) if dist else None
    where_detail = ""
    if mv and ov:
        classes, edges = quintile_classes(
            {c["fips"]: (c.get("change") or {}).get("p50") for c in mv.get("counties", [])}
        )
        top = sorted(mv["counties"], key=lambda c: -(c.get("added") or {}).get("p50", 0))[:5]
        legend = "".join(
            f'<li><span class="sw m-q{i + 1}"></span>{esc(pct(lo))} to {esc(pct(hi))}</li>'
            for i, (lo, hi) in enumerate(edges)
        )
        top_rows = [
            f"<b>{esc(c['name'])}</b><br>{deck.n(span(c['added']), 'county added', mp)}"
            for c in top[:3]
        ]
        where_body = (
            f'<div class="two map-two"><div>{county_map(ov, classes)}'
            f'<ul class="legend">{legend}</ul></div><div>'
            "<h3>Most added homes (likely range)</h3>"
            + _points(top_rows)
            + '<p class="key">Map colour: added homes as a share of the county\'s own '
            "baseline (middle estimate).</p></div></div>"
        )
        where_detail = (
            "<h3>Next two counties</h3>"
            + _ul(
                html.unescape(f"{c['name']}: {deck.n(span(c['added']), 'county added', mp)}")
                for c in top[3:]
            )
            + (
                "<p>Each of the "
                f"{deck.n(str(dv.get('district_count')), 'districts', dist)} state House "
                "districts gets a one-page brief.</p>"
                if dv
                else ""
            )
        )
        where_title = f"All five together add the most homes in {top[0]['name']}" if top else ""
    else:
        where_body = _pending_box("The county map appears here once it is exported.")
        where_title = ""
    deck.add(
        kick(3),
        where_title or "All five together, county by county",
        where_body,
        detail=where_detail,
    )

    # 14. Five years, county by county (the projection export)
    _projection_slide(data, deck, st, ov)

    # 15. How an estimate is built: four steps
    _why_slide(data, deck, st, runs)

    # 16. Fee money per added home and what-ifs
    fee_readouts = _cost_slide(data, deck, st, runs)

    # 17. Evidence grades
    _grades_slide(data, deck, st)

    # 18. How the evidence was checked (the public evidence register)
    _register_slide(data, deck)

    # 19. Honest back-test by place. County size rows: the measured reliability of the shipped
    # county ranges by size class at each start year (validation.json reliability.county_ranges
    # .groups), the same counts the Overview prints (section 4.2). Named counties: the
    # error-by-place study (by_place), which also gives their typical error.
    bp = vv.get("by_place") or {}
    rel_groups = ((vv.get("reliability") or {}).get("county_ranges") or {}).get("groups") or {}
    size_rows = []
    for key in ("small", "medium", "large"):
        g = rel_groups.get(key) or {}
        if g.get("cases") and g.get("coverage") is not None:
            caught = f"{g['covered']:,} of {g['cases']:,} ({round(100 * g['coverage'])}%)"
            size_rows.append((f"{key.capitalize()} counties", g["coverage"], caught))
    named = [
        g
        for g in bp.get("groups", [])
        if g.get("dimension") == "named"
        and g.get("group") != "rest of the state"
        and g.get("coverage") is not None
    ]
    chart = bars(
        size_rows + [(g["group"], g["coverage"], g.get("caught_text", "")) for g in named],
        target=0.8,
        label_w=230,
        width=560,
        text_w=230,
    )
    deck.use(val)
    for label, _, caught in size_rows:
        deck.n(caught, f"back-test coverage, {label.lower()} (size at each start year)", val)
    for g in named:
        deck.n(g.get("caught_text", ""), f"back-test coverage, {g['group']}", val)
    state_rel = (vv.get("reliability") or {}).get("state_range") or {}
    state_big = (
        deck.n(
            f"{state_rel['covered']:,} of {state_rel['cases']:,}",
            "back-test, state range caught",
            val,
            "reliability.state_range",
        )
        if state_rel.get("cases")
        else ""
    )
    rel_lines = [
        f"<p>{deck.n(t, 'reliability line', val, 'reliability')}</p>" for t in reliability_lines(vv)
    ]
    named_errors = [
        f"{esc(g['group'])}: "
        + deck.n(g.get("error_text", ""), f"back-test error, {g['group']}", val)
        for g in named
        if g.get("error_text")
    ]
    deck.add(
        kick(4),
        "Where the baseline has missed, we say so by name",
        (
            '<div class="hero-row">'
            + _hero(state_big, "past state five-year totals caught by the likely range")
            + "</div>"
            if state_big
            else _pending_box("The state back-test appears here once it is exported.")
        )
        + "<h3>Counties are harder: county ranges that caught the real total (dashed line: "
        f'the aim)</h3><div class="chart-wide chart-bt">{chart}</div>',
        detail="".join(rel_lines)
        + (f"<p>Typical miss: {'; '.join(named_errors)}.</p>" if named_errors else "")
        + (f"<p>{esc(bp['limits'])}</p>" if bp.get("limits") else ""),
    )

    # 20. Validation and the national county model (one slide)
    _validation_slide(data, deck, st)

    # 21. The registered model comparison
    _study_slide(data, deck)

    # 22. ADUs or fees first? The near tie
    _near_tie_slide(data, deck, st, runs)

    # 23. Sparse data
    _sparse_slide(data, deck, runs, name)

    # 24. Limits
    deck.use(base_got)
    lims = _limits(base_run, "general", 6)
    deck.add(
        kick(4),
        "What these estimates cannot tell you",
        _ul(lims[:5] or ["-"], "points"),
        detail=_ul(lims[5:]),
    )

    # 25. The interface (pictures of the two panels), share and export
    shots = interface_files(screens)
    deck.add(
        kick(5),
        "Question on the left, answer on the right"
        if shots
        else "Share and export: one run, five outputs",
        _interface_body(shots) if shots else _usability_body(screens),
        detail="<h3>Two panels, one order</h3>" + _ul(INTERFACE_LINES) if shots else "",
    )

    # 26. Transparency and replicability
    _working_slide(data, deck, st, runs)

    # 27. Old against new (the restatement table)
    _restatement_slide(data, deck, st, {**runs, "baseline": base_got})

    # 28. What it means for a state: the findings above, in one place
    _policy_slide(data, deck, st, runs, fee_readouts)

    # 29. Next: one line per reform and one for every scenario; the twelve steps in the notes.
    def group(heading: str) -> str:
        return f'<div class="next-group"><h3>{esc(heading)}</h3>{_ul(NEXT_STEPS[heading])}</div>'

    deck.add(
        kick(5),
        "Where the tool goes from here",
        '<div class="two next">'
        + "".join(
            "<div>"
            + "".join(
                f'<div class="next-group"><h3>{esc(h)}</h3><p>{esc(NEXT_SHORT[h])}</p></div>'
                for h in col
            )
            + "</div>"
            for col in (NEXT_LEFT, tuple(h for h in NEXT_STEPS if h not in NEXT_LEFT))
        )
        + "</div>",
        detail="".join(group(h) for h in NEXT_STEPS),
    )

    # 30. Close: where to find the tool and the code (words only).
    deck.add(
        "VisionHousing",
        "Try it, check it, build on it",
        '<ul class="links">'
        f'<li><span>Live tool</span><a href="{esc(LINKS["tool"])}">'
        f"{esc(LINKS['tool'].removeprefix('https://'))}</a></li>"
        f'<li><span>Code and methods</span><a href="{esc(LINKS["code"])}">'
        f"{esc(LINKS['code'].removeprefix('https://'))}</a></li></ul>"
        '<p class="sub">Open source. Public data. Every number traceable.</p>',
        kind="title",
    )


NEXT_STEPS: dict[str, list[str]] = {
    "ADUs": [
        "Read a sample of town codes to measure where ADUs are already legal.",
        "Collect ADU applications, permits and occupancy records to pin down take-up.",
    ],
    "Missing middle": [
        "Read town zoning and parcel records to replace the statewide single-family share.",
        "Check rental and for-sale designs against real lot sizes, permits and sales.",
    ],
    "Transit-oriented density": [
        "Add regional building costs and station-area rents; check against local permits.",
        "Track funded transit openings by year against the service actually run.",
    ],
    "Parking reduction": [
        "Sample approved plans for the parking required and the parking built.",
        "Compare lender rules and local costs for surface and garage parking.",
    ],
    "Fee reduction": [
        "List each town's real fees by building type.",
        "Track grants, tax credits, vouchers and loans apart from fees.",
    ],
    "Cross-scenario improvements": [
        "Label every input: local evidence, official law, borrowed data, judgement or not "
        "measured.",
        "Check county ranges on more separate periods and say how much history exists.",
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
    """The bills scored as what-ifs, with their status; current law in the notes.

    A bill's status line is the law record's own text (``ST/implementation.json``,
    ``line``), so a bill that did not pass says so in the record's words.
    """
    imp = data.either([f"{st}/implementation.json"], f"/implementation/{st}")
    iv = deck.use(imp) or {}
    status = {r.get("provision_id"): r for r in iv.get("rows", [])}
    in_force = [r for r in iv.get("rows", []) if r.get("level") != "state"][:3]
    lines = [str(r.get("citation", "")) for r in in_force if r.get("citation")]
    for t in lines:
        deck.n(t, "law timeline row", imp)
    bills = [(k, data.run(k)) for k in ("pa_hb2186", "pa_sb1346")]
    bills = [(k, g) for k, g in bills if g]
    body, extra = "", ""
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
            items.append(f"<b>{esc(label)}</b>: {deck.n(word, f'{k} status', imp)}")
        bg = data.saved(f"{st}/adu-budget-grid.json")
        body = (
            "<h3>Added homes if each bill had passed (likely range)</h3>"
            f'<div class="chart-wide">{_chart_of(rows_b)}</div>' + _points(items)
        )
        extra = budget_note((deck.use(bg) or {}).get("view") or {}, deck, bg)
    deck.add(
        kick(1),
        "A bill that is not law never changes the baseline",
        body or _pending_box("No bill runs in this build."),
        detail="<h3>Local rules already read</h3>"
        + (_ul(lines) if lines else "<p>Timeline not in this build.</p>")
        + "<p>Where a local rule is read, the tool uses its real legal status. Where none is "
        "read, the status is unknown, not “no rule”.</p>" + extra,
    )


def _reform_slide(
    data: Data, deck: Deck, k: str, g: Got | None, span_years: str, alt: Got | None
) -> None:
    """One reform: the range, the verdict and the input that moves it most.

    The other drivers, the limits, homes authorized against net, and the variants sit in the
    slide's notes.
    """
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
    for x in items:
        deck.n(f"{homes(x['total_low'])} / {homes(x['total_high'])}", f"driver {x['parameter']}", g)
    lim = _limits(rv, k, 2)
    head = (rr.get("accounting") or {}).get("headline") or {}
    comp = ((rr.get("accounting") or {}).get("records") or {}).get("comparable")
    scope_html = ""
    if head.get("scope") and head.get("is_comparable") is False and comp:
        scope_html = (
            f"<p>Counted as {esc(head['scope'])}. On the permit survey's own "
            f"definition: {deck.n(span(comp), f'comparable {k}', g)} (middle "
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
            f"<p><b>Variants:</b> {deck.n(s['count_text'], f'{k} alternatives', alt)}"
            f". {deck.n(swing, f'{k} widest swing', alt)}.</p>"
        )
    zero = measured_zero(rr)
    big = deck.n(MEASURED_ZERO if zero else span(rr["added"]), f"added homes {k}", g, "added")
    label = (
        f"more homes, {esc(span_years)}: measured, and it adds none"
        if zero
        else f"more homes, {esc(span_years)}; middle estimate "
        f'<span class="fig">{deck.n(homes(rr["added"].get("p50")), f"middle {k}", g)}</span>'
        f"<br>{deck.n(span(rr.get('pct_change'), pct), f'share of baseline {k}', g)}"
        " of the baseline"
    )
    right = (
        "<h3>What moves the answer most</h3>"
        + tornado(items[:1], drv.get("central_total"))
        + '<p class="key">Added homes as this one input moves from its low to its high value.'
        "</p>"
        if items
        else ""
    )
    deck.add(
        kicker,
        f"{rr['title']}: measured, adds none"
        if zero
        else f"{rr['title']}: {html.unescape(big)} more homes",
        '<div class="two hero-two"><div>'
        + _hero(big, label, "big")
        + (f'<p class="verdict">In short: {esc(verdict)}.</p>' if verdict else "")
        + f"</div><div>{right}</div></div>",
        detail=scope_html
        + _gross_net_html(rr, k, deck, g)
        + ("<h3>What it cannot tell you</h3>" + _ul(lim) if lim else "")
        + (
            "<h3>The inputs that move it most</h3>"
            + _ul(
                f"{x['label']}: {homes(x['total_low'])} at its low value, "
                f"{homes(x['total_high'])} at its high value"
                for x in items
            )
            if items
            else ""
        )
        + variants,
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
        '<p class="note"><b>Homes authorized:</b> '
        f"{deck.n(span(auth), f'{k} authorized', g, 'gross_net.authorized')} (middle "
        f"{deck.n(homes(auth.get('p50')), f'{k} authorized middle', g, 'gross_net.authorized')})"
        f"; <b>net of homes removed:</b> "
        f"{deck.n(span(net), f'{k} net', g, 'gross_net.net_stock')} (middle "
        f"{deck.n(homes(net.get('p50')), f'{k} net middle', g, 'gross_net.net_stock')}).</p>"
    )


def _projection_slide(data: Data, deck: Deck, st: str, outlines: Any) -> None:
    """Five years, county by county: the projection export's map at three years.

    Three maps (first, middle and last year) of the homes all five reforms add so far, per
    1,000 homes, in the export's own fixed classes; the statewide year-by-year line sits in
    the notes. Every number and class is the export's (``ST/projection/package.json``);
    without it the slide shows the deck's usual pending box.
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
    line_rows = [
        (
            deck.n(str(r["year"]), "projection year", got),
            deck.n(_shown_range(base_by.get(r["year"])), "baseline year range", got),
            deck.n(_shown_range(r), "added year range", got, "series.added.state.year"),
        )
        for r in state_rows
    ]
    total = ((added.get("state") or {}).get("cumulative") or [{}])[-1]
    total_text = deck.n(
        str((total.get("shown") or {}).get("range", "-")).replace(" homes", ""),
        "added cumulative range",
        got,
    )
    if total.get("year") and (total.get("shown") or {}).get("range"):
        title = (
            f"Added homes build up year by year, to {html.unescape(total_text)} by "
            f"{html.unescape(deck.n(str(total['year']), 'projection year', got, 'years'))}"
        )
    deck.add(
        kick(3),
        title,
        '<div class="proj3">' + "".join(maps) + "</div>"
        f'<ul class="legend legend-c">{legend}</ul>'
        '<p class="key">Homes all five reforms have added so far, per 1,000 homes (middle '
        "estimate).</p>",
        detail="<h3>Year by year, statewide</h3>"
        + _notes_table(("Year", "Baseline, statewide", "Added by all five"), line_rows),
    )


def _shown_range(row: dict[str, Any] | None) -> str:
    """The export's own shown likely range of one year row (``shown.range``), or ``-``.

    The table's heads say "homes", so the unit word is dropped from each cell.
    """
    return str(((row or {}).get("shown") or {}).get("range") or "-").replace(" homes", "")


def _why_slide(data: Data, deck: Deck, st: str, runs: dict[str, Got | None]) -> None:
    """How an estimate is built, in four steps; the leading reform's funnel in the notes.

    The lead is the first reform in the saved ranking's order (``ST/comparisons/ranking.json``);
    the funnel steps and the number of draws are that run's own records.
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
            f"<li>{esc(s['label']['text'])}: "
            f"<b>{deck.n(val, f'funnel {lead} step', g, s.get('ref', ''))}</b></li>"
        )
    draws = (rv.get("draws")) or None
    futures = deck.n(f"{draws:,}", "draws per run", g, "draws") if draws else "many"
    deck.add(
        kick(3),
        "How an estimate is built, in four steps",
        '<ol class="steps big-steps">'
        "<li>Start from the baseline: what would be permitted with no reform.</li>"
        "<li>Follow each reform from lots allowed to homes permitted.</li>"
        f"<li>Run {futures} possible futures, the same ones with and without the reform.</li>"
        "<li>Report the likely range: 8 futures in 10 fall inside it.</li></ol>",
        detail=f"<h3>Example: {esc(title)}</h3>"
        + (f"<ol>{''.join(steps)}</ol>" if steps else "<p>No funnel in this run.</p>"),
    )


def _cost_slide(
    data: Data, deck: Deck, st: str, runs: dict[str, Got | None]
) -> tuple[Got | None, dict[str, Any]]:
    """Fee money per added home, with the what-if dials in the notes.

    Returns the fee run and its readouts.
    """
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
    cost_text = ""
    detail = ""
    if cost:
        cost_text = deck.n(span(cost, money), "cost per added home", fg, "readouts.cost_per_added")
        body = _hero(cost_text, "fee money given up for each extra home", "big") + _points(
            [
                f"Only {deck.n(span(to_added, rec_share), 'share to added homes', fg)} of it "
                "goes to homes that would not have been built anyway.",
                "A fee cut applies to every permitted home, not only the extra ones.",
            ]
            if to_added
            else []
        )
        if rev:
            given_up = deck.n(span(rev, money), "revenue given up", fg)
            detail = f"<p>Fee money given up in all: {given_up}.</p>"
    else:
        body = _pending_box("The cost per added home appears here after the final export.") + (
            '<p class="lead">A fee cut applies to every permitted home, not only the extra ones. '
            "So most of the money given up goes to homes that would be built anyway.</p>"
        )
    detail += "<h3>What if the cut were bigger or smaller?</h3>" + (
        _what_ifs(cv, deck, comps)
        if cv
        else "<p>Results at other cut levels appear here once they are exported.</p>"
    )
    deck.add(
        kick(3),
        f"A fee cut gives up {html.unescape(cost_text)} in fees per extra home"
        if cost_text
        else "A fee cut has a price per extra home",
        body,
        detail=detail,
    )
    return fg, ro


def _policy_slide(
    data: Data,
    deck: Deck,
    st: str,
    runs: dict[str, Got | None],
    fee: tuple[Got | None, dict[str, Any]],
) -> None:
    """What the numbers mean for a state, each line built from a record shown earlier.

    The largest single reform (the highest middle estimate among the reforms measured), all
    five together, the fee money per extra home, and the ADUs-or-fees near tie with the input
    that decides it (the saved ranking's first switch point, named by its ledger label).
    """
    lines = []
    best = None
    for k in BENCHMARKS:
        g = runs[k]
        rr = (((g.value if g else None) or {}).get("reform_results") or {}).get(k) or {}
        if (
            rr.get("shown") is False
            or measured_zero(rr)
            or _missing((rr.get("added") or {}).get("p50"))
        ):
            continue
        if best is None or rr["added"]["p50"] > best[2]["added"]["p50"]:
            best = (k, g, rr)
    if best:
        k, g, rr = best
        deck.use(g)
        lines.append(
            f"<b>Largest single reform:</b> {esc(rr['title'])}, "
            f"{deck.n(span(rr['added']), f'largest reform {k}', g, 'added')} more homes (middle "
            f"{deck.n(homes(rr['added']['p50']), f'largest reform middle {k}', g)})."
        )
    pk = runs["package"]
    pkg = (((pk.value if pk else None) or {}).get("package")) or {}
    if pkg.get("combined"):
        deck.use(pk)
        lines.append(
            "<b>All five together:</b> "
            f"{deck.n(span(pkg['combined']), 'package added (policy)', pk, 'added')} more homes"
            + (
                f", {deck.n(span(pkg['pct_change'], pct), 'package share (policy)', pk)} above "
                "the baseline."
                if pkg.get("pct_change")
                else "."
            )
        )
    fg, ro = fee
    if ro.get("cost_per_added_home"):
        deck.use(fg)
        to_added = ro.get("share_to_added_homes")
        lines.append(
            "<b>Fee cuts:</b> "
            f"{deck.n(span(ro['cost_per_added_home'], money), 'cost per added home (policy)', fg)}"
            " in fee money per extra home"
            + (
                f"; only {deck.n(span(to_added, rec_share), 'share to added (policy)', fg)} of "
                "it reaches homes that would not be built anyway."
                if to_added
                else "."
            )
        )
    rk = data.saved(f"{st}/comparisons/ranking.json")
    rv = ((rk.value if rk else None) or {}).get("ranking") or {}
    pair = next(
        (p for p in rv.get("pairs") or [] if {p.get("higher"), p.get("lower")} == {"adu", "fees"}),
        None,
    )
    if pair and pair.get("near_tie"):
        deck.use(rk)
        flip = next(
            (
                f
                for f in rv.get("flip_points") or []
                if {f.get("leader"), f.get("other")} == {"adu", "fees"}
            ),
            None,
        )
        led = data.either(["ledger.json"], "/ledger")
        labels = {
            p.get("id"): p.get("label")
            for p in ((led.value if led else None) or {}).get("parameters", [])
        }
        label = labels.get(flip.get("parameter")) if flip else None
        if label:
            deck.use(led)
        lines.append(
            "<b>ADUs or fees:</b> too close to call"
            + (f"; it turns on one input: {esc(label[:1].lower() + label[1:])}." if label else ".")
        )
    lines.append("<b>Plan for the likely range,</b> not the middle estimate alone.")
    deck.add(
        kick(5),
        "What this means for a state",
        _points(lines),
        notes=ADU_FEES_NOTE if best and best[0] in ("adu", "fees") else "",
    )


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
    # The national ledger, the same file the Overview counts (assumptions/parameters.yaml).
    led = data.either(["ledger.json"], "/ledger")
    lv = deck.use(led) or {}
    params = lv.get("parameters", [])
    judged = sum(1 for p in params if p.get("kind") == "judgement")
    bare = sum(1 for p in params if not p.get("source"))
    tiles = (
        '<div class="grades">'
        + "".join(
            f'<div class="grade-tile"><span class="g">{g}</span>'
            f"<span>{esc(GRADE_NAMES[k])}</span></div>"
            for k, g in grades
        )
        + "</div>"
        if grades
        else _pending_box("Evidence grades appear here once they are exported.")
    )
    judgement = (
        _points(
            [
                f"{deck.n(str(judged), 'ledger judgement parameters', led)} of the "
                f"{deck.n(str(lv.get('count', len(params))), 'ledger parameters', led)} inputs "
                "are team judgement, each with a low, a central and a high value."
            ]
        )
        if params
        else ""
    )
    deck.add(
        kick(4),
        "Every number carries an evidence grade",
        f"<h3>Grades, {esc(data.state)}</h3>{tiles}{judgement}",
        detail=f"<h3>What a grade means</h3><p>{grade_note or '-'}</p>"
        + (
            f"<p>{deck.n(str(bare), 'ledger parameters with no source', led)} inputs have no "
            "source attached yet.</p>"
            if params
            else ""
        ),
    )


ADU_FEES_NOTE = (
    "Speaker note: the ADUs-or-fees line follows the current saved runs. A correction to the "
    "construction cost of an ADU is under review; if it is adopted, this line changes, and the "
    "deck is rebuilt from the new runs before it is presented."
)
"""Speaker note on every slide that states which of ADUs and fees adds more (words only)."""


def _near_tie_slide(
    data: Data, deck: Deck, st: str, runs: dict[str, Got | None] | None = None
) -> None:
    """ADUs or fees first? The share of draws, and the input that decides it.

    The share, the pair sentence and the switch points are the saved ranking's
    (``ST/comparisons/ranking.json``); the input's name is its ledger label. Nothing is typed.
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
        for f in flips[:2]
    )
    titles = {
        k: (
            (((runs or {}).get(k).value if (runs or {}).get(k) else {}) or {}).get("reform_results")
            or {}
        )
        .get(k, {})
        .get("title", k)
        for k in ("adu", "fees")
    }
    led = data.either(["ledger.json"], "/ledger")
    labels = {
        p.get("id"): p.get("label")
        for p in ((led.value if led else None) or {}).get("parameters", [])
    }
    turn = labels.get(flips[0].get("parameter")) if flips else None
    if turn:
        deck.use(led)
    share_text = pair.get("share_text")
    hero = (
        _hero(
            deck.n(share_text, "ADU vs fees share of draws", got, "ranking.pairs"),
            f"of the modelled draws, {esc(titles[pair['higher']])} adds more homes than "
            f"{esc(titles[pair['lower']])}",
        )
        if share_text
        else f'<p class="lead">{deck.n(pair["text"], "ADU vs fees pair", got, "ranking.pairs")}</p>'
    )
    deck.add(
        kick(4),
        "ADUs or fees first? Too close to call" if tie else "ADUs or fees first?",
        hero
        + _points(
            ([f"It turns on one input: {esc(turn[:1].lower() + turn[1:])}."] if turn else [])
            + (
                ["So pick between the two on that input, not on the middle estimate."]
                if tie
                else []
            )
        ),
        notes=ADU_FEES_NOTE,
        detail=(
            f"<p>{deck.n(pair['text'], 'ADU vs fees pair', got, 'ranking.pairs')}</p>"
            if share_text
            else ""
        )
        + ("<h3>The inputs that decide it</h3>" + f"<ul>{flip_html}</ul>" if flip_html else "")
        + (
            "<h3>All five reforms</h3>"
            f"<p>{deck.n(rv['headline'], 'ranking headline', got, 'ranking.headline')}</p>"
            if rv.get("headline")
            else ""
        ),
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
    short_formula = formula[:160] + ("..." if len(formula) > 160 else "")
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
        '<p class="lead">Open any number in the tool: you see its formula and the receipt '
        "that rebuilds it. Example, the ADU estimate:</p>"
        f'<p class="formula">{deck.n(short_formula, "ADU formula", adu)}</p>'
        + _points(
            [
                "The estimate calls no AI model. The engine is fixed, seeded arithmetic.",
                "The screens' explanations are written by fixed rules from its records.",
            ]
        ),
        detail="<h3>Reproduce receipt</h3>"
        f"<p>{deck.n(receipt, 'reproduce command', rep or adu)}</p>"
        "<h3>One command each</h3>"
        + _notes_table(
            ("Command", "What it does"), ((f"make {esc(t)}", esc(d)) for t, d in targets)
        )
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
        ),
    )


USABILITY_LINES = [
    "One Share and export menu on every screen: slides, a brief, a table and a link.",
    "A missing number always says why, in one word.",
    "Keyboard, screen reader and phone layout are tested in a real browser.",
    "A copy runs from saved files with no server, so anyone can open it.",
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
            '<p class="note shots-note">Pictures of the running tool; every number in them is '
            "the tool's own text.</p>"
        )
    return (
        '<div class="grid5">'
        '<div class="card"><h3>Result</h3><p>One reform or all five; the baseline and its '
        "likely range.</p></div>"
        '<div class="card"><h3>Why</h3><p>The decision step by step, what the law changes '
        "on the map, the drivers and limits.</p></div>"
        '<div class="card"><h3>Compare</h3><p>Pick reforms: side by side and together.</p></div>'
        '<div class="card"><h3>A county</h3><p>Click one on the map: its census tracts, its '
        "result and its facts.</p></div>"
        '<div class="card"><h3>Methods &amp; GitHub</h3><p>Back-test, data report card, '
        "assumptions and sources.</p></div></div>" + _ul(USABILITY_LINES)
    )


def budget_note(bview: dict[str, Any], deck: Deck, got: Got | None) -> str:
    """The budget-capped ADU financing note: the program's own homes, never the law's.

    One tested cell: the largest appropriation at the largest award. The note gives what the
    program adds on its own and, with the law change on, the program's own addition
    (``program_added``: against the law change alone, paired per draw), never the cell's
    ``added``, which counts the law's homes too. Every number is the view's own shown text.
    """
    cells = {(c["arm"], c["appropriation"], c["award"]): c for c in bview.get("cells", [])}
    pick = max(((a, w) for arm, a, w in cells if arm == "finance_only"), default=(None, None))
    prog, both = cells.get(("finance_only", *pick)), cells.get(("both", *pick))
    if not (prog and both and prog.get("added") and both.get("added")):
        return ""
    own = both.get("program_added")
    own_html = (
        " With the ADU law change too, the program's own share is "
        f"{deck.n(own['likely'], 'capped program own addition with law', got)} homes."
        if own
        else ""
    )
    return (
        '<p class="note"><b>A capped ADU financing program</b> ('
        f"{deck.n(prog['appropriation_text'], 'budget appropriation', got)}, "
        f"{deck.n(prog['award_text'], 'budget award', got)} per award) adds "
        f"{deck.n(prog['added']['likely'], 'capped program added', got)} homes on its own."
        f"{own_html}</p>"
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

    The slide shows the baseline and all five together, first edition against this one, and
    the main reasons; the notes hold every row. The new column is checked against this
    export's own records: a row whose new value differs from the export is flagged (the table
    was made from a different run).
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
    cited: dict[str, int] = {}
    body_rows = []
    keys = []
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
        for c in r.get("causes", []):
            cited[c] = cited.get(c, 0) + 1
        keys.append(key)
        body_rows.append(
            (
                esc(names.get(key) or key),
                deck.n(old, f"{key} first edition", got),
                deck.n(new, f"{key} this edition", new_src),
            )
        )
    # The causes the table names most often (ties keep the table's order), the rest counted.
    top = sorted(cited, key=lambda c: -cited[c])[:RESTATED_CAUSES]
    rest = len(cited) - len(top)
    causes_html = (
        "<h3>Main reasons</h3>"
        + _ul((c[:1].upper() + c[1:] for c in top), "points")
        + (
            f'<p class="key">And {deck.n(str(rest), "other causes", got)} smaller '
            f"{'change' if rest == 1 else 'changes'}, each named in the restatement table.</p>"
            if rest
            else ""
        )
        if top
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
    head = (
        "<tr><th>Homes: middle (likely range)</th><th>First edition</th><th>This edition</th></tr>"
    )
    main = [row for key, row in zip(keys, body_rows, strict=True) if key in ("baseline", "package")]
    deck.add(
        kick(5),
        "What changed since the first edition",
        '<div class="restated">'
        f'<table class="big-table">{head}'
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in main)
        + f"</table>{differ_html}{causes_html}</div>",
        detail="<h3>Every row</h3>"
        + _notes_table(
            ("Homes: middle (likely range)", "First edition", "This edition"), body_rows
        ),
    )


RESTATED_CAUSES = 3
"""How many of the restatement's causes the slide names (the most cited first)."""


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


def _pick_words(validation: dict[str, Any], deck: Deck, got: Got | None) -> str:
    """Why the shipped rule won, in the words of the contest's own record (``winner_reason``).

    The written rule: among rules whose P10-P90 ranges caught the real total in the target
    band of past cases, the smallest typical miss wins; with none in the band, the rule whose
    coverage is closest to 80% wins. The slide says which branch picked this state's rule.
    """
    contest = validation.get("contest") or {}
    band = contest.get("coverage_band") or []
    reason = str(contest.get("winner_reason") or "")
    if len(band) == 2:
        lo, hi = (deck.n(f"{round(100 * float(x))}%", "contest coverage band", got) for x in band)
        if reason == "closest coverage":
            return (
                f"No rule's ranges caught the real total in {lo} to {hi} of past cases, so the "
                "rule whose share came closest to 80% won."
            )
        if reason == "in band":
            return (
                f"Of the rules whose ranges caught the real total in {lo} to {hi} of past cases, "
                "the one with the smallest typical miss won."
            )
    return "A written rule picked the winner (Overview, section 4.2)."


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
    """The fee-cut dial from the comparisons reply: added homes at each level of the cut."""
    d = ((cv.get("dials") or {}).get("dials") or {}).get("fees_cut")
    if not d:
        return _pending_box("Results at other cut levels appear here once they are exported.")
    rows = [
        f"<li>{esc(lv.get('label', ''))}: {deck.n(span(lv.get('record')), 'dial level', got)}</li>"
        for lv in (d.get("levels") or [])[:5]
    ]
    return f'<p>Added homes at each level of the cut:</p><ul class="bullets">{"".join(rows)}</ul>'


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
    """The main state beside a few states thin on data or on their own law.

    The slide shows the main state and up to four others; the notes hold every saved state
    the thin-state rule names (Wyoming, if only the running tool answers for it), with the
    transit column, which prints "Not measured" where the run says the reform is not shown,
    never a range of zeros. The thin-data tag is the saved state list's own (``states.json``
    ``thin``): no hold-out reliability check of the state's range yet.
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
                deck.n(reform_cell(pv, "tod"), f"{st} TOD added", p, "reform_results.tod"),
            )
        )
    # On the slide: the main state and four more, picked across the kinds (first seen).
    kinds = dict(thin)
    pick: list[int] = [0] if rows else []
    seen_kinds: set[str] = set()
    for i, st in enumerate(shown[1:], 1):
        kind = kinds.get(st, "other")
        if kind not in seen_kinds and len(pick) < 5:
            pick.append(i)
            seen_kinds.add(kind)
    for i in range(1, len(rows)):
        if len(pick) >= 5:
            break
        if i not in pick:
            pick.append(i)
    pick.sort()
    table = "".join(
        f"<tr><td>{esc(rows[i][0])}</td><td>{rows[i][1]}</td><td>{rows[i][2]}</td></tr>"
        for i in pick
    )
    names = {st: _state_label(data, st) for st in shown}
    # National default ranges and no local rule used: the documents' own rule (README
    # states_list), so the slide names the same states, with the readings not yet used.
    try:
        import gen_docs_tables as gdt
    except ImportError:  # pragma: no cover - only when scripts/ is not on the path
        gdt = None
    on_codes = [
        st
        for st, kind in thin
        if gdt and kind in ("defaults", "thin") and st in names and not gdt._local_used(ROOT, st)
    ]
    rights = [names[st] for st, kind in thin if kind == "rights" and st in names]
    applied = [st for st, kind in thin if kind == "applied" and st in names]
    bullets: list[str] = []
    if on_codes:
        bullets.append(
            _and([names[st] for st in on_codes])
            + (" run" if len(on_codes) > 1 else " runs")
            + " on national default ranges: no state reform law was found and no local zoning "
            "rule is used."
        )
    if applied:
        bullets.append(
            _and([names[st] for st in applied])
            + ": enacted state law is read and applied, place by place."
        )
    if rights:
        bullets.append(
            _and(rights) + ": state ADU and parking laws already in force are in the "
            "baseline, so those reforms count only what goes further."
        )
    tag_names = [names[st] for st in shown if st in tagged]
    tag_note = (
        "<p>* Tagged “thin data” in the tool: the state's range has not yet been "
        "checked on held-out years.</p>"
        if tag_names
        else ""
    )
    full = "".join(
        f"<tr><td>{esc(a)}</td><td>{b}</td><td>{c}</td><td>{t}</td></tr>" for a, b, c, t in rows
    )
    deck.add(
        kick(4),
        "The same code runs where data is thin",
        '<table class="big-table"><tr><th>State</th><th>Baseline homes</th>'
        f"<th>All five reforms add</th></tr>{table}</table>"
        '<p class="key">Where a reform cannot be measured, the tool says \u201cNot measured\u201d, '
        "never zero.</p>",
        detail="<h3>Every state</h3>"
        "<table><tr><th>State</th><th>Baseline homes</th><th>All five reforms add</th>"
        f"<th>Transit-oriented density adds</th></tr>{full}</table>"
        + _ul(bullets)
        + tag_note
        + "".join(f"<p>{esc(label)}: {t}</p>" for label, t in tod_notes)
        + _ablation(data, deck),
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
    return "<h3>The main state with national data only</h3>" + "".join(
        f'<p class="note">{deck.n(t, "ablation sentence", got)}</p>' for t in lines
    )


def _validation_slide(data: Data, deck: Deck, st: str) -> None:
    """Outside records and the national county model; the ADU check and table in the notes."""
    evg = data.either(["evidence.json"], "/evidence")
    ev = deck.use(evg) or {}
    pl = data.either([f"{st}/plausibility.json"], f"/plausibility/{st}")
    plv = deck.use(pl) if pl else None
    kinds: dict[str, int] = {}
    for e in ev.get("entries", []):
        kinds[e.get("entry_type", "?")] = kinds.get(e.get("entry_type", "?"), 0) + 1
    kind_text = ", ".join(
        f"{deck.n(str(kinds[t]), f'outside records: {t}', evg)} {word}"
        for t, word in EVIDENCE_KINDS
        if kinds.get(t)
    )
    left = _hero(
        deck.n(str(ev.get("count", "-")), "outside studies", evg),
        "records from other places set and check the take-up ranges",
        "big",
    )
    detail = f"<p>Outside records: {kind_text}.</p>" if kind_text else ""
    if plv:
        adu = ((plv.get("reforms") or {}).get("adu") or {}).get("measures") or []
        if adu:
            m = adu[0]
            mod, band = m.get("model") or {}, m.get("band") or {}
            shown_m, shown_b = mod.get("shown") or {}, band.get("shown") or {}
            detail += (
                f"<p>ADUs, {esc(m.get('label', ''))}: our model "
                f"{deck.n(f'{shown_m.get("p10")} to {shown_m.get("p90")}', 'ADU rate', pl)}; "
                "other places "
                f"{deck.n(f'{shown_b.get("low")} to {shown_b.get("high")}', 'observed', pl)}"
                f" ({esc(band.get('position', ''))} what other places saw).</p>"
            )
            # The record's own reason when the model sits outside the band (plausibility.yaml).
            said = str(m.get("sentence") or "")
            why = said.split("Why: ", 1)[1].strip() if "Why: " in said else ""
            if why:
                detail += f"<p>Why: {deck.n(why, 'plausibility reason', pl)}</p>"
    right, more = _county_model_html(data, deck)
    deck.add(
        kick(4),
        "Checked against other places and a second model",
        f'<div class="hero-row">{left}</div>{right}',
        detail=detail + more,
    )


EVIDENCE_KINDS = (
    ("outcome", "outcomes after a rule change"),
    ("cross_section", "comparisons across places"),
    ("rule", "rule texts"),
)
"""Plain words for the outside-evidence entry types (``evidence.json`` ``entry_type``)."""


def _county_model_html(data: Data, deck: Deck) -> tuple[str, str]:
    """The national county model beside each baseline: its verdict, and the table for notes.

    Every number is the saved reply's (``US/county_model.json``). The lead sentence comes
    from the same sentence builder the documents use (``scripts/gen_docs_tables.py``), so the
    slide and the methods page say the same thing.
    """
    got = data.saved("US/county_model.json")
    cm = deck.use(got) if got else None
    if not isinstance(cm, dict) or cm.get("status") != "ok":
        return "<h3>A second model</h3>" + _pending_box(
            "The national county model appears here once it is built."
        ), ""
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
    mine = next((b for b in beside if b["state"] == data.state and b.get("county_model")), None)
    chart = (
        _chart_of(
            [
                (
                    "Shipped baseline",
                    mine["shipped"],
                    deck.n(span(mine["shipped"]), f"{data.state} shipped baseline", got),
                ),
                (
                    "Second model",
                    mine["county_model"],
                    deck.n(span(mine["county_model"]), f"{data.state} county model", got),
                ),
            ]
        )
        if mine
        else ""
    )
    return (
        "<h3>A second model, built for every county in the country: "
        f"{esc(names.get(data.state, data.state))}, homes {esc(years)}</h3>"
        f'<div class="chart-wide chart-cm">{chart}</div>'
        '<p class="key">On past years the second model was the less accurate of the two. It is '
        "a check only; it never changes an estimate.</p>",
        f"<p>{deck.n(s['verdict'], 'county model verdict', got)}</p>"
        f"<table><tr><th>{esc(names.get(data.state, data.state))}, homes {esc(years)}</th>"
        f"<th>Shipped</th><th>County model</th><th>Its middle</th></tr>{rows}</table>"
        f"<p>{esc(beside_note)}</p>",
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
    kinds: dict[str, int] = {}
    for r in conf:
        kinds[r.get("instrument") or "other"] = kinds.get(r.get("instrument") or "other", 0) + 1
    kind_rows = [
        (esc(k[:1].upper() + k[1:]), deck.n(f"{v:,}", f"register: confirmed, {k}", got))
        for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    n_twice = deck.n(f"{twice:,}", "register: confirmed by two reviewers", got)
    n_rows = deck.n(f"{len(rows):,}", "register: rows", got)
    not_yet = len(tables.get("not yet confirmed", []))
    unread = len(tables.get("unavailable", []))
    deck.add(
        kick(4),
        f"Two reviewers confirmed {html.unescape(n_twice)} of {html.unescape(n_rows)} facts "
        "in their source",
        _hero(
            f"{n_twice} of {n_rows}",
            "facts confirmed in the original source by two reviewers, each working alone",
        )
        + _points(
            [
                "A confirmed fact says what a source states. It does not prove a judgement range "
                "in the model is right.",
                "Every row is public, in the evidence register.",
            ]
        ),
        detail=_ul(
            html.unescape(x)
            for x in (
                f"{deck.n(f'{corrected:,}', 'register: corrected readings', got)} of them were "
                "corrected the same way by both.",
                f"{deck.n(f'{not_yet:,}', 'register: not yet', got)} are not yet confirmed.",
                f"{deck.n(f'{unread:,}', 'register: unavailable', got)} could not be read.",
            )
        )
        + "<h3>Confirmed facts by kind of source</h3>"
        + _notes_table(("Kind", "Rows"), kind_rows)
        + "<p>The register: docs/evidence/register.csv.</p>",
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
    """The registered model comparison: its verdict and typical errors, the rest in the notes.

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
    stays = find(r"(So the honest result is[^.]*\.)")
    r2 = find(r"(R² says nothing about whether likely ranges are calibrated\.)")
    table = md_table(sec, "Counties, all states")
    chart_rows = []
    note_rows = []
    for r in table:
        err = _study_cell("Error", r.get("Error", "-"))
        cov = _study_cell("Coverage", r.get("Coverage", "-"))
        e_txt = deck.n(err, f"study: {r.get('Candidate')} Error", got)
        c_txt = deck.n(cov, f"study: {r.get('Candidate')} Coverage", got)
        note_rows.append((esc(r.get("Candidate", "")), e_txt, c_txt))
        with contextlib.suppress(ValueError):
            chart_rows.append(
                (
                    r.get("Candidate", ""),
                    float(r.get("Error", "")),
                    f"{html.unescape(e_txt)} · caught {html.unescape(c_txt)}",
                )
            )
    chart = (
        "<h3>Typical error by model, county cases (shorter is better)</h3>"
        + bars(chart_rows, label_w=330, width=420, text_w=270)
        if chart_rows
        else ""
    )
    deck.add(
        kick(4),
        "A registered model comparison: no candidate passed"
        if passed
        else "A registered model comparison",
        f'<p class="lead-sm">{said(passed, "study: outcome")} {said(stays, "study: decision")}</p>'
        f'<div class="chart-wide chart-study">{chart}</div>',
        detail="<h3>Rules set before any fit</h3><p>A "
        f"{said(test, 'study: parts in the pass test')}-part pass test, written down first. To "
        "pass, a model had to beat both the shipped rule and a three-year mean on every part: "
        f"{said(test, 'study: parts in all', 2)} parts.</p>"
        "<h3>Tested once</h3><p>Origins "
        f"{said(period, 'study: test origins')} (permit years "
        f"{said(period, 'study: test permit years', 2)}), "
        f"{said(period, 'study: independent periods', 3)} independent five-year period. "
        f"{said(county_n, 'study: county-origins')} county cases, "
        f"{said(state_n, 'study: state-origins')} state cases.</p>"
        + _notes_table(("Model", "Typical error", "Range caught the real total"), note_rows)
        + "<p>Typical error: lower is better. Range caught: share of cases where the likely "
        f"range held the real total. {said(r2, 'study: R2 statement')}</p>",
    )


def _study_cell(col: str, text: str) -> str:
    """A study table cell as printed: the coverage share as a whole percent, else as written."""
    if col == "Coverage":
        with contextlib.suppress(ValueError):
            return share(float(text))
    return text


INTERFACE: tuple[tuple[str, str], ...] = (
    (
        "interface-desktop",
        "Desktop: the question on the left, the answer on the right",
    ),
    ("interface-phone", "Phone: the range comes first"),
)
"""The two interface pictures (``deck/screens/<name>.png``, ``capture_interface``)."""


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
    """The interface slide: the desktop panels and the phone, large, with short captions."""
    figs = "".join(
        f'<figure class="ui-shot ui-{i}"><img src="{esc(SCREENS_NAME + "/" + f.name)}" '
        f'alt="{esc(cap)}"><figcaption>{esc(cap)}</figcaption></figure>'
        for i, (cap, f) in enumerate(shots)
    )
    return f'<div class="ui-shots">{figs}</div>'


def _make_targets() -> list[tuple[str, str]]:
    """The documented make targets and their one-line help, read from the Makefile."""
    want = ("setup", "data", "test", "verify", "app")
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


FONT_FILE = ROOT / "web" / "fonts" / "dm-sans-latin.woff2"


def font_css() -> str:
    """The tool's one font (DM Sans, web/fonts) inside the page, so the deck prints in it too."""
    if not FONT_FILE.is_file():
        return ""
    data = base64.b64encode(FONT_FILE.read_bytes()).decode("ascii")
    return (
        '@font-face { font-family: "DM Sans"; font-weight: 400 700; font-style: normal; '
        f'font-display: block; src: url("data:font/woff2;base64,{data}") format("woff2"); }}'
    )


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
            src = "Source: " + "; ".join(compress_sources(s.sources))
        pend = (
            '<span class="pend">Numbers from a saved run made before the final export</span>'
            if s.pending
            else ""
        )
        stamp = f'<span class="stamp">{s.stamp}</span>' if s.stamp else ""
        said = f"<p>{esc(s.notes)}</p>" if s.notes else ""
        notes = f'<aside class="notes">{said}{s.detail}</aside>' if s.notes or s.detail else ""
        parts.append(
            f'<section class="slide slide--{s.kind}"><p class="kicker">{esc(s.kicker)}</p>'
            f"<h2>{esc(s.title)}</h2>{s.body}"
            f'<div class="foot"><span class="src">{stamp}{esc(src)} {pend}</span>'
            f"<span>{i} / {total}</span></div>{notes}</section>"
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>VisionHousing deck ({esc(state)})</title>"
        f"<style>{font_css()}{tokens_css()}{CSS_FILE.read_text(encoding='utf-8')}</style></head><body>"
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
            # The layer list sits in the left panel's "Map" section, the law map's key in the
            # map legend (folded into its one-line bar on a wide screen) and the county
            # profile's sections under "Expand" (the short view by default; its storage key
            # keeps the earlier name): open them the way a reader does (each choice is kept
            # for the browser tab).
            keep = {
                "law": {"visionhousing.map.open": "1", "visionhousing.legend.min": "0"},
                "people": {"visionhousing.panel.wide": "1"},
            }
            for key, value in keep.get(sc.step, {}).items():
                ctx.add_init_script(
                    f"try {{ sessionStorage.setItem('{key}', '{value}'); }} catch (e) {{}}"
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


INTERFACE_VIEWS: dict[str, dict[str, Any]] = {
    "interface-desktop": {"viewport": {"width": 1440, "height": 900}},
    "interface-phone": {
        "viewport": {"width": 390, "height": 844},
        "is_mobile": True,
        "has_touch": True,
    },
}
"""The two interface pictures' screens: a laptop and a phone (``INTERFACE`` names them)."""


def capture_interface(
    base: str, folder: Path, state: str = "PA", county: str = "42003", timeout_s: int = 1200
) -> list[Path]:
    """Photograph the interface slide's two pictures; return the files written.

    All five reforms on, at a laptop width with ``county`` picked (its census tracts coloured
    on the map) and at a phone width (reduced motion), saved as PNG under the names in
    ``INTERFACE``.
    """
    from playwright.sync_api import sync_playwright

    folder.mkdir(parents=True, exist_ok=True)
    url = base.rstrip("/") + f"/#/state?v=1&s={state}&r={FIVE}"
    written: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=GPU_ARGS)
        for name, _caption in INTERFACE:
            ctx = browser.new_context(reduced_motion="reduce", **INTERFACE_VIEWS[name])
            page = ctx.new_page()
            page.goto(url + (f"&c={county}" if name == "interface-desktop" else ""))
            _settle(page, timeout_s)
            path = folder / f"{name}.png"
            page.screenshot(path=str(path))
            (folder / f"{name}.jpg").unlink(missing_ok=True)  # an older JPEG copy
            written.append(path)
            print(f"screen: {path.name} ({path.stat().st_size // 1000} KB)")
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
                        "detail": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.detail)).strip(),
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
    ap.add_argument("--county", default="42101", help="county opened on the county picture")
    ap.add_argument(
        "--ui-county", default="42003", help="county picked on the desktop interface picture"
    )
    args = ap.parse_args(argv)
    if args.screens:
        app = args.app or args.api or "http://127.0.0.1:8000"
        capture_screens(app, args.out / SCREENS_NAME, args.state.upper(), args.county)
        capture_interface(app, args.out / SCREENS_NAME, args.state.upper(), args.ui_county)
    api = http_caller(args.api) if args.api else None
    rep = build(args.data, args.state, args.out, api, pdf=not args.no_pdf, heavy=args.comparisons)
    print(f"deck: {rep['slides']} slides -> {rep['html']}")
    if rep.get("pdf"):
        print(f"deck: {rep['pages']} PDF pages -> {rep['pdf']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
