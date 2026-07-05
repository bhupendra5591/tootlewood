"""Celery task registered under the name apps/api/app/celery_client.py enqueues
by string, so the gateway never imports orchestrator internals directly."""

import asyncio

from celery_app import celery_app
from orch import db
from orch.graph import pipeline_graph
from orch.state import PipelineState

RUN_PIPELINE_TASK_NAME = "orchestrator.run_pipeline"


async def _run_pipeline_async(generation_id: str) -> None:
    await db.connect()
    try:
        generation = await db.load_generation(generation_id)

        initial_state: PipelineState = {
            "job_id": generation_id,
            "trace_id": str(generation["trace_id"]),
            "prompt_raw": generation["prompt_raw"],
            "stage_results": [],
        }

        final_state = await pipeline_graph.ainvoke(initial_state)

        await db.persist_stage_results(generation_id, initial_state["trace_id"], final_state["stage_results"])
        if final_state.get("story") and final_state.get("assets"):
            await db.persist_scenes(generation_id, final_state["story"], final_state["assets"])
        await db.finalize_generation(
            generation_id,
            status=final_state.get("status", "complete"),
            prompt_rewritten=final_state.get("prompt_rewritten"),
        )
    finally:
        await db.disconnect()


@celery_app.task(name=RUN_PIPELINE_TASK_NAME)
def run_pipeline(generation_id: str) -> None:
    asyncio.run(_run_pipeline_async(generation_id))
