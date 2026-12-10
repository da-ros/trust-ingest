"""Streamlit dashboard for TrustIngest results."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st

from trustingest.config import settings
from trustingest.fixtures import DEFAULT_FIXTURES_DIR
from trustingest.pipeline import Pipeline
from trustingest.schemas import RunInfo
from trustingest.storage import Storage
from trustingest.time_display import format_run_time

STATUS_META = {
    "success": {"icon": "✓", "label": "Success", "color": "#0f766e", "bg": "#ccfbf1"},
    "blocked": {"icon": "✕", "label": "Blocked", "color": "#b91c1c", "bg": "#fee2e2"},
    "duplicate": {"icon": "⧉", "label": "Duplicate", "color": "#a16207", "bg": "#fef3c7"},
    "skipped_not_content": {"icon": "⊘", "label": "Skipped", "color": "#475569", "bg": "#e2e8f0"},
    "fetch_error": {"icon": "!", "label": "Fetch error", "color": "#c2410c", "bg": "#ffedd5"},
    "extraction_failed": {"icon": "!", "label": "Extract failed", "color": "#c2410c", "bg": "#ffedd5"},
}

CUSTOM_CSS = """
<style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    .ti-header { margin-bottom: 0.25rem; }
    .ti-subtitle { color: #64748b; font-size: 0.95rem; margin-bottom: 1.5rem; }
    .ti-card {
        background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1rem 1.1rem;
        margin-bottom: 0.75rem;
    }
    .ti-tag-row { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.35rem 0 0.75rem 0; }
    .ti-tag {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 999px;
        font-size: 0.78rem;
        line-height: 1.35;
        border: 1px solid transparent;
        white-space: nowrap;
    }
    .ti-tag-neutral { background: #f1f5f9; color: #334155; border-color: #e2e8f0; }
    .ti-tag-good { background: #ecfdf5; color: #065f46; border-color: #a7f3d0; }
    .ti-tag-warn { background: #fffbeb; color: #92400e; border-color: #fde68a; }
    .ti-tag-bad { background: #fef2f2; color: #991b1b; border-color: #fecaca; }
    .ti-status {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .ti-meta-label { color: #64748b; font-size: 0.82rem; margin-bottom: 0.15rem; }
    .ti-meta-value { color: #0f172a; font-size: 0.95rem; margin-bottom: 0.75rem; word-break: break-word; }
    div[data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 0.65rem 0.85rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
</style>
"""


EXAMPLES_DIR = ROOT / "examples"
DEMO_FIXTURE_HOST = "demo.trustingest.test"


def _example_url_files() -> list[Path]:
    if not EXAMPLES_DIR.is_dir():
        return []
    return sorted(path for path in EXAMPLES_DIR.glob("*.txt") if path.is_file())


def _read_url_file(path: Path) -> list[str]:
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _uses_local_fixtures(urls: list[str]) -> bool:
    if not urls:
        return False
    return all(urlparse(url).hostname == DEMO_FIXTURE_HOST for url in urls)


def _crawl_single_url(url: str, output_dir: Path, persist: bool) -> dict:
    pipeline = Pipeline()
    pipeline.storage.output_dir = output_dir
    summary = asyncio.run(
        pipeline.run([url.strip()], persist=persist, run_label="url-test")
    )
    if not summary.results:
        raise ValueError("Pipeline returned no result.")
    payload = summary.results[0].model_dump(mode="json")
    fetch = payload.get("fetch")
    if isinstance(fetch, dict):
        fetch.pop("html", None)
    return payload


def _humanize(text: str) -> str:
    return text.replace("_", " ").replace(",", " ·").strip()


def _status_badge(status: str) -> str:
    meta = STATUS_META.get(status, {"icon": "•", "label": _humanize(status), "color": "#334155", "bg": "#e2e8f0"})
    return (
        f'<span class="ti-status" style="color:{meta["color"]}; background:{meta["bg"]};">'
        f'{meta["icon"]} {meta["label"]}</span>'
    )


def _tag_html(text: str, kind: str = "neutral") -> str:
    css = {"neutral": "ti-tag-neutral", "good": "ti-tag-good", "warn": "ti-tag-warn", "bad": "ti-tag-bad"}[kind]
    return f'<span class="ti-tag {css}">{_humanize(text)}</span>'


def _render_tags(title: str, tags: list[str], kind: str = "neutral") -> None:
    if not tags:
        return
    st.markdown(f"**{title}**")
    st.markdown(
        '<div class="ti-tag-row">' + "".join(_tag_html(tag, kind) for tag in tags) + "</div>",
        unsafe_allow_html=True,
    )


def _format_run_label(run: RunInfo) -> str:
    try:
        timestamp = format_run_time(run.created_at)
    except ValueError:
        timestamp = run.created_at

    suffix = " (legacy)" if run.is_legacy else ""
    return (
        f"{timestamp} · {run.label} · "
        f"{run.successful_extractions}/{run.total_urls} ok · "
        f"Q {run.average_quality_score:.2f}{suffix}"
    )


def _page_title(item: dict) -> str:
    extraction = item.get("extraction") or {}
    return extraction.get("title") or item.get("url", "Unknown URL")


def _display_page_type(item: dict) -> str:
    extraction = item.get("extraction") or {}
    classification = item.get("classification") or {}
    page_type = extraction.get("page_type") or classification.get("page_type") or "unknown"
    return _humanize(str(page_type))


def _display_language(item: dict) -> str:
    extraction = item.get("extraction") or {}
    return extraction.get("language") or "—"


def _filter_results(results: list[dict], statuses: list[str], query: str) -> list[dict]:
    filtered = results
    if statuses:
        filtered = [item for item in filtered if item.get("pipeline_status") in statuses]
    if query:
        needle = query.lower()
        filtered = [
            item
            for item in filtered
            if needle in item.get("url", "").lower()
            or needle in _page_title(item).lower()
        ]
    return filtered


def _count_chart(data: dict[str, int], category_label: str, value_label: str, horizontal: bool = True) -> None:
    if not data:
        st.caption("No data to chart.")
        return

    frame = pd.DataFrame(
        [{category_label: _humanize(key), value_label: value} for key, value in data.items()]
    ).sort_values(value_label, ascending=True)

    if horizontal:
        chart = (
            alt.Chart(frame)
            .mark_bar(cornerRadiusEnd=4, color="#0f766e")
            .encode(
                x=alt.X(f"{value_label}:Q", title=value_label),
                y=alt.Y(f"{category_label}:N", sort="-x", title=""),
                tooltip=[
                    alt.Tooltip(f"{category_label}:N", title=category_label),
                    alt.Tooltip(f"{value_label}:Q", title=value_label),
                ],
            )
            .properties(height=max(180, 28 * len(frame)))
        )
    else:
        chart = (
            alt.Chart(frame)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#0369a1")
            .encode(
                x=alt.X(f"{category_label}:N", sort="-y", title=""),
                y=alt.Y(f"{value_label}:Q", title=value_label),
                tooltip=[
                    alt.Tooltip(f"{category_label}:N", title=category_label),
                    alt.Tooltip(f"{value_label}:Q", title=value_label),
                ],
            )
            .properties(height=260)
        )

    st.altair_chart(chart, use_container_width=True)


def _successful_results(results: list[dict]) -> list[dict]:
    return [item for item in results if item.get("pipeline_status") == "success"]


def _content_key(prefix: str, item: dict, index: int | None = None) -> str:
    slug = str(item.get("url") or item.get("normalized_url") or "item")
    suffix = f"-{index}" if index is not None else ""
    return f"{prefix}-{abs(hash(slug))}{suffix}"


def _render_full_extracted_content(
    item: dict,
    *,
    key_prefix: str,
    index: int | None = None,
) -> None:
    extraction = item.get("extraction") or {}
    content = extraction.get("main_content")
    if not content:
        st.caption("No extracted main content.")
        return

    word_count = extraction.get("word_count") or len(content.split())
    meta_cols = st.columns(4)
    meta_cols[0].caption(f"**Words:** {word_count:,}")
    meta_cols[1].caption(f"**Author:** {extraction.get('author') or '—'}")
    meta_cols[2].caption(f"**Published:** {extraction.get('published_date') or '—'}")
    meta_cols[3].caption(f"**Language:** {_display_language(item)}")

    st.text_area(
        "Full extracted text",
        value=content,
        height=min(520, 160 + word_count // 3),
        label_visibility="collapsed",
        disabled=True,
        key=_content_key(key_prefix, item, index),
    )

    safe_title = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in _page_title(item)[:60])
    st.download_button(
        "Download text",
        data=content,
        file_name=f"{safe_title or 'extracted'}.txt",
        mime="text/plain",
        key=_content_key(f"{key_prefix}-dl", item, index),
    )


def _link_markdown(label: str, url: str | None) -> None:
    if not url:
        st.markdown(f"**{label}:** —")
        return
    st.markdown(f"**{label}:** [{url}]({url})")


def _render_test_url_view(output_dir: Path) -> None:
    st.markdown("#### Test a single URL")
    st.caption("Run one URL through the live pipeline without editing seed files.")

    test_cols = st.columns([4, 1])
    test_url = test_cols[0].text_input(
        "URL",
        placeholder="https://example.com/news/example-article",
        key="dashboard_test_url",
        label_visibility="collapsed",
    )
    save_test_run = test_cols[1].checkbox("Save run", value=False, help="Archive result to output/runs/")

    if st.button("Run pipeline", type="primary", use_container_width=False):
        cleaned = test_url.strip()
        if not cleaned:
            st.warning("Enter a URL to test.")
        elif not cleaned.startswith(("http://", "https://")):
            st.warning("URL must start with http:// or https://")
        else:
            try:
                with st.spinner(f"Crawling {cleaned}..."):
                    st.session_state["test_result"] = _crawl_single_url(
                        cleaned, output_dir, persist=save_test_run
                    )
                if save_test_run:
                    st.success("Saved to run archive. Switch to **Batch runs** to view it.")
                    st.rerun()
                else:
                    st.success("Pipeline finished.")
            except Exception as exc:
                st.error(f"Pipeline failed: {exc}")

    if st.session_state.get("test_result"):
        st.markdown("#### Result")
        _render_page_card(st.session_state["test_result"])
        test_result = st.session_state["test_result"]
        if test_result.get("pipeline_status") == "success":
            st.markdown("#### Extracted content")
            _render_full_extracted_content(test_result, key_prefix="test")
        with st.expander("Raw result JSON"):
            st.json(st.session_state["test_result"])
    else:
        st.info("Enter a URL above and click **Run pipeline** to see classification, extraction, and quality scoring.")


def _render_crawl_batch_view(output_dir: Path) -> None:
    st.markdown("#### Crawl a batch")
    st.caption("Choose a URL list from examples/ and run every address in it.")

    files = _example_url_files()
    if not files:
        st.warning("No .txt files found in examples/.")
        return

    selected_name = st.selectbox(
        "URL file",
        options=[path.name for path in files],
        key="batch_url_file",
    )
    selected = EXAMPLES_DIR / selected_name
    urls = _read_url_file(selected)
    offline = _uses_local_fixtures(urls)
    if offline:
        st.caption(f"{len(urls)} URLs, served from local fixtures.")
    else:
        st.caption(
            f"{len(urls)} URLs, fetched live. "
            "The request uses TRUSTINGEST_USER_AGENT."
        )

    save_batch_run = st.checkbox(
        "Save run",
        value=True,
        key="save_batch_run",
        help="Archive the batch under output/runs/ and open it in Batch runs.",
    )
    if st.button("Crawl a batch", type="primary", disabled=not urls):
        try:
            pipeline = Pipeline()
            pipeline.storage.output_dir = output_dir
            fixtures_dir = DEFAULT_FIXTURES_DIR if offline else None
            with st.spinner(f"Crawling {len(urls)} URLs from {selected_name}..."):
                summary = asyncio.run(
                    pipeline.run(
                        urls,
                        persist=save_batch_run,
                        fixtures_dir=fixtures_dir,
                        run_label=selected.stem,
                    )
                )
            st.success(
                f"Finished {summary.total_urls} URLs: "
                f"{summary.successful_extractions} extracted, "
                f"{summary.blocked_pages} blocked, "
                f"{summary.duplicates_removed} duplicates, "
                f"{summary.skipped_pages} skipped."
            )
            if save_batch_run:
                st.session_state["open_batch_runs"] = True
                st.rerun()
        except Exception as exc:
            st.error(f"Pipeline failed: {exc}")


def _render_batch_runs_view(
    output_dir: Path,
    runs: list[RunInfo],
    selected_run: RunInfo | None,
) -> None:
    if not runs or selected_run is None:
        st.info(
            "No saved runs yet. Use **Crawl a batch** or **Test a URL**, "
            "or run `python main.py demo` from the command line."
        )
        return

    summary = Storage.load_run_summary(selected_run)
    results = summary.get("results", [])

    st.markdown(f"#### Run: {_format_run_label(selected_run)}")

    metric_cols = st.columns(6)
    metric_cols[0].metric("Total URLs", summary.get("total_urls", 0))
    metric_cols[1].metric("Successful", summary.get("successful_extractions", 0))
    metric_cols[2].metric("Blocked", summary.get("blocked_pages", 0))
    metric_cols[3].metric("Duplicates", summary.get("duplicates_removed", 0))
    metric_cols[4].metric("Skipped", summary.get("skipped_pages", 0))
    metric_cols[5].metric("Avg quality", f"{summary.get('average_quality_score', 0):.2f}")

    overview_tab, pages_tab, content_tab, reasons_tab, raw_tab = st.tabs(
        ["Overview", "Pages", "Extracted content", "Skip reasons", "Raw JSON"]
    )

    with overview_tab:
        left, right = st.columns([1.1, 0.9])

        with left:
            st.markdown("#### Status breakdown")
            status_counts: dict[str, int] = {}
            for item in results:
                status = item.get("pipeline_status", "unknown")
                status_counts[status] = status_counts.get(status, 0) + 1
            _count_chart(status_counts, "Status", "Pages")

        with right:
            st.markdown("#### Top quality articles")
            successes = [item for item in results if item.get("pipeline_status") == "success"]
            successes.sort(
                key=lambda item: (item.get("quality") or {}).get("quality_score", 0),
                reverse=True,
            )
            if successes:
                for item in successes[:5]:
                    quality = (item.get("quality") or {}).get("quality_score", 0)
                    title = _page_title(item)
                    url = item.get("url", "")
                    st.markdown(
                        f'<div class="ti-card">'
                        f'<div class="ti-meta-label">Quality {quality:.2f}</div>'
                        f'<div class="ti-meta-value"><a href="{url}" target="_blank">{title}</a></div>'
                        f"</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("No successful extractions in this run.")

    with pages_tab:
        all_statuses = sorted({item.get("pipeline_status", "unknown") for item in results})
        filter_cols = st.columns([2, 2])
        selected_statuses = filter_cols[0].multiselect(
            "Filter by status",
            options=all_statuses,
            format_func=lambda s: STATUS_META.get(s, {}).get("label", _humanize(s)),
            default=all_statuses,
        )
        search_query = filter_cols[1].text_input("Search URL or title")

        filtered = _filter_results(results, selected_statuses, search_query)
        st.caption(f"Showing {len(filtered)} of {len(results)} pages")

        table_rows = []
        for item in filtered:
            quality = item.get("quality") or {}
            extraction = item.get("extraction") or {}
            duplicate = item.get("duplicate") or {}
            table_rows.append(
                {
                    "Status": STATUS_META.get(item.get("pipeline_status", ""), {}).get(
                        "label", _humanize(item.get("pipeline_status", ""))
                    ),
                    "Title": _page_title(item),
                    "URL": item.get("url"),
                    "Page type": _display_page_type(item),
                    "Quality": quality.get("quality_score", 0),
                    "Duplicate": duplicate.get("is_duplicate", False),
                }
            )

        if table_rows:
            st.dataframe(
                table_rows,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "URL": st.column_config.LinkColumn("URL"),
                    "Quality": st.column_config.NumberColumn("Quality", format="%.2f"),
                },
            )

        for item in filtered:
            _render_page_card(item)

    with content_tab:
        successes = _successful_results(results)
        st.markdown("#### Extracted content")
        st.caption(f"{len(successes)} successfully extracted page(s) in this run.")

        if not successes:
            st.info("No successful extractions in this run.")
        else:
            titles = [_page_title(item) for item in successes]
            selected_idx = st.selectbox(
                "Select article",
                options=list(range(len(successes))),
                format_func=lambda i: f"{titles[i]} ({(successes[i].get('extraction') or {}).get('word_count', 0):,} words)",
            )
            selected_item = successes[selected_idx]

            header_cols = st.columns([4, 1])
            with header_cols[0]:
                st.markdown(f"### {titles[selected_idx]}")
                _link_markdown("Source", selected_item.get("url"))
            with header_cols[1]:
                if selected_item.get("url"):
                    st.link_button("Open URL", selected_item.get("url"), use_container_width=True)

            _render_full_extracted_content(
                selected_item,
                key_prefix=f"content-{selected_run.run_id}",
                index=selected_idx,
            )

            st.divider()
            st.markdown("#### All extracted pages")
            for idx, item in enumerate(successes):
                extraction = item.get("extraction") or {}
                with st.expander(
                    f"{_page_title(item)} · {(extraction.get('word_count') or 0):,} words",
                    expanded=False,
                ):
                    _link_markdown("Source", item.get("url"))
                    _render_full_extracted_content(
                        item,
                        key_prefix=f"content-all-{selected_run.run_id}",
                        index=idx,
                    )

    with reasons_tab:
        skipped_by_reason = summary.get("skipped_by_reason") or {}
        if skipped_by_reason:
            st.markdown("#### Skip reason breakdown")
            _count_chart(skipped_by_reason, "Reason", "Pages", horizontal=False)

            st.markdown("#### Details")
            for reason, count in sorted(skipped_by_reason.items(), key=lambda x: -x[1]):
                st.markdown(
                    f'<div class="ti-card">'
                    f'<span class="ti-tag ti-tag-warn">{count} pages</span> '
                    f'<span class="ti-tag ti-tag-neutral">{_humanize(reason)}</span>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No skipped pages with recorded reasons in this run.")

    with raw_tab:
        st.download_button(
            "Download run JSON",
            data=json.dumps(summary, indent=2),
            file_name=f"{selected_run.run_id}.json",
            mime="application/json",
        )
        st.json(summary)


def _render_page_card(item: dict) -> None:
    quality = item.get("quality") or {}
    classification = item.get("classification") or {}
    extraction = item.get("extraction") or {}
    duplicate = item.get("duplicate") or {}
    fetch = item.get("fetch") or {}
    status = item.get("pipeline_status", "unknown")
    title = _page_title(item)

    with st.container(border=True):
        header_left, header_right = st.columns([5, 1])
        with header_left:
            st.markdown(f"#### {title}")
            st.markdown(_status_badge(status), unsafe_allow_html=True)
        with header_right:
            url = item.get("url")
            if url:
                st.link_button("Open URL", url, use_container_width=True)

        col1, col2, col3 = st.columns(3)
        with col1:
            _link_markdown("URL", item.get("url"))
            _link_markdown("Canonical", extraction.get("canonical_url") or item.get("normalized_url"))
        with col2:
            st.markdown(f"**Page type:** {_display_page_type(item)}")
            st.markdown(f"**Quality score:** {quality.get('quality_score', 0):.2f}")
            st.markdown(f"**Word count:** {extraction.get('word_count', 0):,}")
        with col3:
            st.markdown(f"**Duplicate:** {'Yes' if duplicate.get('is_duplicate') else 'No'}")
            st.markdown(f"**Blocked:** {'Yes' if fetch.get('status') == 'blocked' else 'No'}")
            st.markdown(f"**Extractor:** {_humanize(extraction.get('extraction_method') or 'n/a')}")

        if item.get("skip_reason"):
            st.warning(f"Skip reason: {_humanize(item['skip_reason'])}")

        reason_cols = st.columns(2)
        with reason_cols[0]:
            _render_tags("Classification", classification.get("reasons") or [], "neutral")
        with reason_cols[1]:
            _render_tags("Quality signals", quality.get("quality_reasons") or [], "good")
            _render_tags("Warnings", quality.get("quality_warnings") or [], "warn")

        if extraction.get("summary"):
            st.markdown("**Summary**")
            st.write(extraction["summary"])

        if extraction.get("main_content"):
            label = "Full extracted content" if status == "success" else "Extracted text preview"
            with st.expander(label, expanded=status == "success"):
                if status == "success":
                    _render_full_extracted_content(item, key_prefix="card")
                else:
                    preview = extraction["main_content"]
                    if len(preview) > 1200:
                        preview = preview[:1200] + "..."
                    st.text(preview)


st.set_page_config(page_title="TrustIngest Dashboard", page_icon="🕸️", layout="wide")
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

st.markdown("## TrustIngest Dashboard")
st.markdown(
    '<p class="ti-subtitle">Reliable content ingestion and quality scoring for search and RAG</p>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Run browser")
    output_dir_input = st.text_input("Output directory", value=str(Path(settings.output_dir)))
    output_dir = Path(output_dir_input).expanduser()

    if st.button("Refresh runs", use_container_width=True):
        st.rerun()

    runs = Storage.discover_runs(output_dir) if output_dir.exists() else []
    if st.session_state.pop("open_batch_runs", False):
        st.session_state["dashboard_view_mode"] = "Batch runs"
        if runs:
            st.session_state["selected_run_id"] = runs[0].run_id

    if not runs:
        st.info("No runs found. Execute `python main.py demo` to create one.")
        selected_run = None
    else:
        run_labels = {run.run_id: _format_run_label(run) for run in runs}
        selected_run_id = st.selectbox(
            "Select run",
            options=list(run_labels.keys()),
            format_func=lambda run_id: run_labels[run_id],
            key="selected_run_id",
        )
        selected_run = next(run for run in runs if run.run_id == selected_run_id)

        st.divider()
        st.markdown("**Run details**")
        st.caption(f"ID: `{selected_run.run_id}`")
        st.caption(f"Label: `{selected_run.label}`")
        try:
            st.caption(f"Time: {format_run_time(selected_run.created_at)}")
        except ValueError:
            st.caption(f"Time: {selected_run.created_at}")
        st.caption(f"Path: `{selected_run.path}`")
        st.caption(f"Timezone: {settings.display_timezone}")

        st.divider()
        st.markdown("**Manage runs**")
        if selected_run.is_legacy:
            st.caption("Legacy entry removes only `pipeline_summary.json`.")

        confirm_one = st.checkbox("Confirm delete selected run", key="confirm_delete_run")
        if st.button(
            "Delete selected run",
            type="primary",
            disabled=not confirm_one,
            use_container_width=True,
        ):
            Storage.delete_run(output_dir, selected_run)
            st.success(f"Deleted run `{selected_run.run_id}`.")
            st.rerun()

        confirm_all = st.checkbox("Confirm delete ALL runs in this directory", key="confirm_delete_all")
        if st.button(
            "Delete all runs",
            disabled=not confirm_all,
            use_container_width=True,
        ):
            deleted = Storage.delete_all_runs(output_dir)
            st.success(f"Deleted {deleted} archived run(s).")
            st.rerun()

view_mode = st.radio(
    "Dashboard view",
    options=["Batch runs", "Test a URL", "Crawl a batch"],
    horizontal=True,
    label_visibility="collapsed",
    key="dashboard_view_mode",
)

st.divider()

if view_mode == "Test a URL":
    _render_test_url_view(output_dir)
elif view_mode == "Crawl a batch":
    _render_crawl_batch_view(output_dir)
else:
    _render_batch_runs_view(output_dir, runs, selected_run)
