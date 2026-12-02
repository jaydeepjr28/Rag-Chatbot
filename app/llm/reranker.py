"""Gemini-based relevance reranker for retrieved RAG document chunks."""

import asyncio
from html import escape
import logging
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.schemas import SearchResultSchema

logger = logging.getLogger(__name__)

DEFAULT_RERANK_TIMEOUT_SECONDS = 15.0


class RankedChunkScore(BaseModel):
    """Relevance score assigned by the reranker to a single candidate chunk."""

    index: int = Field(description="0-based index of the candidate passage")
    score: float = Field(
        description="Relevance score from 0.0 (irrelevant) to 1.0 (directly answers query)"
    )


class RerankResponse(BaseModel):
    """Structured reranking output containing relevance scores per candidate."""

    results: list[RankedChunkScore]


def build_rerank_messages(
    query: str,
    candidates: list[SearchResultSchema],
) -> list[BaseMessage]:
    """Build system and user messages instructing Gemini to score candidate passages."""
    system_prompt = (
        "You are a search relevance reranker. Given a user query and numbered "
        "candidate passages, score every passage on how directly and accurately "
        "it helps answer the query, from 0.0 (completely irrelevant) to 1.0 "
        "(directly answers or contains key facts for the query). "
        "Return every candidate index once."
    )

    candidate_blocks = "\n\n".join(
        (
            f'<candidate index="{idx}" source="{escape(item.chunk.source, quote=True)}">\n'
            f"{item.chunk.text}\n"
            "</candidate>"
        )
        for idx, item in enumerate(candidates)
    )
    user_prompt = f"<query>{query}</query>\n\n<candidates>\n{candidate_blocks}\n</candidates>"

    return [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]


def apply_rerank_scores(
    candidates: list[SearchResultSchema],
    response: RerankResponse,
    top_n: int,
) -> list[SearchResultSchema]:
    """Reorder candidates by clamped rerank score, preserving unscored items as fallback."""
    if top_n <= 0 or not candidates:
        return []

    scored_by_index: dict[int, float] = {}
    for entry in response.results:
        if 0 <= entry.index < len(candidates) and entry.index not in scored_by_index:
            clamped = max(0.0, min(1.0, float(entry.score)))
            scored_by_index[entry.index] = clamped

    scored_items: list[tuple[float, float, int, SearchResultSchema]] = []
    unscored_items: list[SearchResultSchema] = []

    for idx, candidate in enumerate(candidates):
        if idx in scored_by_index:
            rerank_score = scored_by_index[idx]
            updated = candidate.model_copy(update={"score": rerank_score})
            scored_items.append((rerank_score, candidate.score, -idx, updated))
        else:
            unscored_items.append(candidate)

    scored_items.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    ordered = [item[3] for item in scored_items] + unscored_items
    return ordered[:top_n]


async def rerank_candidates(
    chat_model: Any,
    query: str,
    candidates: list[SearchResultSchema],
    top_n: int = 4,
    timeout: float = DEFAULT_RERANK_TIMEOUT_SECONDS,
) -> list[SearchResultSchema]:
    """Rerank retrieved vector candidates using Gemini structured output with fallback."""
    if top_n <= 0 or not candidates:
        return []
    if len(candidates) <= 1 or chat_model is None:
        return candidates[:top_n]

    messages = build_rerank_messages(query, candidates)
    try:
        structured = chat_model.with_structured_output(
            RerankResponse,
            method="json_schema",
        )
        raw = await asyncio.wait_for(structured.ainvoke(messages), timeout=timeout)
        parsed = (
            raw
            if isinstance(raw, RerankResponse)
            else RerankResponse.model_validate(raw)
        )
        return apply_rerank_scores(candidates, parsed, top_n)
    except Exception as exc:
        logger.warning(
            "Reranking failed; falling back to vector search order: %s",
            exc,
        )
        return candidates[:top_n]
