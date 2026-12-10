"""Tests for page type and language metadata inference."""

from trustingest.page_metadata import extract_language, refine_page_type
from trustingest.schemas import PageType

ARTICLE_SCHEMA_HTML = """
<html lang="en"><head>
  <meta property="og:type" content="article">
  <script type="application/ld+json">
  {"@type":"NewsArticle","headline":"Example headline"}
  </script>
</head><body><article><p>""" + " ".join(["word"] * 120) + """</p></article></body></html>
"""


def test_extract_language_from_html_lang():
    assert extract_language('<html lang="en-US"><body></body></html>') == "en"


def test_extract_language_prefers_trafilatura_value():
    assert extract_language('<html lang="en"><body></body></html>', "fr") == "fr"


def test_refine_page_type_from_schema_org():
    page_type, reasons = refine_page_type(
        "https://news.example.test/world/harbor-report",
        ARTICLE_SCHEMA_HTML,
        PageType.UNKNOWN,
    )
    assert page_type == PageType.NEWS_ARTICLE
    assert "schema_org_newsarticle" in reasons


def test_refine_page_type_from_trafilatura_pagetype():
    page_type, reasons = refine_page_type(
        "https://example.com/story",
        None,
        PageType.UNKNOWN,
        trafilatura_pagetype="article",
    )
    assert page_type == PageType.NEWS_ARTICLE
    assert "trafilatura_pagetype_article" in reasons


def test_refine_page_type_for_docs_host():
    page_type, reasons = refine_page_type(
        "https://docs.example.test/install",
        None,
        PageType.UNKNOWN,
    )
    assert page_type == PageType.DOCS
    assert "docs_site_or_path" in reasons


def test_refine_page_type_for_encyclopedia_entry():
    page_type, reasons = refine_page_type(
        "https://reference.example.test/entries/signal-processing",
        None,
        PageType.UNKNOWN,
    )
    assert page_type == PageType.WIKI
    assert "encyclopedia_entry_path" in reasons


def test_refine_page_type_for_standalone_html_essay():
    html = """
    <html><head><title>Example Essay</title></head><body>
    <p>""" + " ".join(["word"] * 600) + """</p>
    </body></html>
    """
    page_type, reasons = refine_page_type(
        "https://example.com/field-notes.html",
        html,
        PageType.UNKNOWN,
    )
    assert page_type == PageType.BLOG_POST
    assert "standalone_html_essay_path" in reasons
