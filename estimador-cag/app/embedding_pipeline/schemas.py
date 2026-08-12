"""Modelos de datos del pipeline de chunking + embeddings + búsqueda semántica.

Los presupuestos históricos entran como `Budget`, se parten en `Chunk` (un
componente = un chunk) y se vectorizan a `EmbeddedChunk`. Desde la Sesión 08,
`POST /embeddings/ingest` persiste esos chunks en Postgres/pgvector en vez de
devolverlos en la respuesta (contrato `IngestRequest`/`IngestResponse` de más
abajo); `POST /search` resuelve búsquedas semánticas sobre lo ya persistido.
"""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ComplexityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ClientMetadata(BaseModel):
    name: str
    sector: str
    country: str


class BudgetComponent(BaseModel):
    component_id: str
    name: str
    description: str
    tech_stack: list[str]
    estimated_hours: int
    complexity: ComplexityLevel
    dependencies: list[str] = Field(default_factory=list)


class Budget(BaseModel):
    budget_id: str
    client_metadata: ClientMetadata
    project_summary: str
    main_technology: str
    year: int
    total_estimated_hours: int
    components: list[BudgetComponent]


class Chunk(BaseModel):
    chunk_id: str
    text: str
    metadata: dict
    token_count: int


class EmbeddedChunk(Chunk):
    embedding: list[float]


class IngestRequest(BaseModel):
    """Payload de `POST /embeddings/ingest` (Sesión 08: persiste, no devuelve vectores)."""

    source_path: str
    document_type: str
    content: Budget


class IngestResponse(BaseModel):
    document_id: int
    chunks_created: int
    embedding_dimension: int
    ingestion_time_ms: float


class SearchRequest(BaseModel):
    query: str
    k: int = Field(default=5, ge=1, le=50)
    # Sesión 10: modo de búsqueda y reranking, activables por request sin tocar código.
    search_mode: Literal["vector", "hybrid"] = "vector"
    rerank: bool = False


class SearchResult(BaseModel):
    chunk_id: int
    document_id: int
    chunk_type: str
    content: str
    distance: float
    metadata: dict


class SearchResponse(BaseModel):
    query: str
    k: int
    search_time_ms: float
    results: list[SearchResult]
