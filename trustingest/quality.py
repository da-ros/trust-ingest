"""Explainable quality scoring from 0 to 1."""

from trustingest.schemas import (
    ClassificationResult,
    DuplicateResult,
    ExtractionResult,
    FetchResult,
    FetchStatus,
    QualityResult,
)


def score_quality(
    fetch: FetchResult,
    classification: ClassificationResult | None,
    extraction: ExtractionResult | None,
    duplicate: DuplicateResult | None,
) -> QualityResult:
    """Compute quality score with positive reasons and warnings."""
    score = 0.0
    max_score = 10.0
    reasons: list[str] = []
    warnings: list[str] = []

    if fetch.status == FetchStatus.BLOCKED:
        return QualityResult(
            quality_score=0.0,
            quality_reasons=["blocked_page"],
            quality_warnings=[fetch.blocked_reason.value if fetch.blocked_reason else "blocked"],
        )

    if duplicate and duplicate.is_duplicate:
        return QualityResult(
            quality_score=0.0,
            quality_reasons=["duplicate_content"],
            quality_warnings=[duplicate.duplicate_reason or "duplicate"],
        )

    if classification and classification.is_content_page:
        score += 1.5
        reasons.append("useful_page_type")
    elif classification:
        warnings.append(f"non_content_page_type_{classification.page_type.value}")

    if extraction:
        if extraction.title:
            score += 1.0
            reasons.append("has_title")
        else:
            warnings.append("missing_title")

        if extraction.author:
            score += 0.5
            reasons.append("has_author")
        else:
            warnings.append("missing_author")

        if extraction.published_date:
            score += 1.0
            reasons.append("has_publish_date")

        if extraction.canonical_url:
            score += 0.5
            reasons.append("canonical_url_found")

        wc = extraction.word_count
        if wc >= 800:
            score += 2.0
            reasons.append("main_text_over_800_words")
        elif wc >= 300:
            score += 1.0
            reasons.append("main_text_over_300_words")
        elif wc > 0:
            score += 0.3
            warnings.append("short_main_text")
        else:
            warnings.append("no_main_text")

        if extraction.extraction_method == "trafilatura":
            score += 0.5
            reasons.append("clean_trafilatura_extraction")

    if duplicate and not duplicate.is_duplicate:
        score += 1.0
        reasons.append("not_duplicate")

    normalized = min(score / max_score, 1.0)
    return QualityResult(
        quality_score=round(normalized, 2),
        quality_reasons=reasons,
        quality_warnings=warnings,
    )
