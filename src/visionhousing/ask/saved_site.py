"""The Ask tools' reader on the hosted site: the app's addresses answered from the saved files.

Plain-language summary
----------------------
On a local server the Ask tools read the app's own addresses in memory
(:func:`visionhousing.api.answers.app_caller`). The hosted site has no engine: it serves the
files that ``visionhousing export-static`` saved under ``web/public/data/`` (the back end's
own replies, saved once). :class:`SavedSiteCaller` has the same shape as the in-memory caller,
``call(method, path, body) -> (status, raw bytes)``, and answers each address the tools use
from those files, exactly as the static page does (``fixed`` in ``web/js/lib/api.js``):

- the same file for the same address (``POST /run`` of a saved run is ``ST/runs/KEY.json``,
  ``GET /states/ST/summary`` is ``ST/summary.json``, and so on);
- the same picks the page makes (ledger and evidence rows by word, implementation rows by
  reform and place, places by name or code);
- packing undone with the exporter's own code (:func:`visionhousing.export_static.unpack`,
  :class:`~visionhousing.export_static.SharedPool`,
  :func:`visionhousing.compact_profiles.assemble`).

An address or a scenario the site did not save (changed assumptions, a mix of reforms, a
county lever card, a trace, ...) answers 404 with the page's own words, "Runs in the local
app only (make app); not on this public site." The tools turn a 404 into a ``not_found``
result, so the model says the fact is not in the site's data. Nothing here works out a
number: every value is copied from a saved file.

Where the files come from is a ``read(relative path) -> bytes | None`` function:
:func:`folder_reader` (a folder on disk, for tests and a local check) or :func:`http_reader`
(the hosted site's own ``/data/`` address, over https). Files read are kept in memory up to a
size limit, so a second question does not fetch them again.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

__all__ = [
    "LOCAL_LINE",
    "Reader",
    "SavedSiteCaller",
    "SiteFiles",
    "folder_reader",
    "http_reader",
]

Reader = Callable[[str], bytes | None]
"""``read(relative path)``: the file's bytes, ``None`` when the site has no such file."""

LOCAL_LINE = "Runs in the local app only (make app); not on this public site."
"""The static page's one line for anything it cannot show (``LOCAL_LINE`` in lib/api.js)."""

_REL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.\-]*)*")
_ST = re.compile(r"[A-Z]{2}")
_KEY = re.compile(r"[a-z0-9_]{1,60}")
_FIPS = re.compile(r"\d{5}")
_GEOID = re.compile(r"\d{5}|\d{11}")
_PART = re.compile(r"[a-z_]{1,40}")


def safe_rel(rel: str) -> bool:
    """True for a plain relative path (letters, digits, ``_ . -``; no ``..``, no leading ``/``)."""
    return bool(_REL.fullmatch(rel)) and ".." not in rel.split("/")


def folder_reader(root: Path | str) -> Reader:
    """Read the saved files from a folder on disk (``web/public/data``)."""
    base = Path(root).resolve()

    def read(rel: str) -> bytes | None:
        if not safe_rel(rel):
            return None
        path = (base / rel).resolve()
        if base not in path.parents or not path.is_file():
            return None
        return path.read_bytes()

    return read


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused: the file must come from the address that was asked."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """No new request; the 3xx goes on as an error."""
        return None


def http_reader(base: str, *, timeout: float = 10.0, opener: Any = None) -> Reader:
    """Read the saved files from ``base`` (``https://host/data``) over https.

    Only an ``https://`` address is used and no redirect is followed. A 404 is "no such
    file"; any other failure raises ``OSError`` (the ask then fails and the page falls back
    to the fixed-rule answers).
    """
    parts = urllib.parse.urlsplit(base)
    if parts.scheme != "https" or not parts.netloc:
        raise ValueError("the saved files' address must start with https://")
    root = base.rstrip("/")

    def read(rel: str) -> bytes | None:
        if not safe_rel(rel):
            return None
        nonlocal opener
        if opener is None:
            from visionhousing.data.http import ssl_context

            opener = urllib.request.build_opener(
                _NoRedirect(), urllib.request.HTTPSHandler(context=ssl_context())
            )
        request = urllib.request.Request(  # noqa: S310 - https checked above
            f"{root}/{rel}", headers={"accept": "application/json"}
        )
        try:
            with opener.open(request, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise OSError(f"saved file answered {exc.code}") from None

    return read


class SiteFiles:
    """The saved files, read once and kept in memory (oldest dropped past ``max_bytes``)."""

    def __init__(self, read: Reader, max_bytes: int = 48 * 2**20):
        self.read = read
        self.max_bytes = int(max_bytes)
        self._raw: OrderedDict[str, bytes | None] = OrderedDict()
        self._size = 0
        self._pools: dict[str, Any] = {}
        self._lock = threading.Lock()

    def raw(self, rel: str) -> bytes | None:
        """One file's bytes (``None`` when the site has no such file)."""
        with self._lock:
            if rel in self._raw:
                self._raw.move_to_end(rel)
                return self._raw[rel]
        data = self.read(rel)
        with self._lock:
            self._raw[rel] = data
            self._size += len(data or b"")
            while self._size > self.max_bytes and len(self._raw) > 1:
                _, old = self._raw.popitem(last=False)
                self._size -= len(old or b"")
        return data

    def json(self, rel: str) -> Any:
        """One file as the live reply reads (packing undone); ``None`` when missing."""
        from visionhousing.export_static import SHARED_POOL, SharedPool, unpack

        data = self.raw(rel)
        if data is None:
            return None
        value = json.loads(data.decode("utf-8"))
        if not (isinstance(value, dict) and value.get("$shared")):
            return unpack(value)
        state = rel.split("/")[0]
        if state not in self._pools:
            pool = self.raw(f"{state}/{SHARED_POOL}")
            if pool is None:
                return None
            self._pools[state] = SharedPool(json.loads(pool.decode("utf-8")))
        return unpack(value, self._pools[state])


