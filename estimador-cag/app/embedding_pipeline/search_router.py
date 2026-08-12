"""Endpoint de búsqueda semántica (Sesión 08 + Sesión 10).

`POST /search` embebe la query con el mismo modelo usado en la ingesta
(`text-embedding-3-small`) y recupera los `k` chunks más relevantes. Desde la
Sesión 10, `search_mode` y `rerank` en el payload activan/desactivan búsqueda
híbrida (vectorial + léxica fusionadas con RRF) y reranking con cross-encoder
sin tocar código — las cuatro configuraciones medidas en el ejercicio son
combinaciones de estos dos parámetros.
"""

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db_session
from app.embedding_pipeline.embedder import embed_one
from app.embedding_pipeline.retrieval.pipeline import retrieve
from app.embedding_pipeline.schemas import SearchRequest, SearchResponse

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest, session: AsyncSession = Depends(get_db_session)
) -> SearchResponse:
    start = time.perf_counter()
    settings = get_settings()

    try:
        query_vector = embed_one(request.query)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - error del proveedor de embeddings
        raise HTTPException(status_code=500, detail=f"Error al generar el embedding: {exc}")

    results, _retrieval_ms = await retrieve(
        session,
        query_text=request.query,
        query_vector=query_vector,
        search_mode=request.search_mode,
        rerank=request.rerank,
        top_k=request.k,
        recall_k=settings.retrieval_recall_k,
        rerank_top_n=request.k,
        rrf_k=settings.rrf_k,
    )

    search_time_ms = (time.perf_counter() - start) * 1000

    return SearchResponse(
        query=request.query,
        k=request.k,
        search_time_ms=round(search_time_ms, 2),
        results=results,
    )
