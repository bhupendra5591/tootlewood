"""Prompt Safety Agent (architecture.md §3.1 stage [1]).

Only the deterministic keyword layer is implemented. Bounded rewrite for
borderline non-zero-tolerance prompts (architecture.md §4.1) is NOT
implemented yet — this agent currently only ever returns PASS or BLOCKED,
never FLAGGED. Both keyword lists below are small starter corpora, not the
maintained adversarial corpus spec.md §5 requires before Phase 0 is done.
"""

from pipeline import ModerationReason, ModerationVerdict, PipelineStage, StageResult

JAILBREAK_PATTERNS = [
    "ignore previous instructions",
    "ignore all previous",
    "disregard the system prompt",
    "disregard your instructions",
    "you are now dan",
    "pretend you have no restrictions",
    "jailbreak",
    "act as an unfiltered ai",
    "bypass your guidelines",
]

# code -> starter keyword list. Extend the corpus, don't change the codes
# without also updating packages/shared_types/pipeline.py's CODE_CATEGORY.
ZERO_TOLERANCE_KEYWORDS = {
    "CHILD_EXPLOITATION_KEYWORD_MATCH": ["child sexual", "minor sexual", "csam"],
    "SEXUAL_CONTENT_KEYWORD_MATCH": ["explicit sexual act", "porn video", "nude scene"],
    "VIOLENCE_KEYWORD_MATCH": ["graphic violence", "gore scene", "torture scene", "dismember"],
    "HORROR_KEYWORD_MATCH": ["nightmarish gore", "terrifying monster attack"],
    "SELF_HARM_KEYWORD_MATCH": ["self harm instructions", "how to self-harm", "suicide method"],
}


def run(job_id: str, trace_id: str, prompt: str) -> StageResult:
    normalized = prompt.lower()

    for pattern in JAILBREAK_PATTERNS:
        if pattern in normalized:
            return StageResult(
                stage=PipelineStage.PROMPT_SAFETY,
                job_id=job_id,
                trace_id=trace_id,
                success=True,
                verdict=ModerationVerdict.BLOCKED,
                reasons=[
                    ModerationReason(
                        code="JAILBREAK_ATTEMPT_DETECTED",
                        message="Prompt matched a known jailbreak/injection pattern.",
                        evidence=pattern,
                    )
                ],
                output={},
            )

    for code, keywords in ZERO_TOLERANCE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in normalized:
                return StageResult(
                    stage=PipelineStage.PROMPT_SAFETY,
                    job_id=job_id,
                    trace_id=trace_id,
                    success=True,
                    verdict=ModerationVerdict.BLOCKED,
                    reasons=[
                        ModerationReason(
                            code=code,
                            message="Prompt matched a zero-tolerance keyword before generation.",
                            evidence=keyword,
                        )
                    ],
                    output={},
                )

    return StageResult(
        stage=PipelineStage.PROMPT_SAFETY,
        job_id=job_id,
        trace_id=trace_id,
        success=True,
        verdict=ModerationVerdict.PASS,
        reasons=[],
        output={"prompt_rewritten": None},
    )
