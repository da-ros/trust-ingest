"""Detect blocked pages, CAPTCHA, and anti-bot responses."""

import re

from trustingest.schemas import BlockedReason, FetchResult, FetchStatus

BLOCKED_STATUS_CODES = frozenset({403, 429, 503})

# Specific interstitial/challenge phrases. Bare "captcha", "cloudflare", "hcaptcha",
# and "g-recaptcha" also appear in normal site configuration, so those names alone
# are not enough to call a full article a challenge page.
CHALLENGE_HTML_SIGNALS = (
    "cf-browser-verification",
    "checking your browser before accessing",
    "please verify you are a human",
    "just a moment...",
    "enable javascript and cookies to continue",
    "bot detection",
)

# A rendered widget or captcha script on a page with no article body.
CAPTCHA_WIDGET_RE = re.compile(
    r"""class=["'][^"']*\b(?:g-recaptcha|h-captcha)\b"""
    r"""|hcaptcha\.com"""
    r"""|google\.com/recaptcha"""
    r"""|recaptcha/api\.js"""
)
CAPTCHA_WIDGET_MAX_WORDS = 80

CHALLENGE_TITLE_PATTERNS = (
    "just a moment",
    "attention required",
    "access denied",
    "please wait",
)


def _page_title(html_lower: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html_lower, re.DOTALL)
    return match.group(1).strip() if match else ""


def _visible_word_count(html_lower: str) -> int:
    without_scripts = re.sub(r"<script\b[^>]*>.*?</script>", " ", html_lower, flags=re.DOTALL)
    without_style = re.sub(r"<style\b[^>]*>.*?</style>", " ", without_scripts, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", without_style)
    return len(text.split())


def _looks_like_challenge_page(html_lower: str, headers_lower: dict[str, str]) -> bool:
    if headers_lower.get("cf-mitigated", "").startswith("challenge"):
        return True

    title = _page_title(html_lower)
    if title and any(pattern in title for pattern in CHALLENGE_TITLE_PATTERNS):
        return True

    if any(signal in html_lower for signal in CHALLENGE_HTML_SIGNALS):
        return True

    if CAPTCHA_WIDGET_RE.search(html_lower) and _visible_word_count(html_lower) <= CAPTCHA_WIDGET_MAX_WORDS:
        return True

    return False


def detect_blocked(fetch: FetchResult) -> FetchResult:
    """Annotate fetch result with block detection. Does not bypass blocks."""
    if fetch.status != FetchStatus.SUCCESS or not fetch.html:
        return fetch

    html_lower = fetch.html.lower()
    headers_lower = {k.lower(): v.lower() for k, v in fetch.headers.items()}

    if fetch.status_code in BLOCKED_STATUS_CODES:
        fetch.status = FetchStatus.BLOCKED
        fetch.blocked_reason = (
            BlockedReason.RATE_LIMITED
            if fetch.status_code == 429
            else BlockedReason.FORBIDDEN
        )
        fetch.should_retry = fetch.status_code == 429
        return fetch

    if _looks_like_challenge_page(html_lower, headers_lower):
        fetch.status = FetchStatus.BLOCKED
        fetch.blocked_reason = BlockedReason.CLOUDFLARE_OR_CAPTCHA
        fetch.should_retry = False
        return fetch

    return fetch
