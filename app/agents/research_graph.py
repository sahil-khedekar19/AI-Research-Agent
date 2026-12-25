"""Multi-step research workflow graph."""

import asyncio
import json
import logging
import re
from typing import Any, TypedDict
from urllib.parse import urlparse

from langgraph.graph import END, START, StateGraph
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.extract import ContentExtractor, ExtractedSource
from app.services.search import WebSearchService

logger = logging.getLogger(__name__)


class ResearchState(TypedDict, total=False):
    """Data passed between graph nodes."""

    query: str
    depth: str
    queries: list[str]
    plan: list[str]
    sources: list[ExtractedSource]
    analysis: dict[str, Any]
    report: str
    usage: dict[str, int]
    metadata: dict[str, Any]


class AnalysisPayload(BaseModel):
    """Validated LLM analysis shape."""

    executive_summary: str = Field(min_length=1)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    conclusion: str = ""


def _fallback_queries(question: str) -> list[str]:
    text = re.sub(r"\s+", " ", question).strip().rstrip("?")
    lower = text.lower()
    if lower.startswith(("compare ", "comparison of ")):
        return [text, f"{text} advantages limitations evidence"]
    if lower.startswith(("latest ", "what are the latest", "recent ")):
        return [text, f"{text} recent research official"]
    return [text, f"{text} evidence analysis"]


def _source_context(sources: list[ExtractedSource]) -> str:
    limit = get_settings().max_report_source_chars
    chunks: list[str] = []
    used = 0
    for index, source in enumerate(sources, start=1):
        body = source.content[: min(5_000, limit - used)]
        chunk = (
            f"[S{index}] {source.title}\nURL: {source.url}\n"
            f"Demo placeholder: {source.is_demo}\nEvidence text: {body}\n"
        )
        if used + len(chunk) > limit:
            break
        chunks.append(chunk)
        used += len(chunk)
    return "\n".join(chunks)


def _make_report(
    query: str, sources: list[ExtractedSource], analysis: dict[str, Any], demo: bool
) -> str:
    if demo:
        links = "\n".join(
            f"- [S{index}: {source.title}]({source.url}) — demo placeholder, not fetched."
            for index, source in enumerate(sources, start=1)
        )
        return (
            f"# Research report: {query}\n\n"
            "> **Demo mode:** No live web search or evidence extraction was performed. "
            "The links below are examples only; this report does not verify claims.\n\n"
            "## Executive summary\n\n"
            "This run validates the research workflow and report delivery. Configure "
            "`TAVILY_API_KEY` to retrieve live sources and `OPENAI_API_KEY` for "
            "AI-generated synthesis.\n\n"
            "## Findings\n\n"
            "No factual findings are asserted in demo mode.\n\n"
            "## Sources (examples only)\n\n"
            f"{links}\n\n"
            "## Limitations\n\n"
            "- Search and page extraction were skipped because live search is not configured.\n"
            "- Example links have not been fetched and must not be treated as citations.\n\n"
            "## Conclusion\n\n"
            "Configure the optional API keys and submit this question again for evidence-based research."
        )
    lines = [
        f"# Research report: {query}",
        "",
        "## Executive summary",
        "",
        str(analysis.get("executive_summary", "No summary was generated.")),
        "",
        "## Detailed findings",
        "",
    ]
    findings = analysis.get("findings", [])
    for index, finding in enumerate(findings, start=1):
        if not isinstance(finding, dict):
            continue
        claim = str(finding.get("claim", "")).strip()
        ids = finding.get("source_ids", [])
        if not claim:
            continue
        citations = " ".join(
            f"[S{source_id}]"
            for source_id in ids
            if isinstance(source_id, int) and 1 <= source_id <= len(sources)
        )
        if not citations:
            continue
        lines.extend([f"{index}. {claim} {citations}", ""])
    if not any(line.startswith("1.") for line in lines):
        lines.extend(["No sufficiently supported findings could be generated.", ""])
    lines.extend(["## Limitations", ""])
    limitations = analysis.get("limitations", [])
    if isinstance(limitations, list) and limitations:
        lines.extend(f"- {item}" for item in limitations if isinstance(item, str))
    else:
        lines.append("- Web content and search coverage may be incomplete.")
    lines.extend(["", "## Conclusion", "", str(analysis.get("conclusion", "See findings above.")), ""])
    lines.extend(["## Sources", ""])
    for index, source in enumerate(sources, start=1):
        host = urlparse(source.url).hostname or source.url
        lines.append(f"- [S{index}: {source.title}]({source.url}) ({host})")
    return "\n".join(lines)


