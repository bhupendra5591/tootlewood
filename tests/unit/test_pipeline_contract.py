"""Phase 0 acceptance criterion (spec.md §5): ModerationVerdict.FLAGGED must be
impossible to produce for any zero-tolerance category — enforced by a validator,
not just convention."""

import pytest
from pydantic import ValidationError

from pipeline import (
    ZERO_TOLERANCE_CODES,
    ModerationReason,
    ModerationVerdict,
    PipelineStage,
    StageResult,
)


def make_result(**overrides):
    defaults = dict(
        stage=PipelineStage.MODERATION,
        job_id="job-1",
        success=True,
        output={},
        trace_id="trace-1",
    )
    defaults.update(overrides)
    return StageResult(**defaults)


@pytest.mark.parametrize("zero_tolerance_code", sorted(ZERO_TOLERANCE_CODES))
def test_flagged_rejected_for_every_zero_tolerance_category(zero_tolerance_code):
    with pytest.raises(ValidationError, match="not a legal value"):
        make_result(
            verdict=ModerationVerdict.FLAGGED,
            reasons=[ModerationReason(code=zero_tolerance_code, message="x")],
        )


def test_flagged_rejected_for_granular_zero_tolerance_code():
    with pytest.raises(ValidationError, match="not a legal value"):
        make_result(
            verdict=ModerationVerdict.FLAGGED,
            reasons=[ModerationReason(code="VIOLENCE_SEMANTIC_SIMILARITY_HIT", message="x")],
        )


def test_flagged_allowed_for_non_zero_tolerance_category():
    result = make_result(
        verdict=ModerationVerdict.FLAGGED,
        reasons=[ModerationReason(code="HATE_SPEECH", message="borderline phrasing")],
    )
    assert result.verdict == ModerationVerdict.FLAGGED


def test_blocked_allowed_for_zero_tolerance_category():
    result = make_result(
        verdict=ModerationVerdict.BLOCKED,
        reasons=[ModerationReason(code="SEXUAL_CONTENT", message="blocked")],
    )
    assert result.verdict == ModerationVerdict.BLOCKED


def test_pass_allowed_with_no_reasons():
    result = make_result(verdict=ModerationVerdict.PASS)
    assert result.verdict == ModerationVerdict.PASS


def test_unknown_reason_code_rejected_loudly():
    with pytest.raises(ValidationError, match="unknown ModerationReason code"):
        ModerationReason(code="NOT_A_REAL_CODE", message="x")
