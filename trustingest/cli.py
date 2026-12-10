"""TrustIngest CLI entry point."""

import asyncio
import logging
from pathlib import Path

import typer

from trustingest.fixtures import DEFAULT_FIXTURES_DIR
from trustingest.pipeline import Pipeline
from trustingest.storage import Storage

app = typer.Typer(
    name="trustingest",
    help="Ingest web pages and score them for search and RAG indexing.",
    no_args_is_help=True,
)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def _print_summary(summary, output: Path, *, persisted: bool = True) -> None:
    typer.echo("")
    typer.echo("── Pipeline Summary ──")
    typer.echo(f"  Total URLs:            {summary.total_urls}")
    typer.echo(f"  Successful extractions:{summary.successful_extractions}")
    typer.echo(f"  Blocked pages:         {summary.blocked_pages}")
    typer.echo(f"  Duplicates removed:    {summary.duplicates_removed}")
    typer.echo(f"  Skipped pages:         {summary.skipped_pages}")
    typer.echo(f"  Avg quality score:     {summary.average_quality_score:.2f}")

    if summary.skipped_by_reason:
        typer.echo("")
        typer.echo("  Skipped by reason:")
        for reason, count in sorted(summary.skipped_by_reason.items(), key=lambda x: -x[1]):
            typer.echo(f"    {reason}: {count}")

    if persisted:
        runs = Storage.discover_runs(output)
        archived = next((run for run in runs if not run.is_legacy), None)
        if archived:
            typer.echo("")
            typer.echo(f"Run archived to {archived.path}")
        typer.echo(f"Latest summary: {output / 'pipeline_summary.json'}")


@app.command()
def url(
    target: str = typer.Argument(..., help="Single URL to crawl through the pipeline."),
    output: Path = typer.Option(
        Path("output"),
        "--output",
        "-o",
        help="Directory for JSON summary output.",
    ),
    no_persist: bool = typer.Option(
        False,
        "--no-persist",
        help="Skip persistence (SQLite + JSON run archive).",
    ),
    fixtures: Path | None = typer.Option(
        None,
        "--fixtures",
        help="Use local HTML fixtures instead of live fetching.",
    ),
) -> None:
    """Run the pipeline on a single URL (handy while validating seed URLs)."""
    mode = "fixture" if fixtures else "live"
    typer.echo(f"Processing 1 URL ({mode} mode)...")
    typer.echo(f"  {target}")

    pipeline = Pipeline()
    pipeline.storage.output_dir = output
    summary = asyncio.run(
        pipeline.run(
            [target],
            persist=not no_persist,
            fixtures_dir=fixtures,
            run_label="fixture" if fixtures else "live",
        )
    )

    result = summary.results[0] if summary.results else None
    if result:
        typer.echo("")
        typer.echo("── Result ──")
        typer.echo(f"  Status:        {result.pipeline_status}")
        if result.skip_reason:
            typer.echo(f"  Skip reason:   {result.skip_reason}")
        if result.classification:
            typer.echo(f"  Page type:     {result.classification.page_type.value}")
            typer.echo(f"  Content page:  {result.classification.is_content_page}")
            if result.classification.reasons:
                typer.echo(f"  Class reasons: {', '.join(result.classification.reasons)}")
        if result.extraction and result.extraction.title:
            typer.echo(f"  Title:         {result.extraction.title}")
        if result.quality:
            typer.echo(f"  Quality score: {result.quality.quality_score}")
            if result.quality.quality_reasons:
                typer.echo(f"  Quality:       {', '.join(result.quality.quality_reasons)}")

    _print_summary(summary, output, persisted=not no_persist)


@app.command()
def crawl(
    seeds: Path = typer.Argument(
        ...,
        help="Path to seed URLs file (one URL per line).",
        exists=True,
        readable=True,
    ),
    output: Path = typer.Option(
        Path("output"),
        "--output",
        "-o",
        help="Directory for JSON summary output.",
    ),
    no_persist: bool = typer.Option(
        False,
        "--no-persist",
        help="Skip SQLite persistence.",
    ),
    fixtures: Path | None = typer.Option(
        None,
        "--fixtures",
        help="Use local HTML fixtures instead of live fetching.",
    ),
) -> None:
    """Run the crawl pipeline on seed URLs."""
    urls = [
        line.strip()
        for line in seeds.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    if not urls:
        typer.echo("No URLs found in seed file.", err=True)
        raise typer.Exit(code=1)

    mode = "fixture" if fixtures else "live"
    typer.echo(f"Processing {len(urls)} URLs ({mode} mode)...")

    pipeline = Pipeline()
    pipeline.storage.output_dir = output
    summary = asyncio.run(
        pipeline.run(
            urls,
            persist=not no_persist,
            fixtures_dir=fixtures,
            run_label="fixture" if fixtures else "live",
        )
    )
    _print_summary(summary, output, persisted=not no_persist)


@app.command()
def demo(
    output: Path = typer.Option(
        Path("output"),
        "--output",
        "-o",
        help="Directory for JSON summary output.",
    ),
    fixtures_dir: Path = typer.Option(
        DEFAULT_FIXTURES_DIR,
        "--fixtures-dir",
        help="Directory containing manifest.json and html/ fixtures.",
    ),
    no_persist: bool = typer.Option(
        False,
        "--no-persist",
        help="Skip SQLite persistence.",
    ),
) -> None:
    """Run the controlled offline demo on 17 fixture URLs."""
    typer.echo(f"Running controlled demo from {fixtures_dir} ...")

    pipeline = Pipeline()
    pipeline.storage.output_dir = output
    summary = asyncio.run(
        pipeline.run_demo(fixtures_dir=fixtures_dir, persist=not no_persist)
    )
    _print_summary(summary, output, persisted=not no_persist)


@app.command()
def version() -> None:
    """Show version."""
    from trustingest import __version__

    typer.echo(f"TrustIngest v{__version__}")


if __name__ == "__main__":
    app()
