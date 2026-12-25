"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the API, agents, and database."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Research Agent"
    database_url: str = "sqlite:///./data/research.db"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    tavily_api_key: str | None = None
    demo_mode: bool = False
    request_timeout_seconds: float = 20.0
    max_search_queries: int = 5
    max_source_content_chars: int = 12_000
    max_report_source_chars: int = 30_000

    @property
    def use_demo_sources(self) -> bool:
        """Return whether live web search is unavailable or demo mode is forced."""
        return self.demo_mode or not self.tavily_api_key


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()
