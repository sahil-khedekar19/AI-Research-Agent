"""Research and health API routes."""

import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.session import get_db
from app.models import Research
from app.schemas.research import (
    HistoryResponse,
    ResearchAccepted,
    ResearchRequest,
    ResearchResponse,
)
from app.services.runner import execute_research, research_response_data
from app.utils.export import markdown_to_pdf

router = APIRouter(prefix="/api")


@router.post("/research", response_model=ResearchAccepted, status_code=202)
async def start_research(
    request: ResearchRequest, db: Session = Depends(get_db)
) -> ResearchAccepted:
    """Queue a research job for background execution."""
    research_id = str(uuid.uuid4())
    research = Research(
        id=research_id,
        query=request.query.strip(),
        depth=request.depth,
        status="queued",
    )
    db.add(research)
    db.commit()
    asyncio.create_task(execute_research(research_id))
    return ResearchAccepted(
        id=research_id, status="queued", status_url=f"/api/research/{research_id}"
    )


@router.get("/research/{research_id}", response_model=ResearchResponse)
def get_research(research_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    """Retrieve job status and any completed results."""
    research = db.scalar(
        select(Research)
        .options(selectinload(Research.sources), selectinload(Research.execution))
        .where(Research.id == research_id)
    )
    if research is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    return research_response_data(db, research)


@router.get("/history", response_model=list[HistoryResponse])
def get_history(
    limit: int = 20, db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    """List recent research jobs, newest first."""
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
    records = db.scalars(
        select(Research).options(selectinload(Research.sources))
        .order_by(Research.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": item.id,
            "query": item.query,
            "status": item.status,
            "depth": item.depth,
            "created_at": item.created_at,
            "source_count": len(item.sources),
        }
        for item in records
    ]


@router.get("/research/{research_id}/export")
def export_research(
    research_id: str, format: str = "markdown", db: Session = Depends(get_db)
) -> Response:
    """Export a completed report as Markdown or PDF."""
    research = db.get(Research, research_id)
    if research is None:
        raise HTTPException(status_code=404, detail="Research task not found")
    if research.status != "completed" or not research.report:
        raise HTTPException(status_code=409, detail="Research report is not ready")
    safe_id = research.id
    if format.lower() in {"markdown", "md"}:
        return PlainTextResponse(
            research.report,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="research-{safe_id}.md"'},
        )
    if format.lower() == "pdf":
        pdf = markdown_to_pdf(research.report)
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="research-{safe_id}.pdf"'},
        )
    raise HTTPException(status_code=422, detail="format must be 'markdown' or 'pdf'")


@router.get("/health")
def health() -> dict[str, str]:
    """Lightweight service health check."""
    return {"status": "ok"}
