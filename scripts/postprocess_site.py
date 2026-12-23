#!/usr/bin/env python3
"""Post-process the mirrored docs/ site to fix Great Docs output bugs.

Run by build_docs.py after mirroring docs-source/_site -> docs/. Each fix is
narrow and idempotent. Every one is needed on Great Docs 0.18.0, so each must
change something: a count of 0 means the output changed, and prints a warning.
Then look at the page: either the bug is gone and the fix can go, or the fix
no longer matches and the bug is back.

Fixes:
1. The render_partial Usage signatures render the **data var-keyword as a
   positional 'data: Any = {}' parameter, once per overload (HTML and .md).
2. Pandoc smart typography leaks into code spans: type annotations render with
   a Unicode ellipsis (Callable[…, Any]) and literals with curly quotes, so
   copied text is invalid Python. Restore ASCII inside <code> spans (HTML) and
   backtick spans (reference/*.md).
3. The homepage's title is only the site name. Give <title>, og:title and
   twitter:title one that says what the package is.
4. The navbar version badge comes from the latest GitHub Release, so docs
   built before that release is published show the previous version. The
   badge is rewritten to the pyproject.toml version, dated from that version's
   change-log.md heading, so docs can be built before the release exists.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
_VERSION_BADGE = re.compile(r'<span class="version-badge"[^>]*>[^<]*</span>')

HOME_TITLE = 'Jinja Partials – Partial HTML templates for Python web frameworks'
HOME_TITLE_TAGS = (
    ('<title>Jinja Partials</title>', f'<title>{HOME_TITLE}</title>'),
    ('<meta property="og:title" content="Jinja Partials">', f'<meta property="og:title" content="{HOME_TITLE}">'),
    ('<meta name="twitter:title" content="Jinja Partials">', f'<meta name="twitter:title" content="{HOME_TITLE}">'),
)

_CODE_SPAN = re.compile(r'(<code[^>]*>)(.*?)(</code>)', re.DOTALL)
_MD_CODE_SPAN = re.compile(r'`[^`\n]+`')
_SMART_CHARS = {'…': '...', '‘': "'", '’': "'", '“': '"', '”': '"'}

# Signatures put one parameter on each line, so the comma is part of the match.
DATA_SIG_HTML = '<span class="va">data</span>: <span class="va">Any</span> <span class="op">=</span> {},'
DATA_SIG_HTML_FIXED = '<span class="op">**</span><span class="va">data</span>: <span class="va">Any</span>,'
DATA_SIG_MD = '    data: Any = {},'
DATA_SIG_MD_FIXED = '    **data: Any,'


def _unsmart(text: str) -> str:
    for bad, good in _SMART_CHARS.items():
        text = text.replace(bad, good)
    return text


def fix_code_spans(text: str, pattern: re.Pattern[str]) -> tuple[str, int]:
    fixed = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal fixed
        whole = m.group(0)
        clean = _unsmart(whole)
        if clean != whole:
            fixed += 1
        return clean

    return pattern.sub(repl, text), fixed


def version_badge() -> str:
    """Badge HTML for the pyproject.toml version, dated from its change-log.md heading."""
    version = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    changelog = (ROOT / 'change-log.md').read_text(encoding='utf-8')
    m = re.search(rf'^## \[{re.escape(version)}\] - (\d{{4}}-\d{{2}}-\d{{2}})', changelog, re.MULTILINE)
    if not m:
        print(f'[postprocess_site] WARNING: no dated change-log.md heading for {version}', file=sys.stderr)
        return f'<span class="version-badge">v{version}</span>'
    return f'<span class="version-badge" title="Released {m.group(1)}">v{version}</span>'


def main() -> int:
    if not DOCS.is_dir():
        print(f'docs/ missing: {DOCS}', file=sys.stderr)
        return 1

    counts = {'**data signatures': 0, 'code spans unsmarted': 0, 'home page titles': 0, 'version badges': 0}
    badge = version_badge()

    for page in sorted(DOCS.rglob('*.html')):
        text = page.read_text(encoding='utf-8')
        original = text

        text, n = _VERSION_BADGE.subn(badge, text)
        counts['version badges'] += n

        text, n = fix_code_spans(text, _CODE_SPAN)
        counts['code spans unsmarted'] += n

        if page.parent == DOCS / 'reference':
            counts['**data signatures'] += text.count(DATA_SIG_HTML)
            text = text.replace(DATA_SIG_HTML, DATA_SIG_HTML_FIXED)

        if page == DOCS / 'index.html':
            for tag, fixed in HOME_TITLE_TAGS:
                counts['home page titles'] += text.count(tag)
                text = text.replace(tag, fixed)

        if text != original:
            page.write_text(text, encoding='utf-8')

    for page in sorted((DOCS / 'reference').glob('*.md')):
        text = page.read_text(encoding='utf-8')
        original = text
        text, n = fix_code_spans(text, _MD_CODE_SPAN)
        counts['code spans unsmarted'] += n
        counts['**data signatures'] += text.count(DATA_SIG_MD)
        text = text.replace(DATA_SIG_MD, DATA_SIG_MD_FIXED)
        if text != original:
            page.write_text(text, encoding='utf-8')

    print('[postprocess_site] ' + ', '.join(f'{name}: {n}' for name, n in counts.items()) + f' ({badge})')
    for name, n in counts.items():
        if n == 0:
            print(f'[postprocess_site] WARNING: no {name} fixed; see the note at the top of this file', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
