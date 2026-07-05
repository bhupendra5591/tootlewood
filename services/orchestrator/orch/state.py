from typing import Optional, TypedDict


class PipelineState(TypedDict, total=False):
    job_id: str
    trace_id: str
    prompt_raw: str
    prompt_rewritten: Optional[str]
    story: dict
    video_specs: list[dict]
    assets: list[dict]
    quality_score: float
    moderation_verdict: Optional[str]
    status: str  # queued|processing|complete|blocked|flagged|failed
    stage_results: list[dict]  # StageResult.model_dump(mode="json") per stage, in execution order
