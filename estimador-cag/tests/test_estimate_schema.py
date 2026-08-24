"""Tests for Session 11's line-level citation schema integrity rules.

These run without any API call: the validator fires the moment Pydantic
constructs the model, whether that JSON came from the LLM or, as here,
directly from a test.
"""

import pytest
from pydantic import ValidationError

from app.generation.schemas import EstimateLineItem, SourceReference


def _source(chunk_id: str = "1") -> SourceReference:
    return SourceReference(chunk_id=chunk_id, document_id="10", evidence="OAuth backend: 120h")


def test_grounded_line_with_source_is_valid():
    line = EstimateLineItem(
        component="authentication",
        hours=120,
        rationale="Matches the OAuth 2.0 backend from a comparable fintech project.",
        grounded=True,
        sources=[_source()],
    )
    assert line.grounded
    assert line.hours == 120


def test_grounded_line_without_sources_is_rejected():
    with pytest.raises(ValidationError):
        EstimateLineItem(
            component="authentication",
            hours=120,
            rationale="No real source backs this.",
            grounded=True,
            sources=[],
        )


def test_ungrounded_line_with_sources_is_rejected():
    with pytest.raises(ValidationError):
        EstimateLineItem(
            component="authentication",
            hours=None,
            rationale="Claims no support but still cites one.",
            grounded=False,
            sources=[_source()],
        )


def test_ungrounded_line_cannot_report_fabricated_hours():
    with pytest.raises(ValidationError):
        EstimateLineItem(
            component="authentication",
            hours=120,
            rationale="No source, but a number anyway.",
            grounded=False,
            sources=[],
        )


def test_ungrounded_line_without_hours_is_valid():
    line = EstimateLineItem(
        component="antifraud module",
        hours=None,
        rationale="No comparable historical budget covers this component.",
        grounded=False,
        sources=[],
    )
    assert line.hours is None
    assert line.sources == []
