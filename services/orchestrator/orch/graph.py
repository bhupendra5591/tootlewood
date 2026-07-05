"""LangGraph wiring for the pipeline flow in architecture.md §3.1 /
spec.md §1. Each node calls one agent (or the video adapter / a deterministic
gate), appends its StageResult to state["stage_results"] for later persistence
to `pipeline_trace`, and returns a partial state update.
"""

from langgraph.graph import END, StateGraph

from moderation_agent import run as run_moderation
from prompt_safety_agent import run as run_prompt_safety
from scene_planner_agent import run as run_scene_planner
from stock_assembly_adapter import StockAssemblyAdapter
from stub_adapter import StubAdapter
from story_agent import run as run_story

from pipeline import ModerationVerdict, PipelineStage, StageResult
from settings import get_settings

from .state import PipelineState

QUALITY_THRESHOLD = 0.5


def _build_video_adapter():
    """StubAdapter until a free PEXELS_API_KEY is configured — swapping in the
    real stock-assembly adapter needs no changes anywhere else in the graph,
    which is the whole point of the VideoAdapter seam (architecture.md §2)."""
    pexels_api_key = get_settings().pexels_api_key
    if pexels_api_key:
        return StockAssemblyAdapter(pexels_api_key)
    return StubAdapter()


video_adapter = _build_video_adapter()


def _record(state: PipelineState, result: StageResult) -> list[dict]:
    stage_results = list(state.get("stage_results", []))
    stage_results.append(result.model_dump(mode="json"))
    return stage_results


def _story_text_blobs(story: dict) -> list[str]:
    return [story["synopsis"]] + [scene["description"] for scene in story["scenes"]]


def node_prompt_safety(state: PipelineState) -> dict:
    result = run_prompt_safety(state["job_id"], state["trace_id"], state["prompt_raw"])
    update = {"stage_results": _record(state, result)}
    if result.verdict == ModerationVerdict.BLOCKED:
        update["status"] = "blocked"
    else:
        update["prompt_rewritten"] = result.output.get("prompt_rewritten")
    return update


def route_after_prompt_safety(state: PipelineState) -> str:
    return "export" if state.get("status") == "blocked" else "story"


def node_story(state: PipelineState) -> dict:
    prompt = state.get("prompt_rewritten") or state["prompt_raw"]
    result = run_story(state["job_id"], state["trace_id"], prompt)
    return {"story": result.output, "stage_results": _record(state, result)}


def node_scene_planning(state: PipelineState) -> dict:
    result = run_scene_planner(state["job_id"], state["trace_id"], state["story"])
    return {
        "video_specs": result.output["video_gen_specs"],
        "stage_results": _record(state, result),
    }


def node_video_generation(state: PipelineState) -> dict:
    assets = [video_adapter.generate(spec) for spec in state["video_specs"]]
    return {"assets": assets}


def node_quality_check(state: PipelineState) -> dict:
    scores = [asset["quality_score"] for asset in state["assets"]]
    overall = min(scores) if scores else 0.0
    result = StageResult(
        stage=PipelineStage.QUALITY_CHECK,
        job_id=state["job_id"],
        trace_id=state["trace_id"],
        success=True,
        quality_score=overall,
        reasons=[],
        output={"scene_scores": scores},
    )
    return {"quality_score": overall, "stage_results": _record(state, result)}


def route_after_quality_check(state: PipelineState) -> str:
    return "render_fallback" if state["quality_score"] < QUALITY_THRESHOLD else "moderation"


def node_render_fallback(state: PipelineState) -> dict:
    fallback_assets = [
        {**asset, "render_source": "storyboard_fallback"} if asset["quality_score"] < QUALITY_THRESHOLD else asset
        for asset in state["assets"]
    ]
    result = StageResult(
        stage=PipelineStage.RENDER_FALLBACK,
        job_id=state["job_id"],
        trace_id=state["trace_id"],
        success=True,
        reasons=[],
        output={"assets": fallback_assets},
    )
    return {"assets": fallback_assets, "stage_results": _record(state, result)}


def node_moderation(state: PipelineState) -> dict:
    result = run_moderation(state["job_id"], state["trace_id"], _story_text_blobs(state["story"]))
    update = {
        "moderation_verdict": result.verdict.value if result.verdict else None,
        "stage_results": _record(state, result),
    }
    if result.verdict == ModerationVerdict.BLOCKED:
        update["status"] = "blocked"
    elif result.verdict == ModerationVerdict.FLAGGED:
        update["status"] = "flagged"
    return update


def node_export(state: PipelineState) -> dict:
    status = state.get("status") or "complete"
    result = StageResult(
        stage=PipelineStage.EXPORT,
        job_id=state["job_id"],
        trace_id=state["trace_id"],
        success=True,
        reasons=[],
        output={"final_status": status},
    )
    return {"status": status, "stage_results": _record(state, result)}


def build_graph():
    graph = StateGraph(PipelineState)

    graph.add_node("prompt_safety", node_prompt_safety)
    graph.add_node("story", node_story)
    graph.add_node("scene_planning", node_scene_planning)
    graph.add_node("video_generation", node_video_generation)
    graph.add_node("quality_check", node_quality_check)
    graph.add_node("render_fallback", node_render_fallback)
    graph.add_node("moderation", node_moderation)
    graph.add_node("export", node_export)

    graph.set_entry_point("prompt_safety")
    graph.add_conditional_edges("prompt_safety", route_after_prompt_safety, ["story", "export"])
    graph.add_edge("story", "scene_planning")
    graph.add_edge("scene_planning", "video_generation")
    graph.add_edge("video_generation", "quality_check")
    graph.add_conditional_edges("quality_check", route_after_quality_check, ["render_fallback", "moderation"])
    graph.add_edge("render_fallback", "moderation")
    graph.add_edge("moderation", "export")
    graph.add_edge("export", END)

    return graph.compile()


pipeline_graph = build_graph()
