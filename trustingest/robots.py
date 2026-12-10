"""Robots.txt checking via urllib.robotparser."""

import urllib.error
import urllib.request
from urllib import robotparser
from urllib.parse import urlparse

from trustingest.config import settings


class RobotsChecker:
    def __init__(self, user_agent: str | None = None) -> None:
        self.user_agent = user_agent or settings.user_agent
        self._parsers: dict[str, robotparser.RobotFileParser] = {}

    def _get_parser(self, url: str) -> robotparser.RobotFileParser:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            parser = robotparser.RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            parser.set_url(robots_url)
            self._load_robots(parser, robots_url)
            self._parsers[origin] = parser
        return self._parsers[origin]

    def _load_robots(self, parser: robotparser.RobotFileParser, robots_url: str) -> None:
        """Fetch robots.txt with this crawler's User-Agent, not urllib's default."""
        request = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as err:
            if err.code in (401, 403):
                parser.disallow_all = True
            elif 400 <= err.code < 500:
                parser.allow_all = True
            parser.modified()
            return
        except Exception:
            return

        text = raw.decode("utf-8-sig", errors="replace")
        parser.parse(text.splitlines())

    def is_allowed(self, url: str) -> bool:
        if not settings.respect_robots:
            return True
        parser = self._get_parser(url)
        return parser.can_fetch(self.user_agent, url)
