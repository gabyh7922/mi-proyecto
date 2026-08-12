"""Endpoint de ingesta del pipeline de embeddings (Sesión 07).

`POST /embeddings/ingest`: recibe presupuestos, los parte en chunks y devuelve
los chunks vectorizados en la respuesta. No persiste nada todavía (eso llega
en la Sesión 08).
"""

from fastapi import APIRouter, HTTPException

from app.embedding_pipeline.chunker import JSONStructuralChunker
from app.embedding_pipeline.embedder import embed_many, estimated_cost_usd
from app.embedding_pipeline.schemas import IngestRequest, IngestResponse, IngestStats

router = APIRouter(tags=["embeddings"])

_chunker = JSONStructuralChunker()


@router.post("/embeddings/ingest", response_model=IngestResponse)
def ingest(request: IngestRequest) -> IngestResponse:
    try:
        chunks = _chunker.chunk(request.budgets)
        embedded_chunks = embed_many(chunks)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 - error del proveedor de embeddings
        raise HTTPException(status_code=500, detail=f"Error al generar los embeddings: {exc}")

    total_tokens = sum(c.token_count for c in chunks)
    stats = IngestStats(
        total_budgets=len(request.budgets),
        total_chunks=len(chunks),
        total_tokens=total_tokens,
        estimated_cost_usd=round(estimated_cost_usd(total_tokens), 6),
    )
    return IngestResponse(chunks=embedded_chunks, stats=stats)
