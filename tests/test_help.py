"""Using menu catalog, manual path, and Markdown HTML renderer."""

from pathlib import Path

from src.help_topics import HELP_TOPICS, help_catalog, topic_by_id
from src.manual_view import markdown_to_html, render_user_manual
from src.paths import find_user_manual


def test_help_catalog_has_core_topics():
    catalog = help_catalog()
    ids = {topic['id'] for topic in catalog['topics']}
    assert {'quick-start', 'marks', 'baselines', 'security', 'troubleshoot'} <= ids
    assert catalog['manual_url'] == '/manual'
    for topic in catalog['topics']:
        assert topic['title'] and topic['body'] and topic['manual_anchor']
        assert topic['manual_url'].startswith('/manual#')


def test_topic_by_id_and_anchors():
    topic = topic_by_id('marks')
    assert topic is not None
    assert '≠' in topic['body']
    assert all(item['manual_anchor'] for item in HELP_TOPICS)


def test_find_user_manual():
    path = find_user_manual()
    assert path.is_file()
    assert path.name == 'USER_MANUAL.md'
    text = path.read_text(encoding='utf-8')
    assert 'TS.48 eSIM Profile Inspector' in text
    assert 'Using menu and User Manual' in text


def test_markdown_to_html_renders_headings_and_tables():
    html = markdown_to_html('# Title\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n', title='T')
    assert 'id="title"' in html
    assert '<table>' in html
    assert '<th>A</th>' in html
    assert 'Back to Inspector' in html


def test_render_user_manual_from_disk():
    html = render_user_manual(find_user_manual())
    assert 'Quick Start' in html or 'quick-start' in html.lower()
    assert '<html' in html
