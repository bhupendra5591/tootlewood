"""Story Agent (architecture.md §3.1 stage [2]).

Placeholder implementation: splits the prompt into sentences and treats each
as a scene, with no dialogue synthesis. Real story expansion needs an LLM call
(architecture.md §4.4 notes the tension between quality and $0 cash cost) —
which provider/model to use for this is an open decision, not made here. This
placeholder exists so the pipeline runs end-to-end today; swapping it for a
real LLM call doesn't change the StageResult contract downstream stages rely on.
"""

import re

from pipeline import PipelineStage, StageResult

MAX_SCENES = 5
DEFAULT_SCENE_DURATION_SECONDS = 5


def _split_into_scenes(prompt: str) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", prompt.strip()) if s.strip()]
    return sentences[:MAX_SCENES] or [prompt.strip()]


def run(job_id: str, trace_id: str, prompt: str) -> StageResult:
    scene_descriptions = _split_into_scenes(prompt)
    title = " ".join(prompt.split()[:6]).title()

    story = {
        "title": title,
        "synopsis": prompt,
        "scenes": [
            {
                "description": description,
                "duration_seconds": DEFAULT_SCENE_DURATION_SECONDS,
                "dialogue": None,
            }
            for description in scene_descriptions
        ],
    }

    return StageResult(
        stage=PipelineStage.STORY,
        job_id=job_id,
        trace_id=trace_id,
        success=True,
        reasons=[],
        output=story,
    )
