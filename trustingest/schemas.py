from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PageType(str, Enum):
    NEWS_ARTICLE = "news_article"
    BLOG_POST = "blog_post"
    DOCS = "docs"
    WIKI = "wiki"
    CATEGORY = "category"
    SEARCH = "search"
    TAG = "tag"
    LOGIN = "login"
    PAGINATION = "pagination"
    UNKNOWN = "unknown"


class FetchStatus(str, Enum):
    SUCCESS = "success"
    BLOCKED = "blocked"
    ERROR = "error"
    SKIPPED = "skipped"


class BlockedReason(str, Enum):
    CLOUDFLARE_OR_CAPTCHA = "cloudflare_or_captcha"
    RATE_LIMITED = "rate_limited"
    FORBIDDEN = "forbidden"
    ROBOTS_DISALLOWED = "robots_disallowed"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


class FetchResult(BaseModel):
    url: str
    normalized_url: str
    status: FetchStatus
    status_code: int | None = None
    blocked_reason: BlockedReason | None = None
    should_retry: bool = False
    html: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    error_message: str | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ClassificationResult(BaseModel):
    url: str
    page_type: PageType
    is_content_page: bool
    confidence: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    url: str
    canonical_url: str | None = None
    title: str | None = None
    author: str | None = None
    published_date: str | None = None
    page_type: PageType = PageType.UNKNOWN
    language: str | None = None
    main_content: str | None = None
    summary: str | None = None
    headings: list[str] = Field(default_factory=list)
    source_domain: str | None = None
    word_count: int = 0
    extraction_method: str | None = None


class DuplicateResult(BaseModel):
    url: str
    is_duplicate: bool = False
    duplicate_of: str | None = None
    duplicate_reason: str | None = None
    content_hash: str | None = None
    simhash: str | None = None


class QualityResult(BaseModel):
    quality_score: float = Field(ge=0.0, le=1.0, default=0.0)
    quality_reasons: list[str] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)


class CrawlResult(BaseModel):
    """Full pipeline output for a single URL."""

    url: str
    normalized_url: str
    fetch: FetchResult
    classification: ClassificationResult | None = None
    extraction: ExtractionResult | None = None
    duplicate: DuplicateResult | None = None
    quality: QualityResult | None = None
    processed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    pipeline_status: str = "pending"
    skip_reason: str | None = None

    @property
    def is_success(self) -> bool:
        return (
            self.fetch.status == FetchStatus.SUCCESS
            and self.classification is not None
            and self.classification.is_content_page
            and (self.duplicate is None or not self.duplicate.is_duplicate)
            and self.extraction is not None
            and bool(self.extraction.main_content)
        )


class PipelineSummary(BaseModel):
    total_urls: int = 0
    successful_extractions: int = 0
    blocked_pages: int = 0
    duplicates_removed: int = 0
    skipped_pages: int = 0
    average_quality_score: float = 0.0
    skipped_by_reason: dict[str, int] = Field(default_factory=dict)
    results: list[CrawlResult] = Field(default_factory=list)

    def to_report_dict(self) -> dict[str, Any]:
        return {
            "total_urls": self.total_urls,
            "successful_extractions": self.successful_extractions,
            "blocked_pages": self.blocked_pages,
            "duplicates_removed": self.duplicates_removed,
            "skipped_pages": self.skipped_pages,
            "average_quality_score": round(self.average_quality_score, 3),
            "skipped_by_reason": self.skipped_by_reason,
            "results": [r.model_dump(mode="json") for r in self.results],
        }


class RunInfo(BaseModel):
    run_id: str
    label: str
    created_at: str
    path: str
    total_urls: int = 0
    successful_extractions: int = 0
    blocked_pages: int = 0
    duplicates_removed: int = 0
    average_quality_score: float = 0.0
    is_legacy: bool = False
