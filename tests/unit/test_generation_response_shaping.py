"""Phase 0 acceptance criterion (spec.md §5): zero-tolerance BLOCKED responses
never include a rewrite suggestion — tested explicitly, not just by convention."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "api"))

from app.schemas import FLAT_REJECTION_MESSAGE, shape_generation_response  # noqa: E402


def make_row(**overrides):
    row = {
        "id": "11111111-1111-1111-1111-111111111111",
        "status": "complete",
        "created_at": datetime.now(timezone.utc),
        "prompt_rewritten": None,
    }
    row.update(overrides)
    return row


def test_blocked_response_has_no_rewrite_and_is_flat():
    row = make_row(status="blocked", prompt_rewritten="a rewrite that should never surface")
    response = shape_generation_response(row)

    assert response.status == "blocked"
    assert response.prompt_rewritten is None
    assert response.message == FLAT_REJECTION_MESSAGE


def test_flagged_response_may_include_rewrite():
    row = make_row(status="flagged", prompt_rewritten="a compliant alternative")
    response = shape_generation_response(row)

    assert response.prompt_rewritten == "a compliant alternative"
    assert response.message is None


def test_complete_response_passes_through_prompt_rewritten():
    row = make_row(status="complete", prompt_rewritten=None)
    response = shape_generation_response(row)

    assert response.status == "complete"
    assert response.prompt_rewritten is None
