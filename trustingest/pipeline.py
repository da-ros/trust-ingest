"""End-to-end crawl pipeline orchestration."""

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from trustingest.blocked_detector import detect_blocked
from trustingest.classifier import classify_page
from trustingest.deduper import Deduper
from trustingest.extractor import extract_content
from trustingest.fetcher import Fetcher
from trustingest.fixtures import DEFAULT_FIXTURES_DIR, FixtureFetcher
from trustingest.quality import score_quality
from trustingest.schemas import CrawlResult, FetchStatus, PageType, PipelineSummary, ClassificationResult
from trustingest.storage import Storage
from trustingest.url_normalizer import normalize_url

logger = logging.getLogger(__name__)


def _classification_metadata(
    url: str,
    html: str | None,
    *,
    is_content_page: bool,
) -> ClassificationResult:
    """Infer page type for display even when extraction is skipped."""
    classification = classify_page(url, html)
    if classification.is_content_page != is_content_page:
        return classification.model_copy(update={"is_content_page": is_content_page})
    return classification


class FetcherProtocol(Protocol):
    async def fetch(self, url: str): ...
    async def __aenter__(self): ...
    async def __aexit__(self, *args: object) -> None: ...


class Pipeline:
    def __init__(self, storage: Storage | None = None) -> None:
        self.storage = storage or Storage()
        self.deduper = Deduper()

    async def process_url(self, url: str, fetcher: Fetcher) -> CrawlResult:
        normalized = normalize_url(url)
        result = CrawlResult(
            url=url,
            normalized_url=normalized,
            fetch=await fetcher.fetch(url),
        )

        result.fetch = detect_blocked(result.fetch)

        if result.fetch.status == FetchStatus.BLOCKED:
            result.classification = _classification_metadata(
                normalized,
                result.fetch.html,
                is_content_page=False,
            )
            result.pipeline_status = "blocked"
            result.skip_reason = (
                result.fetch.blocked_reason.value if result.fetch.blocked_reason else "blocked"
            )
            result.quality = score_quality(result.fetch, result.classification, None, None)
            return result

        if result.fetch.status != FetchStatus.SUCCESS or not result.fetch.html:
            result.classification = _classification_metadata(
                normalized,
                result.fetch.html,
                is_content_page=False,
            )
            result.pipeline_status = "fetch_error"
            result.skip_reason = result.fetch.error_message or "fetch_failed"
            result.quality = score_quality(result.fetch, None, None, None)
            return result

        result.classification = classify_page(normalized, result.fetch.html)

        if not result.classification.is_content_page:
            result.pipeline_status = "skipped_not_content"
            result.skip_reason = ", ".join(result.classification.reasons) or "not_content_page"
            result.quality = score_quality(result.fetch, result.classification, None, None)
            return result

        result.extraction = extract_content(
            normalized,
            result.fetch.html,
            result.classification.page_type,
        )

        if (
            result.classification.page_type == PageType.UNKNOWN
            and result.extraction.page_type != PageType.UNKNOWN
        ):
            result.classification.page_type = result.extraction.page_type

        result.duplicate = self.deduper.check(url, result.extraction)

        if result.duplicate.is_duplicate:
            result.pipeline_status = "duplicate"
            result.skip_reason = result.duplicate.duplicate_reason
            result.quality = score_quality(
                result.fetch, result.classification, result.extraction, result.duplicate
            )
            return result

        result.quality = score_quality(
            result.fetch, result.classification, result.extraction, result.duplicate
        )

        if result.extraction.main_content:
            result.pipeline_status = "success"
        else:
            result.pipeline_status = "extraction_failed"
            result.skip_reason = "no_main_content"

        return result

    async def run(
        self,
        urls: Sequence[str],
        persist: bool = True,
        fixtures_dir: Path | None = None,
        run_label: str | None = None,
    ) -> PipelineSummary:
        results: list[CrawlResult] = []
        fetcher_cm: FetcherProtocol = (
            FixtureFetcher(fixtures_dir) if fixtures_dir is not None else Fetcher()
        )

        async with fetcher_cm as fetcher:
            for url in urls:
                url = url.strip()
                if not url or url.startswith("#"):
                    continue
                logger.info("Processing %s", url)
                result = await self.process_url(url, fetcher)
                results.append(result)
                if persist:
                    self.storage.save_result(result)

        summary = self._build_summary(results)

        if persist:
            label = run_label or ("fixture" if fixtures_dir is not None else "live")
            self.storage.save_summary(summary, label=label)

        return summary

    async def run_demo(
        self,
        fixtures_dir: Path | None = None,
        persist: bool = True,
    ) -> PipelineSummary:
        registry_dir = fixtures_dir or DEFAULT_FIXTURES_DIR
        from trustingest.fixtures import FixtureRegistry

        urls = FixtureRegistry(registry_dir).demo_urls()
        return await self.run(
            urls,
            persist=persist,
            fixtures_dir=registry_dir,
            run_label="demo",
        )

    def _build_summary(self, results: list[CrawlResult]) -> PipelineSummary:
        skipped_by_reason: dict[str, int] = {}
        quality_scores: list[float] = []

        successful = 0
        blocked = 0
        duplicates = 0
        skipped = 0

        for r in results:
            if r.is_success:
                successful += 1
            if r.fetch.status == FetchStatus.BLOCKED:
                blocked += 1
            if r.duplicate and r.duplicate.is_duplicate:
                duplicates += 1
            if r.skip_reason:
                skipped += 1
                skipped_by_reason[r.skip_reason] = skipped_by_reason.get(r.skip_reason, 0) + 1
            if r.quality and r.quality.quality_score > 0:
                quality_scores.append(r.quality.quality_score)

        avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0

        return PipelineSummary(
            total_urls=len(results),
            successful_extractions=successful,
            blocked_pages=blocked,
            duplicates_removed=duplicates,
            skipped_pages=skipped,
            average_quality_score=round(avg_quality, 3),
            skipped_by_reason=skipped_by_reason,
            results=results,
        )
