# TrustIngest

TrustIngest is a web content ingestion pipeline for search indexes and retrieval-augmented generation. It fetches pages politely, drops listings and blocked responses before extraction, and keeps a cleaned document with an explainable quality score.

Each kept page has a title, byline, date, language, and main text. Each rejected page has a reason. That record is what a later chunker or indexer should read, instead of raw HTML.

## Pipeline

```text
Seed URLs
   ↓
URL normalizer
   ↓
Robots.txt and per-domain rate limit
   ↓
Fetcher
   ↓
Block detection
   ↓
Page classifier
   ↓
Content extractor
   ↓
Duplicate detector
   ↓
Quality scorer
   ↓
SQLite, JSON archives, CLI summary, dashboard
```

| Step | Role |
|------|------|
| **Seed URLs** | Pages to ingest, from a text file, one URL, or the offline demo. |
| **URL normalizer** | Drops tracking parameters and fragments, lowercases the host, and folds `/amp/`, `/print/`, and `/mobile/` copies onto one path. |
| **Robots and rate limit** | Reads `robots.txt` when enabled and waits between requests to the same domain. |
| **Fetcher** | Async HTTP with retries, timeouts, and a configurable User-Agent. |
| **Block detection** | Stops on CAPTCHA or interstitial pages and on 403, 429, and 503 responses. |
| **Page classifier** | Uses the URL and HTML to decide the page type and whether the page is worth extracting. |
| **Content extractor** | Reads title, body, dates, and language with trafilatura, then readability-lxml if needed. |
| **Duplicate detector** | Matches normalized URLs, canonical URLs, exact text hashes, and near-duplicate simhashes. |
| **Quality scorer** | Assigns a score from 0 to 1 and lists the reasons and warnings behind it. |
| **Storage and review** | Writes SQLite rows and JSON run archives. The CLI prints a summary. The Streamlit app browses runs. |

## Stack

- httpx for async fetching
- urllib.robotparser for robots.txt
- BeautifulSoup for HTML signals
- trafilatura, with readability-lxml as a fallback
- simhash for near-duplicate text
- SQLite for local persistence
- Pydantic for result schemas
- Typer for the CLI
- Streamlit for the review dashboard
- pytest for the test suite

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Python 3.11 or newer is required.

## Commands

```bash
# Offline demo on synthetic pages. This is the safe way to validate the pipeline.
python main.py demo

# Same demo, writing archives somewhere other than ./output
python main.py demo -o output

# One fixture URL, without writing a database or run archive
python main.py url "https://demo.trustingest.test/news/municipal-ai-rules" \
  --fixtures examples/fixtures --no-persist

# Live crawl of the public seed list
python main.py crawl examples/seed_urls.txt

trustingest version
streamlit run app.py
```

`examples/seed_urls.txt` is the live seed list: encyclopedia and reference pages, news pages, essays, docs and wiki pages, search and category listings, and tracking-parameter copies of two of those pages. `examples/demo_urls.txt` is the offline demo and is resolved from local HTML, not from the network.

`examples/sample_output.json` is one successful page from those synthetic fixtures, with the raw HTML removed. It shows the result shape a downstream indexer would see.

## Offline demo

The demo serves 17 URLs from `examples/fixtures/`. The manifest records the expected status for each one.

| Pages | Expected result |
|-------|-----------------|
| News, blog, docs, and wiki pages | Extracted |
| Articles wrapped in ads, navigation, or nested templates | Extracted |
| One story under a tracking parameter and an AMP path | First copy kept, the other two marked duplicate |
| Category, search, tag, and login pages | Skipped as non-content |
| Browser-check interstitial | Blocked, with a reason, before extraction |

```bash
python main.py demo
pytest
```

## Dashboard

`streamlit run app.py` opens a browser for the JSON archives in an output directory.

- Point the sidebar at `output/` or at any directory you passed with `-o`.
- Pick a timestamped run under `output/runs/`.
- Review status counts, the page table, extracted text, skip reasons, and the raw JSON.

The latest run is also copied to `output/pipeline_summary.json`. Generated files under `output/` are gitignored. So are `*.db` files, including the default `trustingest.db`.

## Configuration

Settings use the `TRUSTINGEST_` prefix and an optional `.env` file.

| Variable | Default | Meaning |
|----------|---------|---------|
| `USER_AGENT` | `TrustIngest/0.1.0 (+https://demo.trustingest.test; respectful content ingestion)` | HTTP User-Agent |
| `REQUEST_TIMEOUT` | `15.0` | Request timeout in seconds |
| `MAX_RETRIES` | `3` | Fetch retries |
| `RATE_LIMIT_PER_DOMAIN` | `1.0` | Seconds between requests to one domain |
| `RESPECT_ROBOTS` | `true` | Honor robots.txt |
| `DB_PATH` | `trustingest.db` | SQLite path |
| `OUTPUT_DIR` | `output` | JSON archive directory |
| `DISPLAY_TIMEZONE` | `America/New_York` | Timezone used for run timestamps in the dashboard |

The default User-Agent points at the reserved `.test` domain and is meant for local runs. Before a live crawl, set `TRUSTINGEST_USER_AGENT` to a string that names this crawler and includes a way to contact you.

## Layout

```text
trust-ingest/
  trustingest/          # pipeline package; CLI lives in trustingest/cli.py
  tests/
  examples/
    fixtures/           # synthetic HTML, plus manifest.json
    demo_urls.txt
    seed_urls.txt       # public pages for a live crawl
    sample_output.json
  main.py               # `python main.py` delegates to the package CLI
  app.py                # Streamlit dashboard
  requirements.txt
  pyproject.toml
```

The console script installed by `pip install -e .` is `trustingest`. `python main.py` calls the same app.

## Scope

The pipeline currently covers fetch, classification, extraction, deduplication, scoring, local storage, a CLI, and a review dashboard. It does not yet export RAG chunks or schedule recrawls. Those belong downstream of the scored documents this tool already writes.

## Fetching sites you do not control

Run the offline demo when you want to check scoring or extraction. For any other host, fetch only URLs you are allowed to request, identify the crawler in the User-Agent, and keep the rate limit on. Do not commit `output/` or the SQLite database. A live run can store full page text and response headers from those sites.

## License

This project is intended for release under the MIT License. The tree does not yet include a `LICENSE` file or a copyright notice. Add both, under your name, before you publish.
