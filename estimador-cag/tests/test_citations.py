"""Tests for Session 11's post-generation citation verification.

The dangling-citation case is the one the exercise's acceptance criteria
calls out explicitly: introduce a chunk_id that was never retrieved and
confirm `verify_citations` catches it instead of trusting it.
"""

from app.generation.citations import verify_citations
from app.generation.schemas import Estimate, EstimateLineItem, SourceReference


def _grounded_line(component: str, chunk_id: str) -> EstimateLineItem:
    return EstimateLineItem(
        component=component,
        hours=120,
        rationale=f"Derived from chunk {chunk_id}.",
        grounded=True,
        sources=[SourceReference(chunk_id=chunk_id, document_id="10", evidence="120h")],
    )


def _insufficient_line(component: str) -> EstimateLineItem:
    return EstimateLineItem(
        component=component,
        hours=None,
        rationale="No comparable historical budget.",
        grounded=False,
        sources=[],
    )


def test_all_citations_resolve_to_retrieved_context():
    estimate = Estimate(
        lines=[_grounded_line("authentication", "41"), _grounded_line("ledger", "42")]
    )
    report = verify_citations(estimate, {"41", "42", "43"}, request_id="test-1")
    assert report.grounded_components == ["authentication", "ledger"]
    assert report.dangling_components == []
    assert not report.has_dangling_citations


def test_dangling_citation_is_detected():
    """A chunk_id introduced on purpose, never in the retrieved context, must be flagged."""
    estimate = Estimate(
        lines=[_grounded_line("authentication", "41"), _grounded_line("payments", "999")]
    )
    report = verify_citations(estimate, retrieved_chunk_ids={"41", "42"}, request_id="test-2")
    assert report.grounded_components == ["authentication"]
    assert report.dangling_components == ["payments"]
    assert report.has_dangling_citations


def test_line_with_one_dangling_source_among_several_is_flagged():
    """A line with a mix of real and invented sources is still untrustworthy."""
    line = EstimateLineItem(
        component="ledger",
        hours=140,
        rationale="Derived from two sources.",
        grounded=True,
        sources=[
            SourceReference(chunk_id="41", document_id="10", evidence="140h"),
            SourceReference(chunk_id="999", document_id="99", evidence="invented"),
        ],
    )
    report = verify_citations(Estimate(lines=[line]), {"41", "42"}, request_id="test-3")
    assert report.dangling_components == ["ledger"]
    assert report.grounded_components == []


def test_insufficient_lines_are_reported_separately_from_dangling():
    estimate = Estimate(lines=[_insufficient_line("custom antifraud engine")])
    report = verify_citations(estimate, retrieved_chunk_ids={"41"}, request_id="test-4")
    assert report.insufficient_components == ["custom antifraud engine"]
    assert report.dangling_components == []
    assert report.grounded_components == []
