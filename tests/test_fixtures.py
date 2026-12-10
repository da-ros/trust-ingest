"""Integration tests for controlled demo fixtures."""

import pytest

from trustingest.fixtures import DEFAULT_FIXTURES_DIR, FixtureRegistry
from trustingest.pipeline import Pipeline
from trustingest.schemas import FetchStatus, PageType


@pytest.fixture
def registry() -> FixtureRegistry:
    return FixtureRegistry(DEFAULT_FIXTURES_DIR)


def test_manifest_has_seventeen_demo_urls(registry: FixtureRegistry):
    assert len(registry.demo_urls()) == 17


def test_all_fixture_html_files_exist(registry: FixtureRegistry):
    for entry in registry.entries:
        html_path = DEFAULT_FIXTURES_DIR / entry["file"]
        assert html_path.exists(), f"Missing fixture HTML: {html_path}"


@pytest.mark.asyncio
async def test_demo_pipeline_matches_manifest_expectations():
    pipeline = Pipeline()
    summary = await pipeline.run_demo(persist=False)

    assert summary.total_urls == 17

    results_by_url = {r.url: r for r in summary.results}

    for entry in FixtureRegistry(DEFAULT_FIXTURES_DIR).entries:
        expected = entry["expected"]
        url = entry["url"]
        result = results_by_url[url]

        assert result.pipeline_status == expected["pipeline_status"], (
            f"{entry['id']}: expected status {expected['pipeline_status']}, "
            f"got {result.pipeline_status}"
        )

        if result.classification:
            assert result.classification.is_content_page == expected["is_content_page"], (
                f"{entry['id']}: content page mismatch"
            )
            if entry["id"] == "blocked_captcha":
                assert result.classification.page_type == PageType.NEWS_ARTICLE, (
                    f"{entry['id']}: expected news_article from /article/ URL"
                )

        if result.duplicate:
            assert result.duplicate.is_duplicate == expected["is_duplicate"], (
                f"{entry['id']}: duplicate mismatch"
            )

        is_blocked = result.fetch.status == FetchStatus.BLOCKED
        assert is_blocked == expected["is_blocked"], f"{entry['id']}: blocked mismatch"

        for variant in entry.get("expected_variants", []):
            variant_result = results_by_url[variant["url"]]
            assert variant_result.pipeline_status == variant["pipeline_status"]
            assert variant_result.duplicate is not None
            assert variant_result.duplicate.is_duplicate == variant["is_duplicate"]


@pytest.mark.asyncio
async def test_demo_summary_counts():
    pipeline = Pipeline()
    summary = await pipeline.run_demo(persist=False)

    assert summary.successful_extractions == 10
    assert summary.blocked_pages == 1
    assert summary.duplicates_removed == 2
    assert summary.skipped_pages == 7
