"""CLI de similitud coseno entre dos textos (Sesión 07).

Uso:
    uv run python scripts/compare.py --text-a "..." --text-b "..."

Reutiliza `OpenAIEmbedder.embed_one` para embeber cada texto y calcula la
similitud coseno a mano (biblioteca estándar, sin numpy).
"""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.embedding_pipeline.embedder import embed_one  # noqa: E402


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    return dot / (norm_a * norm_b)


def main() -> None:
    parser = argparse.ArgumentParser(description="Similitud coseno entre dos textos embebidos.")
    parser.add_argument("--text-a", required=True)
    parser.add_argument("--text-b", required=True)
    args = parser.parse_args()

    vec_a = embed_one(args.text_a)
    vec_b = embed_one(args.text_b)
    similarity = cosine_similarity(vec_a, vec_b)

    print(f"Text A: {args.text_a}")
    print(f"Text B: {args.text_b}")
    print(f"Cosine similarity: {similarity:.4f}")


if __name__ == "__main__":
    main()
