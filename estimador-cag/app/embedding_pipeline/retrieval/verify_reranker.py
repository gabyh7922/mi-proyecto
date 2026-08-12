"""Verificación: confirma que el modelo de reranking descarga y carga bien.

Uso:
    uv run python -m app.embedding_pipeline.retrieval.verify_reranker
"""

from app.embedding_pipeline.retrieval.reranker import CrossEncoderReranker


def main() -> None:
    reranker = CrossEncoderReranker()
    reranker.load()
    scores = reranker._ensure_loaded().predict(
        [("plataforma de e-commerce", "tienda online con carrito de compra")]
    )
    print(f"Modelo: {reranker.model_name}")
    print(f"Score de sanity check: {scores[0]:.4f}")
    print("OK — el reranker carga y puntúa correctamente.")


if __name__ == "__main__":
    main()
