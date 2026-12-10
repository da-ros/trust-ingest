"""Tests for article page classifier."""

from trustingest.classifier import classify_page
from trustingest.schemas import PageType


ARTICLE_HTML = """
<html><head>
  <title>Harbor Sensors Track Coastal Erosion</title>
  <meta property="og:title" content="Harbor Sensors Track Coastal Erosion">
  <meta property="article:published_time" content="2026-06-01">
</head><body>
  <article>
    <h1>Harbor Sensors Track Coastal Erosion</h1>
    <p>""" + " ".join(["word"] * 400) + """</p>
  </article>
</body></html>
"""

CATEGORY_HTML = """
<html><body>
  <h1>Tech Category</h1>
  <a href="/a">Link</a><a href="/b">Link</a><a href="/c">Link</a>
</body></html>
"""

LOGIN_HTML = """
<html><body>
  <form><input type="password" name="password"></form>
</body></html>
"""


def test_classifies_news_article():
    result = classify_page("https://example.com/news/harbor-sensors", ARTICLE_HTML)
    assert result.is_content_page is True
    assert result.page_type == PageType.NEWS_ARTICLE
    assert "url_contains_news_pattern" in result.reasons


def test_classifies_world_news_path():
    result = classify_page("https://example.com/world/harbor-report", ARTICLE_HTML)
    assert result.page_type == PageType.NEWS_ARTICLE
    assert "url_contains_world_news_pattern" in result.reasons


def test_classifies_schema_org_news_article():
    html = """
    <html lang="en"><head>
      <script type="application/ld+json">{"@type":"NewsArticle","headline":"Example"}</script>
    </head><body><article><p>""" + " ".join(["word"] * 400) + """</p></article></body></html>
    """
    result = classify_page("https://example.com/story/slug", html)
    assert result.page_type == PageType.NEWS_ARTICLE
    assert "schema_org_newsarticle" in result.reasons


def test_classifies_standalone_html_essay():
    html = """
    <html><head><title>Field Notes on Coastal Sensors</title></head><body>
    <p>""" + " ".join(["word"] * 600) + """</p>
    </body></html>
    """
    result = classify_page("https://notes.example.test/field-notes.html", html)
    assert result.page_type == PageType.BLOG_POST
    assert "standalone_html_essay_path" in result.reasons


def test_rejects_category_page():
    result = classify_page("https://example.com/category/tech", CATEGORY_HTML)
    assert result.is_content_page is False
    assert result.page_type == PageType.CATEGORY


def test_rejects_mediawiki_category_title():
    result = classify_page("https://wiki.example.test/title/Category:Help", ARTICLE_HTML)
    assert result.is_content_page is False
    assert result.page_type == PageType.CATEGORY
    assert "url_is_category_page" in result.reasons


def test_rejects_wiki_category_path_instead_of_article():
    result = classify_page("https://wiki.example.test/wiki/Category:Help", ARTICLE_HTML)
    assert result.is_content_page is False
    assert result.page_type == PageType.CATEGORY


def test_rejects_mediawiki_category_query():
    result = classify_page("https://wiki.example.test/index.php?title=Category:Help", ARTICLE_HTML)
    assert result.is_content_page is False
    assert result.page_type == PageType.CATEGORY


def test_keeps_mediawiki_help_page_as_article():
    result = classify_page("https://wiki.example.test/title/Help:Reading", ARTICLE_HTML)
    assert result.is_content_page is True
    assert result.page_type == PageType.WIKI


def test_rejects_login_page():
    result = classify_page("https://example.com/login", LOGIN_HTML)
    assert result.is_content_page is False
    assert "has_login_form" in result.reasons
