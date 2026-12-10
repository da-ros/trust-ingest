"""Article page classifier using URL and HTML signals."""

import re
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup

from trustingest.page_metadata import infer_page_type_from_host_and_path, refine_page_type
from trustingest.schemas import ClassificationResult, PageType

POSITIVE_URL_PATTERNS = (
    (r"/news/", PageType.NEWS_ARTICLE, "url_contains_news_pattern"),
    (r"/world/", PageType.NEWS_ARTICLE, "url_contains_world_news_pattern"),
    (r"/politics/", PageType.NEWS_ARTICLE, "url_contains_politics_pattern"),
    (r"/business/", PageType.NEWS_ARTICLE, "url_contains_business_pattern"),
    (r"/article/", PageType.NEWS_ARTICLE, "url_contains_article_pattern"),
    (r"/blog/", PageType.BLOG_POST, "url_contains_blog_pattern"),
    (r"/wiki/", PageType.WIKI, "url_contains_wiki_pattern"),
    (r"/entries/", PageType.WIKI, "url_contains_encyclopedia_entry"),
    (r"/docs/", PageType.DOCS, "url_contains_docs_pattern"),
    (r"/tutorial/", PageType.DOCS, "url_contains_tutorial_pattern"),
)

NEGATIVE_URL_PATTERNS = (
    (r"/tag/", PageType.TAG, "url_is_tag_page"),
    (r"/category(?:/|:)", PageType.CATEGORY, "url_is_category_page"),
    (r"/search", PageType.SEARCH, "url_is_search_page"),
    (r"/login", PageType.LOGIN, "url_is_login_page"),
    (r"/author/", PageType.UNKNOWN, "url_is_author_listing"),
    (r"/page/\d+", PageType.PAGINATION, "url_is_pagination_page"),
)

LISTING_PAGE_TYPES = {
    PageType.TAG,
    PageType.CATEGORY,
    PageType.SEARCH,
    PageType.LOGIN,
    PageType.PAGINATION,
}


def _classification_path(url: str) -> str:
    """Path used for listing detection, including a MediaWiki title query."""
    parsed = urlparse(url)
    path = unquote(parsed.path).lower()
    title = unquote(parse_qs(parsed.query).get("title", [""])[0]).lower()
    if title.startswith("category:"):
        return f"{path}/category:{title.split(':', 1)[1]}"
    return path


def classify_page(url: str, html: str | None) -> ClassificationResult:
    """Classify whether a page is worth extracting. Returns explainable reasons."""
    reasons: list[str] = []
    negative_score = 0
    positive_score = 0
    page_type = PageType.UNKNOWN

    path = _classification_path(url)
    listing_locked = False

    host_type, host_reason = infer_page_type_from_host_and_path(url)
    if host_type:
        page_type = host_type
        positive_score += 2
        if host_reason:
            reasons.append(host_reason)

    for pattern, ptype, reason in NEGATIVE_URL_PATTERNS:
        if re.search(pattern, path):
            negative_score += 2
            reasons.append(reason)
            page_type = ptype
            listing_locked = ptype in LISTING_PAGE_TYPES
            break

    for pattern, ptype, reason in POSITIVE_URL_PATTERNS:
        if re.search(pattern, path):
            positive_score += 2
            reasons.append(reason)
            if not listing_locked:
                page_type = ptype
            break

    if html:
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text(separator=" ", strip=True)
        word_count = len(text.split())
        links = len(soup.find_all("a"))
        link_text_ratio = links / max(word_count, 1)

        if word_count > 300:
            positive_score += 2
            reasons.append("high_text_density")
        elif word_count < 80:
            negative_score += 2
            reasons.append("low_word_count")

        if link_text_ratio > 0.05:
            negative_score += 1
            reasons.append("too_many_links_vs_text")

        if soup.find("meta", property="og:title") or soup.find("article"):
            positive_score += 1
            reasons.append("has_article_metadata")

        if soup.find("time") or soup.find("meta", attrs={"property": "article:published_time"}):
            positive_score += 1
            reasons.append("has_publish_date")

        if soup.find("input", attrs={"type": "password"}):
            negative_score += 3
            reasons.append("has_login_form")
            page_type = PageType.LOGIN

        title = soup.find("title")
        if title and title.get_text(strip=True):
            positive_score += 1
            reasons.append("has_title")

        refined_type, refined_reasons = refine_page_type(url, html, page_type)
        if refined_type != page_type:
            page_type = refined_type
            positive_score += 1
            reasons.extend(refined_reasons)

    total = positive_score + negative_score
    confidence = positive_score / total if total > 0 else 0.5
    is_content = positive_score > negative_score and page_type not in LISTING_PAGE_TYPES

    return ClassificationResult(
        url=url,
        page_type=page_type,
        is_content_page=is_content,
        confidence=round(min(confidence, 1.0), 2),
        reasons=reasons,
    )
