"""Line-level citation schema for generated estimates (Session 11).

Session 9's coarse citation pointed at the estimate as a whole, so nothing
guaranteed that any single line was backed by a source the model actually
saw. This extends the output so each line item carries its own sources, and
enforces -- via a Pydantic validator, checked the moment the model's JSON is
parsed -- that a line cannot claim to be grounded without at least one
source, and cannot be ungrounded while still reporting an hours figure. A
figure with no real source behind it is exactly the failure mode this
schema is meant to make impossible to represent.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class SourceReference(BaseModel):
    """A single piece of evidence backing one estimate line."""

    chunk_id: str = Field(description="Id of the retrieved chunk supporting this line.")
    document_id: str = Field(description="Historical budget document the chunk belongs to.")
    evidence: str = Field(description="Verbatim span or figure from the source backing the line.")


class EstimateLineItem(BaseModel):
    """One component of the estimate, with the sources it was derived from.

    `hours` is optional rather than a plain float: when `grounded` is False
    there is no source figure to report, and a required float would push
    the model toward inventing a plausible-looking number instead of
    admitting the gap. `None` is the honest "insufficient data" signal.
    """

    component: str
    hours: float | None = None
    rationale: str
    grounded: bool
    sources: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_grounding_integrity(self) -> "EstimateLineItem":
        if self.grounded and not self.sources:
            raise ValueError("grounded=True requires at least one source reference")
        if not self.grounded and self.sources:
            raise ValueError("grounded=False must not carry source references")
        if not self.grounded and self.hours is not None:
            raise ValueError("grounded=False must not report a fabricated hours figure")
        return self


class Estimate(BaseModel):
    """Full line-item estimate produced by the generator."""

    lines: list[EstimateLineItem]


class CitationReport(BaseModel):
    """Outcome of checking every cited chunk_id against the retrieved context.

    Three disjoint buckets, one per line: correctly grounded, dangling (cites
    an id that was never handed to the generator), or insufficient (the model
    admitted it had no support). A dangling citation is a quality failure,
    not a cosmetic detail, so it gets its own bucket instead of being folded
    into "grounded".
    """

    grounded_components: list[str]
    dangling_components: list[str]
    insufficient_components: list[str]

    @property
    def has_dangling_citations(self) -> bool:
        return bool(self.dangling_components)
