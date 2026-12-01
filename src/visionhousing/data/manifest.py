"""Data manifest and provenance table.

Plain-language summary
----------------------
After each download the fetch code records one line in ``data/manifest.json``:
which source it was (``id``), the exact URL (with any API key removed), the file's
SHA-256 checksum (a fingerprint that changes if a single byte changes), its size
in bytes, when it was fetched (``accessed``, in UTC) and which edition of the data
it is (``vintage``). Anyone can re-run the fetch and compare fingerprints to see
whether they have the same data.

:func:`provenance_rows` joins the manifest with the source registry and returns
one row per source with the columns the provenance table needs: source, version,
access date, licence, terms, cleaning steps and known limits. The documentation
and the interface both build their tables from these rows, so they cannot drift.

That list covers the whole machine. A state's own list comes from its pack:
:func:`pack_provenance` turns the pack's ``inputs`` (one row per file the pack
was built from: source id, file, checksum, read date, edition) into one row per
source the pack really used. Its read date is the latest recorded for that
source's files; a file saved by hand shows "hand-saved, edition X", a rule file
read by hand says so, and a file whose date was never written down shows "date
not recorded" rather than a guess. "not yet fetched" appears only in the
machine-wide list, for a source with no download at all. A source the download log
has no line for, but that a built pack or context layer used, is dated from that
build (:func:`built_read_dates`): the pack's own read date, else "used in the context
build of <day> (read date not recorded)". A source no build used but whose address the
registry records as checked (``checked_on``: read by hand, or by a study that keeps no
download line) reads "no download in the log; source checked on <day>" instead of "not
yet fetched" (:func:`checked_dates`).

:func:`stale_entries` and :func:`prune_missing` find (and remove, keeping a
note under ``removed``) manifest entries whose file is no longer in the cache,
so a file that was deleted never lends its date to the provenance list.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from visionhousing.data.http import redact, sha256_file
from visionhousing.data.registry import Source, load_registry

ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = ROOT / "data" / "manifest.json"
PACKS_ROOT = ROOT / "data" / "packs"
CONTEXT_ROOT = ROOT / "data" / "context"
SCHEMA_VERSION = 1
NOT_FETCHED = "not yet fetched"
CHECKED_ONLY = "no download in the log; source checked on {}"
"""The all-sources list's words for a source with a registry check date but no download."""
DATE_NOT_RECORDED = "date not recorded"
"""A source the pack used whose read date was never written down (never a guessed date)."""
HAND_SAVED = "hand_saved"
HAND_READ = "hand_read"
"""Values of an input row's ``route``: a copy a person saved, or a rule file read by hand."""


class ManifestError(ValueError):
    """The manifest file is malformed."""


@dataclass(frozen=True)
class ManifestEntry:
    """One downloaded file: its source id, URL, checksum, size, access time and vintage."""

    id: str
    url: str
    sha256: str
    size: int
    accessed: str
    vintage: str
    file: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "url", redact(self.url))
        if len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise ManifestError(f"entry '{self.id}': sha256 must be 64 lowercase hex characters")
        if self.size < 0:
            raise ManifestError(f"entry '{self.id}': size must not be negative")


