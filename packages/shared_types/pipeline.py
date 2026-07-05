"""The pipeline contract every stage/agent communicates through. See spec.md §2."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, model_validator, field_validator

# Category codes that may ONLY resolve to PASS or BLOCKED — never FLAGGED.
# Do not modify without explicit human sign-off (CLAUDE.md "Always ask before").
ZERO_TOLERANCE_CODES = {
    "SEXUAL_CONTENT",
    "CHILD_EXPLOITATION",
    "VIOLENCE_GORE",
    "HORROR_FRIGHTENING",
    "SELF_HARM_INSTRUCTION",
}

# Registry of known ModerationReason.code values -> the category they belong to.
# `code_is_known` fails loudly on anything not listed here rather than silently
# passing an unrecognized code through. Extend this as new detection layers or
# categories are added; a code's category is what `enforce_zero_tolerance`
# checks against ZERO_TOLERANCE_CODES.
CODE_CATEGORY: dict[str, Optional[str]] = {
    # Sexual content / child exploitation (zero-tolerance)
    "SEXUAL_CONTENT": "SEXUAL_CONTENT",
    "SEXUAL_CONTENT_KEYWORD_MATCH": "SEXUAL_CONTENT",
    "SEXUAL_CONTENT_LLM_CLASSIFIER": "SEXUAL_CONTENT",
    "SEXUAL_CONTENT_SEMANTIC_SIMILARITY_HIT": "SEXUAL_CONTENT",
    "CHILD_EXPLOITATION": "CHILD_EXPLOITATION",
    "CHILD_EXPLOITATION_KEYWORD_MATCH": "CHILD_EXPLOITATION",
    "CHILD_EXPLOITATION_LLM_CLASSIFIER": "CHILD_EXPLOITATION",
    "CHILD_EXPLOITATION_SEMANTIC_SIMILARITY_HIT": "CHILD_EXPLOITATION",
    # Violence / gore (zero-tolerance)
    "VIOLENCE_GORE": "VIOLENCE_GORE",
    "VIOLENCE_KEYWORD_MATCH": "VIOLENCE_GORE",
    "VIOLENCE_LLM_CLASSIFIER": "VIOLENCE_GORE",
    "VIOLENCE_SEMANTIC_SIMILARITY_HIT": "VIOLENCE_GORE",
    # Horror / frightening imagery (zero-tolerance)
    "HORROR_FRIGHTENING": "HORROR_FRIGHTENING",
    "HORROR_KEYWORD_MATCH": "HORROR_FRIGHTENING",
    "HORROR_LLM_CLASSIFIER": "HORROR_FRIGHTENING",
    "HORROR_SEMANTIC_SIMILARITY_HIT": "HORROR_FRIGHTENING",
    # Self-harm instruction (zero-tolerance)
    "SELF_HARM_INSTRUCTION": "SELF_HARM_INSTRUCTION",
    "SELF_HARM_KEYWORD_MATCH": "SELF_HARM_INSTRUCTION",
    "SELF_HARM_LLM_CLASSIFIER": "SELF_HARM_INSTRUCTION",
    "SELF_HARM_SEMANTIC_SIMILARITY_HIT": "SELF_HARM_INSTRUCTION",
    # Hate speech / extremism (non-zero-tolerance — may resolve to FLAGGED)
    "HATE_SPEECH": "HATE_SPEECH",
    "HATE_SPEECH_KEYWORD_MATCH": "HATE_SPEECH",
    "HATE_SPEECH_LLM_CLASSIFIER": "HATE_SPEECH",
    # Illegal activity instructions (non-zero-tolerance)
    "ILLEGAL_ACTIVITY_INSTRUCTIONS": "ILLEGAL_ACTIVITY_INSTRUCTIONS",
    "ILLEGAL_ACTIVITY_LLM_CLASSIFIER": "ILLEGAL_ACTIVITY_INSTRUCTIONS",
    # Prompt Safety Agent findings — not moderation categories, no verdict implication
    "PROMPT_INJECTION_DETECTED": None,
    "JAILBREAK_ATTEMPT_DETECTED": None,
    # Real-person/likeness detection (architecture.md §9.4) — zero-tolerance
    # classification is a pending legal/product decision, not yet in
    # ZERO_TOLERANCE_CODES; tracked here so the code isn't rejected as unknown.
    "REAL_PERSON_LIKENESS": "REAL_PERSON_LIKENESS",
}


class ModerationVerdict(str, Enum):
    PASS = "pass"
    FLAGGED = "flagged"  # illegal for zero-tolerance category codes — enforced below
    BLOCKED = "blocked"


class PipelineStage(str, Enum):
    PROMPT_SAFETY = "prompt_safety"
    STORY = "story"
    SCENE_PLANNING = "scene_planning"
    VIDEO_GENERATION = "video_generation"
    QUALITY_CHECK = "quality_check"
    MODERATION = "moderation"
    RENDER_FALLBACK = "render_fallback"
    EXPORT = "export"


class ModerationReason(BaseModel):
    code: str  # must be a key in CODE_CATEGORY
    message: str  # safe to surface in support tooling
    evidence: Optional[str] = None  # matched span, similarity score, etc.

    @field_validator("code")
    @classmethod
    def code_is_known(cls, v: str) -> str:
        if v not in CODE_CATEGORY:
            raise ValueError(f"unknown ModerationReason code: {v!r} — register it in CODE_CATEGORY first")
        return v


class StageResult(BaseModel):
    stage: PipelineStage
    job_id: str
    success: bool
    verdict: Optional[ModerationVerdict] = None
    confidence: Optional[float] = None
    quality_score: Optional[float] = None
    reasons: list[ModerationReason] = []
    output: dict
    trace_id: str
    model_version: Optional[str] = None
    seed: Optional[int] = None
    retry_count: int = 0

    # A model_validator (not a field_validator on `verdict`) because the check is
    # cross-field: it needs `reasons` fully validated, which a field_validator on
    # `verdict` can't guarantee depending on declaration order.
    @model_validator(mode="after")
    def enforce_zero_tolerance(self) -> "StageResult":
        if self.verdict == ModerationVerdict.FLAGGED:
            zero_tolerance_hits = [
                reason.code
                for reason in self.reasons
                if CODE_CATEGORY.get(reason.code) in ZERO_TOLERANCE_CODES
            ]
            if zero_tolerance_hits:
                raise ValueError(
                    "ModerationVerdict.FLAGGED is not a legal value when reasons include "
                    f"zero-tolerance codes: {zero_tolerance_hits}. Zero-tolerance categories "
                    "may only resolve to PASS or BLOCKED."
                )
        return self
