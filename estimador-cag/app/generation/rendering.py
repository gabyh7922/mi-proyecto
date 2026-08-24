"""Render a structured `Estimate` as plain text (Session 11).

RAGAS scores a text answer, not a Pydantic object; this is the one place
that flattens the line items back into prose for evaluation purposes.
"""

from __future__ import annotations

from app.generation.schemas import Estimate


def render_estimate_as_text(estimate: Estimate) -> str:
    lines = []
    for line in estimate.lines:
        if line.grounded:
            source_ids = ", ".join(source.chunk_id for source in line.sources)
            lines.append(
                f"{line.component}: {line.hours}h (sources: {source_ids}) -- {line.rationale}"
            )
        else:
            lines.append(f"{line.component}: insufficient source data -- {line.rationale}")
    return "\n".join(lines)
