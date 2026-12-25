"""Webpage extraction with bounded downloads and readable-text cleanup."""

import logging
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.services.search import SearchResult

logger = logging.getLogger(__name__)
BLOCKED_SCHEMES = {"file", "javascript", "data"}


@dataclass
class ExtractedSource:
    """A search result augmented with best-effort page text."""

    url: str
    title: str
    content: str
    relevance_score: float | None = None
    is_demo: bool = False


class ContentExtractor:
    """Fetch and clean HTML pages without failing the overall research run."""

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError)),
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=0.2, min=0.2, max=1),
        reraise=True,
    )
    async def _fetch(self, client: httpx.AsyncClient, url: str) -> str:
        response = await client.get(url, follow_redirects=True)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "").lower()
        if "html" not in content_type and "text/plain" not in content_type:
            return ""
        return response.text

    async def extract(self, result: SearchResult) -> ExtractedSource:
        """Extract useful text, retaining the search snippet on fetch failure."""
        if result.is_demo:
            return ExtractedSource(
                url=result.url,
                title=result.title,
                content="Demo placeholder only. This page was not fetched or used as evidence.",
                relevance_score=result.score,
                is_demo=True,
            )
        parsed = urlparse(result.url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return ExtractedSource(
                result.url, result.title, result.snippet, result.score
            )
        try:
            timeout = httpx.Timeout(get_settings().request_timeout_seconds)
            headers = {"User-Agent": "AIResearchAgent/1.0 (+research; contact: local operator)"}
            async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
                html = await self._fetch(client, result.url)
            soup = BeautifulSoup(html, "html.parser")
            for element in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
                element.decompose()
            text = soup.get_text(" ", strip=True)
            text = re.sub(r"\s+", " ", text)
            content = text[: get_settings().max_source_content_chars] or result.snippet
            title = soup.title.get_text(strip=True) if soup.title else result.title
            return ExtractedSource(result.url, title[:500], content, result.score)
        except (httpx.HTTPError, ValueError):
            logger.info("Unable to extract page; retaining search snippet", extra={"url": result.url})
            return ExtractedSource(result.url, result.title, result.snippet, result.score)
