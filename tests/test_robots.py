"""Tests for robots.txt fetching."""

import urllib.error

from trustingest.robots import RobotsChecker

USER_AGENT = "TrustIngest/0.1.0 (+https://demo.trustingest.test; respectful content ingestion)"


class _Response:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_robots_request_uses_crawler_user_agent(monkeypatch):
    captured: dict[str, str] = {}

    def fake_urlopen(request, timeout=0):
        captured["user_agent"] = request.get_header("User-agent")
        captured["timeout"] = str(timeout)
        return _Response(b"User-agent: *\nDisallow:\n")

    monkeypatch.setattr("trustingest.robots.urllib.request.urlopen", fake_urlopen)
    checker = RobotsChecker(user_agent=USER_AGENT)

    assert checker.is_allowed("https://example.test/wiki/Article") is True
    assert captured["user_agent"] == USER_AGENT


def test_robots_allows_agent_when_default_client_is_banned(monkeypatch):
    body = b"User-agent: Python-urllib\nDisallow: /\n\nUser-agent: *\nDisallow:\n"

    def fake_urlopen(request, timeout=0):
        return _Response(body)

    monkeypatch.setattr("trustingest.robots.urllib.request.urlopen", fake_urlopen)
    checker = RobotsChecker(user_agent=USER_AGENT)

    assert checker.is_allowed("https://en.wikipedia.org/wiki/Information_retrieval") is True


def test_robots_honors_disallow_for_this_agent(monkeypatch):
    body = b"User-agent: TrustIngest\nDisallow: /\n\nUser-agent: *\nDisallow:\n"

    def fake_urlopen(request, timeout=0):
        return _Response(body)

    monkeypatch.setattr("trustingest.robots.urllib.request.urlopen", fake_urlopen)
    checker = RobotsChecker(user_agent=USER_AGENT)

    assert checker.is_allowed("https://example.test/post") is False


def test_robots_403_disallows_the_site(monkeypatch):
    def fake_urlopen(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", hdrs=None, fp=None)

    monkeypatch.setattr("trustingest.robots.urllib.request.urlopen", fake_urlopen)
    checker = RobotsChecker(user_agent=USER_AGENT)

    assert checker.is_allowed("https://example.test/story") is False
