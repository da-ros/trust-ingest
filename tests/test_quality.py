"""Tests for explainable quality scoring."""

from trustingest.quality import score_quality
from trustingest.schemas import (
    BlockedReason,
    ClassificationResult,
    DuplicateResult,
    ExtractionResult,
    FetchResult,
    FetchStatus,
    PageType,
)


def test_blocked_page_scores_zero():
    fetch = FetchResult(
        url="https://example.com",
        normalized_url="https://example.com",
        status=FetchStatus.BLOCKED,
        blocked_reason=BlockedReason.CLOUDFLARE_OR_CAPTCHA,
    )
    result = score_quality(fetch, None, None, None)
    assert result.quality_score == 0.0
    assert "blocked_page" in result.quality_reasons


def test_high_quality_article():
    fetch = FetchResult(
        url="https://example.com/news/x",
        normalized_url="https://example.com/news/x",
        status=FetchStatus.SUCCESS,
        status_code=200,
    )
    classification = ClassificationResult(
        url="https://example.com/news/x",
        page_type=PageType.NEWS_ARTICLE,
        is_content_page=True,
        confidence=0.9,
        reasons=["high_text_density"],
    )
    extraction = ExtractionResult(
        url="https://example.com/news/x",
        title="Title",
        author="Author",
        published_date="2026-06-01",
        canonical_url="https://example.com/news/x",
        main_content=" ".join(["word"] * 900),
        word_count=900,
        extraction_method="trafilatura",
    )
    duplicate = DuplicateResult(url="https://example.com/news/x", is_duplicate=False)

    result = score_quality(fetch, classification, extraction, duplicate)
    assert result.quality_score >= 0.7
    assert "has_title" in result.quality_reasons
    assert "main_text_over_800_words" in result.quality_reasons
