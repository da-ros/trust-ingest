"""Tests for URL normalization."""

from trustingest.url_normalizer import normalize_url, urls_are_equivalent


def test_strips_tracking_params():
    base = "https://example.com/article/ai-news"
    tracked = "https://example.com/article/ai-news?utm_source=twitter&utm_medium=social"
    assert normalize_url(tracked) == normalize_url(base)


def test_strips_trailing_slash():
    assert normalize_url("https://Example.com/path/") == "https://example.com/path"


def test_lowercases_domain():
    assert normalize_url("https://EXAMPLE.com/Article") == "https://example.com/Article"


def test_removes_fragment():
    assert normalize_url("https://example.com/page#section") == "https://example.com/page"


def test_amp_variant_normalization():
    amp = "https://example.com/amp/article/ai-news"
    canonical = "https://example.com/article/ai-news"
    assert normalize_url(amp) == normalize_url(canonical)


def test_urls_are_equivalent():
    a = "https://example.com/article?utm_source=fb"
    b = "https://example.com/article/"
    assert urls_are_equivalent(a, b)
