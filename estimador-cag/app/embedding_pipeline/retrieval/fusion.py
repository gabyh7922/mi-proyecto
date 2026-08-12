"""Reciprocal Rank Fusion (Sesión 10).

La búsqueda vectorial (distancia coseno) y la léxica (`ts_rank_cd`) viven en
escalas incomparables: sumar sus puntuaciones brutas es sumar magnitudes
distintas. RRF ignora las puntuaciones y fusiona solo por posición — cada
documento suma 1/(k + posición) por cada ranking en el que aparece — así que
premia el consenso entre ramas sin necesitar calibrar nada.
"""

from collections import defaultdict

DEFAULT_RRF_K = 60


def reciprocal_rank_fusion(
    rankings: list[list[int]], k: int = DEFAULT_RRF_K
) -> list[int]:
    """Fusiona varios rankings de ids en un único ranking ordenado por consenso."""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] += 1.0 / (k + rank)
    return [
        item_id
        for item_id, _score in sorted(scores.items(), key=lambda item: item[1], reverse=True)
    ]
