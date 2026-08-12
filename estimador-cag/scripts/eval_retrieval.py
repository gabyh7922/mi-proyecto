"""Mide precisión@5 y latencia de las 4 configuraciones de recuperación (Sesión 10).

    A  Vectorial / sin reranking   (baseline de la Sesión 08)
    B  Híbrida   / sin reranking
    C  Vectorial / con reranking
    D  Híbrida   / con reranking

Contra el golden set (`evals/golden_retrieval.json`, 5 queries anotadas a mano
sobre los 15 presupuestos sintéticos). Un chunk cuenta como relevante si el
`budget_id` de su presupuesto padre está en `relevant_budget_ids` de la query.

Método:
- Las queries se embeben una sola vez al principio; ese coste (llamada a
  OpenAI) es compartido por las cuatro configuraciones y se excluye de la
  medición de latencia — lo que se mide es lo que cada técnica añade.
- Por (query, config): una corrida de calentamiento descartada + 3 corridas
  medidas; se reporta la mediana.
- El reranker se calienta una vez antes de medir para que su carga (única,
  costosa) no contamine la primera corrida cronometrada.

Uso (con el stack levantado, corpus ingestado, .env con OPENAI_API_KEY):

    uv run python scripts/eval_retrieval.py
"""

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import AsyncSessionLocal  # noqa: E402
from app.embedding_pipeline.embedder import embed_one  # noqa: E402
from app.embedding_pipeline.retrieval.pipeline import get_default_reranker, retrieve  # noqa: E402

GOLDEN_PATH = Path(__file__).parent.parent / "evals" / "golden_retrieval.json"
MEASURED_RUNS = 3

CONFIGS = [
    ("A", "Vectorial", "No", "vector", False),
    ("B", "Híbrida", "No", "hybrid", False),
    ("C", "Vectorial", "Sí", "vector", True),
    ("D", "Híbrida", "Sí", "hybrid", True),
]


def precision_at_k(results, relevant_budget_ids: set[str], k: int) -> float:
    top = results[:k]
    hits = sum(1 for r in top if r.metadata.get("budget_id") in relevant_budget_ids)
    return hits / k


async def run_once(query_text: str, query_vector: list[float], search_mode: str, rerank: bool, k: int):
    async with AsyncSessionLocal() as session:
        results, _ms = await retrieve(
            session,
            query_text=query_text,
            query_vector=query_vector,
            search_mode=search_mode,
            rerank=rerank,
            top_k=k,
            recall_k=50,
            rerank_top_n=k,
        )
        return results


async def main() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    queries = golden["queries"]
    k = golden["k"]

    print(f"Embebiendo {len(queries)} queries del golden set (fuera de la medición de latencia)...")
    embeddings = {q["id"]: embed_one(q["query"]) for q in queries}

    print("Calentando el cross-encoder (primera carga descarga/instancia el modelo)...")
    get_default_reranker().load()

    results_by_config: dict[str, dict] = {
        cfg[0]: {"precisions": [], "latencies_ms": [], "per_query": {}} for cfg in CONFIGS
    }

    for cfg_id, _search_label, _rerank_label, search_mode, rerank in CONFIGS:
        for q in queries:
            relevant = set(q["relevant_budget_ids"])
            vec = embeddings[q["id"]]

            # Calentamiento descartado.
            await run_once(q["query"], vec, search_mode, rerank, k)

            samples_ms = []
            last_results = None
            for _ in range(MEASURED_RUNS):
                start = time.perf_counter()
                last_results = await run_once(q["query"], vec, search_mode, rerank, k)
                samples_ms.append((time.perf_counter() - start) * 1000)

            precision = precision_at_k(last_results, relevant, k)
            results_by_config[cfg_id]["precisions"].append(precision)
            results_by_config[cfg_id]["latencies_ms"].append(statistics.median(samples_ms))
            results_by_config[cfg_id]["per_query"][q["id"]] = precision

    print_report(results_by_config, queries, k)


def print_report(results_by_config: dict, queries: list, k: int) -> None:
    print(f"\n## Medición de recuperación — precisión@{k} y latencia mediana\n")
    print("| Config | Búsqueda | Reranking | Precisión@5 | Latencia mediana (ms) |")
    print("| --- | --- | --- | --- | --- |")
    for cfg_id, search_label, rerank_label, _m, _r in CONFIGS:
        bucket = results_by_config[cfg_id]
        mean_precision = statistics.fmean(bucket["precisions"])
        mean_latency = statistics.fmean(bucket["latencies_ms"])
        print(f"| {cfg_id} | {search_label} | {rerank_label} | {mean_precision:.2f} | {mean_latency:.0f} |")

    print(f"\n### Precisión@{k} por query\n")
    header = "| Query | " + " | ".join(cfg[0] for cfg in CONFIGS) + " |"
    print(header)
    print("| --- | " + " | ".join("---" for _ in CONFIGS) + " |")
    for q in queries:
        row = [q["id"]] + [
            f"{results_by_config[cfg[0]]['per_query'][q['id']]:.2f}" for cfg in CONFIGS
        ]
        print("| " + " | ".join(row) + " |")


if __name__ == "__main__":
    asyncio.run(main())