class _MissingError(Exception):
    """The site does not hold this address: a 404 with the given words."""

    def __init__(self, words: str = LOCAL_LINE):
        super().__init__(words)
        self.words = words


def _run_key(body: Mapping[str, Any], package: list[str]) -> str:
    """The saved run's name for a scenario, as ``runKey`` in lib/api.js ("" when not saved)."""
    if body.get("overrides") or (body.get("preset") or "central") != "central":
        return ""
    reforms = body.get("reforms") or []
    if not isinstance(reforms, list):
        return ""
    if not reforms:
        return "baseline"
    if len(reforms) == 1:
        return str(reforms[0])
    same = package and len(reforms) == len(package) and all(r in reforms for r in package)
    return "package" if same else ""


def _covers(row: Mapping[str, Any], geoid: str) -> bool:
    """An implementation row applies to a place (``rowCovers`` in lib/api.js)."""
    j = str(row.get("jurisdiction") or "")
    if not geoid or re.fullmatch(r"[A-Z]{2}", j):
        return True
    return geoid.startswith(j) or j.startswith(geoid)


class SavedSiteCaller:
    """``call(method, path, body) -> (status, raw bytes)`` over the saved files.

    Args:
        files: The saved files (:class:`SiteFiles`).
        api: The address prefix the tools use (``/api/v1``).
    """

    def __init__(self, files: SiteFiles, api: str = "/api/v1"):
        self.files = files
        self.api = api.rstrip("/")

    # ---------------------------------------------------------------- helpers

    def _file(self, rel: str, words: str = LOCAL_LINE) -> Any:
        value = self.files.json(rel)
        if value is None:
            raise _MissingError(words)
        return value

    def _index(self, st: str) -> dict[str, Any]:
        idx = self._file(f"{st}/index.json", f"{st} is not in the static site")
        return idx if isinstance(idx, dict) else {}

    def _flagged(self, st: str, flag: str) -> dict[str, Any]:
        idx = self._index(st)
        if not idx.get(flag):
            raise _MissingError()
        return idx

    @staticmethod
    def _state(value: str) -> str:
        st = str(value).upper()
        if not _ST.fullmatch(st):
            raise _MissingError("Not a state code.")
        return st

    @staticmethod
    def _key(value: Any) -> str:
        key = str(value or "")
        if not _KEY.fullmatch(key):
            raise _MissingError()
        return key

    # ---------------------------------------------------------------- the call

    def __call__(self, method: str, path: str, body: Any = None) -> tuple[int, bytes]:
        """Answer one address from the saved files (404 when the site does not hold it)."""
        target, _, query = str(path).partition("?")
        if not target.startswith(self.api + "/"):
            return self._reply(404, {"error": "not_found", "message": LOCAL_LINE})
        parts = [urllib.parse.unquote(p) for p in target[len(self.api) + 1 :].split("/")]
        q = {k: v[-1] for k, v in urllib.parse.parse_qs(query, keep_blank_values=True).items()}
        try:
            if method == "POST":
                value = self._post(parts, body if isinstance(body, dict) else {})
            elif method == "GET":
                value = self._get(parts, q, query)
            else:
                raise _MissingError()
        except _MissingError as missing:
            return self._reply(404, {"error": "not_on_this_site", "message": missing.words})
        except (ValueError, KeyError, TypeError, IndexError):
            return self._reply(404, {"error": "not_on_this_site", "message": LOCAL_LINE})
        return self._reply(200, value)

    @staticmethod
    def _reply(status: int, value: Any) -> tuple[int, bytes]:
        return status, json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()

    def _post(self, parts: list[str], body: dict[str, Any]) -> Any:
        if len(parts) != 1 or parts[0] not in ("run", "compare"):
            raise _MissingError()
        st = self._state(body.get("state") or "TL")
        idx = self._index(st)
        if int(body.get("seed") or 0) != idx.get("seed", 0):
            raise _MissingError()
        if body.get("draws") is not None and body.get("draws") != idx.get("draws"):
            raise _MissingError()
        key = _run_key(body, list(idx.get("package") or []))
        if parts[0] == "run":
            saved = [*(idx.get("runs") or []), *(idx.get("extra_runs") or [])]
            if not key or key not in saved:
                raise _MissingError()
            return self._file(f"{st}/runs/{key}.json")
        if body.get("scenarios") or not key or key not in (idx.get("compare") or []):
            raise _MissingError()
        return self._file(f"{st}/compare/{key}.json")

    def _get(self, parts: list[str], q: dict[str, str], query: str) -> Any:
        head, n = parts[0], len(parts)
        if head == "states" and n == 1:
            return self._file("states.json")
        if head == "reforms" and n == 1:
            return self._file("reforms.json")
        if head == "scenarios" and n == 1:
            return self._scenarios()
        if head == "reforms" and n == 2:
            return self._file(f"reforms/{self._key(parts[1])}.json")
        if head == "provenance" and n == 1:
            st = q.get("state")
            return self._file(f"{self._state(st)}/provenance.json" if st else "provenance.json")
        if head == "validation" and n == 1:
            return self._file(f"{self._state(q.get('state') or 'TL')}/validation.json")
        if head == "report-card" and n == 1:
            st = self._state(q.get("state") or "TL")
            return self._file(f"{st}/report-card.json", f"No report card for {st} on this site")
        if head == "ledger" and n == 1:
            return self._ledger(q)
        if head == "evidence" and n == 1:
            return self._evidence(q.get("reform") or "")
        if head == "states" and n >= 3:
            return self._state_part(self._state(parts[1]), parts[2:], q, query)
        if head == "lever" and n == 2:
            st = self._state(parts[1])
            if q.get("county"):
                raise _MissingError()
            self._flagged(st, "lever")
            return self._file(f"{st}/lever/{self._key(q.get('r'))}.json")
        if head == "grades" and n == 2:
            st = self._state(parts[1])
            self._flagged(st, "grades")
            return self._file(f"{st}/grades/{self._key(q.get('r') or 'baseline')}.json")
        if head == "confidence" and n == 2:
            st = self._state(parts[1])
            self._flagged(st, "confidence")
            return self._file(f"{st}/confidence.json")
        if head == "implementation" and n == 2:
            return self._implementation(self._state(parts[1]), q)
        if head == "places" and n == 2:
            return self._places(self._state(parts[1]), q)
        if head == "profile" and n == 3:
            return self._profile(self._state(parts[1]), parts[2])
        if head == "context" and parts[1:] == ["county-model"]:
            if q.get("county"):
                raise _MissingError()
            return self._file("US/county_model.json", "The county model is not in this build yet.")
        raise _MissingError()

    def _state_part(self, st: str, rest: list[str], q: dict[str, str], query: str) -> Any:
        what = rest[0]
        if what == "summary" and len(rest) == 1:
            return self._file(f"{st}/summary.json")
        if what == "permit-years" and len(rest) == 1:
            self._flagged(st, "permit_years")
            return self._file(f"{st}/permit-years.json")
        if what == "counties" and len(rest) == 2 and _FIPS.fullmatch(rest[1]):
            if re.search(r"(^|&)(a|preset|p|seed|draws)=", query):
                raise _MissingError()
            return self._file(
                f"{st}/counties/{rest[1]}.json", f"No data for county {rest[1]} on this site"
            )
        if what == "comparisons" and len(rest) == 1:
            self._flagged(st, "comparisons")
            part = q.get("part") or "interactions"
            if not _PART.fullmatch(part):
                raise _MissingError()
            return self._file(f"{st}/comparisons/{part}.json")
        if what == "alternatives" and len(rest) == 1:
            self._flagged(st, "alternatives")
            whole = self._file(f"{st}/alternatives.json")
            key = q.get("r") or ""
            if not key:
                return whole
            from visionhousing.api.alternatives import reform_view

            view = reform_view(whole, key)
            if view is None:
                raise _MissingError(f"No benchmark {key[:40]} for {st} on this site")
            return view
        if what == "adu-budget-grid" and len(rest) == 1:
            if set(q) - {"state"}:
                raise _MissingError()
            self._flagged(st, "adu_budget_grid")
            return self._file(f"{st}/adu-budget-grid.json")
        if what == "law-changes" and len(rest) == 1:
            key = self._key(q.get("r"))
            if key not in (self._index(st).get("law_changes") or []):
                raise _MissingError()
            return self._file(f"{st}/law_changes/{key}.json")
        if what == "context" and len(rest) == 1:
            if q.get("level") or q.get("county"):
                raise _MissingError()
            self._flagged(st, "context")
            return self._file(f"{st}/context.json")
        raise _MissingError()

    def _scenarios(self) -> Any:
        """``GET /scenarios`` is not saved; its ids, titles and kinds are in ``reforms.json``.

        Only those three fields are copied (no descriptions, no sources), so the catalogue
        tool lists what the site holds and nothing more.
        """
        whole = self._file("reforms.json")
        rows = [
            {"id": r.get("key"), "title": r.get("title"), "kind": r.get("kind")}
            for r in whole.get("reforms") or []
            if isinstance(r, dict) and r.get("key")
        ]
        return {"count": len(rows), "scenarios": rows}

    def _ledger(self, q: dict[str, str]) -> Any:
        st = q.get("state")
        whole = self._file(f"{self._state(st)}/ledger.json" if st else "ledger.json")
        needle = (q.get("q") or "").lower()
        if not needle:
            return whole
        rows = [
            p
            for p in whole.get("parameters") or []
            if needle in json.dumps(p, ensure_ascii=False).lower()
        ]
        return {**whole, "count": len(rows), "parameters": rows}

    def _evidence(self, reform: str) -> Any:
        whole = self._file("evidence.json")
        if not reform:
            return whole
        rows = [e for e in whole.get("entries") or [] if e.get("reform") == reform]
        return {"count": len(rows), "entries": rows}

    def _implementation(self, st: str, q: dict[str, str]) -> Any:
        self._flagged(st, "implementation")
        whole = self._file(f"{st}/implementation.json")
        reform, geoid = q.get("r") or "", q.get("geoid") or ""
        rows = [
            r
            for r in whole.get("rows") or []
            if (not reform or r.get("reform") == reform) and _covers(r, geoid)
        ]
        picked = [reform] if reform else []
        return {**whole, "geoid": geoid or None, "reforms": picked, "rows": rows}

    def _places(self, st: str, q: dict[str, str]) -> Any:
        level = q.get("level") or "county"
        needle = (q.get("q") or "").strip().lower()
        limit = max(1, min(int(q.get("limit") or 25), 200))
        if level == "tract":
            county = needle[:5]
            if not _FIPS.fullmatch(county):
                raise _MissingError("Tract search needs a county code.")
            listed = self._file(
                f"{st}/places/tracts-{county}.json", "No tract list for this county on this site"
            )
        else:
            listed = self._file(f"{st}/places/counties.json", f"{st} is not in the static site")
        places = listed.get("places") or []
        if needle:
            places = [
                p
                for p in places
                if needle in str(p.get("name", "")).lower() or needle in str(p.get("geoid", ""))
            ]
        return {**listed, "places": places[:limit]}

    def _profile(self, st: str, geoid: str) -> Any:
        from visionhousing.compact_profiles import assemble

        if not _GEOID.fullmatch(geoid):
            raise _MissingError(f"No profile for {geoid[:12]} on this site")
        missing = f"No profile for {geoid} on this site"
        idx = self._index(st)
        if len(geoid) == 11:
            if not idx.get("tract_profiles"):
                raise _MissingError()
            if idx.get("tract_profile_format") == "compact":
                template = self._file(f"{st}/profiles/tract-template.json", missing)
                values = self._file(f"{st}/profiles/tracts-{geoid[:5]}.json", missing)
                return self._assembled(assemble, template, values, geoid, missing)
        elif idx.get("county_profile_format") == "compact":
            template = self._file(f"{st}/profiles/county-template.json", missing)
            values = self._file(f"{st}/profiles/county-values.json", missing)
            return self._assembled(assemble, template, values, geoid, missing)
        return self._file(f"{st}/profiles/{geoid}.json", missing)

    @staticmethod
    def _assembled(assemble: Any, template: Any, values: Any, geoid: str, missing: str) -> Any:
        raw = values.get("raw") if isinstance(values, dict) else None
        if isinstance(raw, dict) and geoid in raw:
            return raw[geoid]
        if geoid not in (values.get("geoids") or []):
            raise _MissingError(missing)
        return assemble(template, values, geoid)
