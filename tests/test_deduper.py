"""Tests for duplicate detection."""

from trustingest.deduper import Deduper
from trustingest.schemas import ExtractionResult


def test_detects_canonical_duplicate():
    deduper = Deduper()
    extraction = ExtractionResult(
        url="https://example.com/article",
        canonical_url="https://example.com/article",
        main_content="Same article content here with enough words to hash properly.",
        word_count=12,
    )
    first = deduper.check("https://example.com/article", extraction)
    assert first.is_duplicate is False

    duplicate = deduper.check(
        "https://example.com/article?utm_source=twitter",
        extraction,
    )
    assert duplicate.is_duplicate is True
    assert duplicate.duplicate_reason == "same_canonical_url"


def test_detects_exact_content_hash():
    deduper = Deduper()
    content = "Identical article body text for exact hash duplicate detection test."
    ext_a = ExtractionResult(url="https://a.com/1", main_content=content, word_count=10)
    ext_b = ExtractionResult(url="https://b.com/2", main_content=content, word_count=10)

    deduper.check("https://a.com/1", ext_a)
    result = deduper.check("https://b.com/2", ext_b)
    assert result.is_duplicate is True
    assert result.duplicate_reason == "exact_content_hash"
