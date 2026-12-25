# Architecture notes

The FastAPI application accepts research jobs and persists them to SQLite via SQLAlchemy. LangGraph executes a linear, typed workflow whose nodes isolate query decomposition, planning, search, extraction, analysis, citation filtering, and report generation. The Streamlit UI polls the status endpoint and renders stored reports and sources.

External dependencies are isolated behind `WebSearchService`, `ContentExtractor`, and the graph's OpenAI completion helper. Tavily and OpenAI credentials are optional. Demo search records are explicitly marked `is_demo`, never passed off as fetched evidence, and cause the report to state that it contains no factual findings.

For a horizontally scaled deployment, use a durable job queue, database migrations, request rate limiting, and authenticated ownership of research records.
