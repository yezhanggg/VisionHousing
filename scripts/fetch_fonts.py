"""Fetch and build the two web fonts the interface uses: Newsreader and DM Sans.

Both are published under the SIL Open Font License 1.1 in Google Fonts' own repository
(github.com/google/fonts, folders ``ofl/newsreader`` and ``ofl/dmsans``). This script takes
them from there and makes the small files the browser loads:

    fetch   download each variable font file and its OFL.txt into a work folder, with the
            project's fetcher (src/visionhousing/data/http.py: polite pause between requests,
            retries, a disk floor). Their SHA-256 sums are printed.
    build   keep only what the interface uses (the Latin characters; weights 400 to 700; the
            optical size fixed at one value) and write WOFF2 files to ``web/fonts/``, with the
            licence texts beside them (``web/fonts/OFL-*.txt``) and a manifest
            (``web/fonts/fonts.json``: name, version, licence, checksums, source) that the
            licence audit and the SBOM read.

The built files are kept in the repository (about 30-60 KB each), so a normal setup needs
neither step. ``build`` needs fontTools with Brotli support (``pip install fonttools brotli``),
which is a one-off maintainer tool and not a project dependency.

    uv run python scripts/fetch_fonts.py fetch --work /tmp/vh-fonts
    python scripts/fetch_fonts.py build --work /tmp/vh-fonts
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "fonts"
BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl"

# name -> (folder in google/fonts, variable font file, pinned optical size, file stem, family)
FONTS = {
    "newsreader": ("newsreader", "Newsreader[opsz,wght].ttf", 36, "newsreader-latin", "Newsreader"),
    "dmsans": ("dmsans", "DMSans[opsz,wght].ttf", 14, "dm-sans-latin", "DM Sans"),
}
MANIFEST = OUT / "fonts.json"

# Google Fonts' own "latin" range.
LATIN = (
    "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,"
    "U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"
)
WEIGHTS = (400, 700)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(work: Path) -> None:
    """Download each font file and its OFL.txt into ``work`` with the project's fetcher."""
    sys.path.insert(0, str(ROOT / "src"))
    from visionhousing.data.http import HttpClient

    client = HttpClient()
    work.mkdir(parents=True, exist_ok=True)
    for folder, file, _opsz, _stem, _family in FONTS.values():
        for name in (file, "OFL.txt"):
            url = f"{BASE}/{folder}/{name.replace('[', '%5B').replace(']', '%5D')}"
            target = work / folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(client.get_bytes(url))
            print(f"{url}\n  -> {target} ({target.stat().st_size} bytes, sha256 {_sha(target)})")


def build(work: Path) -> None:
    """Write the Latin, 400-700 WOFF2 files, their licence texts and the manifest."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for key, (folder, file, opsz, stem, family) in FONTS.items():
        font = TTFont(work / folder / file)
        font = instancer.instantiateVariableFont(
            font, {"opsz": opsz, "wght": instancer.AxisTriple(WEIGHTS[0], 400, WEIGHTS[1])}
        )
        # Write the instance out and read it back, so the subsetter sees plain tables.
        buf = io.BytesIO()
        font.save(buf)
        buf.seek(0)
        font = TTFont(buf)
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["kern", "liga", "calt", "tnum", "lnum", "pnum"]
        opts.name_IDs = ["*"]
        opts.notdef_outline = True
        sub = subset.Subsetter(opts)
        sub.populate(unicodes=subset.parse_unicodes(LATIN))
        sub.subset(font)
        target = OUT / f"{stem}.woff2"
        font.flavor = "woff2"
        font.save(target)
        licence = OUT / f"OFL-{key}.txt"
        licence.write_bytes((work / folder / "OFL.txt").read_bytes())
        print(f"{target} ({target.stat().st_size} bytes, sha256 {_sha(target)}); {licence.name}")
        version = font["name"].getDebugName(5) or ""
        manifest.append(
            {
                "name": family,
                "version": version.split(";")[0].replace("Version ", "").strip(),
                "licence": "OFL-1.1",
                "licence_file": f"web/fonts/{licence.name}",
                "file": f"web/fonts/{target.name}",
                "sha256": _sha(target),
                "source": f"{BASE}/{folder}/{file.replace('[', '%5B').replace(']', '%5D')}",
                "source_sha256": _sha(work / folder / file),
                "subset": "Latin; weights 400-700; optical size fixed",
            }
        )
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(MANIFEST)


def main(argv: list[str] | None = None) -> int:
    """Run one step (fetch or build) from the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["fetch", "build"])
    parser.add_argument("--work", type=Path, required=True, help="folder for the downloaded files")
    args = parser.parse_args(argv)
    (fetch if args.step == "fetch" else build)(args.work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
