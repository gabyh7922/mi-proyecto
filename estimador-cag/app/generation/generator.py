"""Structured estimate generator on the OpenAI Responses API (Session 11).

Calls `client.responses.parse` with `text_format=Estimate` so the model's
output is forced into the line-item schema instead of free text -- the
generator cannot return anything that doesn't already satisfy the grounding
integrity rules in `app.generation.schemas`.
"""

from __future__ import annotations

from app.config import get_settings
from app.embedding_pipeline.schemas import SearchResult
from app.generation.prompts import GENERATION_INSTRUCTIONS, render_generation_input
from app.generation.schemas import Estimate
from app.observability import log_event


def generate_estimate(
    transcript: str, retrieved: list[SearchResult], *, request_id: str
) -> Estimate:
    """Generate a line-item estimate grounded in the retrieved chunks."""
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("Missing OPENAI_API_KEY in the environment (.env).")

    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    response = client.responses.parse(
        model=settings.generation_model,
        input=[
            {"role": "system", "content": GENERATION_INSTRUCTIONS},
            {"role": "user", "content": render_generation_input(transcript, retrieved)},
        ],
        text_format=Estimate,
    )
    estimate = response.output_parsed
    log_event(
        "estimate_generated",
        request_id=request_id,
        lines=len(estimate.lines),
        grounded_lines=sum(1 for line in estimate.lines if line.grounded),
        retrieved_chunks=len(retrieved),
    )
    return estimate
