"""Endpoint de ingesta con persistencia en pgvector (Sesión 08).

`POST /embeddings/ingest` ya no devuelve los vectores: los persiste. En una
sola sesión async — verifica que `source_path` no exista, crea el `Document`,
corre el chunker + embedder en batch, crea los `Chunk` y hace un único
commit. Si el embedder falla a mitad de camino, no queda un `Document`
huérfano sin chunks (rollback implícito de la sesión).
"""

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.embedding_pipeline.chunker import JSONStructuralChunker
from app.embedding_pipeline.embedder import embed_many
from app.embedding_pipeline.models import Document, Chunk as ChunkModel
from app.embedding_pipeline.schemas import IngestRequest, IngestResponse

router = APIRouter(tags=["embeddings"])

_chunker = JSONStructuralChunker()

CHUNK_TYPE_BUDGET_COMPONENT = "budget_component"


@router.post("/embeddings/ingest", response_model=IngestResponse)
async def ingest(
    request: IngestRequest, session: AsyncSession = Depends(get_db_session)
) -> IngestResponse:
    start = time.perf_counter()

    existing_id = await session.scalar(
        select(Document.id).where(Document.source_path == request.source_path)
    )
    if existing_id is not None:
        raise HTTPException(
            status_code=409,
            detail={"detail": "Document already ingested", "document_id": existing_id},
        )

    try:
        chunks = _chunker.chunk([request.content])
        embedded_chunks = embed_many(chunks)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - error del proveedor de embeddings
        raise HTTPException(status_code=500, detail=f"Error al generar los embeddings: {exc}")

    document = Document(
        source_path=request.source_path,
        document_type=request.document_type,
        doc_metadata={},
    )
    chunk_models = [
        ChunkModel(
            chunk_type=CHUNK_TYPE_BUDGET_COMPONENT,
            content=chunk.text,
            embedding=chunk.embedding,
            chunk_metadata=chunk.metadata,
        )
        for chunk in embedded_chunks
    ]
    document.chunks = chunk_models

    session.add(document)
    await session.commit()

    embedding_dimension = len(embedded_chunks[0].embedding) if embedded_chunks else 0
    ingestion_time_ms = (time.perf_counter() - start) * 1000

    return IngestResponse(
        document_id=document.id,
        chunks_created=len(chunk_models),
        embedding_dimension=embedding_dimension,
        ingestion_time_ms=round(ingestion_time_ms, 2),
    )
