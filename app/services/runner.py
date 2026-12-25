"""Research job execution and database persistence."""

import json
import logging
import time

from sqlalchemy.orm import Session, selectinload

from app.agents.research_graph import ResearchGraph
from app.database.session import SessionLocal
from app.models import Research, ResearchHistory, ResearchSource

logger = logging.getLogger(__name__)
graph = ResearchGraph()


async def execute_research(research_id: str) -> None:
    """Execute a queued job and persist its result or explicit failure."""
    started = time.monotonic()
    with SessionLocal() as db:
        research = db.get(Research, research_id)
        if research is None:
            logger.error("Research job disappeared before execution", extra={"research_id": research_id})
            return
        research.status = "running"
        db.commit()
        query, depth = research.query, research.depth
    try:
        result = await graph.run(query, depth)
        duration = time.monotonic() - started
        with SessionLocal() as db:
            research = db.scalar(
                selectinload(Research.sources).select_from(Research)
            ) if False else db.get(Research, research_id)
            if research is None:
                return
            research.status = "completed"
            research.report = result.get("report", "")
            research.plan = json.dumps(result.get("plan", []))
            research.error = None
            for source in result.get("sources", []):
                db.add(
                    ResearchSource(
                        research_id=research_id,
                        url=source.url,
                        title=source.title,
                        content=source.content,
                        relevance_score=source.relevance_score,
                        is_demo=source.is_demo,
                    )
                )
            usage = result.get("usage", {})
            db.add(
                ResearchHistory(
                    research_id=research_id,
                    metadata_json=json.dumps(result.get("metadata", {})),
                    prompt_tokens=usage.get("prompt_tokens"),
                    completion_tokens=usage.get("completion_tokens"),
                    duration_seconds=duration,
                )
            )
            db.commit()
    except Exception as exc:
        duration = time.monotonic() - started
        logger.exception("Research job failed", extra={"research_id": research_id})
        with SessionLocal() as db:
            research = db.get(Research, research_id)
            if research is not None:
                research.status = "failed"
                research.error = "Research could not be completed. Check application logs."
                db.add(
                    ResearchHistory(
                        research_id=research_id,
                        metadata_json=json.dumps({"failure_type": type(exc).__name__}),
                        duration_seconds=duration,
                    )
                )
                db.commit()


def research_response_data(db: Session, research: Research) -> dict[str, object]:
    """Convert ORM objects to the public API response shape."""
    db.refresh(research)
    sources = [
        {
            "id": item.id,
            "url": item.url,
            "title": item.title,
            "content": item.content,
            "relevance_score": item.relevance_score,
            "is_demo": item.is_demo,
        }
        for item in research.sources
    ]
    execution = research.execution
    history = None
    if execution:
        try:
            metadata = json.loads(execution.metadata_json)
        except json.JSONDecodeError:
            metadata = {}
        history = {
            "duration_seconds": execution.duration_seconds,
            "prompt_tokens": execution.prompt_tokens,
            "completion_tokens": execution.completion_tokens,
            "metadata": metadata,
        }
    try:
        plan = json.loads(research.plan) if research.plan else []
    except json.JSONDecodeError:
        plan = []
    return {
        "id": research.id,
        "query": research.query,
        "status": research.status,
        "depth": research.depth,
        "report": research.report,
        "plan": plan,
        "sources": sources,
        "execution": history,
        "error": research.error,
        "created_at": research.created_at,
    }
