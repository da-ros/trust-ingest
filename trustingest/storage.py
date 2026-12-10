"""SQLite persistence, timestamped run archives, and JSON export."""

import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from trustingest.config import settings
from trustingest.schemas import CrawlResult, PipelineSummary, RunInfo


class Storage:
    def __init__(self, db_path: str | None = None, output_dir: str | None = None) -> None:
        self.db_path = db_path or settings.db_path
        self.output_dir = Path(output_dir or settings.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS crawl_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    normalized_url TEXT NOT NULL,
                    pipeline_status TEXT,
                    quality_score REAL,
                    is_duplicate INTEGER DEFAULT 0,
                    is_blocked INTEGER DEFAULT 0,
                    result_json TEXT NOT NULL,
                    processed_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_result(self, result: CrawlResult) -> None:
        payload = result.model_dump(mode="json")
        fetch = payload.get("fetch")
        if isinstance(fetch, dict):
            fetch.pop("html", None)

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO crawl_results
                    (url, normalized_url, pipeline_status, quality_score,
                     is_duplicate, is_blocked, result_json, processed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.url,
                    result.normalized_url,
                    result.pipeline_status,
                    result.quality.quality_score if result.quality else 0.0,
                    int(result.duplicate.is_duplicate) if result.duplicate else 0,
                    int(result.fetch.status.value == "blocked"),
                    json.dumps(payload),
                    result.processed_at.isoformat(),
                ),
            )
            conn.commit()

    def _compact_summary_dict(self, summary: PipelineSummary) -> dict:
        data = summary.to_report_dict()
        for result in data.get("results", []):
            fetch = result.get("fetch")
            if isinstance(fetch, dict):
                fetch.pop("html", None)
        return data

    def save_summary(
        self,
        summary: PipelineSummary,
        label: str | None = None,
        filename: str = "pipeline_summary.json",
    ) -> Path:
        """Save a timestamped run archive and update the latest summary copy."""
        run_info = self.save_run(summary, label=label)
        latest_path = self.output_dir / filename
        latest_path.write_text(
            (Path(run_info.path) / "pipeline_summary.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        return latest_path

    def save_run(self, summary: PipelineSummary, label: str | None = None) -> RunInfo:
        created_at = datetime.now(UTC)
        run_label = label or "run"
        local_created = created_at.astimezone(ZoneInfo(settings.display_timezone))
        run_id = f"{local_created.strftime('%Y-%m-%d_%H-%M-%S')}_{run_label}"
        run_dir = self.output_dir / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        summary_data = self._compact_summary_dict(summary)
        (run_dir / "pipeline_summary.json").write_text(
            json.dumps(summary_data, indent=2),
            encoding="utf-8",
        )

        run_info = RunInfo(
            run_id=run_id,
            label=run_label,
            created_at=created_at.isoformat(),
            path=str(run_dir),
            total_urls=summary.total_urls,
            successful_extractions=summary.successful_extractions,
            blocked_pages=summary.blocked_pages,
            duplicates_removed=summary.duplicates_removed,
            average_quality_score=summary.average_quality_score,
        )
        (run_dir / "meta.json").write_text(
            run_info.model_dump_json(indent=2),
            encoding="utf-8",
        )
        self._update_run_index(run_info)
        return run_info

    def _update_run_index(self, run_info: RunInfo) -> None:
        runs_dir = self.output_dir / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        index_path = runs_dir / "index.json"

        existing: list[dict] = []
        if index_path.exists():
            existing = json.loads(index_path.read_text(encoding="utf-8"))

        existing = [item for item in existing if item.get("run_id") != run_info.run_id]
        existing.insert(0, run_info.model_dump())
        index_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    @staticmethod
    def _remove_from_index(output_dir: Path, run_id: str) -> None:
        index_path = output_dir / "runs" / "index.json"
        if not index_path.exists():
            return

        remaining = [
            item
            for item in json.loads(index_path.read_text(encoding="utf-8"))
            if item.get("run_id") != run_id
        ]
        if remaining:
            index_path.write_text(json.dumps(remaining, indent=2), encoding="utf-8")
        else:
            index_path.unlink(missing_ok=True)

    @staticmethod
    def _sync_latest_summary(output_dir: Path) -> None:
        latest_path = output_dir / "pipeline_summary.json"
        archived = [
            run for run in Storage.discover_runs(output_dir) if not run.is_legacy
        ]
        if archived:
            summary = Storage.load_run_summary(archived[0])
            latest_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        elif latest_path.exists():
            latest_path.unlink(missing_ok=True)

    @staticmethod
    def delete_run(output_dir: Path, run_info: RunInfo) -> None:
        """Delete one archived run and refresh the latest summary snapshot."""
        output_dir = output_dir.resolve()

        if run_info.is_legacy:
            legacy_path = output_dir / "pipeline_summary.json"
            if legacy_path.exists():
                legacy_path.unlink()
            return

        run_dir = Path(run_info.path)
        if run_dir.exists() and run_dir.is_dir():
            shutil.rmtree(run_dir)

        Storage._remove_from_index(output_dir, run_info.run_id)
        Storage._sync_latest_summary(output_dir)

    @staticmethod
    def delete_all_runs(output_dir: Path) -> int:
        """Delete every archived run under output_dir/runs/ and the latest snapshot."""
        output_dir = output_dir.resolve()
        deleted = 0
        runs_root = output_dir / "runs"

        if runs_root.exists():
            for entry in runs_root.iterdir():
                if entry.is_dir():
                    shutil.rmtree(entry)
                    deleted += 1
            (runs_root / "index.json").unlink(missing_ok=True)

        legacy_path = output_dir / "pipeline_summary.json"
        if legacy_path.exists():
            legacy_path.unlink(missing_ok=True)

        return deleted

    @staticmethod
    def discover_runs(output_dir: Path) -> list[RunInfo]:
        output_dir = output_dir.resolve()
        runs: dict[str, RunInfo] = {}

        index_path = output_dir / "runs" / "index.json"
        if index_path.exists():
            for item in json.loads(index_path.read_text(encoding="utf-8")):
                runs[item["run_id"]] = RunInfo.model_validate(item)

        runs_root = output_dir / "runs"
        if runs_root.exists():
            for run_dir in runs_root.iterdir():
                if not run_dir.is_dir():
                    continue
                summary_path = run_dir / "pipeline_summary.json"
                if not summary_path.exists():
                    continue

                meta_path = run_dir / "meta.json"
                if meta_path.exists():
                    info = RunInfo.model_validate(
                        json.loads(meta_path.read_text(encoding="utf-8"))
                    )
                else:
                    summary = json.loads(summary_path.read_text(encoding="utf-8"))
                    info = RunInfo(
                        run_id=run_dir.name,
                        label=run_dir.name.split("_")[-1] if "_" in run_dir.name else "run",
                        created_at=datetime.fromtimestamp(
                            summary_path.stat().st_mtime, tz=UTC
                        ).isoformat(),
                        path=str(run_dir),
                        total_urls=summary.get("total_urls", 0),
                        successful_extractions=summary.get("successful_extractions", 0),
                        blocked_pages=summary.get("blocked_pages", 0),
                        duplicates_removed=summary.get("duplicates_removed", 0),
                        average_quality_score=summary.get("average_quality_score", 0.0),
                    )
                runs[info.run_id] = info

        legacy_path = output_dir / "pipeline_summary.json"
        if legacy_path.exists() and not any(not info.is_legacy for info in runs.values()):
            summary = json.loads(legacy_path.read_text(encoding="utf-8"))
            legacy_id = "legacy_latest"
            if legacy_id not in runs:
                runs[legacy_id] = RunInfo(
                    run_id=legacy_id,
                    label="latest",
                    created_at=datetime.fromtimestamp(
                        legacy_path.stat().st_mtime, tz=UTC
                    ).isoformat(),
                    path=str(output_dir),
                    total_urls=summary.get("total_urls", 0),
                    successful_extractions=summary.get("successful_extractions", 0),
                    blocked_pages=summary.get("blocked_pages", 0),
                    duplicates_removed=summary.get("duplicates_removed", 0),
                    average_quality_score=summary.get("average_quality_score", 0.0),
                    is_legacy=True,
                )

        return sorted(runs.values(), key=lambda run: run.created_at, reverse=True)

    @staticmethod
    def load_run_summary(run_info: RunInfo) -> dict:
        if run_info.is_legacy:
            summary_path = Path(run_info.path) / "pipeline_summary.json"
        else:
            summary_path = Path(run_info.path) / "pipeline_summary.json"
        return json.loads(summary_path.read_text(encoding="utf-8"))

    def load_all_results(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT result_json FROM crawl_results ORDER BY id DESC"
            ).fetchall()
        return [json.loads(row[0]) for row in rows]
