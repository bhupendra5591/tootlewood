"""Scene Planner Agent (architecture.md §3.1 stage [3]).

Turns each StoryPlan scene into a provider-agnostic VideoGenSpec. This is
mostly structural transformation (duration/aspect ratio/style tags), not
generative content — deterministic logic is a legitimate MVP implementation
here, unlike the Story Agent's placeholder.
"""

from pipeline import PipelineStage, StageResult

DEFAULT_ASPECT_RATIO = "16:9"


def run(job_id: str, trace_id: str, story: dict) -> StageResult:
    video_gen_specs = [
        {
            "scene_order": index,
            "description": scene["description"],
            "duration_seconds": scene["duration_seconds"],
            "aspect_ratio": DEFAULT_ASPECT_RATIO,
            "style_tags": [],
            "camera_direction": "static",
        }
        for index, scene in enumerate(story["scenes"])
    ]

    return StageResult(
        stage=PipelineStage.SCENE_PLANNING,
        job_id=job_id,
        trace_id=trace_id,
        success=True,
        reasons=[],
        output={"video_gen_specs": video_gen_specs},
    )
