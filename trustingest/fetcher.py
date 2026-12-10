"""Async HTTP fetcher with retries and rate limiting."""

import asyncio
import logging

import httpx

from trustingest.config import settings
from trustingest.rate_limiter import DomainRateLimiter
from trustingest.robots import RobotsChecker
from trustingest.schemas import BlockedReason, FetchResult, FetchStatus
from trustingest.url_normalizer import normalize_url

logger = logging.getLogger(__name__)


class Fetcher:
    def __init__(
        self,
        robots_checker: RobotsChecker | None = None,
        rate_limiter: DomainRateLimiter | None = None,
    ) -> None:
        self.robots = robots_checker or RobotsChecker()
        self.rate_limiter = rate_limiter or DomainRateLimiter(settings.rate_limit_per_domain)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "Fetcher":
        self._client = httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
            timeout=settings.request_timeout,
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client:
            await self._client.aclose()

    async def fetch(self, url: str) -> FetchResult:
        normalized = normalize_url(url)

        if not self.robots.is_allowed(normalized):
            return FetchResult(
                url=url,
                normalized_url=normalized,
                status=FetchStatus.BLOCKED,
                blocked_reason=BlockedReason.ROBOTS_DISALLOWED,
                should_retry=False,
            )

        await self.rate_limiter.wait(normalized)

        last_error: str | None = None
        for attempt in range(settings.max_retries):
            try:
                assert self._client is not None
                response = await self._client.get(normalized)
                return FetchResult(
                    url=url,
                    normalized_url=normalized,
                    status=FetchStatus.SUCCESS,
                    status_code=response.status_code,
                    html=response.text,
                    headers=dict(response.headers),
                )
            except httpx.TimeoutException:
                last_error = "Request timed out"
                if attempt == settings.max_retries - 1:
                    return FetchResult(
                        url=url,
                        normalized_url=normalized,
                        status=FetchStatus.BLOCKED,
                        blocked_reason=BlockedReason.TIMEOUT,
                        should_retry=True,
                        error_message=last_error,
                    )
            except httpx.HTTPError as exc:
                last_error = str(exc)
                if attempt == settings.max_retries - 1:
                    return FetchResult(
                        url=url,
                        normalized_url=normalized,
                        status=FetchStatus.ERROR,
                        error_message=last_error,
                        should_retry=True,
                    )

            backoff = settings.retry_backoff_base * (2**attempt)
            logger.debug("Retry %s for %s in %.1fs", attempt + 1, normalized, backoff)
            await asyncio.sleep(backoff)

        return FetchResult(
            url=url,
            normalized_url=normalized,
            status=FetchStatus.ERROR,
            error_message=last_error or "Unknown fetch error",
        )
