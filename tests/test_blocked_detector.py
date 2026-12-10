"""Tests for blocked-page detection."""

from trustingest.blocked_detector import detect_blocked
from trustingest.schemas import BlockedReason, FetchResult, FetchStatus


def test_real_captcha_interstitial_is_blocked():
    fetch = FetchResult(
        url="https://example.com/article",
        normalized_url="https://example.com/article",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html="""
        <html><head><title>Just a moment...</title></head>
        <body><div class="cf-browser-verification">Checking your browser</div></body></html>
        """,
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.BLOCKED
    assert result.blocked_reason == BlockedReason.CLOUDFLARE_OR_CAPTCHA


def test_embedded_recaptcha_config_is_not_blocked():
    """Feature flags in page scripts are not the same thing as an interstitial."""
    fetch = FetchResult(
        url="https://example.com/world/harbor-report",
        normalized_url="https://example.com/world/harbor-report",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html="""
        <html><head><title>Harbor commission reviews sensor budget</title></head>
        <body>
          <article><p>The commission published a long-form update on pier sensors and maintenance staffing.</p></article>
          <script>{"account-login-recaptcha":true,"account-preferences":false}</script>
        </body></html>
        """,
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.SUCCESS


def test_captcha_provider_config_on_an_article_is_not_blocked():
    """Wikipedia names hCaptcha in site config on otherwise normal articles."""
    article = " ".join(["retrieval"] * 200)
    fetch = FetchResult(
        url="https://en.wikipedia.org/wiki/Information_retrieval",
        normalized_url="https://en.wikipedia.org/wiki/Information_retrieval",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html=f"""
        <html><head><title>Information retrieval - Wikipedia</title></head>
        <body>
          <div id="mw-content-text"><p>{article}</p></div>
          <script>{{"wgconfirmeditcaptchaneededforgenericedit":"hcaptcha"}}</script>
        </body></html>
        """,
        headers={"server": "mw-web", "content-type": "text/html; charset=UTF-8"},
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.SUCCESS
    assert result.blocked_reason is None


def test_captcha_widget_without_article_body_is_blocked():
    fetch = FetchResult(
        url="https://example.com/challenge",
        normalized_url="https://example.com/challenge",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html="""
        <html><head><title>Verify</title></head>
        <body>
          <div class="h-captcha" data-sitekey="demo"></div>
          <script src="https://js.hcaptcha.com/1/api.js"></script>
        </body></html>
        """,
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.BLOCKED
    assert result.blocked_reason == BlockedReason.CLOUDFLARE_OR_CAPTCHA


def test_captcha_script_on_a_full_article_is_not_blocked():
    article = " ".join(["sentence"] * 200)
    fetch = FetchResult(
        url="https://example.com/news/harbor-report",
        normalized_url="https://example.com/news/harbor-report",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html=f"""
        <html><head><title>Harbor report</title></head>
        <body>
          <article><p>{article}</p></article>
          <script src="https://js.hcaptcha.com/1/api.js"></script>
        </body></html>
        """,
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.SUCCESS


def test_cf_ray_header_alone_does_not_block():
    fetch = FetchResult(
        url="https://example.com/article",
        normalized_url="https://example.com/article",
        status=FetchStatus.SUCCESS,
        status_code=200,
        html="<html><head><title>Normal Article</title></head><body><article>Hello</article></body></html>",
        headers={"cf-ray": "abc123", "server": "cloudflare"},
    )
    result = detect_blocked(fetch)
    assert result.status == FetchStatus.SUCCESS
