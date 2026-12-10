"""Controlled demo fixtures for offline, deterministic pipeline runs."""

import json
import logging
from pathlib import Path
from typing import Any

from trustingest.schemas import FetchResult, FetchStatus
from trustingest.url_normalizer import normalize_url

logger = logging.getLogger(__name__)

DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parent.parent / "examples" / "fixtures"


class FixtureRegistry:
    def __init__(self, fixtures_dir: Path | None = None) -> None:
        self.fixtures_dir = (fixtures_dir or DEFAULT_FIXTURES_DIR).resolve()
        self.manifest_path = self.fixtures_dir / "manifest.json"
        self._entries: list[dict[str, Any]] = []
        self._url_map: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Fixture manifest not found: {self.manifest_path}")

        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self._entries = data.get("fixtures", [])
        self._url_map = {}
        for entry in self._entries:
            for url in entry.get("urls", [entry["url"]]):
                self._url_map[normalize_url(url)] = entry

    @property
    def entries(self) -> list[dict[str, Any]]:
        return self._entries

    def demo_urls(self) -> list[str]:
        urls: list[str] = []
        for entry in self._entries:
            urls.extend(entry.get("urls", [entry["url"]]))
        return urls

    def get_entry(self, url: str) -> dict[str, Any] | None:
        return self._url_map.get(normalize_url(url))

    def read_html(self, url: str) -> str | None:
        entry = self.get_entry(url)
        if not entry:
            return None
        html_path = self.fixtures_dir / entry["file"]
        return html_path.read_text(encoding="utf-8")


class FixtureFetcher:
    """Offline fetcher that serves local HTML for demo URLs."""

    def __init__(self, fixtures_dir: Path | None = None) -> None:
        self.registry = FixtureRegistry(fixtures_dir)

    async def __aenter__(self) -> "FixtureFetcher":
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def fetch(self, url: str) -> FetchResult:
        normalized = normalize_url(url)
        html = self.registry.read_html(url)

        if html is None:
            logger.warning("No fixture registered for %s", url)
            return FetchResult(
                url=url,
                normalized_url=normalized,
                status=FetchStatus.ERROR,
                error_message=f"No fixture registered for URL: {url}",
                should_retry=False,
            )

        entry = self.registry.get_entry(url)
        status_code = entry.get("status_code", 200) if entry else 200
        headers = entry.get("headers", {}) if entry else {}

        return FetchResult(
            url=url,
            normalized_url=normalized,
            status=FetchStatus.SUCCESS,
            status_code=status_code,
            html=html,
            headers=headers,
        )
