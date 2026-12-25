"""API schemas for research requests and results."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


ResearchDepth = Literal["quick", "standard", "deep"]


class ResearchRequest(BaseModel):
    """A new research request."""

    query: str = Field(min_length=5, max_length=2_000)
    depth: ResearchDepth = "standard"


class SourceResponse(BaseModel):
    """A source and its extraction metadata."""

    id: int
    url: HttpUrl
    title: str
    content: str
    relevance_score: float | None = None
    is_demo: bool = False

    model_config = ConfigDict(from_attributes=True)


class ExecutionResponse(BaseModel):
    """Research execution metadata."""

    duration_seconds: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


class ResearchResponse(BaseModel):
    """Current research job status and available results."""

    id: str
    query: str
    status: Literal["queued", "running", "completed", "failed"]
    depth: ResearchDepth
    report: str | None = None
    plan: list[str] = Field(default_factory=list)
    sources: list[SourceResponse] = Field(default_factory=list)
    execution: ExecutionResponse | None = None
    error: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResearchAccepted(BaseModel):
    """Acknowledgement for a newly queued research job."""

    id: str
    status: Literal["queued"]
    status_url: str


class HistoryResponse(BaseModel):
    """A compact history entry."""

    id: str
    query: str
    status: str
    depth: str
    created_at: datetime
    source_count: int
