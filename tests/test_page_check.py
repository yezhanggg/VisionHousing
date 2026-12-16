"""The page check prints the two page-limited documents the way a Markdown viewer shows them.

These tests cover the small Markdown converter in ``scripts/page_check.py`` (no browser):
the PDFs it writes are the ones submitted, so no Markdown mark may show as text.
"""

from __future__ import annotations

import page_check


def test_italics_run_across_a_code_span():
    """A generated note, ``*Generated from `file`.*``, prints in italics, with no asterisk."""
    out = page_check.inline("*Generated from `web/public/data/PA/runs/`. Seed 0.*")
    assert out == "<em>Generated from <code>web/public/data/PA/runs/</code>. Seed 0.</em>"


def test_bold_around_a_link_and_a_link_with_code():
    out = page_check.inline(
        "the **[Technical Appendix](TECHNICAL_APPENDIX.md)** and [`a.md`](a.md)"
    )
    assert "*" not in out
    assert '<strong><a href="TECHNICAL_APPENDIX.md">Technical Appendix</a></strong>' in out
    assert '<a href="a.md"><code>a.md</code></a>' in out


def test_plain_asterisks_and_html_are_kept_as_text():
    assert page_check.inline("5 * 3 and a < b") == "5 * 3 and a &lt; b"


def test_comments_go_but_a_comment_inside_code_stays():
    md = "<!-- generated: x -->\nA block marked `<!-- generated: ... -->`, written by a script.\n"
    body = page_check.to_html(md)
    assert "generated: x" not in body
    assert "<code>&lt;!-- generated: ... --&gt;</code>, written by" in body


def test_a_rule_line_prints_as_a_rule():
    body = page_check.to_html("Text.\n\n---\n\n## Next\n")
    assert "<hr>" in body and "---" not in body
