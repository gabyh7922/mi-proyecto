"""Cross-encoder reranker: recall-then-rerank (Sesión 10).

El bi-encoder (los embeddings ya usados para la búsqueda vectorial) codifica
consulta y documento por separado y compara vectores precalculados: rápido,
pero mediocre ordenando, porque nunca lee los dos textos juntos. Un
cross-encoder concatena consulta+documento y los procesa con atención
cruzada, así que puntúa relevancia real del par — mucho más preciso, pero no
hay nada que precalcular: cada consulta nueva exige una inferencia por par.

Por eso solo rerankeamos un conjunto amplio ya recuperado (recall-then-rerank),
nunca el corpus completo. Modelo multilingüe (`cross-encoder/mmarco-mMiniLMv2`)
para que funcione bien sobre presupuestos en español con términos técnicos en
inglés.
"""

from __future__ import annotations

import threading
import time

from app.observability import log_event

DEFAULT_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


class CrossEncoderReranker:
    """Cross-encoder cargado perezosamente (una vez, protegido por lock)."""

    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        """Fuerza la carga del modelo ahora (usado por el script de verificación)."""
        self._ensure_loaded()

    def _ensure_loaded(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:  # otro hilo ganó la carrera
                return self._model
            from sentence_transformers import CrossEncoder

            start = time.perf_counter()
            self._model = CrossEncoder(self.model_name)
            log_event(
                "reranker_loaded",
                model=self.model_name,
                load_ms=round((time.perf_counter() - start) * 1000, 1),
            )
            return self._model

    def rerank(self, query: str, candidates: list, top_n: int) -> list:
        """Reordena `candidates` (deben exponer `.content`) y devuelve los top_n."""
        if not candidates:
            return []
        model = self._ensure_loaded()
        pairs = [(query, candidate.content) for candidate in candidates]
        start = time.perf_counter()
        scores = model.predict(pairs)
        log_event(
            "reranker_scored",
            candidates=len(candidates),
            score_ms=round((time.perf_counter() - start) * 1000, 1),
        )
        ranked = sorted(zip(candidates, scores), key=lambda pair: pair[1], reverse=True)
        return [candidate for candidate, _score in ranked[:top_n]]
