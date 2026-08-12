"""Embedder de OpenAI (Sesión 07).

Genera embeddings con `text-embedding-3-small` (1536 dimensiones por
defecto). `embed_many` llama a la API en batches de 100 chunks — nunca chunk a
chunk — y reintenta ante `RateLimitError` con espera exponencial simple
(1s, 2s, 4s).

El proyecto no usa `structlog` (ver `app/observability.py`); reutilizamos
`log_event`, que ya cumple el mismo propósito (una línea JSON por evento) sin
sumar una dependencia nueva solo para este módulo.
"""

from __future__ import annotations

import time

from app.config import get_settings
from app.embedding_pipeline.schemas import Chunk, EmbeddedChunk
from app.observability import log_event

# Precio en USD por 1.000.000 de tokens de entrada. Cambia con el tiempo;
# tratado como constante de módulo explícitamente etiquetada.
PRICE_PER_MILLION_TOKENS_USD = 0.02

_BATCH_SIZE = 100
_MAX_RETRIES = 3
_RETRY_WAITS_SECONDS = [1, 2, 4]


def embed_one(text: str) -> list[float]:
    """Embebe un único texto y devuelve el vector."""
    return _embed_batch([text])[0]


def embed_many(chunks: list[Chunk]) -> list[EmbeddedChunk]:
    """Embebe una lista de chunks en batches y devuelve los chunks vectorizados."""
    embedded: list[EmbeddedChunk] = []
    for start in range(0, len(chunks), _BATCH_SIZE):
        batch = chunks[start : start + _BATCH_SIZE]
        batch_start = time.perf_counter()
        vectors = _embed_batch([c.text for c in batch])
        latency_ms = (time.perf_counter() - batch_start) * 1000
        total_tokens = sum(c.token_count for c in batch)

        log_event(
            "embedding_batch_processed",
            batch_size=len(batch),
            total_tokens=total_tokens,
            latency_ms=round(latency_ms, 2),
        )

        for chunk, vector in zip(batch, vectors):
            embedded.append(EmbeddedChunk(**chunk.model_dump(), embedding=vector))

    return embedded


def estimated_cost_usd(total_tokens: int) -> float:
    return total_tokens / 1_000_000 * PRICE_PER_MILLION_TOKENS_USD


def _embed_batch(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("Falta OPENAI_API_KEY en el entorno (.env).")

    from openai import OpenAI, RateLimitError

    client = OpenAI(api_key=settings.openai_api_key)

    for attempt in range(_MAX_RETRIES + 1):
        try:
            response = client.embeddings.create(
                model="text-embedding-3-small",
                input=texts,
            )
            return [item.embedding for item in response.data]
        except RateLimitError:
            if attempt == _MAX_RETRIES:
                raise
            time.sleep(_RETRY_WAITS_SECONDS[attempt])

    raise RuntimeError("unreachable")  # pragma: no cover


class OpenAIEmbedder:
    """Interfaz de clase sobre las funciones del módulo (estilo pedido por el enunciado)."""

    def embed_one(self, text: str) -> list[float]:
        return embed_one(text)

    def embed_many(self, chunks: list[Chunk]) -> list[EmbeddedChunk]:
        return embed_many(chunks)
