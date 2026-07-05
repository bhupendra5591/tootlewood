"""spec.md §4 API surface, backed by the DDL in spec.md §3."""

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status

from ..auth import CurrentUser, get_current_user
from ..celery_client import enqueue_pipeline_run
from ..db import get_pool
from ..schemas import (
    FLAT_REJECTION_MESSAGE,
    GenerationCreateRequest,
    GenerationResponse,
    ModerationReasonOut,
    SceneResponse,
    TraceEntryResponse,
    shape_generation_response,
)

router = APIRouter(prefix="/api/v1/generations", tags=["generations"])


async def _fetch_generation(generation_id: str, user: CurrentUser):
    row = await get_pool().fetchrow(
        "SELECT * FROM generations WHERE id = $1",
        uuid.UUID(generation_id),
    )
    if row is None or (user.role != "admin" and str(row["user_id"]) != user.user_id):
        # Same 404 for "doesn't exist" and "not yours" — don't leak existence.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generation not found")
    return row


@router.post("", response_model=GenerationResponse, status_code=status.HTTP_201_CREATED)
async def create_generation(body: GenerationCreateRequest, user: CurrentUser = Depends(get_current_user)):
    trace_id = uuid.uuid4()
    row = await get_pool().fetchrow(
        """
        INSERT INTO generations (user_id, idempotency_key, prompt_raw, trace_id)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (user_id, idempotency_key) DO NOTHING
        RETURNING *
        """,
        uuid.UUID(user.user_id),
        body.idempotency_key,
        body.prompt,
        trace_id,
    )

    if row is None:
        # Idempotent replay: same (user_id, idempotency_key) already exists — return it, don't re-enqueue.
        row = await get_pool().fetchrow(
            "SELECT * FROM generations WHERE user_id = $1 AND idempotency_key = $2",
            uuid.UUID(user.user_id),
            body.idempotency_key,
        )
        return shape_generation_response(row)

    enqueue_pipeline_run(str(row["id"]))
    return shape_generation_response(row)


@router.get("", response_model=list[GenerationResponse])
async def list_generations(user: CurrentUser = Depends(get_current_user)):
    rows = await get_pool().fetch(
        "SELECT * FROM generations WHERE user_id = $1 ORDER BY created_at DESC",
        uuid.UUID(user.user_id),
    )
    return [shape_generation_response(row) for row in rows]


@router.get("/{generation_id}", response_model=GenerationResponse)
async def get_generation(generation_id: str, user: CurrentUser = Depends(get_current_user)):
    row = await _fetch_generation(generation_id, user)
    return shape_generation_response(row)


@router.get("/{generation_id}/trace", response_model=list[TraceEntryResponse])
async def get_generation_trace(generation_id: str, user: CurrentUser = Depends(get_current_user)):
    row = await _fetch_generation(generation_id, user)

    # Anti-probing backstop (non-negotiable #3): a zero-tolerance BLOCKED job's
    # own owner gets the same flat rejection here as from the status endpoint —
    # only admins see which filter tripped and why.
    if row["status"] == "blocked" and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=FLAT_REJECTION_MESSAGE)

    trace_rows = await get_pool().fetch(
        "SELECT * FROM pipeline_trace WHERE generation_id = $1 ORDER BY created_at ASC",
        uuid.UUID(generation_id),
    )
    return [
        TraceEntryResponse(
            stage=tr["stage"],
            success=tr["success"],
            verdict=tr["verdict"],
            confidence=float(tr["confidence"]) if tr["confidence"] is not None else None,
            reasons=[ModerationReasonOut(**r) for r in tr["reasons"]],
            model_version=tr["model_version"],
            seed=tr["seed"],
            retry_count=tr["retry_count"],
            created_at=tr["created_at"],
        )
        for tr in trace_rows
    ]


@router.get("/{generation_id}/scenes", response_model=list[SceneResponse])
async def get_generation_scenes(generation_id: str, user: CurrentUser = Depends(get_current_user)):
    """Not in spec.md §4's original API surface — added so generated asset URLs
    are retrievable at all. architecture.md §6 defers "asset retrieval with
    signed URLs" until MinIO is live, but that's about internally-stored
    assets; today's asset_urls are direct third-party (Pexels) links, so no
    signed-URL concern applies yet."""
    row = await _fetch_generation(generation_id, user)
    if row["status"] == "blocked" and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=FLAT_REJECTION_MESSAGE)

    scene_rows = await get_pool().fetch(
        "SELECT * FROM scenes WHERE generation_id = $1 ORDER BY scene_order ASC",
        uuid.UUID(generation_id),
    )
    return [
        SceneResponse(
            scene_order=sc["scene_order"],
            description=sc["description"],
            duration_seconds=sc["duration_seconds"],
            dialogue=sc["dialogue"],
            asset_url=sc["asset_url"],
            quality_score=float(sc["quality_score"]) if sc["quality_score"] is not None else None,
            render_source=sc["render_source"],
        )
        for sc in scene_rows
    ]


_TERMINAL_STATUSES = {"complete", "blocked", "flagged", "failed"}
_POLL_INTERVAL_SECONDS = 2


@router.websocket("/{generation_id}/stream")
async def stream_generation_status(websocket: WebSocket, generation_id: str):
    """MVP implementation polls Postgres for status changes. Swap for Redis
    pub/sub once the orchestrator publishes stage-transition events directly —
    no client-facing contract change needed, same JSON shape either way."""
    await websocket.accept()
    last_status = None
    try:
        while True:
            row = await get_pool().fetchrow(
                "SELECT status FROM generations WHERE id = $1",
                uuid.UUID(generation_id),
            )
            if row is None:
                await websocket.close(code=1008, reason="Generation not found")
                return

            if row["status"] != last_status:
                last_status = row["status"]
                await websocket.send_json({"generation_id": generation_id, "status": last_status})

            if last_status in _TERMINAL_STATUSES:
                await websocket.close()
                return

            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        return
