"""URL normalization — strip tracking params, resolve canonical forms."""

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "ref",
        "source",
    }
)

VARIANT_PREFIXES = ("/amp/", "/print/", "/mobile/")


def normalize_url(url: str, base_url: str | None = None) -> str:
    """Normalize a URL for deduplication and fetching."""
    from urllib.parse import urljoin

    if base_url and not url.startswith(("http://", "https://")):
        url = urljoin(base_url, url)

    parsed = urlparse(url.strip())

    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"

    # Remove trailing slash except for root
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    # Strip variant prefixes toward canonical path
    for prefix in VARIANT_PREFIXES:
        if prefix in path:
            path = path.replace(prefix, "/", 1)
            break

    # Remove tracking query params
    query_params = parse_qs(parsed.query, keep_blank_values=False)
    clean_params = {
        k: v for k, v in query_params.items() if k.lower() not in TRACKING_PARAMS
    }
    query = urlencode(clean_params, doseq=True)

    # Drop fragment
    return urlunparse((scheme, netloc, path, "", query, ""))


def urls_are_equivalent(url_a: str, url_b: str) -> bool:
    return normalize_url(url_a) == normalize_url(url_b)
