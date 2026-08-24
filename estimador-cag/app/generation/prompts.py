"""Line-attribution prompt for the estimate generator (Session 11).

Retrieved chunks reach the generator already identified by the retrieval
pipeline; this module is what propagates those ids into the prompt so the
model can (and must) cite them, instead of citing the estimate as a whole.
"""

from __future__ import annotations

from app.embedding_pipeline.schemas import SearchResult

GENERATION_INSTRUCTIONS = """\
You are a software estimation assistant. You receive a project transcript \
and a list of chunks retrieved from historical budgets, each tagged with a \
chunk_id and a document_id. Produce a line-by-line estimate: one line per \
component of the requested project (for example "payment module" or \
"authentication").

Rules:
- Attribute every line to one or more chunk_id values copied verbatim from \
the retrieved context below. Never invent a chunk_id, and never cite one \
that is not listed in the context.
- In `evidence`, copy the exact span or figure from the source chunk that \
backs the line. Do not paraphrase or summarize it.
- Set `grounded=True` only when you can point to at least one real source \
with matching evidence. Otherwise set `grounded=False`, leave `sources` \
empty, and leave `hours` unset -- do not guess a number without support.
- Do not merge unrelated components into a single line, and do not add \
components the transcript did not ask for.
"""


def render_retrieved_context(chunks: list[SearchResult]) -> str:
    """Render retrieved chunks with explicit ids so the model can cite them."""
    blocks = [
        f"[chunk_id={chunk.chunk_id} | document_id={chunk.document_id}]\n{chunk.content}"
        for chunk in chunks
    ]
    return "\n\n".join(blocks)


def render_generation_input(transcript: str, chunks: list[SearchResult]) -> str:
    return (
        f"Project transcript:\n{transcript}\n\n"
        f"Retrieved historical budget chunks:\n{render_retrieved_context(chunks)}"
    )
