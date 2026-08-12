"""Chunker estructural para presupuestos JSON (Sesión 07).

Estrategia: un componente del presupuesto = un chunk. No hay overlap ni
fixed-size splitting — confiamos en la estructura del JSON. El texto de cada
chunk prepende el contexto del presupuesto padre (proyecto, sector, año,
tecnología principal) para que el componente no pierda de vista a qué cliente
pertenece cuando se embeba de forma aislada.
"""

import tiktoken

from app.embedding_pipeline.schemas import Budget, BudgetComponent, Chunk

_ENCODING = tiktoken.encoding_for_model("text-embedding-3-small")


def _render_text(budget: Budget, component: BudgetComponent) -> str:
    return (
        f"[Project: {budget.project_summary}]\n"
        f"[Client sector: {budget.client_metadata.sector} | Year: {budget.year} "
        f"| Main tech: {budget.main_technology}]\n\n"
        f"Component: {component.name}\n"
        f"Description: {component.description}\n"
        f"Tech stack: {', '.join(component.tech_stack)}\n"
        f"Complexity: {component.complexity.value}\n"
        f"Estimated hours: {component.estimated_hours}"
    )


class JSONStructuralChunker:
    """Parte presupuestos JSON en chunks, uno por componente."""

    def chunk(self, budgets: list[Budget]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for budget in budgets:
            for component in budget.components:
                text = _render_text(budget, component)
                metadata = {
                    "budget_id": budget.budget_id,
                    "component_id": component.component_id,
                    "client_sector": budget.client_metadata.sector,
                    "main_technology": budget.main_technology,
                    "year": budget.year,
                    "complexity": component.complexity.value,
                    "estimated_hours": component.estimated_hours,
                }
                chunks.append(
                    Chunk(
                        chunk_id=f"{budget.budget_id}::{component.component_id}",
                        text=text,
                        metadata=metadata,
                        token_count=len(_ENCODING.encode(text)),
                    )
                )
        return chunks
