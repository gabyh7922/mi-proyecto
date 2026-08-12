"""Endpoint de búsqueda semántica (Sesión 08).

`POST /search` embebe la query con el mismo modelo usado en la ingesta
(`text-embedding-3-small`) y devuelve los `k` chunks más cercanos por
distancia coseno. Todavía no hay índice vectorial (deliberado, se añade en la
sesión en vivo): esto es un sequential scan completo sobre `chunks`.
"""

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.embedding_pipeline.embedder import embed_one
from app.embedding_pipeline.models import Chunk
from app.embedding_pipeline.schemas import SearchRequest, SearchResponse, SearchResult

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest, session: AsyncSession = Depends(get_db_session)
) -> SearchResponse:
    start = time.perf_counter()

    try:
        query_vector = embed_one(request.query)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - error del proveedor de embeddings
        raise HTTPException(status_code=500, detail=f"Error al generar el embedding: {exc}")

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
        .limit(request.k)
    )
    rows = (await session.execute(stmt)).all()

    search_time_ms = (time.perf_counter() - start) * 1000

    return SearchResponse(
        query=request.query,
        k=request.k,
        search_time_ms=round(search_time_ms, 2),
        results=[
            SearchResult(
                chunk_id=row.id,
                document_id=row.document_id,
                chunk_type=row.chunk_type,
                content=row.content,
                distance=row.distance,
                metadata=row.chunk_metadata,
            )
            for row in rows
        ],
    )
