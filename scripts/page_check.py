"""Print the two page-limited documents to PDF and check their page counts.

The Challenge caps the Model and Assumptions Overview at 25 pages and the Policy Scenario
Comparison at 4 pages. This script checks both the way a reader would print them:

1. It turns each Markdown file into one plain HTML page (a small converter here, no extra
   dependency: headings, paragraphs, lists, tables, quotes, code, bold, italics and links;
   ``<!-- ... -->`` comments, including the generated-block markers, are left out).
2. It prints the page with headless Chromium (Playwright, already used by the browser tests)
   on US Letter paper, one-inch margins, 11 pt single-spaced text, tables in 8.5 pt, one
   font throughout; a heading stays with what follows it.
3. It counts the PDF's pages with pypdf and fails when a document is over its limit.

It reads only the documents and writes the PDFs to a folder of your choice (a temporary
folder by default). It never runs the engine; the numbers in the documents are the
generated blocks written by ``scripts/gen_docs_tables.py``.

Usage::

    uv run python scripts/page_check.py                 # check both, PDFs in a temp folder
    uv run python scripts/page_check.py --out /tmp/pdf  # keep the PDFs there

Exit code 0 when every document is within its limit, 1 otherwise.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LIMITS = {
    "docs/MODEL_AND_ASSUMPTIONS.md": 25,
    "docs/POLICY_SCENARIO_COMPARISON.md": 4,
}
"""Each page-limited document and its page cap (Challenge Handbook)."""

CSS = """
@page { size: Letter; margin: 1in; }
body { font-family: "Times New Roman", Times, serif; font-size: 11pt; line-height: 1.2; }
h1 { font-size: 16pt; margin: 0 0 8pt; }
h2 { font-size: 13pt; margin: 12pt 0 6pt; }
h3, h4 { font-size: 11.5pt; margin: 10pt 0 4pt; }
p, ul, ol, blockquote { margin: 0 0 6pt; }
ul, ol { padding-left: 18pt; }
blockquote { margin-left: 12pt; font-style: italic; }
table { border-collapse: collapse; width: 100%; font-size: 8.5pt; margin: 0 0 6pt; }
th, td { border: 0.5pt solid #888; padding: 1.5pt 3pt; vertical-align: top; text-align: left; }
pre { font-size: 8.5pt; white-space: pre-wrap; margin: 0 0 6pt; }
pre, code { font-family: inherit; }
code { font-size: inherit; }
h1, h2, h3, h4 { break-after: avoid; }
pre { break-inside: avoid; }
"""


def inline(text: str) -> str:
    """Write one line of Markdown inline text as HTML (code, links, bold, italics).

    Code spans and the link tags are set aside first (as numbered placeholders), so bold
    and italics may run across them: ``*Generated from `file`.*`` prints in italics and
    ``**[Appendix](a.md)**`` in bold, as a Markdown viewer shows them.
    """
    slots: list[str] = []

    def keep(markup: str) -> str:
        slots.append(markup)
        return f"\x00{len(slots) - 1}\x00"

    s = re.sub(r"`([^`]*)`", lambda m: keep(f"<code>{html.escape(m.group(1))}</code>"), text)
    s = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: keep(f'<a href="{html.escape(m.group(2))}">') + m.group(1) + keep("</a>"),
        s,
    )
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return re.sub("\x00(\\d+)\x00", lambda m: slots[int(m.group(1))], s)


def _cells(line: str) -> list[str]:
    body = line.strip().strip("|")
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def to_html(markdown: str) -> str:
    """Turn a Markdown document into the body of an HTML page (block structure only)."""
    # Comments (the generated-block markers) are left out; a comment written inside a code
    # span is text and stays.
    text = re.sub(r"(`[^`\n]*`)|<!--.*?-->", lambda m: m.group(1) or "", markdown, flags=re.S)
    lines = text.splitlines()
    out: list[str] = []
    para: list[str] = []
    i = 0

    def flush() -> None:
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            flush()
            i += 1
            continue
        if stripped.startswith("```"):
            flush()
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            out.append(f"<pre>{html.escape(chr(10).join(block))}</pre>")
            i += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            out.append("<hr>")
            i += 1
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            flush()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
            continue
        if (
            stripped.startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|?\s*:?-", lines[i + 1].strip())
        ):
            flush()
            head = _cells(stripped)
            rows = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            body = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows
            )
            out.append(f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>")
            continue
        item = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", line)
        if item:
            flush()
            tag = "ol" if item.group(2)[0].isdigit() else "ul"
            items: list[str] = []
            while i < len(lines):
                m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", lines[i])
                if m:
                    items.append(m.group(3).strip())
                elif lines[i].strip() and lines[i].startswith((" ", "\t")) and items:
                    items[-1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            lis = "".join(f"<li>{inline(t)}</li>" for t in items)
            out.append(f"<{tag}>{lis}</{tag}>")
            continue
        if stripped.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote>{inline(' '.join(quote))}</blockquote>")
            continue
        para.append(stripped)
        i += 1
    flush()
    return "\n".join(out)


def doc_title(markdown: str, fallback: str) -> str:
    """The document's first top-level heading (the PDF's title), else ``fallback``."""
    for line in markdown.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def page_html(markdown: str, title: str) -> str:
    """A whole printable HTML page for one document."""
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
        f"<body>{to_html(markdown)}</body></html>"
    )


def count_pages(pdf: Path) -> int:
    """Number of pages in a PDF file."""
    from pypdf import PdfReader

    return len(PdfReader(str(pdf)).pages)


def check(out_dir: Path, root: Path = ROOT) -> list[tuple[str, int, int]]:
    """Print every page-limited document; return ``(document, pages, limit)`` rows."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            for rel, limit in LIMITS.items():
                src = root / rel
                text = src.read_text(encoding="utf-8")
                page.set_content(page_html(text, doc_title(text, src.stem)))
                pdf = out_dir / f"{src.stem}.pdf"
                page.pdf(path=str(pdf), format="Letter", prefer_css_page_size=True)
                rows.append((rel, count_pages(pdf), limit))
        finally:
            browser.close()
    return rows


def main(argv: list[str] | None = None) -> int:
    """Run the check and print one line per document."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None, help="folder for the PDFs")
    args = parser.parse_args(argv)
    out = args.out or Path(tempfile.mkdtemp(prefix="page-check-"))
    ok = True
    for rel, pages, limit in check(out):
        verdict = "ok" if pages <= limit else "OVER"
        ok = ok and pages <= limit
        print(f"{verdict:4} {rel}: {pages} pages (limit {limit})")
    print(f"PDFs in {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
