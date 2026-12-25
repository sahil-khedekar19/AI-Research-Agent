"""Tavily search integration and explicit no-credential demo results."""

import logging
from dataclasses import dataclass

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Normalized search result independent of the provider response shape."""

    url: str
    title: str
    snippet: str
    score: float | None = None
    is_demo: bool = False


DEPTH_COUNTS = {"quick": (3, 5), "standard": (5, 10), "deep": (10, 20)}


def _demo_results(query: str, limit: int) -> list[SearchResult]:
    """Return labeled fixture records without implying that pages were fetched."""
    examples = [
        ("General reference", "https://www.britannica.com/"),
        ("Research and publications", "https://www.nature.com/"),
        ("Public information", "https://www.nist.gov/"),
        ("Academic discovery", "https://scholar.google.com/"),
        ("Open knowledge", "https://www.wikipedia.org/"),
        ("Research archive", "https://arxiv.org/"),
        ("Government information", "https://www.usa.gov/"),
        ("Technical documentation", "https://www.python.org/doc/"),
        ("Data and statistics", "https://data.worldbank.org/"),
        ("News and analysis", "https://apnews.com/"),
    ]
    return [
        SearchResult(
            url=url,
            title=f"Demo placeholder: {title}",
            snippet=f"No live search was performed for: {query}",
            is_demo=True,
        )
        for title, url in examples[:limit]
    ]


class WebSearchService:
    """Run bounded, retryable Tavily searches and normalize/deduplicate results."""

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.25, min=0.25, max=2),
        reraise=True,
    )
    async def _search_tavily(self, query: str, limit: int) -> list[SearchResult]:
        settings = get_settings()
        timeout = httpx.Timeout(settings.request_timeout_seconds)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "search_depth": "advanced",
                    "max_results": limit,
                    "include_answer": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
        results = payload.get("results", [])
        if not isinstance(results, list):
            raise ValueError("Tavily returned an invalid results payload")
        normalized: list[SearchResult] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            url, title = item.get("url"), item.get("title")
            if not isinstance(url, str) or not isinstance(title, str):
                continue
            score = item.get("score")
            normalized.append(
                SearchResult(
                    url=url,
                    title=title[:500],
                    snippet=str(item.get("content") or "")[:2_000],
                    score=float(score) if isinstance(score, (int, float)) else None,
                )
            )
        return normalized

    async def search(self, queries: list[str], depth: str) -> list[SearchResult]:
        """Search queries up to the configured per-depth result cap."""
        settings = get_settings()
        minimum, maximum = DEPTH_COUNTS[depth]
        target_count = {"quick": minimum, "standard": minimum, "deep": minimum}[depth]
        if settings.use_demo_sources:
            logger.info("Using demo search records; live search is not configured")
            return _demo_results(queries[0] if queries else "research", target_count)

        per_query = max(1, (maximum + max(len(queries), 1) - 1) // max(len(queries), 1))
        found: list[SearchResult] = []
        seen: set[str] = set()
        for query in queries[: settings.max_search_queries]:
            try:
                results = await self._search_tavily(query, per_query)
            except (httpx.HTTPError, ValueError):
                logger.exception("Search request failed", extra={"query": query})
                continue
            for result in results:
                canonical = result.url.rstrip("/").lower()
                if canonical not in seen:
                    seen.add(canonical)
                    found.append(result)
                if len(found) >= maximum:
                    return found
        return found
