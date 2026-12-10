# TrustIngest

TrustIngest is a web content ingestion pipeline for search indexes and retrieval-augmented generation. It runs locally, fetches pages politely, drops listings and blocked responses before extraction, and keeps a cleaned document with an explainable quality score.

A kept page has a title, byline, date, language, and main text. A rejected page has a reason. That record is what a later chunker or indexer should read, instead of raw HTML.

## Architecture

One URL moves left to right. A crawl repeats the same path for every seed.

![TrustIngest architecture. Seed URLs, the CLI, and the Streamlit dashboard enter a per-URL pipeline: normalize, fetch live or from fixtures, detect blocks, classify, extract, dedupe, and score. Results land in SQLite and JSON archives when persistence is on.](docs/architecture.webp)

**Inputs.** A seed file, a single URL, or the local HTML fixtures. Live runs request remote sites. The offline demo is served from `examples/fixtures/` and does not use the network.

**Clients.** The Typer CLI (`python main.py`, or `trustingest` after `pip install -e .`) and the Streamlit dashboard both call `Pipeline`. The dashboard also opens saved runs for review.

**Configuration.** `TRUSTINGEST_*` variables and an optional `.env` file set the User-Agent, timeout, retries, per-domain delay, robots behavior, database path, output directory, and the timezone used for run folder names and dashboard timestamps. User-Agent and timeout apply to the robots check and to httpx. Retries apply to httpx. The per-domain delay applies to the rate limiter.

**Pipeline, per URL.**

| Step | What it does | Where a page can leave |
|------|----------------|------------------------|
| URL normalizer | Drops tracking parameters and fragments, lowercases the host, and folds `/amp/`, `/print/`, and `/mobile/` copies onto one path. | |
| Live or fixtures | Live runs continue to robots and httpx. Fixture runs read local HTML and skip both. | |
| robots.txt | When `RESPECT_ROBOTS` is on, a disallowed URL is not requested. | `blocked` |
| Per-domain rate limit | Waits between requests to the same domain. | |
| httpx fetch | Async GET with retries, timeout, and the configured User-Agent. | A timeout is `blocked`. Any other failed request is `fetch_error`. |
| Block detector | Marks 403, 429, 503, and challenge or interstitial HTML as blocked. A response with no HTML stops here. | `blocked`, or `fetch_error` when there is no HTML |
| Page classifier | Uses the URL and HTML to name the page type and decide whether it is worth extracting. | Listings, search, tag, login, author, and pagination pages are `skipped_not_content` |
| Extractor | Reads title, byline, date, language, and main text with trafilatura, then readability-lxml if needed. | |
| Deduper | Matches canonical URLs, SHA-256 text hashes, and near-duplicate simhashes. An empty body is not treated as a duplicate. | `duplicate` |
| Quality scorer | Scores every outcome from 0 to 1 and lists the reasons and warnings. | `success` when main text was kept. `extraction_failed` when the body is empty. |

A blocked or failed fetch still stores a page type for display. Those scores are 0.

**When persist is on.** Each result is a row in SQLite (`trustingest.db` by default). The run is archived under `output/runs/<timestamp>_<label>/`, and that summary is copied to `output/pipeline_summary.json`. Raw HTML is removed from both. The CLI prints the counts. The dashboard reads the JSON archives.

Pass `--no-persist` to score a page without writing the database or a run archive.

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

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Run

Start with the offline demo. It is the safe way to check classification, extraction, and scoring.

```bash
python main.py demo

# Archives go to ./output. Pass -o to use another directory.
python main.py demo -o /tmp/trustingest-demo

# One fixture URL, without a database or run archive
python main.py url "https://demo.trustingest.test/news/municipal-ai-rules" \
  --fixtures examples/fixtures --no-persist

# Live crawl of the public seed list
python main.py crawl examples/seed_urls.txt

trustingest version
streamlit run app.py
```

`examples/seed_urls.txt` is the live seed list: long-form and reference pages, posts, docs, wiki pages, search and category listings, and tracking-parameter copies of two of those pages. `python main.py demo` loads its 17 URLs from the fixture manifest. `examples/demo_urls.txt` is that same list.

`examples/sample_output.json` is one successful page from the synthetic fixtures, with the raw HTML removed. It is the result shape a downstream indexer would see.

### Offline demo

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

### Dashboard

`streamlit run app.py` reviews the JSON archives in an output directory. It can also run one URL, or a seed file from `examples/`, through the same pipeline.

- Point the sidebar at `output/`, or at any directory you passed with `-o`.
- Pick a timestamped run under `output/runs/`.
- Review status counts, the page table, extracted text, skip reasons, and the raw JSON.

The latest run is also copied to `output/pipeline_summary.json`. Generated files under `output/` are gitignored, as are `*.db` files, including the default `trustingest.db`.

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
| `DISPLAY_TIMEZONE` | `America/New_York` | Timezone for run folder names and dashboard timestamps |

The default User-Agent points at the reserved `.test` domain and is meant for local runs. Before a live crawl, set `TRUSTINGEST_USER_AGENT` to a string that names this crawler and includes a way to contact you.

## Layout

```text
trust-ingest/
  trustingest/          # pipeline package; CLI lives in trustingest/cli.py
  tests/
  docs/
    architecture.webp   # system diagram used above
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

## Scope

The pipeline covers fetch, classification, extraction, deduplication, scoring, local storage, a CLI, and a review dashboard. Exporting RAG chunks and scheduling recrawls belong downstream of the scored documents this tool already writes.

## Fetching sites you do not control

Use the offline demo to check scoring or extraction. For any other host, fetch only URLs you are allowed to request, identify the crawler in the User-Agent, and keep the rate limit on. Leave `output/` and the SQLite database uncommitted. A live run can store full page text and response headers from those sites.

## License

This project is intended for release under the MIT License. The tree does not yet include a `LICENSE` file or a copyright notice. Add both, under your name, before you publish.