class ResearchGraph:
    """Compile and run the research workflow as a LangGraph state machine."""

    def __init__(self) -> None:
        builder = StateGraph(ResearchState)
        builder.add_node("query_analyzer", self.query_analyzer)
        builder.add_node("research_planner", self.research_planner)
        builder.add_node("web_search", self.web_search)
        builder.add_node("content_extraction", self.content_extraction)
        builder.add_node("research_analyst", self.research_analyst)
        builder.add_node("fact_verification", self.fact_verification)
        builder.add_node("report_generator", self.report_generator)
        builder.add_edge(START, "query_analyzer")
        builder.add_edge("query_analyzer", "research_planner")
        builder.add_edge("research_planner", "web_search")
        builder.add_edge("web_search", "content_extraction")
        builder.add_edge("content_extraction", "research_analyst")
        builder.add_edge("research_analyst", "fact_verification")
        builder.add_edge("fact_verification", "report_generator")
        builder.add_edge("report_generator", END)
        self.graph = builder.compile()
        self.search_service = WebSearchService()
        self.extractor = ContentExtractor()

    async def _completion(self, system: str, prompt: str) -> tuple[dict[str, Any], dict[str, int]]:
        settings = get_settings()
        client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=settings.request_timeout_seconds)
        response = await client.chat.completions.create(
            model=settings.openai_model,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=2_000,
        )
        content = response.choices[0].message.content or "{}"
        usage = {
            "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
            "completion_tokens": response.usage.completion_tokens if response.usage else 0,
        }
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("LLM returned a non-object JSON response")
        return parsed, usage

    async def query_analyzer(self, state: ResearchState) -> dict[str, Any]:
        settings = get_settings()
        queries = _fallback_queries(state["query"])
        if settings.openai_api_key and not settings.demo_mode:
            try:
                result, usage = await self._completion(
                    "Return JSON with keys search_queries (array of concise strings) and topic. "
                    "Create focused queries that investigate distinct aspects of the user's question.",
                    state["query"],
                )
                proposed = result.get("search_queries")
                if isinstance(proposed, list):
                    clean = [str(item).strip() for item in proposed if str(item).strip()]
                    if clean:
                        queries = clean[: settings.max_search_queries]
                return {"queries": queries, "usage": usage}
            except (ValueError, json.JSONDecodeError):
                logger.exception("LLM query analysis failed; using local decomposition")
        return {"queries": queries[: settings.max_search_queries], "usage": {}}

    async def research_planner(self, state: ResearchState) -> dict[str, Any]:
        queries = state.get("queries", [])
        plan = [
            f"Investigate: {query}" for query in queries
        ] + [
            "Collect and deduplicate relevant web sources.",
            "Compare evidence, flag unsupported claims, and cite only retrieved sources.",
        ]
        return {"plan": plan}

    async def web_search(self, state: ResearchState) -> dict[str, Any]:
        results = await self.search_service.search(state.get("queries", []), state["depth"])
        return {"metadata": {"search_result_count": len(results)}, "_search_results": results}

    async def content_extraction(self, state: ResearchState) -> dict[str, Any]:
        results = state.get("_search_results", [])
        extracted = await asyncio.gather(*(self.extractor.extract(item) for item in results))
        return {"sources": extracted}

    async def research_analyst(self, state: ResearchState) -> dict[str, Any]:
        sources = state.get("sources", [])
        settings = get_settings()
        demo = bool(sources) and all(source.is_demo for source in sources)
        if demo or not settings.openai_api_key or settings.demo_mode:
            return {
                "analysis": {
                    "executive_summary": "No evidence-based synthesis is available in this run.",
                    "findings": [],
                    "limitations": ["AI synthesis is unavailable or the run used demo sources."],
                    "conclusion": "No factual conclusion is supported by this run.",
                }
            }
        try:
            result, usage = await self._completion(
                "Analyze only the evidence provided. Return JSON with executive_summary, findings "
                "(array of objects with claim and source_ids as 1-based integers), limitations "
                "(array of strings), and conclusion. Cite IDs only when the source text directly "
                "supports the claim. If evidence conflicts, state that in a finding and cite both. "
                "Do not invent facts or citations.",
                f"Research question: {state['query']}\nSources:\n{_source_context(sources)}",
            )
            validated = AnalysisPayload.model_validate(result).model_dump()
            prior_usage = state.get("usage", {})
            return {
                "analysis": validated,
                "usage": {
                    "prompt_tokens": prior_usage.get("prompt_tokens", 0) + usage["prompt_tokens"],
                    "completion_tokens": prior_usage.get("completion_tokens", 0) + usage["completion_tokens"],
                },
            }
        except (ValueError, json.JSONDecodeError):
            logger.exception("LLM analysis failed; generating source-limited report")
            return {
                "analysis": {
                    "executive_summary": "AI synthesis failed. Consult the retrieved source links directly.",
                    "findings": [],
                    "limitations": ["The LLM response could not be validated."],
                    "conclusion": "No synthesized claims are presented.",
                }
            }

    async def fact_verification(self, state: ResearchState) -> dict[str, Any]:
        source_count = len(state.get("sources", []))
        analysis = state.get("analysis", {})
        verified: list[dict[str, Any]] = []
        for finding in analysis.get("findings", []):
            if not isinstance(finding, dict):
                continue
            ids = finding.get("source_ids", [])
            if not isinstance(ids, list):
                continue
            valid_ids = sorted(
                {item for item in ids if isinstance(item, int) and 1 <= item <= source_count}
            )
            if valid_ids and isinstance(finding.get("claim"), str):
                verified.append({"claim": finding["claim"], "source_ids": valid_ids})
        analysis["findings"] = verified
        if not verified:
            limitations = analysis.setdefault("limitations", [])
            limitations.append("No findings with valid retrieved-source citations passed verification.")
        return {"analysis": analysis}

    async def report_generator(self, state: ResearchState) -> dict[str, Any]:
        sources = state.get("sources", [])
        demo = bool(sources) and all(source.is_demo for source in sources)
        return {
            "report": _make_report(
                state["query"], sources, state.get("analysis", {}), demo
            )
        }

    async def run(self, query: str, depth: str) -> ResearchState:
        """Execute all graph nodes and return the final state."""
        return await self.graph.ainvoke({"query": query, "depth": depth})
