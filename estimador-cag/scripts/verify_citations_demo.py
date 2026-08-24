"""Demonstrates `verify_citations` on a real generated estimate (Session 11).

Two runs against the same real pipeline output:

1. As generated: every citation should resolve against the retrieved chunks.
2. Tampered: one line's chunk_id is swapped for one that was never
   retrieved, simulating a model that cites a plausible-looking id it
   invented. `verify_citations` must catch it -- this is the acceptance
   criterion "detects a dangling citation if you introduce one on purpose",
   exercised here on a real generation instead of only on synthetic tests.

Usage (stack up, corpus ingested, .env with OPENAI_API_KEY):

    uv run python scripts/verify_citations_demo.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import AsyncSessionLocal  # noqa: E402
from app.generation.citations import verify_citations  # noqa: E402
from app.generation.pipeline import run_generation_pipeline  # noqa: E402

TRANSCRIPT = (
    "Necesitamos una API de banca movil con autenticacion OAuth 2.0, "
    "gestion de sesion con JWT y cumplimiento PSD2 de autenticacion "
    "fuerte del cliente."
)


async def main() -> None:
    async with AsyncSessionLocal() as session:
        result = await run_generation_pipeline(session, TRANSCRIPT, top_k=8)

    retrieved_ids = {str(chunk.chunk_id) for chunk in result.retrieved}
    print(f"request_id: {result.request_id}")
    print(f"retrieved chunk_ids: {sorted(retrieved_ids)}")
    print()

    print("=== Run 1: as generated ===")
    for line in result.estimate.lines:
        sources = ", ".join(s.chunk_id for s in line.sources) or "-"
        print(f"- {line.component}: grounded={line.grounded} sources=[{sources}]")
    report = verify_citations(result.estimate, retrieved_ids, request_id=result.request_id)
    print(f"report: {report}")
    print()

    print("=== Run 2: tampered (one source chunk_id replaced with an invented id) ===")
    tampered = result.estimate.model_copy(deep=True)
    if tampered.lines and tampered.lines[0].sources:
        original_id = tampered.lines[0].sources[0].chunk_id
        fake_id = "999999"
        tampered.lines[0].sources[0].chunk_id = fake_id
        print(f"Swapped chunk_id {original_id!r} -> {fake_id!r} on line {tampered.lines[0].component!r}")
    tampered_report = verify_citations(tampered, retrieved_ids, request_id=result.request_id + "-tampered")
    print(f"report: {tampered_report}")
    assert tampered_report.has_dangling_citations, "expected the tampered citation to be flagged"
    print("\nOK -- the dangling citation introduced on purpose was detected.")


if __name__ == "__main__":
    asyncio.run(main())
