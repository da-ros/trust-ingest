"""Per-domain rate limiting."""

import asyncio
import time
from urllib.parse import urlparse


class DomainRateLimiter:
    def __init__(self, delay_seconds: float = 1.0) -> None:
        self.delay_seconds = delay_seconds
        self._last_request: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _domain(self, url: str) -> str:
        return urlparse(url).netloc.lower()

    def _lock_for(self, domain: str) -> asyncio.Lock:
        if domain not in self._locks:
            self._locks[domain] = asyncio.Lock()
        return self._locks[domain]

    async def wait(self, url: str) -> None:
        domain = self._domain(url)
        async with self._lock_for(domain):
            now = time.monotonic()
            last = self._last_request.get(domain, 0.0)
            wait_time = self.delay_seconds - (now - last)
            if wait_time > 0:
                await asyncio.sleep(wait_time)
            self._last_request[domain] = time.monotonic()
