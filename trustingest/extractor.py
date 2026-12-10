"""Content extraction with trafilatura primary and readability fallback."""

import logging
from urllib.parse import urlparse

import trafilatura
from bs4 import BeautifulSoup
from readability import Document

from trustingest.page_metadata import extract_language, refine_page_type
from trustingest.schemas import ExtractionResult, PageType

logger = logging.getLogger(__name__)


def _extract_canonical_url(html: str, fallback: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    link = soup.find("link", rel="canonical")
    if link and link.get("href"):
        return str(link["href"])
    return fallback


def _word_count(text: str | None) -> int:
    if not text:
        return 0
    return len(text.split())


def extract_content(
    url: str,
    html: str,
    page_type: PageType = PageType.UNKNOWN,
) -> ExtractionResult:
    """Extract structured article data from HTML."""
    domain = urlparse(url).netloc
    canonical = _extract_canonical_url(html, url)

    # Primary: trafilatura
    extracted = trafilatura.extract(
        html,
        url=url,
        include_comments=False,
        include_tables=True,
        output_format="json",
        with_metadata=True,
    )

    if extracted:
        import json

        data = json.loads(extracted)
        main_content = data.get("text") or data.get("raw_text")
        if main_content and _word_count(main_content) > 50:
            refined_type, _ = refine_page_type(
                url,
                html,
                page_type,
                trafilatura_pagetype=data.get("pagetype"),
            )
            return ExtractionResult(
                url=url,
                canonical_url=data.get("url") or canonical,
                title=data.get("title"),
                author=data.get("author"),
                published_date=data.get("date"),
                page_type=refined_type,
                language=extract_language(html, data.get("language")),
                main_content=main_content,
                summary=(main_content[:300] + "...") if len(main_content) > 300 else main_content,
                source_domain=domain,
                word_count=_word_count(main_content),
                extraction_method="trafilatura",
            )

    # Fallback: readability-lxml
    try:
        doc = Document(html)
        title = doc.title()
        content_html = doc.summary()
        soup = BeautifulSoup(content_html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()
        main_content = soup.get_text(separator="\n", strip=True)

        if main_content and _word_count(main_content) > 50:
            headings = [h.get_text(strip=True) for h in soup.find_all(["h1", "h2", "h3"])]
            refined_type, _ = refine_page_type(url, html, page_type)
            return ExtractionResult(
                url=url,
                canonical_url=canonical,
                title=title,
                page_type=refined_type,
                language=extract_language(html),
                main_content=main_content,
                summary=(main_content[:300] + "...") if len(main_content) > 300 else main_content,
                headings=headings,
                source_domain=domain,
                word_count=_word_count(main_content),
                extraction_method="readability-lxml",
            )
    except Exception as exc:
        logger.warning("Readability fallback failed for %s: %s", url, exc)

    return ExtractionResult(
        url=url,
        canonical_url=canonical,
        page_type=page_type,
        source_domain=domain,
        extraction_method="none",
    )
