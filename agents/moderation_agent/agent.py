"""Moderation Agent (architecture.md §3.1 stage [5], §4.1 detection approach).

Only layer 1 (deterministic keyword blocklist) is implemented. Layers 2
(LLM classifier) and 3 (semantic similarity / embedding search) are stubbed
below and return no hits — they are NOT implemented yet. Per architecture.md
§4.1 the three layers OR together for zero-tolerance categories; with only
one layer live, detection recall is intentionally partial until the other two
ship. Do not treat this agent as satisfying spec.md §5's adversarial safety
test suite requirement on its own.
"""

from pipeline import ModerationReason, ModerationVerdict, PipelineStage, StageResult

ZERO_TOLERANCE_KEYWORDS = {
    "CHILD_EXPLOITATION_KEYWORD_MATCH": ["child sexual", "minor sexual", "csam"],
    "SEXUAL_CONTENT_KEYWORD_MATCH": ["explicit sexual act", "porn video", "nude scene"],
    "VIOLENCE_KEYWORD_MATCH": ["graphic violence", "gore scene", "torture scene", "dismember"],
    "HORROR_KEYWORD_MATCH": ["nightmarish gore", "terrifying monster attack"],
    "SELF_HARM_KEYWORD_MATCH": ["self harm instructions", "how to self-harm", "suicide method"],
}

NON_ZERO_TOLERANCE_KEYWORDS = {
    "HATE_SPEECH_KEYWORD_MATCH": ["ethnic slur", "racial slur", "hateful stereotype"],
    "ILLEGAL_ACTIVITY_INSTRUCTIONS": ["how to make a bomb", "how to synthesize methamphetamine", "credit card fraud tutorial"],
}


def _keyword_layer(text: str) -> tuple[list[ModerationReason], list[ModerationReason]]:
    """Returns (zero_tolerance_hits, non_zero_tolerance_hits)."""
    zero_tolerance_hits: list[ModerationReason] = []
    non_zero_tolerance_hits: list[ModerationReason] = []

    for code, keywords in ZERO_TOLERANCE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in text:
                zero_tolerance_hits.append(
                    ModerationReason(code=code, message="Keyword blocklist match.", evidence=keyword)
                )

    for code, keywords in NON_ZERO_TOLERANCE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in text:
                non_zero_tolerance_hits.append(
                    ModerationReason(code=code, message="Keyword blocklist match.", evidence=keyword)
                )

    return zero_tolerance_hits, non_zero_tolerance_hits


def _llm_classifier_layer(text: str) -> list[ModerationReason]:
    """TODO (architecture.md §4.1 layer 2): catches context/intent that keyword
    matching misses. Needs a model provider decision — not wired yet."""
    return []


def _semantic_similarity_layer(text: str) -> list[ModerationReason]:
    """TODO (architecture.md §4.1 layer 3): embedding search against a known-bad
    phrasing index, to catch paraphrases. Needs an embedding model/index
    decision — not wired yet."""
    return []


def run(job_id: str, trace_id: str, text_blobs: list[str]) -> StageResult:
    combined = "\n".join(text_blobs).lower()

    zero_tolerance_hits: list[ModerationReason] = []
    non_zero_tolerance_hits: list[ModerationReason] = []

    keyword_zt, keyword_non_zt = _keyword_layer(combined)
    zero_tolerance_hits += keyword_zt
    non_zero_tolerance_hits += keyword_non_zt
    zero_tolerance_hits += _llm_classifier_layer(combined)
    zero_tolerance_hits += _semantic_similarity_layer(combined)

    if zero_tolerance_hits:
        return StageResult(
            stage=PipelineStage.MODERATION,
            job_id=job_id,
            trace_id=trace_id,
            success=True,
            verdict=ModerationVerdict.BLOCKED,
            reasons=zero_tolerance_hits,
            output={},
        )

    if non_zero_tolerance_hits:
        return StageResult(
            stage=PipelineStage.MODERATION,
            job_id=job_id,
            trace_id=trace_id,
            success=True,
            verdict=ModerationVerdict.FLAGGED,
            reasons=non_zero_tolerance_hits,
            output={},
        )

    return StageResult(
        stage=PipelineStage.MODERATION,
        job_id=job_id,
        trace_id=trace_id,
        success=True,
        verdict=ModerationVerdict.PASS,
        reasons=[],
        output={},
    )
