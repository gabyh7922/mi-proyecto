"""Ejecuta 5 queries representativas contra /search y formatea los resultados.

Reemplaza al `compare.py` de la Sesión 07 (que medía similitud entre pares de
texto sueltos) por una prueba end-to-end de búsqueda semántica sobre el
corpus ya persistido en Postgres/pgvector.

Llama a la app FastAPI en proceso (ASGI, sin levantar un servidor HTTP aparte)
para poder ejecutarse tal cual con:

    docker compose run --rm ai_service python scripts/query_examples.py
"""

import asyncio
import sys
from pathlib import Path

import httpx
from httpx import ASGITransport

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402

QUERIES = [
    (
        "Componente directo conocido",
        "REST API development with JWT authentication for financial sector",
    ),
    (
        "Reformulación semántica",
        "secure backend service with token-based access control for banking applications",
    ),
    (
        "Dominio distinto",
        "mobile application for restaurant reservations",
    ),
    (
        "Consulta ambigua",
        "integration with external system",
    ),
    (
        "Consulta muy específica",
        "migration from monolith to microservices architecture using Kubernetes",
    ),
]


async def main() -> None:
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for label, query in QUERIES:
            response = await client.post("/api/v1/search", json={"query": query, "k": 5})
            response.raise_for_status()
            data = response.json()

            print(f"=== {label} ===")
            print(f"Query: {query}")
            print(f"search_time_ms: {data['search_time_ms']}")
            for result in data["results"]:
                snippet = result["content"][:120].replace("\n", " ")
                print(
                    f"  chunk_id={result['chunk_id']:<4} "
                    f"distance={result['distance']:.4f}  "
                    f"chunk_type={result['chunk_type']:<18} "
                    f"{snippet}..."
                )
            print()


if __name__ == "__main__":
    asyncio.run(main())
