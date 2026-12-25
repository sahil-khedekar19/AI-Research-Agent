# AI Research Agent

An evidence-aware research application that decomposes a question, searches multiple web sources, extracts page text, checks citations against retrieved sources, and produces a Markdown report. It includes a FastAPI backend, a Streamlit dashboard, SQLite persistence, Markdown/PDF export, and a credential-free demo mode.

> **Citation integrity:** demo records are visibly labeled and never used as evidence. In live runs, generated finding citations are retained only when they point to retrieved source IDs. This is citation validation, not a guarantee that every source or conclusion is correct.

## Features

- LangGraph workflow for analysis, planning, search, extraction, analysis, verification, and report generation.
- Tavily multi-query search with URL deduplication, bounded source counts, retries, and request timeouts.
- OpenAI structured JSON responses with model configuration and token usage tracking.
- Readable webpage extraction with graceful fallback to search snippets.
- Research status API, persistent history, and source/report storage in SQLite.
- Streamlit progress dashboard, research plan, source links, and Markdown/PDF downloads.
- No-key demo mode that completes end-to-end without claiming unverified results.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit dashboard] --> API[FastAPI]
    API --> DB[(SQLite / SQLAlchemy)]
    API --> G[LangGraph workflow]
    G --> QA[Query analyzer]
    QA --> PL[Research planner]
    PL --> WS[Tavily search]
    WS --> EX[Content extraction]
    EX --> AN[Research analyst / OpenAI]
    AN --> FV[Fact verification]
    FV --> RG[Report generator]
    RG --> DB
    DB --> UI
```

### Agent workflow

1. Analyze the research query and produce bounded search phrases.
2. Plan the research tasks and evidence collection.
3. Search Tavily and deduplicate by URL (or use explicitly labeled fixtures when Tavily is not configured).
4. Fetch and clean HTML content; inaccessible pages retain their search snippets.
5. Synthesize only from collected evidence (when OpenAI is configured).
6. Remove findings with missing, malformed, or out-of-range source references.
7. Generate a cited Markdown report, persist it, and make it exportable.

## Technology

Python 3.11+, FastAPI, Pydantic Settings, LangGraph, OpenAI, Tavily Search, SQLAlchemy, SQLite, HTTPX, Beautiful Soup, Streamlit, ReportLab, and pytest.

## Installation

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Python 3.11 or newer is supported. Set `OPENAI_API_KEY` and `TAVILY_API_KEY` in `.env` for live research. Both are optional. Without Tavily, the workflow uses demo placeholders and displays a clear warning. OpenAI enables query decomposition and evidence synthesis; without it, retrieved source excerpts remain available but no AI-generated claims are asserted.

## Run locally

Start the API:

```powershell
uvicorn app.main:app --reload
```

In another terminal:

```powershell
streamlit run frontend/streamlit_app.py
```

Open `http://localhost:8501`. API docs are available at `http://localhost:8000/docs`. SQLite is created at `data/research.db` by default.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI API key for analysis | unset |
| `OPENAI_MODEL` | OpenAI model name | `gpt-4o-mini` |
| `TAVILY_API_KEY` | Tavily Search API key | unset |
| `DEMO_MODE` | Force non-evidence demo behavior | `false` |
| `DATABASE_URL` | SQLAlchemy database URL | `sqlite:///./data/research.db` |
| `REQUEST_TIMEOUT_SECONDS` | HTTP and model request timeout | `20` |
| `MAX_SEARCH_QUERIES` | Maximum generated search phrases | `5` |
| `MAX_SOURCE_CONTENT_CHARS` | Per-page extraction bound | `12000` |
| `MAX_REPORT_SOURCE_CHARS` | Maximum source text sent for synthesis | `30000` |

Depth targets are Quick: 3–5 sources, Standard: 5–10, Deep: 10–20. Provider availability and query relevance may result in fewer sources.

## API

- `GET /api/health` — health check.
- `POST /api/research` — queue a query. JSON: `{"query":"Compare Python and Java for backend development","depth":"standard"}`. Returns `202` with an ID.
- `GET /api/research/{research_id}` — status, plan, sources, report, and execution metadata.
- `GET /api/history?limit=20` — recent saved research.
- `GET /api/research/{research_id}/export?format=markdown` — download Markdown; `format=pdf` downloads PDF.

Research execution runs in a background task in the API process. For production multi-worker deployment, replace the in-process task scheduler with a durable queue.

## Example questions

- What are the latest developments in Agentic AI?
- Compare Python and Java for backend development.
- Research the current AI startup ecosystem in India.
- What are recent developments in electric vehicles?

## Testing

```powershell
pytest -q
```

Tests use isolated SQLite storage, force demo mode, and do not call paid external APIs.

## Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

The API is exposed on port 8000 and Streamlit on port 8501. SQLite data persists in the `research-data` volume.

## Screenshots

Screenshots are not included yet. Run the application locally to capture the dashboard.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please add tests for behavior changes, avoid committing `.env` or database files, and clearly label any demo or non-verified content.

## Limitations and future improvements

- Background jobs are in-process and are not durable across restarts or coordinated across multiple API workers.
- Web extraction is best-effort; paywalls, JavaScript-only pages, and robots restrictions may limit retrieved text.
- Automated source-ID checking does not independently prove semantic entailment; human review remains important.
- Potential improvements: durable task queue, migrations, authentication, rate limiting, richer provenance/claim audit, and evaluation datasets.

## License

MIT. See [LICENSE](LICENSE).
