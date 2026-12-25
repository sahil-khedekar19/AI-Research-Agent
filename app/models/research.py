"""Persistent research jobs, sources, and execution metadata."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Research(Base):
    """A submitted research query and its generated report."""

    __tablename__ = "research"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    query: Mapped[str] = mapped_column(String(2_000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    depth: Mapped[str] = mapped_column(String(20), default="standard")
    report: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    sources: Mapped[list["ResearchSource"]] = relationship(
        back_populates="research", cascade="all, delete-orphan"
    )
    execution: Mapped["ResearchHistory | None"] = relationship(
        back_populates="research", cascade="all, delete-orphan", uselist=False
    )


class ResearchSource(Base):
    """A source result associated with a research job."""

    __tablename__ = "research_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    research_id: Mapped[str] = mapped_column(
        ForeignKey("research.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(2_048), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="")
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    research: Mapped[Research] = relationship(back_populates="sources")


class ResearchHistory(Base):
    """Execution metadata, including duration and available token usage."""

    __tablename__ = "research_history"

    research_id: Mapped[str] = mapped_column(
        ForeignKey("research.id", ondelete="CASCADE"), primary_key=True
    )
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    research: Mapped[Research] = relationship(back_populates="execution")
