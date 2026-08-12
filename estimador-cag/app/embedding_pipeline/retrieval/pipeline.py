"""Pipeline de recuperación recall-then-rerank (Sesión 10).

Compone las cuatro configuraciones que mide el ejercicio, detrás de dos
interruptores que resuelve quien llama:

* `search_mode="vector"` — solo k-NN denso (comportamiento de la Sesión 08).
* `search_mode="hybrid"` — rama vectorial + rama léxica (`content_tsv`),
  fusionadas con Reciprocal Rank Fusion.
* `rerank=False` — se queda con el top_k del orden de recall.
* `rerank=True`  — recupera ANCHO (`recall_k`, p.ej. 50) y deja que el
  cross-encoder reordene y se quede con los `rerank_top_n` mejores. El único
  trabajo de la recuperación amplia es no perder el documento relevante; el
  del reranker es hacerlo subir.
"""

from __future__ import annotations

import asyncio
import time
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.embedding_pipeline.models import Chunk
from app.embedding_pipeline.retrieval.fusion import DEFAULT_RRF_K, reciprocal_rank_fusion
from app.embedding_pipeline.retrieval.reranker import CrossEncoderReranker
from app.embedding_pipeline.schemas import SearchResult
from app.observability import log_event

# Distancia asignada a un candidato que solo aparece en la rama léxica (nunca
# entró al ranking vectorial, así que no tiene distancia coseno real). Es un
# valor de relleno para mostrar/depurar; ni la fusión ni el reranking lo usan
# para decidir el orden.
_NO_VECTOR_DISTANCE = 1.0


@lru_cache
def get_default_reranker() -> CrossEncoderReranker:
    """Singleton del reranker: el modelo se carga una sola vez por proceso."""
    return CrossEncoderReranker()


async def _search_vector(session: AsyncSession, query_vector: list[float], limit: int):
    stmt = (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.chunk_type,
            Chunk.content,
            Chunk.chunk_metadata,
            Chunk.embedding.cosine_distance(query_vector).label("distance"),
        )
        .order_by(Chunk.embedding.cosine_distance(query_vector))
        .limit(limit)
    )
    return (await session.execute(stmt)).all()


async def _search_lexical(session: AsyncSession, query_text: str, limit: int):
    tsquery = func.websearch_to_tsquery("spanish", query_text)
    rank = func.ts_rank_cd(Chunk.content_tsv, tsquery)
    stmt = (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.chunk_type,
            Chunk.content,
            Chunk.chunk_metadata,
            rank.label("rank"),
        )
        .where(Chunk.content_tsv.op("@@")(tsquery))
        .order_by(rank.desc())
        .limit(limit)
    )
    return (await session.execute(stmt)).all()


def _row_to_result(row, *, distance: float) -> SearchResult:
    return SearchResult(
        chunk_id=row.id,
        document_id=row.document_id,
        chunk_type=row.chunk_type,
        content=row.content,
        distance=distance,
        metadata=row.chunk_metadata,
    )


async def retrieve(
    session: AsyncSession,
    *,
    query_text: str,
    query_vector: list[float],
    search_mode: str = "vector",
    rerank: bool = False,
    top_k: int = 5,
    recall_k: int = 50,
    rerank_top_n: int = 5,
    rrf_k: int = DEFAULT_RRF_K,
    reranker: CrossEncoderReranker | None = None,
) -> tuple[list[SearchResult], float]:
    """Recupera chunks combinando (opcionalmente) rama léxica y reranking.

    Devuelve `(resultados, latencia_ms)`. La latencia mide solo esta función
    (búsqueda + fusión + reranking), no el embedding de la query — ese coste
    es compartido por las cuatro configuraciones y no es lo que se compara.
    """
    started = time.perf_counter()

    # Recuperamos ancho siempre que una etapa posterior vaya a reordenar
    # (fusión o reranking); solo en vector puro sin rerank el orden es final.
    wide = rerank or search_mode == "hybrid"
    vector_limit = recall_k if wide else top_k

    vector_rows = await _search_vector(session, query_vector, vector_limit)
    lexical_rows = []
    if search_mode == "hybrid":
        lexical_rows = await _search_lexical(session, query_text, recall_k)

    # Pool de candidatos único (id -> resultado); si un chunk aparece en ambas
    # ramas, se queda con la distancia coseno real, no con el sentinel.
    candidates: dict[int, SearchResult] = {}
    for row in vector_rows:
        candidates[row.id] = _row_to_result(row, distance=float(row.distance))
    for row in lexical_rows:
        candidates.setdefault(row.id, _row_to_result(row, distance=_NO_VECTOR_DISTANCE))

    if search_mode == "hybrid":
        fused_ids = reciprocal_rank_fusion(
            [[r.id for r in vector_rows], [r.id for r in lexical_rows]], k=rrf_k
        )
        ordered = [candidates[cid] for cid in fused_ids]
    else:
        ordered = [candidates[r.id] for r in vector_rows]

    if rerank and ordered:
        active_reranker = reranker or get_default_reranker()
        pool = ordered[:recall_k]
        final = await asyncio.to_thread(active_reranker.rerank, query_text, pool, rerank_top_n)
    else:
        final = ordered[:top_k]

    elapsed_ms = (time.perf_counter() - started) * 1000
    log_event(
        "retrieval_completed",
        search_mode=search_mode,
        rerank=rerank,
        vector_hits=len(vector_rows),
        lexical_hits=len(lexical_rows),
        results=len(final),
        latency_ms=round(elapsed_ms, 1),
    )
    return final, elapsed_ms
