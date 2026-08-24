"""End-to-end retrieval -> generation -> citation verification (Session 11).

Reuses the Session 10 hybrid + reranked retrieval pipeline unchanged, and
composes it with the Session 11 structured generator and citation check.
This is the unit the RAGAS evaluation script drives once per golden query.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.embedding_pipeline.embedder import embed_one
from app.embedding_pipeline.retrieval.pipeline import retrieve
from app.embedding_pipeline.schemas import SearchResult
from app.generation.citations import verify_citations
from app.generation.generator import generate_estimate
from app.generation.schemas import CitationReport, Estimate


@dataclass
class GenerationResult:
    request_id: str
    estimate: Estimate
    retrieved: list[SearchResult]
    citation_report: CitationReport


async def run_generation_pipeline(
    session: AsyncSession,
    transcript: str,
    *,
    top_k: int = 8,
) -> GenerationResult:
    """Retrieve historical budget chunks and generate a cited estimate from them."""
    request_id = str(uuid.uuid4())
    query_vector = embed_one(transcript)
    retrieved, _latency_ms = await retrieve(
        session,
        query_text=transcript,
        query_vector=query_vector,
        search_mode="hybrid",
        rerank=True,
        top_k=top_k,
        rerank_top_n=top_k,
    )
    estimate = generate_estimate(transcript, retrieved, request_id=request_id)
    retrieved_chunk_ids = {str(chunk.chunk_id) for chunk in retrieved}
    citation_report = verify_citations(estimate, retrieved_chunk_ids, request_id=request_id)
    return GenerationResult(
        request_id=request_id,
        estimate=estimate,
        retrieved=retrieved,
        citation_report=citation_report,
    )