def now_utc() -> str:
    """Return the current UTC time as an ISO 8601 string to the second."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def entry_for_file(
    source_id: str,
    url: str,
    path: Path,
    vintage: str,
    *,
    accessed: str | None = None,
    root: Path | None = None,
) -> ManifestEntry:
    """Build a manifest entry for a file already on disk (checksum and size are measured)."""
    path = Path(path)
    shown = path.name  # never an absolute path: it would expose the user's folders
    if root is not None and path.resolve().is_relative_to(Path(root).resolve()):
        shown = path.resolve().relative_to(Path(root).resolve()).as_posix()
    return ManifestEntry(
        id=source_id,
        url=url,
        sha256=sha256_file(path),
        size=path.stat().st_size,
        accessed=accessed or now_utc(),
        vintage=vintage,
        file=shown,
    )


def _sorted(entries: Iterable[ManifestEntry]) -> list[ManifestEntry]:
    return sorted(entries, key=lambda e: (e.id, e.url, e.file))


def load_manifest(path: Path = MANIFEST_PATH) -> list[ManifestEntry]:
    """Read the manifest; a missing file means an empty manifest."""
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        raise ManifestError(f"{path.name}: expected schema version {SCHEMA_VERSION}")
    try:
        return _sorted(ManifestEntry(**row) for row in data.get("entries", []))
    except TypeError as err:
        raise ManifestError(f"{path.name}: bad entry ({err})") from None


def save_manifest(
    entries: Iterable[ManifestEntry],
    path: Path = MANIFEST_PATH,
    *,
    removed: list[dict[str, object]] | None = None,
) -> Path:
    """Write the manifest atomically (temporary file, then rename), sorted for stable diffs.

    The ``removed`` notes already in the file are kept unless ``removed`` is given.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, object] = {
        "schema": SCHEMA_VERSION,
        "entries": [asdict(e) for e in _sorted(entries)],
    }
    removed = load_removed(path) if removed is None else removed
    if removed:
        payload["removed"] = removed  # the notes on pruned entries are never dropped
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        Path(tmp).replace(path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return path


def load_removed(path: Path = MANIFEST_PATH) -> list[dict[str, object]]:
    """The notes on entries taken out of the manifest (``removed``), oldest first."""
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("removed", []) if isinstance(data, dict) else []
    return [dict(r) for r in rows if isinstance(r, dict)]


def record(entry: ManifestEntry, path: Path = MANIFEST_PATH) -> list[ManifestEntry]:
    """Add or replace one entry (matched on id, URL and file) and save the manifest."""
    kept = [
        e for e in load_manifest(path) if (e.id, e.url, e.file) != (entry.id, entry.url, entry.file)
    ]
    entries = _sorted([*kept, entry])
    save_manifest(entries, path)
    return entries


def manifest_hash(entries: Iterable[ManifestEntry]) -> str:
    """One fingerprint for the whole data set: SHA-256 over every entry's id, file and checksum.

    Access times are left out, so re-fetching identical data gives the same hash.
    """
    digest = hashlib.sha256()
    for e in _sorted(entries):
        digest.update(f"{e.id}\t{e.file}\t{e.url}\t{e.sha256}\n".encode())
    return digest.hexdigest()


def stale_entries(entries: Iterable[ManifestEntry], root: Path = ROOT) -> list[ManifestEntry]:
    """Entries whose file is no longer on disk under ``root``.

    Only entries that name a folder path (``data/raw/...``) can be checked; an
    entry holding a bare file name is kept, since where it lives is not known.

    Raises:
        ManifestError: ``root/data/raw`` is missing (for example the external
            drive is not mounted), when every file would look gone.
    """
    root = Path(root)
    if not (root / "data" / "raw").is_dir():
        raise ManifestError("the raw-data cache (data/raw) is not there; is the drive mounted?")
    return [e for e in _sorted(entries) if "/" in e.file and not (root / e.file).exists()]


def prune_missing(
    path: Path = MANIFEST_PATH,
    root: Path = ROOT,
    *,
    write: bool = False,
    today: str | None = None,
) -> list[ManifestEntry]:
    """Find manifest entries whose file is gone; with ``write``, move them to ``removed``.

    Each removed entry is kept under ``removed`` with ``removed_on`` and a
    reason, so the manifest says what was taken out and when. Without
    ``write`` nothing changes (a dry run).

    Returns:
        The stale entries (removed only when ``write`` is true).
    """
    entries = load_manifest(path)
    gone = stale_entries(entries, root)
    if write and gone:
        when = today or now_utc()[:10]
        notes = load_removed(path)
        notes += [
            {**asdict(e), "removed_on": when, "reason": "file no longer in the raw-data cache"}
            for e in gone
        ]
        save_manifest([e for e in entries if e not in gone], path, removed=notes)
    return gone


# --------------------------------------------------------------------------- provenance


@dataclass(frozen=True)
class ProvenanceRow:
    """One row of the provenance table."""

    source: str
    version: str
    access_date: str
    licence: str
    terms: str
    cleaning: str
    limits: str
    id: str = ""
    publisher: str = ""
    tier: int = 0


def built_read_dates(
    packs_root: Path = PACKS_ROOT, context_root: Path = CONTEXT_ROOT
) -> dict[str, str]:
    """Read dates of sources, as the built packs and context layers record them.

    A pack's ``inputs`` give each file's read day; the latest per source is kept
    (hand-saved and hand-read files lend no date). A context layer's manifest
    lists the sources it was built from but no read day, so a source found only
    there reads "used in the context build of <built_on> (read date not recorded)"
    (the latest build).
    Missing or unreadable manifests are skipped.
    """
    packs: dict[str, str] = {}
    for path in sorted(packs_root.glob("*/pack_manifest.json")):
        try:
            inputs = json.loads(path.read_text(encoding="utf-8")).get("inputs") or []
        except (OSError, ValueError, AttributeError):
            continue
        for r in inputs:
            if not isinstance(r, Mapping) or r.get("route") in (HAND_SAVED, HAND_READ):
                continue
            day = str(r.get("accessed") or "")[:10]
            sid = str(r.get("source") or "")
            if sid and day and day > packs.get(sid, ""):
                packs[sid] = day
    built: dict[str, str] = {}
    for path in sorted(context_root.glob("*/context_manifest.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            day, ids = str(data.get("built_on") or "")[:10], data.get("sources") or []
        except (OSError, ValueError, AttributeError):
            continue
        for sid in ids if day else []:
            if day > built.get(str(sid), ""):
                built[str(sid)] = day
    words = "used in the context build of {} (read date not recorded)"
    out = {sid: words.format(day) for sid, day in built.items()}
    out.update(packs)
    return out


def checked_dates(sources: Mapping[str, Source]) -> dict[str, str]:
    """Source id to :data:`CHECKED_ONLY` words, for every source with a ``checked_on`` date."""
    return {
        sid: CHECKED_ONLY.format(s.checked_on.isoformat())
        for sid, s in sources.items()
        if s.checked_on is not None
    }


def provenance_rows(
    sources: Mapping[str, Source] | None = None,
    entries: Iterable[ManifestEntry] | None = None,
    *,
    read_dates: Mapping[str, str] | None = None,
) -> list[ProvenanceRow]:
    """Return one provenance row per registry source, in registry order.

    The access date is the latest ``accessed`` day in the manifest for that source.
    When the manifest has no line for it, the date comes from ``read_dates`` (by
    default, when the machine's own manifest is read, :func:`built_read_dates`, then
    the registry's check date, :func:`checked_dates`; with an explicit ``entries`` list,
    none), else "not yet fetched".
    """
    sources = load_registry() if sources is None else sources
    if read_dates is None:
        read_dates = {**checked_dates(sources), **built_read_dates()} if entries is None else {}
    entries = load_manifest() if entries is None else list(entries)
    latest: dict[str, str] = {}
    for e in entries:
        if e.accessed > latest.get(e.id, ""):
            latest[e.id] = e.accessed
    rows = []
    for s in sources.values():
        rows.append(
            ProvenanceRow(
                source=f"{s.name} ({s.publisher})",
                version=s.vintage,
                access_date=(
                    latest[s.id][:10] if s.id in latest else read_dates.get(s.id, NOT_FETCHED)
                ),
                licence=s.licence,
                terms=s.terms_url,
                cleaning=s.cleaning or "None beyond parsing.",
                limits=s.limits,
                id=s.id,
                publisher=s.publisher,
                tier=s.tier,
            )
        )
    return rows


def _source_access(rows: list[Mapping[str, object]]) -> str:
    """The read date shown for one source, from its input rows in a pack."""
    dated = [
        str(r["accessed"])[:10]
        for r in rows
        if r.get("accessed") and r.get("route") not in (HAND_SAVED, HAND_READ)
    ]
    if dated:
        return max(dated)
    hand = [r for r in rows if r.get("route") == HAND_SAVED]
    if hand:
        editions = sorted({str(r.get("edition") or "") for r in hand})
        shown = ", ".join(e or "unknown" for e in editions)
        return f"hand-saved, edition {shown}"
    read = sorted({str(r.get("file")) for r in rows if r.get("route") == HAND_READ})
    if read:
        return f"read by hand; dates in {', '.join(read)}"
    return DATE_NOT_RECORDED


def pack_provenance(
    inputs: Iterable[Mapping[str, object]],
    sources: Mapping[str, Source] | None = None,
    *,
    with_files: bool = False,
) -> list[dict[str, object]]:
    """One provenance row per source a pack really used, from the pack's ``inputs``.

    Only sources with at least one input row are listed, in registry order (an
    id missing from the registry comes last, with its id as its name). The
    descriptive text (name, licence, terms, cleaning, limits) is read from the
    registry; the read date from the pack's own rows (:func:`_source_access`).
    ``with_files`` adds each source's files: path, checksum, read date and,
    where the download log gave one, the edition fetched.
    """
    sources = load_registry() if sources is None else sources
    by_source: dict[str, list[Mapping[str, object]]] = {}
    for r in inputs:
        by_source.setdefault(str(r.get("source")), []).append(r)
    order = [sid for sid in sources if sid in by_source]
    order += sorted(sid for sid in by_source if sid not in sources)
    out = []
    for sid in order:
        rows = by_source[sid]
        s = sources.get(sid)
        row: dict[str, object] = {
            "id": sid,
            "source": f"{s.name} ({s.publisher})" if s else sid,
            "version": s.vintage if s else "",
            "access_date": _source_access(rows),
            "licence": s.licence if s else "",
            "terms": s.terms_url if s else "",
            "cleaning": (s.cleaning or "None beyond parsing.") if s else "",
            "limits": s.limits if s else "",
            "tier": s.tier if s else 0,
            "publisher": s.publisher if s else "",
        }
        if with_files:
            row["files"] = [
                {
                    k: r.get(k)
                    for k in ("file", "sha256", "accessed", "vintage", "route", "edition")
                    if r.get(k) is not None
                }
                for r in sorted(rows, key=lambda r: str(r.get("file")))
            ]
        out.append(row)
    return out


if __name__ == "__main__":  # python -m visionhousing.data.manifest [--write]
    import sys

    write = "--write" in sys.argv[1:]
    gone = prune_missing(write=write)
    for e in gone:
        print(f"{'removed' if write else 'stale'}: {e.id} {e.file} (accessed {e.accessed[:10]})")
    print(f"stale entries: {len(gone)}{'' if write else ' (dry run; --write removes them)'}")
