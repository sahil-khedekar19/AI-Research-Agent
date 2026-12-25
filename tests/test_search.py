"""Search normalization and evidence-safe demo behavior."""

import pytest

from app.services.search import WebSearchService


@pytest.mark.asyncio
async def test_demo_search_returns_labeled_sources(monkeypatch):
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    get_settings.cache_clear()
    sources = await WebSearchService().search(["test topic"], "quick")
    assert len(sources) == 3
    assert all(source.is_demo for source in sources)
    get_settings.cache_clear()
