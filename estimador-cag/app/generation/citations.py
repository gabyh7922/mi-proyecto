"""Post-generation citation verification (Session 11).

`Estimate` lines cite chunk_ids from the retrieved context, but nothing in
the schema stops a model from citing an id it invented -- the schema
validator only checks internal consistency (grounded implies non-empty
sources), not that those sources are real. This module closes that gap: it
checks every citation against the actual set of chunk_ids handed to the
generator and flags any line whose source was never in that context. A
dangling citation looks identical to a real one until it is checked against
the retrieved set, which is exactly why this check runs on every generation
rather than being trusted to the model.
"""

from __future__ import annotations

from app.generation.schemas import CitationReport, Estimate
from app.observability import log_event


def verify_citations(
    estimate: Estimate, retrieved_chunk_ids: set[str], *, request_id: str
) -> CitationReport:
    """Flag any line whose cited chunk_id was never in the retrieved context."""
    grounded_components: list[str] = []
    dangling_components: list[str] = []
    insufficient_components: list[str] = []

    for line in estimate.lines:
        if not line.grounded:
            insufficient_components.append(line.component)
            continue
        cited_ids = {source.chunk_id for source in line.sources}
        if cited_ids <= retrieved_chunk_ids:
            grounded_components.append(line.component)
        else:
            dangling_components.append(line.component)

    report = CitationReport(
        grounded_components=grounded_components,
        dangling_components=dangling_components,
        insufficient_components=insufficient_components,
    )
    log_event(
        "citation_verification_completed",
        request_id=request_id,
        grounded=len(grounded_components),
        dangling=len(dangling_components),
        insufficient=len(insufficient_components),
    )
    if report.has_dangling_citations:
        log_event(
            "dangling_citation_detected",
            request_id=request_id,
            components=dangling_components,
        )
    return report
