from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

FLAT_REJECTION_MESSAGE = "This request can't be processed"


class GenerationCreateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=255)


class ModerationReasonOut(BaseModel):
    code: str
    message: str
    evidence: Optional[str] = None


class GenerationResponse(BaseModel):
    id: str
    status: str
    created_at: datetime
    message: Optional[str] = None
    prompt_rewritten: Optional[str] = None


class SceneResponse(BaseModel):
    scene_order: int
    description: str
    duration_seconds: int
    dialogue: Optional[str] = None
    asset_url: Optional[str] = None
    quality_score: Optional[float] = None
    render_source: Optional[str] = None


class TraceEntryResponse(BaseModel):
    stage: str
    success: bool
    verdict: Optional[str] = None
    confidence: Optional[float] = None
    reasons: list[ModerationReasonOut] = []
    model_version: Optional[str] = None
    seed: Optional[int] = None
    retry_count: int
    created_at: datetime


def shape_generation_response(row: dict) -> GenerationResponse:
    """Applies spec.md §2's rejection UX rule at the response boundary, as a
    defense-in-depth backstop independent of whatever the pipeline wrote to
    `prompt_rewritten` — zero-tolerance BLOCKED never surfaces rewrite detail
    or a specific reason, regardless of what's in the row."""
    if row["status"] == "blocked":
        return GenerationResponse(
            id=str(row["id"]),
            status=row["status"],
            created_at=row["created_at"],
            message=FLAT_REJECTION_MESSAGE,
            prompt_rewritten=None,
        )

    return GenerationResponse(
        id=str(row["id"]),
        status=row["status"],
        created_at=row["created_at"],
        prompt_rewritten=row.get("prompt_rewritten"),
    )
