"""Tests for timestamped run storage and discovery."""

import json
from pathlib import Path

from trustingest.schemas import CrawlResult, FetchResult, FetchStatus, PipelineSummary
from trustingest.storage import Storage


def _sample_summary() -> PipelineSummary:
    result = CrawlResult(
        url="https://example.com/article",
        normalized_url="https://example.com/article",
        fetch=FetchResult(
            url="https://example.com/article",
            normalized_url="https://example.com/article",
            status=FetchStatus.SUCCESS,
            status_code=200,
            html="<html><body>hello</body></html>",
        ),
        pipeline_status="success",
    )
    return PipelineSummary(
        total_urls=1,
        successful_extractions=1,
        results=[result],
        average_quality_score=0.8,
    )


def test_save_run_creates_timestamped_directory(tmp_path: Path):
    storage = Storage(output_dir=str(tmp_path))
    run_info = storage.save_run(_sample_summary(), label="demo")

    run_dir = Path(run_info.path)
    assert run_dir.exists()
    assert (run_dir / "pipeline_summary.json").exists()
    assert (run_dir / "meta.json").exists()

    summary = json.loads((run_dir / "pipeline_summary.json").read_text(encoding="utf-8"))
    assert summary["total_urls"] == 1
    assert "html" not in summary["results"][0]["fetch"]


def test_discover_runs_includes_archived_and_legacy(tmp_path: Path):
    storage = Storage(output_dir=str(tmp_path))
    storage.save_run(_sample_summary(), label="demo")
    storage.save_summary(_sample_summary(), label="live")

    runs = Storage.discover_runs(tmp_path)
    assert len(runs) >= 2
    assert runs[0].created_at >= runs[-1].created_at
    labels = {run.label for run in runs}
    assert "demo" in labels
    assert "live" in labels


def test_delete_run_removes_directory_and_updates_index(tmp_path: Path):
    storage = Storage(output_dir=str(tmp_path))
    run_info = storage.save_run(_sample_summary(), label="demo")

    Storage.delete_run(tmp_path, run_info)

    assert not Path(run_info.path).exists()
    assert Storage.discover_runs(tmp_path) == []


def test_delete_all_runs_clears_output(tmp_path: Path):
    storage = Storage(output_dir=str(tmp_path))
    storage.save_run(_sample_summary(), label="demo")
    storage.save_run(_sample_summary(), label="live")

    deleted = Storage.delete_all_runs(tmp_path)

    assert deleted == 2
    assert Storage.discover_runs(tmp_path) == []
    assert not (tmp_path / "pipeline_summary.json").exists()
