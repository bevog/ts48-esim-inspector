"""Turn the User Manual Markdown into a simple HTML page for in-app viewing."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import List


def _slug(text: str) -> str:
    value = text.strip().lower()
    value = re.sub(r'[^\w\s-]', '', value, flags=re.UNICODE)
    value = re.sub(r'[\s_]+', '-', value)
    return value.strip('-')


def markdown_to_html(markdown: str, title: str = 'User Manual') -> str:
    """Minimal Markdown → HTML (headings, lists, tables, code, paragraphs)."""
    lines = markdown.replace('\r\n', '\n').split('\n')
    body: List[str] = []
    in_code = False
    in_ul = False
    in_ol = False
    in_table = False
    paragraph: List[str] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            body.append('</ul>')
            in_ul = False
        if in_ol:
            body.append('</ol>')
            in_ol = False

    def close_table() -> None:
        nonlocal in_table
        if in_table:
            body.append('</tbody></table>')
            in_table = False

    def flush_paragraph() -> None:
        if paragraph:
            text = ' '.join(paragraph)
            body.append(f'<p>{_inline(text)}</p>')
            paragraph.clear()

    def _inline(text: str) -> str:
        escaped = html.escape(text)
        escaped = re.sub(r'`([^`]+)`', r'<code>\1</code>', escaped)
        escaped = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', escaped)
        escaped = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', escaped)
        return escaped

    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            flush_paragraph()
            close_lists()
            close_table()
            if in_code:
                body.append('</code></pre>')
                in_code = False
            else:
                in_code = True
                body.append('<pre><code>')
            i += 1
            continue
        if in_code:
            body.append(html.escape(line) + '\n')
            i += 1
            continue

        heading = re.match(r'^(#{1,6})\s+(.*)$', line)
        if heading:
            flush_paragraph()
            close_lists()
            close_table()
            level = len(heading.group(1))
            text = heading.group(2).strip()
            anchor = _slug(text)
            body.append(f'<h{level} id="{html.escape(anchor)}">{_inline(text)}</h{level}>')
            i += 1
            continue

        if re.match(r'^\|(.+)\|$', line) and '|' in line[1:]:
            flush_paragraph()
            close_lists()
            cells = [c.strip() for c in line.strip('|').split('|')]
            if all(re.match(r'^:?-+:?$', c.replace(' ', '')) for c in cells):
                i += 1
                continue
            if not in_table:
                body.append('<table><thead><tr>' + ''.join(f'<th>{_inline(c)}</th>' for c in cells) + '</tr></thead><tbody>')
                in_table = True
            else:
                body.append('<tr>' + ''.join(f'<td>{_inline(c)}</td>' for c in cells) + '</tr>')
            i += 1
            continue

        close_table()

        ul = re.match(r'^[-*]\s+(.*)$', line)
        if ul:
            flush_paragraph()
            if in_ol:
                body.append('</ol>')
                in_ol = False
            if not in_ul:
                body.append('<ul>')
                in_ul = True
            body.append(f'<li>{_inline(ul.group(1))}</li>')
            i += 1
            continue

        ol = re.match(r'^\d+\.\s+(.*)$', line)
        if ol:
            flush_paragraph()
            if in_ul:
                body.append('</ul>')
                in_ul = False
            if not in_ol:
                body.append('<ol>')
                in_ol = True
            body.append(f'<li>{_inline(ol.group(1))}</li>')
            i += 1
            continue

        close_lists()
        if not line.strip():
            flush_paragraph()
        else:
            paragraph.append(line.strip())
        i += 1

    flush_paragraph()
    close_lists()
    close_table()
    if in_code:
        body.append('</code></pre>')

    content = '\n'.join(body)
    return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    :root {{ color-scheme: light; }}
    body {{ font-family: "Segoe UI", system-ui, sans-serif; line-height: 1.5; max-width: 880px;
           margin: 0 auto; padding: 1.5rem; color: #1a2330; background: #f7f9fc; }}
    h1,h2,h3,h4 {{ color: #0f2744; scroll-margin-top: 1rem; }}
    a {{ color: #0b5cab; }}
    code, pre {{ font-family: ui-monospace, Consolas, monospace; font-size: 0.92em; }}
    pre {{ background: #eef2f7; padding: 0.85rem 1rem; overflow: auto; border-radius: 6px; }}
    code {{ background: #eef2f7; padding: 0.1em 0.35em; border-radius: 4px; }}
    pre code {{ background: transparent; padding: 0; }}
    table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; background: #fff; }}
    th, td {{ border: 1px solid #d5dde8; padding: 0.45rem 0.6rem; text-align: left; vertical-align: top; }}
    th {{ background: #e8eef6; }}
    .toolbar {{ position: sticky; top: 0; background: #f7f9fc; padding: 0.5rem 0 1rem;
                border-bottom: 1px solid #d5dde8; margin-bottom: 1rem; z-index: 1; }}
    .toolbar a {{ margin-right: 1rem; text-decoration: none; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <a href="/">← Back to Inspector</a>
    <a href="#quick-start-guide">Quick start</a>
    <a href="#11-troubleshooting">Troubleshooting</a>
  </div>
  {content}
</body>
</html>
'''


def render_user_manual(path: Path) -> str:
    return markdown_to_html(path.read_text(encoding='utf-8'), title='TS.48 eSIM Profile Inspector — User Manual')
