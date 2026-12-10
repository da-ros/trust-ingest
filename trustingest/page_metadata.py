"""Shared helpers for page type and language inference."""

import json
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from trustingest.schemas import PageType

SCHEMA_TYPE_MAP = {
    "newsarticle": PageType.NEWS_ARTICLE,
    "analysisnewsarticle": PageType.NEWS_ARTICLE,
    "reportagenewsarticle": PageType.NEWS_ARTICLE,
    "blogposting": PageType.BLOG_POST,
    "article": PageType.NEWS_ARTICLE,
    "techarticle": PageType.DOCS,
    "apidocumentation": PageType.DOCS,
    "webpage": PageType.UNKNOWN,
}

TRAFILATURA_PAGETYPE_MAP = {
    "article": PageType.NEWS_ARTICLE,
    "blog": PageType.BLOG_POST,
    "website": PageType.DOCS,
}

INSTITUTIONAL_HOST_MARKERS = (
    ".gov",
    ".edu",
    "docs.",
    "wiki.",
    "news",
)


def _normalize_language(value: str | None) -> str | None:
    if not value:
        return None
    token = value.strip().lower().replace("_", "-").split(",")[0]
    if not token:
        return None
    return token.split("-")[0]


def extract_language(html: str, trafilatura_language: str | None = None) -> str | None:
    """Resolve page language from extractor output and HTML metadata."""
    normalized = _normalize_language(trafilatura_language)
    if normalized:
        return normalized

    soup = BeautifulSoup(html, "html.parser")
    html_tag = soup.find("html")
    if html_tag and html_tag.get("lang"):
        return _normalize_language(html_tag["lang"])

    content_language = soup.find("meta", attrs={"http-equiv": re.compile(r"content-language", re.I)})
    if content_language and content_language.get("content"):
        return _normalize_language(content_language["content"])

    og_locale = soup.find("meta", property="og:locale")
    if og_locale and og_locale.get("content"):
        return _normalize_language(og_locale["content"])

    return None


def _schema_types_from_json(payload: object) -> list[str]:
    types: list[str] = []
    if isinstance(payload, dict):
        raw_type = payload.get("@type")
        if isinstance(raw_type, str):
            types.append(raw_type.lower())
        elif isinstance(raw_type, list):
            types.extend(str(item).lower() for item in raw_type)
        graph = payload.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                types.extend(_schema_types_from_json(item))
    elif isinstance(payload, list):
        for item in payload:
            types.extend(_schema_types_from_json(item))
    return types


def _infer_from_schema(html: str) -> tuple[PageType | None, str | None]:
    soup = BeautifulSoup(html, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue

        for schema_type in _schema_types_from_json(payload):
            mapped = SCHEMA_TYPE_MAP.get(schema_type.replace(" ", ""))
            if mapped and mapped != PageType.UNKNOWN:
                return mapped, f"schema_org_{schema_type.lower()}"

    og_type = soup.find("meta", property="og:type")
    if og_type and og_type.get("content"):
        content = og_type["content"].lower()
        if content in {"article", "newsarticle"}:
            return PageType.NEWS_ARTICLE, "og_type_article"
        if content == "blog":
            return PageType.BLOG_POST, "og_type_blog"

    return None, None


def _host_is_institutional(host: str) -> bool:
    return any(marker in host for marker in INSTITUTIONAL_HOST_MARKERS)


def _infer_standalone_html_essay(url: str, html: str | None) -> tuple[PageType | None, str | None]:
    """Detect long-form essays served as a single top-level HTML file."""
    parsed = urlparse(url)
    path = parsed.path.lower()
    host = parsed.netloc.lower()

    if not re.match(r"^/[^/]+\.html$", path):
        return None, None
    if _host_is_institutional(host):
        return None, None
    if not html:
        return None, None

    soup = BeautifulSoup(html, "html.parser")
    word_count = len(soup.get_text(separator=" ", strip=True).split())
    if word_count < 500:
        return None, None

    return PageType.BLOG_POST, "standalone_html_essay_path"


def infer_page_type_from_host_and_path(url: str) -> tuple[PageType | None, str | None]:
    parsed = urlparse(url)
    path = parsed.path.lower()
    host = parsed.netloc.lower()

    if host.startswith("docs.") or re.search(r"/(tutorial|guide|reference)(/|$)", path):
        return PageType.DOCS, "docs_site_or_path"
    if "wiki" in host and ("/title/" in path or "/wiki/" in path):
        return PageType.WIKI, "wiki_site_or_path"
    if "/entries/" in path:
        return PageType.WIKI, "encyclopedia_entry_path"

    return None, None


def refine_page_type(
    url: str,
    html: str | None,
    current: PageType,
    trafilatura_pagetype: str | None = None,
) -> tuple[PageType, list[str]]:
    """Upgrade unknown page types using URL, HTML schema, and extractor hints."""
    if current != PageType.UNKNOWN:
        return current, []

    reasons: list[str] = []

    host_type, host_reason = infer_page_type_from_host_and_path(url)
    if host_type:
        return host_type, [host_reason] if host_reason else []

    if html:
        schema_type, schema_reason = _infer_from_schema(html)
        if schema_type:
            return schema_type, [schema_reason] if schema_reason else []

        essay_type, essay_reason = _infer_standalone_html_essay(url, html)
        if essay_type:
            return essay_type, [essay_reason] if essay_reason else []

    if trafilatura_pagetype:
        mapped = TRAFILATURA_PAGETYPE_MAP.get(trafilatura_pagetype.lower())
        if mapped and mapped != PageType.UNKNOWN:
            return mapped, [f"trafilatura_pagetype_{trafilatura_pagetype.lower()}"]

    return current, reasons
